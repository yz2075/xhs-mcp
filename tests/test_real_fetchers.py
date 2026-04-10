import pytest

from xhs_mcp.fetchers.api_fetcher import ApiFetcher
from xhs_mcp.fetchers.browser_fetcher import (
    _extract_initial_state_json,
    _parse_note_from_initial_state,
    _parse_search_from_initial_state,
)


class _ApiClient:
    async def search_notes(self, query, limit):
        return {
            "data": {
                "items": [
                    {
                        "id": "note-1",
                        "xsec_token": "token-1",
                        "note_card": {
                            "display_title": "标题1",
                            "interact_info": {"liked_count": "99"},
                        },
                    }
                ]
            }
        }

    async def get_note_content(self, note_id, xsec_token):
        return {
            "data": {
                "items": [
                    {
                        "id": note_id,
                        "note_card": {
                            "title": "标题1",
                            "desc": "正文1",
                            "time": 1735689600000,
                            "user": {"nickname": "alice"},
                            "interact_info": {
                                "liked_count": "99",
                                "comment_count": "5",
                                "collected_count": "8",
                            },
                            "image_list": [
                                {"url_default": "https://img/1.jpg", "url_pre": "https://img/pre-1.jpg"}
                            ],
                        },
                    }
                ]
            }
        }

    async def get_note_comments(self, note_id, xsec_token):
        return {
            "data": {
                "comments": [
                    {"content": "普通评论", "like_count": 2, "create_time": 1735689600000, "user_info": {"nickname": "bob"}},
                    {"content": "高赞评论", "like_count": 20, "create_time": 1735689600000, "user_info": {"nickname": "carol"}},
                ]
            }
        }


@pytest.mark.asyncio
async def test_api_fetcher_normalizes_search_and_note_detail():
    fetcher = ApiFetcher(_ApiClient())

    search_result = await fetcher.search_notes("AI", 5)
    assert search_result.notes[0]["url"].endswith("xsec_token=token-1")

    detail = await fetcher.fetch_note_detail(
        "https://www.xiaohongshu.com/explore/note-1?xsec_token=token-1",
        comment_limit=1,
    )
    assert detail.title == "标题1"
    assert detail.images[0]["url"] == "https://img/1.jpg"
    assert detail.top_comments[0]["content"] == "高赞评论"


def test_extract_initial_state_json_handles_undefined_literals():
    html = '<script>window.__INITIAL_STATE__={"note":{"value":undefined,"ok":true}}</script>'

    state = _extract_initial_state_json(html)

    assert state["note"]["value"] is None
    assert state["note"]["ok"] is True


def test_parse_search_from_initial_state_reads_search_cards():
    state = {
        "search": {
            "notes": [
                {
                    "id": "note-1",
                    "xsecToken": "token-1",
                    "noteCard": {
                        "displayTitle": "AI实习日常",
                        "user": {"nickname": "alice"},
                        "interactInfo": {"likedCount": "88"},
                    },
                },
                {
                    "note": {
                        "id": "note-2",
                        "xsecToken": "token-2",
                        "displayTitle": "算法实习避坑",
                        "user": {"nickname": "bob"},
                        "interactInfo": {"likedCount": "66"},
                    }
                },
            ]
        }
    }

    results = _parse_search_from_initial_state(state, query="AI实习", limit=5)

    assert results.query == "AI实习"
    assert results.notes[0]["title"] == "AI实习日常"
    assert results.notes[0]["author"] == "alice"
    assert results.notes[0]["url"].endswith("xsec_token=token-1")
    assert results.notes[1]["title"] == "算法实习避坑"


def test_parse_note_from_initial_state_reads_title_text_and_images():
    state = {
        "note": {
            "noteDetailMap": {
                "note-1": {
                    "note": {
                        "title": "标题1",
                        "desc": "正文1",
                        "time": 1735689600000,
                        "user": {"nickname": "alice"},
                        "imageList": [
                            {"urlDefault": "https://img/1.jpg", "urlPre": "https://img/pre-1.jpg"}
                        ],
                        "interactInfo": {
                            "likedCount": "10",
                            "commentCount": "3",
                            "collectedCount": "4",
                        },
                    }
                }
            }
        }
    }

    payload = _parse_note_from_initial_state(
        state=state,
        note_id="note-1",
        url="https://www.xiaohongshu.com/explore/note-1?xsec_token=token-1",
    )

    assert payload.title == "标题1"
    assert payload.text_content == "正文1"
    assert payload.images[0]["url"] == "https://img/1.jpg"
