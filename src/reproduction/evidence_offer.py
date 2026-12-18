"""The boundary between replay agreement and scientific evidence.

Agreement is necessary and nowhere near sufficient. This module builds the measurement
a replay-agreed work unit would offer, hands it to the existing admission gate and
reports what the gate decided. It deliberately holds no power to overrule that gate:
a synthetic fixture is declared synthetic, so admission refuses it, and the refusal is
the demonstration that reproducible compute cannot be laundered into a scientific claim.

Admitting real evidence requires real pinned public inputs acquired by `src/sources`
and a validated sandbox or source origin. No agreement verdict substitutes for either.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, Field

from src.provenance import content_hash
from src.science.admission import admit_scientific_evidence
from src.science.models import MeasuredResult
from src.reproduction.models import AgreementVerdict, WorkUnit

AGREEING = frozenset({"REPLAY_EXACT", "REPLAY_TOLERANT"})


class AdmissionOutcome(BaseModel, frozen=True):
    """What the independent admission gate did with a replay-agreed measurement."""

    work_unit_id: str = Field(min_length=1, max_length=200)
    offered: bool
    admitted: bool
    evidence_id: str | None = None
    refusal: str | None = None
    reason: Literal[
        "verdict_not_agreeing", "synthetic_fixture_origin", "admitted", "refused_by_gate"
    ] = "refused_by_gate"


def measurement_for(unit: WorkUnit, verdict: AgreementVerdict, values: Mapping[str, float]) -> MeasuredResult:
    """Build the measurement a replayed work unit would offer, declaring its true origin."""
    return MeasuredResult(
        analysis_id=unit.work_unit_id,
        values=dict(values),
        provenance=(
            f"replay agreement {verdict.verdict} across {verdict.distinct_environments} distinct environments",
            f"pinned manifest {unit.manifest_id}",
            f"kernel {unit.kernel} risk class {unit.risk_class}",
        ),
        # Origin is a fact about the inputs, never a conclusion from the verdict.
        origin="source" if unit.admissible_origin else "synthetic",
        source_refs=tuple(pin.retrieval for pin in unit.inputs) if unit.admissible_origin else (),
        input_sha256=content_hash([pin.sha256 for pin in unit.inputs]),
        analysis_key=unit.manifest_id,
        replication_id=verdict.manifest_id,
        interpretation="exploratory",
        limitations=(
            "Replay agreement is computational reproducibility, not scientific support.",
            "The catalogued conjecture resolves experimentally; no verdict here supports or contradicts it.",
        ),
        diagnostics={
            "verdict": verdict.verdict,
            "max_relative_deviation": verdict.max_relative_deviation,
            "distinct_environments": verdict.distinct_environments,
        },
    )


def offer(unit: WorkUnit, verdict: AgreementVerdict, values: Mapping[str, float]) -> AdmissionOutcome:
    """Offer a replayed measurement to admission and record the gate's decision."""
    if verdict.verdict not in AGREEING:
        return AdmissionOutcome(work_unit_id=unit.work_unit_id, offered=False, admitted=False,
                                reason="verdict_not_agreeing",
                                refusal=f"{verdict.verdict} is not offered for admission")
    measurement = measurement_for(unit, verdict, values)
    try:
        evidence = admit_scientific_evidence(measurement, scope_id=unit.conjecture_id)
    except ValueError as error:
        return AdmissionOutcome(
            work_unit_id=unit.work_unit_id, offered=True, admitted=False, refusal=str(error),
            reason="synthetic_fixture_origin" if not unit.admissible_origin else "refused_by_gate",
        )
    return AdmissionOutcome(work_unit_id=unit.work_unit_id, offered=True, admitted=True,
                            evidence_id=evidence.evidence_id, reason="admitted")
