"""Trusted synthetic case scopes used by planning and commit-time revalidation."""
from dataclasses import dataclass

from gamis.aggregation.gating import ClaimType


@dataclass(frozen=True)
class CaseSpec:
    case_id: str
    host: str
    indicator: str
    planned: bool
    subject: str
    claim_type: ClaimType = ClaimType.LOGIN
    premise_sources: tuple[str, ...] = ()


CASES = {
    "INV-001": CaseSpec("INV-001", "web-01", "203.0.113.50", planned=False, subject="admin@web-01"),
    "ENG-07": CaseSpec("ENG-07", "ws-07", "203.0.113.61", planned=True, subject="erin@ws-07"),
    "ENG-08": CaseSpec("ENG-08", "ws-08", "203.0.113.62", planned=True, subject="frank@ws-08"),
    "ENG-09": CaseSpec("ENG-09", "ws-08", "203.0.113.62", planned=True, subject="frank@ws-08",
                       premise_sources=("ckpt", "fwd")),
    "ENG-10": CaseSpec("ENG-10", "ws-08", "203.0.113.62", planned=True, subject="frank@ws-08",
                       premise_sources=("idp",)),
}
