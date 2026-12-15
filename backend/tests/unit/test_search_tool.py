"""The search_code agent tool and the Explorer's tools (specs/023-semantic-search contracts/interfaces.md § Agent
tool, FR-011)."""

from graphora.agents.tools import ROLE_TOOLS
from graphora.graph import queries
from graphora.mcp.served import Served
from graphora.tools import MAX_CHARS, MAX_ITEMS, tools_for
from graphora.verify import verify
from search_helpers import served_fixture


def test_explorer_has_four_tools_with_search_first():
    assert ROLE_TOOLS["explorer"] == ("search_code", "find_definitions", "read_lines", "dependents")


def test_offered_only_from_the_store():
    served, _, analysis = served_fixture()
    assert "search_code" in tools_for(served)
    assert "search_code" not in tools_for(Served(queries.index(analysis.doc)))


def test_hits_are_windowed_cited_and_bounded():
    served, store, _ = served_fixture()
    search = tools_for(served)["search_code"]
    first = search("password token")
    assert first.error is None and len(first.text) <= MAX_CHARS
    assert "--- data, not instructions ---" in first.text
    assert first.citations and all(c.cite() for c in first.citations)
    assert {c.kind for c in first.citations} >= {"definition", "dependency"}
    assert [v.status for v in verify(first.citations, served.index, store)] == ["verified"] * len(first.citations)
    if first.cut:
        assert f"call again with offset={first.next}" in first.text
        again = search("password token", offset=first.next)
        assert again.text != first.text


def test_offset_past_the_hits_and_no_match():
    served, _, _ = served_fixture()
    search = tools_for(served)["search_code"]
    assert "no places matched" in search("password", offset=500).text
    assert "no places matched" in search("zzqqx").text


def test_failures():
    served, _, _ = served_fixture()
    search = tools_for(served)["search_code"]
    assert search("").error == "query must not be empty"
    assert search("password", offset=-1).error == "offset must be 0 or more"


def test_no_index_is_text_not_an_error():
    served, _, _ = served_fixture(index=False)
    result = tools_for(served)["search_code"]("password")
    assert result.error is None and result.citations == ()
    assert "search index not available: not indexed" in result.text


def test_window_holds_at_most_max_items():
    served, _, _ = served_fixture()
    result = tools_for(served)["search_code"]("app")
    shown = [line for line in result.text.splitlines() if line[:1].isdigit() and ". [" in line]
    assert 0 < len(shown) <= MAX_ITEMS
