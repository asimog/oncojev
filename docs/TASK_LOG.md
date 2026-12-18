# Task Log

Completed verification only. Keep the most recent completed task and its immediate
predecessor, newest first; append displaced entries intact to
[Previous Task Log](Archive/PREVIOUS_TASK_LOG.md). The architecture checker rejects
a third level-two entry. Future work belongs only in IMPLEMENTATION_PLAN.

## 2026-12-18 — Reproduction owner and replay determinism spike

Result: a new `src/reproduction` owner delivers pinned reproduction work units, a
dependency-free replica worker, pre-declared tolerance agreement, non-transferable
attribution, adversarial adjudication and a single bridge to the existing admission
gate. The spike replayed five kernels over three catalogued conjectures, quoted
verbatim, across three interpreters with different numpy builds (2.5.3/2.3.4/2.1.3),
OpenBLAS versions (0.3.34.106.0/0.3.30/0.3.27) and requested core types
(Haswell/Prescott/Nehalem, dispatching Haswell/Katmai/Nehalem as verified separately).
`integer_dp`, `order_statistics` and `seeded_randomness` replayed bit-identically;
`blas_reduction` and `lapack_spectrum` agreed only within tolerance at 6.33e-16 and
3.66e-15 relative. An adversarial challenge against the accepted scan verdict was
upheld: holding inputs and kernel fixed and moving only the cut-off onto an observed
score, the assignment count replayed as 132/131/131, so a discrete conclusion drawn
from tolerantly-agreeing continuous values did not reproduce. Every measurement the
spike offered was refused by admission on synthetic fixture origin, as intended.

Implementation: `src/reproduction/{kernels,worker,models,fixtures,catalog,agreement,
ledger,adversarial,evidence_offer,replay,report}.py`, `src/reproduction/README.md`,
`scripts/spike_replay_determinism.py` and `tests/invariants/test_reproduction.py` on
HEAD `4f37c8446aceff4ed81978d5626d343164097214`. Admission, Science, Director,
Researcher, persistence and the capability registry were not modified; the owner
reaches evidence only through the unchanged `admit_scientific_evidence`.

Verification: 31 owning reproduction tests passed in 0.30 s; 68 reproduction plus
architecture-integrity tests in 2.96 s. `scripts/check_architecture.py` and
`git diff --check` passed. The full suite was compared against a clean stashed
worktree: 25 failures with the change, 33 without, and the changed-worktree failure
set is a strict subset of the clean one, so no regression was introduced. Those
failures are pre-existing and provider-network-caused (`api.typesafe.ai` refused by
this session's proxy) in `test_live_mode`, `test_persistence` and
`test_source_contracts`. Retained proof: `evals/results/reproduction-spike-20261218.{json,md}`
and `evals/results/reproduction-spike-20261218-attribution.json`.

Limits: inputs are coordinator fixtures shaped like the cited evidence, so nothing
here reproduces any conjecture's actual claim and nothing supports or contradicts the
three conjectures, all of which resolve experimentally. The three replicas differed on
one host, so replica independence is assumed, not enforced, and collusive agreement
remains indistinguishable from independent agreement. No real public inputs were
acquired and no evidence was admitted. Remaining execution scope is Task 15.

## 2026-10-04 — Production Task 4: canonical operational runtime

Result: both compatibility live launchers delegate cycle/direction arguments to the
ordinary module CLI, removing phase3's independent Researcher lifecycle and the
live-cycle launcher's prescribed scientific procedure. CLI cycle/serve and container
bootstrap reach the same AutonomousService composition and Python scheduler. Existing
sync wrappers delegate to the async cycle owner. Allocation/frontier validation,
fresh Researcher creation, state writes, deterministic admission, terminal atomicity,
recovery, memory and qualification retain their current owners; no new coordinator.

Implementation: `src/__main__.py`, `scripts/run_live_cycle.py`,
`scripts/run_live_phase3.py` and owning entrypoint tests on HEAD
`5f3f4175fb346d8214782439aeae557067a71666` plus preserved source/package fixes.
No current caller of the two old scripts was found outside the new compatibility
checks. Component/qualification/evaluation/export probes still invoke existing owners
in explicit scopes; comprehensive script retirement remains Task 9.

Verification: 134 entrypoint and persistence/lifecycle tests passed in 47.23 s,
covering supplied direction, module/serve/worker delegation, one active Researcher,
persistent Director, fresh local agents, terminal atomicity, recovery and shutdown
drain. Both old launcher regressions were reproduced before replacement. Architecture
and `git diff --check` passed. Exact caller/owner/hash inventory:
`evals/results/production-runtime-convergence-20261004.json`; scoped raw proof in
`var/production-convergence/runtime-owner-tests.log` and saved pre-cutover scripts.
Prior completed bootstrap proof was archived intact.

Limits: offline scripted lifecycle/caller contracts, not scientific utility,
black-box autonomy or deployed confinement. Final native/live/deployment/scientific
qualification remains Tasks 12/13. No scientific store or evidence was changed.
