import pytest

from xhs_mcp.fetchers.base import ApiSearchResponse, NoteDetailPayload
from xhs_mcp.services.analysis_service import AnalysisService


class _FetchAdapter:
    def __init__(self, note_payload):
        self.note_payload = note_payload

    async def search_notes(self, query: str, limit: int):
        return ApiSearchResponse(
            query=query,
            notes=[
                {
                    "note_id": self.note_payload.note_id,
                    "url": self.note_payload.url,
                    "title": self.note_payload.title,
                    "liked_count": self.note_payload.note_stats["liked_count"],
                }
            ],
        )

    async def fetch_note_detail(
        self, url: str, comment_limit: int, require_images: bool, require_comments: bool
    ):
        return self.note_payload


class _VisionAnalyzer:
    async def analyze_images(self, image_urls, note_context):
        return [
            {
                "url": image_urls[0],
                "summary": "图片主要在讲 AI 提示词框架",
                "ocr_text": None,
                "status": "ok",
            }
        ]


class _Summarizer:
    async def summarize_note(self, note_payload, image_summaries, comment_summary):
        return "这是一篇关于 AI 提示词的图文总结。"

    async def summarize_comments(self, comments):
        return "评论区主要补充实际使用体验。"

    async def summarize_search(self, query, analyzed_notes, summary_goal):
        return "搜索结果显示大家主要讨论提示词模板与落地效果。"


@pytest.mark.asyncio
async def test_search_notes_returns_structured_notes_without_aggregate_summary():
    service = AnalysisService(
        fetch_adapter=_FetchAdapter(
            NoteDetailPayload(
                note_id="note-1",
                url="https://example.com/note-1",
                title="AI 提示词",
                author="alice",
                publish_time="2025-01-01T00:00:00",
                text_content="正文",
                images=[{"url": "https://img/1.jpg"}],
                top_comments=[{"content": "很实用", "liked_count": 100, "author": "bob"}],
                note_stats={"liked_count": "12", "comment_count": "3", "collected_count": "4"},
                source_mode="api",
            )
        ),
        vision_analyzer=_VisionAnalyzer(),
        summarizer=_Summarizer(),
    )

    result = await service.search_notes(
        query="AI 提示词",
        limit=3,
        comment_limit=2,
        include_images=True,
        include_comments=True,
    )

    assert result["query"] == "AI 提示词"
    assert len(result["notes"]) == 1
    assert "aggregate_summary" not in result


@pytest.mark.asyncio
async def test_analyze_note_returns_structured_payload_with_images_and_comment_summary():
    service = AnalysisService(
        fetch_adapter=_FetchAdapter(
            NoteDetailPayload(
                note_id="note-1",
                url="https://example.com/note-1",
                title="AI 提示词",
                author="alice",
                publish_time="2025-01-01T00:00:00",
                text_content="正文",
                images=[{"url": "https://img/1.jpg"}],
                top_comments=[{"content": "很实用", "liked_count": 100, "author": "bob"}],
                note_stats={"liked_count": "12", "comment_count": "3", "collected_count": "4"},
                source_mode="api",
            )
        ),
        vision_analyzer=_VisionAnalyzer(),
        summarizer=_Summarizer(),
    )

    result = await service.analyze_note(
        url="https://example.com/note-1",
        comment_limit=5,
        include_images=True,
        include_comments=True,
    )

    assert result["note_id"] == "note-1"
    assert result["images"][0]["summary"] == "图片主要在讲 AI 提示词框架"
    assert result["comment_summary"] == "评论区主要补充实际使用体验。"
    assert result["analysis_summary"] == "这是一篇关于 AI 提示词的图文总结。"


@pytest.mark.asyncio
async def test_summarize_search_returns_query_notes_and_aggregate_summary():
    service = AnalysisService(
        fetch_adapter=_FetchAdapter(
            NoteDetailPayload(
                note_id="note-1",
                url="https://example.com/note-1",
                title="AI 提示词",
                author="alice",
                publish_time="2025-01-01T00:00:00",
                text_content="正文",
                images=[{"url": "https://img/1.jpg"}],
                top_comments=[],
                note_stats={"liked_count": "12", "comment_count": "3", "collected_count": "4"},
                source_mode="api",
            )
        ),
        vision_analyzer=_VisionAnalyzer(),
        summarizer=_Summarizer(),
    )

    result = await service.summarize_search(
        query="AI 提示词",
        limit=3,
        summary_goal="总结大家都在说什么",
    )

    assert result["query"] == "AI 提示词"
    assert len(result["notes"]) == 1
    assert result["aggregate_summary"] == "搜索结果显示大家主要讨论提示词模板与落地效果。"
