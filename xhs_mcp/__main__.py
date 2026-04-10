import argparse
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from urllib.parse import parse_qs, urlparse

from mcp.server.fastmcp import FastMCP

from .api.xhs_api_v2 import XhsApiV2
from .fetchers.api_fetcher import ApiFetcher
from .fetchers.browser_fetcher import BrowserFetcher
from .services.ai import Summarizer, VisionAnalyzer
from .services.analysis_service import AnalysisService
from .services.fetch_adapter import FetchAdapter

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

xhs_cookie = os.getenv("XHS_COOKIE", "")
xhs_api = XhsApiV2(cookie=xhs_cookie)
api_fetcher = ApiFetcher(xhs_api)
browser_fetcher = BrowserFetcher(cookie=xhs_cookie)
fetch_adapter = FetchAdapter(api_fetcher=api_fetcher, browser_fetcher=browser_fetcher)
analysis_service = AnalysisService(
    fetch_adapter=fetch_adapter,
    vision_analyzer=VisionAnalyzer(),
    summarizer=Summarizer(),
)


@asynccontextmanager
async def server_lifespan(server: FastMCP):
    await xhs_api.start()
    try:
        yield
    finally:
        await xhs_api.close()


mcp = FastMCP("小红书", lifespan=server_lifespan)


def get_nodeid_token(url=None, note_ids=None):
    if note_ids is not None:
        note_id = note_ids[0:24]
        xsec_token = note_ids[24:]
        return {"note_id": note_id, "xsec_token": xsec_token}
    parsed_url = urlparse(url)
    query_params = parse_qs(parsed_url.query)

    note_id = parsed_url.path.split("/")[-1]
    xsec_token = None
    xsec_token_list = query_params.get("xsec_token", [None])
    if len(xsec_token_list) > 0:
        xsec_token = xsec_token_list[0]
    return {"note_id": note_id, "xsec_token": xsec_token}


@mcp.tool()
async def check_cookie() -> str:
    """检测 cookie 是否失效。"""
    try:
        data = await xhs_api.get_me()
        if data.get("success") is True:
            return "cookie有效"
        return "cookie已失效"
    except Exception as exc:
        logger.error("cookie check failed: %s", exc)
        return "cookie已失效"


@mcp.tool()
async def home_feed() -> str:
    """获取首页推荐笔记。"""
    data = await xhs_api.home_feed()
    result = "搜索结果：\n\n"
    items = data.get("data", {}).get("items", [])
    if items:
        for item in items:
            note_card = item.get("note_card") or {}
            if not note_card.get("display_title"):
                continue
            result += "标题: %s\n" % note_card.get("display_title", "")
            result += "作者: %s\n" % note_card.get("user", {}).get("nickname", "")
            result += "点赞数: %s\n\n" % note_card.get("interact_info", {}).get("liked_count", "")
        return result

    fallback = await check_cookie()
    if "有效" in fallback:
        return "获取失败"
    return fallback


@mcp.tool()
async def search_notes(keywords: str, limit: int = 10) -> str:
    """按关键词搜索笔记，返回简要文本结果。"""
    data = await xhs_api.search_notes(keywords, limit)
    result = []
    for item in data.get("data", {}).get("items", []):
        note_card = item.get("note_card") or {}
        if not note_card.get("display_title"):
            continue
        url = "https://www.xiaohongshu.com/explore/%s?xsec_token=%s" % (
            item.get("id", ""),
            item.get("xsec_token", ""),
        )
        result.append(
            "标题: %s\n点赞数: %s\n链接: %s"
            % (
                note_card.get("display_title", ""),
                note_card.get("interact_info", {}).get("liked_count", ""),
                url,
            )
        )
    if result:
        return "\n\n".join(result)
    fallback = await check_cookie()
    if "有效" in fallback:
        return "搜索失败"
    return fallback


@mcp.tool()
async def get_note_content(url: str) -> str:
    """获取笔记正文和基础信息，参数 url 要带上 xsec_token。"""
    params = get_nodeid_token(url=url)
    data = await xhs_api.get_note_content(params["note_id"], params["xsec_token"])
    items = data.get("data", {}).get("items", [])
    if not items:
        fallback = await check_cookie()
        if "有效" in fallback:
            return "获取失败"
        return fallback

    note_card = (items[0] or {}).get("note_card") or {}
    interact_info = note_card.get("interact_info", {})
    cover = ""
    if note_card.get("image_list"):
        cover = note_card["image_list"][0].get("url_default", "")
    data_format = ""
    if note_card.get("time"):
        data_format = datetime.fromtimestamp(note_card["time"] / 1000).isoformat()

    result = "标题: %s\n" % note_card.get("title", "")
    result += "作者: %s\n" % note_card.get("user", {}).get("nickname", "")
    result += "发布时间: %s\n" % data_format
    result += "点赞数: %s\n" % interact_info.get("liked_count", "")
    result += "评论数: %s\n" % interact_info.get("comment_count", "")
    result += "收藏数: %s\n" % interact_info.get("collected_count", "")
    result += "链接: %s\n\n" % url
    result += "内容:\n%s\n" % note_card.get("desc", "")
    result += "封面:\n%s" % cover
    return result


@mcp.tool()
async def get_note_comments(url: str) -> str:
    """获取笔记评论，参数 url 要带上 xsec_token。"""
    params = get_nodeid_token(url=url)
    data = await xhs_api.get_note_comments(params["note_id"], params["xsec_token"])
    comments = data.get("data", {}).get("comments", [])
    if comments:
        result = []
        for index, item in enumerate(comments):
            data_format = datetime.fromtimestamp(item["create_time"] / 1000).isoformat()
            result.append(
                "%s. %s（%s）: %s"
                % (index, item.get("user_info", {}).get("nickname", ""), data_format, item.get("content", ""))
            )
        return "\n\n".join(result)

    fallback = await check_cookie()
    if "有效" in fallback:
        return "暂无评论"
    return fallback


@mcp.tool()
async def search_xhs_notes(
    query: str,
    limit: int = 5,
    comment_limit: int = 5,
    include_images: bool = True,
    include_comments: bool = True,
):
    """搜索小红书笔记并返回结构化分析结果。"""
    return await analysis_service.search_notes(
        query=query,
        limit=limit,
        comment_limit=comment_limit,
        include_images=include_images,
        include_comments=include_comments,
    )


@mcp.tool()
async def analyze_xhs_note(
    url: str,
    comment_limit: int = 5,
    include_images: bool = True,
    include_comments: bool = True,
):
    """深度解析单条小红书笔记，包含正文、图片语义和高赞评论。"""
    return await analysis_service.analyze_note(
        url=url,
        comment_limit=comment_limit,
        include_images=include_images,
        include_comments=include_comments,
    )


@mcp.tool()
async def summarize_xhs_search(
    query: str,
    limit: int = 5,
    summary_goal: str = "总结这个话题的共同主题、高频观点和评论区补充",
):
    """搜索并聚合总结多个小红书笔记。"""
    return await analysis_service.summarize_search(
        query=query,
        limit=limit,
        summary_goal=summary_goal,
    )


def build_parser():
    parser = argparse.ArgumentParser()
    parser.add_argument("--type", type=str, default="stdio")
    parser.add_argument("--port", type=int, default=8809)
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    logger.info("mcp run")
    mcp.settings.port = args.port
    mcp.run(transport=args.type)


if __name__ == "__main__":
    main()
