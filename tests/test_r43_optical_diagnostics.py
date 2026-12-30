"""Verify opt-in diagnostics and the thin-line output contract."""
import numpy as np
import pytest
from test_r42_physical_broadening_and_state_contract import _synthetic_model

from arspectwin.simulate.cr_research import (
    CRForwardOptions,
    CROpticalDiagnosticOptions,
    CRResearchRequest,
    run_cr_research_spectrum,
)
from arspectwin.spectra.self_absorption import signed_line_center_optical_depth
from backend.cr_research_archive import _validate_bound_identity


def test_signed_depth_distinguishes_negative_zero_and_positive() -> None:
    depth = signed_line_center_optical_depth(
        np.full(3, 750e-9), np.full(3, 1e7),
        np.array([0.0, 2e12, 3e12]), np.array([4e12, 4e12, 4e12]),
        np.full(3, 2.0), np.full(3, 1e-12), np.zeros(3), 0.05,
    )
    assert depth[0] < 0 == depth[1] < depth[2]


def test_optical_diagnostics_leave_line_and_detector_outputs_intact() -> None:
    request = CRResearchRequest(
        model_id="syn_voigt", te_eV=2, ne_m3=1e17, gas_temperature_K=600, min_nm=751, max_nm=752,
        forward=CRForwardOptions(policy="physical_voigt_v1", observe=True),
    )
    baseline = run_cr_research_spectrum(request, loaded=_synthetic_model())
    derived = run_cr_research_spectrum(request.model_copy(update={
        "optical_diagnostics": CROpticalDiagnosticOptions(continuum=True, signed_line_depth=True),
    }), loaded=_synthetic_model())
    _validate_bound_identity(derived)
    assert baseline.optical_diagnostics is None
    assert baseline.observation_identity == derived.observation_identity
    assert baseline.theory_radiance_W_m2_sr_nm == derived.theory_radiance_W_m2_sr_nm
    assert baseline.instrument_expected_counts == derived.instrument_expected_counts
    assert derived.optical_diagnostics is not None
    continuum = derived.optical_diagnostics.continuum
    assert continuum is not None
    assert len(continuum.free_free_W_m2_sr_nm) == len(derived.theory_wavelength_nm)
    assert continuum.integrated_free_free_W_m2_sr > 0
    depth = derived.optical_diagnostics.line_depth
    assert depth is not None and depth.transition_ids == ["rad:ArI:4p->4s"]
    with pytest.raises(ValueError, match="source identity"):
        _validate_bound_identity(derived.model_copy(update={
            "optical_diagnostics": derived.optical_diagnostics.model_copy(
                update={"diagnostic_identity": "wrong"}
            ),
        }))


def test_signed_depth_requires_physical_broadening() -> None:
    with pytest.raises(ValueError, match="requires physical_voigt"):
        CRResearchRequest(
            model_id="syn_voigt", ne_m3=1e17, forward=CRForwardOptions(),
            optical_diagnostics=CROpticalDiagnosticOptions(signed_line_depth=True),
        )
