"""Replayable reproduction kernels: numpy and stdlib only, no application imports.

A volunteer replica executes these without the application package, so nothing here
may import pydantic, the runtime or any OncoJev owner. Each kernel is a pure function
of pinned inputs and declared parameters. Kernels produce measurements; they do not
decide scientific validity, and no kernel result is evidence until the owning
application offers it to `src.science.admission`.

Every returned value is a finite float or int keyed by a stable name. Keys listed in
`NON_IDENTIFIABLE` are mathematically sign- or order-arbitrary and must never be
compared across replicas; the agreement owner excludes them.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping

import numpy as np

# Values that differ between correct implementations for mathematical reasons rather
# than numerical ones. Replica disagreement on these is not harness instability.
NON_IDENTIFIABLE: frozenset[str] = frozenset({"leading_component_0", "leading_component_1"})

AMINO_ACIDS = "ACDEFGHIKLMNPQRSTVWY"


def percent_identity(inputs: Mapping[str, np.ndarray], params: Mapping[str, Any]) -> dict[str, float]:
    """Global Needleman-Wunsch identity over integer scores.

    Risk class: integer dynamic programming. Every intermediate is an exact integer,
    so only the final identity ratio involves floating point.
    """
    a = np.asarray(inputs["sequence_a"], dtype=np.int64)
    b = np.asarray(inputs["sequence_b"], dtype=np.int64)
    match = int(params["match"])
    mismatch = int(params["mismatch"])
    gap = int(params["gap"])
    rows, columns = int(a.size), int(b.size)

    score = np.zeros((rows + 1, columns + 1), dtype=np.int64)
    score[:, 0] = np.arange(rows + 1, dtype=np.int64) * gap
    score[0, :] = np.arange(columns + 1, dtype=np.int64) * gap
    # 0 diagonal, 1 up (gap in b), 2 left (gap in a); ties resolve to the lowest code.
    trace = np.zeros((rows + 1, columns + 1), dtype=np.int8)
    trace[1:, 0] = 1
    trace[0, 1:] = 2

    for i in range(1, rows + 1):
        previous = score[i - 1]
        current = score[i]
        row_trace = trace[i]
        symbol = a[i - 1]
        for j in range(1, columns + 1):
            diagonal = previous[j - 1] + (match if symbol == b[j - 1] else mismatch)
            up = previous[j] + gap
            left = current[j - 1] + gap
            best = diagonal
            code = 0
            if up > best:
                best, code = up, 1
            if left > best:
                best, code = left, 2
            current[j] = best
            row_trace[j] = code

    i, j = rows, columns
    identities = 0
    aligned = 0
    gaps = 0
    while i > 0 or j > 0:
        code = int(trace[i, j])
        aligned += 1
        if code == 0:
            if a[i - 1] == b[j - 1]:
                identities += 1
            i -= 1
            j -= 1
        elif code == 1:
            gaps += 1
            i -= 1
        else:
            gaps += 1
            j -= 1

    return {
        "alignment_score": int(score[rows, columns]),
        "aligned_columns": int(aligned),
        "identity_count": int(identities),
        "gap_columns": int(gaps),
        "identity_percent": 100.0 * identities / aligned if aligned else 0.0,
    }


def profile_logodds(inputs: Mapping[str, np.ndarray], params: Mapping[str, Any]) -> dict[str, float]:
    """Family membership by position-specific log-odds, scored through a BLAS matmul.

    Risk class: single-precision-free but BLAS-dependent reduction. The one-hot
    encoding makes the score a general matrix product, so kernel selection and thread
    count govern the summation order.
    """
    profile = np.asarray(inputs["profile"], dtype=np.float64)
    queries = np.asarray(inputs["queries"], dtype=np.int64)
    threshold = float(params["threshold"])
    positions, alphabet = profile.shape
    count = int(queries.shape[0])

    onehot = np.zeros((count, positions * alphabet), dtype=np.float64)
    flat_columns = np.arange(positions, dtype=np.int64) * alphabet
    for index in range(count):
        onehot[index, flat_columns + queries[index]] = 1.0
    scores = onehot @ profile.reshape(-1)

    assigned = scores >= threshold
    return {
        "query_count": count,
        "assigned_count": int(np.count_nonzero(assigned)),
        "score_sum": float(scores.sum()),
        "score_max": float(scores.max()),
        "score_min": float(scores.min()),
        "score_mean": float(scores.mean()),
        "assigned_fraction": float(np.count_nonzero(assigned)) / count if count else 0.0,
    }


def expression_rank(inputs: Mapping[str, np.ndarray], params: Mapping[str, Any]) -> dict[str, float]:
    """Abundance ranking with an explicit tie policy and a median summary.

    Risk class: order statistics. Selection and comparison are exact; ties are the
    only ambiguity and are resolved by ascending index.
    """
    expression = np.asarray(inputs["expression"], dtype=np.float64)
    group = np.asarray(inputs["group"], dtype=np.int64)
    top = int(params["top"])

    totals = expression.sum(axis=1)
    # Stable sort makes the tie order an index order rather than an implementation detail.
    order = np.argsort(-totals, kind="stable")
    selected = order[:top]
    focal = expression[:, group == 1].mean(axis=1)
    other = expression[:, group == 0].mean(axis=1)

    return {
        "feature_count": int(expression.shape[0]),
        "top_index_sum": int(selected.sum()),
        "top_total_sum": float(totals[selected].sum()),
        "median_total": float(np.median(totals)),
        "focal_mean": float(focal.mean()),
        "other_mean": float(other.mean()),
        "mean_log2_ratio": float(np.log2((focal.mean() + 1.0) / (other.mean() + 1.0))),
    }


def enrichment_permutation(inputs: Mapping[str, np.ndarray], params: Mapping[str, Any]) -> dict[str, float]:
    """Seeded permutation test over a shared-loss contingency statistic.

    Risk class: seeded pseudo-randomness plus a float comparison threshold. The PCG64
    stream is specified, so divergence here means either a generator change or a
    statistic that straddles the comparison boundary.
    """
    retained = np.asarray(inputs["retained"], dtype=np.int64)
    lineage = np.asarray(inputs["lineage"], dtype=np.int64)
    iterations = int(params["iterations"])
    seed = int(params["seed"])

    def statistic(assignment: np.ndarray) -> float:
        focal = retained[assignment == 1]
        rest = retained[assignment == 0]
        return float(focal.mean() - rest.mean())

    observed = statistic(lineage)
    generator = np.random.Generator(np.random.PCG64(seed))
    shuffled = lineage.copy()
    exceedances = 0
    total = 0.0
    for _ in range(iterations):
        generator.shuffle(shuffled)
        value = statistic(shuffled)
        total += value
        if value >= observed:
            exceedances += 1

    return {
        "observed_statistic": observed,
        "exceedances": int(exceedances),
        "iterations": iterations,
        "permutation_mean": total / iterations if iterations else 0.0,
        # Add-one estimator keeps the reported value strictly positive and finite.
        "empirical_p": (exceedances + 1) / (iterations + 1),
    }


def covariance_spectrum(inputs: Mapping[str, np.ndarray], params: Mapping[str, Any]) -> dict[str, float]:
    """Standardised covariance spectrum through LAPACK.

    Risk class: the hardest one. Standardisation, the Gram matrix and the symmetric
    eigensolver all run in optimised kernels whose blocking and reduction order vary
    with CPU dispatch and thread count.
    """
    matrix = np.asarray(inputs["observations"], dtype=np.float64)
    components = int(params["components"])
    rows = int(matrix.shape[0])

    centred = matrix - matrix.mean(axis=0)
    scale = centred.std(axis=0, ddof=1)
    standardised = centred / np.where(scale == 0.0, 1.0, scale)
    gram = standardised.T @ standardised / (rows - 1)
    eigenvalues, eigenvectors = np.linalg.eigh(gram)
    descending = eigenvalues[::-1]
    leading = eigenvectors[:, -1]

    spectrum = {
        "trace": float(np.trace(gram)),
        "explained_fraction": float(descending[0] / descending.sum()),
        "spectral_gap": float(descending[0] - descending[1]),
        # Eigenvector sign is arbitrary; these are declared non-identifiable.
        "leading_component_0": float(leading[0]),
        "leading_component_1": float(leading[1]),
    }
    for index in range(components):
        spectrum[f"eigenvalue_{index}"] = float(descending[index])
    return spectrum


KERNELS: dict[str, Callable[[Mapping[str, np.ndarray], Mapping[str, Any]], dict[str, float]]] = {
    "percent_identity": percent_identity,
    "profile_logodds": profile_logodds,
    "expression_rank": expression_rank,
    "enrichment_permutation": enrichment_permutation,
    "covariance_spectrum": covariance_spectrum,
}
