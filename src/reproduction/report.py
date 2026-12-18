"""The Reproduction Report: what replayed, what did not, and what remains unproven.

The report states verdicts per conjecture and per determinism risk class, and it keeps
three facts apart that are easy to blur: a replica agreed, a measurement was admitted
as evidence, and a conjecture is true. Only the first is established here.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Sequence

from pydantic import BaseModel, Field

from src.provenance import content_hash
from src.reproduction.adversarial import BountyDecision
from src.reproduction.evidence_offer import AdmissionOutcome
from src.reproduction.models import (
    AgreementVerdict, ConjectureRecord, EnvironmentFingerprint, FalsificationClaim, ReplayFailure, WorkUnit,
)

VERDICT_GLOSS = {
    "REPLAY_EXACT": "bit-identical across every replica",
    "REPLAY_TOLERANT": "inside the pre-declared tolerance",
    "REPLAY_UNSTABLE": "outside the pre-declared tolerance",
    "REPLAY_INSUFFICIENT": "too few distinct environments to judge",
}
TRUSTLESS = frozenset({"REPLAY_EXACT"})


class UnitReport(BaseModel, frozen=True):
    unit: WorkUnit
    verdict: AgreementVerdict
    admission: AdmissionOutcome
    consensus: dict[str, float]


class ConjectureReport(BaseModel, frozen=True):
    conjecture: ConjectureRecord
    units: tuple[UnitReport, ...] = Field(min_length=1)


class ChallengeReport(BaseModel, frozen=True):
    """An adjudicated adversarial challenge against an accepted verdict."""

    claim: FalsificationClaim
    decision: BountyDecision
    counter_verdict: AgreementVerdict
    counter_consensus: dict[str, float]


class ReproductionReport(BaseModel, frozen=True):
    report_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    catalog: str = Field(min_length=1, max_length=100)
    environments: tuple[EnvironmentFingerprint, ...] = Field(min_length=1)
    conjectures: tuple[ConjectureReport, ...] = Field(min_length=1)
    challenges: tuple[ChallengeReport, ...] = ()
    failures: tuple[ReplayFailure, ...] = ()
    limitations: tuple[str, ...] = (
        "Inputs are pinned coordinator fixtures shaped like the cited evidence, not the cited evidence.",
        "All three conjectures resolve experimentally; nothing here supports or contradicts any of them.",
        "Replicas differed in interpreter, numpy, BLAS kernel and thread count on one host, not across owners.",
        "Independent agreement and collusive agreement are indistinguishable to the agreement owner.",
    )

    @property
    def risk_classes(self) -> dict[str, str]:
        """Worst verdict observed per determinism risk class."""
        order = ["REPLAY_EXACT", "REPLAY_TOLERANT", "REPLAY_INSUFFICIENT", "REPLAY_UNSTABLE"]
        worst: dict[str, str] = {}
        for entry in self.conjectures:
            for unit in entry.units:
                current = worst.get(unit.unit.risk_class)
                if current is None or order.index(unit.verdict.verdict) > order.index(current):
                    worst[unit.unit.risk_class] = unit.verdict.verdict
        return dict(sorted(worst.items()))

    @property
    def challenged_risk_classes(self) -> tuple[str, ...]:
        """Risk classes an upheld challenge has broken, whatever their own verdict said."""
        return tuple(sorted({entry.claim.counter_work_unit.risk_class for entry in self.challenges
                             if entry.decision.outcome == "upheld"}))

    @property
    def trustless_classes(self) -> tuple[str, ...]:
        """Exact agreement and no upheld challenge. A broken class is never trustless."""
        broken = set(self.challenged_risk_classes)
        return tuple(name for name, verdict in self.risk_classes.items()
                     if verdict in TRUSTLESS and name not in broken)


def build(
    catalog: str,
    environments: Sequence[EnvironmentFingerprint],
    conjectures: Sequence[ConjectureReport],
    challenges: Sequence[ChallengeReport] = (),
    failures: Sequence[ReplayFailure] = (),
) -> ReproductionReport:
    identity = content_hash({
        "catalog": catalog,
        "units": sorted(unit.unit.manifest_id for entry in conjectures for unit in entry.units),
        "challenges": sorted(item.claim.counter_work_unit.manifest_id for item in challenges),
        "environments": sorted(item.fingerprint_id for item in environments),
    })
    return ReproductionReport(report_id=identity, catalog=catalog, environments=tuple(environments),
                              conjectures=tuple(conjectures), challenges=tuple(challenges),
                              failures=tuple(failures))


def render_markdown(report: ReproductionReport) -> str:
    """A reader-facing summary. The JSON record remains the authority."""
    lines = [
        "# Reproduction Report — replay determinism spike",
        "",
        f"Catalog: `{report.catalog}` · Report `{report.report_id[:16]}` · "
        f"{report.generated_at.date().isoformat()} · {len(report.environments)} replica environments",
        "",
        "Verdicts describe whether a computation replays across mismatched environments.",
        "They are not scientific findings, and they do not bear on whether any conjecture is true.",
        "",
        "## Determinism risk classes",
        "",
        "| Risk class | Worst verdict | Upheld challenge | Trustlessly verifiable |",
        "| --- | --- | --- | --- |",
    ]
    broken = set(report.challenged_risk_classes)
    for name, verdict in report.risk_classes.items():
        trustless = verdict in TRUSTLESS and name not in broken
        lines.append(f"| `{name}` | {verdict} | {'yes' if name in broken else 'no'} | "
                     f"{'yes' if trustless else 'no'} |")
    if broken:
        lines += ["", "An upheld challenge overrides a passing verdict: the classes marked above agreed on "
                      "their continuous values and still failed to reproduce a conclusion drawn from them."]
    lines += ["", "## Replica environments", "",
              "| numpy | BLAS | core type requested | threads |", "| --- | --- | --- | --- |"]
    for item in report.environments:
        lines.append(f"| {item.numpy_version} | {item.blas_name} {item.blas_version} | "
                     f"{item.coretype_requested} | {item.threads} |")

    for entry in report.conjectures:
        conjecture = entry.conjecture
        lines += ["", f"## {conjecture.conjecture_id}", "",
                  f"> {conjecture.statement}", "",
                  f"Resolves by **{conjecture.resolution_path.replace('_', ' ')}**. "
                  f"Evidence cited: {', '.join(conjecture.evidence_kinds)}. "
                  f"Source: {conjecture.source_url}", ""]
        for unit in entry.units:
            verdict = unit.verdict
            lines += [
                f"### `{unit.unit.work_unit_id}` — {verdict.verdict}",
                "",
                f"- Replays: {unit.unit.reproduces}",
                f"- Kernel `{unit.unit.kernel}`, risk class `{unit.unit.risk_class}`, "
                f"{VERDICT_GLOSS[verdict.verdict]}",
                f"- Declared tolerance: absolute {unit.unit.tolerance.absolute:g}, "
                f"relative {unit.unit.tolerance.relative:g} — {unit.unit.tolerance.justification}",
                f"- Observed: max absolute {verdict.max_absolute_deviation:g}, "
                f"max relative {verdict.max_relative_deviation:g} over "
                f"{verdict.receipt_count} receipts in {verdict.distinct_environments} environments",
            ]
            if verdict.disagreeing_keys:
                lines.append(f"- Disagreeing values: {', '.join(f'`{key}`' for key in verdict.disagreeing_keys)}")
            if verdict.excluded_keys:
                lines.append(f"- Excluded as non-identifiable: "
                             f"{', '.join(f'`{key}`' for key in verdict.excluded_keys)}")
            admission = unit.admission
            lines.append(
                f"- Evidence admission: **{'admitted' if admission.admitted else 'refused'}** "
                f"({admission.reason})" + (f" — {admission.refusal}" if admission.refusal else "")
            )
            lines.append("")

    if report.challenges:
        lines += ["", "## Adversarial validation", "",
                  "A challenge must carry its own pinned work unit and its own replayed verdict.", ""]
        for challenge in report.challenges:
            decision = challenge.decision
            lines += [
                f"### `{decision.claim_id}` — {decision.outcome.replace('_', ' ')}",
                "",
                f"- Attacks `{challenge.claim.challenged_work_unit_id}` by "
                f"`{decision.mechanism.replace('_', ' ')}`",
                f"- Counter unit `{challenge.claim.counter_work_unit.work_unit_id}` replayed "
                f"{challenge.counter_verdict.verdict} across "
                f"{challenge.counter_verdict.distinct_environments} environments",
                f"- {decision.reason}",
            ]
            if decision.decisive_keys:
                lines.append(f"- Decisive values: {', '.join(f'`{key}`' for key in decision.decisive_keys)}")
            if challenge.counter_consensus:
                shown = ", ".join(f"`{key}`={value:g}" for key, value in sorted(challenge.counter_consensus.items()))
                lines.append(f"- Counter consensus: {shown}")
            lines += [f"- Credit awarded: {'yes' if decision.credited else 'no'}", "",
                      f"> {challenge.claim.argument}", ""]

    if report.failures:
        lines += ["## Operational replica failures", "",
                  "Operational failure is not a disagreeing measurement and not a scientific negative.", ""]
        for failure in report.failures:
            lines.append(f"- `{failure.work_unit_id}` on {failure.environment_label}: {failure.failure}")
        lines.append("")

    lines += ["## Limitations", ""]
    lines += [f"- {item}" for item in report.limitations]
    return "\n".join(lines) + "\n"
