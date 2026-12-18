"""Append-only, non-transferable attribution for verified reproduction work.

Credit is the reward. It is counted, never spent, and it cannot move between
contributors: `record` derives the holder from the receipt that earned it rather than
from any argument, an entry carries no reassignable holder field, and the ledger
exposes no transfer, split, burn or balance-debit operation. Replaying this ledger
yields the same credit for the same work, which is what makes the record auditable
and worthless to trade.

Credit attaches only to a verdict that actually demonstrated something. An unstable
or insufficient replay earns no replication credit, so submitting junk and agreeing
with yourself produces nothing.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Literal

from src.provenance import content_hash
from src.reproduction.models import AgreementVerdict, AttributionEntry, ReplayReceipt

CREDITED_VERDICTS = frozenset({"REPLAY_EXACT", "REPLAY_TOLERANT"})
Kind = Literal["replication", "falsification", "first_independent_replica"]


def entry_identity(contributor_id: str, work_unit_id: str, receipt_id: str, kind: str) -> str:
    return content_hash({"contributor": contributor_id, "work_unit": work_unit_id,
                         "receipt": receipt_id, "kind": kind})


class LedgerRejection(ValueError):
    """A refused attribution. Separate from an operational storage failure."""


class AttributionLedger:
    """Holds attribution entries in arrival order and never rewrites one."""

    def __init__(self, entries: tuple[AttributionEntry, ...] = ()) -> None:
        self._entries: list[AttributionEntry] = []
        for entry in entries:
            self._append(entry)

    @property
    def entries(self) -> tuple[AttributionEntry, ...]:
        return tuple(self._entries)

    def _append(self, entry: AttributionEntry) -> AttributionEntry:
        expected = entry_identity(entry.contributor_id, entry.work_unit_id, entry.receipt_id, entry.kind)
        if entry.entry_id != expected:
            raise LedgerRejection("attribution identity does not match its content")
        if any(existing.entry_id == entry.entry_id for existing in self._entries):
            raise LedgerRejection("attribution is already recorded for this receipt and kind")
        self._entries.append(entry)
        return entry

    def record(self, receipt: ReplayReceipt, verdict: AgreementVerdict, kind: Kind) -> AttributionEntry:
        """Credit the contributor bound to this receipt. The holder is not an argument."""
        if verdict.work_unit_id != receipt.work_unit_id or verdict.manifest_id != receipt.manifest_id:
            raise LedgerRejection("attribution requires the verdict for this exact work unit")
        if kind != "falsification" and verdict.verdict not in CREDITED_VERDICTS:
            raise LedgerRejection(f"{verdict.verdict} earns no reproduction credit")
        return self._append(AttributionEntry(
            entry_id=entry_identity(receipt.contributor_id, receipt.work_unit_id, receipt.receipt_id, kind),
            contributor_id=receipt.contributor_id,
            work_unit_id=receipt.work_unit_id,
            receipt_id=receipt.receipt_id,
            kind=kind,
            verdict=verdict.verdict,
        ))

    def credit(self, contributor_id: str) -> dict[str, int]:
        """Count credit by kind. There is no total to spend and no balance to move."""
        counts = Counter(entry.kind for entry in self._entries if entry.contributor_id == contributor_id)
        return {kind: counts.get(kind, 0) for kind in ("replication", "falsification", "first_independent_replica")}

    def standings(self) -> dict[str, dict[str, int]]:
        return {contributor: self.credit(contributor)
                for contributor in sorted({entry.contributor_id for entry in self._entries})}

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps([entry.model_dump(mode="json") for entry in self._entries], indent=2) + "\n",
                        encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> AttributionLedger:
        """Rebuild from disk, re-checking every identity so a tampered file is refused."""
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(tuple(AttributionEntry.model_validate(item) for item in raw))
