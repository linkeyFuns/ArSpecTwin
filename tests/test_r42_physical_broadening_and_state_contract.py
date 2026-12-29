# ruff: noqa: E501
"""Tests for R4.2 Stage 3: physical_voigt_v1 broadening, pressure EOS state contract, CLI."""

from __future__ import annotations

import hashlib
import math
from datetime import date

import numpy as np
import pytest
from scipy.constants import k as boltzmann_k
from scipy.integrate import quad
from scipy.special import voigt_profile

from arspectwin.atomic.kinetic_data import (
    AtomicKineticDataset,
    KineticProcess,
    KineticSpecies,
)
from arspectwin.kinetics.three_body_balance import three_body_from_ionization
from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.simulate.cr_broadening import voigt_window_fraction
from arspectwin.simulate.cr_research import (
    CRForwardOptions,
    CRResearchRequest,
    LoadedCRResearchModel,
    _sample_voigt_band,
    cr_spectrum_identities,
    run_cr_research_spectrum,
)
from backend.cr_research_archive import compare_results
from scripts.r42_domain_atlas import checked_archive


def test_atlas_archive_checks_expanded_state_identity(tmp_path) -> None:
    request = CRResearchRequest(
        model_id="syn_voigt", te_eV=1.5, ne_m3=1e17, gas_temperature_K=600.0,
        temperature_policy="continuous_upsilon_logte_v1", forward=CRForwardOptions(),
    )
    result = run_cr_research_spectrum(request, loaded=_synthetic_model())
    raw = result.model_dump_json().encode()
    (tmp_path / "result.json").write_bytes(raw)
    row = {
        "result": "result.json", "result_sha256": hashlib.sha256(raw).hexdigest(),
        "request": request.model_dump(mode="json"), "dataset_sha256": result.dataset_sha256,
        "condition_identity": result.condition_identity, "observation_identity": result.observation_identity,
    }
    assert checked_archive(tmp_path, row) == result
    wrong = result.model_copy(update={"condition_identity": "f" * 64})
    raw = wrong.model_dump_json().encode()
    (tmp_path / "result.json").write_bytes(raw)
    row.update(condition_identity=wrong.condition_identity, result_sha256=hashlib.sha256(raw).hexdigest())
    with pytest.raises(ValueError, match="condition identity"):
        checked_archive(tmp_path, row)


def _synthetic_model() -> LoadedCRResearchModel:
    src = SourceRecord(
        source_id="syn-src", source_version="v1", access_date=date(2026, 12, 29),
        source_hash=f"sha256:{'0' * 64}", license_status="unknown",
    )
    levels = (
        AtomicLevel(level_id="ArI:g", species="ArI", display_name="g", energy_eV=0.0, degeneracy=1, source_id="syn-src", configuration="3p6"),
        AtomicLevel(level_id="ArI:4s", species="ArI", display_name="4s", energy_eV=11.55, degeneracy=3, source_id="syn-src", configuration="3p5.4s"),
        AtomicLevel(level_id="ArI:4p", species="ArI", display_name="4p", energy_eV=13.20, degeneracy=3, source_id="syn-src", configuration="3p5.4p"),
        AtomicLevel(level_id="ArII:g", species="ArII", display_name="i", energy_eV=0.0, degeneracy=4, source_id="syn-src", configuration="3p5"),
    )
    transitions = (
        Transition(
            transition_id="rad:ArI:4p->4s", upper_level_id="ArI:4p", lower_level_id="ArI:4s",
            wavelength_nm=751.4, wavelength_medium=WavelengthMedium.VACUUM,
            einstein_a_s=4e7, source_id="syn-src",
        ),
        Transition(
            transition_id="rad:ArI:4s->g", upper_level_id="ArI:4s", lower_level_id="ArI:g",
            wavelength_nm=107.3, wavelength_medium=WavelengthMedium.VACUUM,
            einstein_a_s=1e8, source_id="syn-src",
        ),
    )
    snap = AtomicSnapshot(schema_version="1.0.0", snapshot_id="syn-v", sources=(src,), levels=levels, transitions=transitions)
    grid = (1.0, 2.0, 4.0)
    k_dn = (1.0e-13, 8.0e-14, 6.0e-14)
    k_up = tuple(kd * 3.0 * math.exp(-11.55 / t) for kd, t in zip(k_dn, grid, strict=True))
    k_dn2 = (2.0e-13, 1.5e-13, 1.2e-13)
    k_up2 = tuple(kd * 1.0 * math.exp(-1.65 / t) for kd, t in zip(k_dn2, grid, strict=True))
    k_ion = (1.0e-20, 5.0e-17, 1.0e-14)
    beta_tbr = tuple(
        three_body_from_ionization(k, t, ionization_energy_eV=15.7596, neutral_statistical_weight=1, ion_statistical_weight=4)
        for k, t in zip(k_ion, grid, strict=True)
    )
    procs = (
        KineticProcess(process_id="exc:g->4s", kind="excitation", quantity="maxwellian_rate", from_level_id="ArI:g", to_level_id="ArI:4s", unit="m3/s", axis="electron_temperature_eV", grid_eV=grid, values=k_up, source_id="syn-src"),
        KineticProcess(process_id="deexc:4s->g", kind="deexcitation", quantity="maxwellian_rate", from_level_id="ArI:4s", to_level_id="ArI:g", unit="m3/s", axis="electron_temperature_eV", grid_eV=grid, values=k_dn, source_id="syn-src"),
        KineticProcess(process_id="exc:4s->4p", kind="excitation", quantity="maxwellian_rate", from_level_id="ArI:4s", to_level_id="ArI:4p", unit="m3/s", axis="electron_temperature_eV", grid_eV=grid, values=k_up2, source_id="syn-src"),
        KineticProcess(process_id="deexc:4p->4s", kind="deexcitation", quantity="maxwellian_rate", from_level_id="ArI:4p", to_level_id="ArI:4s", unit="m3/s", axis="electron_temperature_eV", grid_eV=grid, values=k_dn2, source_id="syn-src"),
        KineticProcess(process_id="ion:g->i", kind="ionization", quantity="maxwellian_rate", from_level_id="ArI:g", to_level_id="ArII:g", unit="m3/s", axis="electron_temperature_eV", grid_eV=grid, values=k_ion, source_id="syn-src"),
        KineticProcess(process_id="tbr:i->g", kind="recombination", quantity="maxwellian_three_body_rate", recombination_mechanism="three_body", from_level_id="ArII:g", to_level_id="ArI:g", unit="m6/s", axis="electron_temperature_eV", grid_eV=grid, values=beta_tbr, source_id="syn-src"),
        KineticProcess(process_id="rr:i->g", kind="recombination", quantity="maxwellian_rate", recombination_mechanism="radiative", from_level_id="ArII:g", to_level_id="ArI:g", unit="m3/s", axis="electron_temperature_eV", grid_eV=grid, values=(1e-19, 7e-20, 5e-20), source_id="syn-src"),
    )
    species = (
        KineticSpecies(species_id="ArI", element="Ar", atomic_number=18, charge=0),
        KineticSpecies(species_id="ArII", element="Ar", atomic_number=18, charge=1),
    )
    ds = AtomicKineticDataset(schema_version="atomic-kinetics/1", origin="synthetic", snapshot=snap, species=species, processes=procs)
    entry = {
        "model_id": "syn_voigt", "version_label": "syn-v1", "dataset_sha256": "c" * 64,
        "state_roles": {"low_state_ids": ["ArI:g", "ArI:4s", "ArI:4p"], "explicit_high_state_ids": [], "high_superlevel_state_ids": []},
        "supported_modes": ["fixed_ne", "quasineutral"],
        "model_scope": "full_coupled_cr",
    }
    return LoadedCRResearchModel(entry=entry, dataset=ds, resolution_mode="synthetic", load_s=0.0)


def test_physical_voigt_requires_gas_temp_and_conserves_flux() -> None:
    with pytest.raises(ValueError, match="gas_temperature_K"):
        CRResearchRequest(
            model_id="syn_voigt", mode="fixed_ne", te_eV=2.0, ne_m3=1e17,
            forward=CRForwardOptions(policy="physical_voigt_v1"),
        )
    loaded = _synthetic_model()
    res = run_cr_research_spectrum(
        CRResearchRequest(
            model_id="syn_voigt", mode="fixed_ne", te_eV=2.0, ne_m3=1e17,
            gas_temperature_K=600.0, min_nm=751.0, max_nm=751.8,
            forward=CRForwardOptions(
                policy="physical_voigt_v1", include_natural=True,
                include_van_der_waals=True, include_stark=True,
            ),
        ),
        loaded=loaded,
    )
    assert res.forward is not None and res.forward.broadening_summary is not None
    bs = res.forward.broadening_summary
    assert bs["natural_width_model"] == "total_radiative_lifetime_hwhm"
    assert bs["stark_model_tag"] == "semi_empirical_scaling"
    assert bs["median_doppler_sigma_nm"] > 0.0
    assert bs["median_natural_hwhm_nm"] > 0.0
    # Sampled integral matches window radiance closely
    rel = abs(res.forward.sampled_window_radiance_W_m2_sr - res.forward.analytic_window_radiance_W_m2_sr) / max(res.forward.analytic_window_radiance_W_m2_sr, 1e-300)
    assert rel < 0.01


def test_physical_voigt_rejects_oversized_grid() -> None:
    loaded = _synthetic_model()
    with pytest.raises(ValueError, match="300000"):
        run_cr_research_spectrum(
            CRResearchRequest(
                model_id="syn_voigt", mode="fixed_ne", te_eV=2.0, ne_m3=1e17,
                gas_temperature_K=300.0, min_nm=200.0, max_nm=1100.0,
                forward=CRForwardOptions(policy="physical_voigt_v1"),
            ),
            loaded=loaded,
        )


@pytest.mark.parametrize("left,right", [(0, 80), (0.1, 1.1), (200, 201), (-10, 70)])
def test_voigt_window_matches_independent_integral(left: float, right: float) -> None:
    sigma = np.array([0.1, 0.1, 1.0])
    gamma = np.array([0.0, 0.2, 1e-7])
    got = voigt_window_fraction(left, right, np.zeros(3), sigma, gamma)
    points = [point for point in (-1.0, 0.0, 1.0) if left < point < right]
    expected = [quad(voigt_profile, left, right, args=(s, g), points=points, epsabs=1e-15)[0]
                for s, g in zip(sigma, gamma, strict=True)]
    np.testing.assert_allclose(got, expected, rtol=1e-8, atol=1e-14)


def test_voigt_narrow_detector_conserves_edge_and_outside_wings() -> None:
    loaded = _synthetic_model()
    request = CRResearchRequest(
        model_id="syn_voigt", te_eV=2.0, ne_m3=1e17, gas_temperature_K=600.0,
        min_nm=751.401, max_nm=752.401, instrument_fwhm_nm=0.01, pixel_count=80,
        forward=CRForwardOptions(policy="physical_voigt_v1", observe=True, include_natural=False,
                                 include_van_der_waals=False, extra_lorentz_hwhm_nm=0.1),
    )
    result = run_cr_research_spectrum(request, loaded=loaded)
    assert request.forward is not None
    theory = run_cr_research_spectrum(request.model_copy(update={
        "forward": request.forward.model_copy(update={"observe": False}),
    }), loaded=loaded)
    assert result.forward and result.forward.broadening_summary and theory.forward
    assert result.theory_radiance_W_m2_sr_nm == theory.theory_radiance_W_m2_sr_nm
    assert result.forward.source_identity == theory.forward.source_identity
    assert result.lines and all(line.vacuum_center_nm is None for line in result.lines)
    assert result.forward.analytic_window_radiance_W_m2_sr > 0
    report = result.forward.broadening_summary
    counted_radiance = sum(result.instrument_expected_counts) / (request.exposure_s * request.conversion_counts_m2_sr_per_joule)
    assert counted_radiance == pytest.approx(report["observation_window_radiance_W_m2_sr"], rel=2e-4)


def test_r41_replay_ignores_only_absent_new_emissivity_fields() -> None:
    request = CRResearchRequest(model_id="syn_voigt", te_eV=2, ne_m3=1e17, forward=CRForwardOptions())
    new = run_cr_research_spectrum(request, loaded=_synthetic_model())
    assert new.forward
    old_forward = new.forward.model_copy(update={"emissivity_W_m3_sr_nm": None, "species_emissivity_W_m3_sr_nm": None})
    explicit_null = new.model_copy(update={"forward": old_forward})
    assert not compare_results(explicit_null, new, replay_archive=True).verified
    old = type(new).model_validate_json(explicit_null.model_dump_json())
    assert compare_results(old, new, replay_archive=True).verified
    assert not compare_results(old, new).verified
    changed = new.model_copy(update={"forward": new.forward.model_copy(update={"emissivity_W_m3_sr_nm": [0.0]})})
    assert not compare_results(new, changed, replay_archive=True).verified
    changed = new.model_copy(update={"forward": new.forward.model_copy(update={"analytic_window_radiance_W_m2_sr": 0.0})})
    assert not compare_results(old, changed, replay_archive=True).verified


@pytest.mark.parametrize("edge_nm", [751.4, 751.408675986436, 751.413013979654,
                                     751.4169181735502, 751.4173519728721, 751.4260279593082,
                                     751.4347039457443])
def test_voigt_gaussian_only_detector_far_tail(edge_nm: float) -> None:
    request = CRResearchRequest(
        model_id="syn_voigt", te_eV=2, ne_m3=1e17, gas_temperature_K=600,
        min_nm=edge_nm, max_nm=edge_nm + 0.08676, instrument_fwhm_nm=0.01, pixel_count=200,
        forward=CRForwardOptions(policy="physical_voigt_v1", observe=True,
                                 include_natural=False, include_van_der_waals=False),
    )
    result = run_cr_research_spectrum(request, loaded=_synthetic_model())
    assert result.forward and result.forward.broadening_summary
    report = result.forward.broadening_summary
    assert report["observation_window_radiance_W_m2_sr"] > 0
    counted_radiance = sum(result.instrument_expected_counts) / (request.exposure_s * request.conversion_counts_m2_sr_per_joule)
    assert counted_radiance == pytest.approx(report["observation_window_radiance_W_m2_sr"], rel=2e-4, abs=0)


def test_remote_lorentz_wing_sampling_matches_window_integral() -> None:
    x, y, _, area, omitted = _sample_voigt_band(
        20e-9, 40e-9, [("ArI", np.array([0.0]), np.array([1e-9]), np.array([1e-10]), np.array([1.0]))],
    )
    assert omitted == 0 and area > 0
    assert np.trapezoid(y, x) == pytest.approx(area, rel=2e-4)


def test_pressure_eos_heavy_and_two_temperature() -> None:
    loaded = _synthetic_model()
    p_pa = 10.0
    tg_k = 500.0
    expected_n = p_pa / (float(boltzmann_k) * tg_k)
    r_heavy = run_cr_research_spectrum(
        CRResearchRequest(
            model_id="syn_voigt", mode="fixed_ne", te_eV=2.0, ne_m3=1e17,
            gas_temperature_K=tg_k, pressure_Pa=p_pa, pressure_eos="heavy_ideal_gas",
            min_nm=751.0, max_nm=751.8, forward=CRForwardOptions(),
        ),
        loaded=loaded,
    )
    assert r_heavy.state_conversion is not None
    assert r_heavy.state_conversion["resolved_total_ar_m3"] == pytest.approx(expected_n, rel=1e-12)

    r_2t = run_cr_research_spectrum(
        CRResearchRequest(
            model_id="syn_voigt", mode="quasineutral", te_eV=2.0,
            gas_temperature_K=tg_k, pressure_Pa=p_pa, pressure_eos="two_temperature_ideal_gas",
            min_nm=751.0, max_nm=751.8, forward=CRForwardOptions(),
        ),
        loaded=loaded,
    )
    assert r_2t.state_conversion is not None
    total_p = r_2t.state_conversion["heavy_pressure_Pa"] + r_2t.state_conversion["electron_pressure_Pa"]
    assert total_p == pytest.approx(p_pa, rel=1e-9)

    r_base = CRResearchRequest(model_id="syn_voigt", mode="fixed_ne", te_eV=2.0, ne_m3=1e17, forward=CRForwardOptions())
    r_ext = CRResearchRequest(model_id="syn_voigt", mode="fixed_ne", te_eV=2.0, ne_m3=1e17, gas_temperature_K=500.0, forward=CRForwardOptions())
    assert cr_spectrum_identities(r_base, "c" * 64) != cr_spectrum_identities(r_ext, "c" * 64)
