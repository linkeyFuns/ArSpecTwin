"""Source-bound CPU-golden agreement audit for an M1 assumption sweep."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.instrument import GaussianLineInstrumentOperator, load_general_spectrometer_config
from arspectwin.instrument.line_tail_comparison import (
    ACTIVE_FLOOR_COUNTS as ACTIVE_FLOOR_COUNTS,
)
from arspectwin.instrument.line_tail_comparison import (
    ACTIVE_FLOOR_FRACTION as ACTIVE_FLOOR_FRACTION,
)
from arspectwin.simulate.m1_scenario_sweep import (
    M1ScenarioSpec,
    validate_m1_scenario_sweep_artifact,
)
from arspectwin.spectra import atomic_m1_line_radiance

FloatArray = NDArray[np.float64]
BackendStatus = Literal[
    "within_tolerance",
    "outside_tolerance",
    "source_unavailable",
    "backend_unsupported",
    "numerical_failed",
]
RELATIVE_L2_TOLERANCE = 1e-3
ACTIVE_MAX_RELATIVE_TOLERANCE = 7e-3


@dataclass(frozen=True)
class M1JointBackendRow:
    scenario_id: str
    status: BackendStatus
    relative_l2_signal_difference: float | None
    active_max_relative_signal_difference: float | None
    active_pixel_count: int | None
    error_type: str | None
    error_message: str | None


@dataclass(frozen=True)
class M1JointBackendAudit:
    input_files: tuple[tuple[str, Path, str], ...]
    scenario_ids: tuple[str, ...]
    pixel_centers_m: FloatArray
    cpu_expected_counts: FloatArray
    fast_expected_counts: FloatArray
    rows: tuple[M1JointBackendRow, ...]


@dataclass(frozen=True)
class WrittenM1JointBackendAudit:
    directory: Path
    arrays_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1JointBackendAudit:
    row_count: int
    within_tolerance_count: int
    manifest_file_sha256: str


def _signal_agreement(cpu_signal: FloatArray, fast_signal: FloatArray) -> tuple[float, float]:
    cpu = np.asarray(cpu_signal, dtype=np.float64)
    fast = np.asarray(fast_signal, dtype=np.float64)
    if (
        cpu.ndim != 1
        or cpu.shape != fast.shape
        or cpu.size == 0
        or not np.all(np.isfinite(cpu))
        or not np.all(np.isfinite(fast))
        or np.any(cpu < 0.0)
        or np.any(fast < 0.0)
    ):
        raise ValueError("signal arrays must be finite, nonnegative, and equally sized")
    norm = float(np.linalg.norm(cpu))
    if norm <= 0.0:
        raise ValueError("signal arrays have a zero CPU reference")
    active = cpu > max(ACTIVE_FLOOR_COUNTS, ACTIVE_FLOOR_FRACTION * float(np.max(cpu)))
    if not np.any(active):
        raise ValueError("signal arrays have no peak-supported pixels")
    relative_l2 = float(np.linalg.norm(fast - cpu) / norm)
    active_max = float(np.max(np.abs(fast[active] - cpu[active]) / cpu[active]))
    return relative_l2, active_max


def audit_m1_joint_backend(directory: str | Path) -> M1JointBackendAudit:
    """Re-evaluate every saved CPU scenario with the restricted analytic count backend."""
    root = Path(directory).resolve()
    validated = validate_m1_scenario_sweep_artifact(root)
    manifest_path = root / "m1-scenarios.manifest.json"
    arrays_path = root / "m1-scenarios.npz"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sources = {item["label"]: item for item in manifest["input_files"]}
    for label, item in sources.items():
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"M1 backend source changed: {label}")
    atomic = load_atomic_snapshot(sources["atomic_snapshot"]["path"])
    selection = load_line_selection(sources["line_selection"]["path"])
    transitions = match_line_selection(atomic.snapshot, selection)
    instrument = load_general_spectrometer_config(sources["instrument_config"]["path"])
    if not instrument.config.simulation_assumption_only:
        raise ValueError("M1 backend audit needs a simulation-only instrument")
    specs = tuple(M1ScenarioSpec.model_validate(x) for x in manifest["config"]["scenarios"])
    if tuple(line.transition_id for line in transitions) != tuple(manifest["transition_ids"]):
        raise ValueError("M1 backend transition order differs from CPU artifact")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
        cpu = np.asarray(arrays["expected_linear_counts"], dtype=np.float64)
    if not np.array_equal(pixel, instrument.model.pixel_centers_m):
        raise ValueError("M1 backend pixel grid differs from CPU artifact")
    fast = np.full_like(cpu, np.nan)
    try:
        operator = GaussianLineInstrumentOperator.from_model(
            instrument.model, [line.wavelength_nm * 1e-9 for line in transitions]
        )
        backend_error: ValueError | None = None
    except ValueError as error:
        operator = None
        backend_error = error
    dark = instrument.model.dark_rate_counts_s * instrument.model.exposure_s
    rows: list[M1JointBackendRow] = []
    for index, spec in enumerate(specs):
        source_status = manifest["scenario_rows"][index]["status"]
        if source_status != "success":
            rows.append(
                M1JointBackendRow(
                    spec.scenario_id,
                    "source_unavailable",
                    None,
                    None,
                    None,
                    "CpuScenarioUnavailable",
                    source_status,
                )
            )
            continue
        if backend_error is not None:
            rows.append(
                M1JointBackendRow(
                    spec.scenario_id,
                    "backend_unsupported",
                    None,
                    None,
                    None,
                    type(backend_error).__name__,
                    str(backend_error),
                )
            )
            continue
        if spec.intrinsic_lorentz_hwhm_m != 0.0:
            rows.append(
                M1JointBackendRow(
                    spec.scenario_id,
                    "backend_unsupported",
                    None,
                    None,
                    None,
                    "UnsupportedIntrinsicProfile",
                    "fast backend requires zero intrinsic Lorentz HWHM",
                )
            )
            continue
        assert operator is not None
        try:
            lines = atomic_m1_line_radiance(
                atomic.snapshot,
                transitions,
                excitation_temperature_eV=spec.excitation_temperature_eV,
                total_upper_column_density_m2=spec.total_upper_column_density_m2,
            )
            candidate = operator.expected_linear_counts(
                lines.integrated_line_radiance_W_m2_sr,
                spec.intrinsic_gaussian_sigma_m,
            )
            fast[index] = candidate
            cpu_signal = np.maximum(cpu[index] - dark, 0.0)
            fast_signal = np.maximum(candidate - dark, 0.0)
            relative_l2, active_max = _signal_agreement(cpu_signal, fast_signal)
            active = cpu_signal > max(
                ACTIVE_FLOOR_COUNTS,
                ACTIVE_FLOOR_FRACTION * float(np.max(cpu_signal)),
            )
            status: BackendStatus = (
                "within_tolerance"
                if relative_l2 <= RELATIVE_L2_TOLERANCE
                and active_max <= ACTIVE_MAX_RELATIVE_TOLERANCE
                else "outside_tolerance"
            )
            rows.append(
                M1JointBackendRow(
                    spec.scenario_id,
                    status,
                    relative_l2,
                    active_max,
                    int(np.count_nonzero(active)),
                    None,
                    None,
                )
            )
        except ValueError as error:
            fast[index] = np.nan
            rows.append(
                M1JointBackendRow(
                    spec.scenario_id,
                    "numerical_failed",
                    None,
                    None,
                    None,
                    type(error).__name__,
                    str(error),
                )
            )
    inputs = (
        ("cpu_manifest", manifest_path, validated.manifest_file_sha256),
        ("cpu_arrays", arrays_path, file_sha256(arrays_path)),
        *((label, Path(item["path"]), item["sha256"]) for label, item in sources.items()),
    )
    return M1JointBackendAudit(
        inputs, tuple(spec.scenario_id for spec in specs), pixel, cpu, fast, tuple(rows)
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_joint_backend_audit(
    result: M1JointBackendAudit,
    directory: str | Path,
) -> WrittenM1JointBackendAudit:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 backend input changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 backend audit: {root}")
    root.mkdir(parents=True, exist_ok=False)
    arrays_path = root / "m1-joint-backend.npz"
    manifest_path = root / "m1-joint-backend.manifest.json"
    np.savez_compressed(
        arrays_path,
        pixel_centers_m=result.pixel_centers_m,
        cpu_expected_counts=result.cpu_expected_counts,
        fast_expected_counts=result.fast_expected_counts,
    )
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": "restricted_analytic_gaussian_vs_saved_full_cpu_expected_counts",
        "relative_l2_signal_tolerance": RELATIVE_L2_TOLERANCE,
        "active_max_relative_signal_tolerance": ACTIVE_MAX_RELATIVE_TOLERANCE,
        "active_floor_fraction_of_cpu_peak": ACTIVE_FLOOR_FRACTION,
        "active_floor_counts": ACTIVE_FLOOR_COUNTS,
        "scenario_ids": result.scenario_ids,
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in result.input_files
        ],
        "rows": [asdict(row) for row in result.rows],
        "arrays_file_sha256": file_sha256(arrays_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return WrittenM1JointBackendAudit(root, arrays_path, manifest_path)


def validate_m1_joint_backend_audit(directory: str | Path) -> ValidatedM1JointBackendAudit:
    root = Path(directory).resolve()
    manifest_path = root / "m1-joint-backend.manifest.json"
    arrays_path = root / "m1-joint-backend.npz"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
        or payload.get("relative_l2_signal_tolerance") != RELATIVE_L2_TOLERANCE
        or payload.get("active_max_relative_signal_tolerance") != ACTIVE_MAX_RELATIVE_TOLERANCE
        or payload.get("active_floor_fraction_of_cpu_peak") != ACTIVE_FLOOR_FRACTION
        or payload.get("active_floor_counts") != ACTIVE_FLOOR_COUNTS
        or payload.get("method") != "restricted_analytic_gaussian_vs_saved_full_cpu_expected_counts"
    ):
        raise ValueError("M1 backend manifest is invalid")
    if file_sha256(arrays_path) != payload.get("arrays_file_sha256"):
        raise ValueError("M1 backend arrays hash mismatch")
    rows = payload.get("rows")
    ids = payload.get("scenario_ids")
    if not isinstance(rows, list) or not isinstance(ids, list) or len(rows) != len(ids):
        raise ValueError("M1 backend rows are invalid")
    inputs = payload.get("input_files")
    if not isinstance(inputs, list) or {
        item.get("label") for item in inputs if isinstance(item, dict)
    } != {
        "cpu_manifest",
        "cpu_arrays",
        "preview_config",
        "atomic_snapshot",
        "line_selection",
        "instrument_config",
    }:
        raise ValueError("M1 backend input identities are invalid")
    for item in inputs:
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"M1 backend source hash mismatch: {item['label']}")
    instrument_source = next(item for item in inputs if item["label"] == "instrument_config")
    instrument = load_general_spectrometer_config(instrument_source["path"])
    dark = instrument.model.dark_rate_counts_s * instrument.model.exposure_s
    with np.load(arrays_path, allow_pickle=False) as arrays:
        if set(arrays.files) != {"pixel_centers_m", "cpu_expected_counts", "fast_expected_counts"}:
            raise ValueError("M1 backend array fields are invalid")
        pixel = arrays["pixel_centers_m"]
        cpu = arrays["cpu_expected_counts"]
        fast = arrays["fast_expected_counts"]
        if pixel.ndim != 1 or cpu.shape != fast.shape or cpu.shape != (len(rows), pixel.size):
            raise ValueError("M1 backend array shapes are invalid")
        for index, row in enumerate(rows):
            if row["scenario_id"] != ids[index]:
                raise ValueError("M1 backend scenario order is invalid")
            if row["status"] in {"within_tolerance", "outside_tolerance"}:
                if not np.all(np.isfinite(fast[index])):
                    raise ValueError("M1 backend compared row lacks fast counts")
                a, b = _signal_agreement(
                    np.maximum(cpu[index] - dark, 0.0),
                    np.maximum(fast[index] - dark, 0.0),
                )
                if (
                    not np.isclose(a, row["relative_l2_signal_difference"], rtol=1e-10)
                    or not np.isclose(b, row["active_max_relative_signal_difference"], rtol=1e-10)
                    or row["active_pixel_count"]
                    != int(
                        np.count_nonzero(
                            np.maximum(cpu[index] - dark, 0.0)
                            > max(
                                ACTIVE_FLOOR_COUNTS,
                                ACTIVE_FLOOR_FRACTION * float(np.max(cpu[index] - dark)),
                            )
                        )
                    )
                    or (row["status"] == "within_tolerance")
                    != (a <= RELATIVE_L2_TOLERANCE and b <= ACTIVE_MAX_RELATIVE_TOLERANCE)
                ):
                    raise ValueError("M1 backend metrics disagree with arrays")
            elif row["status"] in {"source_unavailable", "backend_unsupported", "numerical_failed"}:
                if not np.isnan(fast[index]).all() or any(
                    row[key] is not None
                    for key in (
                        "relative_l2_signal_difference",
                        "active_max_relative_signal_difference",
                        "active_pixel_count",
                    )
                ):
                    raise ValueError("M1 backend failed row must remain NaN")
            else:
                raise ValueError("M1 backend status is invalid")
    return ValidatedM1JointBackendAudit(
        len(rows),
        sum(row["status"] == "within_tolerance" for row in rows),
        file_sha256(manifest_path),
    )
