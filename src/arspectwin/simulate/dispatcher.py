"""Explicit scientific model validation, capability resolution, and operator dispatch (V09.1-C).

Implements the canonical execution pipeline without conflating distinct physical solvers:

    Request
      -> ScientificModelSpec
      -> ScientificModelValidator
      -> CapabilityResolver
      -> ScientificTaskDispatcher
      -> Scientific Operator
      -> Unified Result Contract
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, Literal, TypeVar

from arspectwin.instrument.virtual_twin import VirtualInstrumentConfig
from arspectwin.simulate.capability_registry import (
    DomainIntersectionResult,
    ModelCapabilityRecord,
    evaluate_scientific_compatibility,
    resolve_capability_record,
)
from arspectwin.simulate.scientific_spec import (
    BoltzmannNeutralGasPopulationSpec,
    BoltzmannUpperColumnPopulationSpec,
    MolecularRotationalBoltzmannSpec,
    PrescribedArN2SuperpositionSpec,
    ReducedCRSteadyPopulationSpec,
    ReducedCRTransientPopulationSpec,
    ScientificModelSpec,
)

ResultT = TypeVar("ResultT")

OperatorKey = Literal[
    "ar_boltzmann_broadband",
    "m2_cr_steady_maxwellian",
    "m2_cr_steady_eedf",
    "n2_sps_hund_b",
    "n2_sps_triplet_reference",
    "ar_n2_independent_superposition",
    "transient_ar_i_stiff_cr",
]

ALL_OPERATOR_KEYS: tuple[OperatorKey, ...] = (
    "ar_boltzmann_broadband",
    "m2_cr_steady_maxwellian",
    "m2_cr_steady_eedf",
    "n2_sps_hund_b",
    "n2_sps_triplet_reference",
    "ar_n2_independent_superposition",
    "transient_ar_i_stiff_cr",
)


class ScientificModelValidationError(ValueError):
    """Raised when a ScientificModelSpec fails pre-flight physical compatibility checks."""

    def __init__(self, reasons: tuple[str, ...]) -> None:
        self.reasons = reasons
        super().__init__("；".join(reasons))


class OperatorNotRegisteredError(KeyError):
    """Raised when a resolved scientific operator key has no registered implementation."""


@dataclass(frozen=True)
class ValidatedModelContext:
    """Immutable validated execution context passed to a registered scientific operator."""

    spec: ScientificModelSpec
    capability: ModelCapabilityRecord
    compatibility: DomainIntersectionResult
    operator_key: OperatorKey


class ScientificModelValidator:
    """Validate ScientificModelSpec physical consistency and domain compatibility."""

    def validate(
        self,
        spec: ScientificModelSpec,
        instrument: VirtualInstrumentConfig | None = None,
    ) -> DomainIntersectionResult:
        compat = evaluate_scientific_compatibility(spec, instrument)
        if not compat.compatible:
            raise ScientificModelValidationError(compat.rejection_reasons)
        return compat


class CapabilityResolver:
    """Resolve a validated ScientificModelSpec to its capability record and operator key.

    Each distinct physical solver family maps to its own OperatorKey so steady Boltzmann,
    Maxwellian CR, non-Maxwellian Klein-Rosseland EEDF, Hund (b) N2 SPS, exact 3x3 3Pi
    triplet N2, independent Ar/N2 superposition, and stiff transient CR keep independent
    mathematical solvers.
    """

    def resolve_operator_key(self, spec: ScientificModelSpec) -> OperatorKey:
        pop = spec.population_model
        if isinstance(pop, (BoltzmannUpperColumnPopulationSpec, BoltzmannNeutralGasPopulationSpec)):
            return "ar_boltzmann_broadband"
        if isinstance(pop, ReducedCRSteadyPopulationSpec):
            if pop.eedf_model == "maxwellian":
                return "m2_cr_steady_maxwellian"
            return "m2_cr_steady_eedf"
        if isinstance(pop, MolecularRotationalBoltzmannSpec):
            if spec.radiation_structure.molecular_coupling == "exact_3pi_triplet_reference":
                return "n2_sps_triplet_reference"
            return "n2_sps_hund_b"
        if isinstance(pop, PrescribedArN2SuperpositionSpec):
            return "ar_n2_independent_superposition"
        if isinstance(pop, ReducedCRTransientPopulationSpec):
            return "transient_ar_i_stiff_cr"
        raise ValueError(f"Unsupported population_model kind: {pop.kind!r}")

    def resolve(
        self,
        spec: ScientificModelSpec,
        compatibility: DomainIntersectionResult,
    ) -> ValidatedModelContext:
        capability = resolve_capability_record(spec)
        operator_key = self.resolve_operator_key(spec)
        return ValidatedModelContext(
            spec=spec,
            capability=capability,
            compatibility=compatibility,
            operator_key=operator_key,
        )


class ScientificTaskDispatcher(Generic[ResultT]):
    """Explicit registry-based dispatcher from ScientificModelSpec to scientific operators."""

    def __init__(
        self,
        *,
        validator: ScientificModelValidator | None = None,
        resolver: CapabilityResolver | None = None,
    ) -> None:
        self._validator = validator or ScientificModelValidator()
        self._resolver = resolver or CapabilityResolver()
        self._operators: dict[OperatorKey, Callable[..., ResultT]] = {}

    def register(
        self,
        operator_key: OperatorKey,
        operator: Callable[..., ResultT],
    ) -> None:
        if operator_key in self._operators:
            raise ValueError(f"Operator already registered for key {operator_key!r}")
        self._operators[operator_key] = operator

    def registered_keys(self) -> tuple[OperatorKey, ...]:
        return tuple(self._operators.keys())

    def missing_keys(self) -> tuple[OperatorKey, ...]:
        return tuple(key for key in ALL_OPERATOR_KEYS if key not in self._operators)

    def resolve(
        self,
        spec: ScientificModelSpec,
        *,
        instrument: VirtualInstrumentConfig | None = None,
    ) -> ValidatedModelContext:
        compat = self._validator.validate(spec, instrument)
        return self._resolver.resolve(spec, compat)

    def dispatch(
        self,
        spec: ScientificModelSpec,
        *args: object,
        instrument: VirtualInstrumentConfig | None = None,
        **kwargs: object,
    ) -> ResultT:
        context = self.resolve(spec, instrument=instrument)
        operator = self._operators.get(context.operator_key)
        if operator is None:
            raise OperatorNotRegisteredError(
                f"No scientific operator registered for {context.operator_key!r}"
            )
        return operator(context, *args, **kwargs)
