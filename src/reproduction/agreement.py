"""Deterministic agreement policy over independent replay receipts.

This owner decides only whether replicas agree. It never decides scientific validity,
never widens a declared tolerance to fit an observed spread, and never treats an
operational failure as a disagreeing measurement.

Collusion is explicitly out of scope: identical values from replicas that shared work
are indistinguishable here from genuine independent agreement. Independence is an
assumption about who ran the work, recorded in the verdict's limitations and enforced,
if at all, by contributor policy rather than by arithmetic.
"""

from __future__ import annotations

from collections.abc import Sequence

from src.reproduction.kernels import NON_IDENTIFIABLE
from src.reproduction.models import AgreementVerdict, ReplayReceipt, WorkUnit


def comparable_keys(receipts: Sequence[ReplayReceipt]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Keys present in every receipt, minus the mathematically non-identifiable ones."""
    shared = set(receipts[0].values)
    for receipt in receipts[1:]:
        shared &= set(receipt.values)
    excluded = sorted((shared & NON_IDENTIFIABLE) | (set(receipts[0].values) - shared))
    return tuple(sorted(shared - NON_IDENTIFIABLE)), tuple(excluded)


def consensus(receipts: Sequence[ReplayReceipt], keys: Sequence[str]) -> dict[str, float]:
    """The median replica value per compared key, for later comparison by a challenge."""
    values: dict[str, float] = {}
    for key in keys:
        ordered = sorted(receipt.values[key] for receipt in receipts)
        middle = len(ordered) // 2
        values[key] = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
    return values


def evaluate(unit: WorkUnit, receipts: Sequence[ReplayReceipt], failed: int = 0) -> AgreementVerdict:
    """Compare receipts for one work unit under its pre-declared tolerance."""
    for receipt in receipts:
        if receipt.work_unit_id != unit.work_unit_id or receipt.manifest_id != unit.manifest_id:
            raise ValueError("agreement requires receipts for one exact pinned work unit")

    environments = {receipt.environment.fingerprint_id for receipt in receipts}
    if not receipts or len(environments) < unit.tolerance.minimum_replicas:
        return AgreementVerdict(
            work_unit_id=unit.work_unit_id,
            manifest_id=unit.manifest_id,
            verdict="REPLAY_INSUFFICIENT",
            distinct_environments=len(environments),
            receipt_count=len(receipts),
            failed_replicas=failed,
            max_absolute_deviation=0.0,
            max_relative_deviation=0.0,
        )

    compared, excluded = comparable_keys(receipts)
    if not compared:
        raise ValueError("no comparable values remain for this work unit")

    worst_absolute = 0.0
    worst_relative = 0.0
    disagreeing: list[str] = []
    for key in compared:
        values = [receipt.values[key] for receipt in receipts]
        spread = max(values) - min(values)
        magnitude = max(abs(value) for value in values)
        relative = spread / magnitude if magnitude else 0.0
        worst_absolute = max(worst_absolute, spread)
        worst_relative = max(worst_relative, relative)
        if spread > unit.tolerance.absolute and relative > unit.tolerance.relative:
            disagreeing.append(key)

    if disagreeing:
        verdict = "REPLAY_UNSTABLE"
    elif worst_absolute == 0.0:
        # Bit equality on the compared values. Excluded keys may still differ.
        verdict = "REPLAY_EXACT"
    else:
        verdict = "REPLAY_TOLERANT"

    return AgreementVerdict(
        work_unit_id=unit.work_unit_id,
        manifest_id=unit.manifest_id,
        verdict=verdict,
        distinct_environments=len(environments),
        receipt_count=len(receipts),
        failed_replicas=failed,
        compared_keys=compared,
        excluded_keys=excluded,
        max_absolute_deviation=worst_absolute,
        max_relative_deviation=worst_relative,
        disagreeing_keys=tuple(disagreeing),
    )
