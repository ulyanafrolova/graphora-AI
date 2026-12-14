"""The agents use search_code for a question without a name (specs/023-semantic-search US1, T023). The model is
scripted and the store is in memory."""

from graphora.agents import ask
from graphora.agents.claims import ClaimItem, ClaimsReply
from scripted_model import call, scripted
from search_helpers import served_fixture


def test_explorer_searches_and_the_definition_becomes_a_fact():
    served, _, _ = served_fixture()
    model, script = scripted(
        call("search_code", query="where are passwords hashed"),
        "MODEL TEXT: hash_password in app/auth/passwords.py, c1",
        "MODEL TEXT: no tools",
        ClaimsReply(claims=[ClaimItem(statement="MODEL TEXT", cite="c1")]),
        "MODEL TEXT summary",
    )
    run = ask("Where are passwords hashed?", served, model=model)
    tools = [e for e in run.trace if e.kind == "tool_call"]
    assert tools[0].tool == "search_code" and tools[0].citation_ids
    assert "search_code" in script.calls[0][2]  # offered to the Explorer
    facts = run.answer.facts
    assert facts and facts[0].claim.kind == "definition"
    assert (facts[0].claim.path, facts[0].claim.symbol) == ("app/auth/passwords.py", "hash_password")
