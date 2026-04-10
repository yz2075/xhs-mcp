import json
import re
from datetime import datetime

import requests

from xhs_mcp.fetchers.base import NoteDetailPayload
from xhs_mcp.urls import parse_note_url


class BrowserFetcher:
    def __init__(self, cookie=None, session=None):
        self.cookie = cookie or ""
        self.session = session or requests.Session()

    async def fetch_note_detail(self, url: str, comment_limit: int) -> NoteDetailPayload:
        headers = {
            "User-Agent": "Mozilla/5.0",
            "Referer": "https://www.xiaohongshu.com/",
        }
        if self.cookie:
            headers["Cookie"] = self.cookie
        response = self.session.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        state = _extract_initial_state_json(response.text)
        parts = parse_note_url(url)
        payload = _parse_note_from_initial_state(state, parts.note_id, url)
        payload.source_mode = "browser_fallback"
        return payload


def _extract_initial_state_json(html: str):
    match = re.search(r"window\.__INITIAL_STATE__=(\{.*?\})</script>", html, re.S)
    if not match:
        return {}
    raw = match.group(1)
    raw = re.sub(r":undefined([,}])", r":null\1", raw)
    raw = raw.replace("undefined", "null")
    return json.loads(raw)


def _parse_note_from_initial_state(state, note_id: str, url: str) -> NoteDetailPayload:
    note = (
        state.get("note", {})
        .get("noteDetailMap", {})
        .get(note_id, {})
        .get("note", {})
    )
    images = []
    for image in note.get("imageList", []):
        images.append(
            {
                "url": image.get("urlDefault") or image.get("urlPre") or "",
                "url_pre": image.get("urlPre") or "",
            }
        )
    interact = note.get("interactInfo", {})
    return NoteDetailPayload(
        note_id=note_id,
        url=url,
        title=note.get("title", ""),
        author=note.get("user", {}).get("nickname", ""),
        publish_time=_format_timestamp(note.get("time")),
        text_content=note.get("desc", ""),
        images=[image for image in images if image.get("url")],
        top_comments=[],
        note_stats={
            "liked_count": str(interact.get("likedCount", "")),
            "comment_count": str(interact.get("commentCount", "")),
            "collected_count": str(interact.get("collectedCount", "")),
        },
        source_mode="browser_fallback",
    )


def _format_timestamp(timestamp):
    if not timestamp:
        return ""
    return datetime.fromtimestamp(timestamp / 1000).isoformat()
