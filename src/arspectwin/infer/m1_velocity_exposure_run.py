"""Once-only exposure design on saved CPU means; baseline statistics are reused."""

from __future__ import annotations

import csv
import io
from collections import Counter
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer import m1_velocity_noise_run as noise
from arspectwin.infer.m1_counts import detector_count_standard_deviation_counts
from arspectwin.infer.m1_width_law_forward import build_width_law_forward
from arspectwin.infer.m1_width_law_recovery import WidthLawFitDomain
from arspectwin.instrument import GeneralSpectrometerModel
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_velocity_closure import score_velocity_source
from arspectwin.simulate.preview import load_m1_simulation_preview_config

INPUTS = "velocity-exposure.inputs.json"
STATE = "velocity-exposure.state.json"
RESULT = "velocity-exposure.manifest.json"
ARRAYS = "velocity-exposure.npz"
CLAIM = "runner.claim.json"
COUNTERS = (*noise.COUNTERS, "scaled_mean_rows")


class VelocityExposureConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    parent_noise_directory: Path
    exposures_s: tuple[float, ...] = Field(min_length=1, max_length=4)
    noise_mode: Literal["off", "shot_only", "shot_read"]
    endpoint_CPU_exposure_s: float = Field(gt=0, allow_inf_nan=False)
    max_nfev: int = Field(ge=1, le=200)
    max_forward_calls_per_attempt: int = Field(ge=1, le=1024)

    @model_validator(mode="after")
    def ordered_exposures(self) -> VelocityExposureConfig:
        values = np.asarray(self.exposures_s)
        if not np.isfinite(values).all() or np.any(values <= 0) or np.any(np.diff(values) <= 0):
            raise ValueError("positive finite increasing exposures_s required")
        if self.endpoint_CPU_exposure_s not in self.exposures_s:
            raise ValueError("CPU exposure must be a predeclared exposure")
        return self


def scale_cpu_mean_and_sigma_counts(
    mean_counts: Any,
    model: GeneralSpectrometerModel,
    reference_exposure_s: float,
    target_exposure_s: float,
) -> tuple[Any, Any]:
    """Scale pre-ADC signal plus dark mean, not realized counts or read variance."""
    times = np.asarray([reference_exposure_s, target_exposure_s], dtype=float)
    mean = np.asarray(mean_counts, dtype=np.float64)
    if not np.isfinite(times).all() or np.any(times <= 0) or model.nonlinearity_curvature != 0:
        raise ValueError("positive finite exposures and zero nonlinearity required")
    if mean.shape != model.pixel_centers_m.shape or not np.isfinite(mean).all() or np.any(mean < 0):
        raise ValueError("finite aligned nonnegative pre-ADC CPU means required")
    scaled = mean * (target_exposure_s / reference_exposure_s)
    if not np.isfinite(scaled).all():
        raise ValueError("scaled mean overflow")
    sigma = detector_count_standard_deviation_counts(scaled, model)
    return scaled, sigma


def parent_metadata(parent: Path) -> dict[str, Any]:
    state = noise.inspect_noise(parent)
    spec = read_json(parent / noise.INPUTS)
    if (
        state["status"] not in {"completed", "completed_with_retained_blocks_or_limits"}
        or state["error"] is not None
    ):
        raise ValueError("completed source-bound noise reference required")
    if spec["content_sha256"] != digest({k: v for k, v in spec.items() if k != "content_sha256"}):
        raise ValueError("reference inputs hash mismatch")
    inputs.check_sources(spec["source_bindings"])
    closure = Path(spec["config"]["parent_closure_directory"])
    closure_spec = read_json(closure / "velocity-closure.inputs.json")
    reference_t = closure_spec["config"]["exposure_s"]
    return dict(
        source_bindings=merge_sources(
            [*spec["source_bindings"], *(pin(p) for p in parent.rglob("*") if p.is_file())]
        ),
        **{
            k: spec[k]
            for k in (
                "task_directory",
                "domains",
                "observation_directory",
                "fit_wavelength_bounds_m",
                "source_grid_points",
                "relative_l2_tolerance",
                "active_max_relative_tolerance",
                "display_pivot_wavelength_m",
            )
        },
        parent_closure_directory=str(closure),
        reference_exposure_s=reference_t,
        baseline_noise_mode=spec["config"]["noise_mode"],
        cohort={
            k: spec["config"][k]
            for k in ("source_observation_indices", "seeds", "replicates_per_seed")
        },
    )


def inventory(root: Path) -> dict[str, str]:
    values = {}
    for p in root.rglob("*"):
        if p.is_symlink() or p.is_junction() or not p.resolve().is_relative_to(root):
            raise ValueError("exposure inventory escape")
        if p.is_file() and p.name != STATE:
            values[p.relative_to(root).as_posix()] = pin(p)["sha256"]
    return values


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state["output_hashes"], state["updated_utc"] = inventory(root), now()
    state.pop("content_sha256", None)
    state["content_sha256"] = digest(state)
    atomic_json(root / STATE, state)


def inspect_exposure(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = read_json(root / STATE)
    if (
        state["directory"] != str(root)
        or state["content_sha256"]
        != digest({k: v for k, v in state.items() if k != "content_sha256"})
        or inventory(root) != state["output_hashes"]
    ):
        raise ValueError("exposure state identity/hash/inventory mismatch")
    return state


def prepare_exposure(config_path: str | Path, output: str | Path) -> Path:
    path, root = Path(config_path).resolve(), Path(output).resolve()
    if root.exists():
        raise FileExistsError("new independent exposure directory required")
    cfg = VelocityExposureConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
    parent = (path.parent / cfg.parent_noise_directory).resolve()
    meta = parent_metadata(parent)
    if any(t <= meta["reference_exposure_s"] for t in cfg.exposures_s):
        raise ValueError("new exposures must exceed saved reference; do not rerun baseline")
    workspace = Path(__file__).resolve().parents[3]
    protected = [
        parent,
        Path(meta["parent_closure_directory"]),
        Path(meta["task_directory"]),
        *(workspace / n for n in ("src", "data", "configs", "docs", "tests")),
    ]
    if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
        raise ValueError("independent exposure output required")
    cohort = meta["cohort"]
    means: list[dict[str, Any]] = []
    draws: list[dict[str, Any]] = []
    slots: list[dict[str, Any]] = []
    for ei, exposure in enumerate(cfg.exposures_s, start=1):
        for source in cohort["source_observation_indices"]:
            mi = len(means)
            means.append(
                dict(
                    mean_index=mi,
                    point_index=source // 2,
                    source_observation_index=source,
                    exposure_s=exposure,
                    scale_factor=exposure / meta["reference_exposure_s"],
                    status="pending",
                    error=None,
                )
            )
            for seed_index, seed in enumerate(cohort["seeds"]):
                for replicate in range(cohort["replicates_per_seed"]):
                    oi = len(draws)
                    draws.append(
                        dict(
                            observation_index=oi,
                            point_index=source // 2,
                            mean_index=mi,
                            source_observation_index=source,
                            exposure_index=ei,
                            exposure_s=exposure,
                            seed_index=seed_index,
                            seed=seed,
                            replicate_index=replicate,
                            seed_sequence_entropy=[seed, source, replicate, ei],
                            status="pending",
                            error=None,
                        )
                    )
                    for mode in noise.MODES:
                        domain = WidthLawFitDomain.model_validate(meta["domains"][mode])
                        selected = (
                            exposure == cfg.endpoint_CPU_exposure_s and seed_index == replicate == 0
                        )
                        slots.append(
                            dict(
                                observation_index=oi,
                                point_index=source // 2,
                                exposure_s=exposure,
                                mode=mode,
                                status="pending",
                                error=None,
                                parameters_SI=None,
                                endpoint_CPU_selected=selected,
                                endpoint_CPU_status="pending"
                                if selected
                                else "not_independently_checked",
                                attempts=[
                                    dict(
                                        attempt_index=j,
                                        initial_support_fraction=f,
                                        status="pending",
                                        parameters_SI=None,
                                        error=None,
                                    )
                                    for j, f in enumerate(domain.initial_support_fractions)
                                ],
                            )
                        )
    attempts = sum(len(s["attempts"]) for s in slots)
    budget = dict(
        scaled_mean_rows_upper_bound=len(means),
        noise_draws_upper_bound=len(draws) if cfg.noise_mode != "off" else 0,
        optimizer_attempts_upper_bound=attempts,
        optimization_forward_calls_upper_bound=attempts * cfg.max_forward_calls_per_attempt,
        endpoint_cpu_propagations_upper_bound=sum(s["endpoint_CPU_selected"] for s in slots),
        reference_draws_replayed=0,
        reference_fits_replayed=0,
        new_CPU_expectation_generations=0,
        training_calls=0,
        learning_predictions=0,
    )
    sources = merge_sources(
        [
            *meta["source_bindings"],
            pin(path),
            *(pin(p) for p in (workspace / "src/arspectwin").rglob("*.py")),
            pin(workspace / "workflows/run_velocity_exposure.py"),
        ]
    )
    inputs.check_sources(sources)
    spec = dict(
        schema_version="1.0.0",
        method="saved_CPU_linear_exposure_design_with_saturation_control",
        config=cfg.model_copy(update={"parent_noise_directory": parent}).model_dump(mode="json"),
        **{k: v for k, v in meta.items() if k != "source_bindings"},
        source_bindings=sources,
        mean_rows=means,
        draws=draws,
        slots=slots,
        budget=budget,
        created_utc=now(),
        weights_policy="recompute_from_scaled_CPU_mean_read_ADC_terms_not_scaled",
        data_origin="synthetic_development_not_experiment",
        instrument_ILSF_fixed=True,
        endpoint_CPU_selection_policy="declared_CPU_exposure_first_seed_first_replicate_both_laws",
        saturation_policy="block_entire_draw_on_active_pixel_saturation_keep_all_pixels",
        randomness=dict(
            generator="PCG64",
            numpy_version=np.__version__,
            seed_sequence=(
                "[seed, source_observation_index, replicate_index, one_based_exposure_index]"
            ),
            independent_streams_across_exposures=True,
        ),
        new_physical_process=False,
        confidence_interval_computed=False,
    )
    spec["content_sha256"] = digest(spec)
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / INPUTS, spec)
    checkpoint(
        root,
        dict(
            directory=str(root),
            status="prepared",
            error=None,
            budget=budget,
            **dict.fromkeys(COUNTERS, 0),
        ),
    )
    return root


def save_result(
    root: Path,
    means: list[dict[str, Any]],
    draws: list[dict[str, Any]],
    slots: list[dict[str, Any]],
    state: dict[str, Any],
    arrays: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    old = read_json(root / RESULT) if (root / RESULT).exists() else {}
    atomic_json(
        root / RESULT,
        dict(
            old,
            schema_version="1.0.0",
            status=state["status"],
            mean_rows=means,
            draws=draws,
            slots=slots,
            **{k: state[k] for k in COUNTERS},
            **(extra or {}),
        ),
    )
    if arrays is not None:
        np.savez(root / ARRAYS, **arrays)
    checkpoint(root, state)


def comparison_summaries(
    reference_exposure_s: float, baseline: dict[str, Any], new: list[tuple[float, dict[str, Any]]]
) -> list[dict[str, Any]]:
    return [
        dict(
            exposure_s=reference_exposure_s, origin="reused_saved_stage120_statistics", **baseline
        ),
        *(
            dict(exposure_s=t, origin="new_declared_exposure_statistics", **summary)
            for t, summary in new
        ),
    ]


def export_tables(
    root: Path,
    draws: list[dict[str, Any]],
    slots: list[dict[str, Any]],
    comparisons: list[dict[str, Any]],
) -> None:
    rows: dict[str, list[dict[str, Any]]] = {
        "velocity-exposure-draws.csv": draws,
        "velocity-exposure-attempts.csv": [
            dict(
                observation_index=s["observation_index"],
                exposure_s=s["exposure_s"],
                point_index=s["point_index"],
                mode=s["mode"],
                **a,
            )
            for s in slots
            for a in s["attempts"]
        ],
        "velocity-exposure-parameters-SI.csv": [
            dict(
                observation_index=s["observation_index"],
                exposure_s=s["exposure_s"],
                point_index=s["point_index"],
                mode=s["mode"],
                status=s["status"],
                parameter_name=s["parameter_names"][j],
                unit_SI=s["parameter_units_SI"][j],
                estimated_SI=None if s["parameters_SI"] is None else s["parameters_SI"][j],
                common_absolute_error_SI=None
                if s["synthetic_score"] is None
                else s["synthetic_score"]["common_absolute_errors_SI"][j],
            )
            for s in slots
            for j in range(6)
        ],
        "velocity-exposure-summary.csv": [
            dict(
                exposure_s=c["exposure_s"],
                origin=c["origin"],
                point_index=p["point_index"],
                true_velocity_sigma_m_s=p["true_velocity_sigma_m_s"],
                declared_draws=p["declared_draws"],
                finite_estimates=p["constant_velocity"]["finite_estimates"],
                boundary_slots=p["constant_velocity"]["boundary_slots"],
                velocity_bias_m_s=p["constant_velocity"]["velocity_bias_m_s"],
                velocity_sample_sd_m_s=p["constant_velocity"]["velocity_sample_sd_m_s"],
                velocity_rmse_m_s=p["constant_velocity"]["velocity_rmse_m_s"],
                velocity_lower_cost_pairs=p["velocity_lower_cost_pairs"],
                paired_finite_costs=p["paired_finite_costs"],
            )
            for c in comparisons
            for p in c["points"]
        ],
    }
    for name, records in rows.items():
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(
            buffer, fieldnames=list(dict.fromkeys(k for row in records for k in row))
        )
        writer.writeheader()
        writer.writerows(records)
        (root / name).write_text(buffer.getvalue(), encoding="utf-8", newline="")


def execute_exposure(
    root: Path,
    spec: dict[str, Any],
    means: list[dict[str, Any]],
    draws: list[dict[str, Any]],
    slots: list[dict[str, Any]],
    state: dict[str, Any],
) -> None:
    cfg = VelocityExposureConfig.model_validate(spec["config"])
    directory = Path(spec["task_directory"])
    original = read_json(directory / task.SPEC)
    request = task.ObservationTaskRequest.model_validate(original["request"])
    model = task._load_instrument(request.instrument_config)
    if model.nonlinearity_curvature != 0:
        raise ValueError("linear instrument required; do not scale realized ADC counts")
    preview = load_m1_simulation_preview_config(request.preview_config).config
    if preview.intrinsic_lorentz_hwhm_m != 0 or preview.max_ilsf_truncated_mass_fraction is None:
        raise ValueError("Gaussian-only source with explicit ILSF truncation required")
    with np.load(directory / "continuum-basis.npz", allow_pickle=False) as saved:
        corners = saved["corner_unit_rate_counts_s"].copy()
    backend = build_width_law_forward(
        model,
        original["physical_bindings"],
        np.asarray(request.lower_parameters_SI),
        np.asarray(request.upper_parameters_SI),
        corners,
    )
    packet = inputs.load_observation_packet(spec["observation_directory"])
    if (
        not np.array_equal(packet.arrays["pixel_edges_m"], model.pixel_edges_m)
        or packet.manifest.wavelength_medium != model.wavelength_medium.value
    ):
        raise ValueError("saved CPU native geometry/medium mismatch")
    count, pixels = len(means), model.pixel_centers_m.size
    mu, sigma = np.full((count, pixels), np.nan), np.full((count, pixels), np.nan)
    for row in means:
        mi, source = row["mean_index"], row["source_observation_index"]
        try:
            if (
                packet.manifest.records[source].status != "ready"
                or packet.manifest.records[source].observation_id
                != f"velocity-point-{row['point_index']}-cpu_total"
            ):
                raise ValueError("ready CPU-total means only")
            if float(packet.arrays["exposure_s"][source]) != spec["reference_exposure_s"]:
                raise ValueError("saved reference exposure mismatch")
            state["scaled_mean_rows"] += 1
            mu[mi], sigma[mi] = scale_cpu_mean_and_sigma_counts(
                packet.arrays["observed_counts"][source],
                model,
                spec["reference_exposure_s"],
                row["exposure_s"],
            )
            mask = packet.arrays["usable_mask"][source]
            row.update(
                status="scaled",
                expected_active_peak_counts=float(np.max(mu[mi][mask])),
                expected_active_saturated_pixels=int(
                    np.count_nonzero(mu[mi][mask] >= model.full_well_counts)
                ),
            )
        except Exception as error:
            row.update(
                status="scaling_failed", error=dict(type=type(error).__name__, message=str(error))
            )
        save_result(root, means, draws, slots, state)
    np.savez(root / "linear-scaled-means.npz", scaled_expected_counts=mu, sigma_counts=sigma)
    atomic_json(
        root / "linear-scaling.manifest.json",
        dict(
            rows=means,
            reference_exposure_s=spec["reference_exposure_s"],
            dark_count_policy="already_in_saved_mean_scaled_once",
            read_noise_policy="one_read_per_new_exposure_unscaled",
            source_bindings=spec["source_bindings"],
            array_binding=pin(root / "linear-scaled-means.npz"),
        ),
    )
    n = len(draws)
    observation = dict(
        pixel_centers_m=model.pixel_centers_m.copy(),
        pixel_edges_m=model.pixel_edges_m.copy(),
        observed_counts=np.full((n, pixels), np.nan),
        sigma_counts=np.full((n, pixels), np.nan),
        usable_mask=np.zeros((n, pixels), dtype=bool),
        exposure_s=np.full(n, np.nan),
    )
    records = []
    for draw in draws:
        i, mi, source = (
            draw["observation_index"],
            draw["mean_index"],
            draw["source_observation_index"],
        )
        trace: dict[str, Any] = {}
        try:
            observation["sigma_counts"][i] = sigma[mi]
            observation["usable_mask"][i] = packet.arrays["usable_mask"][source]
            observation["exposure_s"][i] = draw["exposure_s"]
            if means[mi]["status"] != "scaled":
                raise ValueError("retained scaling failure: " + str(means[mi]["error"]))
            y, status, sample_error = noise.sample_saved_expectation(
                mu[mi],
                replace(model, exposure_s=draw["exposure_s"]),
                observation["usable_mask"][i],
                cfg.noise_mode,
                draw["seed_sequence_entropy"],
                trace,
            )
            observation["observed_counts"][i] = y
            draw.update(
                status=status,
                error=sample_error,
                saturated_active_pixels=int(
                    np.count_nonzero(y[observation["usable_mask"][i]] >= model.full_well_counts)
                ),
            )
        except Exception as error:
            draw.update(
                status="sampling_failed", error=dict(type=type(error).__name__, message=str(error))
            )
            if "observed_counts" in trace:
                observation["observed_counts"][i] = trace["observed_counts"]
        finally:
            state["noise_draws"] += trace.get("noise_draws", 0)
        records.append(
            dict(
                observation_id=f"exposure-e{draw['exposure_index']}-p{draw['point_index']}-s{draw['seed_index']}-r{draw['replicate_index']}",
                status="ready" if draw["status"] == "ready" else "blocked",
                source_status=draw["status"],
                error_message=None if draw["status"] == "ready" else str(draw["error"]),
                source_global_index=i,
            )
        )
        save_result(root, means, draws, slots, state)
    atomic_json(
        root / "sampling.manifest.json",
        dict(
            draws=draws,
            noise_mode=cfg.noise_mode,
            randomness=spec["randomness"],
            weights_policy=spec["weights_policy"],
            saturation_policy=spec["saturation_policy"],
            source_bindings=spec["source_bindings"],
        ),
    )
    inputs.write_observation_packet(
        root / "observations",
        packet_id=cfg.study_id,
        source_kind="simulation_development",
        wavelength_medium=model.wavelength_medium.value,
        arrays=observation,
        records=records,
        source_bindings=[
            *spec["source_bindings"],
            dict(pin(root / "sampling.manifest.json"), role="sampling_manifest"),
            dict(pin(root / "linear-scaling.manifest.json"), role="linear_scaling_manifest"),
            dict(pin(root / "linear-scaled-means.npz"), role="scaled_mean_arrays"),
        ],
    )
    recovery = noise.recovery_request(root, spec)
    atomic_json(root / "recovery-request.json", recovery)
    state["phase"] = "recover_observation_only_packet"
    grid = np.linspace(
        preview.source_wavelength_min_nm * 1e-9,
        preview.source_wavelength_max_nm * 1e-9,
        spec["source_grid_points"],
    )
    arrays = noise.recover_noise_packet(
        recovery,
        backend,
        grid,
        slots,
        state,
        preview.max_ilsf_truncated_mass_fraction,
        lambda values: save_result(root, means, draws, slots, state, values),
    )
    state["phase"] = "post_fit_synthetic_scoring_and_saved_baseline"
    truth_rows = read_json(Path(spec["parent_closure_directory"]) / "generation.manifest.json")[
        "rows"
    ]
    truth = {t["point_index"]: t["parameters_velocity_SI"] for t in truth_rows}
    for slot in slots:
        slot["synthetic_score"] = (
            None
            if slot["parameters_SI"] is None
            else score_velocity_source(
                slot["parameters_SI"],
                slot["mode"],
                truth[slot["point_index"]],
                spec["display_pivot_wavelength_m"],
            )
        )
    new_summaries = [
        (
            t,
            noise.summarize_noise(
                [d for d in draws if d["exposure_s"] == t],
                [s for s in slots if s["exposure_s"] == t],
                truth_rows,
            ),
        )
        for t in cfg.exposures_s
    ]
    baseline = read_json(Path(cfg.parent_noise_directory) / noise.RESULT)["summary"]
    comparisons = comparison_summaries(spec["reference_exposure_s"], baseline, new_summaries)
    for key in COUNTERS:
        if state[key] > spec["budget"][key + "_upper_bound"]:
            raise RuntimeError("declared budget exceeded: " + key)
    save_result(
        root,
        means,
        draws,
        slots,
        state,
        arrays,
        dict(
            comparisons=comparisons,
            reference_exposure_s=spec["reference_exposure_s"],
            endpoint_CPU_exposure_s=cfg.endpoint_CPU_exposure_s,
            data_origin=spec["data_origin"],
            weights_policy=spec["weights_policy"],
            confidence_interval_computed=False,
            exposure_draws_are_not_same_photon_realization=True,
            global_minimum_guaranteed=False,
            instrument_ILSF_fixed=True,
            source_grid_points=grid.size,
        ),
    )
    export_tables(root, draws, slots, comparisons)
    from arspectwin.infer.m1_velocity_exposure_figures import render_exposure

    render_exposure(root)


def run_exposure(directory: str | Path) -> Path:
    root = Path(directory).resolve()
    state = inspect_exposure(root)
    if state["status"] != "prepared" or (root / CLAIM).exists():
        raise ValueError("exposure study runs once; no resume")
    spec = read_json(root / INPUTS)
    if spec["content_sha256"] != digest({k: v for k, v in spec.items() if k != "content_sha256"}):
        raise ValueError("exposure inputs hash mismatch")
    with (root / CLAIM).open("x", encoding="utf-8") as handle:
        handle.write(now())
    means, draws, slots = spec["mean_rows"], spec["draws"], spec["slots"]
    state.update(status="running", phase="scale_CPU_means_then_sample")
    save_result(root, means, draws, slots, state)
    started = perf_counter()
    try:
        inputs.check_sources(spec["source_bindings"])
        execute_exposure(root, spec, means, draws, slots, state)
        inputs.check_sources(spec["source_bindings"])
        state.update(
            status="completed"
            if all(s["status"] == "converged" for s in slots)
            else "completed_with_retained_blocks_or_limits",
            phase="terminal",
            status_counts=dict(Counter(s["status"] for s in slots)),
        )
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        for row in [*means, *draws, *slots]:
            if row["status"] == "pending":
                row.update(status="study_failed", error=state["error"])
                if row.get("endpoint_CPU_status") == "pending":
                    row["endpoint_CPU_status"] = "study_failed_before_check"
            for a in row.get("attempts", []):
                if a["status"] == "pending":
                    a.update(status="study_failed", error=state["error"])
        raise
    finally:
        state["duration_s"] = perf_counter() - started
        save_result(root, means, draws, slots, state)
    return root
