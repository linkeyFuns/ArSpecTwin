"""Optically thin forward and legacy identity regression checks."""

import json
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest
from test_r1_architecture import _synthetic_dataset

from arspectwin.simulate.cr_research import (
    CRForwardOptions,
    CRResearchRequest,
    CRStandardCase,
    _render_source,
    cr_spectrum_identities,
    standard_cr_cases,
)


def test_independent_grid_and_per_stage_window_integral() -> None:
    dataset = _synthetic_dataset(("ArI:T07", "ArI:T15", "ArI:synthetic"))
    line = dataset.snapshot.transitions[0]
    request = CRResearchRequest(
        model_id="fixture", ne_m3=1e18, min_nm=line.wavelength_nm,
        max_nm=line.wavelength_nm + 2.0, forward=CRForwardOptions(),
    )
    x, density, components, analytic, _ = _render_source(
        dataset, {line.transition_id: 2.0}, request, request.grid_intervals, decompose=True,
    )
    assert analytic == pytest.approx(1.0, rel=1e-12)  # Center at the left edge, one Gaussian half.
    assert np.trapezoid(density, x) == pytest.approx(analytic, rel=1e-12)
    np.testing.assert_array_equal(components["ArI"], density)


def test_source_only_ignores_detector_grid_and_detector_has_own_id() -> None:
    values = dict(model_id="model", ne_m3=1e18, min_nm=200.0, max_nm=1100.0)
    source = CRResearchRequest(**values, forward=CRForwardOptions(), instrument_fwhm_nm=0.01)
    assert source.grid_intervals == 72_000
    assert source.instrument_grid_intervals > 300_000
    with pytest.raises(ValueError, match="instrument convolution grid"):
        CRResearchRequest(**values, forward=CRForwardOptions(observe=True), instrument_fwhm_nm=0.01)
    observed = CRResearchRequest(**values, forward=CRForwardOptions(observe=True))
    wider = CRResearchRequest(
        **values, forward=CRForwardOptions(observe=True), instrument_fwhm_nm=0.5,
    )
    key, source_id, detector = cr_spectrum_identities(source, "abc")
    assert key == source_id and detector is None
    obs_key, observed_source, obs_detector = cr_spectrum_identities(observed, "abc")
    assert observed_source == source_id and obs_key == obs_detector and obs_key != key
    assert cr_spectrum_identities(wider, "abc")[2] != obs_detector


def test_legacy_identity_and_standard_batch_config() -> None:
    request = CRResearchRequest(model_id="model", ne_m3=1e18)
    legacy_json = request.model_dump_json()
    assert "forward" not in json.loads(legacy_json)
    legacy_id = sha256(f"cr-research/1:abc:{legacy_json}".encode()).hexdigest()
    assert cr_spectrum_identities(request, "abc") == (legacy_id, None, None)
    config = Path("configs/models/cr_forward_standard_cases.json")
    cases = [CRStandardCase.model_validate(row) for row in json.loads(config.read_bytes())]
    assert cases == standard_cr_cases()
