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
from arspectwin.simulate.species_benchmarks import (
    SyntheticSpeciesBenchmarkId,
    build_synthetic_species_catalog,
    default_synthetic_population,
)
from arspectwin.simulate.species_contract import (
    BoltzmannPartitionPopulationComponent,
    BoltzmannSpeciesPopulationComponent,
    PrescribedStatePopulationComponent,
    SpeciesCatalogSpec,
    SpeciesId,
    SpeciesIndependentPopulationSpec,
)


def _reject_bool_num(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("numeric scientific parameter does not accept bool")
    return value


NoBoolFloat = Annotated[float, BeforeValidator(_reject_bool_num)]

ChargeBalanceMode = Literal["independent", "require_quasineutral_argon_only"]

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
    "species_general",
]

VACUUM_CONTINUUM_DENSITY_REQUIRED = "requested vacuum continuum requires positive electron density"


def requires_positive_continuum_density(
    medium: WavelengthMedium,
    include_continuum: bool,
) -> bool:
    """Whether the native vacuum broadband model needs nonzero electron density."""
    return medium is WavelengthMedium.VACUUM and include_continuum


def vacuum_broadband_option_rejections(
    *,
    photon_energy_convention: PhotonEnergyConventionName,
    self_absorption_mode: SelfAbsorptionModelName,
    include_continuum: bool,
    electron_density_m3: float | None,
) -> tuple[str, ...]:
    """Input restrictions of the native vacuum broadband operator, independent of line data."""
    reasons: list[str] = []
    if photon_energy_convention != "level_energy_difference":
        reasons.append("native vacuum plasma forward requires the level-energy convention")
    if self_absorption_mode == "explicit_4s_metastable_override":
        reasons.append(
            "native vacuum plasma forward has no reviewed 4s override "
            "(explicit_4s_metastable_override requires air wavelength medium)"
        )
    if requires_positive_continuum_density(WavelengthMedium.VACUUM, include_continuum) and (
        electron_density_m3 is None or electron_density_m3 <= 0.0
    ):
        reasons.append(VACUUM_CONTINUUM_DENSITY_REQUIRED)
    return tuple(reasons)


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
        field_name="total_argon_density_m3",
        symbol="n_total,Ar",
        unit="m^-3",
        definition=(
            "Optional declared total argon (Ar I + Ar II) volume density for the V0.10-B "
            "algebraic ledger check n_Ar + n_Ar+ = n_total; not an ionization balance."
        ),
        domain="(0, 1e28] m^-3",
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
    PhysicalQuantityEntry(
        field_name="metastable_4s_density_m3",
        symbol="n_4s",
        unit="m^-3",
        definition=(
            "Explicit total Ar I 4s lower-level volume density overriding Boltzmann lower "
            "populations in uniform_slab self-absorption (weighted by statistical weight g_l)."
        ),
        domain="[0, 1e22] m^-3",
    ),
    PhysicalQuantityEntry(
        field_name="continuum_gaunt_ff",
        symbol="g_ff",
        unit="1 (dimensionless)",
        definition="Effective free-free bremsstrahlung Gaunt factor for electron-ion continuum.",
        domain="[0, 10]",
    ),
    PhysicalQuantityEntry(
        field_name="continuum_biberman_xi_fb",
        symbol="xi_fb",
        unit="1 (dimensionless)",
        definition="Effective Biberman free-bound recombination factor for electron-ion continuum.",
        domain="[0, 10]",
    ),
    PhysicalQuantityEntry(
        field_name="species_excitation_temperature_eV",
        symbol="T_exc,s",
        unit="eV",
        definition=(
            "Per-species effective Boltzmann excitation temperature in a species catalog "
            "population component (not T_e)."
        ),
        domain="(0.1, 20.0] eV",
    ),
    PhysicalQuantityEntry(
        field_name="species_upper_column_density_m2",
        symbol="N_u,s",
        unit="m^-2",
        definition=(
            "Per-species total upper-state column density over the selected catalog "
            "radiative transitions."
        ),
        domain="(0, 1e26] m^-2",
    ),
    PhysicalQuantityEntry(
        field_name="state_column_density_m2",
        symbol="N_i",
        unit="m^-2",
        definition=(
            "Prescribed particle-state column density for one catalog state "
            "(given population, not kinetics)."
        ),
        domain="[0, 1e26] m^-2",
    ),
    PhysicalQuantityEntry(
        field_name="species_number_density_m3",
        symbol="n_s",
        unit="m^-3",
        definition=(
            "Species number density used in the generic particle inventory and charge balance."
        ),
        domain="[0, 1e28] m^-3",
    ),
    PhysicalQuantityEntry(
        field_name="net_charge_density_m3",
        symbol="rho_q/e",
        unit="m^-3",
        definition=(
            "Net charge density sum_i(Z_i n_i) - n_e from catalog species charges and "
            "electron density."
        ),
        domain="signed m^-3",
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
    if (
        ratio > max_ratio
        or fraction >= 1.0
        or not math.isclose(
            ion_density_ratio_from_ionization_fraction(fraction),
            ratio,
            rel_tol=8 * math.ulp(1.0),
        )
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
    charge_balance_mode: ChargeBalanceMode = Field(
        default="independent",
        exclude_if=lambda value: value == "independent",
    )
    total_argon_density_m3: NoBoolFloat | None = Field(
        default=None,
        gt=0.0,
        le=1.0e28,
        exclude_if=lambda value: value is None,
    )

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


class TabulatedEEDFSpec(StrictModel):
    """Explicit tabulated electron energy probability density f(E) [eV^-1] (L1)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    energy_eV: tuple[NoBoolFloat, ...] = Field(min_length=2, max_length=20001)
    probability_per_eV: tuple[NoBoolFloat, ...] = Field(min_length=2, max_length=20001)
    omitted_probability: NoBoolFloat = Field(ge=0.0, le=1.0e-6)
    description: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def _validate_distribution(self) -> Self:
        if len(self.energy_eV) != len(self.probability_per_eV):
            raise ValueError("energy_eV and probability_per_eV must have equal length")
        if self.energy_eV[0] < 0.0:
            raise ValueError("energy_eV must be non-negative")
        for idx in range(len(self.energy_eV) - 1):
            if self.energy_eV[idx + 1] <= self.energy_eV[idx]:
                raise ValueError("energy_eV must be strictly increasing")
        if any(val < 0.0 for val in self.probability_per_eV):
            raise ValueError("probability_per_eV must be non-negative")
        return self


class ReducedCRSteadyPopulationSpec(StrictModel):
    """Steady-state 15-state Ar I reduced CR kinetics (Maxwellian or tabulated EEDF)."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    kind: Literal["reduced_cr_steady"] = "reduced_cr_steady"
    eedf_model: Literal["maxwellian", "tabulated_eedf"] = "maxwellian"
    line_of_sight_m: NoBoolFloat = Field(gt=0.0, le=5.0)
    electron_density_m3: NoBoolFloat = Field(gt=0.0, le=1.0e22)
    neutral_argon_density_m3: NoBoolFloat = Field(gt=0.0, le=1.0e26)
    electron_temperature_eV: NoBoolFloat | None = Field(default=None, ge=0.3, le=15.0)
    eedf_distribution: TabulatedEEDFSpec | None = None
    beta_1s4: NoBoolFloat = Field(default=0.01, ge=0.0, le=1.0)
    beta_1s2: NoBoolFloat = Field(default=0.1, ge=0.0, le=1.0)
    onset_policy: Literal["clipped_table", "zero_onset"] | None = None
    energy_gap_convention: Literal["atomic_gap", "nominal_threshold"] | None = None
    review_status: Literal["simulation_assumption_only", "unreviewed"] = (
        "simulation_assumption_only"
    )

    @model_validator(mode="after")
    def _validate_eedf_consistency(self) -> Self:
        if self.eedf_model == "maxwellian":
            if self.electron_temperature_eV is None:
                raise ValueError("maxwellian reduced_cr_steady requires electron_temperature_eV")
            if self.eedf_distribution is not None:
                raise ValueError("maxwellian reduced_cr_steady forbids eedf_distribution")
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
    ar_source_kind: Literal["synthetic_uv_illustration_2lines"] = "synthetic_uv_illustration_2lines"


PopulationModelSpec = Annotated[
    BoltzmannUpperColumnPopulationSpec
    | BoltzmannNeutralGasPopulationSpec
    | ReducedCRSteadyPopulationSpec
    | ReducedCRTransientPopulationSpec
    | MolecularRotationalBoltzmannSpec
    | PrescribedArN2SuperpositionSpec
    | SpeciesIndependentPopulationSpec,
    Field(discriminator="kind"),
]


class RadiationStructureSpec(StrictModel):
    """L2 intrinsic line-profile, molecular coupling, continuum, and photon-energy assumptions."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    broadening_mode: BroadeningModelName = "doppler_gas_temperature"
    gas_temperature_K: NoBoolFloat | None = Field(default=None, ge=100.0, le=20000.0)
    gaussian_sigma_m: NoBoolFloat | None = Field(default=None, ge=0.0)
    lorentz_hwhm_m: NoBoolFloat = Field(default=0.0, ge=0.0)
    molecular_coupling: MolecularCouplingModel | None = None
    photon_energy_convention: PhotonEnergyConventionName = "level_energy_difference"
    include_continuum: bool = False
    # Stage A1 physical plasma broadening and Stage A3 continuum parameters (optional when unused)
    electron_density_m3: NoBoolFloat | None = Field(default=None, ge=0.0, le=1.0e24)
    electron_temperature_eV: NoBoolFloat | None = Field(default=None, gt=0.1, le=25.0)
    include_natural_broadening: bool = True
    include_vdw_broadening: bool = True
    include_stark_broadening: bool = True
    include_free_free: bool = True
    include_free_bound: bool = True
    continuum_gaunt_ff: NoBoolFloat = Field(default=1.2, ge=0.0, le=10.0)
    continuum_biberman_xi_fb: NoBoolFloat = Field(default=1.5, ge=0.0, le=10.0)
    require_observed_wavelength: bool = False
    n2_band_ids: tuple[str, ...] | None = None
    max_rotational_quantum: int | None = Field(default=None, ge=10, le=200)

    @property
    def uses_electron_inputs(self) -> bool:
        """Whether continuum or active Stark broadening consumes explicit electron inputs."""
        return (self.include_continuum and (self.include_free_free or self.include_free_bound)) or (
            self.broadening_mode == "physical_plasma" and self.include_stark_broadening
        )

    @model_validator(mode="after")
    def _validate_radiation_structure(self) -> Self:
        if self.broadening_mode in ("doppler_gas_temperature", "physical_plasma") and (
            self.gas_temperature_K is None
        ):
            raise ValueError(f"{self.broadening_mode} requires explicit gas_temperature_K")
        if (
            self.broadening_mode == "physical_plasma"
            and self.include_stark_broadening
            and (self.electron_density_m3 is None or self.electron_temperature_eV is None)
        ):
            raise ValueError(
                "physical_plasma with Stark broadening requires explicit "
                "electron_density_m3 and electron_temperature_eV"
            )
        if self.include_continuum and (
            self.electron_density_m3 is None or self.electron_temperature_eV is None
        ):
            raise ValueError(
                "include_continuum=True requires explicit electron_density_m3 "
                "and electron_temperature_eV"
            )
        return self


class TransferModelSpec(StrictModel):
    """L3 radiative transfer assumption."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    mode: TransferMode = "optically_thin"
    self_absorption_mode: SelfAbsorptionModelName = "none"
    metastable_4s_density_m3: NoBoolFloat | None = Field(default=None, ge=0.0, le=1.0e22)
    line_of_sight_m: NoBoolFloat | None = Field(default=None, gt=0.0, le=100.0)

    @model_validator(mode="after")
    def _validate_transfer(self) -> Self:
        if self.mode == "optically_thin":
            if self.self_absorption_mode != "none":
                raise ValueError("optically_thin transfer forbids self_absorption_mode != 'none'")
            if self.metastable_4s_density_m3 is not None:
                raise ValueError("optically_thin transfer forbids metastable_4s_density_m3")
        if self.mode == "uniform_slab":
            if self.self_absorption_mode == "none":
                raise ValueError("uniform_slab transfer requires an explicit self_absorption_mode")
            if (
                self.self_absorption_mode == "explicit_4s_metastable_override"
                and self.metastable_4s_density_m3 is None
            ):
                raise ValueError(
                    "explicit_4s_metastable_override requires explicit metastable_4s_density_m3"
                )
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
    species_catalog: SpeciesCatalogSpec | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )

    @model_validator(mode="after")
    def _validate_cross_layer_consistency(self) -> Self:
        species = set(self.species_composition.species)
        pop = self.population_model
        if self.species_catalog is not None and not isinstance(
            pop, SpeciesIndependentPopulationSpec
        ):
            raise ValueError("species_catalog is only valid with species_independent_population")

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
            if pop.charge_balance_mode == "require_quasineutral_argon_only":
                if species != {"Ar I", "Ar II"}:
                    raise ValueError(
                        "charge_balance_mode='require_quasineutral_argon_only' requires "
                        "species=('Ar I', 'Ar II')"
                    )
                if self.radiation_structure.electron_density_m3 is None:
                    raise ValueError(
                        "charge_balance_mode='require_quasineutral_argon_only' requires "
                        "explicit radiation_structure.electron_density_m3"
                    )
        elif isinstance(pop, MolecularRotationalBoltzmannSpec):
            if species != {"N2"}:
                raise ValueError("molecular_rotational_boltzmann requires species=('N2',)")
            if self.radiation_structure.molecular_coupling is None:
                raise ValueError("N2 SPS requires explicit molecular_coupling")
        elif isinstance(pop, SpeciesIndependentPopulationSpec):
            if self.species_catalog is None:
                raise ValueError("species_independent_population requires species_catalog")
            catalog = self.species_catalog
            catalog_species = catalog.species_by_id()
            states = catalog.state_by_id()
            if species != set(catalog_species):
                raise ValueError("species composition must match species_catalog species")
            radiative_species = {item.species_id for item in catalog.transitions}
            component_species = {item.species_id for item in pop.components}
            unknown_components = component_species - species
            if unknown_components:
                raise ValueError(
                    "population components reference species outside species_catalog: "
                    f"{sorted(unknown_components)}"
                )
            missing_radiative = radiative_species - component_species
            if missing_radiative:
                raise ValueError(
                    "population components must cover every radiative species: "
                    f"{sorted(missing_radiative)}"
                )
            if self.transfer_model.mode not in ("optically_thin", "uniform_slab"):
                raise ValueError(
                    "species_independent_population supports optically_thin or uniform_slab only"
                )
            if self.transfer_model.mode == "uniform_slab":
                if self.transfer_model.self_absorption_mode != "boltzmann_lower_levels":
                    raise ValueError(
                        "species general uniform_slab requires "
                        "self_absorption_mode='boltzmann_lower_levels'"
                    )
                if self.transfer_model.line_of_sight_m is None:
                    raise ValueError(
                        "species general uniform_slab requires explicit "
                        "transfer_model.line_of_sight_m"
                    )
                if self.transfer_model.metastable_4s_density_m3 is not None:
                    raise ValueError(
                        "species general uniform_slab forbids Ar-specific metastable_4s_density_m3"
                    )
                for component in pop.components:
                    if isinstance(component, BoltzmannSpeciesPopulationComponent):
                        raise ValueError(
                            "uniform_slab cannot derive lower-level densities from "
                            "boltzmann_upper_column; use prescribed_state_population or "
                            "boltzmann_partition"
                        )
                    if isinstance(component, BoltzmannPartitionPopulationComponent) and abs(
                        float(component.line_of_sight_m)
                        - float(self.transfer_model.line_of_sight_m)
                    ) > 1.0e-12 * max(
                        1.0,
                        float(component.line_of_sight_m),
                        float(self.transfer_model.line_of_sight_m),
                    ):
                        raise ValueError(
                            "boltzmann_partition line_of_sight_m must equal "
                            "transfer_model.line_of_sight_m for uniform_slab"
                        )
            if self.transfer_model.line_of_sight_m is not None:
                for component in pop.components:
                    if isinstance(component, BoltzmannPartitionPopulationComponent) and abs(
                        float(component.line_of_sight_m)
                        - float(self.transfer_model.line_of_sight_m)
                    ) > 1.0e-12 * max(
                        1.0,
                        float(component.line_of_sight_m),
                        float(self.transfer_model.line_of_sight_m),
                    ):
                        raise ValueError(
                            "boltzmann_partition line_of_sight_m must equal the declared "
                            "transfer_model.line_of_sight_m"
                        )
            if self.radiation_structure.broadening_mode not in ("manual", "physical_plasma"):
                raise ValueError(
                    "species_independent_population supports manual or physical_plasma broadening"
                )
            if (
                self.radiation_structure.broadening_mode == "physical_plasma"
                and catalog.physics_data is None
            ):
                raise ValueError("physical_plasma broadening requires species_catalog.physics_data")
            if self.radiation_structure.molecular_coupling is not None:
                raise ValueError(
                    "species_independent_population does not consume molecular_coupling"
                )
            if pop.inventory is not None:
                unknown_inventory = [
                    entry.species_id
                    for entry in pop.inventory.species_densities
                    if entry.species_id not in catalog_species
                ]
                if unknown_inventory:
                    raise ValueError(
                        "particle inventory references species outside species_catalog: "
                        f"{sorted(unknown_inventory)}"
                    )
            if self.radiation_structure.include_continuum:
                if self.transfer_model.line_of_sight_m is None:
                    raise ValueError(
                        "species general continuum requires explicit transfer_model.line_of_sight_m"
                    )
                if pop.inventory is None:
                    raise ValueError(
                        "species general continuum requires particle inventory with ion densities"
                    )
                if catalog.physics_data is None:
                    raise ValueError(
                        "species general continuum requires species_catalog.physics_data"
                    )
                electron_density = self.radiation_structure.electron_density_m3
                assert electron_density is not None
                inventory_electron = float(pop.inventory.electron_density_m3)
                if abs(float(electron_density) - inventory_electron) > 1.0e-9 * max(
                    1.0, float(electron_density), inventory_electron
                ):
                    raise ValueError(
                        "species general continuum requires radiation_structure."
                        "electron_density_m3 to match inventory.electron_density_m3"
                    )
                ionic_with_density = [
                    entry.species_id
                    for entry in pop.inventory.species_densities
                    if entry.number_density_m3 > 0.0
                    and catalog_species[entry.species_id].charge > 0
                ]
                if not ionic_with_density:
                    raise ValueError(
                        "species general continuum requires at least one ionic inventory species "
                        "with positive number density"
                    )
                for species_id in ionic_with_density:
                    if catalog.physics_data.continuum_data_for(species_id) is None:
                        raise ValueError(
                            "species general continuum lacks continuum data for ionic species "
                            f"{species_id!r}"
                        )
            for component in pop.components:
                if isinstance(component, BoltzmannSpeciesPopulationComponent):
                    for state_id in component.selected_upper_state_ids:
                        state = states.get(state_id)
                        if state is None or state.species_id != component.species_id:
                            raise ValueError(
                                "selected_upper_state_ids must reference states of the "
                                "component species"
                            )
                elif isinstance(component, BoltzmannPartitionPopulationComponent):
                    for state_id in (
                        *component.normalization_state_ids,
                        *component.selected_upper_state_ids,
                    ):
                        state = states.get(state_id)
                        if state is None or state.species_id != component.species_id:
                            raise ValueError(
                                "Boltzmann partition normalization/selection must reference "
                                "states of the component species"
                            )
                elif isinstance(component, PrescribedStatePopulationComponent):
                    for entry in component.populations:
                        state = states.get(entry.state_id)
                        if state is None or state.species_id != component.species_id:
                            raise ValueError(
                                "prescribed populations must reference states of the "
                                "component species"
                            )
            if pop.inventory is not None:
                residual = pop.inventory.net_charge_density_m3(catalog_species)
                if pop.inventory.charge_balance_mode == "require_zero_net_charge":
                    scale = max(
                        1.0,
                        float(pop.inventory.electron_density_m3),
                        *(
                            float(item.number_density_m3)
                            for item in pop.inventory.species_densities
                        ),
                    )
                    if abs(residual) > 1.0e-12 * scale:
                        raise ValueError(
                            f"inventory violates charge conservation: residual={residual:.3e} m^-3"
                        )
        elif isinstance(pop, PrescribedArN2SuperpositionSpec):
            if species != {"Ar I", "N2"}:
                raise ValueError("prescribed_ar_n2_superposition requires species=('Ar I', 'N2')")
            if self.radiation_structure.molecular_coupling is None:
                raise ValueError("Ar/N2 superposition requires explicit molecular_coupling")
            if self.transfer_model.mode != "optically_thin":
                raise ValueError("Ar/N2 superposition supports optically_thin transfer only")

        if isinstance(pop, SpeciesIndependentPopulationSpec):
            inferred: ScientificPresetId = "species_general"
            if "N2" not in species and self.radiation_structure.molecular_coupling is not None:
                raise ValueError("molecular_coupling requires a molecular species contract")
        else:
            inferred = self.inferred_preset_id()
            descriptor = SCIENTIFIC_PRESETS_BY_ID[inferred]
            if species != set(descriptor.species):
                raise ValueError(
                    f"population model {pop.kind!r} requires species={descriptor.species}"
                )
            if self.species_composition.coupling_regime != descriptor.coupling_regime:
                raise ValueError(
                    f"{inferred} requires coupling_regime={descriptor.coupling_regime!r}"
                )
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
        if isinstance(pop, SpeciesIndependentPopulationSpec):
            return "species_general"
        return "ar_n2"

    def active_physical_state_payload(self) -> dict[str, Any]:
        """Return ONLY active physical-state fields (excludes numerical sampling/window)."""
        payload: dict[str, Any] = {
            "temporal_regime": self.temporal_regime,
            "species_composition": self.species_composition.model_dump(mode="json"),
            "population_model": self.population_model.model_dump(mode="json"),
            "radiation_structure": self.radiation_structure.model_dump(mode="json"),
            "transfer_model": self.transfer_model.model_dump(mode="json"),
        }
        if self.species_catalog is not None:
            payload["species_catalog"] = self.species_catalog.model_dump(mode="json")
        return payload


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
        preset_id="species_general",
        label="物种无关给定布居独立叠加（目录驱动）",
        species=(),
        coupling_regime="independent_superposition",
        temporal_regime="steady_state",
        default_population_kind="species_independent_population",
        scientific_notes=(
            "由物种目录与给定布居组件驱动；给定布居不是自洽动力学，非 Ar 验证不替代 E4–E6。"
        ),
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


class NumericalSynthesisOptions(StrictModel):
    """Numerical discretization and solver controls decoupled from physical model definition."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    source_sampling_fwhm_nm: NoBoolFloat | None = Field(default=None, ge=0.005, le=5.0)
    source_grid_points: int | None = Field(default=None, ge=200, le=200001)
    transient_rtol: NoBoolFloat = Field(default=1.0e-7, gt=0.0, le=1.0e-3)
    transient_atol_rel: NoBoolFloat = Field(default=1.0e-15, gt=0.0, le=1.0e-6)


class PersistenceOptions(StrictModel):
    """Artifact archival and run labeling controls decoupled from scientific configuration."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    save_artifacts: bool = Field(default=False, strict=True)
    label: str | None = Field(default=None, min_length=1, max_length=120)


class ScientificSynthesisRequest(StrictModel):
    """Authoritative V0.9.1 instrument-free physical synthesis request."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    scientific_spec: ScientificModelSpec
    numerical_options: NumericalSynthesisOptions = Field(default_factory=NumericalSynthesisOptions)
    persistence_options: PersistenceOptions = Field(default_factory=PersistenceOptions)

    def effective_spec(self) -> ScientificModelSpec:
        """Apply optional numerical_options.source_sampling_fwhm_nm onto spectral representation."""
        sampling = self.numerical_options.source_sampling_fwhm_nm
        cur_sampling = self.scientific_spec.spectral_representation.source_sampling_fwhm_nm
        if sampling is None or sampling == cur_sampling:
            return self.scientific_spec
        rep = self.scientific_spec.spectral_representation.model_copy(
            update={"source_sampling_fwhm_nm": sampling}
        )
        return self.scientific_spec.model_copy(update={"spectral_representation": rep})


PresetTemplateId = Literal[
    "ar_i",
    "ar_i_ar_ii",
    "ar_discharge_dcms",
    "ar_discharge_hipims",
    "n2_sps",
    "n2_triplet",
    "m2_cr",
    "m2_eedf",
    "ar_n2",
    "transient_ar_i",
    "species_general_al_synthetic",
    "species_general_cu_synthetic",
    "species_general_al_cu_synthetic",
]


class ScientificPresetTemplateDescriptor(StrictModel):
    """Metadata for a preset template that generates an initial ScientificModelSpec."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    template_id: PresetTemplateId
    preset_id: ScientificPresetId
    label: str
    description: str
    category: Literal[
        "atomic_boltzmann",
        "discharge_broadband",
        "kinetics_cr",
        "molecular",
        "transient",
        "species_catalog",
    ]
    default_instrument_id: str
    default_instrument_window_nm: tuple[float, float]


DEFAULT_TRANSIENT_DRIVE_TIME_S: tuple[float, ...] = (0.0, 10e-6, 18e-6, 35e-6, 80e-6)
DEFAULT_TRANSIENT_DRIVE_TE_EV: tuple[float, ...] = (1.0, 1.0, 3.8, 1.0, 1.0)
DEFAULT_TRANSIENT_DRIVE_NE_M3: tuple[float, ...] = (1.0e14, 1.0e14, 5.0e17, 5.0e14, 1.0e14)


PRESET_TEMPLATE_DESCRIPTORS: tuple[ScientificPresetTemplateDescriptor, ...] = (
    ScientificPresetTemplateDescriptor(
        template_id="species_general_al_synthetic",
        preset_id="species_general",
        label="物种目录合成基准：Al I/Al II + 非辐射 Ar I 扰动体（原创合成 E3）",
        description=(
            "通用目录驱动给定布居正演；Al 谱线与物理数据为原创合成夹具，"
            "Ar I 仅作非辐射碰撞扰动体/库存物种，非真实原子数据。"
        ),
        category="species_catalog",
        default_instrument_id="array-standard-v08",
        default_instrument_window_nm=(430.0, 680.0),
    ),
    ScientificPresetTemplateDescriptor(
        template_id="species_general_cu_synthetic",
        preset_id="species_general",
        label="物种目录合成基准：Cu I/Cu II + 非辐射 Ar I 扰动体（原创合成 E3）",
        description=(
            "通用目录驱动给定布居正演；Cu 谱线与物理数据为原创合成夹具，"
            "Ar I 仅作非辐射碰撞扰动体/库存物种，非真实原子数据。"
        ),
        category="species_catalog",
        default_instrument_id="array-standard-v08",
        default_instrument_window_nm=(430.0, 680.0),
    ),
    ScientificPresetTemplateDescriptor(
        template_id="species_general_al_cu_synthetic",
        preset_id="species_general",
        label="物种目录合成基准：Ar I + Al I/Al II + Cu I/Cu II 独立叠加（E3）",
        description="同一通用目录/算子验证多物种独立叠加、组成与仪器；全部为原创合成夹具。",
        category="species_catalog",
        default_instrument_id="array-standard-v08",
        default_instrument_window_nm=(430.0, 680.0),
    ),
    ScientificPresetTemplateDescriptor(
        template_id="n2_sps",
        preset_id="n2_sps",
        label="N₂ SPS（v'=0）Hund case (b)",
        description="N₂ 第二正系自旋求和分子带模型（推荐固定 Gaussian FWHM >= 0.25 nm）。",
        category="molecular",
        default_instrument_id="array-standard-v08",
        default_instrument_window_nm=(334.0, 381.0),
    ),
    ScientificPresetTemplateDescriptor(
        template_id="n2_triplet",
        preset_id="n2_triplet",
        label="N₂ SPS（v'=0）精确 3×3 三重态参考谱",
        description="精确 3×3 ³Π 中间耦合哈密顿量与 Wigner 3-j 精细结构参考谱。",
        category="molecular",
        default_instrument_id="array-standard-v08",
        default_instrument_window_nm=(334.0, 381.0),
    ),
    ScientificPresetTemplateDescriptor(
        template_id="ar_i",
        preset_id="ar_i",
        label="Ar I 宽波段玻尔兹曼（光学薄）",
        description="全真空 Ar I 有效玻尔兹曼基准，支持上态柱密度与中性气体截断模式。",
        category="atomic_boltzmann",
        default_instrument_id="array-standard-v08",
        default_instrument_window_nm=(745.0, 815.0),
    ),
    ScientificPresetTemplateDescriptor(
        template_id="ar_i_ar_ii",
        preset_id="ar_i_ar_ii",
        label="Ar I + Ar II 独立玻尔兹曼",
        description="全真空 Ar I 与 Ar II 独立有效激发温度与显式离子含量比模型。",
        category="atomic_boltzmann",
        default_instrument_id="array-standard-v08",
        default_instrument_window_nm=(405.0, 495.0),
    ),
    ScientificPresetTemplateDescriptor(
        template_id="ar_discharge_dcms",
        preset_id="ar_i_ar_ii",
        label="DCMS 磁控溅射宽波段（物理展宽 + 4s 自吸收 + 连续谱）",
        description=(
            "直流磁控溅射典型条件（p≈0.55 Pa，n_e=5×10¹⁶ m⁻³），"
            "启用物理展宽、4s 亚稳态自吸收与电子–离子连续谱。"
        ),
        category="discharge_broadband",
        default_instrument_id="array-standard-v08",
        default_instrument_window_nm=(210.0, 1090.0),
    ),
    ScientificPresetTemplateDescriptor(
        template_id="ar_discharge_hipims",
        preset_id="ar_i_ar_ii",
        label="HiPIMS 峰值脉冲宽波段（强斯塔克展宽 + 强自吸收 + Ar II + 连续谱）",
        description=(
            "高功率脉冲峰值条件（T_g=700 K，n_e=1.5×10¹⁹ m⁻³，n_4s=1.5×10¹⁷ m⁻³，10% Ar⁺ 密度比）。"
        ),
        category="discharge_broadband",
        default_instrument_id="array-standard-v08",
        default_instrument_window_nm=(210.0, 1090.0),
    ),
    ScientificPresetTemplateDescriptor(
        template_id="m2_cr",
        preset_id="m2_cr",
        label="Ar I 15 态 Maxwellian 稳态 CR",
        description="15 态 139 过程光学薄稳态碰撞辐射平衡模型（29 条 4p→4s 模型线）。",
        category="kinetics_cr",
        default_instrument_id="array-standard-v08",
        default_instrument_window_nm=(745.0, 815.0),
    ),
    ScientificPresetTemplateDescriptor(
        template_id="m2_eedf",
        preset_id="m2_eedf",
        label="Ar I 15 态非 Maxwellian EEDF 稳态 CR（未审核）",
        description="基于外部表格 EEDF 与 Klein–Rosseland 逆向速率的稳态 CR 模型（unreviewed）。",
        category="kinetics_cr",
        default_instrument_id="array-standard-v08",
        default_instrument_window_nm=(745.0, 815.0),
    ),
    ScientificPresetTemplateDescriptor(
        template_id="ar_n2",
        preset_id="ar_n2",
        label="Ar I（2 条紫外示例线）+ N₂ SPS 独立叠加",
        description="光学薄独立布居线性叠加与 357.66 nm 混线审计（非耦合动力学）。",
        category="molecular",
        default_instrument_id="array-standard-v08",
        default_instrument_window_nm=(334.0, 381.0),
    ),
    ScientificPresetTemplateDescriptor(
        template_id="transient_ar_i",
        preset_id="transient_ar_i",
        label="Ar I 15 态瞬态 CR（HiPIMS 刚性 ODE）",
        description="1–5 eV 查表 Maxwellian 刚性瞬态 CR 求解，配合门控 ICCD 或 PMT+MCS。",
        category="transient",
        default_instrument_id="iccd-gated-v08",
        default_instrument_window_nm=(748.0, 754.0),
    ),
)

PRESET_TEMPLATE_BY_ID: dict[PresetTemplateId, ScientificPresetTemplateDescriptor] = {
    item.template_id: item for item in PRESET_TEMPLATE_DESCRIPTORS
}


def build_preset_scientific_spec(template_id: PresetTemplateId) -> ScientificModelSpec:
    """Authoritative preset template factory producing a valid initial ScientificModelSpec.

    Presets are strictly starting configuration templates, NOT separate physics models.
    """
    if template_id in (
        "species_general_al_synthetic",
        "species_general_cu_synthetic",
        "species_general_al_cu_synthetic",
    ):
        benchmark_map: dict[str, SyntheticSpeciesBenchmarkId] = {
            "species_general_al_synthetic": "al_i_ii_synthetic",
            "species_general_cu_synthetic": "cu_i_ii_synthetic",
            "species_general_al_cu_synthetic": "al_i_ii_cu_i_ii_synthetic",
        }
        benchmark_id: SyntheticSpeciesBenchmarkId = benchmark_map[template_id]
        catalog = build_synthetic_species_catalog(benchmark_id)
        population = default_synthetic_population(catalog)
        species_ids = tuple(item.species_id for item in catalog.species)
        return ScientificModelSpec(
            preset_id="species_general",
            temporal_regime="steady_state",
            species_composition=SpeciesCompositionSpec(
                species=species_ids,
                coupling_regime=(
                    "independent_superposition" if len(species_ids) > 1 else "single_species"
                ),
            ),
            population_model=population,
            radiation_structure=RadiationStructureSpec(
                broadening_mode="manual",
                gaussian_sigma_m=0.02e-9,
                lorentz_hwhm_m=0.0,
                photon_energy_convention="level_energy_difference",
            ),
            transfer_model=TransferModelSpec(mode="optically_thin"),
            spectral_representation=SpectralRepresentationSpec(
                wavelength_medium=WavelengthMedium.VACUUM,
                source_min_nm=430.0,
                source_max_nm=680.0,
                source_sampling_fwhm_nm=0.1,
            ),
            species_catalog=catalog,
        )
    if template_id == "ar_i":
        return ScientificModelSpec(
            preset_id="ar_i",
            temporal_regime="steady_state",
            species_composition=SpeciesCompositionSpec(species=("Ar I",)),
            population_model=BoltzmannUpperColumnPopulationSpec(
                excitation_temperature_eV=1.0,
                total_upper_column_density_m2=1.0e15,
            ),
            radiation_structure=RadiationStructureSpec(
                broadening_mode="doppler_gas_temperature",
                gas_temperature_K=600.0,
                photon_energy_convention="level_energy_difference",
            ),
            transfer_model=TransferModelSpec(mode="optically_thin"),
            spectral_representation=SpectralRepresentationSpec(
                wavelength_medium=WavelengthMedium.VACUUM,
                source_min_nm=740.0,
                source_max_nm=820.0,
                source_sampling_fwhm_nm=0.05,
            ),
        )
    if template_id == "ar_i_ar_ii":
        return ScientificModelSpec(
            preset_id="ar_i_ar_ii",
            temporal_regime="steady_state",
            species_composition=SpeciesCompositionSpec(
                species=("Ar I", "Ar II"), coupling_regime="independent_superposition"
            ),
            population_model=BoltzmannUpperColumnPopulationSpec(
                excitation_temperature_eV=1.0,
                total_upper_column_density_m2=1.0e15,
                ar_ii_to_ar_i_upper_column_ratio=0.05,
                ar_ii_excitation_temperature_eV=1.8,
            ),
            radiation_structure=RadiationStructureSpec(
                broadening_mode="doppler_gas_temperature",
                gas_temperature_K=600.0,
                photon_energy_convention="level_energy_difference",
            ),
            transfer_model=TransferModelSpec(mode="optically_thin"),
            spectral_representation=SpectralRepresentationSpec(
                wavelength_medium=WavelengthMedium.VACUUM,
                source_min_nm=400.0,
                source_max_nm=500.0,
                source_sampling_fwhm_nm=0.05,
            ),
        )
    if template_id == "ar_discharge_dcms":
        return ScientificModelSpec(
            preset_id="ar_i_ar_ii",
            temporal_regime="steady_state",
            species_composition=SpeciesCompositionSpec(
                species=("Ar I", "Ar II"), coupling_regime="independent_superposition"
            ),
            population_model=BoltzmannNeutralGasPopulationSpec(
                excitation_temperature_eV=0.85,
                neutral_argon_density_m3=1.0e20,
                line_of_sight_m=0.05,
                ar_ii_to_ar_i_density_ratio=5.0e-4,
                ar_ii_excitation_temperature_eV=1.4,
            ),
            radiation_structure=RadiationStructureSpec(
                broadening_mode="physical_plasma",
                gas_temperature_K=400.0,
                electron_density_m3=5.0e16,
                electron_temperature_eV=2.5,
                include_continuum=True,
                photon_energy_convention="level_energy_difference",
            ),
            transfer_model=TransferModelSpec(
                mode="uniform_slab",
                self_absorption_mode="explicit_4s_metastable_override",
                metastable_4s_density_m3=5.0e16,
            ),
            spectral_representation=SpectralRepresentationSpec(
                wavelength_medium=WavelengthMedium.AIR,
                source_min_nm=200.0,
                source_max_nm=1100.0,
                source_sampling_fwhm_nm=0.2,
            ),
        )
    if template_id == "ar_discharge_hipims":
        return ScientificModelSpec(
            preset_id="ar_i_ar_ii",
            temporal_regime="steady_state",
            species_composition=SpeciesCompositionSpec(
                species=("Ar I", "Ar II"), coupling_regime="independent_superposition"
            ),
            population_model=BoltzmannNeutralGasPopulationSpec(
                excitation_temperature_eV=1.35,
                neutral_argon_density_m3=5.0e19,
                line_of_sight_m=0.05,
                ar_ii_to_ar_i_density_ratio=0.10,
                ar_ii_excitation_temperature_eV=2.2,
            ),
            radiation_structure=RadiationStructureSpec(
                broadening_mode="physical_plasma",
                gas_temperature_K=700.0,
                electron_density_m3=1.5e19,
                electron_temperature_eV=3.5,
                include_continuum=True,
                photon_energy_convention="level_energy_difference",
            ),
            transfer_model=TransferModelSpec(
                mode="uniform_slab",
                self_absorption_mode="explicit_4s_metastable_override",
                metastable_4s_density_m3=1.5e17,
            ),
            spectral_representation=SpectralRepresentationSpec(
                wavelength_medium=WavelengthMedium.AIR,
                source_min_nm=200.0,
                source_max_nm=1100.0,
                source_sampling_fwhm_nm=0.2,
            ),
        )
    if template_id in ("n2_sps", "n2_triplet"):
        return ScientificModelSpec(
            preset_id=template_id,
            temporal_regime="steady_state",
            species_composition=SpeciesCompositionSpec(species=("N2",)),
            population_model=MolecularRotationalBoltzmannSpec(
                rotational_temperature_K=650.0,
                upper_v0_column_density_m2=2.0e14,
            ),
            radiation_structure=RadiationStructureSpec(
                broadening_mode="manual",
                gaussian_sigma_m=0.012e-9,
                molecular_coupling=(
                    "exact_3pi_triplet_reference"
                    if template_id == "n2_triplet"
                    else "hund_case_b_spin_summed"
                ),
                photon_energy_convention="level_energy_difference",
            ),
            transfer_model=TransferModelSpec(mode="optically_thin"),
            spectral_representation=SpectralRepresentationSpec(
                wavelength_medium=WavelengthMedium.VACUUM,
                source_min_nm=332.0,
                source_max_nm=383.0,
                source_sampling_fwhm_nm=0.05,
            ),
        )
    if template_id == "m2_cr":
        return ScientificModelSpec(
            preset_id="m2_cr",
            temporal_regime="steady_state",
            species_composition=SpeciesCompositionSpec(species=("Ar I",)),
            population_model=ReducedCRSteadyPopulationSpec(
                eedf_model="maxwellian",
                line_of_sight_m=0.10,
                electron_density_m3=1.0e16,
                neutral_argon_density_m3=1.0e21,
                electron_temperature_eV=2.5,
                beta_1s4=0.01,
                beta_1s2=0.1,
                onset_policy="zero_onset",
                review_status="simulation_assumption_only",
            ),
            radiation_structure=RadiationStructureSpec(
                broadening_mode="manual",
                gaussian_sigma_m=20.0e-12,
                lorentz_hwhm_m=0.0,
                photon_energy_convention="hc_over_tabulated_wavelength",
            ),
            transfer_model=TransferModelSpec(mode="optically_thin"),
            spectral_representation=SpectralRepresentationSpec(
                wavelength_medium=WavelengthMedium.VACUUM,
                source_min_nm=740.0,
                source_max_nm=820.0,
                source_sampling_fwhm_nm=0.05,
            ),
        )
    if template_id == "m2_eedf":
        energies = tuple(round(0.25 * i, 4) for i in range(121))
        te_ref = 2.5
        raw_weights = tuple(math.sqrt(e) * math.exp(-e / te_ref) for e in energies)
        # Trapezoidal normalization so the tabulated EEDF integrates to 1.0 eV^-1.
        area = sum(
            0.5 * (raw_weights[i] + raw_weights[i + 1]) * (energies[i + 1] - energies[i])
            for i in range(len(energies) - 1)
        )
        f_vals = tuple(w / area for w in raw_weights)
        return ScientificModelSpec(
            preset_id="m2_eedf",
            temporal_regime="steady_state",
            species_composition=SpeciesCompositionSpec(species=("Ar I",)),
            population_model=ReducedCRSteadyPopulationSpec(
                eedf_model="tabulated_eedf",
                line_of_sight_m=0.10,
                electron_density_m3=1.0e16,
                neutral_argon_density_m3=1.0e21,
                beta_1s4=0.01,
                beta_1s2=0.1,
                energy_gap_convention="atomic_gap",
                eedf_distribution=TabulatedEEDFSpec(
                    energy_eV=energies,
                    probability_per_eV=f_vals,
                    omitted_probability=0.0,
                    description="Reference 2.5 eV Maxwellian tabulated EEDF (unreviewed)",
                ),
                review_status="unreviewed",
            ),
            radiation_structure=RadiationStructureSpec(
                broadening_mode="manual",
                gaussian_sigma_m=20.0e-12,
                lorentz_hwhm_m=0.0,
                photon_energy_convention="hc_over_tabulated_wavelength",
            ),
            transfer_model=TransferModelSpec(mode="optically_thin"),
            spectral_representation=SpectralRepresentationSpec(
                wavelength_medium=WavelengthMedium.VACUUM,
                source_min_nm=740.0,
                source_max_nm=820.0,
                source_sampling_fwhm_nm=0.05,
            ),
        )
    if template_id == "ar_n2":
        return ScientificModelSpec(
            preset_id="ar_n2",
            temporal_regime="steady_state",
            species_composition=SpeciesCompositionSpec(
                species=("Ar I", "N2"), coupling_regime="independent_superposition"
            ),
            population_model=PrescribedArN2SuperpositionSpec(
                line_of_sight_m=0.10,
                ar_blend_upper_density_m3=1.0e14,
                ar_isolated_upper_density_m3=1.2e14,
                ar_gaussian_sigma_m=0.012e-9,
                n2_rotational_temperature_K=650.0,
                n2_upper_v0_column_density_m2=1.5e14,
            ),
            radiation_structure=RadiationStructureSpec(
                broadening_mode="manual",
                gaussian_sigma_m=0.012e-9,
                molecular_coupling="hund_case_b_spin_summed",
                photon_energy_convention="level_energy_difference",
            ),
            transfer_model=TransferModelSpec(mode="optically_thin"),
            spectral_representation=SpectralRepresentationSpec(
                wavelength_medium=WavelengthMedium.VACUUM,
                source_min_nm=332.0,
                source_max_nm=383.0,
                source_sampling_fwhm_nm=0.05,
            ),
        )
    if template_id == "transient_ar_i":
        return ScientificModelSpec(
            preset_id="transient_ar_i",
            temporal_regime="transient",
            species_composition=SpeciesCompositionSpec(species=("Ar I",)),
            population_model=ReducedCRTransientPopulationSpec(
                time_s=DEFAULT_TRANSIENT_DRIVE_TIME_S,
                electron_temperature_eV=DEFAULT_TRANSIENT_DRIVE_TE_EV,
                electron_density_m3=DEFAULT_TRANSIENT_DRIVE_NE_M3,
                neutral_argon_density_m3=1.0e21,
                line_of_sight_m=0.05,
                method="Radau",
            ),
            radiation_structure=RadiationStructureSpec(
                broadening_mode="manual",
                gaussian_sigma_m=20.0e-12,
                lorentz_hwhm_m=0.0,
                photon_energy_convention="hc_over_tabulated_wavelength",
            ),
            transfer_model=TransferModelSpec(mode="optically_thin"),
            spectral_representation=SpectralRepresentationSpec(
                wavelength_medium=WavelengthMedium.VACUUM,
                source_min_nm=744.0,
                source_max_nm=756.0,
                source_sampling_fwhm_nm=0.05,
            ),
        )
    raise ValueError(f"unknown preset template_id: {template_id!r}")
