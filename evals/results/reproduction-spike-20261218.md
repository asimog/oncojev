# Reproduction Report — replay determinism spike

Catalog: `claude-conjectures` · Report `67ef13beb7ad1522` · 2026-12-18 · 3 replica environments

Verdicts describe whether a computation replays across mismatched environments.
They are not scientific findings, and they do not bear on whether any conjecture is true.

## Determinism risk classes

| Risk class | Worst verdict | Upheld challenge | Trustlessly verifiable |
| --- | --- | --- | --- |
| `blas_reduction` | REPLAY_TOLERANT | yes | no |
| `integer_dp` | REPLAY_EXACT | no | yes |
| `lapack_spectrum` | REPLAY_TOLERANT | no | no |
| `order_statistics` | REPLAY_EXACT | no | yes |
| `seeded_randomness` | REPLAY_EXACT | no | yes |

An upheld challenge overrides a passing verdict: the classes marked above agreed on their continuous values and still failed to reproduce a conclusion drawn from them.

## Replica environments

| numpy | BLAS | core type requested | threads |
| --- | --- | --- | --- |
| 2.5.3 | scipy-openblas 0.3.34.106.0 | Haswell | OPENBLAS_NUM_THREADS=1,OMP_NUM_THREADS=1,MKL_NUM_THREADS=unset |
| 2.3.4 | scipy-openblas 0.3.30 | Prescott | OPENBLAS_NUM_THREADS=4,OMP_NUM_THREADS=4,MKL_NUM_THREADS=unset |
| 2.1.3 | scipy-openblas 0.3.27 | Nehalem | OPENBLAS_NUM_THREADS=2,OMP_NUM_THREADS=2,MKL_NUM_THREADS=unset |

## CJ-TUBULIN-CCT

> Eukaryote-like tubulins of a marine bacterium may fold without the chaperonin CCT

Resolves by **wet lab**. Evidence cited: sequence identity, structure prediction. Source: https://www.anthropic.com/conjectures

### `WU-TUBULIN-IDENTITY` — REPLAY_EXACT

- Replays: The pairwise identity figure that places the bacterial tubulin inside the eukaryotic family.
- Kernel `percent_identity`, risk class `integer_dp`, bit-identical across every replica
- Declared tolerance: absolute 0, relative 0 — Integer or selection arithmetic has no implementation freedom; any deviation is a defect, not rounding.
- Observed: max absolute 0, max relative 0 over 3 receipts in 3 environments
- Evidence admission: **refused** (synthetic_fixture_origin) — evidence requires a source-bound or replay-validated measurement


## CJ-SHARK-GPR139

> Most olfactory receptors in sharks may belong to a largely overlooked GPR139-like family

Resolves by **wet lab**. Evidence cited: family classification, expression abundance. Source: https://www.anthropic.com/conjectures

### `WU-SHARK-FAMILY-SCAN` — REPLAY_TOLERANT

- Replays: The family assignment count behind 'most olfactory receptors' belonging to one family.
- Kernel `profile_logodds`, risk class `blas_reduction`, inside the pre-declared tolerance
- Declared tolerance: absolute 0, relative 1e-12 — A general matrix product reorders roughly 2.4e3 additions; relative drift near machine epsilon is expected.
- Observed: max absolute 7.27596e-12, max relative 6.32707e-16 over 3 receipts in 3 environments
- Evidence admission: **refused** (synthetic_fixture_origin) — evidence requires a source-bound or replay-validated measurement

### `WU-SHARK-ABUNDANCE` — REPLAY_EXACT

- Replays: The abundant-nose-RNA ranking cited as expression support for the family.
- Kernel `expression_rank`, risk class `order_statistics`, bit-identical across every replica
- Declared tolerance: absolute 0, relative 0 — Integer or selection arithmetic has no implementation freedom; any deviation is a defect, not rounding.
- Observed: max absolute 0, max relative 0 over 3 receipts in 3 environments
- Evidence admission: **refused** (synthetic_fixture_origin) — evidence requires a source-bound or replay-validated measurement


## CJ-LINKAGE-RETRO

> Widespread retrotransposition may have scattered conserved genes from ancestral linkage groups in several invertebrate lineages

Resolves by **wet lab**. Evidence cited: intron position, cross-lineage comparison. Source: https://www.anthropic.com/conjectures

### `WU-LINKAGE-ENRICHMENT` — REPLAY_EXACT

- Replays: The lineage-restricted loss of ancestral linkage retention, tested by permutation.
- Kernel `enrichment_permutation`, risk class `seeded_randomness`, bit-identical across every replica
- Declared tolerance: absolute 0, relative 0 — A specified PCG64 stream and an integer exceedance count must reproduce bit-for-bit.
- Observed: max absolute 0, max relative 0 over 3 receipts in 3 environments
- Evidence admission: **refused** (synthetic_fixture_origin) — evidence requires a source-bound or replay-validated measurement

### `WU-LINKAGE-SPECTRUM` — REPLAY_TOLERANT

- Replays: The shared-structure decomposition grouping lineages that scattered the same genes.
- Kernel `covariance_spectrum`, risk class `lapack_spectrum`, inside the pre-declared tolerance
- Declared tolerance: absolute 0, relative 1e-09 — Symmetric eigensolvers vary in blocking and reduction order across dispatched kernels and thread counts.
- Observed: max absolute 1.24345e-14, max relative 3.66434e-15 over 3 receipts in 3 environments
- Excluded as non-identifiable: `leading_component_0`, `leading_component_1`
- Evidence admission: **refused** (synthetic_fixture_origin) — evidence requires a source-bound or replay-validated measurement


## Adversarial validation

A challenge must carry its own pinned work unit and its own replayed verdict.

### `FC-SHARK-BOUNDARY` — upheld

- Attacks `WU-SHARK-FAMILY-SCAN` by `parameter sensitivity`
- Counter unit `WU-SHARK-FAMILY-BOUNDARY` replayed REPLAY_UNSTABLE across 3 environments
- Under an admissible parameter the same pinned inputs stop replaying at all, so the accepted agreement held only for the parameter that was chosen.
- Decisive values: `assigned_count`, `assigned_fraction`
- Counter consensus: `assigned_count`=131, `assigned_fraction`=0.3275, `query_count`=400, `score_max`=268.875, `score_mean`=118.136, `score_min`=-14.0377, `score_sum`=47254.2
- Credit awarded: yes

> The accepted verdict for WU-SHARK-FAMILY-SCAN compares continuous scores, which agree to roughly 1e-15. Its discrete output does not follow. Holding the pinned inputs and kernel fixed and moving only the cut-off onto an observed score, the assignment count differs between replicas, because a score that is exactly equal to the cut-off on one replica falls just below it on another. A reproduction system that compares only continuous values would accept a count that is not reproducible, and 'most receptors belong to this family' is a claim about the count.

## Limitations

- Inputs are pinned coordinator fixtures shaped like the cited evidence, not the cited evidence.
- All three conjectures resolve experimentally; nothing here supports or contradicts any of them.
- Replicas differed in interpreter, numpy, BLAS kernel and thread count on one host, not across owners.
- Independent agreement and collusive agreement are indistinguishable to the agreement owner.
