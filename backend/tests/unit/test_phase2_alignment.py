"""Hand-labeled outcomes for the bounded proposition comparator."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from gamis.aggregation.alignment import classify


@pytest.mark.parametrize(("left", "right", "left_ids", "right_ids", "expected"), [
    ("Alice was logged in.", " ALICE was logged in!", ("a",), ("a",), "AGREEMENT"),
    ("Alice was logged in.", "Alice was logged in", ("a",), ("b",), "PARTIAL_AGREEMENT"),
    ("Alice was logged in.", "Alice was not logged in", ("a",), ("b",), "DIRECT_CONTRADICTION"),
    ("Alice was logged in.", "Alice was not logged in", ("a",), ("later",), "CONTEXT_DIFFERENCE"),
    ("Alice was logged in.", "Alice was not logged in", ("a",), (), "INSUFFICIENT_EVIDENCE"),
    ("Alice was logged in.", "Bob was logged in", ("a",), ("b",), "UNRELATED"),
])
def test_worker_proposition_labels(left, right, left_ids, right_ids, expected):
    def observed(hour):
        return SimpleNamespace(content={"host": "ws-08"}, timestamp=datetime(2026, 1, 13, hour, tzinfo=timezone.utc))

    def claim(text, ids):
        return SimpleNamespace(description=text, supporting_evidence_ids=ids, contradicting_evidence_ids=())

    assert classify(claim(left, left_ids), claim(right, right_ids),
                    {"a": observed(8), "b": observed(8), "later": observed(13)}) == expected
