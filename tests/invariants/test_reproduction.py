"""Behavioral checks for distributed reproduction: agreement, attribution, admission.

These exercise observable outcomes and invariants. The decisive one is that a
replay-agreed measurement built on fixtures is refused by the existing admission gate:
reproducible compute must not be able to become scientific evidence on its own.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from src.reproduction import agreement
from src.reproduction.adversarial import adjudicate
from src.reproduction.catalog import BOUNDARY_SPEC, SPECS, build_unit, build_work_units
from src.reproduction.evidence_offer import measurement_for, offer
from src.reproduction.kernels import KERNELS, percent_identity
from src.reproduction.ledger import AttributionLedger, LedgerRejection, entry_identity
from src.reproduction.models import (
    AttributionEntry, EnvironmentFingerprint, FalsificationClaim, InputPin, ReplayReceipt,
    TolerancePolicy, WorkUnit,
)
from src.reproduction.worker import run_job
from src.science.admission import admit_scientific_evidence


def fingerprint(label: str, numpy_version: str = "2.5.3") -> EnvironmentFingerprint:
    return EnvironmentFingerprint(
        python_version="3.13.1", numpy_version=numpy_version, blas_name="scipy-openblas",
        blas_version="0.3.34", coretype_requested=label, threads="OPENBLAS_NUM_THREADS=1",
        machine="x86_64", system="Linux",
    )


def work_unit(origin: str = "synthetic_fixture", *, absolute: float = 0.0, relative: float = 0.0,
              params: dict | None = None, digest: str | None = None) -> WorkUnit:
    return WorkUnit(
        work_unit_id="WU-TEST", conjecture_id="CJ-TEST", kernel="profile_logodds",
        risk_class="blas_reduction", reproduces="a test contract",
        inputs=(InputPin(name="profile", sha256=(digest or "a" * 64), byte_length=128,
                         origin=origin, retrieval="pinned test input"),),
        params=params or {"threshold": 1.0},
        tolerance=TolerancePolicy(absolute=absolute, relative=relative, minimum_replicas=3,
                                  justification="declared for this test"),
    )


def receipt(unit: WorkUnit, contributor: str, label: str, values: dict[str, float]) -> ReplayReceipt:
    return ReplayReceipt(work_unit_id=unit.work_unit_id, manifest_id=unit.manifest_id,
                         contributor_id=contributor, environment=fingerprint(label), values=values)


def three_receipts(unit: WorkUnit, values: list[dict[str, float]]) -> list[ReplayReceipt]:
    labels = ("Haswell", "Nehalem", "Katmai")
    return [receipt(unit, f"volunteer-{index}", labels[index], value) for index, value in enumerate(values)]


# --- agreement policy -------------------------------------------------------------

def test_identical_values_across_three_environments_agree_exactly():
    unit = work_unit()
    verdict = agreement.evaluate(unit, three_receipts(unit, [{"score_sum": 2.5}] * 3))
    assert verdict.verdict == "REPLAY_EXACT"
    assert verdict.max_absolute_deviation == 0.0 and verdict.distinct_environments == 3


def test_too_few_distinct_environments_yields_insufficient_not_agreement():
    unit = work_unit()
    pair = three_receipts(unit, [{"score_sum": 2.5}] * 2)
    verdict = agreement.evaluate(unit, pair)
    assert verdict.verdict == "REPLAY_INSUFFICIENT"
    assert verdict.disagreeing_keys == ()


def test_repeated_receipts_from_one_environment_do_not_manufacture_agreement():
    unit = work_unit()
    same = [receipt(unit, f"volunteer-{index}", "Haswell", {"score_sum": 2.5}) for index in range(5)]
    assert agreement.evaluate(unit, same).verdict == "REPLAY_INSUFFICIENT"


def test_any_deviation_fails_a_zero_tolerance_unit():
    unit = work_unit(absolute=0.0, relative=0.0)
    receipts = three_receipts(unit, [{"score_sum": 2.5}, {"score_sum": 2.5}, {"score_sum": 2.5000000000001}])
    verdict = agreement.evaluate(unit, receipts)
    assert verdict.verdict == "REPLAY_UNSTABLE"
    assert verdict.disagreeing_keys == ("score_sum",)


def test_small_deviation_inside_a_declared_tolerance_is_tolerant():
    unit = work_unit(relative=1e-9)
    receipts = three_receipts(unit, [{"score_sum": 2.5}, {"score_sum": 2.5}, {"score_sum": 2.5 + 1e-12}])
    verdict = agreement.evaluate(unit, receipts)
    assert verdict.verdict == "REPLAY_TOLERANT"
    assert verdict.max_relative_deviation > 0.0 and verdict.disagreeing_keys == ()


def test_non_identifiable_values_are_excluded_rather_than_called_unstable():
    unit = work_unit(absolute=0.0, relative=0.0)
    receipts = three_receipts(unit, [
        {"trace": 4.0, "leading_component_0": 0.7},
        {"trace": 4.0, "leading_component_0": -0.7},
        {"trace": 4.0, "leading_component_0": 0.7},
    ])
    verdict = agreement.evaluate(unit, receipts)
    assert verdict.verdict == "REPLAY_EXACT"
    assert "leading_component_0" in verdict.excluded_keys
    assert verdict.compared_keys == ("trace",)


def test_agreement_refuses_receipts_pinned_to_another_manifest():
    unit = work_unit()
    other = work_unit(params={"threshold": 2.0})
    receipts = three_receipts(unit, [{"score_sum": 1.0}] * 3)
    with pytest.raises(ValueError, match="one exact pinned work unit"):
        agreement.evaluate(other, receipts)


def test_consensus_reports_the_median_replica_value():
    unit = work_unit(relative=1.0)
    receipts = three_receipts(unit, [{"score_sum": 1.0}, {"score_sum": 3.0}, {"score_sum": 2.0}])
    assert agreement.consensus(receipts, ("score_sum",)) == {"score_sum": 2.0}


# --- non-transferable attribution -------------------------------------------------

def test_credit_is_bound_to_the_contributor_that_produced_the_receipt():
    unit = work_unit(relative=1e-9)
    receipts = three_receipts(unit, [{"score_sum": 2.5}] * 3)
    verdict = agreement.evaluate(unit, receipts)
    ledger = AttributionLedger()
    entry = ledger.record(receipts[0], verdict, "replication")
    assert entry.contributor_id == receipts[0].contributor_id
    assert entry.transferable is False
    assert ledger.credit("volunteer-0")["replication"] == 1
    assert ledger.credit("volunteer-1")["replication"] == 0


def test_ledger_exposes_no_way_to_move_or_spend_credit():
    ledger = AttributionLedger()
    for forbidden in ("transfer", "send", "spend", "debit", "burn", "assign"):
        assert not hasattr(ledger, forbidden)


def test_unstable_verdict_earns_no_replication_credit():
    unit = work_unit(absolute=0.0, relative=0.0)
    receipts = three_receipts(unit, [{"score_sum": 1.0}, {"score_sum": 1.0}, {"score_sum": 2.0}])
    verdict = agreement.evaluate(unit, receipts)
    with pytest.raises(LedgerRejection, match="no reproduction credit"):
        AttributionLedger().record(receipts[0], verdict, "replication")


def test_insufficient_verdict_earns_no_replication_credit():
    unit = work_unit()
    receipts = three_receipts(unit, [{"score_sum": 1.0}] * 2)
    verdict = agreement.evaluate(unit, receipts)
    with pytest.raises(LedgerRejection, match="no reproduction credit"):
        AttributionLedger().record(receipts[0], verdict, "replication")


def test_same_receipt_and_kind_cannot_be_credited_twice():
    unit = work_unit(relative=1e-9)
    receipts = three_receipts(unit, [{"score_sum": 2.5}] * 3)
    verdict = agreement.evaluate(unit, receipts)
    ledger = AttributionLedger()
    ledger.record(receipts[0], verdict, "replication")
    with pytest.raises(LedgerRejection, match="already recorded"):
        ledger.record(receipts[0], verdict, "replication")


def test_tampered_attribution_identity_is_refused_on_load():
    forged = AttributionEntry(
        entry_id=entry_identity("volunteer-0", "WU-TEST", "b" * 64, "replication"),
        contributor_id="volunteer-9", work_unit_id="WU-TEST", receipt_id="b" * 64,
        kind="replication", verdict="REPLAY_EXACT",
    )
    with pytest.raises(LedgerRejection, match="does not match its content"):
        AttributionLedger((forged,))


def test_ledger_round_trip_preserves_standings(tmp_path: Path):
    unit = work_unit(relative=1e-9)
    receipts = three_receipts(unit, [{"score_sum": 2.5}] * 3)
    verdict = agreement.evaluate(unit, receipts)
    ledger = AttributionLedger()
    for item in receipts:
        ledger.record(item, verdict, "replication")
    path = tmp_path / "attribution.json"
    ledger.save(path)
    assert AttributionLedger.load(path).standings() == ledger.standings()


# --- the admission boundary -------------------------------------------------------

def test_fixture_backed_replay_is_refused_by_the_admission_gate():
    unit = work_unit(origin="synthetic_fixture", relative=1e-9)
    receipts = three_receipts(unit, [{"score_sum": 2.5}] * 3)
    verdict = agreement.evaluate(unit, receipts)
    outcome = offer(unit, verdict, {"score_sum": 2.5})
    assert outcome.offered is True and outcome.admitted is False
    assert outcome.reason == "synthetic_fixture_origin"
    assert outcome.evidence_id is None and outcome.refusal


def test_fixture_measurement_declares_synthetic_origin_and_no_source_refs():
    unit = work_unit(origin="synthetic_fixture", relative=1e-9)
    receipts = three_receipts(unit, [{"score_sum": 2.5}] * 3)
    measurement = measurement_for(unit, agreement.evaluate(unit, receipts), {"score_sum": 2.5})
    assert measurement.origin == "synthetic" and measurement.source_refs == ()
    with pytest.raises(ValueError):
        admit_scientific_evidence(measurement)


def test_source_backed_replay_can_be_admitted_through_the_existing_gate():
    unit = work_unit(origin="source", relative=1e-9)
    receipts = three_receipts(unit, [{"score_sum": 2.5}] * 3)
    verdict = agreement.evaluate(unit, receipts)
    outcome = offer(unit, verdict, {"score_sum": 2.5})
    assert outcome.admitted is True and outcome.reason == "admitted" and outcome.evidence_id


def test_disagreeing_replay_is_never_offered_for_admission():
    unit = work_unit(origin="source", absolute=0.0, relative=0.0)
    receipts = three_receipts(unit, [{"score_sum": 1.0}, {"score_sum": 1.0}, {"score_sum": 9.0}])
    outcome = offer(unit, agreement.evaluate(unit, receipts), {"score_sum": 1.0})
    assert outcome.offered is False and outcome.reason == "verdict_not_agreeing"


# --- pinned execution -------------------------------------------------------------

def test_worker_refuses_an_input_whose_bytes_no_longer_match_its_pin(tmp_path: Path):
    path = tmp_path / "sequence_a.npy"
    np.save(path, np.arange(4, dtype=np.int64), allow_pickle=False)
    job = {
        "work_unit_id": "WU-TEST", "kernel": "percent_identity",
        "params": {"match": 1, "mismatch": -1, "gap": -2},
        "inputs": {"sequence_a": {"path": str(path), "sha256": "0" * 64},
                   "sequence_b": {"path": str(path), "sha256": "0" * 64}},
    }
    with pytest.raises(ValueError, match="does not match its manifest digest"):
        run_job(job)


def test_worker_refuses_an_unknown_kernel():
    with pytest.raises(ValueError, match="unknown reproduction kernel"):
        run_job({"work_unit_id": "WU-TEST", "kernel": "not_a_kernel", "params": {}, "inputs": {}})


def test_work_unit_rejects_duplicate_input_names():
    pin = InputPin(name="profile", sha256="a" * 64, byte_length=8, origin="source", retrieval="x")
    with pytest.raises(ValueError, match="distinct names"):
        WorkUnit(work_unit_id="WU", conjecture_id="CJ", kernel="profile_logodds",
                 risk_class="blas_reduction", reproduces="r", inputs=(pin, pin),
                 tolerance=TolerancePolicy(absolute=0.0, relative=0.0, minimum_replicas=3, justification="j"))


def test_catalog_work_units_pin_every_input_by_content(tmp_path: Path):
    units, paths = build_work_units(tmp_path)
    assert len(units) == len(SPECS)
    for unit in units:
        assert unit.admissible_origin is False  # fixtures, so never admissible
        for pin in unit.inputs:
            assert len(pin.sha256) == 64 and pin.byte_length > 0
            assert paths[unit.work_unit_id][pin.name].exists()


def test_every_catalog_kernel_replays_identically_in_one_process(tmp_path: Path):
    units, paths = build_work_units(tmp_path)
    for unit in units:
        inputs = {name: np.load(path, allow_pickle=False) for name, path in paths[unit.work_unit_id].items()}
        first = KERNELS[unit.kernel](inputs, unit.params)
        second = KERNELS[unit.kernel](inputs, unit.params)
        assert first == second and first


def test_percent_identity_matches_a_hand_checked_alignment():
    identical = percent_identity({"sequence_a": np.array([0, 1]), "sequence_b": np.array([0, 1])},
                                 {"match": 1, "mismatch": -1, "gap": -2})
    assert identical["alignment_score"] == 2
    assert identical["identity_count"] == 2 and identical["aligned_columns"] == 2
    assert identical["identity_percent"] == 100.0 and identical["gap_columns"] == 0

    gapped = percent_identity({"sequence_a": np.array([0, 1]), "sequence_b": np.array([0])},
                              {"match": 1, "mismatch": -1, "gap": -2})
    assert gapped["identity_count"] == 1 and gapped["gap_columns"] == 1
    assert gapped["aligned_columns"] == 2 and gapped["identity_percent"] == 50.0


# --- adversarial validation --------------------------------------------------------

def boundary_claim(tmp_path: Path) -> tuple[FalsificationClaim, WorkUnit]:
    challenged, _ = build_unit(SPECS[1], tmp_path)
    counter, _ = build_unit(BOUNDARY_SPEC, tmp_path)
    claim = FalsificationClaim(
        claim_id="FC-TEST", challenged_work_unit_id=challenged.work_unit_id,
        challenged_manifest_id=challenged.manifest_id, contributor_id="volunteer-0",
        mechanism="parameter_sensitivity", argument="a boundary threshold breaks the discrete count",
        counter_work_unit=counter,
    )
    return claim, challenged


def test_parameter_sensitivity_is_upheld_when_the_counter_replay_is_unstable(tmp_path: Path):
    claim, challenged = boundary_claim(tmp_path)
    counter = claim.counter_work_unit
    accepted = agreement.evaluate(challenged, three_receipts(challenged, [{"assigned_count": 200.0}] * 3))
    broken = agreement.evaluate(counter, three_receipts(counter, [
        {"assigned_count": 132.0}, {"assigned_count": 131.0}, {"assigned_count": 131.0}]))
    assert broken.verdict == "REPLAY_UNSTABLE"
    decided, decision = adjudicate(claim, challenged, accepted, broken,
                                  {"assigned_count": 200.0}, {"assigned_count": 131.0})
    assert decision.outcome == "upheld" and decision.credited is True
    assert decided.outcome == "upheld" and decided.counter_verdict == broken
    assert "assigned_count" in decision.decisive_keys


def test_falsification_credit_survives_an_unstable_counter_verdict(tmp_path: Path):
    claim, _ = boundary_claim(tmp_path)
    counter = claim.counter_work_unit
    broken = agreement.evaluate(counter, three_receipts(counter, [
        {"assigned_count": 132.0}, {"assigned_count": 131.0}, {"assigned_count": 131.0}]))
    receipts = three_receipts(counter, [{"assigned_count": 132.0}] * 3)
    entry = AttributionLedger().record(receipts[0], broken, "falsification")
    assert entry.kind == "falsification" and entry.verdict == "REPLAY_UNSTABLE"


def test_statement_mismatch_is_referred_to_review_rather_than_auto_upheld(tmp_path: Path):
    claim, challenged = boundary_claim(tmp_path)
    claim = claim.model_copy(update={"mechanism": "statement_mismatch"})
    counter = claim.counter_work_unit
    accepted = agreement.evaluate(challenged, three_receipts(challenged, [{"assigned_count": 200.0}] * 3))
    replayed = agreement.evaluate(counter, three_receipts(counter, [{"assigned_count": 131.0}] * 3))
    _, decision = adjudicate(claim, challenged, accepted, replayed,
                             {"assigned_count": 200.0}, {"assigned_count": 131.0})
    assert decision.outcome == "referred_to_review" and decision.credited is False


def test_a_decided_challenge_requires_its_own_replayed_verdict(tmp_path: Path):
    claim, _ = boundary_claim(tmp_path)
    with pytest.raises(ValueError, match="exact replayed verdict"):
        FalsificationClaim.model_validate(claim.model_dump() | {"outcome": "upheld"})


def test_a_decided_challenge_requires_the_verdict_for_its_own_counter_unit(tmp_path: Path):
    claim, challenged = boundary_claim(tmp_path)
    foreign = agreement.evaluate(challenged, three_receipts(challenged, [{"assigned_count": 1.0}] * 3))
    with pytest.raises(ValueError, match="exact replayed verdict"):
        FalsificationClaim.model_validate(claim.model_dump() | {
            "outcome": "upheld", "counter_verdict": foreign.model_dump()})


def test_submitted_challenge_cannot_carry_a_verdict(tmp_path: Path):
    claim, challenged = boundary_claim(tmp_path)
    verdict = agreement.evaluate(challenged, three_receipts(challenged, [{"assigned_count": 1.0}] * 3))
    with pytest.raises(ValueError, match="has not yet been replayed"):
        FalsificationClaim.model_validate(claim.model_dump() | {"counter_verdict": verdict.model_dump()})
