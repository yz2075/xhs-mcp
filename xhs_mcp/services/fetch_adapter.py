from xhs_mcp.fetchers.base import NoteDetailPayload


class FetchAdapter:
    def __init__(self, api_fetcher, browser_fetcher):
        self.api_fetcher = api_fetcher
        self.browser_fetcher = browser_fetcher

    async def search_notes(self, query: str, limit: int):
        try:
            api_result = await self.api_fetcher.search_notes(query, limit)
        except Exception:
            return await self.browser_fetcher.search_notes(query, limit)

        if api_result.notes:
            return api_result
        return await self.browser_fetcher.search_notes(query, limit)

    async def fetch_note_detail(
        self,
        url: str,
        comment_limit: int,
        require_images: bool,
        require_comments: bool,
    ) -> NoteDetailPayload:
        try:
            api_payload = await self.api_fetcher.fetch_note_detail(url, comment_limit)
        except Exception:
            return await self.browser_fetcher.fetch_note_detail(url, comment_limit)

        missing_images = require_images and not api_payload.images
        missing_comments = require_comments and not api_payload.top_comments
        if not (missing_images or missing_comments):
            return api_payload

        browser_payload = await self.browser_fetcher.fetch_note_detail(url, comment_limit)
        return self._merge_payloads(
            api_payload=api_payload,
            browser_payload=browser_payload,
            prefer_browser=missing_images or missing_comments,
        )

    def _merge_payloads(
        self,
        api_payload: NoteDetailPayload,
        browser_payload: NoteDetailPayload,
        prefer_browser: bool,
    ) -> NoteDetailPayload:
        primary = browser_payload if prefer_browser else api_payload
        secondary = api_payload if prefer_browser else browser_payload
        return NoteDetailPayload(
            note_id=primary.note_id or secondary.note_id,
            url=primary.url or secondary.url,
            title=primary.title or secondary.title,
            author=primary.author or secondary.author,
            publish_time=primary.publish_time or secondary.publish_time,
            text_content=primary.text_content or secondary.text_content,
            images=primary.images or secondary.images,
            top_comments=api_payload.top_comments or browser_payload.top_comments,
            note_stats=primary.note_stats or secondary.note_stats,
            source_mode=primary.source_mode,
        )
