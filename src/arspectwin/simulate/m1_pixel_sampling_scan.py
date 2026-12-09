"""Run-once density/phase ablation; fixed optical width and inherited source points."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.infer import m1_saved_mean_robustness as seals
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.infer.m1_width_law_recovery import source_and_law
from arspectwin.instrument import simulate_general_spectrometer
from arspectwin.instrument.line_tail_comparison import (
    SUBNORMAL_NEGATIVE_LIMIT_COUNTS,
    compare_line_signals,
)
from arspectwin.instrument.linewise_gaussian import LinewiseGaussianOperator
from arspectwin.instrument.pixel_phase import line_pixel_phases, phased_pixel_model
from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_scenario_pipeline as pipeline
from arspectwin.simulate import m1_velocity_instrument_scan_v2 as parent
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.spectra.gaussian_width_law import WavelengthCoordinate
from arspectwin.spectra.lines import intrinsic_spectrum

INPUTS = "pixel-sampling.inputs.json"
STATE = "pixel-sampling.state.json"
RESULT = "pixel-sampling.manifest.json"
ARRAYS = "pixel-sampling.npz"
COUNTERS = ("backend_builds", "parent_array_decodes", "analytic_predictions",
            "CPU_propagations", "reused_baseline_conditions", "reused_CPU_controls")
NOISE_MODES = ("shot_only", "shot_read_ADC")


class SamplingConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    parent_directory: Path
    parent_inputs_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    parent_state_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    point_indices: tuple[int, ...] = Field(min_length=1, max_length=2)
    pixel_counts: tuple[int, ...] = Field(min_length=2, max_length=4)
    phase_fractions: tuple[float, ...] = Field(min_length=2, max_length=4)
    ilsf_fwhm_nm: float = Field(gt=0, allow_inf_nan=False)
    CPU_point_indices: tuple[int, ...] = Field(min_length=1, max_length=2)
    CPU_phase_fractions: tuple[float, ...] = Field(min_length=1, max_length=2)

    @model_validator(mode="after")
    def topology(self) -> SamplingConfig:
        for values in (self.point_indices, self.pixel_counts, self.phase_fractions,
                       self.CPU_point_indices, self.CPU_phase_fractions):
            if tuple(sorted(set(values))) != values:
                raise ValueError("all topology coordinates must be unique and increasing")
        if self.point_indices[0] < 0 or self.pixel_counts[0] < 2048:
            raise ValueError("nonnegative source indices and >=2048 pixels required")
        if self.pixel_counts[-1] > 16384 or 4096 not in self.pixel_counts:
            raise ValueError("<=16384 pixels and a4096 baseline required")
        if (self.phase_fractions[0] != 0 or not all(np.isfinite(p) and 0 <= p < 1
                                                   for p in self.phase_fractions)):
            raise ValueError("phases in [0,1), including zero baseline required")
        if (not set(self.CPU_point_indices).issubset(self.point_indices)
                or not set(self.CPU_phase_fractions).issubset(self.phase_fractions)):
            raise ValueError("CPU controls must be preselected from scan coordinates")
        return self


def preview(config: str | Path) -> dict[str, Any]:
    path = Path(config).absolute()
    no_links(path)
    cfg = SamplingConfig.model_validate(yaml.safe_load(path.read_bytes()))
    raw = path.parent / cfg.parent_directory
    no_links(raw)
    directory = raw.resolve()
    if (pin(directory / parent.INPUTS)["sha256"] != cfg.parent_inputs_sha256
            or pin(directory / parent.STATE)["sha256"] != cfg.parent_state_sha256):
        raise ValueError("stage146 identity mismatch")
    state = parent.inspect(directory)
    if state["status"] != "completed" or state["error"] is not None:
        raise ValueError("completed stage146 reference required")
    old, result = read_json(directory / parent.INPUTS), read_json(directory / parent.RESULT)
    seals.check_seal(result)
    by_point = {p["point_index"]: p for p in old["points"]}
    if not set(cfg.point_indices).issubset(by_point):
        raise ValueError("point outside saved source selection")
    references = []
    for pi in cfg.point_indices:
        found = [r for r in result["rows"] if r["point_index"] == pi
                 and r["ilsf_fwhm_nm"] == cfg.ilsf_fwhm_nm]
        if (len(found) != 1 or found[0]["step_status"] != "accepted"
                or found[0]["CPU_status"] != "within_tolerance"):
            raise ValueError("one CPU-admitted saved baseline per source required")
        references.append(found[0])
    cases = [dict(condition_index=i, point_index=pi, pixel_count=n, phase_fraction=phase,
                  reuse_baseline=n == 4096 and phase == 0,
                  new_CPU_selected=(pi in cfg.CPU_point_indices
                                    and phase in cfg.CPU_phase_fractions
                                    and not (n == 4096 and phase == 0)))
             for i, (pi, n, phase) in enumerate((pi, n, phase) for pi in cfg.point_indices
                 for n in cfg.pixel_counts for phase in cfg.phase_fractions)]
    bindings = merge_sources([
        *old["source_bindings"], pin(directory / parent.STATE),
        *(pin(directory / name) for name in state["output_hashes"]), pin(path), pin(Path(__file__)),
        pin(Path(__file__).with_name("m1_pixel_sampling_scan_report.py")),
        pin(Path(__file__).resolve().parents[1] / "instrument/pixel_phase.py"),
        pin(Path(__file__).resolve().parents[3] / "workflows/run_pixel_sampling_scan.py"),
    ])
    seals.check_sources(bindings)
    reused = len(references)
    return dict(schema_version="1.0.0", config=cfg.model_dump(mode="json")
                | {"parent_directory": str(directory)}, context=old["context"],
                points=[by_point[pi] for pi in cfg.point_indices], cases=cases,
                baseline_records=references, log_steps=old["config"]["log_steps"],
                maximum_relative_column_change=old["config"]["maximum_relative_column_change"],
                rank_relative_tolerance=old["config"]["rank_relative_tolerance"],
                source_bindings=bindings, preparation_scientific_calls=0,
                preparation_array_decodes=0,
                scope="line_only_fixed_optical_width_density_grid_phase",
                budget=dict(backend_builds_upper_bound=1, parent_array_decodes_upper_bound=1,
                    analytic_predictions_upper_bound=21 * (len(cases) - reused),
                    CPU_propagations_upper_bound=sum(c["new_CPU_selected"] for c in cases),
                    reused_baseline_conditions_upper_bound=reused,
                    reused_CPU_controls_upper_bound=reused),
                source_signal_photon_budget_fixed=True, per_pixel_electronics_fixed=True,
                raw_signal_clipping=False, optimizer_calls=0, noise_draws=0,
                confidence_interval_computed=False)


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state.update(output_hashes={p.name: pin(p)["sha256"] for p in sorted(root.iterdir())
                                if p.is_file() and p.name != STATE}, updated_utc=now())
    atomic_json(root / STATE, seals.seal(state))


def inspect(directory: str | Path) -> dict[str, Any]:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    spec, state = read_json(root / INPUTS), read_json(root / STATE)
    seals.check_seal(spec)
    seals.check_seal(state)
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
        raise ValueError("sampling identity/inventory/budget mismatch")
    return state


def prepare(config: str | Path, directory: str | Path) -> Path:
    spec = preview(config)
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    safe_output(root, [Path(spec["config"]["parent_directory"]),
                       Path(spec["context"]["task_directory"])])
    root.mkdir(parents=True, exist_ok=False)
    spec.update(directory=str(root), created_utc=now())
    atomic_json(root / INPUTS, seals.seal(spec))
    checkpoint(root, dict(directory=str(root), status="prepared", error=None, duration_s=None,
                          inputs_sha256=pin(root / INPUTS)["sha256"], budget=spec["budget"],
                          **dict.fromkeys(COUNTERS, 0)))
    return root


def weighted_width_diagnostics(raw_steps: Any, amplitudes: Any, sigma: Any, mask: Any,
                               tolerance: float) -> dict[str, Any]:
    steps, a, noise, active = (np.asarray(raw_steps), np.asarray(amplitudes),
                               np.asarray(sigma), np.asarray(mask))
    if (steps.shape != (2, noise.size, 2) or a.shape != (noise.size, 12)
            or noise.ndim != 1 or active.shape != noise.shape or active.dtype != np.bool_
            or not np.isfinite(noise).all() or np.any(noise <= 0) or active.sum() < 12):
        raise ValueError("two derivative levels,12 amplitude columns and positive weights required")
    j = steps[:, active, :] / noise[active, None]
    change = np.linalg.norm(j[0] - j[1], axis=0) / np.maximum(
        np.linalg.norm(j[1], axis=0), np.finfo(float).tiny)
    d = parent.pair_diagnostics(j[1], a[active] / noise[active, None], tolerance)
    corr = d["projected_column_correlation"]
    unknown = (d["projected_column_norms"][0] * np.sqrt(max(0, 1 - corr**2))
               if corr is not None else None)
    return dict(**d, step_relative_column_change=change.tolist(),
                known_ILSF_velocity_norm=d["projected_column_norms"][0],
                unknown_ILSF_velocity_norm=float(unknown) if unknown is not None else None)


def run(directory: str | Path) -> Path:
    root = Path(directory).resolve()
    state = inspect(root)
    if state["status"] != "prepared" or (root / "runner.claim.json").exists():
        raise ValueError("prepared scan runs once, never replay/resume")
    spec = read_json(root / INPUTS)
    seals.check_sources(spec["source_bindings"])
    atomic_json(root / "runner.claim.json", dict(started_utc=now()))
    cfg = SamplingConfig.model_validate(spec["config"])
    start = perf_counter()
    rows: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    line_records: list[dict[str, Any]] = []
    arrays: dict[str, Any] = {}
    try:
        state["status"] = "running"
        checkpoint(root, state)
        state["backend_builds"] += 1
        backend, grid = pipeline.build_runtime(spec)
        base, centers = backend.model, backend.line_centers_m
        if centers.size != 12 or base.pixel_centers_m.size != 4096:
            raise ValueError("pinned12-line/4096-pixel parent contract required")
        coordinate: WavelengthCoordinate = (
            "vacuum" if base.wavelength_medium.value == "vacuum"
            else "air_constant_index_approximation")
        state["parent_array_decodes"] += 1
        with np.load(Path(cfg.parent_directory) / parent.ARRAYS, allow_pickle=False) as stored:
            saved = {k: stored[k].copy() for k in stored.files}
        if (not np.array_equal(saved["pixel_edges_m"], base.pixel_edges_m)
                or not np.array_equal(saved["line_centers_m"], centers)):
            raise ValueError("saved parent geometry/line selection mismatch")
        points = {p["point_index"]: p for p in spec["points"]}
        refs = {r["point_index"]: r for r in spec["baseline_records"]}
        geometries: dict[tuple[int, float], tuple[int, Any]] = {}
        arrays["line_centers_m"] = centers
        arrays["continuous_line_indices"] = saved["profile_line_indices"]
        arrays["continuous_offset_nm"] = saved["profile_offset_m"] * 1e9
        for pi in cfg.point_indices:
            arrays[f"point_{pi:03d}_continuous_counts_per_nm"] = (
                saved["convolved_density_per_m"][refs[pi]["condition_index"]]
                * points[pi]["exposure_s"] * base.conversion_counts_m2_sr_per_joule * 1e-9)
        for n in cfg.pixel_counts:
            for phase in cfg.phase_fractions:
                gi = len(geometries)
                geometry = phased_pixel_model(base, n, phase)
                geometries[n, phase] = (gi, geometry)
                arrays[f"geometry_{gi:03d}_pixel_edges_m"] = geometry.pixel_edges_m
                arrays[f"geometry_{gi:03d}_pixel_centers_m"] = geometry.pixel_centers_m
        for case in spec["cases"]:
            ci, pi = case["condition_index"], case["point_index"]
            point, reference = points[pi], refs[pi]
            source, law = source_and_law(point["parameters_velocity_SI"],
                                         "constant_velocity", coordinate)
            radiance, intrinsic = (backend.line_radiances_W_m2_sr(source),
                                    backend.line_sigmas_m(law))
            gi, geometry = geometries[case["pixel_count"], case["phase_fraction"]]
            exposure = point["exposure_s"]
            model = response_tilt_model(replace(geometry, exposure_s=exposure,
                ilsf_fwhm_m=np.full(base.ilsf_fwhm_m.shape, cfg.ilsf_fwhm_nm * 1e-9),
                dark_rate_counts_s=0.0), source.response_tilt_fraction)
            prefix = f"case_{ci:03d}_"
            if case["reuse_baseline"]:
                state["reused_baseline_conditions"] += 1
                ri = reference["condition_index"]
                if not np.array_equal(model.pixel_edges_m, saved["pixel_edges_m"]):
                    raise ValueError("exact baseline geometry required for array reuse")
                counts = saved["line_counts"][ri]
                old_sigma = detector_count_standard_deviation_counts(
                    counts + base.dark_rate_counts_s * exposure, base)
                raw_steps = saved["weighted_jacobians"][ri] * old_sigma[None, :, None]
                amplitudes = saved["amplitude_columns"][ri] * old_sigma[:, None]
            else:
                def predict(vscale: float = 1, fscale: float = 1, strengths: Any = radiance,
                            fixed_model: Any = model, fixed_widths: Any = intrinsic) -> Any:
                    if state["analytic_predictions"] >= spec["budget"][
                            "analytic_predictions_upper_bound"]:
                        raise ValueError("analytic prediction budget exhausted")
                    state["analytic_predictions"] += 1
                    changed = replace(fixed_model,
                                      ilsf_fwhm_m=fixed_model.ilsf_fwhm_m * fscale)
                    return LinewiseGaussianOperator.from_model(changed, centers
                        ).expected_linear_counts(strengths, fixed_widths * vscale)

                counts = predict()
                raw_steps = np.asarray([np.column_stack([
                    (predict(np.exp(h)) - predict(np.exp(-h))) / (2 * h),
                    (predict(fscale=np.exp(h)) - predict(fscale=np.exp(-h))) / (2 * h)])
                    for h in spec["log_steps"]])
                amplitudes = np.column_stack([predict(strengths=radiance *
                    (np.arange(12) == k)) for k in range(12)])
            arrays.update({prefix + "line_counts": counts, prefix + "raw_jacobians": raw_steps,
                           prefix + "raw_amplitudes": amplitudes})
            if (not np.isfinite(counts).all()
                    or np.any(counts < -SUBNORMAL_NEGATIVE_LIMIT_COUNTS)):
                raise ValueError("material negative or nonfinite line signal")
            op = LinewiseGaussianOperator.from_model(model, centers).affine
            area = float(radiance @ op.response_at_centers * exposure
                         * base.conversion_counts_m2_sr_per_joule)
            error = float(abs(counts.sum() - area) / area)
            row = dict(**case, geometry_index=gi, exposure_s=exposure,
                excitation_temperature_K=source.excitation_temperature_K,
                velocity_sigma_m_s=law.velocity_sigma_m_s,
                ilsf_fwhm_nm=cfg.ilsf_fwhm_nm, interior_pixel_width_nm=
                    (base.pixel_edges_m[-1] - base.pixel_edges_m[0]) * 1e9 / case["pixel_count"],
                line_signal_sum_counts=float(counts.sum()), area_relative_error=error,
                saturated_line_only=bool(np.any(counts >= base.full_well_counts)),
                analytic_min_counts=float(counts.min()),
                analytic_negative_pixel_count=int(np.count_nonzero(counts < 0)),
                CPU_status="not_independently_checked", CPU_relative_l2=None,
                CPU_active_max_relative=None)
            rows.append(row)
            for record in line_pixel_phases(model.pixel_edges_m, centers):
                line_records.append(dict(condition_index=ci, point_index=pi,
                                         geometry_index=gi, **record))
            mask = ((model.pixel_centers_m >= spec["context"]["fit_wavelength_bounds_m"][0])
                    & (model.pixel_centers_m < spec["context"]["fit_wavelength_bounds_m"][1]))
            arrays[prefix + "fit_mask"] = mask
            mean_with_dark = counts + base.dark_rate_counts_s * exposure
            for mode in NOISE_MODES:
                sigma = (np.sqrt(mean_with_dark) if mode == "shot_only" else
                         detector_count_standard_deviation_counts(mean_with_dark, model))
                arrays[prefix + "sigma_" + mode] = sigma
                diagnostics.append(dict(condition_index=ci, point_index=pi,
                    pixel_count=case["pixel_count"], phase_fraction=case["phase_fraction"],
                    noise_mode=mode, pixel_count_active=int(mask.sum()),
                    **weighted_width_diagnostics(raw_steps, amplitudes, sigma, mask,
                                                 spec["rank_relative_tolerance"])))
            if case["reuse_baseline"] or case["new_CPU_selected"]:
                if case["reuse_baseline"]:
                    state["reused_CPU_controls"] += 1
                    cpu = saved[f"CPU_condition_{reference['condition_index']:03d}"]
                    origin = "reused_stage146_within_tolerance"
                else:
                    state["CPU_propagations"] += 1
                    if state["CPU_propagations"] > spec["budget"]["CPU_propagations_upper_bound"]:
                        raise ValueError("CPU propagation budget exhausted")
                    density = intrinsic_spectrum(grid, centers, radiance, intrinsic, np.zeros(12))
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
                    origin = "new_within_tolerance"
                arrays[prefix + "CPU_counts"] = cpu
                l2, maximum = compare_line_signals(cpu, counts)
                row.update(CPU_relative_l2=l2, CPU_active_max_relative=maximum,
                    CPU_status=origin if l2 <= spec["context"]["relative_l2_tolerance"]
                    and maximum <= spec["context"]["active_max_relative_tolerance"]
                    else "outside_tolerance")
        accepted = (len(rows) == len(spec["cases"]) and all(
            not r["saturated_line_only"] and r["area_relative_error"] < 1e-10
            and r["CPU_status"] != "outside_tolerance" for r in rows) and all(
            max(d["step_relative_column_change"]) <= spec["maximum_relative_column_change"]
            for d in diagnostics))
        seals.check_sources(spec["source_bindings"])
        state["status"] = "completed" if accepted else "failed"
        if not accepted:
            state["error"] = dict(type="NumericalGate", message="retained numerical gate failure")
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - start
    if arrays:
        np.savez_compressed(root / ARRAYS, **arrays)
    result = dict(schema_version="1.0.0", study_id=cfg.study_id, status=state["status"],
        error=state["error"], duration_s=state["duration_s"],
        counters={k: state[k] for k in COUNTERS},
        rows=rows, diagnostics=diagnostics, line_records=line_records, scope=spec["scope"],
        optimizer_calls=0, noise_draws=0, confidence_interval_computed=False)
    atomic_json(root / RESULT, seals.seal(result))
    if state["status"] == "completed":
        from arspectwin.simulate.m1_pixel_sampling_scan_report import write_report

        try:
            write_report(root, spec, result, arrays)
        except Exception as error:
            state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
            result.update(status="failed", error=state["error"])
            atomic_json(root / RESULT, seals.seal(result))
    checkpoint(root, state)
    return root
