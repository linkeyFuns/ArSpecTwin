"""Run-once line-only velocity/ILSF scan; never reuse changed-ILSF continuum caches."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.infer import m1_saved_mean_robustness as parent
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.infer.m1_width_law_recovery import source_and_law
from arspectwin.instrument import simulate_general_spectrometer
from arspectwin.instrument.line_tail_comparison import (
    SUBNORMAL_NEGATIVE_LIMIT_COUNTS,
    compare_line_signals,
)
from arspectwin.instrument.linewise_gaussian import LinewiseGaussianOperator
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_scenario_pipeline as pipeline
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.spectra.gaussian_width_law import WavelengthCoordinate
from arspectwin.spectra.lines import intrinsic_spectrum

INPUTS = "velocity-instrument.inputs.json"
STATE = "velocity-instrument.state.json"
RESULT = "velocity-instrument.manifest.json"
ARRAYS = "velocity-instrument.npz"
FACTOR = float(2 * np.sqrt(2 * np.log(2)))
COUNTERS = ("backend_builds", "analytic_predictions", "CPU_propagations")


class ScanConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    source_directory: Path
    source_inputs_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    source_state_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    ilsf_fwhm_nm: tuple[float, ...] = Field(min_length=2, max_length=4)
    log_steps: tuple[float, float]
    CPU_point_indices: tuple[int, ...] = Field(min_length=1, max_length=8)
    maximum_relative_column_change: float = Field(gt=0, lt=1)
    rank_relative_tolerance: float = Field(gt=0, lt=0.01)

    @model_validator(mode="after")
    def ordered(self) -> ScanConfig:
        f = np.asarray(self.ilsf_fwhm_nm)
        if not np.isfinite(f).all() or np.any(f <= 0) or np.any(np.diff(f) <= 0):
            raise ValueError("positive finite increasing instrument widths required")
        if not 0 < self.log_steps[1] < self.log_steps[0] < 0.01:
            raise ValueError("two decreasing positive log steps required")
        if (tuple(sorted(set(self.CPU_point_indices))) != self.CPU_point_indices
                or self.CPU_point_indices[0] < 0):
            raise ValueError("unique increasing CPU point indices required")
        return self


def preview(config: str | Path) -> dict[str, Any]:
    path = Path(config).absolute()
    no_links(path)
    cfg = ScanConfig.model_validate(yaml.safe_load(path.read_bytes()))
    raw = path.parent / cfg.source_directory
    no_links(raw)
    source = raw.resolve()
    if (pin(source / parent.INPUTS)["sha256"] != cfg.source_inputs_sha256
            or pin(source / parent.STATE)["sha256"] != cfg.source_state_sha256):
        raise ValueError("saved source identity mismatch")
    state = parent.inspect(source)
    if not state["status"].startswith("completed") or state["error"] is not None:
        raise ValueError("completed source cohort required")
    old = read_json(source / parent.INPUTS)
    points = [
        {k: p[k] for k in ("point_index", "parameters_velocity_SI", "exposure_s")}
        for p in old["points"]
    ]
    if not points or [p["point_index"] for p in points] != list(range(len(points))):
        raise ValueError("sequential source points required")
    if any(i not in range(len(points)) for i in cfg.CPU_point_indices):
        raise ValueError("CPU selection outside source points")
    bindings = merge_sources([
        *old["source_bindings"], pin(source / parent.INPUTS), pin(source / parent.STATE),
        pin(path), pin(Path(__file__)),
        pin(Path(__file__).resolve().parents[3] / "workflows/run_velocity_instrument_scan_v2.py"),
        pin(Path(__file__).with_name("m1_velocity_instrument_scan_report.py")),
        pin(Path(__file__).resolve().parents[1] / "instrument/line_tail_comparison.py"),
    ])
    parent.check_sources(bindings)
    count = len(points) * len(cfg.ilsf_fwhm_nm)
    return dict(
        schema_version="1.0.0", config=cfg.model_dump(mode="json"),
        context=old["context"], points=points, source_bindings=bindings,
        scope="line_only_affine_response_before_constant_Gaussian_ILSF_native_pixel_integrals",
        preparation_scientific_calls=0, preparation_array_decodes=0,
        budget=dict(backend_builds_upper_bound=1, analytic_predictions_upper_bound=count * 21,
                    CPU_propagations_upper_bound=len(cfg.CPU_point_indices)
                    * len(cfg.ilsf_fwhm_nm)),
        optimizer_calls=0, noise_draws=0, continuum_cache_reuse_for_changed_ILSF=False,
        local_weights="oracle_line_plus_dark_shot_read_ADC_no_source_continuum",
        confidence_interval_computed=False,
        analytic_negative_tail_limit_counts=SUBNORMAL_NEGATIVE_LIMIT_COUNTS,
        raw_signal_clipping=False,
    )


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state.update(output_hashes={p.name: pin(p)["sha256"] for p in sorted(root.iterdir())
                                if p.is_file() and p.name != STATE}, updated_utc=now())
    atomic_json(root / STATE, parent.seal(state))


def inspect(directory: str | Path) -> dict[str, Any]:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    spec, state = read_json(root / INPUTS), read_json(root / STATE)
    parent.check_seal(spec)
    parent.check_seal(state)
    inventory = {}
    for p in root.iterdir():
        no_links(p)
        if not p.is_file():
            raise ValueError("flat file inventory required")
        if p.name != STATE:
            inventory[p.name] = pin(p)["sha256"]
    if (state["directory"] != str(root) or spec["directory"] != str(root)
            or state["inputs_sha256"] != pin(root / INPUTS)["sha256"]
            or state["budget"] != spec["budget"] or state["output_hashes"] != inventory
            or state["status"] not in {"prepared", "running", "completed", "failed"}
            or any(type(state[k]) is not int or not 0 <= state[k]
                   <= spec["budget"][k + "_upper_bound"] for k in COUNTERS)):
        raise ValueError("scan input/state/inventory/budget mismatch")
    return state


def prepare(config: str | Path, directory: str | Path) -> Path:
    spec = preview(config)
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    safe_output(root, [Path(spec["context"]["task_directory"]),
                       Path(config).resolve().parent / spec["config"]["source_directory"]])
    root.mkdir(parents=True, exist_ok=False)
    spec.update(directory=str(root), created_utc=now())
    atomic_json(root / INPUTS, parent.seal(spec))
    checkpoint(root, dict(directory=str(root), status="prepared", error=None, duration_s=None,
                          inputs_sha256=pin(root / INPUTS)["sha256"], budget=spec["budget"],
                          **dict.fromkeys(COUNTERS, 0)))
    return root


def pair_diagnostics(jacobian: Any, nuisance: Any, tolerance: float) -> dict[str, Any]:
    """Project independent line amplitudes; report geometry, not covariance intervals."""
    j, a = np.asarray(jacobian, float), np.asarray(nuisance, float)
    if (j.ndim != 2 or j.shape[1] != 2 or a.ndim != 2 or a.shape[0] != j.shape[0]
            or j.shape[0] < 2 or not np.isfinite(j).all() or not np.isfinite(a).all()
            or not 0 < tolerance < 1):
        raise ValueError("finite aligned two-width Jacobian/nuisance matrix required")
    raw = np.linalg.norm(j, axis=0)
    an = np.linalg.norm(a, axis=0)
    rank = 0
    residual = j.copy()
    if np.any(an > 0):
        u, s, _ = np.linalg.svd(a[:, an > 0] / an[an > 0], full_matrices=False)
        rank = int(np.count_nonzero(s > s[0] * tolerance))
        residual -= u[:, :rank] @ (u[:, :rank].T @ j)
    norms = np.linalg.norm(residual, axis=0)
    resolved = bool(np.all(norms > np.maximum(raw, 1.0) * 1e-12))
    corr, ratio, width_rank = None, None, 0
    if resolved:
        normalized = residual / norms
        s = np.linalg.svd(normalized, compute_uv=False)
        corr = float(np.clip(normalized[:, 0] @ normalized[:, 1], -1, 1))
        ratio = float(s[-1] / s[0])
        width_rank = int(np.count_nonzero(s > s[0] * tolerance))
    return dict(nuisance_rank=rank, projected_width_rank=width_rank,
                projected_column_norms=norms.tolist(), raw_column_norms=raw.tolist(),
                retained_norm_fractions=np.divide(norms, raw, out=np.zeros(2),
                                                 where=raw > 0).tolist(),
                projected_column_correlation=corr, normalized_singular_ratio=ratio,
                status="computed" if resolved else "vanishing_width_column")


def isolated_density(offset_m: Any, sigma_m: float, ilsf_sigma_m: float,
                     radiance: float, response: float, slope: float) -> Any:
    """Exact affine-response Gaussian convolution density, per metre."""
    x = np.asarray(offset_m, float)
    if (not np.isfinite(x).all() or not all(np.isfinite(v) for v in
            (sigma_m, ilsf_sigma_m, radiance, response, slope))
            or sigma_m <= 0 or ilsf_sigma_m < 0 or radiance < 0 or response <= 0):
        raise ValueError("valid Gaussian density inputs required")
    combined = np.hypot(sigma_m, ilsf_sigma_m)
    return (radiance * (response + slope * sigma_m**2 / combined**2 * x)
            * np.exp(-0.5 * (x / combined)**2) / (np.sqrt(2 * np.pi) * combined))


def run(directory: str | Path) -> Path:
    root = Path(directory).resolve()
    state = inspect(root)
    if state["status"] != "prepared" or (root / "runner.claim.json").exists():
        raise ValueError("prepared scan runs once, never replay/resume")
    spec = read_json(root / INPUTS)
    parent.check_sources(spec["source_bindings"])
    atomic_json(root / "runner.claim.json", dict(started_utc=now()))
    cfg = ScanConfig.model_validate(spec["config"])
    started = perf_counter()
    rows: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    arrays: dict[str, Any] = {}
    try:
        state.update(status="running")
        checkpoint(root, state)
        state["backend_builds"] += 1
        backend, grid = pipeline.build_runtime(spec)
        base = backend.model
        centers = backend.line_centers_m
        if centers.size != 12:
            raise ValueError("declared prediction ceiling requires the pinned 12-line selection")
        coordinate: WavelengthCoordinate = (
            "vacuum" if base.wavelength_medium.value == "vacuum"
            else "air_constant_index_approximation")
        chosen = np.array([int(centers.argmin()), int(centers.argmax())])
        offsets = np.linspace(-0.6e-9, 0.6e-9, 2401)
        arrays.update(pixel_centers_m=base.pixel_centers_m, pixel_edges_m=base.pixel_edges_m,
                      line_centers_m=centers, profile_line_indices=chosen, profile_offset_m=offsets)
        count_list, jac_list, amp_list, intrinsic_list, convolved_list = [], [], [], [], []
        for point in spec["points"]:
            source, law = source_and_law(point["parameters_velocity_SI"],
                                         "constant_velocity", coordinate)
            radiance, widths = backend.line_radiances_W_m2_sr(source), backend.line_sigmas_m(law)
            exposure = point["exposure_s"]
            for fwhm in cfg.ilsf_fwhm_nm:
                ci = len(rows)
                model = response_tilt_model(replace(base, exposure_s=exposure,
                    ilsf_fwhm_m=np.full(base.ilsf_fwhm_m.shape, fwhm * 1e-9),
                    dark_rate_counts_s=0.0), source.response_tilt_fraction)

                def predict(vscale: float = 1.0, fscale: float = 1.0,
                            strengths: Any = radiance, fixed_model: Any = model,
                            fixed_widths: Any = widths) -> Any:
                    if state["analytic_predictions"] >= state["budget"][
                            "analytic_predictions_upper_bound"]:
                        raise ValueError("analytic prediction budget exhausted")
                    state["analytic_predictions"] += 1
                    changed = replace(fixed_model,
                                      ilsf_fwhm_m=fixed_model.ilsf_fwhm_m * fscale)
                    return LinewiseGaussianOperator.from_model(changed, centers
                        ).expected_linear_counts(strengths, fixed_widths * vscale)

                counts = predict()
                sigma = detector_count_standard_deviation_counts(
                    counts + base.dark_rate_counts_s * exposure, base)
                j_steps = []
                for h in cfg.log_steps:
                    j_steps.append(np.column_stack([
                        (predict(np.exp(h)) - predict(np.exp(-h))) / (2 * h) / sigma,
                        (predict(fscale=np.exp(h)) - predict(fscale=np.exp(-h))) / (2 * h)
                        / sigma]))
                j = j_steps[1]
                change = np.linalg.norm(j_steps[0] - j, axis=0) / np.maximum(
                    np.linalg.norm(j, axis=0), np.finfo(float).tiny)
                amplitudes = np.column_stack([predict(strengths=radiance *
                    (np.arange(centers.size) == k)) / sigma for k in range(centers.size)])
                mask = ((base.pixel_centers_m >= spec["context"]["fit_wavelength_bounds_m"][0])
                        & (base.pixel_centers_m < spec["context"]["fit_wavelength_bounds_m"][1]))
                if base.bad_pixel_indices:
                    mask[np.asarray(base.bad_pixel_indices)] = False
                op = LinewiseGaussianOperator.from_model(model, centers).affine
                area = float(radiance @ op.response_at_centers * exposure
                             * base.conversion_counts_m2_sr_per_joule)
                conservation = float(abs(counts.sum() - area) / area)
                row = dict(condition_index=ci, point_index=point["point_index"],
                    excitation_temperature_K=source.excitation_temperature_K,
                    velocity_sigma_m_s=law.velocity_sigma_m_s, ilsf_fwhm_nm=fwhm,
                    exposure_s=exposure, line_signal_sum_counts=float(counts.sum()),
                    response_weighted_area_relative_error=conservation,
                    step_relative_column_change=change.tolist(),
                    step_status="accepted" if np.all(change <=
                        cfg.maximum_relative_column_change) else "unstable",
                    saturated_line_only=bool(np.any(counts >= base.full_well_counts)),
                    CPU_status="not_independently_checked", CPU_relative_l2=None,
                    CPU_active_max_relative=None,
                    analytic_min_counts=float(counts.min()),
                    analytic_negative_pixel_count=int(np.count_nonzero(counts < 0)),
                    analytic_absolute_negative_sum_counts=float(-counts[counts < 0].sum()))
                rows.append(row)
                if point["point_index"] in cfg.CPU_point_indices:
                    state["CPU_propagations"] += 1
                    if state["CPU_propagations"] > state["budget"]["CPU_propagations_upper_bound"]:
                        raise ValueError("CPU propagation budget exhausted")
                    density = intrinsic_spectrum(grid, centers, radiance, widths,
                                                 np.zeros(centers.size))
                    cpu = simulate_general_spectrometer(
                        grid,
                        density,
                        model,
                        rng=None,
                        max_ilsf_truncated_mass_fraction=spec["context"][
                            "max_ilsf_truncated_mass_fraction"
                        ],
                        wavelength_medium=model.wavelength_medium,
                    ).expected_linear_counts
                    arrays[f"CPU_condition_{ci:03d}"] = cpu
                    l2, maximum = compare_line_signals(cpu, counts)
                    row.update(CPU_relative_l2=l2, CPU_active_max_relative=maximum,
                        CPU_status="within_tolerance" if l2 <= spec["context"][
                            "relative_l2_tolerance"] and maximum <= spec["context"][
                            "active_max_relative_tolerance"] else "outside_tolerance")
                for region, region_mask in (
                    ("full_650_950", mask),
                    ("blue_650_780", mask & (base.pixel_centers_m < 780e-9)),
                    ("red_780_950", mask & (base.pixel_centers_m >= 780e-9))):
                    diagnostics.append(dict(condition_index=ci, point_index=point["point_index"],
                        ilsf_fwhm_nm=fwhm, region=region, pixel_count=int(region_mask.sum()),
                        **pair_diagnostics(j[region_mask], amplitudes[region_mask],
                                           cfg.rank_relative_tolerance)))
                intrinsic_list.append(np.asarray([isolated_density(offsets, widths[k], 0,
                    radiance[k], op.response_at_centers[k], op.response_slope_per_m)
                    for k in chosen]))
                convolved_list.append(np.asarray([isolated_density(offsets, widths[k],
                    op.ilsf_sigma_m, radiance[k], op.response_at_centers[k],
                    op.response_slope_per_m) for k in chosen]))
                count_list.append(counts)
                jac_list.append(np.asarray(j_steps))
                amp_list.append(amplitudes)
        arrays.update(line_counts=np.asarray(count_list), weighted_jacobians=np.asarray(jac_list),
                      amplitude_columns=np.asarray(amp_list),
                      response_weighted_intrinsic_density_per_m=np.asarray(intrinsic_list),
                      convolved_density_per_m=np.asarray(convolved_list))
        parent.check_sources(spec["source_bindings"])
        accepted = all(r["step_status"] == "accepted" and not r["saturated_line_only"]
                       and r["response_weighted_area_relative_error"] < 1e-10
                       and r["CPU_status"] != "outside_tolerance" for r in rows)
        state["status"] = "completed" if accepted else "failed"
        if not accepted:
            state["error"] = dict(type="NumericalGate", message="retained diagnostic gate failure")
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - started
    if arrays:
        np.savez(root / ARRAYS, **arrays)
    result = dict(schema_version="1.0.0", study_id=cfg.study_id, status=state["status"],
                  scope=spec["scope"], rows=rows, diagnostics=diagnostics, error=state["error"],
                  counters={k: state[k] for k in COUNTERS}, duration_s=state["duration_s"],
                  analytic_negative_tail_limit_counts=SUBNORMAL_NEGATIVE_LIMIT_COUNTS,
                  raw_signal_clipping=False,
                  optimizer_calls=0, noise_draws=0, confidence_interval_computed=False)
    atomic_json(root / RESULT, parent.seal(result))
    if state["status"] == "completed":
        from arspectwin.simulate.m1_velocity_instrument_scan_report import write_report

        try:
            write_report(root, spec, result, arrays)
        except Exception as error:
            state.update(status="failed", error=dict(type=type(error).__name__,
                                                    message=str(error)))
            result.update(status="failed", error=state["error"])
            atomic_json(root / RESULT, parent.seal(result))
    checkpoint(root, state)
    return root
