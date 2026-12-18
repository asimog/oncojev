"""Volunteer-side replay worker: reads one pinned job, writes one receipt.

Deliberately dependency-free beyond numpy and the standard library so an untrusted
replica can run it without the application package, a provider key or any network
access. It verifies every pinned input before execution and refuses a job whose
bytes do not match the manifest, so a replica cannot silently substitute inputs.

The worker reports measurements and its own environment. It makes no claim about
scientific validity and holds no authority to admit evidence.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
from typing import Any

import numpy as np

from src.reproduction.kernels import KERNELS

THREAD_VARIABLES = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")


def blas_identity() -> dict[str, str]:
    """Name the actual linear-algebra backend rather than the wheel it shipped in."""
    try:
        libraries = np.show_config(mode="dicts").get("Build Dependencies", {}).get("blas", {})
    except (TypeError, AttributeError, KeyError):
        return {"name": "unknown", "version": "unknown"}
    return {"name": str(libraries.get("name", "unknown")), "version": str(libraries.get("version", "unknown"))}


def environment_fingerprint() -> dict[str, Any]:
    backend = blas_identity()
    return {
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "blas_name": backend["name"],
        "blas_version": backend["version"],
        "coretype_requested": os.environ.get("OPENBLAS_CORETYPE", "auto"),
        "threads": ",".join(f"{name}={os.environ.get(name, 'unset')}" for name in THREAD_VARIABLES),
        "machine": platform.machine(),
        "system": platform.system(),
    }


def load_pinned(descriptor: dict[str, str]) -> np.ndarray:
    """Load one content-addressed array, failing closed on any mismatch."""
    path = descriptor["path"]
    raw = open(path, "rb").read()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != descriptor["sha256"]:
        raise ValueError(f"pinned input does not match its manifest digest: {path}")
    array = np.load(path, allow_pickle=False)
    if not isinstance(array, np.ndarray):
        raise ValueError(f"pinned input is not a single array: {path}")
    return array


def run_job(job: dict[str, Any]) -> dict[str, Any]:
    kernel_name = job["kernel"]
    if kernel_name not in KERNELS:
        raise ValueError(f"unknown reproduction kernel: {kernel_name}")
    inputs = {name: load_pinned(descriptor) for name, descriptor in job["inputs"].items()}
    values = KERNELS[kernel_name](inputs, job["params"])
    for key, value in values.items():
        number = float(value)
        if number != number or number in (float("inf"), float("-inf")):
            raise ValueError(f"kernel produced a non-finite value: {key}")
    return {
        "work_unit_id": job["work_unit_id"],
        "kernel": kernel_name,
        "values": {key: float(value) for key, value in values.items()},
        "environment": environment_fingerprint(),
    }


def main() -> None:
    job = json.loads(sys.stdin.read())
    try:
        result = run_job(job)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        # A failed replay is an operational outcome, never a disagreeing measurement.
        json.dump({"work_unit_id": job.get("work_unit_id"), "failure": f"{type(error).__name__}: {error}"}, sys.stdout)
        raise SystemExit(2)
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
