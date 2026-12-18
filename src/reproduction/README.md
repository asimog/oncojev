# Reproduction owner

Distributed reproduction of catalogued conjectures: pinned work units, replay
agreement across untrusted replicas, non-transferable attribution and adversarial
falsification. This document records the owning decision and boundaries; unfinished
scope lives in [the implementation plan](../../docs/IMPLEMENTATION_PLAN.md) and
completed proof in [the task log](../../docs/TASK_LOG.md).

## Decision

Reproduction is a separate owner beside Science rather than an extension of it,
because its trust model is inverted. Science measures inputs this system owns inside
a controlled sandbox. Reproduction accepts measurements from machines it does not
control, and establishes only that a pinned computation replays. Collapsing the two
would let an untrusted replica's output reach the evidence path.

Two tiers, deliberately unequal:

- **Trustless.** Replay and verification. [`worker.py`](worker.py) depends on numpy
  and the standard library alone, verifies every pinned input before execution, and
  needs no provider key and no network. Anyone may run it; anyone may check it.
- **Trusted.** Conjecture generation and agentic investigation keep their existing
  owners (Director, Researcher, Science). Their output is a claim, and it becomes
  reproducible work only once compiled into a pinned work unit.

Agreement is not evidence. [`evidence_offer.py`](evidence_offer.py) builds the
measurement a replay-agreed unit would offer and hands it to the existing
`src.science.admission` gate, which decides alone. A fixture-backed unit declares
`origin="synthetic"` and is refused. Reproduction holds no power to overrule that.

## Boundaries

| Owner | Authority and boundary |
| --- | --- |
| [`kernels.py`](kernels.py) | Pure functions of pinned inputs. No application imports, no I/O, no authority. Declares which values are mathematically non-identifiable. |
| [`worker.py`](worker.py) | Verifies pinned bytes and executes one kernel. Fails closed on digest mismatch or unknown kernel. Reports its own environment; asserts nothing about science. |
| [`agreement.py`](agreement.py) | Compares receipts under a tolerance declared before replay. Cannot widen that tolerance, and cannot distinguish independent agreement from collusion. |
| [`ledger.py`](ledger.py) | Append-only attribution. Derives the holder from the receipt, exposes no transfer, split or spend, and refuses credit for an unstable or insufficient verdict. |
| [`adversarial.py`](adversarial.py) | Adjudicates challenges that carry their own pinned unit and replayed verdict. Refers undecidable statement mismatch to review instead of upholding it. |
| [`evidence_offer.py`](evidence_offer.py) | The only bridge to admission. Declares true input origin and records the gate's decision, including refusal. |
| [`catalog.py`](catalog.py) / [`fixtures.py`](fixtures.py) | Quoted conjecture statements, declared tolerances and content-addressed bounded inputs. Fixtures are shaped like cited evidence and are never that evidence. |

## Invariants

- A replay receipt is bound to the contributor and environment that produced it, and
  credit cannot move between contributors: the holder is derived, never supplied.
- An agreement verdict requires at least the declared number of *distinct*
  environments. Repeated receipts from one environment stay `REPLAY_INSUFFICIENT`.
- Operational replica failure is recorded as failure. It is never a disagreeing
  measurement and never a scientific negative.
- Values declared non-identifiable (sign-arbitrary eigenvector components) are
  excluded from comparison rather than reported as instability.
- An upheld challenge overrides a passing verdict: a broken risk class is not
  trustlessly verifiable, whatever its own units reported.
- Fixture-backed measurements cannot become evidence. Admission refuses them on
  origin, independently of any agreement verdict.

## Scope actually demonstrated

The replay determinism spike covers five kernels over three catalogued conjectures,
replayed across three interpreters with different numpy builds, OpenBLAS versions and
requested core types. It establishes which classes of reproduction work replay, and
nothing about the biology of the conjectures it names, all three of which resolve
experimentally. Replica environments differed on one host, not across owners, so
independence is assumed rather than enforced. The reported core type is the dispatch
override requested; this OpenBLAS build does not export the dispatched core name.
Real public inputs remain unacquired, which is why every measurement in the spike is
refused by admission.
