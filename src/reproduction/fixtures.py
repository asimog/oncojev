"""Pinned bounded inputs for the determinism spike.

These arrays are generated once by the coordinator from a fixed seed and then pinned
by content hash, so every replica reads identical bytes. They are shaped like the
evidence the catalogued conjectures rest on, but they are not that evidence: their
origin is `synthetic_fixture`, which the admission gate refuses. The spike measures
whether the computation replays, which is a property of the kernels and the execution
environment rather than of the biology.

Reproducing a conjecture's actual claim requires its real public inputs; acquiring
those is the separate owner in `src/sources`, and no fixture here substitutes for it.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from src.reproduction.models import InputPin

FIXTURE_SEED = 20261218
ALPHABET_SIZE = 20
RETRIEVAL = "deterministic coordinator fixture, PCG64 seed 20261218, shape-matched to the cited evidence class"


def _generator(stream: int) -> np.random.Generator:
    return np.random.Generator(np.random.PCG64(FIXTURE_SEED + stream))


def tubulin_pair(length: int = 220, divergence: float = 0.09) -> dict[str, np.ndarray]:
    """Two near-identical protein sequences, shaped like the cited 91% identity."""
    random = _generator(1)
    first = random.integers(0, ALPHABET_SIZE, size=length, dtype=np.int64)
    second = first.copy()
    mutated = random.choice(length, size=int(round(length * divergence)), replace=False)
    second[mutated] = (second[mutated] + random.integers(1, ALPHABET_SIZE, size=mutated.size)) % ALPHABET_SIZE
    return {"sequence_a": first, "sequence_b": second}


def receptor_family(positions: int = 120, queries: int = 400) -> dict[str, np.ndarray]:
    """A position-specific profile and a query set, shaped like a receptor family scan."""
    random = _generator(2)
    profile = random.normal(0.0, 1.0, size=(positions, ALPHABET_SIZE))
    preferred = random.integers(0, ALPHABET_SIZE, size=positions, dtype=np.int64)
    profile[np.arange(positions), preferred] += 2.5
    members = random.integers(0, 2, size=queries, dtype=np.int64)
    sequences = random.integers(0, ALPHABET_SIZE, size=(queries, positions), dtype=np.int64)
    family = np.broadcast_to(preferred, (queries, positions)).copy()
    keep = random.random((queries, positions)) < 0.75
    sequences = np.where(keep & (members[:, None] == 1), family, sequences)
    return {"profile": profile, "queries": sequences}


def nose_expression(features: int = 600, samples: int = 24) -> dict[str, np.ndarray]:
    """Abundance per feature across focal and comparison tissue samples."""
    random = _generator(3)
    group = np.zeros(samples, dtype=np.int64)
    group[: samples // 2] = 1
    base = random.lognormal(1.0, 1.2, size=(features, 1))
    expression = base * random.lognormal(0.0, 0.4, size=(features, samples))
    enriched = random.choice(features, size=features // 10, replace=False)
    expression[np.ix_(enriched, np.flatnonzero(group == 1))] *= 4.0
    return {"expression": expression, "group": group}


def linkage_retention(genes: int = 600) -> dict[str, np.ndarray]:
    """Retained ancestral-linkage counts split by lineage, shaped like the scatter claim."""
    random = _generator(4)
    lineage = np.zeros(genes, dtype=np.int64)
    lineage[random.choice(genes, size=genes // 3, replace=False)] = 1
    retained = random.integers(0, 12, size=genes, dtype=np.int64)
    retained[lineage == 1] = np.maximum(retained[lineage == 1] - 3, 0)
    return {"retained": retained, "lineage": lineage}


def linkage_observations(rows: int = 140, columns: int = 40) -> dict[str, np.ndarray]:
    """A correlated observation matrix for the covariance spectrum kernel."""
    random = _generator(5)
    loadings = random.normal(0.0, 1.0, size=(columns, 3))
    factors = random.normal(0.0, 1.0, size=(rows, 3))
    noise = random.normal(0.0, 0.6, size=(rows, columns))
    return {"observations": factors @ loadings.T + noise}


FIXTURES = {
    "tubulin_pair": tubulin_pair,
    "receptor_family": receptor_family,
    "nose_expression": nose_expression,
    "linkage_retention": linkage_retention,
    "linkage_observations": linkage_observations,
}


def materialize(name: str, directory: Path) -> tuple[dict[str, Path], tuple[InputPin, ...]]:
    """Write one fixture group to disk and pin every array by its exact bytes."""
    directory.mkdir(parents=True, exist_ok=True)
    arrays = FIXTURES[name]()
    paths: dict[str, Path] = {}
    pins: list[InputPin] = []
    for key, array in sorted(arrays.items()):
        path = directory / f"{name}.{key}.npy"
        np.save(path, array, allow_pickle=False)
        raw = path.read_bytes()
        paths[key] = path
        pins.append(InputPin(
            name=key,
            sha256=hashlib.sha256(raw).hexdigest(),
            byte_length=len(raw),
            origin="synthetic_fixture",
            retrieval=RETRIEVAL,
        ))
    return paths, tuple(pins)
