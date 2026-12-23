"""P1-03 single-factor inversion configuration and observation-proxy tests."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from arspectwin.simulate.m2_public_sources import M2PublicSourceRepository
from scripts.run_p1_single_factor_inversion import (
    DEFAULT_CONFIG,
    _assumptions,
    _load_config,
    _public_lines,
    _public_ordered_ids,
    aligned_line_observation,
    build_line_observation,
)


def test_single_factor_config_isolates_declared_factors() -> None:
    config = _load_config(DEFAULT_CONFIG)
    assert config["evidence_level"] == "E3"
    assert len(config["aligned_cases"]) == 4
    assert len(config["public_15state_cases"]) == 4
    aligned_factors = {case["factor"] for case in config["aligned_cases"]}
    public_factors = {case["factor"] for case in config["public_15state_cases"]}
    assert "control_same_model" in aligned_factors
    assert {"rate_assumptions", "neutral_density"} <= aligned_factors
    assert {"eedf_shape", "energy_gap_convention"} <= public_factors
    assert float(config["bounds"]["aligned"]["density_m3"][1]) == 1.0e18
    assert [float(v) for v in config["bounds"]["public_15state"]["temperature_eV"]] == [1.2, 3.0]


def test_aligned_line_observation_contains_common_visible_ar_i_lines() -> None:
    config = _load_config(DEFAULT_CONFIG)
    case = config["aligned_cases"][0]
    wavelengths, values, ids, provenance = aligned_line_observation(
        config, case["truth"],
    )
    assert wavelengths.size == 29
    assert values.shape == wavelengths.shape
    assert np.all(np.diff(wavelengths) > 0.0)
    assert np.all(values > 0.0)
    assert len(set(ids)) == 29
    assert provenance["model"] == "aligned_23state_line_integrated_proxy"
    observation = build_line_observation(
        observation_id="test-line-obs",
        wavelength_nm=wavelengths,
        values=values,
        relative_sigma=0.01,
        source_provenance=provenance,
    )
    assert observation.values.shape == (29,)
    assert observation.raw_counts is None
    assert observation.data_semantics == "calibrated_radiance"
    assert observation.valid_mask.all()
    assert np.all(np.asarray(observation.variance) > 0.0)
    edges = np.asarray(observation.coordinate_edges_m)
    assert edges.size == 30
    assert np.all(np.diff(edges) > 0.0)
    assert np.all(
        (np.asarray(observation.coordinate_m) >= edges[:-1])
        & (np.asarray(observation.coordinate_m) <= edges[1:])
    )


def test_line_observation_rejects_invalid_inputs() -> None:
    provenance = {"model": "test"}
    with pytest.raises(ValueError):
        build_line_observation(
            observation_id="bad",
            wavelength_nm=np.array([2.0, 1.0]),
            values=np.array([1.0, 1.0]),
            relative_sigma=0.01,
            source_provenance=provenance,
        )
    with pytest.raises(ValueError):
        build_line_observation(
            observation_id="bad",
            wavelength_nm=np.array([1.0, 2.0]),
            values=np.array([1.0, -1.0]),
            relative_sigma=0.01,
            source_provenance=provenance,
        )


def test_aligned_assumption_sets_validate_domain() -> None:
    nominal = _assumptions("nominal")
    high = _assumptions("rate_high")
    low = _assumptions("rate_low")
    assert nominal.tbr_mode == "detailed_balance"
    assert high.tbr_mode == "independent_scale" and high.tbr_scale == 10.0
    assert low.ionization_scale == 0.3
    with pytest.raises(ValueError):
        _assumptions("unknown")


@pytest.mark.local_raw_data
def test_public_15state_truth_has_29_sorted_ar_i_lines() -> None:
    loaded = M2PublicSourceRepository.for_project_root(
        Path(__file__).resolve().parents[1]
    ).load_public_inputs()
    maxwellian = _public_lines(
        loaded,
        distribution_family="maxwellian_reference",
        energy_gap_convention="atomic_gap",
        reference_temperature_eV=2.0,
        electron_density_m3=1.0e17,
        neutral_argon_density_m3=1.0e18,
        case_id="p1-test-maxwellian",
    )
    druyvesteyn = _public_lines(
        loaded,
        distribution_family="druyvesteyn_same_mean",
        energy_gap_convention="atomic_gap",
        reference_temperature_eV=2.0,
        electron_density_m3=1.0e17,
        neutral_argon_density_m3=1.0e18,
        case_id="p1-test-druyvesteyn",
    )
    assert set(maxwellian) == set(druyvesteyn)
    ids, wavelengths = _public_ordered_ids(loaded, set(maxwellian))
    assert len(ids) == 29
    assert wavelengths.shape == (29,)
    assert np.all(np.diff(wavelengths) > 0.0)
