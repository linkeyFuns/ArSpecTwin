"""Finite-amplitude M1 recovery with independently signed response/background shapes."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import ArrayLike, NDArray
from pydantic import Field, model_validator

from arspectwin.atomic import (
    file_sha256,
    load_atomic_snapshot,
    load_line_selection,
    match_line_selection,
)
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.infer.m1_joint_backend_audit import (
    ACTIVE_MAX_RELATIVE_TOLERANCE,
    RELATIVE_L2_TOLERANCE,
    _signal_agreement,
)
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.infer.m1_source_background_noise import sample_m1_detector_counts
from arspectwin.infer.m1_systematic_mismatch import _load_source
from arspectwin.infer.multistart import fit_wls_multistart
from arspectwin.infer.response_prior import ResponseTiltGaussianPrior
from arspectwin.instrument import simulate_general_spectrometer
from arspectwin.instrument.affine_response_lines import AffineResponseGaussianLineOperator
from arspectwin.instrument.bilinear_continuum import (
    CPU_CONTINUUM_RELATIVE_TOLERANCE,
    BilinearContinuumBasis,
    build_bilinear_continuum_basis,
)
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_source_continuum import _source_continuum_shape
from arspectwin.simulate.preview import load_m1_simulation_preview_config
from arspectwin.spectra import atomic_m1_line_radiance, atomic_m1_spectrum

FloatArray = NDArray[np.float64]
Forward = Callable[[FloatArray], FloatArray]
MANIFEST_NAME = "m1-joint-response-background.manifest.json"
ARRAYS_NAME = "m1-joint-response-background.npz"
ZH_NAME = "m1-joint-response-background.zh.md"
EN_NAME = "m1-joint-response-background.en.md"
METHOD = "six_parameter_signed_shapes_cpu_truth_bilinear_continuum_fixed_shape_ablation"
PARAMETER_ORDER = (
    "excitation_temperature_eV",
    "total_upper_column_density_m2",
    "intrinsic_gaussian_sigma_m",
    "source_background_amplitude_W_m2_sr_m",
    "response_tilt_fraction",
    "background_slope_fraction",
)
ARMS: tuple[Literal["joint_shapes", "fixed_shapes"], ...] = ("joint_shapes", "fixed_shapes")


def encode_joint_parameters(physical: ArrayLike) -> FloatArray:
    values = np.asarray(physical, dtype=np.float64)
    if values.shape != (6,) or not np.all(np.isfinite(values)) or np.any(values[:4] <= 0.0):
        raise ValueError("six physical parameters require four positive and two signed values")
    return np.concatenate((np.log(values[:4]), values[4:]))


def decode_joint_parameters(encoded: ArrayLike) -> FloatArray:
    values = np.asarray(encoded, dtype=np.float64)
    if values.shape != (6,) or not np.all(np.isfinite(values)):
        raise ValueError("joint encoded parameter dimension must be six")
    return np.concatenate((np.exp(values[:4]), values[4:]))


def fit_joint_shape_observation(
    observed_counts: ArrayLike,
    standard_deviation_counts: ArrayLike,
    forward: Forward,
    lower_physical: ArrayLike,
    upper_physical: ArrayLike,
    initial_physical: ArrayLike,
    *,
    arm: Literal["joint_shapes", "fixed_shapes"],
    fixed_shapes: tuple[float, float],
    full_well_counts: float,
    relative_solution_tolerance: float = 0.1,
    response_prior: ResponseTiltGaussianPrior | None = None,
) -> dict[str, Any]:
    """WLS with log positive quantities and linear signed shape fractions.

    Optimizer convergence, boundaries and inter-start disagreement are separate
    diagnostics, not an accuracy claim. All failed optimizer attempts are retained.
    """
    if arm not in ARMS:
        raise ValueError("unknown joint shape ablation arm")
    if response_prior is not None and arm != "joint_shapes":
        raise ValueError("response prior requires the joint_shapes arm")
    lower, upper = encode_joint_parameters(lower_physical), encode_joint_parameters(upper_physical)
    if np.any(lower >= upper):
        raise ValueError("joint parameter bounds must be ordered")
    fixed = np.asarray(fixed_shapes, dtype=np.float64)
    if (
        fixed.shape != (2,)
        or not np.all(np.isfinite(fixed))
        or np.any(fixed < lower[4:])
        or np.any(fixed > upper[4:])
    ):
        raise ValueError("fixed shape fractions must be inside bounds")
    if not np.isfinite(full_well_counts) or full_well_counts <= 0.0:
        raise ValueError("full well counts must be positive and finite")
    row: dict[str, Any] = {
        "arm": arm,
        "status": "sample_failed",
        "estimated_physical": None,
        "data_chi_square": None,
        "successful_attempts": 0,
        "best_attempt_index": None,
        "best_on_boundary": None,
        "inconsistent_solutions": None,
        "maximum_scaled_solution_separation": None,
        "error_type": None,
        "error_message": None,
    }
    if response_prior is not None:
        row.update(
            prior_chi_square=None,
            objective_chi_square=None,
            objective_kind="data_plus_response_prior_chi_square",
        )
    observed = np.asarray(observed_counts, dtype=np.float64)
    sigma = np.asarray(standard_deviation_counts, dtype=np.float64)
    if (
        observed.ndim != 1
        or sigma.shape != observed.shape
        or observed.size <= 6
        or not np.all(np.isfinite(observed))
        or np.any(observed < 0.0)
        or not np.all(np.isfinite(sigma))
        or np.any(sigma <= 0.0)
    ):
        row["error_message"] = "nonfinite, negative, insufficient or unaligned sample/weights"
        return {"row": row, "attempts": []}
    if np.any(observed >= full_well_counts):
        row["status"] = "saturated_fit_pixel"
        return {"row": row, "attempts": []}
    initial = np.asarray(initial_physical, dtype=np.float64)
    if initial.ndim != 2 or initial.shape[0] == 0 or initial.shape[1] != 6:
        raise ValueError("joint starts require a nonempty six-column array")
    starts = np.stack([encode_joint_parameters(point) for point in initial])
    dimension = 6 if arm == "joint_shapes" else 4

    def expanded(parameters: FloatArray) -> FloatArray:
        return parameters if dimension == 6 else np.concatenate((parameters, fixed))

    def objective_forward(parameters: FloatArray) -> FloatArray:
        values = expanded(parameters)
        predicted = forward(values)
        if response_prior is None:
            return predicted
        return np.concatenate((predicted, [values[4]]))

    fit_observed = (
        observed if response_prior is None else np.r_[observed, response_prior.mean_fraction]
    )
    fit_sigma = (
        sigma
        if response_prior is None
        else np.r_[sigma, response_prior.standard_deviation_fraction]
    )
    fit = fit_wls_multistart(
        fit_observed,
        fit_sigma,
        objective_forward,
        initial_points=starts[:, :dimension],
        parameter_scales=np.concatenate((np.ones(4), upper[4:] - lower[4:]))[:dimension],
        bounds=(lower[:dimension], upper[:dimension]),
        relative_solution_tolerance=relative_solution_tolerance,
    )
    attempts = [
        {
            "attempt_index": item.attempt_index,
            "status": item.status.value,
            "initial_encoded_parameters": item.initial_parameters.tolist(),
            "encoded_parameters": None if item.parameters is None else item.parameters.tolist(),
            "data_chi_square": item.objective,
            "evaluations": item.evaluations,
            "active_bounds": None if item.active_bounds is None else item.active_bounds.tolist(),
            "message": item.message,
            "error_type": item.error_type,
            "error_message": item.error_message,
        }
        for item in fit.attempts
    ]
    if response_prior is not None:
        for attempt, item in zip(attempts, fit.attempts, strict=True):
            attempt.update(
                prior_chi_square=None, objective_chi_square=item.objective, data_chi_square=None
            )
            if item.parameters is not None:
                values = expanded(item.parameters)
                residual = (forward(values) - observed) / sigma
                attempt["data_chi_square"] = float(residual @ residual)
                attempt["prior_chi_square"] = response_prior.chi_square(float(values[4]))
    row.update(
        status="fit_failed",
        successful_attempts=fit.successful_attempts,
        best_attempt_index=fit.best_attempt_index,
        best_on_boundary=fit.best_solution_on_boundary,
        inconsistent_solutions=fit.inconsistent_solutions,
        maximum_scaled_solution_separation=fit.maximum_scaled_solution_separation,
    )
    if fit.best_parameters is not None:
        row.update(
            status=(
                "boundary_limited"
                if fit.best_solution_on_boundary
                else "inconsistent_solutions"
                if fit.inconsistent_solutions
                else "converged"
            ),
            estimated_physical=decode_joint_parameters(expanded(fit.best_parameters)).tolist(),
            data_chi_square=fit.best_objective,
        )
        if response_prior is not None:
            values = expanded(fit.best_parameters)
            residual = (forward(values) - observed) / sigma
            row.update(
                data_chi_square=float(residual @ residual),
                prior_chi_square=response_prior.chi_square(float(values[4])),
                objective_chi_square=fit.best_objective,
            )
    return {"row": row, "attempts": attempts}


class JointShapeCase(StrictModel):
    case_id: str = Field(min_length=1)
    response_tilt_fraction: float
    background_slope_fraction: float


class M1JointResponseBackgroundConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(min_length=1)
    exposure_directory: Path
    scenario_id: str = Field(min_length=1)
    response_bounds: tuple[float, float]
    background_bounds: tuple[float, float]
    fixed_shapes: tuple[float, float]
    initial_shape_points: tuple[tuple[float, float], ...] = Field(min_length=1)
    cases: tuple[JointShapeCase, ...] = Field(min_length=1)
    noisy_replicates: int = Field(ge=1, le=32)
    random_seed: int = Field(ge=0)
    relative_solution_tolerance: float = Field(gt=0.0)

    @model_validator(mode="after")
    def finite_domain(self) -> M1JointResponseBackgroundConfig:
        for bounds in (self.response_bounds, self.background_bounds):
            if not np.all(np.isfinite(bounds)) or not -1 < bounds[0] < bounds[1] < 1:
                raise ValueError("joint shape bounds must be inside (-1, 1)")
        values = [
            self.fixed_shapes,
            *self.initial_shape_points,
            *((c.response_tilt_fraction, c.background_slope_fraction) for c in self.cases),
        ]
        for r, b in values:
            if (
                not np.isfinite(r)
                or not np.isfinite(b)
                or not self.response_bounds[0] <= r <= self.response_bounds[1]
                or not self.background_bounds[0] <= b <= self.background_bounds[1]
            ):
                raise ValueError("joint shapes must lie inside configured bounds")
        if len({c.case_id for c in self.cases}) != len(self.cases):
            raise ValueError("joint case IDs must be unique")
        return self


def load_m1_joint_response_background_config(path: str | Path) -> M1JointResponseBackgroundConfig:
    return M1JointResponseBackgroundConfig.model_validate(
        yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    )


@dataclass(frozen=True)
class BuiltM1JointResponseBackground:
    payload: dict[str, Any]
    arrays: dict[str, Any]


def _make_forward(
    source: Any,
    basis: BilinearContinuumBasis,
    *,
    pixel_indices: NDArray[np.int64] | None = None,
) -> Forward:
    atomic = load_atomic_snapshot(source.inputs["atomic_snapshot"]["path"])
    selection = load_line_selection(source.inputs["line_selection"]["path"])
    transitions = match_line_selection(atomic.snapshot, selection)
    centers = [line.wavelength_nm * 1e-9 for line in transitions]
    # Line propagation is affine in r for every T,N,sigma. Blend endpoint operators.
    operators = [
        AffineResponseGaussianLineOperator.from_model(response_tilt_model(source.model, r), centers)
        for r in basis.response_bounds
    ]

    def forward(encoded: FloatArray) -> FloatArray:
        t, n, width, amplitude, r, b = decode_joint_parameters(encoded)
        unit = basis.unit_signal_counts(float(r), float(b))
        radiance = atomic_m1_line_radiance(
            atomic.snapshot,
            transitions,
            excitation_temperature_eV=float(t),
            total_upper_column_density_m2=float(n),
        ).integrated_line_radiance_W_m2_sr
        lo = operators[0].expected_linear_counts(
            radiance, float(width), pixel_indices=pixel_indices
        )
        hi = operators[1].expected_linear_counts(
            radiance, float(width), pixel_indices=pixel_indices
        )
        u = (r - basis.response_bounds[0]) / (basis.response_bounds[1] - basis.response_bounds[0])
        return np.asarray((1 - u) * lo + u * hi + amplitude * unit, dtype=np.float64)

    return forward


def build_m1_joint_response_background(config_path: str | Path) -> BuiltM1JointResponseBackground:
    """Generate CPU truths once; run paired four/six-parameter fits once."""
    config_file = Path(config_path).resolve()
    config = load_m1_joint_response_background_config(config_file)
    exposure_root = (config_file.parent / config.exposure_directory).resolve()
    exposure_path = exposure_root / "m1-width-background-exposures.manifest.json"
    exposure = json.loads(exposure_path.read_text(encoding="utf-8"))
    exposure_checksum = exposure.pop("content_sha256")
    if exposure_checksum != "sha256:" + hashlib.sha256(_canonical(exposure)).hexdigest():
        raise ValueError("joint source exposure manifest checksum differs")
    source_record = next(x for x in exposure["source_records"] if x["label"] == "nominal")
    source = _load_source(source_record["source_directory"])
    if (
        source.manifest_sha256 != source_record["manifest_sha256"]
        or source.arrays_sha256 != source_record["arrays_sha256"]
    ):
        raise ValueError("joint nominal source binding differs")
    scenario_index = [spec.scenario_id for spec in source.specs].index(config.scenario_id)
    spec = source.specs[scenario_index]
    if (
        spec.intrinsic_lorentz_hwhm_m != 0.0
        or source.manifest["rows"][scenario_index]["status"] != "compared"
    ):
        raise ValueError("joint study requires available Gaussian source")
    mask = source.masks[scenario_index].copy()
    if np.count_nonzero(mask) < source.config.minimum_fit_pixels:
        raise ValueError("joint study has insufficient fit pixels")
    preview = load_m1_simulation_preview_config(source.inputs["preview_config"]["path"]).config
    grids = [
        np.linspace(
            preview.source_wavelength_min_nm * 1e-9,
            preview.source_wavelength_max_nm * 1e-9,
            int(points),
        )
        for points in (
            source.manifest["source_grid_points_coarse"],
            source.manifest["source_grid_points_fine"],
        )
    ]
    basis = build_bilinear_continuum_basis(
        source.model,
        grids[1],
        config.response_bounds,
        config.background_bounds,
        max_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
    )
    forward = _make_forward(source, basis)
    truth_first = [
        float(spec.excitation_temperature_eV),
        float(spec.total_upper_column_density_m2),
        float(spec.intrinsic_gaussian_sigma_m),
        float(exposure["common_source_amplitude_W_m2_sr_m"]),
    ]
    amplitude = truth_first[3]
    dark = source.model.dark_rate_counts_s * source.model.exposure_s
    amplitude_scale = float(
        np.max(source.cpu[scenario_index] - dark) / source.unit[source.pixel.size // 2]
    )
    lower = [
        *source.config.lower_bounds,
        source.config.background_amplitude_lower_peak_fraction * amplitude_scale,
        config.response_bounds[0],
        config.background_bounds[0],
    ]
    upper = [
        *source.config.upper_bounds,
        source.config.background_amplitude_upper_peak_fraction * amplitude_scale,
        config.response_bounds[1],
        config.background_bounds[1],
    ]
    if len(config.initial_shape_points) != len(source.config.initial_points):
        raise ValueError("joint shape starts must match nominal physical starts")
    starts = [
        [*point, amplitude * multiplier, *shape]
        for point, multiplier, shape in zip(
            source.config.initial_points,
            source.config.initial_background_amplitude_multipliers,
            config.initial_shape_points,
            strict=True,
        )
    ]
    atomic = load_atomic_snapshot(source.inputs["atomic_snapshot"]["path"])
    transitions = match_line_selection(
        atomic.snapshot, load_line_selection(source.inputs["line_selection"]["path"])
    )
    densities = [
        atomic_m1_spectrum(
            atomic.snapshot,
            transitions,
            grid,
            excitation_temperature_eV=truth_first[0],
            total_upper_column_density_m2=truth_first[1],
            gaussian_sigma_m=truth_first[2],
            lorentz_hwhm_m=0.0,
            wavelength_medium=source.model.wavelength_medium,
        ).spectral_density_W_m2_sr_m
        for grid in grids
    ]
    sample_count = len(config.cases) * (1 + config.noisy_replicates)
    pixel_count = source.pixel.size
    arrays: dict[str, Any] = {
        "pixel_centers_m": source.pixel,
        "fit_mask": mask,
        "corner_unit_signal_counts": basis.corner_unit_signal_counts,
        "cpu_expected_counts": np.full((len(config.cases), pixel_count), np.nan),
        "coarse_expected_counts": np.full((len(config.cases), pixel_count), np.nan),
        "fast_truth_counts": np.full((len(config.cases), pixel_count), np.nan),
        "sampled_counts": np.full((sample_count, pixel_count), np.nan),
        "sigma_counts": np.full((sample_count, pixel_count), np.nan),
        "fitted_counts": np.full((sample_count, 2, pixel_count), np.nan),
    }
    case_records: list[dict[str, Any]] = []
    sample_records: list[dict[str, Any]] = []
    fit_rows: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    for ci, case in enumerate(config.cases):
        truth = [*truth_first, case.response_tilt_fraction, case.background_slope_fraction]
        record: dict[str, Any] = {
            "case_id": case.case_id,
            "truth_physical": truth,
            "status": "numerical_failed",
            "error_type": None,
            "error_message": None,
        }
        try:
            truth_model = response_tilt_model(source.model, case.response_tilt_fraction)
            for gi, grid in enumerate(grids):
                expected = simulate_general_spectrometer(
                    grid,
                    densities[gi]
                    + amplitude * _source_continuum_shape(grid, case.background_slope_fraction),
                    truth_model,
                    rng=None,
                    max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
                    wavelength_medium=truth_model.wavelength_medium,
                ).expected_linear_counts
                key = "coarse_expected_counts" if gi == 0 else "cpu_expected_counts"
                arrays[key][ci] = expected
            coarse, cpu = arrays["coarse_expected_counts"][ci], arrays["cpu_expected_counts"][ci]
            fast = forward(encode_joint_parameters(truth))
            arrays["fast_truth_counts"][ci] = fast
            l2, active = _signal_agreement(cpu - dark, fast - dark)
            grid_l2 = float(np.linalg.norm(coarse - cpu) / np.linalg.norm(cpu - dark))
            unit_cpu = (
                simulate_general_spectrometer(
                    grids[1],
                    _source_continuum_shape(grids[1], case.background_slope_fraction),
                    truth_model,
                    rng=None,
                    max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
                    wavelength_medium=truth_model.wavelength_medium,
                ).expected_linear_counts
                - dark
            )
            unit_fast = basis.unit_signal_counts(
                case.response_tilt_fraction, case.background_slope_fraction
            )
            unit_l2 = float(np.linalg.norm(unit_cpu - unit_fast) / np.linalg.norm(unit_cpu))
            passed = (
                l2 <= RELATIVE_L2_TOLERANCE
                and active <= ACTIVE_MAX_RELATIVE_TOLERANCE
                and grid_l2 <= RELATIVE_L2_TOLERANCE
                and unit_l2 <= CPU_CONTINUUM_RELATIVE_TOLERANCE
            )
            record.update(
                status="ready" if passed else "backend_qc_failed",
                fast_cpu_relative_l2=l2,
                fast_cpu_active_max_relative=active,
                coarse_fine_relative_l2=grid_l2,
                continuum_cpu_relative_l2=unit_l2,
            )
        except Exception as error:  # noqa: BLE001 - retain every declared case.
            record.update(error_type=type(error).__name__, error_message=str(error))
        case_records.append(record)
        for draw in range(1 + config.noisy_replicates):
            si = ci * (1 + config.noisy_replicates) + draw
            mode: Literal["off", "shot_read"] = "off" if draw == 0 else "shot_read"
            seed = [config.random_seed, ci, draw]
            sample: dict[str, Any] = {
                "sample_index": si,
                "case_id": case.case_id,
                "case_index": ci,
                "draw_index": draw,
                "noise_mode": mode,
                "seed_entropy": seed,
                "status": "source_failed",
                "error_type": None,
                "error_message": None,
            }
            if record["status"] == "ready":
                try:
                    counts = sample_m1_detector_counts(
                        arrays["cpu_expected_counts"][ci],
                        source.model,
                        mode,
                        np.random.default_rng(np.random.SeedSequence(seed)),
                    )
                    arrays["sampled_counts"][si] = counts
                    arrays["sigma_counts"][si] = detector_count_standard_deviation_counts(
                        counts, source.model
                    )
                    sample["status"] = "sampled"
                except Exception as error:  # noqa: BLE001 - preserve failed draws.
                    sample.update(
                        status="sample_failed",
                        error_type=type(error).__name__,
                        error_message=str(error),
                    )
            sample_records.append(sample)
            for ai, arm in enumerate(ARMS):
                result = fit_joint_shape_observation(
                    arrays["sampled_counts"][si, mask],
                    arrays["sigma_counts"][si, mask],
                    lambda encoded: forward(encoded)[mask],
                    lower,
                    upper,
                    starts,
                    arm=arm,
                    fixed_shapes=config.fixed_shapes,
                    full_well_counts=source.model.full_well_counts,
                    relative_solution_tolerance=config.relative_solution_tolerance,
                )
                row = result["row"]
                row.update(sample_index=si, case_id=case.case_id, noise_mode=mode)
                estimate = row["estimated_physical"]
                row["relative_error_first_four"] = None
                row["absolute_shape_error_fraction"] = None
                if estimate is not None:
                    arrays["fitted_counts"][si, ai] = forward(encode_joint_parameters(estimate))
                    row["relative_error_first_four"] = (
                        (np.asarray(estimate[:4]) - truth_first) / truth_first
                    ).tolist()
                    row["absolute_shape_error_fraction"] = (
                        np.abs(np.asarray(estimate[4:]) - truth[4:])
                    ).tolist()
                fit_rows.append(row)
                attempts.extend(
                    dict(item, sample_index=si, case_id=case.case_id, arm=arm)
                    for item in result["attempts"]
                )
    inputs = [
        dict(label="exposure_manifest", path=str(exposure_path), sha256=file_sha256(exposure_path)),
        dict(
            label="source_manifest", path=str(source.manifest_path), sha256=source.manifest_sha256
        ),
        dict(label="source_arrays", path=str(source.arrays_path), sha256=source.arrays_sha256),
    ]
    inputs.extend(
        dict(label=label, path=str(item["path"]), sha256=item["sha256"])
        for label, item in source.inputs.items()
    )
    payload = dict(
        schema_version="1.0.0",
        validation_status="simulation_assumptions_only",
        method=METHOD,
        config_path=str(config_file),
        config_sha256=file_sha256(config_file),
        config=config.model_dump(mode="json"),
        input_records=inputs,
        source_directory=str(source.directory),
        parameter_order=list(PARAMETER_ORDER),
        parameter_encoding="first_four_natural_log_last_two_linear_signed_fractions",
        lower_physical=lower,
        upper_physical=upper,
        initial_physical=starts,
        fit_pixel_count=int(np.count_nonzero(mask)),
        source_grid_points=[grid.size for grid in grids],
        cpu_relative_l2_tolerance=RELATIVE_L2_TOLERANCE,
        cpu_active_max_relative_tolerance=ACTIVE_MAX_RELATIVE_TOLERANCE,
        continuum_cpu_relative_tolerance=CPU_CONTINUUM_RELATIVE_TOLERANCE,
        uncertainty_method="observed_count_plugin_diagonal_shot_read_adc_WLS",
        case_records=case_records,
        sample_records=sample_records,
        fit_rows=fit_rows,
        fit_attempts=attempts,
    )
    return BuiltM1JointResponseBackground(payload, arrays)


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _markdown(payload: dict[str, Any], *, chinese: bool) -> str:
    lines = [
        "# M1 响应与背景六参数联合拟合"
        if chinese
        else "# Six-parameter M1 response/background recovery",
        "",
        "通用 CPU 正演生成真值；四角背景基底保留响应×背景交叉项。每条谱图分别进行六参数"
        "联合拟合和四参数固定谱形消融。无噪声对照不经过 ADC；含噪声谱包含散粒、读出和 ADC。"
        if chinese
        else "CPU truth generation; a four-corner continuum basis retains the response×background "
        "interaction. Each spectrum is fit with six free parameters and a four-parameter "
        "fixed-shape ablation. Noise-off means bypass ADC; noisy draws include shot/read/ADC.",
        "",
        "| Case | Noise | Arm | Status | T error | r estimate | b estimate | chi² |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in payload["fit_rows"]:
        est = row["estimated_physical"]
        error = row["relative_error_first_four"]
        values = (
            ("—", "—", "—", "—")
            if est is None
            else (
                f"{100 * error[0]:+.2f}%",
                f"{est[4]:+.4f}",
                f"{est[5]:+.4f}",
                f"{row['data_chi_square']:.4g}",
            )
        )
        lines.append(
            f"| {row['case_id']} | {row['noise_mode']} | {row['arm']} | "
            f"{row['status']} | {' | '.join(values)} |"
        )
    lines.extend(
        [
            "",
            "激发温度不是电子温度。converged 仅表示优化收敛；本小样本无总体精度、"
            "置信区间覆盖率或全局唯一性结论。shape 误差使用绝对分数差，零真值不作相对除法。"
            if chinese
            else "Excitation temperature is not electron temperature. Converged is an optimizer "
            "status, not accuracy. This small study establishes neither population accuracy, "
            "interval coverage nor global uniqueness. Shape errors use absolute fractions.",
            "",
            "## CPU agreement / CPU 对照",
            "",
        ]
    )
    for record in payload["case_records"]:
        lines.append(
            f"- `{record['case_id']}`: `{record['status']}`; "
            f"fast/CPU L2={record.get('fast_cpu_relative_l2')}; "
            f"coarse/fine L2={record.get('coarse_fine_relative_l2')}; "
            f"continuum L2={record.get('continuum_cpu_relative_l2')}"
        )
    lines.extend(
        [
            "",
            "## Reproducibility / 可复现性",
            "",
            f"- parameters: `{', '.join(PARAMETER_ORDER)}`",
            f"- fit pixels: {payload['fit_pixel_count']}; starts per arm: "
            f"{len(payload['initial_physical'])}; attempts retained: "
            f"{len(payload['fit_attempts'])}",
            "- Validator checks hashes, sample seeds, stored predictions and chi²; "
            "it does not rerun optimization or certify identifiability.",
        ]
    )
    return "\n".join(lines) + "\n"


def write_m1_joint_response_background(
    built: BuiltM1JointResponseBackground,
    output_directory: str | Path,
) -> Path:
    payload = dict(built.payload)
    _check_inputs(payload)
    root = Path(output_directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite joint artifact: {root}")
    root.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(root / ARRAYS_NAME, **built.arrays)
    (root / ZH_NAME).write_text(_markdown(payload, chinese=True), encoding="utf-8")
    (root / EN_NAME).write_text(_markdown(payload, chinese=False), encoding="utf-8")
    payload["output_hashes"] = {
        name: file_sha256(root / name) for name in (ARRAYS_NAME, ZH_NAME, EN_NAME)
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    (root / MANIFEST_NAME).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return root


def _check_inputs(payload: dict[str, Any]) -> None:
    if file_sha256(payload["config_path"]) != payload["config_sha256"] or any(
        file_sha256(x["path"]) != x["sha256"] for x in payload["input_records"]
    ):
        raise ValueError("joint artifact input hash differs")


def validate_m1_joint_response_background(directory: str | Path) -> None:
    """Check stored fit predictions/chi² and seeded samples without re-optimization."""
    root = Path(directory).resolve()
    payload = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256")
    if (
        checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
        or payload.get("schema_version") != "1.0.0"
        or payload["method"] != METHOD
        or payload["validation_status"] != "simulation_assumptions_only"
        or set(payload["output_hashes"]) != {ARRAYS_NAME, ZH_NAME, EN_NAME}
        or any(file_sha256(root / name) != sha for name, sha in payload["output_hashes"].items())
    ):
        raise ValueError("joint manifest/output hash differs")
    _check_inputs(payload)
    config = M1JointResponseBackgroundConfig.model_validate(payload["config"])
    if config != load_m1_joint_response_background_config(payload["config_path"]):
        raise ValueError("joint stored config differs")
    source = _load_source(payload["source_directory"])
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as arrays:
        basis = BilinearContinuumBasis(
            config.response_bounds, config.background_bounds, arrays["corner_unit_signal_counts"]
        )
        forward = _make_forward(source, basis)
        mask = arrays["fit_mask"]
        expected_samples = len(config.cases) * (1 + config.noisy_replicates)
        if (
            not np.array_equal(arrays["pixel_centers_m"], source.pixel)
            or not np.array_equal(
                mask,
                source.masks[[spec.scenario_id for spec in source.specs].index(config.scenario_id)],
            )
            or len(payload["sample_records"]) != expected_samples
            or len(payload["fit_rows"]) != 2 * expected_samples
            or [x["sample_index"] for x in payload["sample_records"]]
            != list(range(expected_samples))
            or [(x["sample_index"], x["arm"]) for x in payload["fit_rows"]]
            != [(si, arm) for si in range(expected_samples) for arm in ARMS]
            or [x["case_id"] for x in payload["case_records"]] != [x.case_id for x in config.cases]
            or payload["parameter_order"] != list(PARAMETER_ORDER)
            or payload["fit_pixel_count"] != int(np.count_nonzero(mask))
        ):
            raise ValueError("joint sample inventory or geometry differs")
        for sample in payload["sample_records"]:
            si, ci = sample["sample_index"], sample["case_index"]
            expected_ci, draw = divmod(si, 1 + config.noisy_replicates)
            if (
                ci != expected_ci
                or sample["draw_index"] != draw
                or sample["case_id"] != config.cases[ci].case_id
                or sample["noise_mode"] != ("off" if draw == 0 else "shot_read")
                or sample["seed_entropy"] != [config.random_seed, ci, draw]
            ):
                raise ValueError("joint sample topology or seed differs")
            if sample["status"] != "sampled":
                if sample["status"] not in {"source_failed", "sample_failed"} or not np.all(
                    np.isnan(arrays["sampled_counts"][si])
                ):
                    raise ValueError("failed joint sample has finite counts")
                continue
            counts = sample_m1_detector_counts(
                arrays["cpu_expected_counts"][ci],
                source.model,
                sample["noise_mode"],
                np.random.default_rng(np.random.SeedSequence(sample["seed_entropy"])),
            )
            sigma = detector_count_standard_deviation_counts(counts, source.model)
            if not np.array_equal(counts, arrays["sampled_counts"][si]) or not np.array_equal(
                sigma, arrays["sigma_counts"][si]
            ):
                raise ValueError("joint sample seed or weight replay differs")
        for row in payload["fit_rows"]:
            si, ai = row["sample_index"], ARMS.index(row["arm"])
            sample = payload["sample_records"][si]
            if row["case_id"] != sample["case_id"] or row["noise_mode"] != sample["noise_mode"]:
                raise ValueError("joint fit/sample binding differs")
            estimate = row["estimated_physical"]
            if estimate is None:
                if row["status"] not in {
                    "sample_failed",
                    "saturated_fit_pixel",
                    "fit_failed",
                } or not np.all(np.isnan(arrays["fitted_counts"][si, ai])):
                    raise ValueError("failed joint fit has finite prediction")
                continue
            if (
                row["status"] not in {"converged", "boundary_limited", "inconsistent_solutions"}
                or np.any(np.asarray(estimate) < np.asarray(payload["lower_physical"]))
                or np.any(np.asarray(estimate) > np.asarray(payload["upper_physical"]))
                or (row["arm"] == "fixed_shapes" and estimate[4:] != list(config.fixed_shapes))
            ):
                raise ValueError("joint fit status, bounds or fixed shapes differ")
            row_attempts = [
                x
                for x in payload["fit_attempts"]
                if x["sample_index"] == si and x["arm"] == row["arm"]
            ]
            successful = [x for x in row_attempts if x["status"] == "success"]
            if (
                len(row_attempts) != len(payload["initial_physical"])
                or len(successful) != row["successful_attempts"]
                or [x["attempt_index"] for x in row_attempts] != list(range(len(row_attempts)))
            ):
                raise ValueError("joint optimizer attempt inventory differs")
            best = min(successful, key=lambda x: x["data_chi_square"])
            best_encoded = best["encoded_parameters"]
            if row["arm"] == "fixed_shapes":
                best_encoded = [*best_encoded, *config.fixed_shapes]
            if (
                best["attempt_index"] != row["best_attempt_index"]
                or not np.allclose(
                    decode_joint_parameters(best_encoded), estimate, rtol=1e-12, atol=0.0
                )
                or bool(any(best["active_bounds"])) != row["best_on_boundary"]
            ):
                raise ValueError("joint best attempt differs")
            truth = np.asarray(payload["case_records"][sample["case_index"]]["truth_physical"])
            if not np.allclose(
                (np.asarray(estimate[:4]) - truth[:4]) / truth[:4],
                row["relative_error_first_four"],
                rtol=1e-10,
                atol=1e-12,
            ) or not np.allclose(
                np.abs(np.asarray(estimate[4:]) - truth[4:]),
                row["absolute_shape_error_fraction"],
                rtol=1e-10,
                atol=1e-12,
            ):
                raise ValueError("joint truth error replay differs")
            prediction = forward(encode_joint_parameters(estimate))
            residual = (arrays["sampled_counts"][si, mask] - prediction[mask]) / arrays[
                "sigma_counts"
            ][si, mask]
            if not np.allclose(
                prediction, arrays["fitted_counts"][si, ai], rtol=1e-12, atol=1e-9
            ) or not np.isclose(
                float(residual @ residual), row["data_chi_square"], rtol=1e-10, atol=1e-8
            ):
                raise ValueError("joint stored prediction or chi-square replay differs")
