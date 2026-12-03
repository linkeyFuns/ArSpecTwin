"""Unified run specifications and portable synthetic-run artifacts.

This module provides a software-only execution boundary. It does not authorize real hardware,
calibrated optical depths, experimental covariance providers or scientific claims.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin.atomic.io import file_sha256, normalize_sha256
from arspectwin.instrument.acquisition import (
    RepeatAccumulation,
    ScanAcquisitionSpec,
    ScanAxis,
    TimeBinSpec,
    synthesize_scan_acquisition,
)
from arspectwin.instrument.general import GeneralSpectrometerModel
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.spectra.contract_v2 import (
    SpectralConservationAudit,
    SpectralGridDeclaration,
    SpectrumV2,
)
from arspectwin.spectra.coordinates import SpectralDensityUnit
from arspectwin.spectra.forward import forward_spectrum
from arspectwin.spectra.photon_energy import PhotonEnergyConvention
from arspectwin.spectra.tau import synthetic_test_optical_depth

_RECEIPT = "receipt.json"
_MANIFEST = "manifest.json"
_RESULT = "result.json"
_ARRAYS = "result.npz"
_INPUT = "run.input.json"


class RunBlockedError(RuntimeError):
    def __init__(self, reason_code: str, message: str) -> None:
        self.reason_code = reason_code
        super().__init__(f"{reason_code}: {message}")


class RunSpec(StrictModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    config: Path
    output: Path
    reports_root: Path
    expected_sha256: str | None = None

    @model_validator(mode="after")
    def valid_hash(self) -> RunSpec:
        if self.expected_sha256 is not None:
            normalize_sha256(self.expected_sha256)
        return self


class SyntheticRunConfig(StrictModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    synthetic_test_only: Literal[True]
    seed: int = Field(default=0, ge=0)
    wavelength_min_m: float = Field(default=730e-9, gt=0.0, allow_inf_nan=False)
    wavelength_max_m: float = Field(default=770e-9, gt=0.0, allow_inf_nan=False)
    sample_count: int = Field(default=401, ge=3)
    line_center_m: float = Field(default=750e-9, gt=0.0, allow_inf_nan=False)
    line_sigma_m: float = Field(default=0.15e-9, gt=0.0, allow_inf_nan=False)
    tau_scale: float = Field(default=0.2, ge=0.0, allow_inf_nan=False)
    scan_center_count: int = Field(default=9, ge=1)
    trigger_count: int = Field(default=3, ge=1)
    repeat_count: int = Field(default=2, ge=1)
    time_bin_count: int = Field(default=4, ge=1)
    time_bin_width_s: float = Field(default=0.25, gt=0.0, allow_inf_nan=False)
    trigger_interval_s: float = Field(default=1.0, gt=0.0, allow_inf_nan=False)

    @model_validator(mode="after")
    def valid_grid(self) -> SyntheticRunConfig:
        if self.wavelength_min_m >= self.wavelength_max_m:
            raise ValueError("wavelength_min_m must be below wavelength_max_m")
        if not self.wavelength_min_m <= self.line_center_m <= self.wavelength_max_m:
            raise ValueError("line_center_m must lie inside the wavelength grid")
        if self.sample_count > 10001:
            raise ValueError("sample_count exceeds the software run limit")
        if (
            self.scan_center_count * self.trigger_count * self.repeat_count * self.time_bin_count
            > 1_000_000
        ):
            raise ValueError("scan output exceeds the software run limit")
        return self


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )


def _digest(value: object) -> str:
    return "sha256:" + hashlib.sha256(_canonical(value)).hexdigest()


def _read_json_bytes(raw: bytes, source: object) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RunBlockedError("run_input_invalid", f"cannot read JSON {source}: {error}") from error
    if not isinstance(value, dict):
        raise RunBlockedError("run_input_invalid", "run JSON must contain an object")
    return value


def _read_json(path: Path) -> dict[str, Any]:
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise RunBlockedError("run_input_invalid", f"cannot read JSON {path}: {error}") from error
    return _read_json_bytes(raw, path)


def _write_json(path: Path, value: object) -> None:
    with path.open("xb") as stream:
        stream.write(_canonical(value) + b"\n")


def _checked_file(path: Path) -> Path:
    if path.is_symlink() or not path.is_file():
        raise RunBlockedError("run_path_invalid", f"expected a regular non-link file: {path}")
    return path


def _relative_name(value: str) -> str:
    path = PurePosixPath(value)
    if not value or path.is_absolute() or ".." in path.parts or "\\" in value or ":" in value:
        raise RunBlockedError("run_path_invalid", f"unsafe relative artifact path: {value!r}")
    if path.as_posix() != value or value in {".", _MANIFEST, _RECEIPT}:
        raise RunBlockedError("run_path_invalid", f"invalid artifact path: {value!r}")
    return value


def _load_bound_spec(path: str | Path) -> tuple[RunSpec, bytes, str]:
    source = _checked_file(Path(path))
    payload = _read_json(source)
    try:
        spec = RunSpec.model_validate(payload)
    except ValueError as error:
        raise RunBlockedError("run_spec_invalid", str(error)) from error
    config = _checked_file(spec.config)
    try:
        config_bytes = config.read_bytes()
    except OSError as error:
        raise RunBlockedError(
            "run_input_invalid", f"cannot read config {config}: {error}"
        ) from error
    actual = "sha256:" + hashlib.sha256(config_bytes).hexdigest()
    if spec.expected_sha256 is not None and actual != normalize_sha256(spec.expected_sha256):
        raise RunBlockedError(
            "run_config_hash_mismatch", f"expected {spec.expected_sha256}, got {actual}"
        )
    return spec, config_bytes, actual


def load_run_spec(path: str | Path) -> RunSpec:
    return _load_bound_spec(path)[0]


def validate_run_spec(path: str | Path) -> dict[str, object]:
    try:
        spec, _, config_sha256 = _load_bound_spec(path)
        if not spec.reports_root.is_dir():
            return {
                "status": "blocked",
                "reason_code": "reports_root_missing",
                "message": "reports_root must be an existing directory",
            }
        return {
            "status": "valid",
            "reason_code": None,
            "config_sha256": config_sha256,
            "output_exists": spec.output.exists(),
            "reports_root_present": True,
            "synthetic_required_for_execution": True,
        }
    except RunBlockedError as error:
        return {
            "status": "blocked",
            "reason_code": error.reason_code,
            "message": str(error),
        }


def _build_spectrum(config: SyntheticRunConfig) -> SpectrumV2:
    wavelength = np.linspace(config.wavelength_min_m, config.wavelength_max_m, config.sample_count)
    density = np.exp(-0.5 * ((wavelength - config.line_center_m) / config.line_sigma_m) ** 2)
    density /= config.line_sigma_m * np.sqrt(2.0 * np.pi)
    return SpectrumV2(
        wavelength_m=wavelength,
        spectral_density=density,
        density_coordinate=wavelength.copy(),
        grid=SpectralGridDeclaration(
            wavelength_medium=WavelengthMedium.VACUUM,
            photon_energy_convention=PhotonEnergyConvention.TABULATED_WAVELENGTH,
            spectral_density_unit=SpectralDensityUnit.PER_METRE,
        ),
        source_wavelength_medium=WavelengthMedium.VACUUM,
        conservation=SpectralConservationAudit(
            source_integral=float(np.trapezoid(density, wavelength)),
            target_integral=float(np.trapezoid(density, wavelength)),
            integral_relative_error=0.0,
            roundtrip_max_relative_error=0.0,
            relative_tolerance=0.0,
            conserved=True,
        ),
    )


def _build_instrument(config: SyntheticRunConfig) -> GeneralSpectrometerModel:
    inner = np.linspace(config.wavelength_min_m + 1e-9, config.wavelength_max_m - 1e-9, 101)
    outer = np.linspace(config.wavelength_min_m - 1e-9, config.wavelength_max_m + 1e-9, 201)
    return GeneralSpectrometerModel(
        model_id="synthetic-array-spectrometer-v1",
        wavelength_medium=WavelengthMedium.VACUUM,
        pixel_edges_m=np.linspace(inner[0], inner[-1], inner.size + 1),
        ilsf_wavelength_m=outer,
        ilsf_fwhm_m=np.full_like(outer, 0.1e-9),
        ilsf_lorentz_fraction=np.zeros_like(outer),
        response_wavelength_m=outer,
        response=np.ones_like(outer),
        exposure_s=1.0,
        conversion_counts_m2_sr_per_joule=1e6,
        dark_rate_counts_s=1.0,
        read_noise_std_counts=1.0,
        full_well_counts=1e9,
        adc_bits=16,
    )


def _inventory(root: Path) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise RunBlockedError("run_path_invalid", f"artifact links are not allowed: {path}")
        if path.is_dir():
            continue
        if not path.is_file() or (path.parent == root and path.name in {_MANIFEST, _RECEIPT}):
            continue
        relative = _relative_name(path.relative_to(root).as_posix())
        records.append(
            {
                "path": relative,
                "bytes": path.stat().st_size,
                "sha256": file_sha256(path),
            }
        )
    return records


def _artifact_records(payloads: dict[str, bytes]) -> list[dict[str, object]]:
    return [
        {
            "path": name,
            "bytes": len(payload),
            "sha256": "sha256:" + hashlib.sha256(payload).hexdigest(),
        }
        for name, payload in sorted(payloads.items())
        if name not in {_MANIFEST, _RECEIPT}
    ]


def _read_directory_payloads(root: Path) -> dict[str, bytes]:
    payloads: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise RunBlockedError("run_path_invalid", f"artifact links are not allowed: {path}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise RunBlockedError("run_path_invalid", f"expected a regular file: {path}")
        relative = path.relative_to(root).as_posix()
        if path.parent == root and relative in {_MANIFEST, _RECEIPT}:
            continue
        payloads[_relative_name(relative)] = path.read_bytes()
    for name in (_MANIFEST, _RECEIPT):
        payloads[name] = _checked_file(root / name).read_bytes()
    return payloads


def _validate_result_arrays(
    payload: bytes, result: dict[str, Any], config: SyntheticRunConfig
) -> None:
    try:
        with np.load(io.BytesIO(payload), allow_pickle=False) as arrays:
            if not isinstance(arrays, np.lib.npyio.NpzFile):
                raise RunBlockedError("run_result_invalid", "result arrays must be an NPZ archive")
            names = arrays.files
            values = {name: arrays[name] for name in names}
    except RunBlockedError:
        raise
    except (OSError, ValueError, EOFError, zipfile.BadZipFile) as error:
        raise RunBlockedError(
            "run_result_invalid", f"cannot read result arrays without pickle: {error}"
        ) from error
    expected_shapes = {
        "wavelength_m": (config.sample_count,),
        "emergent_spectral_radiance": (config.sample_count,),
        "optical_depth": (config.sample_count,),
        "scan_centers_m": (config.scan_center_count,),
        "scan_time_bins_s": (config.time_bin_count,),
        "scan_trigger_times_s": (config.trigger_count,),
        "scan_counts": (
            config.repeat_count,
            config.trigger_count,
            config.time_bin_count,
            config.scan_center_count,
        ),
        "scan_expected_counts": (
            config.repeat_count,
            config.trigger_count,
            config.time_bin_count,
            config.scan_center_count,
        ),
        "scan_accumulated_counts": (
            config.trigger_count,
            config.time_bin_count,
            config.scan_center_count,
        ),
    }
    observation_names = {"pixel_centers_m", "counts", "expected_linear_counts"}
    present_observation = observation_names.intersection(names)
    if present_observation and present_observation != observation_names:
        raise RunBlockedError(
            "run_result_invalid", "result array names do not match the observation schema"
        )
    expected_names = set(expected_shapes) | (observation_names if present_observation else set())
    if (
        len(names) != len(set(names))
        or result.get("array_names") != sorted(names)
        or set(names) != expected_names
    ):
        raise RunBlockedError("run_result_invalid", "result array names differ from the schema")
    declared_shapes = result.get("array_shapes")
    if not isinstance(declared_shapes, dict) or declared_shapes != {
        name: list(values[name].shape) for name in names
    }:
        raise RunBlockedError("run_result_invalid", "result array shapes differ from result.json")
    declared_dtypes = result.get("array_dtypes")
    if not isinstance(declared_dtypes, dict) or declared_dtypes != {
        name: str(value.dtype) for name, value in values.items()
    }:
        raise RunBlockedError("run_result_invalid", "result array dtypes differ from result.json")
    scan_shape = [
        config.repeat_count,
        config.trigger_count,
        config.time_bin_count,
        config.scan_center_count,
    ]
    if result.get("scan_shape") != scan_shape:
        raise RunBlockedError(
            "run_result_invalid", "result scan shape differs from the config axes"
        )
    for name, value in values.items():
        if list(value.shape) != declared_shapes[name]:
            raise RunBlockedError(
                "run_result_invalid", f"result array shape differs from the config axes: {name}"
            )
        if value.dtype.kind not in "fiu" or not np.all(np.isfinite(value)):
            raise RunBlockedError(
                "run_result_invalid", f"result array must be finite and numeric: {name}"
            )
    for name, expected in expected_shapes.items():
        if tuple(declared_shapes[name]) != expected:
            raise RunBlockedError(
                "run_result_invalid", f"result array shape differs from the bound config: {name}"
            )
    # Fixed execution-mode acquisition contract: raw counts are non-negative integers,
    # expectations non-negative, and the accumulated array is the axis-0 sum.
    scan_counts = values["scan_counts"]
    if scan_counts.dtype.kind not in "iu" or np.any(scan_counts < 0):
        raise RunBlockedError("run_result_invalid", "raw scan counts must be non-negative integers")
    scan_expected = values["scan_expected_counts"]
    if np.any(scan_expected < 0.0):
        raise RunBlockedError("run_result_invalid", "scan expectations must be non-negative")
    expected_accumulated = scan_counts.sum(axis=0, dtype=np.float64)
    if not np.array_equal(values["scan_accumulated_counts"], expected_accumulated):
        raise RunBlockedError(
            "run_result_invalid", "accumulated scan counts do not match the axis-0 sum"
        )
    # Time-bin and trigger axes are fully determined by the bound config.
    expected_time_bins = (
        np.arange(config.time_bin_count, dtype=np.float64) + 0.5
    ) * config.time_bin_width_s
    if not np.array_equal(values["scan_time_bins_s"], expected_time_bins):
        raise RunBlockedError(
            "run_result_invalid", "scan time-bin axis differs from the bound config"
        )
    expected_triggers = (
        np.arange(config.trigger_count, dtype=np.float64) * config.trigger_interval_s
    )
    if not np.array_equal(values["scan_trigger_times_s"], expected_triggers):
        raise RunBlockedError(
            "run_result_invalid", "scan trigger axis differs from the bound config"
        )
    # Observation arrays follow the instrument model: quantized counts are float, but must be
    # one-dimensional, non-negative and share a single pixel axis length.
    if present_observation:
        observation_counts = values["counts"]
        if observation_counts.ndim != 1 or np.any(observation_counts < 0.0):
            raise RunBlockedError(
                "run_result_invalid", "observation counts must be a 1-D non-negative array"
            )
        expected_linear = values["expected_linear_counts"]
        if expected_linear.ndim != 1 or np.any(expected_linear < 0.0):
            raise RunBlockedError(
                "run_result_invalid", "expected linear counts must be a 1-D non-negative array"
            )
        pixel_centers = values["pixel_centers_m"]
        if pixel_centers.ndim != 1 or pixel_centers.shape != observation_counts.shape:
            raise RunBlockedError(
                "run_result_invalid", "pixel centers must be 1-D and match observation counts"
            )
    if not np.array_equal(
        values["wavelength_m"],
        np.linspace(config.wavelength_min_m, config.wavelength_max_m, config.sample_count),
    ):
        raise RunBlockedError("run_result_invalid", "wavelength axis differs from the bound config")
    if not np.array_equal(
        values["scan_centers_m"],
        np.linspace(
            config.line_center_m - 2e-9, config.line_center_m + 2e-9, config.scan_center_count
        ),
    ):
        raise RunBlockedError(
            "run_result_invalid", "scan center axis differs from the bound config"
        )


def _validate_run_payloads(
    payloads: dict[str, bytes], *, portable: bool = False
) -> dict[str, object]:
    def claim_error(message: str) -> RunBlockedError:
        if portable:
            if message == "synthetic result cannot claim scientific validation":
                message = "archive result has invalid synthetic semantics"
            return RunBlockedError("portable_scientific_claim_forbidden", message)
        return RunBlockedError("run_scientific_claim_forbidden", message)

    required = {_RECEIPT, _MANIFEST, _INPUT, _RESULT, _ARRAYS}
    missing = required.difference(payloads)
    if missing:
        raise RunBlockedError(
            "portable_artifact_missing" if portable else "run_artifact_missing",
            f"required artifact is missing: {sorted(missing)[0]}",
        )
    receipt = _read_json_bytes(payloads[_RECEIPT], _RECEIPT)
    if receipt.get("content_sha256") != _digest(
        {key: value for key, value in receipt.items() if key != "content_sha256"}
    ):
        raise RunBlockedError(
            "portable_receipt_hash_mismatch" if portable else "run_receipt_hash_mismatch",
            "receipt content hash does not match",
        )
    if receipt.get("status") != "completed" or receipt.get("synthetic_test_only") is not True:
        raise RunBlockedError(
            "portable_run_not_completed" if portable else "run_not_completed",
            "only completed synthetic runs can be validated",
        )
    if receipt.get("scientific_validation_performed") is not False:
        raise claim_error("synthetic receipt cannot claim scientific validation")
    manifest = _read_json_bytes(payloads[_MANIFEST], _MANIFEST)
    expected_manifest = receipt.get("manifest_sha256")
    if expected_manifest != "sha256:" + hashlib.sha256(payloads[_MANIFEST]).hexdigest():
        raise RunBlockedError(
            "portable_manifest_hash_mismatch" if portable else "run_manifest_hash_mismatch",
            "manifest hash does not match receipt",
        )
    if (
        receipt.get("input_snapshot_sha256")
        != "sha256:" + hashlib.sha256(payloads[_INPUT]).hexdigest()
    ):
        raise RunBlockedError(
            "portable_input_hash_mismatch" if portable else "run_input_hash_mismatch",
            "input snapshot hash does not match receipt",
        )
    input_snapshot = _read_json_bytes(payloads[_INPUT], _INPUT)
    input_config = input_snapshot.get("config")
    if not isinstance(input_config, dict) or input_config.get("synthetic_test_only") is not True:
        raise claim_error("input snapshot is not explicitly synthetic")
    config_raw = input_snapshot.get("config_bytes_utf8")
    if not isinstance(config_raw, str):
        raise RunBlockedError("run_input_invalid", "input snapshot lacks the bound config bytes")
    snapshot_config_sha256 = "sha256:" + hashlib.sha256(config_raw.encode("utf-8")).hexdigest()
    bound_config = _read_json_bytes(config_raw.encode("utf-8"), "bound config bytes")
    if bound_config != input_config or bound_config.get("synthetic_test_only") is not True:
        raise claim_error("bound config bytes differ from the synthetic snapshot")
    if (
        snapshot_config_sha256 != receipt.get("config_sha256")
        or input_snapshot.get("config_sha256") != snapshot_config_sha256
    ):
        raise RunBlockedError(
            "run_input_invalid", "input snapshot config identity differs from receipt"
        )
    try:
        config = SyntheticRunConfig.model_validate(input_config)
    except ValueError as error:
        raise RunBlockedError(
            "run_input_invalid", f"bound synthetic config is invalid: {error}"
        ) from error
    if manifest.get("synthetic_test_only") is not True:
        raise claim_error("manifest is not explicitly synthetic")
    records = manifest.get("artifacts")
    if not isinstance(records, list):
        raise RunBlockedError(
            "portable_manifest_invalid" if portable else "run_manifest_invalid",
            "manifest artifacts must be a list",
        )
    if records != _artifact_records(payloads):
        raise RunBlockedError(
            "portable_inventory_mismatch" if portable else "run_artifact_inventory_mismatch",
            "artifact inventory or hashes differ (missing, unlisted, or mismatched artifacts)",
        )
    if receipt.get("artifact_count") != len(records):
        raise RunBlockedError(
            "portable_inventory_mismatch" if portable else "run_receipt_invalid",
            "receipt artifact count differs from manifest",
        )
    result = _read_json_bytes(payloads[_RESULT], _RESULT)
    if result.get("synthetic_test_only") is not True:
        raise claim_error("synthetic result lacks its test-only marker")
    if result.get("scientific_validation_performed") is not False:
        raise claim_error("synthetic result cannot claim scientific validation")
    if result.get("schema_version") != "1.0.0" or result.get("seed") != config.seed:
        raise RunBlockedError(
            "run_result_invalid", "result schema or seed differs from the bound config"
        )
    _validate_result_arrays(payloads[_ARRAYS], result, config)
    return {
        "status": "valid",
        "synthetic_test_only": True,
        "artifact_count": len(records),
        "manifest_sha256": expected_manifest,
        "receipt_sha256": "sha256:" + hashlib.sha256(payloads[_RECEIPT]).hexdigest(),
    }


def validate_run_artifact(directory: str | Path) -> dict[str, object]:
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise RunBlockedError(
            "run_artifact_missing", f"run directory is missing or invalid: {root}"
        )
    return _validate_run_payloads(_read_directory_payloads(root))


def execute_synthetic_run(path: str | Path) -> dict[str, object]:
    spec, config_bytes, config_sha256 = _load_bound_spec(path)
    if not spec.reports_root.is_dir():
        raise RunBlockedError("reports_root_missing", "reports_root must be an existing directory")
    if spec.output.exists():
        raise RunBlockedError("run_output_exists", "output directory must not already exist")
    config_payload = _read_json_bytes(config_bytes, spec.config)
    try:
        config = SyntheticRunConfig.model_validate(config_payload)
    except ValueError as error:
        raise RunBlockedError("synthetic_config_invalid", str(error)) from error
    spec.output.parent.mkdir(parents=True, exist_ok=True)
    spec.output.mkdir()
    started = datetime.now(UTC).isoformat()
    try:
        spectrum = _build_spectrum(config)
        instrument = _build_instrument(config)
        tau = synthetic_test_optical_depth(
            spectrum.wavelength_m,
            wavelength_medium=WavelengthMedium.VACUUM,
            scale=config.tau_scale,
            confirm_test_only=True,
        )
        forward = forward_spectrum(
            spectrum,
            tau,
            instrument_model=instrument,
            rng=np.random.default_rng(config.seed),
        )
        centers = np.linspace(
            config.line_center_m - 2e-9,
            config.line_center_m + 2e-9,
            config.scan_center_count,
        )
        scan_spec = ScanAcquisitionSpec(
            scan_id="synthetic-scan-v1",
            axis=ScanAxis(centers, WavelengthMedium.VACUUM),
            time_bins=TimeBinSpec(config.time_bin_width_s, config.time_bin_count),
            trigger_count=config.trigger_count,
            trigger_interval_s=config.trigger_interval_s,
            repeats=RepeatAccumulation(config.repeat_count),
            synthetic_test_only=True,
        )
        scan = synthesize_scan_acquisition(
            spectrum,
            instrument,
            scan_spec,
            rng=np.random.default_rng(config.seed + 1),
        )
        _write_json(
            spec.output / _INPUT,
            {
                "config": config_payload,
                "config_bytes_utf8": config_bytes.decode("utf-8"),
                "config_sha256": config_sha256,
                "reports_root_required": True,
                "absolute_paths_omitted": True,
            },
        )
        observation = forward.instrument_observation
        arrays: dict[str, NDArray[Any]] = {
            "wavelength_m": spectrum.wavelength_m,
            "emergent_spectral_radiance": forward.emergent_spectral_radiance,
            "optical_depth": forward.optical_depth,
            "scan_centers_m": scan.center_wavelengths_m,
            "scan_time_bins_s": scan.time_bins_s,
            "scan_trigger_times_s": scan.trigger_times_s,
            "scan_counts": scan.counts,
            "scan_expected_counts": scan.expected_counts,
            "scan_accumulated_counts": scan.accumulated_counts,
        }
        if observation is not None:
            arrays["pixel_centers_m"] = observation.pixel_centers_m
            arrays["counts"] = observation.counts
            arrays["expected_linear_counts"] = observation.expected_linear_counts
        with (spec.output / _ARRAYS).open("xb") as stream:
            np.savez_compressed(stream, allow_pickle=False, **arrays)
        _write_json(
            spec.output / _RESULT,
            {
                "schema_version": "1.0.0",
                "synthetic_test_only": True,
                "seed": config.seed,
                "forward": asdict(forward.conservation),
                "scan_shape": list(scan.counts.shape),
                "array_names": sorted(arrays),
                "array_shapes": {name: list(value.shape) for name, value in arrays.items()},
                "array_dtypes": {name: str(value.dtype) for name, value in arrays.items()},
                "scientific_validation_performed": False,
            },
        )
        artifacts = _inventory(spec.output)
        manifest = {
            "schema_version": "1.0.0",
            "synthetic_test_only": True,
            "artifacts": artifacts,
        }
        _write_json(spec.output / _MANIFEST, manifest)
        receipt: dict[str, object] = {
            "schema_version": "1.0.0",
            "status": "completed",
            "synthetic_test_only": True,
            "started_at": started,
            "completed_at": datetime.now(UTC).isoformat(),
            "config_sha256": config_sha256,
            "input_snapshot_sha256": file_sha256(spec.output / _INPUT),
            "manifest_sha256": file_sha256(spec.output / _MANIFEST),
            "artifact_count": len(artifacts),
            "scientific_validation_performed": False,
        }
        receipt["content_sha256"] = _digest(receipt)
        _write_json(spec.output / _RECEIPT, receipt)
    except Exception as error:
        failure: dict[str, object] = {
            "schema_version": "1.0.0",
            "status": "blocked",
            "synthetic_test_only": True,
            "started_at": started,
            "failed_at": datetime.now(UTC).isoformat(),
            "reason_code": getattr(error, "reason_code", "synthetic_run_failed"),
            "message": str(error),
            "scientific_validation_performed": False,
        }
        failure["content_sha256"] = _digest(failure)
        _write_json(spec.output / _RECEIPT, failure)
        if isinstance(error, RunBlockedError):
            raise
        raise RunBlockedError("synthetic_run_failed", str(error)) from error
    return validate_run_artifact(spec.output)
