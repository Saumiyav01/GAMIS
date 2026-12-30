"""Schedule counterevidence: does a trusted change-schedule record explain the activity a claim relies on?

Uses only trusted structured fields (``host``, ``timestamp``, ``window_start``, ``window_end``), never message
text, so injected wording in a record cannot create or hide a conflict.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterable, Mapping

SCHEDULE_EVENT = "change_scheduled"


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def schedule_conflicts(support: Iterable[Mapping], records: Iterable[Mapping]) -> tuple[str, ...]:
    """Ids of change-schedule records whose window covers the host and time of any supporting record."""
    support = [r for r in support if r.get("timestamp") and r.get("host")]
    out = []
    for rec in records:
        if rec.get("event_type") != SCHEDULE_EVENT or not rec.get("window_start") or not rec.get("window_end"):
            continue
        start, end = _ts(rec["window_start"]), _ts(rec["window_end"])
        if any(s["host"] == rec.get("host") and start <= _ts(s["timestamp"]) < end for s in support):
            out.append(str(rec["id"]))
    return tuple(out)
