"""Authoritative R1 scientific quantity dictionary, orthogonal model taxonomy, and presets.

Implements ADR-0029 (adopted in V0.8-R1) and owner decisions D-R1-01, D-R1-02, D-R1-03:
- Separates species composition, population/kinetics model, radiation structure, radiative
  transfer, and numerical spectral representation into orthogonal typed contracts.
- Splits ambiguous Ar II abundance into three distinct physical quantities:
  ``ar_ii_to_ar_i_density_ratio`` (r = n_Ar+ / n_Ar),
  ``single_ionization_fraction`` (x = n_Ar+ / (n_Ar + n_Ar+)), and
  ``ar_ii_to_ar_i_upper_column_ratio`` (N_u,II / N_u,I).
- Demotes the eight legacy ``VirtualPhysicsMode`` identifiers to ``ScientificPreset`` entries
  mapping losslessly onto the layered ``ScientificModelSpec``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Annotated, Any, Literal, Self

from pydantic import BeforeValidator, ConfigDict, Field, model_validator

from arspectwin.schemas import StrictModel, WavelengthMedium


def _reject_bool_num(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("numeric scientific parameter does not accept bool")
    return value


NoBoolFloat = Annotated[float, BeforeValidator(_reject_bool_num)]

SpeciesId = Literal["Ar I", "Ar II", "N2"]
CouplingRegime = Literal["single_species", "independent_superposition"]
TemporalRegime = Literal["steady_state", "transient"]
MolecularCouplingModel = Literal["hund_case_b_spin_summed", "exact_3pi_triplet_reference"]
PhotonEnergyConventionName = Literal["level_energy_difference", "hc_over_tabulated_wavelength"]
TransferMode = Literal["optically_thin", "uniform_slab"]
BroadeningModelName = Literal["doppler_gas_temperature", "physical_plasma", "manual"]
SelfAbsorptionModelName = Literal[
    "none", "boltzmann_lower_levels", "explicit_4s_metastable_override"
]
ScientificPresetId = Literal[
    "ar_i",
    "ar_i_ar_ii",
    "n2_sps",
    "n2_triplet",
    "m2_cr",
    "m2_eedf",
    "ar_n2",
    "transient_ar_i",
]


@dataclass(frozen=True)
class PhysicalQuantityEntry:
    """Single authoritative definition in the ArSpecTwin physical quantity dictionary."""

    field_name: str
    symbol: str
    unit: str
    definition: str
    domain: str
    mutually_exclusive_with: tuple[str, ...] = ()
    legacy_aliases: tuple[str, ...] = ()


PHYSICAL_QUANTITY_DICTIONARY: tuple[PhysicalQuantityEntry, ...] = (
    PhysicalQuantityEntry(
        field_name="excitation_temperature_eV",
        symbol="T_exc",
        unit="eV",
        definition="Effective Boltzmann excitation temperature for Ar I upper-level distribution.",
        domain="(0.1, 10.0] eV",
    ),
    PhysicalQuantityEntry(
        field_name="ar_ii_excitation_temperature_eV",
        symbol="T_exc,II",
        unit="eV",
        definition="Independent Boltzmann excitation temperature for Ar II ionic upper levels.",
        domain="(0.2, 15.0] eV",
    ),
    PhysicalQuantityEntry(
        field_name="electron_temperature_eV",
        symbol="T_e",
        unit="eV",
        definition="Electron temperature driving Maxwellian CR rates and continuum emission.",
        domain="[1.0, 5.0] eV (M2 tabulated CR); (0.1, 25.0] eV (broadband)",
    ),
    PhysicalQuantityEntry(
        field_name="gas_temperature_K",
        symbol="T_g",
        unit="K",
        definition="Heavy-particle translational gas temperature controlling Doppler/vdW widths.",
        domain="[100, 20000] K",
    ),
    PhysicalQuantityEntry(
        field_name="n2_rotational_temperature_K",
        symbol="T_rot",
        unit="K",
        definition="Rotational Boltzmann temperature for N2 C 3Pi_u (v'=0) manifold.",
        domain="[150, 3000] K",
    ),
    PhysicalQuantityEntry(
        field_name="neutral_argon_density_m3",
        symbol="n_Ar",
        unit="m^-3",
        definition="Neutral ground-referenced Ar I volume number density along a uniform path.",
        domain="(0, 1e26] m^-3",
        mutually_exclusive_with=("total_upper_column_density_m2",),
    ),
    PhysicalQuantityEntry(
        field_name="electron_density_m3",
        symbol="n_e",
        unit="m^-3",
        definition="Free electron number density for CR kinetics, Stark broadening, and continuum.",
        domain="[0, 1e24] m^-3 (model-specific upper bounds apply)",
    ),
    PhysicalQuantityEntry(
        field_name="line_of_sight_m",
        symbol="L",
        unit="m",
        definition="Uniform plasma emission/absorption path length.",
        domain="(0, 100] m",
    ),
    PhysicalQuantityEntry(
        field_name="total_upper_column_density_m2",
        symbol="N_upper",
        unit="m^-2",
        definition=(
            "Total Ar I column density summed over selected upper levels in "
            "boltzmann_upper_column mode: N_u = N_upper * g_u exp(-E_u/kT) / sum g_j exp(-E_j/kT)."
        ),
        domain="(0, 1e26] m^-2",
        mutually_exclusive_with=("neutral_argon_density_m3",),
    ),
    PhysicalQuantityEntry(
        field_name="n2_upper_v0_column_density_m2",
        symbol="N_upper(v'=0)",
        unit="m^-2",
        definition="Total column density of N2 C 3Pi_u (v'=0) upper vibronic state.",
        domain="(0, 1e21] m^-2",
    ),
    PhysicalQuantityEntry(
        field_name="ar_ii_to_ar_i_density_ratio",
        symbol="r = n_Ar+ / n_Ar",
        unit="1 (dimensionless)",
        definition=(
            "Ratio of singly-ionized Ar II volume density to neutral Ar I density in "
            "boltzmann_neutral_gas mode (n_Ar+ = r * n_Ar). Zero disables Ar II emission."
        ),
        domain="[0, 10] (r >= 0)",
        mutually_exclusive_with=(
            "single_ionization_fraction",
            "ar_ii_to_ar_i_upper_column_ratio",
        ),
        legacy_aliases=("ar_ii_ion_fraction",),
    ),
    PhysicalQuantityEntry(
        field_name="single_ionization_fraction",
        symbol="x = n_Ar+ / (n_Ar + n_Ar+)",
        unit="1 (dimensionless)",
        definition=(
            "True single-ionization fraction of argon in boltzmann_neutral_gas mode; "
            "maps to density ratio r = x / (1 - x). Zero disables Ar II emission."
        ),
        domain="[0, 1) (0 <= x < 1)",
        mutually_exclusive_with=(
            "ar_ii_to_ar_i_density_ratio",
            "ar_ii_to_ar_i_upper_column_ratio",
        ),
    ),
    PhysicalQuantityEntry(
        field_name="ar_ii_to_ar_i_upper_column_ratio",
        symbol="N_upper,II / N_upper,I",
        unit="1 (dimensionless)",
        definition=(
            "Ratio of selected Ar II upper-level total column density to Ar I upper-level "
            "total column density in boltzmann_upper_column mode. Zero disables Ar II emission."
        ),
        domain="[0, 10] (>= 0)",
        mutually_exclusive_with=(
            "ar_ii_to_ar_i_density_ratio",
            "single_ionization_fraction",
        ),
        legacy_aliases=("ar_ii_ion_fraction",),
    ),
)

PHYSICAL_QUANTITY_BY_NAME: dict[str, PhysicalQuantityEntry] = {
    entry.field_name: entry for entry in PHYSICAL_QUANTITY_DICTIONARY
}


def ion_density_ratio_from_ionization_fraction(single_ionization_fraction: float) -> float:
    """Convert single-ionization fraction x = n_Ar+ / (n_Ar + n_Ar+) to r = n_Ar+ / n_Ar."""
    if not math.isfinite(single_ionization_fraction) or not (
        0.0 <= single_ionization_fraction < 1.0
    ):
        raise ValueError("single_ionization_fraction must satisfy 0 <= x < 1")
    return single_ionization_fraction / (1.0 - single_ionization_fraction)


def ionization_fraction_from_ion_density_ratio(ion_to_neutral_density_ratio: float) -> float:
    """Convert dimensionless r to x and reject ratios without a faithful float round trip."""
    ratio = ion_to_neutral_density_ratio
    if not math.isfinite(ratio) or ratio < 0.0:
        raise ValueError("ar_ii_to_ar_i_density_ratio must be finite and >= 0")
    denominator = 1.0 + ratio
    # Evaluate the small quantity directly at either end of the fraction interval.
    fraction = ratio / denominator if ratio <= 1.0 else 1.0 - 1.0 / denominator
    max_ratio = ion_density_ratio_from_ionization_fraction(math.nextafter(1.0, 0.0))
    if ratio > max_ratio or fraction >= 1.0 or not math.isclose(
        ion_density_ratio_from_ionization_fraction(fraction), ratio, rel_tol=8 * math.ulp(1.0),
    ):
        raise ValueError("density ratio cannot be faithfully represented as an ionization fraction")
    return fraction


class SpeciesCompositionSpec(StrictModel):
    """Explicit species membership and coupling declaration (L0/L1)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    species: tuple[SpeciesId, ...] = Field(min_length=1)
    coupling_regime: CouplingRegime = "single_species"

    @model_validator(mode="after")
    def _validate_species_coupling(self) -> Self:
        if len(set(self.species)) != len(self.species):
            raise ValueError("species list must not contain duplicates")
        if len(self.species) == 1 and self.coupling_regime != "single_species":
            raise ValueError("single species requires coupling_regime='single_species'")
        if len(self.species) > 1 and self.coupling_regime == "single_species":
            raise ValueError("multi-species composition requires an explicit multi-species regime")
        return self


class BoltzmannUpperColumnPopulationSpec(StrictModel):
    """Boltzmann distribution normalized over selected upper-level column density (D-R1-01)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["boltzmann_upper_column"] = "boltzmann_upper_column"
    excitation_temperature_eV: NoBoolFloat = Field(gt=0.1, le=10.0)
    total_upper_column_density_m2: NoBoolFloat = Field(gt=0.0, le=1.0e26)
    ar_ii_to_ar_i_upper_column_ratio: NoBoolFloat | None = Field(default=None, ge=0.0, le=10.0)
    ar_ii_excitation_temperature_eV: NoBoolFloat | None = Field(default=None, gt=0.2, le=15.0)

    @model_validator(mode="after")
    def _validate_ar_ii_pair(self) -> Self:
        has_ratio = self.ar_ii_to_ar_i_upper_column_ratio is not None
        has_temp = self.ar_ii_excitation_temperature_eV is not None
        if has_ratio != has_temp:
            raise ValueError(
                "boltzmann_upper_column Ar II requires both ar_ii_to_ar_i_upper_column_ratio "
                "and ar_ii_excitation_temperature_eV together"
            )
        return self


class BoltzmannNeutralGasPopulationSpec(StrictModel):
    """Truncated Boltzmann population anchored to neutral Ar density and path length (D-R1-01)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["boltzmann_neutral_gas"] = "boltzmann_neutral_gas"
    excitation_temperature_eV: NoBoolFloat = Field(gt=0.1, le=10.0)
    neutral_argon_density_m3: NoBoolFloat = Field(gt=0.0, le=1.0e26)
    line_of_sight_m: NoBoolFloat = Field(gt=0.0, le=100.0)
    ar_ii_to_ar_i_density_ratio: NoBoolFloat | None = Field(default=None, ge=0.0, le=10.0)
    single_ionization_fraction: NoBoolFloat | None = Field(default=None, ge=0.0, lt=1.0)
    ar_ii_excitation_temperature_eV: NoBoolFloat | None = Field(default=None, gt=0.2, le=15.0)

    @model_validator(mode="after")
    def _validate_ar_ii_abundance(self) -> Self:
        if (
            self.ar_ii_to_ar_i_density_ratio is not None
            and self.single_ionization_fraction is not None
        ):
            raise ValueError(
                "specify at most one of ar_ii_to_ar_i_density_ratio or single_ionization_fraction"
            )
        has_abundance = (
            self.ar_ii_to_ar_i_density_ratio is not None
            or self.single_ionization_fraction is not None
        )
        has_temp = self.ar_ii_excitation_temperature_eV is not None
        if has_abundance != has_temp:
            raise ValueError(
                "boltzmann_neutral_gas Ar II requires both an explicit ion abundance field "
                "and ar_ii_excitation_temperature_eV"
            )
        return self

    def resolved_ar_ii_density_ratio(self) -> float | None:
        if self.ar_ii_to_ar_i_density_ratio is not None:
            return float(self.ar_ii_to_ar_i_density_ratio)
        if self.single_ionization_fraction is not None:
            return ion_density_ratio_from_ionization_fraction(
                float(self.single_ionization_fraction)
            )
        return None


class ReducedCRSteadyPopulationSpec(StrictModel):
    """Steady-state 15-state Ar I reduced CR kinetics (Maxwellian or tabulated EEDF)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["reduced_cr_steady"] = "reduced_cr_steady"
    eedf_model: Literal["maxwellian", "tabulated_eedf"] = "maxwellian"
    line_of_sight_m: NoBoolFloat = Field(gt=0.0, le=5.0)
    electron_density_m3: NoBoolFloat = Field(gt=0.0, le=1.0e22)
    neutral_argon_density_m3: NoBoolFloat = Field(gt=0.0, le=1.0e26)
    electron_temperature_eV: NoBoolFloat | None = Field(default=None, ge=1.0, le=5.0)
    beta_1s4: NoBoolFloat = Field(default=0.01, ge=0.0, le=1.0)
    beta_1s2: NoBoolFloat = Field(default=0.1, ge=0.0, le=1.0)
    onset_policy: Literal["clipped_table", "zero_onset"] | None = None
    energy_gap_convention: Literal["atomic_gap", "nominal_threshold"] | None = None
    review_status: Literal["simulation_assumption_only", "unreviewed"] = (
        "simulation_assumption_only"
    )

    @model_validator(mode="after")
    def _validate_eedf_consistency(self) -> Self:
        if self.eedf_model == "maxwellian" and self.electron_temperature_eV is None:
            raise ValueError("maxwellian reduced_cr_steady requires electron_temperature_eV")
        if self.eedf_model == "tabulated_eedf":
            if self.electron_temperature_eV is not None:
                raise ValueError(
                    "tabulated_eedf reduced_cr_steady forbids scalar electron_temperature_eV"
                )
            if self.review_status != "unreviewed":
                raise ValueError(
                    "tabulated_eedf reduced_cr_steady must carry review_status='unreviewed'"
                )
        return self


class ReducedCRTransientPopulationSpec(StrictModel):
    """Stiff time-resolved 15-state Ar I Maxwellian CR kinetics (HiPIMS)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["reduced_cr_transient"] = "reduced_cr_transient"
    time_s: tuple[NoBoolFloat, ...] = Field(min_length=2, max_length=64)
    electron_temperature_eV: tuple[NoBoolFloat, ...] = Field(min_length=2, max_length=64)
    electron_density_m3: tuple[NoBoolFloat, ...] = Field(min_length=2, max_length=64)
    neutral_argon_density_m3: NoBoolFloat = Field(ge=1.0e18, le=1.0e23)
    line_of_sight_m: NoBoolFloat = Field(gt=0.0, le=5.0)
    method: Literal["Radau", "BDF"] = "Radau"


class MolecularRotationalBoltzmannSpec(StrictModel):
    """Prescribed rotational Boltzmann population for N2 SPS C 3Pi_u (v'=0)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["molecular_rotational_boltzmann"] = "molecular_rotational_boltzmann"
    rotational_temperature_K: NoBoolFloat = Field(ge=150.0, le=3000.0)
    upper_v0_column_density_m2: NoBoolFloat = Field(gt=0.0, le=1.0e21)


class PrescribedArN2SuperpositionSpec(StrictModel):
    """Independent prescribed-population Ar I (2 synthetic lines) + N2 SPS superposition."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["prescribed_ar_n2_superposition"] = "prescribed_ar_n2_superposition"
    line_of_sight_m: NoBoolFloat = Field(gt=0.0, le=5.0)
    ar_blend_upper_density_m3: NoBoolFloat = Field(gt=0.0)
    ar_isolated_upper_density_m3: NoBoolFloat = Field(gt=0.0)
    ar_gaussian_sigma_m: NoBoolFloat | None = Field(default=None, gt=0.0)
    n2_rotational_temperature_K: NoBoolFloat = Field(ge=150.0, le=3000.0)
    n2_upper_v0_column_density_m2: NoBoolFloat = Field(gt=0.0, le=1.0e21)
    ar_source_kind: Literal["synthetic_uv_illustration_2lines"] = (
        "synthetic_uv_illustration_2lines"
    )


PopulationModelSpec = Annotated[
    BoltzmannUpperColumnPopulationSpec
    | BoltzmannNeutralGasPopulationSpec
    | ReducedCRSteadyPopulationSpec
    | ReducedCRTransientPopulationSpec
    | MolecularRotationalBoltzmannSpec
    | PrescribedArN2SuperpositionSpec,
    Field(discriminator="kind"),
]


class RadiationStructureSpec(StrictModel):
    """L2 intrinsic line-profile, molecular coupling, and photon-energy assumptions."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    broadening_mode: BroadeningModelName = "doppler_gas_temperature"
    gas_temperature_K: NoBoolFloat | None = Field(default=None, ge=100.0, le=20000.0)
    gaussian_sigma_m: NoBoolFloat | None = Field(default=None, ge=0.0)
    lorentz_hwhm_m: NoBoolFloat = Field(default=0.0, ge=0.0)
    molecular_coupling: MolecularCouplingModel | None = None
    photon_energy_convention: PhotonEnergyConventionName = "level_energy_difference"
    include_continuum: bool = False

    @model_validator(mode="after")
    def _require_doppler_temperature(self) -> Self:
        if self.broadening_mode == "doppler_gas_temperature" and self.gas_temperature_K is None:
            raise ValueError("doppler_gas_temperature requires explicit gas_temperature_K")
        return self


class TransferModelSpec(StrictModel):
    """L3 radiative transfer assumption."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    mode: TransferMode = "optically_thin"
    self_absorption_mode: SelfAbsorptionModelName = "none"

    @model_validator(mode="after")
    def _validate_transfer(self) -> Self:
        if self.mode == "optically_thin" and self.self_absorption_mode != "none":
            raise ValueError("optically_thin transfer forbids self_absorption_mode != 'none'")
        if self.mode == "uniform_slab" and self.self_absorption_mode == "none":
            raise ValueError("uniform_slab transfer requires an explicit self_absorption_mode")
        return self


class SpectralRepresentationSpec(StrictModel):
    """Numerical spectral representation decoupled from physical state (A08)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    wavelength_medium: Literal[WavelengthMedium.VACUUM, WavelengthMedium.AIR] = (
        WavelengthMedium.VACUUM
    )
    source_min_nm: NoBoolFloat = Field(ge=45.0, lt=7000.0)
    source_max_nm: NoBoolFloat = Field(gt=45.0, le=7000.0)
    source_sampling_fwhm_nm: NoBoolFloat = Field(default=0.05, ge=0.005, le=5.0)

    @model_validator(mode="after")
    def _validate_window(self) -> Self:
        if self.source_max_nm <= self.source_min_nm:
            raise ValueError("source_max_nm must exceed source_min_nm")
        return self


class ScientificModelSpec(StrictModel):
    """Orthogonal layered scientific configuration replacing flat VirtualPhysicsMode (ADR-0029)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    preset_id: ScientificPresetId | None = None
    temporal_regime: TemporalRegime = "steady_state"
    species_composition: SpeciesCompositionSpec
    population_model: PopulationModelSpec
    radiation_structure: RadiationStructureSpec
    transfer_model: TransferModelSpec = Field(default_factory=TransferModelSpec)
    spectral_representation: SpectralRepresentationSpec

    @model_validator(mode="after")
    def _validate_cross_layer_consistency(self) -> Self:
        species = set(self.species_composition.species)
        pop = self.population_model

        if isinstance(pop, ReducedCRTransientPopulationSpec):
            if self.temporal_regime != "transient":
                raise ValueError("reduced_cr_transient requires temporal_regime='transient'")
            if species != {"Ar I"}:
                raise ValueError("reduced_cr_transient currently supports species=('Ar I',) only")
        elif self.temporal_regime != "steady_state":
            raise ValueError(
                f"population model {pop.kind!r} requires temporal_regime='steady_state'"
            )

        if isinstance(pop, BoltzmannUpperColumnPopulationSpec):
            if not species.issubset({"Ar I", "Ar II"}) or "Ar I" not in species:
                raise ValueError("Boltzmann Ar population requires Ar I (and optional Ar II)")
            has_ar_ii = "Ar II" in species
            if has_ar_ii and pop.ar_ii_to_ar_i_upper_column_ratio is None:
                raise ValueError(
                    "Ar II composition requires explicit ar_ii_to_ar_i_upper_column_ratio"
                )
            if not has_ar_ii and pop.ar_ii_to_ar_i_upper_column_ratio is not None:
                raise ValueError("pure Ar I composition forbids Ar II abundance parameters")
        elif isinstance(pop, BoltzmannNeutralGasPopulationSpec):
            if not species.issubset({"Ar I", "Ar II"}) or "Ar I" not in species:
                raise ValueError("Boltzmann Ar population requires Ar I (and optional Ar II)")
            has_ar_ii = "Ar II" in species
            has_ratio = pop.resolved_ar_ii_density_ratio() is not None
            if has_ar_ii and not has_ratio:
                raise ValueError(
                    "Ar II composition requires explicit ar_ii_to_ar_i_density_ratio "
                    "or single_ionization_fraction"
                )
            if not has_ar_ii and has_ratio:
                raise ValueError("pure Ar I composition forbids Ar II abundance parameters")
        elif isinstance(pop, MolecularRotationalBoltzmannSpec):
            if species != {"N2"}:
                raise ValueError("molecular_rotational_boltzmann requires species=('N2',)")
            if self.radiation_structure.molecular_coupling is None:
                raise ValueError("N2 SPS requires explicit molecular_coupling")
        elif isinstance(pop, PrescribedArN2SuperpositionSpec):
            if species != {"Ar I", "N2"}:
                raise ValueError("prescribed_ar_n2_superposition requires species=('Ar I', 'N2')")
            if self.radiation_structure.molecular_coupling is None:
                raise ValueError("Ar/N2 superposition requires explicit molecular_coupling")
            if self.transfer_model.mode != "optically_thin":
                raise ValueError("Ar/N2 superposition supports optically_thin transfer only")

        inferred = self.inferred_preset_id()
        descriptor = SCIENTIFIC_PRESETS_BY_ID[inferred]
        if species != set(descriptor.species):
            raise ValueError(f"population model {pop.kind!r} requires species={descriptor.species}")
        if self.species_composition.coupling_regime != descriptor.coupling_regime:
            raise ValueError(f"{inferred} requires coupling_regime={descriptor.coupling_regime!r}")
        if "N2" not in species and self.radiation_structure.molecular_coupling is not None:
            raise ValueError("molecular_coupling requires N2 composition")
        if self.preset_id is not None and self.preset_id != inferred:
            raise ValueError(f"preset_id={self.preset_id!r} does not match science: {inferred!r}")

        return self

    def inferred_preset_id(self) -> ScientificPresetId:
        """Identify the supported preset family from the actual population and radiation."""
        pop = self.population_model
        if isinstance(pop, (BoltzmannUpperColumnPopulationSpec, BoltzmannNeutralGasPopulationSpec)):
            return "ar_i_ar_ii" if "Ar II" in self.species_composition.species else "ar_i"
        if isinstance(pop, ReducedCRSteadyPopulationSpec):
            return "m2_eedf" if pop.eedf_model == "tabulated_eedf" else "m2_cr"
        if isinstance(pop, ReducedCRTransientPopulationSpec):
            return "transient_ar_i"
        if isinstance(pop, MolecularRotationalBoltzmannSpec):
            return (
                "n2_triplet"
                if self.radiation_structure.molecular_coupling == "exact_3pi_triplet_reference"
                else "n2_sps"
            )
        return "ar_n2"

    def active_physical_state_payload(self) -> dict[str, Any]:
        """Return ONLY active physical-state fields (excludes numerical sampling/window)."""
        return {
            "temporal_regime": self.temporal_regime,
            "species_composition": self.species_composition.model_dump(mode="json"),
            "population_model": self.population_model.model_dump(mode="json"),
            "radiation_structure": self.radiation_structure.model_dump(mode="json"),
            "transfer_model": self.transfer_model.model_dump(mode="json"),
        }


class ScientificPresetDescriptor(StrictModel):
    """Read-only descriptor demoting each legacy VirtualPhysicsMode to a Scientific Preset."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    preset_id: ScientificPresetId
    label: str
    species: tuple[SpeciesId, ...]
    coupling_regime: CouplingRegime
    temporal_regime: TemporalRegime
    default_population_kind: str
    molecular_coupling: MolecularCouplingModel | None = None
    review_status: Literal["simulation_assumption_only", "unreviewed"] = (
        "simulation_assumption_only"
    )
    scientific_notes: str


SCIENTIFIC_PRESETS: tuple[ScientificPresetDescriptor, ...] = (
    ScientificPresetDescriptor(
        preset_id="ar_i",
        label="Ar I 宽波段玻尔兹曼（默认上态柱密度）",
        species=("Ar I",),
        coupling_regime="single_species",
        temporal_regime="steady_state",
        default_population_kind="boltzmann_upper_column",
        scientific_notes="支持切换 boltzmann_upper_column 或显式中性密度 boltzmann_neutral_gas。",
    ),
    ScientificPresetDescriptor(
        preset_id="ar_i_ar_ii",
        label="Ar I + Ar II 独立玻尔兹曼（显式离子含量与 T_exc,II）",
        species=("Ar I", "Ar II"),
        coupling_regime="independent_superposition",
        temporal_regime="steady_state",
        default_population_kind="boltzmann_upper_column",
        scientific_notes="严格区分密度比 r、单电离比例 x 与上态柱密度比，0 值关闭 Ar II。",
    ),
    ScientificPresetDescriptor(
        preset_id="n2_sps",
        label="N₂ SPS（v'=0）Hund case (b)",
        species=("N2",),
        coupling_regime="single_species",
        temporal_regime="steady_state",
        default_population_kind="molecular_rotational_boltzmann",
        molecular_coupling="hund_case_b_spin_summed",
        scientific_notes="自旋求和 Hönl–London 因子，经核验固定 Gaussian FWHM >= 0.25 nm。",
    ),
    ScientificPresetDescriptor(
        preset_id="n2_triplet",
        label="N₂ SPS（v'=0）精确 3×3 三重态参考谱",
        species=("N2",),
        coupling_regime="single_species",
        temporal_regime="steady_state",
        default_population_kind="molecular_rotational_boltzmann",
        molecular_coupling="exact_3pi_triplet_reference",
        scientific_notes="中间耦合 ³Π 哈密顿量精确对角化与 Wigner 3-j 线强。",
    ),
    ScientificPresetDescriptor(
        preset_id="m2_cr",
        label="Ar I 15 态 Maxwellian 碰撞辐射（M2 CR）",
        species=("Ar I",),
        coupling_regime="single_species",
        temporal_regime="steady_state",
        default_population_kind="reduced_cr_steady",
        scientific_notes="15 态 139 过程光学薄稳态 CR，29 条 4p–4s 模型谱线。",
    ),
    ScientificPresetDescriptor(
        preset_id="m2_eedf",
        label="Ar I 15 态非 Maxwellian EEDF CR（未审核）",
        species=("Ar I",),
        coupling_regime="single_species",
        temporal_regime="steady_state",
        default_population_kind="reduced_cr_steady",
        review_status="unreviewed",
        scientific_notes="非 Maxwellian 外部 EEDF 逆向速率与双能隙口径处于 unreviewed 状态。",
    ),
    ScientificPresetDescriptor(
        preset_id="ar_n2",
        label="Ar I（2 条合成示例线）+ N₂ SPS 独立叠加",
        species=("Ar I", "N2"),
        coupling_regime="independent_superposition",
        temporal_regime="steady_state",
        default_population_kind="prescribed_ar_n2_superposition",
        molecular_coupling="hund_case_b_spin_summed",
        scientific_notes="Ar I 仅含两条合成紫外示例线（357.66/360.65 nm），非耦合动力学。",
    ),
    ScientificPresetDescriptor(
        preset_id="transient_ar_i",
        label="Ar I 15 态瞬态 CR（HiPIMS 刚性 ODE）",
        species=("Ar I",),
        coupling_regime="single_species",
        temporal_regime="transient",
        default_population_kind="reduced_cr_transient",
        scientific_notes="1–5 eV 查表 Maxwellian 刚性瞬态 CR，需配合瞬态门控仪器或理想快照。",
    ),
)

SCIENTIFIC_PRESETS_BY_ID: dict[ScientificPresetId, ScientificPresetDescriptor] = {
    preset.preset_id: preset for preset in SCIENTIFIC_PRESETS
}
