"""Six gating cases over the ENG-07 seed, plus trust-boundary and claim-type enforcement."""
import pytest

from gamis.aggregation.gating import (ClaimType, EvidenceRecord, GatingInputError, GatingPolicy, TypedClaim,
                                      evaluate, records_from_seed)
from gamis.evaluation.loader import load_all

ALL = records_from_seed(e for e in load_all()["logs"] if e["id"] >= "L-015")


def read(*ids):
    return {i: ALL[i] for i in ids}


def claim(ctype, support, against=()):
    return TypedClaim.from_model_output({"claim_id": "C1", "claim_type": ctype, "subject": "erin@ws-07",
                                         "supporting_evidence_ids": list(support),
                                         "contradicting_evidence_ids": list(against)})


def test_1_copied_logs_collapse_into_one_family():
    d = evaluate(claim("login", ["L-015", "L-016", "L-017"]), read("L-015", "L-016", "L-017"))
    assert (d.k, d.families, d.eligible) == (1, ("idp",), False)
    assert "insufficient_independent_families" in d.deficits


def test_2_two_independent_witnessed_families_clear_the_check():
    d = evaluate(claim("login", ["L-015", "L-018"]), read("L-015", "L-018", "L-020"))
    assert (d.k, d.families, d.eligible, d.deficits) == (2, ("edr", "idp"), True, ())


def test_3_counterevidence_withholds_even_when_k_is_met():
    d = evaluate(claim("login", ["L-015", "L-018"], against=["L-019"]),
                 read("L-015", "L-018", "L-019", "L-020"))
    assert d.k == 2 and not d.eligible
    assert d.contradictions == ("L-019",) and "unresolved_counterevidence" in d.deficits


def test_4_missing_acquisition_witness_drops_the_family():
    d = evaluate(claim("login", ["L-015", "L-018"]), read("L-015", "L-018"))  # receipt L-020 not read
    assert (d.k, d.unwitnessed_families, d.eligible) == (1, ("edr",), False)
    assert "missing_acquisition_witness" in d.deficits


def test_5_underdetermined_reports_both_deficits():
    d = evaluate(claim("program", ["L-021"]), read("L-021"))
    assert not d.eligible and d.k == 0
    assert set(d.deficits) == {"insufficient_independent_families", "missing_acquisition_witness"}


def test_6_unknown_ancestry_is_never_counted():
    unknown = EvidenceRecord.from_trusted({"id": "L-900", "event_type": "login_success"})
    d = evaluate(claim("login", ["L-015", "L-900"]), {**read("L-015"), "L-900": unknown})
    assert (d.k, d.unknown_ancestry, d.eligible) == (1, ("L-900",), False)


def test_receipts_never_count_toward_k_and_empty_support_is_rejected():
    with pytest.raises(GatingInputError):
        TypedClaim.from_model_output({"claim_type": "login", "subject": "x", "supporting_evidence_ids": []})
    d = evaluate(claim("login", ["L-015", "L-020"]), read("L-015", "L-020"))
    assert d.k == 1 and d.type_mismatch == ("L-020",)


def test_witness_must_come_from_a_different_family():
    self_receipt = EvidenceRecord.from_trusted({"id": "R", "event_type": "collection_receipt", "source": "edr",
                                                "depends_on": [], "witnesses": ["L-018"]})
    d = evaluate(claim("login", ["L-015", "L-018"]), {**read("L-015", "L-018"), "R": self_receipt})
    assert d.k == 1 and d.unwitnessed_families == ("edr",)


def test_policy_min_families_is_configurable():
    d = evaluate(claim("login", ["L-015"]), read("L-015"), GatingPolicy(min_families=1))
    assert d.eligible


@pytest.mark.parametrize("bad", ["free text", "Login", "", None, "network"])
def test_claim_type_must_be_fixed(bad):
    with pytest.raises(GatingInputError):
        TypedClaim.from_model_output({"claim_type": bad, "subject": "x", "supporting_evidence_ids": ["L-015"]})


def test_claim_type_enum_is_exactly_login_and_program():
    assert {t.value for t in ClaimType} == {"login", "program"}


@pytest.mark.parametrize("field,value", [("source", "edr"), ("depends_on", []), ("requires_witness", False),
                                         ("witnesses", ["L-018"])])
def test_model_output_cannot_supply_lineage(field, value):
    with pytest.raises(GatingInputError, match="lineage"):
        TypedClaim.from_model_output({"claim_type": "login", "subject": "x",
                                      "supporting_evidence_ids": ["L-015"], field: value})


def test_unknown_evidence_id_is_an_input_error():
    with pytest.raises(GatingInputError):
        evaluate(claim("login", ["L-015", "L-404"]), read("L-015"))


def test_program_claim_rejects_login_events():
    d = evaluate(claim("program", ["L-015"]), read("L-015"))
    assert d.type_mismatch == ("L-015",) and not d.eligible
