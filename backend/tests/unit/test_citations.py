import pytest

from app.retrieval.generate import parse_citations

IDS = {"S1", "S2"}


@pytest.mark.parametrize(
    ("text", "valid", "unknown"),
    [
        ("a [S1] b", {"S1": [(2, 6)]}, []),
        ("[S1][S2]", {"S1": [(0, 4)], "S2": [(4, 8)]}, []),
        ("[S1, S2]", {"S1": [(0, 8)], "S2": [(0, 8)]}, []),
        ("x [S9]", {}, ["S9"]),
        ("[S] [s1] [S1 [S1; S2]", {}, []),
        ("see `[S1]` code", {}, []),
        ("[S1] and [S1]", {"S1": [(0, 4), (9, 13)]}, []),
        ("", {}, []),
    ],
)
def test_parse_citations(text, valid, unknown):
    """Only well-formed markers outside code spans count; unknown ids become warnings, never citations."""
    got, warnings = parse_citations(text, IDS)
    assert got == valid
    assert [w["source_id"] for w in warnings] == unknown
    assert all(w["code"] == "unknown_source_id" for w in warnings)
