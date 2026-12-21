"""V0.8-R1 acceptance tests (G-R1): ADR-0029 taxonomy, presets, quantity dictionary, A03/A04/A13."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.broadband_forward import BroadbandForwardParameters
from arspectwin.simulate.scientific_spec import (
    PHYSICAL_QUANTITY_BY_NAME,
    SCIENTIFIC_PRESETS,
    SCIENTIFIC_PRESETS_BY_ID,
    BoltzmannNeutralGasPopulationSpec,
    BoltzmannUpperColumnPopulationSpec,
    MolecularRotationalBoltzmannSpec,
    RadiationStructureSpec,
    ScientificModelSpec,
    SpeciesCompositionSpec,
    SpectralRepresentationSpec,
    TransferModelSpec,
    ion_density_ratio_from_ionization_fraction,
    ionization_fraction_from_ion_density_ratio,
)
from backend.virtual_lab import VirtualLabService, VirtualPhysicsRequest, _entry_identity

ROOT = Path(__file__).resolve().parents[1]


def test_r1_physical_quantity_dictionary_and_ionization_conversions() -> None:
    expected_fields = {
        "excitation_temperature_eV",
        "ar_ii_excitation_temperature_eV",
        "electron_temperature_eV",
        "gas_temperature_K",
        "n2_rotational_temperature_K",
        "neutral_argon_density_m3",
        "electron_density_m3",
        "line_of_sight_m",
        "total_upper_column_density_m2",
        "n2_upper_v0_column_density_m2",
        "ar_ii_to_ar_i_density_ratio",
        "single_ionization_fraction",
        "ar_ii_to_ar_i_upper_column_ratio",
    }
    assert expected_fields.issubset(PHYSICAL_QUANTITY_BY_NAME.keys())

    for x in (0.0, 0.05, 1.0 / 3.0, 0.5, 0.9):
        r = ion_density_ratio_from_ionization_fraction(x)
        assert ionization_fraction_from_ion_density_ratio(r) == pytest.approx(x, abs=1e-15)

    with pytest.raises(ValueError, match="0 <= x < 1"):
        ion_density_ratio_from_ionization_fraction(1.0)
    with pytest.raises(ValueError, match=">= 0"):
        ionization_fraction_from_ion_density_ratio(-0.01)


def test_r1_discriminated_union_forbids_unconsumed_parameters() -> None:
    # BoltzmannUpperColumn forbids neutral_argon_density_m3 & ar_ii_to_ar_i_density_ratio
    with pytest.raises(ValidationError):
        BoltzmannUpperColumnPopulationSpec(
            excitation_temperature_eV=1.0,
            total_upper_column_density_m2=1.0e15,
            neutral_argon_density_m3=1.0e20,  # type: ignore[call-arg]
        )
    # BoltzmannNeutralGas forbids total_upper_column_density_m2
    with pytest.raises(ValidationError):
        BoltzmannNeutralGasPopulationSpec(
            excitation_temperature_eV=1.0,
            neutral_argon_density_m3=1.0e20,
            line_of_sight_m=0.1,
            total_upper_column_density_m2=1.0e15,  # type: ignore[call-arg]
        )
    # Mutual exclusion between r and x in neutral gas
    with pytest.raises(ValidationError, match="at most one"):
        BoltzmannNeutralGasPopulationSpec(
            excitation_temperature_eV=1.0,
            neutral_argon_density_m3=1.0e20,
            line_of_sight_m=0.1,
            ar_ii_to_ar_i_density_ratio=0.1,
            single_ionization_fraction=0.1,
            ar_ii_excitation_temperature_eV=1.8,
        )
    # Ar II abundance requires explicit T_exc,II (A13)
    with pytest.raises(ValidationError, match="ar_ii_excitation_temperature_eV"):
        BoltzmannNeutralGasPopulationSpec(
            excitation_temperature_eV=1.0,
            neutral_argon_density_m3=1.0e20,
            line_of_sight_m=0.1,
            ar_ii_to_ar_i_density_ratio=0.1,
        )


def test_r1_broadband_parameters_enforce_branch_and_mutual_exclusion() -> None:
    with pytest.raises(ValidationError, match="at most one"):
        BroadbandForwardParameters(
            population_mode="boltzmann_neutral_gas",
            ar_ii_to_ar_i_density_ratio=0.2,
            single_ionization_fraction=0.2,
        )
    with pytest.raises(ValidationError, match="boltzmann_upper_column"):
        BroadbandForwardParameters(
            population_mode="boltzmann_neutral_gas",
            ar_ii_to_ar_i_upper_column_ratio=0.2,
        )
    with pytest.raises(ValidationError, match="boltzmann_neutral_gas"):
        BroadbandForwardParameters(
            population_mode="boltzmann_upper_column",
            single_ionization_fraction=0.2,
        )


def test_r1_all_eight_scientific_presets_registered_and_resolvable() -> None:
    assert len(SCIENTIFIC_PRESETS) == 9
    assert set(SCIENTIFIC_PRESETS_BY_ID) == {
        "ar_i",
        "ar_i_ar_ii",
        "n2_sps",
        "n2_triplet",
        "m2_cr",
        "m2_eedf",
        "ar_n2",
        "transient_ar_i",
        "species_general",
    }

    # Verify preset -> ScientificModelSpec lossless resolution on Ar I / Ar II / N2
    spec_ar_i = VirtualPhysicsRequest(species_mode="ar_i").resolve_scientific_spec()
    assert spec_ar_i.preset_id == "ar_i"
    assert spec_ar_i.population_model.kind == "boltzmann_upper_column"

    spec_ng = VirtualPhysicsRequest(
        species_mode="ar_i_ar_ii",
        population_mode="boltzmann_neutral_gas",
        neutral_argon_density_m3=2.0e20,
        single_ionization_fraction=0.2,
        ar_ii_excitation_temperature_eV=2.1,
    ).resolve_scientific_spec()
    assert isinstance(spec_ng.population_model, BoltzmannNeutralGasPopulationSpec)
    assert spec_ng.population_model.resolved_ar_ii_density_ratio() == pytest.approx(0.25)
    assert spec_ng.population_model.ar_ii_excitation_temperature_eV == 2.1

    # Native ScientificModelSpec round-trip
    native_spec = ScientificModelSpec(
        preset_id="ar_i",
        species_composition=SpeciesCompositionSpec(species=("Ar I",)),
        population_model=BoltzmannUpperColumnPopulationSpec(
            excitation_temperature_eV=1.2,
            total_upper_column_density_m2=5.0e15,
        ),
        radiation_structure=RadiationStructureSpec(gas_temperature_K=700.0),
        spectral_representation=SpectralRepresentationSpec(
            source_min_nm=740.0, source_max_nm=820.0
        ),
    )
    req_native = VirtualPhysicsRequest(species_mode="ar_i", scientific_spec=native_spec)
    assert req_native.resolve_scientific_spec() == native_spec


@pytest.mark.local_raw_data
def test_r1_identity_excludes_unconsumed_and_includes_explicit_ar_ii_temp(
    tmp_path: Path,
) -> None:
    """Verify A03/A13: unconsumed fields do not alter hash; active T_exc,II alters both."""
    svc = VirtualLabService(source_root=ROOT, runs_root=tmp_path)
    if not (svc._species_available("Ar I") and svc._species_available("Ar II")):
        pytest.skip("Local NIST ASD Ar I/Ar II tables unavailable")

    # In boltzmann_upper_column, changing unconsumed neutral_argon_density_m3 MUST NOT
    # alter either physical_state_sha256 or spectrum_sha256!
    e1 = svc._synthesize_entry(
        VirtualPhysicsRequest(
            species_mode="ar_i",
            population_mode="boltzmann_upper_column",
            neutral_argon_density_m3=1.0e19,
            total_upper_column_density_m2=1.0e15,
        )
    )
    e2 = svc._synthesize_entry(
        VirtualPhysicsRequest(
            species_mode="ar_i",
            population_mode="boltzmann_upper_column",
            neutral_argon_density_m3=1.0e21,
            total_upper_column_density_m2=1.0e15,
        )
    )
    assert _entry_identity(e1).physical_state_sha256 == _entry_identity(e2).physical_state_sha256
    assert e1.spectrum_sha256 == e2.spectrum_sha256

    # In ar_i_ar_ii, changing ar_ii_excitation_temperature_eV MUST alter both hash and spectrum.
    t1 = svc._synthesize_entry(
        VirtualPhysicsRequest(
            species_mode="ar_i_ar_ii",
            source_min_nm=400.0,
            source_max_nm=500.0,
            population_mode="boltzmann_neutral_gas",
            ar_ii_to_ar_i_density_ratio=0.1,
            ar_ii_excitation_temperature_eV=1.4,
        )
    )
    t2 = svc._synthesize_entry(
        VirtualPhysicsRequest(
            species_mode="ar_i_ar_ii",
            source_min_nm=400.0,
            source_max_nm=500.0,
            population_mode="boltzmann_neutral_gas",
            ar_ii_to_ar_i_density_ratio=0.1,
            ar_ii_excitation_temperature_eV=2.2,
        )
    )
    assert _entry_identity(t1).physical_state_sha256 != _entry_identity(t2).physical_state_sha256
    assert t1.spectrum_sha256 != t2.spectrum_sha256
    i1 = float(np.trapezoid(t1.emergent.spectral_density, t1.emergent.wavelength_m))
    i2 = float(np.trapezoid(t2.emergent.spectral_density, t2.emergent.wavelength_m))
    assert i2 > i1


def test_r1_explicit_scientific_spec_rejects_unsupported_modes_and_options() -> None:
    """REQ-1: explicit scientific_spec must fail closed when unsupported instead of ignoring."""
    n2_spec = ScientificModelSpec(
        preset_id="n2_sps",
        species_composition=SpeciesCompositionSpec(species=("N2",)),
        population_model=MolecularRotationalBoltzmannSpec(
            rotational_temperature_K=650.0, upper_v0_column_density_m2=1.0e14
        ),
        radiation_structure=RadiationStructureSpec(
            broadening_mode="manual",
            gaussian_sigma_m=1.2e-11,
            molecular_coupling="hund_case_b_spin_summed",
        ),
        spectral_representation=SpectralRepresentationSpec(
            source_min_nm=332.0, source_max_nm=383.0
        ),
    )
    with pytest.raises(ValidationError, match="ar_i"):
        VirtualPhysicsRequest(species_mode="n2_sps", scientific_spec=n2_spec)

    ar_base = dict(
        preset_id="ar_i",
        species_composition=SpeciesCompositionSpec(species=("Ar I",)),
        population_model=BoltzmannUpperColumnPopulationSpec(
            excitation_temperature_eV=1.0, total_upper_column_density_m2=1.0e15
        ),
        radiation_structure=RadiationStructureSpec(gas_temperature_K=600.0),
        spectral_representation=SpectralRepresentationSpec(
            source_min_nm=740.0, source_max_nm=820.0
        ),
    )
    # Reject uniform_slab on optically-thin virtual lab endpoint
    with pytest.raises(ValidationError, match="optically_thin"):
        VirtualPhysicsRequest(
            species_mode="ar_i",
            scientific_spec=ScientificModelSpec(
                **ar_base,  # type: ignore[arg-type]
                transfer_model=TransferModelSpec(
                    mode="uniform_slab", self_absorption_mode="boltzmann_lower_levels"
                ),
            ),
        )
    # Reject air medium on vacuum virtual lab endpoint
    with pytest.raises(ValidationError, match="vacuum"):
        VirtualPhysicsRequest(
            species_mode="ar_i",
            scientific_spec=ScientificModelSpec(
                preset_id="ar_i",
                species_composition=SpeciesCompositionSpec(species=("Ar I",)),
                population_model=BoltzmannUpperColumnPopulationSpec(
                    excitation_temperature_eV=1.0, total_upper_column_density_m2=1.0e15
                ),
                radiation_structure=RadiationStructureSpec(gas_temperature_K=600.0),
                spectral_representation=SpectralRepresentationSpec(
                    wavelength_medium=WavelengthMedium.AIR,
                    source_min_nm=740.0,
                    source_max_nm=820.0,
                ),
            ),
        )
    # Reject include_continuum=True on virtual lab endpoint
    with pytest.raises(ValidationError, match="include_continuum"):
        VirtualPhysicsRequest(
            species_mode="ar_i",
            scientific_spec=ScientificModelSpec(
                preset_id="ar_i",
                species_composition=SpeciesCompositionSpec(species=("Ar I",)),
                population_model=BoltzmannUpperColumnPopulationSpec(
                    excitation_temperature_eV=1.0, total_upper_column_density_m2=1.0e15
                ),
                radiation_structure=RadiationStructureSpec(
                    gas_temperature_K=600.0, include_continuum=True
                ),
                spectral_representation=SpectralRepresentationSpec(
                    source_min_nm=740.0, source_max_nm=820.0
                ),
            ),
        )
    # Reject species mismatch vs species_mode
    with pytest.raises(ValidationError, match="does not match species_mode"):
        VirtualPhysicsRequest(
            species_mode="ar_i_ar_ii",
            scientific_spec=ScientificModelSpec(**ar_base),  # type: ignore[arg-type]
        )


@pytest.mark.local_raw_data
def test_r1_zero_ar_ii_ratio_reports_zero_ar_ii_line_count(tmp_path: Path) -> None:
    """Sug-4: disabling Ar II via ratio=0.0 must report 0 active Ar II lines."""
    svc = VirtualLabService(source_root=ROOT, runs_root=tmp_path)
    if not (svc._species_available("Ar I") and svc._species_available("Ar II")):
        pytest.skip("Local NIST ASD Ar I/Ar II tables unavailable")
    entry = svc._synthesize_entry(
        VirtualPhysicsRequest(
            species_mode="ar_i_ar_ii",
            source_min_nm=400.0,
            source_max_nm=500.0,
            population_mode="boltzmann_upper_column",
            ar_ii_to_ar_i_upper_column_ratio=0.0,
        )
    )
    assert entry.line_counts["Ar II"] == 0
