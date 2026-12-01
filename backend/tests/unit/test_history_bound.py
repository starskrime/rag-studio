from app.retrieval.context import bound_history

H = [
    {"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}" + "x" * 8}
    for i in range(6)
]


def test_bound_history_turns_and_tokens(byte_encoding):
    """Turns cap keeps the newest messages, the token cap drops the oldest, zero turns gives empty."""
    assert bound_history(H, 0, 1000) == []
    assert bound_history(H, 1, 1000) == H[-2:]
    assert bound_history(H, 10, 1000) == H
    assert bound_history(H, 2, 22) == H[-2:]  # 11 tokens per message
    assert bound_history(H, 2, 5) == []
