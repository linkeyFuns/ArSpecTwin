from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

from arspectwin.forward import forward_spectrum
from arspectwin.instrument.general import build_generic_silicon_oes_model
from arspectwin.schemas import WavelengthMedium
from arspectwin.spectra import (
    OpticalDepth,
    SpectralDensityUnit,
    SpectralGridDeclaration,
    TauBlockedError,
    TauSource,
    TauSourceKind,
    derive_optical_depth,
    intrinsic_spectrum,
    load_optical_depth_json,
    spectrum_v2,
    synthetic_test_optical_depth,
)
from arspectwin.spectra.coordinates import convert_spectral_density
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from arspectwin.spectra.tau import _numerical_sha256 as _numerical_binding


def _axis() -> np.ndarray:
    return np.linspace(500e-9, 502e-9, 2001)


def test_legacy_forward_exports_load_the_application_only_on_access() -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys

import arspectwin.spectra.forward as legacy

assert "arspectwin.forward" not in sys.modules
assert "arspectwin.instrument" not in sys.modules
assert "forward_spectrum" in dir(legacy)

from arspectwin.spectra.forward import ForwardConservationAudit, ForwardResult, forward_spectrum
from arspectwin import forward as application

assert ForwardConservationAudit is application.ForwardConservationAudit
assert ForwardResult is application.ForwardResult
assert forward_spectrum is application.forward_spectrum
""",
        ],
        check=True,
    )


def _spectrum(density: np.ndarray | None = None) -> object:
    axis = _axis()
    if density is None:
        density = intrinsic_spectrum(axis, [501e-9], [1e-3], [0.02e-9], [0.0])
    legacy = SimpleNamespace(
        wavelength_m=axis,
        spectral_density_W_m2_sr_m=density,
        wavelength_medium=WavelengthMedium.VACUUM,
        photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
    )
    return spectrum_v2(
        legacy,  # type: ignore[arg-type]
        grid=SpectralGridDeclaration(
            wavelength_medium=WavelengthMedium.VACUUM,
            photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
            spectral_density_unit=SpectralDensityUnit.PER_METRE,
        ),
    )


def _tau(scale: float, *, axis: np.ndarray | None = None) -> OpticalDepth:
    return synthetic_test_optical_depth(
        _axis() if axis is None else axis,
        wavelength_medium=WavelengthMedium.VACUUM,
        scale=scale,
        confirm_test_only=True,
    )


def _instrument():
    return build_generic_silicon_oes_model(
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1e6,
        ilsf_fwhm_m=0.05e-9,
        dark_rate_counts_s=0.25,
        read_noise_std_counts=0.0,
        full_well_counts=1e6,
        wavelength_min_m=500e-9,
        wavelength_max_m=502e-9,
        pixel_count=128,
        wavelength_medium=WavelengthMedium.VACUUM,
    )


def test_missing_tau_is_blocked_not_zero() -> None:
    with pytest.raises(TauBlockedError) as captured:
        forward_spectrum(_spectrum(), None)  # type: ignore[arg-type]
    assert captured.value.reason_code == "tau_missing"


def test_synthetic_tau_requires_explicit_test_confirmation() -> None:
    with pytest.raises(TauBlockedError) as captured:
        synthetic_test_optical_depth(
            _axis(),
            wavelength_medium=WavelengthMedium.VACUUM,
            scale=1.0,
        )
    assert captured.value.reason_code == "tau_synthetic_confirmation_required"


def test_zero_tau_is_identity() -> None:
    spectrum = _spectrum()
    result = forward_spectrum(spectrum, _tau(0.0))  # type: ignore[arg-type]
    np.testing.assert_array_equal(
        result.emergent_spectral_radiance,
        spectrum.spectral_density,  # type: ignore[attr-defined]
    )
    assert result.conservation.transfer_retained_fraction == pytest.approx(1.0)
    assert result.synthetic_test_only is True


def test_thin_limit_matches_series() -> None:
    spectrum = _spectrum()
    depth = 1e-12
    result = forward_spectrum(spectrum, _tau(depth))  # type: ignore[arg-type]
    expected = spectrum.spectral_density * (1.0 - depth / 2.0 + depth**2 / 6.0)  # type: ignore[attr-defined]
    np.testing.assert_allclose(result.emergent_spectral_radiance, expected, rtol=1e-14, atol=0.0)


def test_thick_limit_saturates_at_source_over_depth() -> None:
    axis = _axis()
    spectrum = _spectrum(np.full_like(axis, 2e6))
    result = forward_spectrum(spectrum, _tau(1e6))  # type: ignore[arg-type]
    np.testing.assert_allclose(result.emergent_spectral_radiance, 2.0, rtol=1e-14, atol=0.0)


def test_two_uniform_segments_match_one_slab() -> None:
    axis = _axis()
    thin = intrinsic_spectrum(axis, [501e-9], [1e-3], [0.02e-9], [0.0])
    single = forward_spectrum(_spectrum(thin), _tau(0.7))  # type: ignore[arg-type]
    half = _spectrum(thin / 2.0)
    first = forward_spectrum(half, _tau(0.35))  # type: ignore[arg-type]
    second = forward_spectrum(
        half,  # type: ignore[arg-type]
        _tau(0.35),
        incident_spectral_radiance=first.emergent_spectral_radiance,
    )
    np.testing.assert_allclose(
        second.emergent_spectral_radiance,
        single.emergent_spectral_radiance,
        rtol=1e-14,
        atol=1e-300,
    )


def test_transfer_to_instrument_count_balance() -> None:
    result = forward_spectrum(
        _spectrum(),  # type: ignore[arg-type]
        _tau(0.7),
        instrument_model=_instrument(),
    )
    assert result.instrument_observation is not None
    audit = result.instrument_observation.spectral_throughput_audit
    assert result.conservation.expected_signal_counts_sum == audit.expected_signal_counts_sum
    assert result.conservation.expected_total_counts_sum == audit.expected_total_counts_sum
    assert result.conservation.count_balance_relative_error < 1e-12
    assert result.conservation.transfer_retained_fraction < 1.0
    assert audit.expected_signal_counts_sum > 0.0


@pytest.mark.parametrize("depth", [-1.0, np.nan, np.inf])
def test_invalid_tau_values_are_rejected(depth: float) -> None:
    with pytest.raises(ValueError, match="optical depth"):
        OpticalDepth(
            wavelength_m=_axis(),
            wavelength_medium=WavelengthMedium.VACUUM,
            optical_depth=np.full_like(_axis(), depth),
            source=TauSource(
                kind=TauSourceKind.SYNTHETIC_TEST_ONLY,
                source_id="invalid-tau-test",
                synthetic_test_only=True,
            ),
        )


def test_external_tau_hash_tamper_is_rejected(tmp_path: Path) -> None:
    axis = _axis()
    payload = {
        "schema_version": "1.0.0",
        "wavelength_medium": "vacuum",
        "wavelength_m": axis.tolist(),
        "optical_depth": np.full_like(axis, 0.4).tolist(),
    }
    path = tmp_path / "tau.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    expected = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
    loaded = load_optical_depth_json(
        path,
        expected_sha256=expected,
        source_id="external-tau-test",
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    assert loaded.source.kind is TauSourceKind.EXTERNAL_FILE
    assert loaded.source.sha256 == expected

    payload["optical_depth"][0] = 0.9
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(TauBlockedError) as captured:
        load_optical_depth_json(
            path,
            expected_sha256=expected,
            source_id="external-tau-test",
            wavelength_medium=WavelengthMedium.VACUUM,
        )
    assert captured.value.reason_code == "tau_hash_mismatch"


def _write_external_tau(tmp_path: Path, medium: str = "vacuum") -> tuple[Path, str]:
    axis = _axis()
    payload = {
        "schema_version": "1.0.0",
        "wavelength_medium": medium,
        "wavelength_m": axis.tolist(),
        "optical_depth": np.full_like(axis, 0.4).tolist(),
    }
    path = tmp_path / "tau.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path, "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize(
    "payload_medium,explicit_medium",
    [
        ("air", WavelengthMedium.VACUUM),
        ("vacuum", WavelengthMedium.AIR),
    ],
)
def test_external_tau_payload_medium_conflict_is_rejected(
    tmp_path: Path, payload_medium: str, explicit_medium: WavelengthMedium
) -> None:
    path, expected = _write_external_tau(tmp_path, payload_medium)
    with pytest.raises(TauBlockedError) as captured:
        load_optical_depth_json(
            path,
            expected_sha256=expected,
            source_id="external-tau-test",
            wavelength_medium=explicit_medium,
        )
    assert captured.value.reason_code == "tau_source_invalid"
    assert "medium" in str(captured.value)


@pytest.mark.parametrize("mutation", ["missing", "unknown"])
def test_external_tau_requires_known_medium_schema(tmp_path: Path, mutation: str) -> None:
    path, expected = _write_external_tau(tmp_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    if mutation == "missing":
        del payload["wavelength_medium"]
    else:
        payload["unreviewed_semantics"] = True
    path.write_text(json.dumps(payload), encoding="utf-8")
    expected = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(TauBlockedError) as captured:
        load_optical_depth_json(
            path,
            expected_sha256=expected,
            source_id="external-tau-test",
            wavelength_medium=WavelengthMedium.VACUUM,
        )
    assert captured.value.reason_code == "tau_source_invalid"


def test_external_tau_arrays_are_copied_frozen_and_payload_bound(tmp_path: Path) -> None:
    path, expected = _write_external_tau(tmp_path)
    loaded = load_optical_depth_json(
        path,
        expected_sha256=expected,
        source_id="external-tau-test",
        wavelength_medium=WavelengthMedium.VACUUM,
    )
    assert loaded.source.numerical_sha256 is not None
    with pytest.raises(ValueError):
        loaded.optical_depth[0] = 10.0
    with pytest.raises(ValueError):
        loaded.wavelength_m[0] = 1e-6
    spectrum = _spectrum()
    before = forward_spectrum(spectrum, loaded)  # type: ignore[arg-type]
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    after = forward_spectrum(spectrum, loaded)  # type: ignore[arg-type]
    np.testing.assert_array_equal(
        before.emergent_spectral_radiance, after.emergent_spectral_radiance
    )


def test_tau_rejects_mismatched_numerical_binding() -> None:
    depth = _tau(0.7)
    tampered_source = replace(depth.source, numerical_sha256="sha256:" + "0" * 64)
    with pytest.raises(ValueError, match="numerical payload"):
        OpticalDepth(
            depth.wavelength_m, depth.wavelength_medium, depth.optical_depth, tampered_source
        )


def test_derived_tau_is_blocked_at_forward_consumption() -> None:
    # A DERIVED source without a loader-established numerical binding is rejected at
    # construction rather than silently auto-signed.
    with pytest.raises(ValueError, match="numerical binding"):
        OpticalDepth(
            _axis(),
            WavelengthMedium.VACUUM,
            np.full_like(_axis(), 0.7),
            TauSource(TauSourceKind.DERIVED, "unverified-derived-test", "sha256:" + "0" * 64),
        )
    # Even a DERIVED source carrying a binding is still blocked at the consumption boundary,
    # because real derivation requires calibrated density and review.
    axis = _axis()
    derived = OpticalDepth(
        axis,
        WavelengthMedium.VACUUM,
        np.full_like(axis, 0.7),
        TauSource(
            TauSourceKind.DERIVED,
            "unverified-derived-test",
            "sha256:" + "0" * 64,
            numerical_sha256=_numerical_binding(
                axis, np.full_like(axis, 0.7), WavelengthMedium.VACUUM
            ),
        ),
    )
    with pytest.raises(TauBlockedError) as captured:
        forward_spectrum(_spectrum(), derived)  # type: ignore[arg-type]
    assert captured.value.reason_code == "tau_derivation_requires_calibrated_density"


@pytest.mark.parametrize(
    "field,value",
    [
        ("expected_linear_counts", np.nan),
        ("expected_linear_counts", np.inf),
        ("counts", np.nan),
        ("expected_signal_counts_sum", np.nan),
        ("expected_total_counts_sum", np.inf),
    ],
)
def test_forward_rejects_nonfinite_counts_and_audit(field: str, value: float) -> None:
    spectrum = _spectrum()
    depth = _tau(0.7)
    model = _instrument()
    observation = forward_spectrum(
        spectrum,
        depth,
        instrument_model=model,  # type: ignore[arg-type]
    ).instrument_observation
    assert observation is not None
    if field in {"expected_signal_counts_sum", "expected_total_counts_sum"}:
        audit = SimpleNamespace(**{**vars(observation.spectral_throughput_audit), field: value})
        observation = replace(observation, spectral_throughput_audit=audit)
    else:
        observation = replace(
            observation, **{field: np.full_like(getattr(observation, field), value)}
        )
    with (
        patch(
            "arspectwin.forward.simulate_general_spectrometer",
            return_value=observation,
        ),
        pytest.raises(ValueError, match="finite"),
    ):
        forward_spectrum(spectrum, depth, instrument_model=model)  # type: ignore[arg-type]


def test_real_tau_derivation_is_blocked() -> None:
    with pytest.raises(TauBlockedError) as captured:
        derive_optical_depth(
            cross_section_m2=[1e-20],
            number_density_m3=[1e20],
            path_length_m=0.01,
            wavelength_m=[500e-9],
            wavelength_medium=WavelengthMedium.VACUUM,
            source_id="uncalibrated-test",
        )
    assert captured.value.reason_code == "tau_derivation_requires_calibrated_density"


def test_tau_medium_mismatch_is_rejected() -> None:
    tau = synthetic_test_optical_depth(
        _axis(),
        wavelength_medium=WavelengthMedium.AIR,
        scale=0.5,
        confirm_test_only=True,
    )
    with pytest.raises(ValueError, match="media differ"):
        forward_spectrum(_spectrum(), tau)  # type: ignore[arg-type]


def test_tau_grid_mismatch_is_rejected() -> None:
    with pytest.raises(ValueError, match="same wavelength grid"):
        forward_spectrum(_spectrum(), _tau(0.5, axis=_axis()[:-1]))  # type: ignore[arg-type]


def test_instrument_medium_mismatch_is_rejected() -> None:
    model = replace(_instrument(), wavelength_medium=WavelengthMedium.AIR)
    with pytest.raises(ValueError, match="instrument and spectrum"):
        forward_spectrum(_spectrum(), _tau(0.5), instrument_model=model)  # type: ignore[arg-type]


def test_per_nanometre_spectrum_is_converted_before_transfer() -> None:
    axis = _axis()
    thin = intrinsic_spectrum(axis, [501e-9], [1e-3], [0.02e-9], [0.0])
    legacy = SimpleNamespace(
        wavelength_m=axis,
        spectral_density_W_m2_sr_m=thin,
        wavelength_medium=WavelengthMedium.VACUUM,
        photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
    )
    per_nm = spectrum_v2(
        legacy,  # type: ignore[arg-type]
        grid=SpectralGridDeclaration(
            wavelength_medium=WavelengthMedium.VACUUM,
            photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
            spectral_density_unit=SpectralDensityUnit.PER_NANOMETRE,
        ),
    )
    result = forward_spectrum(per_nm, _tau(0.0))  # type: ignore[arg-type]
    _, recovered = convert_spectral_density(
        axis,
        per_nm.spectral_density,
        wavelength_medium=per_nm.grid.wavelength_medium,
        source=SpectralDensityUnit.PER_NANOMETRE,
        target=SpectralDensityUnit.PER_METRE,
    )
    np.testing.assert_allclose(result.emergent_spectral_radiance, recovered, rtol=1e-14, atol=0.0)
