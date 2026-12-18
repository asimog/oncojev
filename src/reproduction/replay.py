"""Coordinator-side replica execution.

Each replica runs the dependency-free worker in its own interpreter with its own
environment, so the coordinator never shares a process, a BLAS handle or a thread pool
with the code whose determinism it is measuring. A replica that fails produces a
`ReplayFailure`, which is an operational record and never a disagreeing measurement.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Mapping, NamedTuple

from src.reproduction.models import EnvironmentFingerprint, ReplayFailure, ReplayReceipt, WorkUnit

WORKER_MODULE = "src.reproduction.worker"
REPLICA_TIMEOUT_SECONDS = 900


class ReplicaSpec(NamedTuple):
    """One deliberately mismatched execution environment."""

    label: str
    contributor_id: str
    interpreter: Path
    environment: dict[str, str]


def job_document(unit: WorkUnit, paths: Mapping[str, Path]) -> dict[str, object]:
    """The exact pinned job handed to a replica, with no coordinator-side state."""
    pins = {pin.name: pin for pin in unit.inputs}
    missing = sorted(set(pins) - set(paths))
    if missing:
        raise ValueError(f"pinned inputs are not materialised: {', '.join(missing)}")
    return {
        "work_unit_id": unit.work_unit_id,
        "kernel": unit.kernel,
        "params": unit.params,
        "inputs": {name: {"path": str(paths[name]), "sha256": pins[name].sha256} for name in sorted(pins)},
    }


def run_replica(
    unit: WorkUnit, paths: Mapping[str, Path], replica: ReplicaSpec, repo_root: Path
) -> ReplayReceipt | ReplayFailure:
    """Execute one work unit on one replica and return its receipt or its failure."""
    # A fixed minimal environment plus this replica's overrides. `-E -s` ignores PYTHON*
    # variables and user site packages; `-m` with cwd at the root resolves the worker.
    # OPENBLAS_*/OMP_* are not PYTHON* variables and still reach the replica.
    environment = {"PATH": "/usr/bin:/bin", "HOME": str(repo_root), **replica.environment}
    try:
        completed = subprocess.run(
            [str(replica.interpreter), "-E", "-s", "-B", "-m", WORKER_MODULE],
            input=json.dumps(job_document(unit, paths)),
            capture_output=True,
            text=True,
            cwd=repo_root,
            env=environment,
            timeout=REPLICA_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return ReplayFailure(work_unit_id=unit.work_unit_id, contributor_id=replica.contributor_id,
                             environment_label=replica.label, failure=f"{type(error).__name__}: {error}")

    if completed.returncode != 0:
        detail = (completed.stdout or completed.stderr or "no replica output").strip()[:900]
        return ReplayFailure(work_unit_id=unit.work_unit_id, contributor_id=replica.contributor_id,
                             environment_label=replica.label, failure=f"exit {completed.returncode}: {detail}")
    try:
        result = json.loads(completed.stdout)
        return ReplayReceipt(
            work_unit_id=unit.work_unit_id,
            manifest_id=unit.manifest_id,
            contributor_id=replica.contributor_id,
            environment=EnvironmentFingerprint.model_validate(result["environment"]),
            values=result["values"],
        )
    except (ValueError, KeyError, TypeError) as error:
        return ReplayFailure(work_unit_id=unit.work_unit_id, contributor_id=replica.contributor_id,
                             environment_label=replica.label, failure=f"unreadable replica receipt: {error}")
