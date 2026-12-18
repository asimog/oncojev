"""Adversarial validation: paid attention for breaking an accepted reproduction.

Confirmation is cheap to fake and expensive to check; falsification is the opposite,
and nobody funds it. This owner makes a challenge a first-class, replayable object so
that breaking a finding earns the same kind of credit as producing one.

A challenge must carry its own pinned work unit and its own agreement verdict. Prose
cannot retire a finding, an undemonstrated challenge is recorded without credit, and
the one mechanism that is not computationally decidable — whether the computation
tests the quoted statement at all — is routed to review rather than auto-upheld here.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, Field

from src.reproduction.models import AgreementVerdict, FalsificationClaim, WorkUnit

AGREEING = frozenset({"REPLAY_EXACT", "REPLAY_TOLERANT"})


class BountyDecision(BaseModel, frozen=True):
    """Why a challenge was upheld or not, with the comparison it turned on."""

    claim_id: str = Field(min_length=1, max_length=200)
    outcome: Literal["upheld", "not_demonstrated", "referred_to_review"]
    mechanism: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=600)
    decisive_keys: tuple[str, ...] = ()
    credited: bool = False


def _diverging(challenged: Mapping[str, float], counter: Mapping[str, float], unit: WorkUnit) -> tuple[str, ...]:
    """Compared keys whose counter value leaves the challenged value's declared tolerance."""
    diverging: list[str] = []
    for key, value in challenged.items():
        if key not in counter:
            continue
        spread = abs(counter[key] - value)
        magnitude = max(abs(value), abs(counter[key]))
        relative = spread / magnitude if magnitude else 0.0
        if spread > unit.tolerance.absolute and relative > unit.tolerance.relative:
            diverging.append(key)
    return tuple(sorted(diverging))


def adjudicate(
    claim: FalsificationClaim,
    challenged_unit: WorkUnit,
    challenged_verdict: AgreementVerdict,
    counter_verdict: AgreementVerdict,
    challenged_values: Mapping[str, float],
    counter_values: Mapping[str, float],
) -> tuple[FalsificationClaim, BountyDecision]:
    """Decide one challenge against the accepted verdict it names."""
    if challenged_verdict.work_unit_id != claim.challenged_work_unit_id:
        raise ValueError("a challenge must be adjudicated against the verdict it names")
    if challenged_unit.work_unit_id != claim.challenged_work_unit_id:
        raise ValueError("a challenge must name the work unit it attacks")
    if counter_verdict.work_unit_id != claim.counter_work_unit.work_unit_id:
        raise ValueError("a challenge requires its own exact replayed verdict")

    unit = claim.counter_work_unit
    diverging = _diverging(challenged_values, counter_values, unit)
    matching = tuple(sorted((set(challenged_values) & set(counter_values)) - set(diverging)))
    pins = {pin.name: pin.sha256 for pin in challenged_unit.inputs}
    counter_pins = {pin.name: pin.sha256 for pin in unit.inputs}
    same_manifest = claim.challenged_manifest_id == unit.manifest_id
    same_pins = pins == counter_pins
    same_params = challenged_unit.params == unit.params and challenged_unit.kernel == unit.kernel

    if claim.mechanism == "statement_mismatch":
        outcome: Literal["upheld", "not_demonstrated", "referred_to_review"] = "referred_to_review"
        reason = "Whether a computation tests the quoted statement is not decidable here; a reviewer owns it."
        decisive: tuple[str, ...] = ()
    elif claim.mechanism == "environment_dependence":
        upheld = same_manifest and counter_verdict.verdict == "REPLAY_UNSTABLE"
        outcome = "upheld" if upheld else "not_demonstrated"
        reason = (
            "A wider replica set on the same pinned manifest fails the declared tolerance, so the accepted "
            "agreement was an artifact of a narrow environment set."
            if upheld else
            "The challenge did not show the same pinned manifest diverging across a wider replica set."
        )
        decisive = counter_verdict.disagreeing_keys
    elif claim.mechanism == "input_substitution":
        upheld = same_params and not same_pins and counter_verdict.verdict in AGREEING and bool(matching) and not diverging
        outcome = "upheld" if upheld else "not_demonstrated"
        reason = (
            "Substituted inputs reproduce the same values, so the measurement does not depend on the evidence "
            "it claims to read."
            if upheld else
            "Substituted inputs changed the result, so the measurement does depend on its pinned inputs."
        )
        decisive = matching if upheld else diverging
    else:  # parameter_sensitivity
        admissible = same_pins and not same_manifest
        irreproducible = counter_verdict.verdict == "REPLAY_UNSTABLE"
        displaced = counter_verdict.verdict in AGREEING and bool(diverging)
        upheld = admissible and (irreproducible or displaced)
        outcome = "upheld" if upheld else "not_demonstrated"
        if upheld and irreproducible:
            reason = ("Under an admissible parameter the same pinned inputs stop replaying at all, so the "
                      "accepted agreement held only for the parameter that was chosen.")
            decisive = counter_verdict.disagreeing_keys
        elif upheld:
            reason = ("A defensible parameter change moves the result beyond its declared tolerance, so the "
                      "reported value is a parameter choice rather than a finding.")
            decisive = diverging
        else:
            reason = ("The parameter change neither broke replay nor moved the result outside its declared "
                      "tolerance.")
            decisive = diverging

    # Re-validate rather than model_copy: the decided-outcome invariant must actually run.
    decided = FalsificationClaim.model_validate(claim.model_dump() | {
        "counter_verdict": counter_verdict.model_dump(),
        "outcome": "upheld" if outcome == "upheld" else "not_demonstrated",
    })
    return decided, BountyDecision(
        claim_id=claim.claim_id,
        outcome=outcome,
        mechanism=claim.mechanism,
        reason=reason,
        decisive_keys=decisive,
        credited=outcome == "upheld",
    )
