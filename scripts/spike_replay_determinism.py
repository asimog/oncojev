"""Qualification utility: replay three catalogued conjectures across mismatched replicas.

Explicit scope. This script measures whether pinned reproduction work units replay in
agreement across deliberately different interpreters, numpy builds, BLAS kernels and
thread counts. It establishes nothing about the biology of the conjectures it names,
and the inputs are coordinator fixtures, so the admission gate is expected to refuse
every measurement it offers. Both facts are recorded in the report rather than hidden.

Usage:
    python3 scripts/spike_replay_determinism.py \
        --replica A:/path/to/python:Haswell:1 \
        --replica B:/path/to/python:Prescott:4 \
        --replica C:/path/to/python:Nehalem:2 \
        --output evals/results
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.reproduction import agreement, report as reporting  # noqa: E402
from src.reproduction.adversarial import adjudicate  # noqa: E402
from src.reproduction.catalog import (  # noqa: E402
    BOUNDARY_ARGUMENT, BOUNDARY_SPEC, CATALOG, CONJECTURES, build_unit, build_work_units,
)
from src.reproduction.evidence_offer import offer  # noqa: E402
from src.reproduction.ledger import AttributionLedger, LedgerRejection  # noqa: E402
from src.reproduction.models import FalsificationClaim, ReplayFailure, ReplayReceipt  # noqa: E402
from src.reproduction.replay import ReplicaSpec, run_replica  # noqa: E402

CHALLENGED = "WU-SHARK-FAMILY-SCAN"


def parse_replica(value: str) -> ReplicaSpec:
    try:
        label, interpreter, coretype, threads = value.split(":")
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected LABEL:PYTHON:CORETYPE:THREADS, got {value!r}")
    path = Path(interpreter)
    if not path.is_file():
        raise argparse.ArgumentTypeError(f"replica interpreter does not exist: {interpreter}")
    return ReplicaSpec(
        label=label,
        contributor_id=f"volunteer-{label.lower()}",
        interpreter=path,
        environment={
            "OPENBLAS_CORETYPE": coretype,
            "OPENBLAS_NUM_THREADS": threads,
            "OMP_NUM_THREADS": threads,
        },
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--replica", type=parse_replica, action="append", required=True,
                        help="LABEL:PYTHON:CORETYPE:THREADS, repeatable")
    parser.add_argument("--output", type=Path, default=ROOT / "evals" / "results")
    parser.add_argument("--name", default="reproduction-spike")
    arguments = parser.parse_args()
    replicas: list[ReplicaSpec] = arguments.replica

    with tempfile.TemporaryDirectory(prefix="reproduction-pins-") as scratch:
        units, paths = build_work_units(Path(scratch))
        records = {record.conjecture_id: record for record in CONJECTURES}
        ledger = AttributionLedger()
        failures: list[ReplayFailure] = []
        environments: dict[str, object] = {}
        per_conjecture: dict[str, list[reporting.UnitReport]] = {key: [] for key in records}

        for unit in units:
            receipts: list[ReplayReceipt] = []
            for replica in replicas:
                outcome = run_replica(unit, paths[unit.work_unit_id], replica, ROOT)
                if isinstance(outcome, ReplayFailure):
                    failures.append(outcome)
                    print(f"  {unit.work_unit_id} [{replica.label}] FAILED {outcome.failure}", file=sys.stderr)
                    continue
                receipts.append(outcome)
                environments[outcome.environment.fingerprint_id] = outcome.environment

            verdict = agreement.evaluate(unit, receipts, failed=len(replicas) - len(receipts))
            values = agreement.consensus(receipts, verdict.compared_keys) if verdict.compared_keys else {}
            admission = offer(unit, verdict, values)
            for index, receipt in enumerate(receipts):
                try:
                    ledger.record(receipt, verdict, "first_independent_replica" if index == 0 else "replication")
                except LedgerRejection:
                    pass  # An unstable or insufficient verdict earns no credit, by design.
            per_conjecture[unit.conjecture_id].append(reporting.UnitReport(
                unit=unit, verdict=verdict, admission=admission, consensus=values))
            print(f"{unit.work_unit_id:24s} {verdict.verdict:20s} "
                  f"rel={verdict.max_relative_deviation:.3e} admission={admission.reason}")

        # Adversarial phase: attack the accepted scan verdict at a decision boundary.
        challenges: list[reporting.ChallengeReport] = []
        accepted = next((entry for entries in per_conjecture.values() for entry in entries
                         if entry.unit.work_unit_id == CHALLENGED), None)
        if accepted is not None:
            counter_unit, counter_paths = build_unit(BOUNDARY_SPEC, Path(scratch))
            counter_receipts: list[ReplayReceipt] = []
            for replica in replicas:
                outcome = run_replica(counter_unit, counter_paths, replica, ROOT)
                if isinstance(outcome, ReplayFailure):
                    failures.append(outcome)
                    continue
                counter_receipts.append(outcome)
                environments[outcome.environment.fingerprint_id] = outcome.environment
            counter_verdict = agreement.evaluate(counter_unit, counter_receipts,
                                                 failed=len(replicas) - len(counter_receipts))
            counter_values = (agreement.consensus(counter_receipts, counter_verdict.compared_keys)
                              if counter_verdict.compared_keys else {})
            challenger = counter_receipts[0].contributor_id if counter_receipts else "volunteer-a"
            claim = FalsificationClaim(
                claim_id="FC-SHARK-BOUNDARY",
                challenged_work_unit_id=accepted.unit.work_unit_id,
                challenged_manifest_id=accepted.unit.manifest_id,
                contributor_id=challenger,
                mechanism="parameter_sensitivity",
                argument=BOUNDARY_ARGUMENT,
                counter_work_unit=counter_unit,
            )
            decided, decision = adjudicate(claim, accepted.unit, accepted.verdict, counter_verdict,
                                           accepted.consensus, counter_values)
            if decision.credited and counter_receipts:
                try:
                    ledger.record(counter_receipts[0], counter_verdict, "falsification")
                except LedgerRejection as error:
                    print(f"  falsification credit refused: {error}", file=sys.stderr)
            challenges.append(reporting.ChallengeReport(
                claim=decided, decision=decision, counter_verdict=counter_verdict,
                counter_consensus=counter_values))
            print(f"{counter_unit.work_unit_id:24s} {counter_verdict.verdict:20s} "
                  f"challenge={decision.outcome} credited={decision.credited}")

        document = reporting.build(
            catalog=CATALOG,
            environments=tuple(environments.values()),  # type: ignore[arg-type]
            conjectures=tuple(reporting.ConjectureReport(conjecture=records[key], units=tuple(entries))
                              for key, entries in per_conjecture.items() if entries),
            challenges=challenges,
            failures=failures,
        )

    arguments.output.mkdir(parents=True, exist_ok=True)
    stem = f"{arguments.name}-{document.generated_at.date().isoformat().replace('-', '')}"
    (arguments.output / f"{stem}.json").write_text(
        json.dumps(document.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8")
    (arguments.output / f"{stem}.md").write_text(reporting.render_markdown(document), encoding="utf-8")
    ledger.save(arguments.output / f"{stem}-attribution.json")

    print(f"\nrisk classes: {document.risk_classes}")
    print(f"trustlessly verifiable: {document.trustless_classes or '(none)'}")
    print(f"standings: {ledger.standings()}")
    print(f"report: {arguments.output / f'{stem}.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
