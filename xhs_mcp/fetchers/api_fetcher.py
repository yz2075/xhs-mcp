from datetime import datetime

from xhs_mcp.fetchers.base import ApiSearchResponse, NoteDetailPayload
from xhs_mcp.models import ApiNoteSearchResult
from xhs_mcp.urls import parse_note_url


class ApiFetcher:
    def __init__(self, api_client):
        self.api_client = api_client

    async def search_notes(self, query: str, limit: int) -> ApiSearchResponse:
        data = await self.api_client.search_notes(query, limit)
        notes = []
        for item in data.get("data", {}).get("items", []):
            note_card = item.get("note_card") or {}
            if not note_card.get("display_title"):
                continue
            search_result = ApiNoteSearchResult(
                note_id=item.get("id", ""),
                xsec_token=item.get("xsec_token"),
                title=note_card.get("display_title", ""),
                liked_count=str(note_card.get("interact_info", {}).get("liked_count", "")),
            )
            notes.append(
                {
                    "note_id": search_result.note_id,
                    "url": search_result.url,
                    "title": search_result.title,
                    "liked_count": search_result.liked_count,
                }
            )
        return ApiSearchResponse(query=query, notes=notes)

    async def fetch_note_detail(self, url: str, comment_limit: int) -> NoteDetailPayload:
        parts = parse_note_url(url)
        note_data = await self.api_client.get_note_content(parts.note_id, parts.xsec_token)
        comment_data = await self.api_client.get_note_comments(parts.note_id, parts.xsec_token)
        item = note_data.get("data", {}).get("items", [{}])[0]
        note_card = item.get("note_card") or {}
        image_list = []
        for image in note_card.get("image_list", []):
            image_list.append(
                {
                    "url": image.get("url_default") or image.get("url_pre") or "",
                    "url_pre": image.get("url_pre") or "",
                }
            )
        comments = []
        for comment in comment_data.get("data", {}).get("comments", []):
            comments.append(
                {
                    "content": comment.get("content", ""),
                    "liked_count": int(comment.get("like_count", 0) or 0),
                    "author": comment.get("user_info", {}).get("nickname", ""),
                    "time": _format_timestamp(comment.get("create_time")),
                }
            )
        comments.sort(key=lambda item: item["liked_count"], reverse=True)
        return NoteDetailPayload(
            note_id=parts.note_id,
            url=url,
            title=note_card.get("title") or note_card.get("display_title") or "",
            author=note_card.get("user", {}).get("nickname", ""),
            publish_time=_format_timestamp(note_card.get("time")),
            text_content=note_card.get("desc", ""),
            images=[image for image in image_list if image.get("url")],
            top_comments=comments[:comment_limit],
            note_stats={
                "liked_count": str(note_card.get("interact_info", {}).get("liked_count", "")),
                "comment_count": str(note_card.get("interact_info", {}).get("comment_count", "")),
                "collected_count": str(note_card.get("interact_info", {}).get("collected_count", "")),
            },
            source_mode="api",
        )


def _format_timestamp(timestamp):
    if not timestamp:
        return ""
    return datetime.fromtimestamp(timestamp / 1000).isoformat()
