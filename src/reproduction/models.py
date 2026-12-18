"""Typed records for distributed conjecture reproduction.

These records carry replay agreement, attribution and falsification. None of them is
scientific evidence: agreement across replicas establishes that a computation is
reproducible, not that its conclusion is true. The only path from a measurement to
`ScientificEvidence` remains `src.science.admission`, which independently requires
source or sandbox origin, provenance and immutable source references.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from src.provenance import content_hash

RiskClass = Literal["integer_dp", "blas_reduction", "order_statistics", "seeded_randomness", "lapack_spectrum"]
Verdict = Literal["REPLAY_EXACT", "REPLAY_TOLERANT", "REPLAY_UNSTABLE", "REPLAY_INSUFFICIENT"]


class ConjectureRecord(BaseModel, frozen=True):
    """One catalogued candidate discovery, quoted rather than paraphrased."""

    conjecture_id: str = Field(min_length=1, max_length=200)
    catalog: str = Field(min_length=1, max_length=100)
    statement: str = Field(min_length=1, max_length=1000)
    source_url: str = Field(min_length=1, max_length=500)
    field: Literal["molecular_biology", "physics", "mathematics"]
    evidence_kinds: tuple[str, ...] = Field(min_length=1, max_length=20)
    resolution_path: Literal["wet_lab", "computational", "formal_proof"]
    retrieved_statement_verbatim: bool = True

    @model_validator(mode="after")
    def quoted_claim(self):
        if not self.retrieved_statement_verbatim:
            raise ValueError("a catalogued conjecture must retain its verbatim statement")
        return self


class InputPin(BaseModel, frozen=True):
    """A content-addressed input. Origin decides whether admission is even possible."""

    name: str = Field(min_length=1, max_length=100)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    byte_length: int = Field(gt=0)
    origin: Literal["source", "synthetic_fixture"]
    retrieval: str = Field(min_length=1, max_length=500)


class EnvironmentFingerprint(BaseModel, frozen=True):
    """What a replica actually ran, as reported by the replica itself."""

    python_version: str = Field(min_length=1, max_length=50)
    numpy_version: str = Field(min_length=1, max_length=50)
    blas_name: str = Field(min_length=1, max_length=100)
    blas_version: str = Field(min_length=1, max_length=100)
    coretype_requested: str = Field(min_length=1, max_length=50)
    threads: str = Field(min_length=1, max_length=200)
    machine: str = Field(min_length=1, max_length=50)
    system: str = Field(min_length=1, max_length=50)

    @property
    def fingerprint_id(self) -> str:
        return content_hash(self.model_dump(mode="json"))


class TolerancePolicy(BaseModel, frozen=True):
    """Declared before replay, never fitted to the observed spread."""

    absolute: float = Field(ge=0.0, allow_inf_nan=False)
    relative: float = Field(ge=0.0, allow_inf_nan=False)
    minimum_replicas: int = Field(ge=2, le=100)
    justification: str = Field(min_length=1, max_length=400)


class WorkUnit(BaseModel, frozen=True):
    """A replayable unit: pinned inputs, a pinned kernel and a declared tolerance."""

    work_unit_id: str = Field(min_length=1, max_length=200)
    conjecture_id: str = Field(min_length=1, max_length=200)
    kernel: str = Field(min_length=1, max_length=100)
    risk_class: RiskClass
    reproduces: str = Field(min_length=1, max_length=400)
    inputs: tuple[InputPin, ...] = Field(min_length=1, max_length=20)
    params: dict[str, Any] = Field(default_factory=dict)
    tolerance: TolerancePolicy

    @model_validator(mode="after")
    def distinct_inputs(self):
        names = [pin.name for pin in self.inputs]
        if len(set(names)) != len(names):
            raise ValueError("work unit inputs must have distinct names")
        return self

    @property
    def manifest_id(self) -> str:
        """Identity over the pinned contract only, excluding the assigned identifier."""
        return content_hash({
            "conjecture": self.conjecture_id,
            "kernel": self.kernel,
            "inputs": [pin.model_dump(mode="json") for pin in self.inputs],
            "params": self.params,
        })

    @property
    def admissible_origin(self) -> bool:
        """Synthetic fixtures can prove replay agreement but never scientific evidence."""
        return all(pin.origin == "source" for pin in self.inputs)


class ReplayReceipt(BaseModel, frozen=True):
    """One replica's completed replay, bound to the contributor that produced it."""

    work_unit_id: str = Field(min_length=1, max_length=200)
    manifest_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    contributor_id: str = Field(min_length=1, max_length=200)
    environment: EnvironmentFingerprint
    values: dict[str, float] = Field(min_length=1)
    produced_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @model_validator(mode="after")
    def finite_values(self):
        for key, value in self.values.items():
            number = float(value)
            if number != number or number in (float("inf"), float("-inf")):
                raise ValueError(f"replay values must be finite: {key}")
        return self

    @property
    def receipt_id(self) -> str:
        return content_hash({
            "manifest": self.manifest_id,
            "contributor": self.contributor_id,
            "environment": self.environment.fingerprint_id,
            "values": {key: repr(value) for key, value in sorted(self.values.items())},
        })

    @property
    def value_digest(self) -> str:
        """Exact bit pattern of the comparable values, for byte-equality checks."""
        return content_hash({key: repr(value) for key, value in sorted(self.values.items())})


class ReplayFailure(BaseModel, frozen=True):
    """An operational failure. Never a disagreeing measurement or a scientific negative."""

    work_unit_id: str = Field(min_length=1, max_length=200)
    contributor_id: str = Field(min_length=1, max_length=200)
    environment_label: str = Field(min_length=1, max_length=200)
    failure: str = Field(min_length=1, max_length=1000)


class AgreementVerdict(BaseModel, frozen=True):
    """Whether independent replicas agree, and on exactly which values."""

    work_unit_id: str = Field(min_length=1, max_length=200)
    manifest_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    verdict: Verdict
    distinct_environments: int = Field(ge=0)
    receipt_count: int = Field(ge=0)
    failed_replicas: int = Field(ge=0)
    compared_keys: tuple[str, ...] = ()
    excluded_keys: tuple[str, ...] = ()
    max_absolute_deviation: float = Field(ge=0.0, allow_inf_nan=False)
    max_relative_deviation: float = Field(ge=0.0, allow_inf_nan=False)
    disagreeing_keys: tuple[str, ...] = ()
    limitations: tuple[str, ...] = (
        "Replay agreement establishes computational reproducibility, not scientific truth.",
        "Agreement among colluding replicas is indistinguishable from agreement among independent ones.",
    )

    @model_validator(mode="after")
    def verdict_contract(self):
        if self.verdict == "REPLAY_INSUFFICIENT":
            if self.disagreeing_keys:
                raise ValueError("an insufficient replica set cannot report disagreement")
            return self
        if self.distinct_environments < 2:
            raise ValueError("an agreement verdict requires at least two distinct environments")
        if self.verdict == "REPLAY_EXACT" and (self.max_absolute_deviation or self.disagreeing_keys):
            raise ValueError("exact agreement admits no deviation")
        if self.verdict == "REPLAY_UNSTABLE" and not self.disagreeing_keys:
            raise ValueError("an unstable verdict must name the values that disagree")
        if self.verdict == "REPLAY_TOLERANT" and self.disagreeing_keys:
            raise ValueError("tolerant agreement cannot also report disagreeing values")
        return self


class AttributionEntry(BaseModel, frozen=True):
    """Non-transferable credit for verified work.

    Credit is bound to the contributor that produced the underlying receipt. There is
    no holder field to reassign, no amount to divide and no operation that moves an
    entry between contributors. Credit is counted, never spent.
    """

    entry_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    contributor_id: str = Field(min_length=1, max_length=200)
    work_unit_id: str = Field(min_length=1, max_length=200)
    receipt_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    kind: Literal["replication", "falsification", "first_independent_replica"]
    verdict: Verdict
    recorded_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    transferable: Literal[False] = False


class FalsificationClaim(BaseModel, frozen=True):
    """An adversarial challenge that must itself be replayable to count.

    A challenge names the accepted verdict it attacks and supplies its own work unit
    plus receipts. Prose alone cannot retire a finding, and a challenge that fails to
    replicate is recorded without credit.
    """

    claim_id: str = Field(min_length=1, max_length=200)
    challenged_work_unit_id: str = Field(min_length=1, max_length=200)
    challenged_manifest_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    contributor_id: str = Field(min_length=1, max_length=200)
    mechanism: Literal[
        "environment_dependence", "input_substitution", "parameter_sensitivity", "statement_mismatch"
    ]
    argument: str = Field(min_length=1, max_length=2000)
    counter_work_unit: WorkUnit
    counter_verdict: AgreementVerdict | None = None
    outcome: Literal["submitted", "upheld", "not_demonstrated"] = "submitted"

    @model_validator(mode="after")
    def demonstrated_outcome(self):
        if self.outcome == "submitted":
            if self.counter_verdict is not None:
                raise ValueError("a submitted challenge has not yet been replayed")
            return self
        if self.counter_verdict is None or self.counter_verdict.work_unit_id != self.counter_work_unit.work_unit_id:
            raise ValueError("a decided challenge requires its own exact replayed verdict")
        return self
