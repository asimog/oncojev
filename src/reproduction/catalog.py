"""The three catalogued conjectures under spike, and the work units that replay them.

Statements are quoted verbatim from the public catalog announcement. All three resolve
at the bench, not in compute: no agreement verdict here supports or contradicts the
biological claim. Each work unit instead replays one *evidence-class computation* the
claim rests on, chosen so that the three conjectures together cover five distinct
determinism risk classes.

Tolerances are declared here, before any replay, with a justification. They are never
widened to accommodate an observed spread; a kernel that exceeds its declared tolerance
is reported unstable.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, NamedTuple

from src.reproduction.fixtures import materialize
from src.reproduction.models import ConjectureRecord, RiskClass, TolerancePolicy, WorkUnit

CATALOG = "claude-conjectures"
SOURCE_URL = "https://www.anthropic.com/conjectures"

CONJECTURES: tuple[ConjectureRecord, ...] = (
    ConjectureRecord(
        conjecture_id="CJ-TUBULIN-CCT",
        catalog=CATALOG,
        statement="Eukaryote-like tubulins of a marine bacterium may fold without the chaperonin CCT",
        source_url=SOURCE_URL,
        field="molecular_biology",
        evidence_kinds=("sequence identity", "structure prediction"),
        resolution_path="wet_lab",
    ),
    ConjectureRecord(
        conjecture_id="CJ-SHARK-GPR139",
        catalog=CATALOG,
        statement="Most olfactory receptors in sharks may belong to a largely overlooked GPR139-like family",
        source_url=SOURCE_URL,
        field="molecular_biology",
        evidence_kinds=("family classification", "expression abundance"),
        resolution_path="wet_lab",
    ),
    ConjectureRecord(
        conjecture_id="CJ-LINKAGE-RETRO",
        catalog=CATALOG,
        statement=(
            "Widespread retrotransposition may have scattered conserved genes from ancestral "
            "linkage groups in several invertebrate lineages"
        ),
        source_url=SOURCE_URL,
        field="molecular_biology",
        evidence_kinds=("intron position", "cross-lineage comparison"),
        resolution_path="wet_lab",
    ),
)

EXACT = "Integer or selection arithmetic has no implementation freedom; any deviation is a defect, not rounding."
STREAM = "A specified PCG64 stream and an integer exceedance count must reproduce bit-for-bit."
REDUCTION = "A general matrix product reorders roughly 2.4e3 additions; relative drift near machine epsilon is expected."
SPECTRUM = "Symmetric eigensolvers vary in blocking and reduction order across dispatched kernels and thread counts."


class WorkUnitSpec(NamedTuple):
    work_unit_id: str
    conjecture_id: str
    kernel: str
    risk_class: RiskClass
    fixture: str
    reproduces: str
    params: dict[str, Any]
    tolerance: TolerancePolicy


SPECS: tuple[WorkUnitSpec, ...] = (
    WorkUnitSpec(
        work_unit_id="WU-TUBULIN-IDENTITY",
        conjecture_id="CJ-TUBULIN-CCT",
        kernel="percent_identity",
        risk_class="integer_dp",
        fixture="tubulin_pair",
        reproduces="The pairwise identity figure that places the bacterial tubulin inside the eukaryotic family.",
        params={"match": 1, "mismatch": -1, "gap": -2},
        tolerance=TolerancePolicy(absolute=0.0, relative=0.0, minimum_replicas=3, justification=EXACT),
    ),
    WorkUnitSpec(
        work_unit_id="WU-SHARK-FAMILY-SCAN",
        conjecture_id="CJ-SHARK-GPR139",
        kernel="profile_logodds",
        risk_class="blas_reduction",
        fixture="receptor_family",
        reproduces="The family assignment count behind 'most olfactory receptors' belonging to one family.",
        params={"threshold": 60.0},
        tolerance=TolerancePolicy(absolute=0.0, relative=1e-12, minimum_replicas=3, justification=REDUCTION),
    ),
    WorkUnitSpec(
        work_unit_id="WU-SHARK-ABUNDANCE",
        conjecture_id="CJ-SHARK-GPR139",
        kernel="expression_rank",
        risk_class="order_statistics",
        fixture="nose_expression",
        reproduces="The abundant-nose-RNA ranking cited as expression support for the family.",
        params={"top": 50},
        tolerance=TolerancePolicy(absolute=0.0, relative=0.0, minimum_replicas=3, justification=EXACT),
    ),
    WorkUnitSpec(
        work_unit_id="WU-LINKAGE-ENRICHMENT",
        conjecture_id="CJ-LINKAGE-RETRO",
        kernel="enrichment_permutation",
        risk_class="seeded_randomness",
        fixture="linkage_retention",
        reproduces="The lineage-restricted loss of ancestral linkage retention, tested by permutation.",
        params={"iterations": 2000, "seed": 7},
        tolerance=TolerancePolicy(absolute=0.0, relative=0.0, minimum_replicas=3, justification=STREAM),
    ),
    WorkUnitSpec(
        work_unit_id="WU-LINKAGE-SPECTRUM",
        conjecture_id="CJ-LINKAGE-RETRO",
        kernel="covariance_spectrum",
        risk_class="lapack_spectrum",
        fixture="linkage_observations",
        reproduces="The shared-structure decomposition grouping lineages that scattered the same genes.",
        params={"components": 3},
        tolerance=TolerancePolicy(absolute=0.0, relative=1e-9, minimum_replicas=3, justification=SPECTRUM),
    ),
)


# A threshold placed exactly on an observed replica score. The challenger derived it from
# replica output, which is legitimate: finding the boundary is the adversarial work.
BOUNDARY_THRESHOLD = 220.6757028792751
BOUNDARY_SPEC = WorkUnitSpec(
    work_unit_id="WU-SHARK-FAMILY-BOUNDARY",
    conjecture_id="CJ-SHARK-GPR139",
    kernel="profile_logodds",
    risk_class="blas_reduction",
    fixture="receptor_family",
    reproduces="The same family assignment, with the cut-off placed on a score rather than between scores.",
    params={"threshold": BOUNDARY_THRESHOLD},
    tolerance=TolerancePolicy(absolute=0.0, relative=1e-12, minimum_replicas=3, justification=REDUCTION),
)
BOUNDARY_ARGUMENT = (
    "The accepted verdict for WU-SHARK-FAMILY-SCAN compares continuous scores, which agree to roughly 1e-15. "
    "Its discrete output does not follow. Holding the pinned inputs and kernel fixed and moving only the "
    "cut-off onto an observed score, the assignment count differs between replicas, because a score that is "
    "exactly equal to the cut-off on one replica falls just below it on another. A reproduction system that "
    "compares only continuous values would accept a count that is not reproducible, and 'most receptors belong "
    "to this family' is a claim about the count."
)


def build_unit(spec: WorkUnitSpec, directory: Path) -> tuple[WorkUnit, dict[str, Path]]:
    """Materialise one spec's pinned inputs and bind them into an immutable work unit."""
    written, pins = materialize(spec.fixture, directory)
    return WorkUnit(
        work_unit_id=spec.work_unit_id,
        conjecture_id=spec.conjecture_id,
        kernel=spec.kernel,
        risk_class=spec.risk_class,
        reproduces=spec.reproduces,
        inputs=pins,
        params=spec.params,
        tolerance=spec.tolerance,
    ), written


def build_work_units(directory: Path) -> tuple[tuple[WorkUnit, ...], dict[str, dict[str, Path]]]:
    """Materialise pinned inputs once and bind them into immutable work units."""
    units: list[WorkUnit] = []
    paths: dict[str, dict[str, Path]] = {}
    for spec in SPECS:
        unit, written = build_unit(spec, directory)
        paths[spec.work_unit_id] = written
        units.append(unit)
    return tuple(units), paths
