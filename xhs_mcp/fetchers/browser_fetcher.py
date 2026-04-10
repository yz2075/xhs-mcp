import json
import re
from datetime import datetime
from urllib.parse import parse_qs, quote, urljoin, urlparse

import requests

from xhs_mcp.fetchers.base import ApiSearchResponse, NoteDetailPayload
from xhs_mcp.urls import parse_note_url


class BrowserFetcher:
    def __init__(self, cookie=None, session=None):
        self.cookie = cookie or ""
        self.session = session or requests.Session()

    async def search_notes(self, query: str, limit: int) -> ApiSearchResponse:
        headers = _build_headers(self.cookie)
        encoded_query = quote(query, safe="")
        candidates = [
            "https://www.xiaohongshu.com/search_result?keyword=%s&source=web_explore_feed" % encoded_query,
            "https://www.xiaohongshu.com/search_result?keyword=%s&source=web_search_result_notes" % encoded_query,
            "https://www.xiaohongshu.com/search_result?keyword=%s" % encoded_query,
        ]
        for url in candidates:
            response = self.session.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            state = _extract_initial_state_json(response.text)
            parsed = _parse_search_from_initial_state(state, query=query, limit=limit)
            if parsed.notes:
                return parsed
        return await self._search_notes_via_playwright(query, limit)

    async def fetch_note_detail(self, url: str, comment_limit: int) -> NoteDetailPayload:
        headers = _build_headers(self.cookie)
        response = self.session.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        state = _extract_initial_state_json(response.text)
        parts = parse_note_url(url)
        payload = _parse_note_from_initial_state(state, parts.note_id, url)
        payload.source_mode = "browser_fallback"
        return payload

    async def _search_notes_via_playwright(self, query: str, limit: int) -> ApiSearchResponse:
        from playwright.async_api import async_playwright

        encoded_query = quote(query, safe="")
        url = "https://www.xiaohongshu.com/search_result?keyword=%s&source=web_explore_feed" % encoded_query
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            context = await browser.new_context()
            await context.add_cookies(_parse_cookie_for_playwright(self.cookie))
            page = await context.new_page()
            try:
                await page.goto(url, wait_until="domcontentloaded")
                await page.wait_for_timeout(5000)
                cards = await page.evaluate(
                    """(maxItems) => {
                        const nodes = Array.from(document.querySelectorAll('section.note-item')).slice(0, maxItems);
                        return nodes.map((node) => {
                            const exploreAnchor = node.querySelector('a[href^="/explore/"]');
                            const coverAnchor = node.querySelector('a.cover[href*="/search_result/"]');
                            const titleNode = node.querySelector('.title span') || node.querySelector('.title');
                            const authorNode = node.querySelector('.author .name') || node.querySelector('.name');
                            const likeNode = node.querySelector('.count');
                            return {
                                exploreHref: exploreAnchor ? exploreAnchor.getAttribute('href') : '',
                                coverHref: coverAnchor ? coverAnchor.getAttribute('href') : '',
                                title: titleNode ? (titleNode.textContent || '').trim() : '',
                                author: authorNode ? (authorNode.textContent || '').trim() : '',
                                likedCount: likeNode ? (likeNode.textContent || '').trim() : '',
                            };
                        });
                    }""",
                    limit,
                )
            finally:
                await browser.close()
        return _normalize_browser_search_cards(query=query, cards=cards, limit=limit)


def _build_headers(cookie: str):
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Referer": "https://www.xiaohongshu.com/",
    }
    if cookie:
        headers["Cookie"] = cookie
    return headers


def _parse_cookie_for_playwright(cookie: str):
    cookies = []
    if not cookie:
        return cookies
    for part in cookie.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        name, value = part.split("=", 1)
        cookies.append(
            {
                "name": name,
                "value": value,
                "domain": ".xiaohongshu.com",
                "path": "/",
            }
        )
    return cookies


def _extract_initial_state_json(html: str):
    match = re.search(r"window\.__INITIAL_STATE__=(\{.*?\})</script>", html, re.S)
    if not match:
        return {}
    raw = match.group(1)
    raw = re.sub(r":undefined([,}])", r":null\1", raw)
    raw = raw.replace("undefined", "null")
    return json.loads(raw)


def _parse_search_from_initial_state(state, query: str, limit: int) -> ApiSearchResponse:
    notes = []
    for candidate in _collect_search_candidates(state):
        note = candidate.get("note") if isinstance(candidate.get("note"), dict) else candidate
        note_card = candidate.get("noteCard") if isinstance(candidate.get("noteCard"), dict) else candidate.get("note_card")
        if isinstance(note, dict) and not note_card:
            note_card = note
        if not isinstance(note, dict):
            note = candidate if isinstance(candidate, dict) else {}
        if not isinstance(note_card, dict):
            note_card = {}

        note_id = note.get("id") or candidate.get("id") or note_card.get("id") or ""
        xsec_token = note.get("xsecToken") or candidate.get("xsecToken") or note_card.get("xsecToken") or ""
        title = (
            note_card.get("displayTitle")
            or note_card.get("display_title")
            or note.get("displayTitle")
            or note.get("display_title")
            or note_card.get("title")
            or note.get("title")
            or ""
        )
        if not note_id or not title:
            continue
        author = (
            note_card.get("user", {}).get("nickname")
            or note.get("user", {}).get("nickname")
            or candidate.get("user", {}).get("nickname", "")
        )
        interact = note_card.get("interactInfo") or note_card.get("interact_info") or note.get("interactInfo") or note.get("interact_info") or {}
        notes.append(
            {
                "note_id": note_id,
                "url": "https://www.xiaohongshu.com/explore/%s?xsec_token=%s" % (note_id, xsec_token),
                "title": title,
                "liked_count": str(interact.get("likedCount") or interact.get("liked_count") or ""),
                "author": author,
            }
        )
        if len(notes) >= limit:
            break
    return ApiSearchResponse(query=query, notes=notes)


def _normalize_browser_search_cards(query: str, cards, limit: int) -> ApiSearchResponse:
    notes = []
    for card in cards or []:
        explore_href = card.get("exploreHref") or ""
        cover_href = card.get("coverHref") or ""
        title = (card.get("title") or "").strip()
        if not explore_href or not title:
            continue
        explore_url = urljoin("https://www.xiaohongshu.com", explore_href)
        xsec_token = ""
        if cover_href:
            cover_url = urljoin("https://www.xiaohongshu.com", cover_href)
            xsec_token = parse_qs(urlparse(cover_url).query).get("xsec_token", [""])[0]
        if xsec_token:
            separator = "&" if "?" in explore_url else "?"
            explore_url = "%s%sxsec_token=%s" % (explore_url, separator, xsec_token)
        note_id = explore_url.rstrip("/").split("/")[-1].split("?")[0]
        notes.append(
            {
                "note_id": note_id,
                "url": explore_url,
                "title": title,
                "liked_count": card.get("likedCount") or "",
                "author": card.get("author") or "",
            }
        )
        if len(notes) >= limit:
            break
    return ApiSearchResponse(query=query, notes=notes)


def _collect_search_candidates(node):
    results = []
    if isinstance(node, list):
        for item in node:
            results.extend(_collect_search_candidates(item))
        return results
    if not isinstance(node, dict):
        return results

    if _looks_like_search_card(node):
        results.append(node)

    for value in node.values():
        if isinstance(value, (dict, list)):
            results.extend(_collect_search_candidates(value))
    return results


def _looks_like_search_card(node):
    if not isinstance(node, dict):
        return False
    note = node.get("note") if isinstance(node.get("note"), dict) else node
    note_card = node.get("noteCard") if isinstance(node.get("noteCard"), dict) else node.get("note_card")
    if not isinstance(note_card, dict):
        note_card = note if isinstance(note, dict) else {}
    title = (
        note_card.get("displayTitle")
        or note_card.get("display_title")
        or note_card.get("title")
        or (note.get("displayTitle") if isinstance(note, dict) else "")
        or (note.get("display_title") if isinstance(note, dict) else "")
        or (note.get("title") if isinstance(note, dict) else "")
    )
    note_id = (
        note.get("id") if isinstance(note, dict) else None
    ) or node.get("id") or note_card.get("id")
    return bool(note_id and title)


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
