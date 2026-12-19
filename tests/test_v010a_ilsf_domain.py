"""V0.10-A ILSF wavelength-domain regression tests.

All fixtures in this module are explicitly synthetic software test cases
(``synthetic fixture; not a real instrument calibration``) used to pin the
coordinate semantics of a wavelength-dependent instrumental line shape.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from arspectwin.instrument.virtual_twin import (
    TrackedParameter,
    VirtualInstrumentConfig,
    assess_instrument_capabilities,
)
from arspectwin.simulate.virtual_observation import (
    _eval_ilsf_arrays,
    _validate_observation_domains,
)
from backend.main import app
from backend.runs import PROJECT_ROOT
from backend.virtual_lab import (
    AdaptInstrumentWindowRequest,
    ScientificObservationRequest,
    VirtualLabService,
)

FIXTURE_REF = "synthetic fixture; not a real instrument calibration"


def _param(value: float, source: str = "calibrated") -> dict[str, object]:
    return {
        "value": value,
        "unit": "nm",
        "source": source,
        "source_ref": FIXTURE_REF,
        "is_assumption": source != "calibrated",
        "reviewed": source == "calibrated",
    }


def _raw_config(
    *,
    band_min_nm: float = 744.0,
    band_max_nm: float = 756.0,
    source: str = "calibrated",
    end_nm: float | None = 0.30,
    medium: str = "vacuum",
) -> dict[str, object]:
    payload: dict[str, object] = {
        "config_id": "synthetic-ilsf-fixture",
        "label": "合成测试配置（非真实标定）",
        "mode": "parametric",
        "kind": "array_spectrometer",
        "wavelength_medium": medium,
        "band_min_nm": band_min_nm,
        "band_max_nm": band_max_nm,
        "n_channels": 256,
        "ilsf_fwhm_nm": _param(0.10, source),
        "ilsf_lorentz_fraction": {
            "value": 0.0,
            "unit": "dimensionless",
            "source": "ideal",
            "is_assumption": True,
        },
        "wavelength_offset_nm": {
            "value": 0.0,
            "unit": "nm",
            "source": "calibrated",
            "is_assumption": False,
            "reviewed": True,
        },
    }
    if end_nm is not None:
        payload["ilsf_fwhm_end_nm"] = _param(end_nm, source)
    return payload


def _fwhm_nm(config: VirtualInstrumentConfig, wavelengths_nm: list[float]) -> np.ndarray:
    wl_m = np.asarray(wavelengths_nm, dtype=np.float64) * 1e-9
    fwhm, _ = _eval_ilsf_arrays(wl_m, config)
    return np.asarray(fwhm, dtype=np.float64) * 1e9


def test_legacy_band_anchored_curve_rebinds_widths_when_band_changes() -> None:
    """Reproduces the P1 defect for legacy configs without explicit domain coordinates."""
    legacy = VirtualInstrumentConfig.model_validate(_raw_config())
    assert legacy.ilsf_fwhm_domain_nm is None
    # Pre-fix edit path: same widths re-submitted on a narrower band, no explicit domain.
    narrow = VirtualInstrumentConfig.model_validate(
        _raw_config(band_min_nm=748.0, band_max_nm=752.0)
    )
    before = _fwhm_nm(legacy, [749.0, 752.0])
    after = _fwhm_nm(narrow, [749.0, 752.0])
    np.testing.assert_allclose(before, [0.183333333333333, 0.233333333333333], rtol=1e-12)
    # Without frozen coordinates the same physical wavelength gets a different width.
    assert after[0] < before[0] - 0.01 and after[1] > before[1] + 0.01
    # Fixed edit path pins the original physical coordinates and keeps the curve.
    fixed_edit = legacy.freeze_ilsf_domain().with_observation_band(748.0, 752.0)
    np.testing.assert_allclose(_fwhm_nm(fixed_edit, [749.0, 752.0]), before, rtol=1e-12)


@pytest.mark.parametrize("source", ["calibrated", "user_defined"])
@pytest.mark.parametrize(
    "band",
    [
        (746.0, 754.0),  # shrink
        (748.0, 752.0),  # shrink further
        (740.0, 760.0),  # expand beyond the original window
    ],
)
def test_frozen_domain_keeps_ilsf_consistent_across_window_edits(
    source: str, band: tuple[float, float],
) -> None:
    legacy = VirtualInstrumentConfig.model_validate(_raw_config(source=source))
    frozen = legacy.freeze_ilsf_domain()
    assert frozen.ilsf_fwhm_domain_nm == (744.0, 756.0)
    edited = frozen.with_observation_band(*band)
    assert (edited.band_min_nm, edited.band_max_nm) == band

    wavelengths = [747.0, 749.0, 750.0, 752.0, 754.0]
    baseline = _fwhm_nm(legacy, wavelengths)
    np.testing.assert_allclose(_fwhm_nm(edited, wavelengths), baseline, rtol=1e-12, atol=0.0)

    # Values, provenance and validity coordinates are retained verbatim.
    for field in ("ilsf_fwhm_nm", "ilsf_fwhm_end_nm"):
        assert getattr(edited, field) == getattr(legacy, field)
    assert edited.ilsf_fwhm_domain_nm == legacy.freeze_ilsf_domain().ilsf_fwhm_domain_nm


def test_fixed_width_ilsf_needs_no_domain_and_stays_constant_across_band_edits() -> None:
    fixed = VirtualInstrumentConfig.model_validate(_raw_config(end_nm=None))
    assert not fixed.has_wavelength_dependent_ilsf()
    assert fixed.freeze_ilsf_domain() is fixed
    narrowed = fixed.with_observation_band(748.0, 752.0)
    assert narrowed.ilsf_fwhm_domain_nm is None
    np.testing.assert_allclose(
        _fwhm_nm(narrowed, [745.0, 750.0, 755.0]), [0.10, 0.10, 0.10], rtol=0.0, atol=1e-15
    )


def test_adapt_instrument_window_freezes_domain_without_touching_evidence() -> None:
    legacy = VirtualInstrumentConfig.model_validate(_raw_config())
    adapted = AdaptInstrumentWindowRequest(
        source_min_nm=745.0,
        source_max_nm=755.0,
        source_wavelength_medium="vacuum",
        instrument=legacy,
    ).resolve()
    assert (adapted.band_min_nm, adapted.band_max_nm) == (745.5, 754.5)
    assert adapted.ilsf_fwhm_domain_nm == (744.0, 756.0)
    assert adapted.ilsf_fwhm_nm == legacy.ilsf_fwhm_nm
    assert adapted.ilsf_fwhm_end_nm == legacy.ilsf_fwhm_end_nm
    wavelengths = [747.0, 749.5, 750.0, 752.0, 754.0]
    np.testing.assert_allclose(
        _fwhm_nm(adapted, wavelengths), _fwhm_nm(legacy, wavelengths), rtol=1e-12
    )

    unchanged = AdaptInstrumentWindowRequest(
        source_min_nm=700.0,
        source_max_nm=800.0,
        source_wavelength_medium="vacuum",
        instrument=legacy,
    ).resolve()
    assert unchanged == legacy
    assert unchanged.config_sha256 == legacy.config_sha256
    assert unchanged.ilsf_fwhm_domain_nm is None

    already_frozen = adapted.freeze_ilsf_domain()
    assert already_frozen is adapted


def test_air_medium_window_edit_keeps_domain_and_medium_mismatch_is_rejected() -> None:
    air = VirtualInstrumentConfig.model_validate(_raw_config(medium="air"))
    adapted = AdaptInstrumentWindowRequest(
        source_min_nm=745.0,
        source_max_nm=755.0,
        source_wavelength_medium="air",
        instrument=air,
    ).resolve()
    assert adapted.wavelength_medium == "air"
    assert adapted.ilsf_fwhm_domain_nm == (744.0, 756.0)
    wavelengths = [749.0, 752.0]
    np.testing.assert_allclose(
        _fwhm_nm(adapted, wavelengths), _fwhm_nm(air, wavelengths), rtol=1e-12
    )
    with pytest.raises(ValueError, match="波长介质不同"):
        AdaptInstrumentWindowRequest(
            source_min_nm=745.0,
            source_max_nm=755.0,
            source_wavelength_medium="vacuum",
            instrument=air,
        ).resolve()


def test_domain_validation_guards_and_legacy_sha_stability() -> None:
    legacy = VirtualInstrumentConfig.model_validate(_raw_config())
    dumped = legacy.model_dump(mode="json")
    assert "ilsf_fwhm_domain_nm" not in dumped
    assert "ilsf_fwhm_domain_nm" not in legacy.model_dump_json()
    roundtrip = VirtualInstrumentConfig.model_validate_json(legacy.model_dump_json())
    assert roundtrip == legacy and roundtrip.config_sha256 == legacy.config_sha256

    frozen = legacy.freeze_ilsf_domain()
    assert "ilsf_fwhm_domain_nm" in frozen.model_dump(mode="json")
    assert frozen.config_sha256 != legacy.config_sha256
    assert VirtualInstrumentConfig.model_validate_json(frozen.model_dump_json()) == frozen

    with pytest.raises(ValidationError, match="ilsf_fwhm_domain_nm"):
        VirtualInstrumentConfig.model_validate({
            **_raw_config(), "ilsf_fwhm_domain_nm": [756.0, 744.0],
        })
    with pytest.raises(ValidationError, match="ilsf_fwhm_domain_nm"):
        VirtualInstrumentConfig.model_validate({
            **_raw_config(), "ilsf_fwhm_domain_nm": [744.0, 756.0],
            "ilsf_fwhm_nm": {
                "value": None, "unit": "nm", "source": "unknown",
            },
        })


def test_observation_domain_rejects_band_outside_declared_width_validity() -> None:
    raw = _raw_config()
    width = _param(0.10)
    width["valid_wavelength_nm"] = [744.0, 756.0]
    raw["ilsf_fwhm_nm"] = width
    expanded = VirtualInstrumentConfig.model_validate(raw).freeze_ilsf_domain()
    expanded = expanded.with_observation_band(740.0, 760.0)
    capability = assess_instrument_capabilities(expanded)
    with pytest.raises(ValueError, match="ilsf_fwhm_nm.valid_wavelength_nm"):
        _validate_observation_domains(expanded, capability, time_s=None)


def test_observe_sweep_and_archive_replay_with_domain_preserving_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    lab = VirtualLabService(PROJECT_ROOT, tmp_path / "runs")
    monkeypatch.setattr("backend.routers.scene_lab.virtual_lab_service", lab)
    client = TestClient(app)
    endpoint = "/api/scene-lab/virtual"
    presets = client.get(f"{endpoint}/presets").json()
    base = next(p for p in presets["builtin_presets"] if p["config_id"] == "array-standard-v08")
    varying_raw = {
        **base,
        "band_min_nm": 335.0,
        "band_max_nm": 378.0,
        "ilsf_fwhm_end_nm": {
            "value": 0.32, "unit": "nm", "source": "user_defined", "is_assumption": True,
        },
    }
    varying = VirtualInstrumentConfig.model_validate(varying_raw)
    shrunk = varying.freeze_ilsf_domain().with_observation_band(340.0, 370.0)
    assert shrunk.ilsf_fwhm_domain_nm == (335.0, 378.0)
    spec = client.get(f"{endpoint}/preset-spec/n2_sps").json()

    observed = client.post(f"{endpoint}/spec/observe", json={
        "scientific_spec": spec, "instrument": shrunk.model_dump(mode="json"),
    })
    assert observed.status_code == 200, observed.text
    swept = client.post(f"{endpoint}/sweep", json={
        "scientific_spec": spec,
        "parameter": "n2_rotational_temperature_K",
        "values": [650.0, 750.0],
        "instruments": [shrunk.model_dump(mode="json")],
    })
    assert swept.status_code == 200, swept.text

    # Legacy archive without the domain field replays with original bytes/identity.
    legacy_run = lab.observe_spec(ScientificObservationRequest.model_validate({
        "scientific_spec": spec,
        "instrument": varying.model_dump(mode="json"),
        "persistence_options": {"save_artifacts": True},
    }))
    restored_legacy = client.get(f"{endpoint}/runs/{legacy_run.run_id}/configuration")
    assert restored_legacy.status_code == 200, restored_legacy.text
    legacy_payload = restored_legacy.json()["instrument"]
    assert "ilsf_fwhm_domain_nm" not in legacy_payload
    assert legacy_payload["ilsf_fwhm_end_nm"]["value"] == 0.32
    replayed = client.post(f"{endpoint}/runs/{legacy_run.run_id}/replay")
    assert replayed.status_code == 200 and replayed.json()["replay_matched"]

    # Domain configs round-trip through the archive configuration restore.
    frozen_run = lab.observe_spec(ScientificObservationRequest.model_validate({
        "scientific_spec": spec,
        "instrument": shrunk.model_dump(mode="json"),
        "persistence_options": {"save_artifacts": True},
    }))
    restored_frozen = client.get(f"{endpoint}/runs/{frozen_run.run_id}/configuration")
    assert restored_frozen.status_code == 200, restored_frozen.text
    frozen_payload = restored_frozen.json()["instrument"]
    assert frozen_payload["ilsf_fwhm_domain_nm"] == [335.0, 378.0]
    assert frozen_payload["ilsf_fwhm_end_nm"]["value"] == 0.32
    assert frozen_payload["ilsf_fwhm_nm"]["source"] == base["ilsf_fwhm_nm"]["source"]
    frozen_replayed = client.post(f"{endpoint}/runs/{frozen_run.run_id}/replay")
    assert frozen_replayed.status_code == 200, frozen_replayed.text
    assert frozen_replayed.json()["replay_matched"]


def test_domain_parameter_role_and_scanning_rejection() -> None:
    with_domain = VirtualInstrumentConfig.model_validate({
        **_raw_config(), "ilsf_fwhm_domain_nm": [744.0, 756.0],
    })
    roles = assess_instrument_capabilities(with_domain).parameter_roles
    assert roles["ilsf_fwhm_domain_nm"] == "operator"
    assert roles["ilsf_fwhm_end_nm"] == "operator"
    legacy_roles = assess_instrument_capabilities(
        VirtualInstrumentConfig.model_validate(_raw_config())
    ).parameter_roles
    assert legacy_roles["ilsf_fwhm_domain_nm"] == "operator"

    def scanning_raw(kind: str) -> dict[str, object]:
        return {
            "config_id": f"synthetic-{kind}-fixture",
            "label": "合成扫描配置（非真实标定）",
            "mode": "parametric",
            "kind": kind,
            "requires_transient_source": kind == "pmt_mcs_time_resolved",
            "wavelength_medium": "vacuum",
            "band_min_nm": 744.0,
            "band_max_nm": 756.0,
            "n_channels": 256,
            **(
                {
                    "bin_width_s": {
                        "value": 1.0e-3, "unit": "s", "source": "user_defined",
                        "is_assumption": True,
                    },
                    "bin_count": 16,
                }
                if kind == "pmt_mcs_time_resolved"
                else {}
            ),
            "ilsf_fwhm_nm": _param(0.10, "user_defined"),
            "ilsf_lorentz_fraction": {
                "value": 0.0, "unit": "dimensionless", "source": "ideal", "is_assumption": True,
            },
            "wavelength_offset_nm": {
                "value": 0.0, "unit": "nm", "source": "calibrated",
                "is_assumption": False, "reviewed": True,
            },
        }

    for kind in ("scanning_monochromator", "pmt_mcs_time_resolved"):
        scanning = {**scanning_raw(kind), "ilsf_fwhm_domain_nm": [744.0, 756.0]}
        with pytest.raises(ValidationError, match="fixed rectangular passband"):
            VirtualInstrumentConfig.model_validate(scanning)
        scan_roles = assess_instrument_capabilities(
            VirtualInstrumentConfig.model_validate(scanning_raw(kind))
        ).parameter_roles
        assert scan_roles["ilsf_fwhm_domain_nm"] == "inactive"
        assert scan_roles["ilsf_fwhm_end_nm"] == "inactive"

    ideal = VirtualInstrumentConfig.model_validate({
        "config_id": "synthetic-ideal-fixture",
        "label": "合成理想谱配置",
        "mode": "ideal",
        "kind": "ideal_spectrum",
        "band_min_nm": 744.0,
        "band_max_nm": 756.0,
    })
    ideal_roles = assess_instrument_capabilities(ideal).parameter_roles
    assert ideal_roles["ilsf_fwhm_domain_nm"] == "inactive"


def test_legacy_parameter_fixture_remains_user_assumption_safe() -> None:
    """User-defined widths stay assumptions and never become calibrated evidence."""
    user = VirtualInstrumentConfig.model_validate(_raw_config(source="user_defined"))
    frozen = user.freeze_ilsf_domain()
    tracked = frozen.ilsf_fwhm_nm
    assert tracked.is_assumption and not tracked.reviewed
    assert tracked.previous_evidence is None
    assert isinstance(TrackedParameter.model_validate(tracked.model_dump()), TrackedParameter)
