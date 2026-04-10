from xhs_mcp.models import ApiNoteSearchResult, NoteUrlParts
from xhs_mcp.urls import parse_note_url


def test_parse_note_url_extracts_note_id_and_xsec_token():
    parts = parse_note_url(
        "https://www.xiaohongshu.com/explore/69cb318c000000001a02b947"
        "?xsec_token=CBS_lPXiXQ8Fy95rsIl0sxVpH9pcuCBa-sfc4bsLac0xU="
        "&xsec_source=pc_feed"
    )

    assert parts == NoteUrlParts(
        note_id="69cb318c000000001a02b947",
        xsec_token="CBS_lPXiXQ8Fy95rsIl0sxVpH9pcuCBa-sfc4bsLac0xU=",
    )


def test_search_result_builds_explore_url():
    result = ApiNoteSearchResult(
        note_id="69cb318c000000001a02b947",
        xsec_token="token-123",
        title="标题",
        liked_count="123",
    )

    assert (
        result.url
        == "https://www.xiaohongshu.com/explore/69cb318c000000001a02b947?xsec_token=token-123"
    )
