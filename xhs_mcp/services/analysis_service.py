from typing import Any, Dict, List


class AnalysisService:
    def __init__(self, fetch_adapter, vision_analyzer, summarizer):
        self.fetch_adapter = fetch_adapter
        self.vision_analyzer = vision_analyzer
        self.summarizer = summarizer

    async def search_notes(
        self,
        query: str,
        limit: int,
        comment_limit: int,
        include_images: bool,
        include_comments: bool,
    ) -> Dict[str, Any]:
        search_response = await self.fetch_adapter.search_notes(query, limit)
        analyzed_notes = []
        for note in search_response.notes:
            analyzed_notes.append(
                await self.analyze_note(
                    url=note["url"],
                    comment_limit=comment_limit,
                    include_images=include_images,
                    include_comments=include_comments,
                )
            )
        return {
            "query": query,
            "notes": analyzed_notes,
        }

    async def analyze_note(
        self,
        url: str,
        comment_limit: int,
        include_images: bool,
        include_comments: bool,
    ) -> Dict[str, Any]:
        note_payload = await self.fetch_adapter.fetch_note_detail(
            url=url,
            comment_limit=comment_limit,
            require_images=include_images,
            require_comments=include_comments,
        )
        image_urls = [image["url"] for image in note_payload.images if image.get("url")]
        image_summaries: List[Dict[str, Any]] = []
        if include_images and image_urls:
            image_summaries = await self.vision_analyzer.analyze_images(
                image_urls=image_urls,
                note_context={
                    "title": note_payload.title,
                    "text_content": note_payload.text_content,
                },
            )
        comment_summary = ""
        if include_comments and note_payload.top_comments:
            comment_summary = await self.summarizer.summarize_comments(note_payload.top_comments)
        analysis_summary = await self.summarizer.summarize_note(
            note_payload=note_payload,
            image_summaries=image_summaries,
            comment_summary=comment_summary,
        )
        return {
            "note_id": note_payload.note_id,
            "url": note_payload.url,
            "title": note_payload.title,
            "author": note_payload.author,
            "publish_time": note_payload.publish_time,
            "text_content": note_payload.text_content,
            "images": image_summaries if include_images else [],
            "top_comments": note_payload.top_comments if include_comments else [],
            "comment_summary": comment_summary,
            "note_stats": note_payload.note_stats,
            "source_mode": note_payload.source_mode,
            "analysis_summary": analysis_summary,
        }

    async def summarize_search(self, query: str, limit: int, summary_goal: str) -> Dict[str, Any]:
        analyzed_notes = await self.search_notes(
            query=query,
            limit=limit,
            comment_limit=5,
            include_images=True,
            include_comments=True,
        )
        aggregate_summary = await self.summarizer.summarize_search(
            query=query,
            analyzed_notes=analyzed_notes["notes"],
            summary_goal=summary_goal,
        )
        return {
            "query": query,
            "notes": analyzed_notes["notes"],
            "aggregate_summary": aggregate_summary,
        }
