"""Compare full-CPU joint M1 perturbations with fixed-mask local predictions."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic import file_sha256
from arspectwin.identifiability.m1_local_shape_steps import validate_m1_local_shape_steps
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.simulate.m1_scenario_noise_exposure import _profile_brightness_distance
from arspectwin.simulate.m1_scenario_sweep import (
    M1ScenarioSpec,
    validate_m1_scenario_sweep_artifact,
)

FloatArray = NDArray[np.float64]
Status = Literal[
    "compared",
    "source_unavailable",
    "local_marginal_unavailable",
    "saturated_on_local_mask",
    "no_usable_pixels",
    "profile_failed",
    "numerical_failed",
    "zero_actual_residual",
]


@dataclass(frozen=True)
class M1JointShapeRow:
    scenario_id: str
    step_fraction: float
    temperature_sign: int
    width_sign: int
    status: Status
    brightness_saturation_limited: bool | None
    actual_norm: float | None
    linear_error_norm: float | None
    additive_error_norm: float | None
    linear_error_fraction: float | None
    interaction_error_fraction: float | None


@dataclass(frozen=True)
class M1JointShapeLinearity:
    input_files: tuple[tuple[str, Path, str], ...]
    exposure_s: float
    pixel_centers_m: FloatArray
    common_mask: NDArray[np.bool_]
    actual_residual: FloatArray
    linear_prediction: FloatArray
    additive_prediction: FloatArray
    rows: tuple[M1JointShapeRow, ...]

    @property
    def common_usable_pixel_count(self) -> int:
        return int(np.count_nonzero(self.common_mask))


@dataclass(frozen=True)
class WrittenM1JointShapeLinearity:
    directory: Path
    arrays_path: Path
    figure_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1JointShapeLinearity:
    row_count: int
    compared_count: int
    manifest_file_sha256: str


def _relative_residual_error(actual: FloatArray, predicted: FloatArray) -> float | None:
    a = np.asarray(actual, dtype=np.float64)
    p = np.asarray(predicted, dtype=np.float64)
    if (
        a.ndim != 1
        or a.shape != p.shape
        or not np.all(np.isfinite(a))
        or not np.all(np.isfinite(p))
    ):
        raise ValueError("residual vectors must be finite equal-length vectors")
    norm = float(np.linalg.norm(a))
    return float(np.linalg.norm(a - p) / norm) if norm > 1e-8 else None


def _source_map(manifest: dict[str, Any]) -> dict[str, str]:
    return {item["label"]: item["sha256"] for item in manifest["input_files"]}


def _joint_design(
    specifications: tuple[M1ScenarioSpec, ...],
    fractions: tuple[float, float],
    reference: M1ScenarioSpec,
) -> tuple[tuple[int, float, int, int], ...]:
    if len(specifications) != 9 or specifications[0].model_dump(
        exclude={"scenario_id"}
    ) != reference.model_dump(exclude={"scenario_id"}):
        raise ValueError("joint sweep needs the matching baseline and eight corner variants")
    found: dict[tuple[float, int, int], int] = {}
    for index, spec in enumerate(specifications[1:], start=1):
        if (
            spec.total_upper_column_density_m2 != reference.total_upper_column_density_m2
            or spec.intrinsic_lorentz_hwhm_m != reference.intrinsic_lorentz_hwhm_m
        ):
            raise ValueError("joint variant changed a non-target parameter")
        dt = spec.excitation_temperature_eV / reference.excitation_temperature_eV - 1.0
        dw = spec.intrinsic_gaussian_sigma_m / reference.intrinsic_gaussian_sigma_m - 1.0
        fraction = round(abs(dt), 12)
        if (
            fraction not in fractions
            or not np.isclose(abs(dw), fraction, rtol=1e-10, atol=1e-12)
            or not np.isclose(abs(dt), fraction, rtol=1e-10, atol=1e-12)
        ):
            raise ValueError("joint corner steps do not match local derivative steps")
        key = (fraction, 1 if dt > 0 else -1, 1 if dw > 0 else -1)
        if key in found:
            raise ValueError("duplicate joint corner")
        found[key] = index
    expected = {(f, st, sw) for f in fractions for st in (-1, 1) for sw in (-1, 1)}
    if set(found) != expected:
        raise ValueError("joint corner grid is incomplete")
    return tuple((found[key], *key) for key in sorted(expected))


def build_m1_joint_shape_linearity(
    local_directory: str | Path,
    joint_directory: str | Path,
    instrument_config_path: str | Path,
) -> M1JointShapeLinearity:
    """Use the previous fixed count metric and mask for two joint-error decompositions."""
    local_root = Path(local_directory).resolve()
    joint_root = Path(joint_directory).resolve()
    local_valid = validate_m1_local_shape_steps(local_root)
    joint_valid = validate_m1_scenario_sweep_artifact(joint_root)
    local_manifest_path = local_root / "m1-local-shape-steps.manifest.json"
    local_arrays_path = local_root / "m1-local-shape-steps.npz"
    joint_manifest_path = joint_root / "m1-scenarios.manifest.json"
    joint_arrays_path = joint_root / "m1-scenarios.npz"
    local_manifest = json.loads(local_manifest_path.read_text(encoding="utf-8"))
    joint_manifest = json.loads(joint_manifest_path.read_text(encoding="utf-8"))
    source_files = {item["label"]: item for item in local_manifest["input_files"]}
    marginal_manifest_path = Path(source_files["scenario_manifest"]["path"])
    marginal_arrays_path = Path(source_files["scenario_arrays"]["path"])
    for label, path in (
        ("scenario_manifest", marginal_manifest_path),
        ("scenario_arrays", marginal_arrays_path),
    ):
        if file_sha256(path) != source_files[label]["sha256"]:
            raise ValueError(f"local marginal source changed: {label}")
    marginal_valid = validate_m1_scenario_sweep_artifact(marginal_manifest_path.parent)
    marginal_manifest = json.loads(marginal_manifest_path.read_text(encoding="utf-8"))
    instrument = load_general_spectrometer_config(instrument_config_path)
    if (
        instrument.file_hash != source_files["instrument_config"]["sha256"]
        or _source_map(joint_manifest) != _source_map(marginal_manifest)
        or joint_manifest["preview_id"] != marginal_manifest["preview_id"]
        or joint_manifest["transition_ids"] != marginal_manifest["transition_ids"]
    ):
        raise ValueError("joint and marginal sweeps have different physical input identities")
    if (
        not instrument.config.simulation_assumption_only
        or instrument.model.nonlinearity_curvature != 0.0
    ):
        raise ValueError("joint analysis needs a simulation-only linear-count instrument")
    local_rows = local_manifest["rows"]
    fractions = tuple(round(row["step_fraction"], 12) for row in local_rows)
    marginal_specs = tuple(
        M1ScenarioSpec.model_validate(x) for x in marginal_manifest["config"]["scenarios"]
    )
    joint_specs = tuple(
        M1ScenarioSpec.model_validate(x) for x in joint_manifest["config"]["scenarios"]
    )
    corners = _joint_design(joint_specs, fractions, marginal_specs[0])
    marginal_ids = {spec.scenario_id: i for i, spec in enumerate(marginal_specs)}
    marginal_status = {
        row["scenario_id"]: row["status"] for row in marginal_manifest["scenario_rows"]
    }
    joint_status = {row["scenario_id"]: row["status"] for row in joint_manifest["scenario_rows"]}
    with np.load(local_arrays_path, allow_pickle=False) as saved:
        pixel = np.asarray(saved["pixel_centers_m"], dtype=np.float64)
        mask = np.asarray(saved["common_mask"], dtype=np.bool_)
        jacobian = np.asarray(saved["jacobian"], dtype=np.float64)
    with np.load(marginal_arrays_path, allow_pickle=False) as saved:
        marginal_pixel = np.asarray(saved["pixel_centers_m"], dtype=np.float64)
        marginal_counts = np.asarray(saved["expected_linear_counts"], dtype=np.float64)
    with np.load(joint_arrays_path, allow_pickle=False) as saved:
        joint_pixel = np.asarray(saved["pixel_centers_m"], dtype=np.float64)
        joint_counts = np.asarray(saved["expected_linear_counts"], dtype=np.float64)
    if (
        not np.array_equal(pixel, marginal_pixel)
        or not np.array_equal(pixel, joint_pixel)
        or not np.array_equal(pixel, instrument.model.pixel_centers_m)
    ):
        raise ValueError("joint and local pixel grids differ")
    model = instrument.model
    exposure_s = float(local_manifest["exposure_s"])
    scale = exposure_s / model.exposure_s
    baseline_local = marginal_counts[0] * scale
    baseline_joint = joint_counts[0] * scale
    if (
        marginal_status[marginal_specs[0].scenario_id] == "success"
        and joint_status[joint_specs[0].scenario_id] == "success"
        and not np.allclose(baseline_local, baseline_joint, rtol=1e-12, atol=1e-10)
    ):
        raise ValueError("joint and local baseline forward counts differ")
    n = len(corners)
    actual = np.full((n, pixel.size), np.nan)
    linear = np.full_like(actual, np.nan)
    additive = np.full_like(actual, np.nan)
    rows: list[M1JointShapeRow] = []
    variance = (
        2.0 * detector_count_standard_deviation_counts(baseline_local, model) ** 2
        if marginal_status[marginal_specs[0].scenario_id] == "success"
        else None
    )
    dark = model.dark_rate_counts_s * exposure_s
    ref_signal = np.maximum(baseline_local - dark, 0.0)
    headroom = np.full(int(np.count_nonzero(mask)), model.full_well_counts - dark)

    def profile(counts: FloatArray) -> tuple[FloatArray, bool]:
        assert variance is not None
        signal = np.maximum(counts * scale - dark, 0.0)
        factor, _, limited = _profile_brightness_distance(
            ref_signal[mask], signal[mask], variance[mask], headroom
        )
        residual = (signal[mask] - factor * ref_signal[mask]) / np.sqrt(variance[mask])
        if not np.all(np.isfinite(residual)):
            raise ValueError("nonfinite profiled residual")
        return np.asarray(residual, dtype=np.float64), limited

    for row_index, (scenario_index, fraction, st, sw) in enumerate(corners):
        scenario_id = joint_specs[scenario_index].scenario_id
        local_row = local_rows[fractions.index(fraction)]
        status: Status = "compared"
        limited: bool | None = None
        actual_norm = linear_norm = additive_norm = linear_frac = interaction_frac = None
        if (
            marginal_status[marginal_specs[0].scenario_id] != "success"
            or joint_status[joint_specs[0].scenario_id] != "success"
            or joint_status[scenario_id] != "success"
        ):
            status = "source_unavailable"
        elif local_row["status"] != "computed" or local_rows[0]["status"] != "computed":
            status = "local_marginal_unavailable"
        elif not np.any(mask):
            status = "no_usable_pixels"
        elif np.any(joint_counts[scenario_index, mask] * scale >= model.full_well_counts):
            status = "saturated_on_local_mask"
        else:
            marginal_t = local_row["temperature_plus_id" if st > 0 else "temperature_minus_id"]
            marginal_w = local_row["width_plus_id" if sw > 0 else "width_minus_id"]
            if marginal_status[marginal_t] != "success" or marginal_status[marginal_w] != "success":
                status = "local_marginal_unavailable"
            else:
                try:
                    u_actual, limited = profile(joint_counts[scenario_index])
                    u_t, _ = profile(marginal_counts[marginal_ids[marginal_t]])
                    u_w, _ = profile(marginal_counts[marginal_ids[marginal_w]])
                    u_linear = fraction * (st * jacobian[0, mask, 0] + sw * jacobian[0, mask, 1])
                    u_additive = u_t + u_w
                    if not np.all(np.isfinite(u_linear)):
                        status = "numerical_failed"
                    else:
                        actual[row_index, mask] = u_actual
                        linear[row_index, mask] = u_linear
                        additive[row_index, mask] = u_additive
                        actual_norm = float(np.linalg.norm(u_actual))
                        linear_norm = float(np.linalg.norm(u_actual - u_linear))
                        additive_norm = float(np.linalg.norm(u_actual - u_additive))
                        linear_frac = _relative_residual_error(u_actual, u_linear)
                        interaction_frac = _relative_residual_error(u_actual, u_additive)
                        if linear_frac is None:
                            status = "zero_actual_residual"
                except ValueError:
                    status = "profile_failed"
        rows.append(
            M1JointShapeRow(
                scenario_id,
                fraction,
                st,
                sw,
                status,
                limited,
                actual_norm,
                linear_norm,
                additive_norm,
                linear_frac,
                interaction_frac,
            )
        )
    inputs = (
        ("local_manifest", local_manifest_path, local_valid.manifest_file_sha256),
        ("local_arrays", local_arrays_path, file_sha256(local_arrays_path)),
        ("marginal_manifest", marginal_manifest_path, marginal_valid.manifest_file_sha256),
        ("marginal_arrays", marginal_arrays_path, file_sha256(marginal_arrays_path)),
        ("joint_manifest", joint_manifest_path, joint_valid.manifest_file_sha256),
        ("joint_arrays", joint_arrays_path, file_sha256(joint_arrays_path)),
        ("instrument_config", instrument.path, instrument.file_hash),
    )
    return M1JointShapeLinearity(
        inputs, exposure_s, pixel, mask, actual, linear, additive, tuple(rows)
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _render(result: M1JointShapeLinearity, path: Path) -> None:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.ticker import PercentFormatter

    figure = Figure(figsize=(11, 4.5), layout="constrained")
    FigureCanvasAgg(figure)
    axes = figure.subplots(1, 2)
    fractions = sorted({row.step_fraction for row in result.rows})
    signs = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
    metrics = ("linear_error_fraction", "interaction_error_fraction")
    labels = ("Local Jacobian error / actual", "Finite-additive interaction / actual")
    for axis, metric, title in zip(axes, metrics, labels, strict=True):
        values = np.full((2, 4), np.nan)
        for row in result.rows:
            value = getattr(row, metric)
            if value is not None:
                values[
                    fractions.index(row.step_fraction),
                    signs.index((row.temperature_sign, row.width_sign)),
                ] = value
        image = axis.imshow(values, vmin=0.0, cmap="viridis", aspect="auto")
        for i in range(2):
            for j in range(4):
                if np.isfinite(values[i, j]):
                    axis.text(
                        j,
                        i,
                        f"{values[i, j]:.2%}" if metric == "interaction_error_fraction"
                        else f"{values[i, j]:.1%}",
                        ha="center",
                        va="center",
                        color="white" if values[i, j] > np.nanmax(values) / 2 else "black",
                        fontsize=8,
                    )
        axis.set_xticks(range(4), ["−/−", "−/+", "+/−", "+/+"])
        axis.set_yticks(range(2), [f"±{x:.0%}" for x in fractions])
        axis.set_xlabel("Temperature sign / width sign")
        axis.set_ylabel("Joint fractional step")
        axis.set_title(title)
        figure.colorbar(
            image, ax=axis, fraction=0.046,
            format=PercentFormatter(
                xmax=1, decimals=2 if metric == "interaction_error_fraction" else 1
            ),
        )
    figure.suptitle("M1 joint full-forward check — simulation assumptions only")
    figure.savefig(path, dpi=170)


def write_m1_joint_shape_linearity(
    result: M1JointShapeLinearity, directory: str | Path
) -> WrittenM1JointShapeLinearity:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"joint input changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite M1 joint analysis: {root}")
    root.mkdir(parents=True, exist_ok=False)
    arrays_path = root / "m1-joint-shape.npz"
    figure_path = root / "m1-joint-shape.png"
    manifest_path = root / "m1-joint-shape.manifest.json"
    np.savez_compressed(
        arrays_path,
        pixel_centers_m=result.pixel_centers_m,
        common_mask=result.common_mask,
        actual_residual=result.actual_residual,
        linear_prediction=result.linear_prediction,
        additive_prediction=result.additive_prediction,
    )
    _render(result, figure_path)
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": "fixed_mask_profiled_joint_vs_fine_jacobian_and_finite_additive",
        "variance_formula": "2 * var_reference",
        "exposure_s": result.exposure_s,
        "common_usable_pixel_count": result.common_usable_pixel_count,
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in result.input_files
        ],
        "rows": [asdict(row) for row in result.rows],
        "arrays_file_sha256": file_sha256(arrays_path),
        "figure_file_sha256": file_sha256(figure_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return WrittenM1JointShapeLinearity(root, arrays_path, figure_path, manifest_path)


def validate_m1_joint_shape_linearity(directory: str | Path) -> ValidatedM1JointShapeLinearity:
    root = Path(directory).resolve()
    manifest_path = root / "m1-joint-shape.manifest.json"
    arrays_path = root / "m1-joint-shape.npz"
    figure_path = root / "m1-joint-shape.png"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
        or payload.get("validation_status") != "simulation_assumptions_only"
    ):
        raise ValueError("M1 joint manifest identity is invalid")
    if file_sha256(arrays_path) != payload.get("arrays_file_sha256"):
        raise ValueError("M1 joint arrays hash mismatch")
    if file_sha256(figure_path) != payload.get("figure_file_sha256"):
        raise ValueError("M1 joint figure hash mismatch")
    rows = payload["rows"]
    if not isinstance(rows, list) or len(rows) != 8:
        raise ValueError("M1 joint row count is invalid")
    with np.load(arrays_path, allow_pickle=False) as arrays:
        if set(arrays.files) != {
            "pixel_centers_m",
            "common_mask",
            "actual_residual",
            "linear_prediction",
            "additive_prediction",
        }:
            raise ValueError("M1 joint array fields are invalid")
        pixel, mask = arrays["pixel_centers_m"], arrays["common_mask"]
        if (
            pixel.ndim != 1
            or mask.shape != pixel.shape
            or mask.dtype != np.dtype("bool")
            or int(np.count_nonzero(mask)) != payload["common_usable_pixel_count"]
        ):
            raise ValueError("M1 joint pixel mask is invalid")
        actual, linear, additive = (
            arrays[key] for key in ("actual_residual", "linear_prediction", "additive_prediction")
        )
        if any(array.shape != (8, pixel.size) for array in (actual, linear, additive)):
            raise ValueError("M1 joint residual shapes are invalid")
        for index, row in enumerate(rows):
            if row["status"] in {"compared", "zero_actual_residual"}:
                if any(
                    not np.all(np.isfinite(array[index, mask]))
                    or not np.isnan(array[index, ~mask]).all()
                    for array in (actual, linear, additive)
                ):
                    raise ValueError("M1 joint computed residual is invalid")
                norm = float(np.linalg.norm(actual[index, mask]))
                linear_error = float(np.linalg.norm(actual[index, mask] - linear[index, mask]))
                additive_error = float(np.linalg.norm(actual[index, mask] - additive[index, mask]))
                for key, value in (
                    ("actual_norm", norm),
                    ("linear_error_norm", linear_error),
                    ("additive_error_norm", additive_error),
                ):
                    if not np.isclose(row[key], value, rtol=1e-10, atol=1e-10):
                        raise ValueError("M1 joint residual metric disagrees with arrays")
                expected_linear = _relative_residual_error(actual[index, mask], linear[index, mask])
                expected_additive = _relative_residual_error(
                    actual[index, mask], additive[index, mask]
                )
                for key, expected in (
                    ("linear_error_fraction", expected_linear),
                    ("interaction_error_fraction", expected_additive),
                ):
                    if (expected is None) != (row[key] is None) or (
                        expected is not None
                        and not np.isclose(row[key], expected, rtol=1e-10, atol=1e-10)
                    ):
                        raise ValueError("M1 joint residual fraction disagrees with arrays")
            elif any(not np.isnan(array[index]).all() for array in (actual, linear, additive)):
                raise ValueError("failed M1 joint row must remain unavailable")
    return ValidatedM1JointShapeLinearity(
        len(rows), sum(row["status"] == "compared" for row in rows), file_sha256(manifest_path)
    )
