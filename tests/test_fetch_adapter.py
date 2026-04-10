import pytest

from xhs_mcp.fetchers.base import NoteDetailPayload
from xhs_mcp.services.fetch_adapter import FetchAdapter


class _ApiFetcher:
    def __init__(self, payload):
        self.payload = payload

    async def fetch_note_detail(self, url: str, comment_limit: int):
        return self.payload


class _BrowserFetcher:
    def __init__(self, payload):
        self.payload = payload
        self.calls = 0

    async def fetch_note_detail(self, url: str, comment_limit: int):
        self.calls += 1
        return self.payload


@pytest.mark.asyncio
async def test_analyze_note_falls_back_to_browser_when_api_lacks_images():
    api_payload = NoteDetailPayload(
        note_id="note-1",
        url="https://example.com/note-1",
        title="API title",
        author="author",
        publish_time="2025-01-01T00:00:00",
        text_content="api text",
        images=[],
        top_comments=[{"content": "api comment", "liked_count": 10}],
        note_stats={"liked_count": "1", "comment_count": "1", "collected_count": "1"},
        source_mode="api",
    )
    browser_payload = NoteDetailPayload(
        note_id="note-1",
        url="https://example.com/note-1",
        title="Browser title",
        author="author",
        publish_time="2025-01-01T00:00:00",
        text_content="browser text",
        images=[{"url": "https://img/1.jpg"}],
        top_comments=[{"content": "browser comment", "liked_count": 20}],
        note_stats={"liked_count": "2", "comment_count": "2", "collected_count": "2"},
        source_mode="browser_fallback",
    )
    browser_fetcher = _BrowserFetcher(browser_payload)

    adapter = FetchAdapter(
        api_fetcher=_ApiFetcher(api_payload),
        browser_fetcher=browser_fetcher,
    )

    result = await adapter.fetch_note_detail(
        "https://example.com/note-1",
        comment_limit=5,
        require_images=True,
        require_comments=True,
    )

    assert result.source_mode == "browser_fallback"
    assert result.title == "Browser title"
    assert browser_fetcher.calls == 1


@pytest.mark.asyncio
async def test_analyze_note_keeps_api_payload_when_required_fields_exist():
    api_payload = NoteDetailPayload(
        note_id="note-1",
        url="https://example.com/note-1",
        title="API title",
        author="author",
        publish_time="2025-01-01T00:00:00",
        text_content="api text",
        images=[{"url": "https://img/1.jpg"}],
        top_comments=[{"content": "api comment", "liked_count": 10}],
        note_stats={"liked_count": "1", "comment_count": "1", "collected_count": "1"},
        source_mode="api",
    )
    browser_fetcher = _BrowserFetcher(api_payload)

    adapter = FetchAdapter(
        api_fetcher=_ApiFetcher(api_payload),
        browser_fetcher=browser_fetcher,
    )

    result = await adapter.fetch_note_detail(
        "https://example.com/note-1",
        comment_limit=5,
        require_images=True,
        require_comments=True,
    )

    assert result.source_mode == "api"
    assert browser_fetcher.calls == 0
