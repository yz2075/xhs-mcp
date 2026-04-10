import json
import os
from typing import Any, Dict, List, Optional

import requests


class OpenAIResponsesClient:
    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.model = model or os.getenv("XHS_MCP_OPENAI_MODEL") or "gpt-4.1-mini"
        self.base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def create_response(self, input_payload: List[Dict[str, Any]], max_output_tokens: int = 500) -> str:
        if not self.enabled:
            raise RuntimeError("OPENAI_API_KEY is not configured")
        response = requests.post(
            self.base_url.rstrip("/") + "/responses",
            headers={
                "Authorization": "Bearer " + self.api_key,
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "input": input_payload,
                "max_output_tokens": max_output_tokens,
            },
            timeout=90,
        )
        response.raise_for_status()
        data = response.json()
        if isinstance(data.get("output_text"), str) and data["output_text"].strip():
            return data["output_text"].strip()

        output = data.get("output", [])
        text_parts = []
        for item in output:
            for content in item.get("content", []):
                if content.get("type") == "output_text" and content.get("text"):
                    text_parts.append(content["text"])
        return "\n".join(text_parts).strip()


class VisionAnalyzer:
    def __init__(self, client: Optional[OpenAIResponsesClient] = None):
        self.client = client or OpenAIResponsesClient()

    async def analyze_images(self, image_urls, note_context):
        results = []
        for image_url in image_urls:
            if self.client.enabled:
                try:
                    summary = self.client.create_response(
                        input_payload=[
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "input_text",
                                        "text": (
                                            "请用简洁中文分析这张小红书配图。重点提取："
                                            "1. 图中主要主题 2. 明显可读文字或结论 3. 是否包含步骤/教程/截图信息。"
                                            "输出控制在80字内。"
                                            f"\n笔记标题：{note_context.get('title', '')}"
                                            f"\n笔记正文：{note_context.get('text_content', '')[:500]}"
                                        ),
                                    },
                                    {
                                        "type": "input_image",
                                        "image_url": image_url,
                                    },
                                ],
                            }
                        ],
                        max_output_tokens=180,
                    )
                    results.append(
                        {
                            "url": image_url,
                            "summary": summary,
                            "ocr_text": None,
                            "status": "ok",
                        }
                    )
                    continue
                except Exception as exc:
                    results.append(
                        {
                            "url": image_url,
                            "summary": "图片分析暂未完成，已保留原图链接供后续处理。",
                            "ocr_text": None,
                            "status": "error",
                            "error": str(exc),
                        }
                    )
                    continue

            results.append(
                {
                    "url": image_url,
                    "summary": self._fallback_summary(note_context),
                    "ocr_text": None,
                    "status": "skipped",
                }
            )
        return results

    def _fallback_summary(self, note_context):
        title = note_context.get("title", "").strip()
        text = note_context.get("text_content", "").strip()
        if title and text:
            return "未启用视觉模型，图片内容待分析；可结合标题《%s》和正文继续理解。" % title
        if title:
            return "未启用视觉模型，图片内容待分析；当前笔记标题为《%s》。" % title
        return "未启用视觉模型，图片内容待分析。"


class Summarizer:
    def __init__(self, client: Optional[OpenAIResponsesClient] = None):
        self.client = client or OpenAIResponsesClient()

    async def summarize_comments(self, comments):
        comments = [item for item in comments if item.get("content")]
        if not comments:
            return ""
        if self.client.enabled:
            try:
                return self.client.create_response(
                    input_payload=[
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "input_text",
                                    "text": (
                                        "请用简洁中文总结这些小红书高赞一级评论的主要共识、补充信息和争议点，"
                                        "控制在120字内。\n评论数据：\n%s"
                                        % json.dumps(comments, ensure_ascii=False)
                                    ),
                                }
                            ],
                        }
                    ],
                    max_output_tokens=220,
                )
            except Exception:
                pass
        top_authors = [item.get("author", "") for item in comments[:3] if item.get("author")]
        fragments = [item.get("content", "") for item in comments[:3] if item.get("content")]
        prefix = "评论区主要围绕：" + "；".join(fragments)
        if top_authors:
            prefix += "。高赞评论来自：" + "、".join(top_authors)
        return prefix[:140]

    async def summarize_note(self, note_payload, image_summaries, comment_summary):
        note_data = {
            "title": note_payload.title,
            "author": note_payload.author,
            "text_content": note_payload.text_content,
            "note_stats": note_payload.note_stats,
            "images": image_summaries,
            "comment_summary": comment_summary,
        }
        if self.client.enabled:
            try:
                return self.client.create_response(
                    input_payload=[
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "input_text",
                                    "text": (
                                        "请把这条小红书笔记总结成适合 AI-agent 消费的中文摘要，"
                                        "覆盖正文核心观点、图片补充信息、评论区重要结论，控制在160字内。\n"
                                        + json.dumps(note_data, ensure_ascii=False)
                                    ),
                                }
                            ],
                        }
                    ],
                    max_output_tokens=260,
                )
            except Exception:
                pass
        segments = []
        if note_payload.title:
            segments.append("标题：%s" % note_payload.title)
        if note_payload.text_content:
            segments.append("正文：%s" % note_payload.text_content[:80])
        if image_summaries:
            segments.append("配图：%s" % image_summaries[0].get("summary", ""))
        if comment_summary:
            segments.append("评论：%s" % comment_summary)
        return "；".join([segment for segment in segments if segment])[:220]

    async def summarize_search(self, query, analyzed_notes, summary_goal):
        if self.client.enabled:
            try:
                return self.client.create_response(
                    input_payload=[
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "input_text",
                                    "text": (
                                        "你在做小红书专题聚合。请根据多篇笔记的正文、图片摘要和高赞评论，"
                                        "总结共同主题、高频观点、评论区补充与反驳、样本偏差。"
                                        "输出中文，控制在220字内。"
                                        f"\n查询词：{query}"
                                        f"\n总结目标：{summary_goal}"
                                        f"\n笔记数据：{json.dumps(analyzed_notes, ensure_ascii=False)}"
                                    ),
                                }
                            ],
                        }
                    ],
                    max_output_tokens=320,
                )
            except Exception:
                pass
        titles = [item.get("title", "") for item in analyzed_notes[:5] if item.get("title")]
        summaries = [item.get("analysis_summary", "") for item in analyzed_notes[:3] if item.get("analysis_summary")]
        parts = []
        if titles:
            parts.append("相关笔记主要包括：" + "、".join(titles))
        if summaries:
            parts.append("综合来看：" + "；".join(summaries))
        if summary_goal:
            parts.append("目标：" + summary_goal)
        return "。".join(parts)[:260]
