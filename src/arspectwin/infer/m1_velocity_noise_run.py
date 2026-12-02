"""Run-once paired noisy closure on saved CPU means, with retained bounded fits."""

from __future__ import annotations

import csv
import io
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_joint_backend_audit import _signal_agreement
from arspectwin.infer.m1_source_background_noise import NoiseMode, sample_m1_detector_counts
from arspectwin.infer.m1_velocity_closure_run import inspect_closure
from arspectwin.infer.m1_width_law_forward import M1WidthLawForward, build_width_law_forward
from arspectwin.infer.m1_width_law_recovery import (
    WidthLawFitDomain,
    fit_width_law_observation,
    source_and_law,
)
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel, WavelengthMedium
from arspectwin.simulate.m1_velocity_closure import cpu_total_counts, score_velocity_source
from arspectwin.simulate.preview import load_m1_simulation_preview_config
from arspectwin.spectra.gaussian_width_law import WavelengthCoordinate

INPUTS = "velocity-noise.inputs.json"
STATE = "velocity-noise.state.json"
RESULT = "velocity-noise.manifest.json"
ARRAYS = "velocity-noise.npz"
CLAIM = "runner.claim.json"
MODES = ("constant_wavelength", "constant_velocity")
COUNTERS = (
    "noise_draws",
    "optimizer_attempts",
    "optimization_forward_calls",
    "endpoint_cpu_propagations",
)


class VelocityNoiseConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    parent_closure_directory: Path
    source_observation_indices: tuple[int, ...] = Field(min_length=1, max_length=8)
    seeds: tuple[int, ...] = Field(min_length=1, max_length=4)
    replicates_per_seed: int = Field(ge=1, le=8)
    noise_mode: Literal["off", "shot_only", "shot_read"]
    max_nfev: int = Field(ge=1, le=200)
    max_forward_calls_per_attempt: int = Field(ge=1, le=1024)

    @model_validator(mode="after")
    def ordered_unique(self) -> VelocityNoiseConfig:
        for values in (self.source_observation_indices, self.seeds):
            if any(v < 0 or v > 2**32 - 1 for v in values) or any(
                b <= a for a, b in zip(values, values[1:], strict=False)
            ):
                raise ValueError("nonnegative ordered unique indices/seeds required")
        return self


def parent_metadata(directory: Path, indices: tuple[int, ...]) -> dict[str, Any]:
    state = inspect_closure(directory)
    spec = read_json(directory / "velocity-closure.inputs.json")
    if state["status"] != "completed" or state["error"] is not None:
        raise ValueError("completed source-bound deterministic parent required")
    if spec["content_sha256"] != digest({k: v for k, v in spec.items() if k != "content_sha256"}):
        raise ValueError("parent input hash mismatch")
    inputs.check_sources(spec["source_bindings"])
    result = read_json(directory / "velocity-closure.manifest.json")
    if any(s.get("endpoint_CPU_status") != "within_tolerance" for s in result["slots"]):
        raise ValueError("recorded parent CPU admission required")
    packet_root = directory / "observations"
    records = read_json(packet_root / inputs.MANIFEST)["records"]
    for i in indices:
        if (
            i >= len(records)
            or records[i]["status"] != "ready"
            or (records[i]["observation_id"] != f"velocity-point-{i // 2}-cpu_total")
            or i % 2
        ):
            raise ValueError("only ready CPU-total source rows may be sampled")
    return dict(
        source_bindings=merge_sources(
            [*spec["source_bindings"], *(pin(p) for p in directory.rglob("*") if p.is_file())]
        ),
        observation_directory=str(packet_root),
        **{
            k: spec[k]
            for k in (
                "task_directory",
                "domains",
                "fit_wavelength_bounds_m",
                "source_grid_points",
                "relative_l2_tolerance",
                "active_max_relative_tolerance",
            )
        },
        display_pivot_wavelength_m=spec["config"]["display_pivot_wavelength_m"],
    )


def inventory(root: Path) -> dict[str, str]:
    value = {}
    for p in root.rglob("*"):
        if p.is_symlink() or p.is_junction() or not p.resolve().is_relative_to(root):
            raise ValueError("noise inventory escape")
        if p.is_file() and p.name != STATE:
            value[p.relative_to(root).as_posix()] = pin(p)["sha256"]
    return value


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state["output_hashes"], state["updated_utc"] = inventory(root), now()
    state.pop("content_sha256", None)
    state["content_sha256"] = digest(state)
    atomic_json(root / STATE, state)


def inspect_noise(directory: str | Path) -> dict[str, Any]:
    root = Path(directory).resolve()
    state = read_json(root / STATE)
    if (
        state["directory"] != str(root)
        or state["content_sha256"]
        != digest({k: v for k, v in state.items() if k != "content_sha256"})
        or inventory(root) != state["output_hashes"]
    ):
        raise ValueError("noise state identity/hash/inventory mismatch")
    return state


def prepare_noise(config_path: str | Path, output: str | Path) -> Path:
    path, root = Path(config_path).resolve(), Path(output).resolve()
    if root.exists():
        raise FileExistsError("new independent noise directory required")
    cfg = VelocityNoiseConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
    parent = (path.parent / cfg.parent_closure_directory).resolve()
    meta = parent_metadata(parent, cfg.source_observation_indices)
    workspace = Path(__file__).resolve().parents[3]
    protected = [
        parent,
        Path(meta["task_directory"]),
        *(workspace / n for n in ("src", "data", "configs", "docs", "tests")),
    ]
    if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
        raise ValueError("independent noise output directory required")
    draws: list[dict[str, Any]] = []
    for source in cfg.source_observation_indices:
        for seed_index, seed in enumerate(cfg.seeds):
            for replicate in range(cfg.replicates_per_seed):
                draws.append(
                    dict(
                        observation_index=len(draws),
                        point_index=source // 2,
                        source_observation_index=source,
                        seed_index=seed_index,
                        seed=seed,
                        replicate_index=replicate,
                        seed_sequence_entropy=[seed, source, replicate],
                        status="pending",
                        error=None,
                    )
                )
    slots: list[dict[str, Any]] = []
    for draw in draws:
        for mode in MODES:
            domain = WidthLawFitDomain.model_validate(meta["domains"][mode])
            slots.append(
                dict(
                    observation_index=draw["observation_index"],
                    point_index=draw["point_index"],
                    mode=mode,
                    status="pending",
                    error=None,
                    parameters_SI=None,
                    endpoint_CPU_selected=draw["seed_index"] == draw["replicate_index"] == 0,
                    endpoint_CPU_status="pending"
                    if draw["seed_index"] == draw["replicate_index"] == 0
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
        noise_draws_upper_bound=len(draws) if cfg.noise_mode != "off" else 0,
        optimizer_attempts_upper_bound=attempts,
        optimization_forward_calls_upper_bound=attempts * cfg.max_forward_calls_per_attempt,
        endpoint_cpu_propagations_upper_bound=sum(s["endpoint_CPU_selected"] for s in slots),
        new_expectation_generations=0,
        training_calls=0,
        learning_predictions=0,
    )
    sources = merge_sources(
        [
            *meta["source_bindings"],
            pin(path),
            *(pin(p) for p in (workspace / "src/arspectwin").rglob("*.py")),
            pin(workspace / "workflows/run_velocity_noise.py"),
        ]
    )
    inputs.check_sources(sources)
    spec = dict(
        schema_version="1.0.0",
        method="saved_CPU_mean_paired_fixed_seed_noise_closure",
        config=cfg.model_copy(update={"parent_closure_directory": parent}).model_dump(mode="json"),
        **{k: v for k, v in meta.items() if k != "source_bindings"},
        source_bindings=sources,
        draws=draws,
        slots=slots,
        budget=budget,
        created_utc=now(),
        data_origin="synthetic_development_not_experiment",
        instrument_ILSF_fixed=True,
        weights_policy="saved_CPU_expectation_shot_read_ADC_oracle_development_weights",
        saturation_policy="block_entire_draw_on_active_pixel_saturation_keep_all_pixels",
        endpoint_CPU_selection_policy="first_declared_seed_first_replicate_each_point_both_laws",
        randomness=dict(
            generator="PCG64",
            seed_sequence="[seed, source_observation_index, replicate_index]",
            numpy_version=np.__version__,
        ),
        new_physical_process=False,
        confidence_interval_computed=False,
        global_minimum_guaranteed=False,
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


def recovery_request(root: Path, spec: dict[str, Any]) -> dict[str, Any]:
    return dict(
        schema_version="1.0.0",
        observation_directory=str(root / "observations"),
        **{
            k: spec[k]
            for k in (
                "domains",
                "fit_wavelength_bounds_m",
                "relative_l2_tolerance",
                "active_max_relative_tolerance",
            )
        },
        max_nfev=spec["config"]["max_nfev"],
        max_forward_calls_per_attempt=spec["config"]["max_forward_calls_per_attempt"],
        initialization_policy="support_fractions_only_no_truth_ML_saved_fit",
        generation_metadata_read_by_fitter=False,
    )


def sample_saved_expectation(
    mean: Any,
    model: Any,
    mask: Any,
    mode: NoiseMode,
    seed_entropy: list[int],
    trace: dict[str, Any],
) -> tuple[Any, str, str | None]:
    """Existing shot/read/ADC process; no pixel removal or seed replacement."""
    y = np.asarray(mean, dtype=float)
    active = np.asarray(mask, dtype=bool)
    if y.shape != model.pixel_centers_m.shape or active.shape != y.shape or not np.any(active):
        raise ValueError("aligned saved mean and nonempty fixed mask required")
    if mode not in {"off", "shot_only", "shot_read"}:
        raise ValueError("explicit existing noise mode required")
    if mode != "off":
        trace["noise_draws"] = trace.get("noise_draws", 0) + 1
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed_entropy)))
    sampled = sample_m1_detector_counts(y, model, mode, rng)
    trace["observed_counts"] = sampled
    if np.any(sampled[active] >= model.full_well_counts):
        return (
            sampled,
            "saturation_blocked",
            "active pixel saturation; draw retained, no pixel dropped",
        )
    return sampled, "ready", None


def save_result(
    root: Path,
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
            draws=draws,
            slots=slots,
            **{k: state[k] for k in COUNTERS},
            **(extra or {}),
        ),
    )
    if arrays is not None:
        np.savez(root / ARRAYS, **arrays)
    checkpoint(root, state)


def recover_noise_packet(
    request: dict[str, Any],
    backend: M1WidthLawForward,
    grid_m: Any,
    slots: list[dict[str, Any]],
    state: dict[str, Any],
    max_truncation: float,
    on_slot: Callable[[dict[str, Any]], None],
) -> dict[str, Any]:
    """No means, seeds, source states, selected parent fits or scoring targets here."""
    packet = inputs.load_observation_packet(request["observation_directory"])
    x = backend.model.pixel_centers_m
    geometry = (x >= request["fit_wavelength_bounds_m"][0]) & (
        x < request["fit_wavelength_bounds_m"][1]
    )
    if (
        packet.manifest.wavelength_medium != backend.model.wavelength_medium.value
        or (not np.array_equal(packet.arrays["pixel_centers_m"], x))
        or not np.array_equal(packet.arrays["pixel_edges_m"], backend.model.pixel_edges_m)
        or (np.any(packet.arrays["usable_mask"][:, ~geometry]))
        or (
            backend.model.bad_pixel_indices
            and np.any(packet.arrays["usable_mask"][:, backend.model.bad_pixel_indices])
        )
    ):
        raise ValueError("native geometry/medium/fixed fit mask required")
    arrays = dict(packet.arrays)
    for key in ("fitted_counts", "weighted_residuals", "endpoint_CPU_total_counts"):
        arrays[key] = np.full((len(slots), x.size), np.nan)
    arrays["attempt_predicted_counts"] = np.full(
        (len(slots), len(slots[0]["attempts"]), x.size), np.nan
    )
    coordinate: WavelengthCoordinate = (
        "vacuum"
        if backend.model.wavelength_medium == WavelengthMedium.VACUUM
        else "air_constant_index_approximation"
    )
    on_slot(arrays)
    for si, slot in enumerate(slots):
        i = slot["observation_index"]
        domain = WidthLawFitDomain.model_validate(request["domains"][slot["mode"]])
        slot.update(
            parameter_names=domain.parameter_names, parameter_units_SI=domain.parameter_units_SI
        )
        if packet.manifest.records[i].status != "ready":
            slot.update(
                status="source_blocked",
                error=packet.manifest.records[i].error_message,
                endpoint_CPU_status="source_blocked"
                if slot["endpoint_CPU_selected"]
                else "not_independently_checked",
            )
            for a in slot["attempts"]:
                a.update(status="source_blocked", error=slot["error"])
            on_slot(arrays)
            continue
        trace: dict[str, Any] = {}
        cpu_trace: dict[str, Any] = {}
        try:

            def forward(p: Any, exposure: float, dom: WidthLawFitDomain = domain) -> Any:
                source, law = source_and_law(p, dom.mode, coordinate)
                return backend.predict_counts_SI(source, law, exposure)

            exposure = float(packet.arrays["exposure_s"][i])
            result = fit_width_law_observation(
                forward,
                packet.arrays["observed_counts"][i],
                packet.arrays["sigma_counts"][i],
                packet.arrays["usable_mask"][i],
                exposure,
                domain,
                max_nfev=request["max_nfev"],
                max_forward_calls_per_attempt=request["max_forward_calls_per_attempt"],
                trace=trace,
            )
            slot.update(
                {
                    k: v
                    for k, v in result.items()
                    if k
                    not in {"predicted_counts", "weighted_residuals", "attempt_predicted_counts"}
                }
            )
            slot["fit_status"] = result["status"]
            for target, source_key in (
                ("fitted_counts", "predicted_counts"),
                ("weighted_residuals", "weighted_residuals"),
                ("attempt_predicted_counts", "attempt_predicted_counts"),
            ):
                arrays[target][si] = result[source_key]
            if slot["endpoint_CPU_selected"]:
                slot["endpoint_CPU_status"] = "no_finite_estimate"
                if result["parameters_SI"] is not None:
                    slot["endpoint_CPU_status"] = "check_started"
                    cpu = cpu_total_counts(
                        backend,
                        grid_m,
                        result["parameters_SI"],
                        domain.mode,
                        exposure,
                        max_truncation,
                        cpu_trace,
                    )
                    arrays["endpoint_CPU_total_counts"][si] = cpu
                    dark = backend.model.dark_rate_counts_s * exposure
                    l2, maximum = _signal_agreement(cpu - dark, result["predicted_counts"] - dark)
                    ok = (
                        l2 <= request["relative_l2_tolerance"]
                        and maximum <= request["active_max_relative_tolerance"]
                    )
                    slot.update(
                        endpoint_CPU_relative_l2=l2,
                        endpoint_CPU_active_max_relative=maximum,
                        endpoint_CPU_status="within_tolerance" if ok else "outside_tolerance",
                    )
                    if not ok:
                        slot["status"] = "endpoint_CPU_outside_tolerance"
        except Exception as error:
            slot.update(
                status="slot_failed", error=dict(type=type(error).__name__, message=str(error))
            )
            if slot["endpoint_CPU_status"] == "check_started":
                slot["endpoint_CPU_status"] = "check_failed"
            elif slot["endpoint_CPU_selected"] and slot["endpoint_CPU_status"] == "pending":
                slot["endpoint_CPU_status"] = "fit_failed_before_check"
            partial = {a["attempt_index"]: a for a in trace.get("attempts", [])}
            slot["attempts"] = [partial.get(j, a) for j, a in enumerate(slot["attempts"])]
            for a in slot["attempts"]:
                if a["status"] == "pending":
                    a.update(status="slot_failed", error=slot["error"])
        finally:
            state["optimization_forward_calls"] += trace.get("forward_calls", 0)
            state["optimizer_attempts"] += len(trace.get("attempts", []))
            state["endpoint_cpu_propagations"] += cpu_trace.get("cpu_propagations", 0)
        on_slot(arrays)
    return arrays


def summarize_noise(
    draws: list[dict[str, Any]], slots: list[dict[str, Any]], truth_rows: list[dict[str, Any]]
) -> dict[str, Any]:
    """Descriptive summaries include bounded finite solutions, with explicit denominators."""
    points = []
    pairs = []
    truth = {t["point_index"]: t["parameters_velocity_SI"] for t in truth_rows}
    for point in sorted({d["point_index"] for d in draws}):
        declared = [d for d in draws if d["point_index"] == point]
        row: dict[str, Any] = dict(
            point_index=point,
            true_velocity_sigma_m_s=truth[point][2],
            declared_draws=len(declared),
            draw_status_counts=dict(Counter(d["status"] for d in declared)),
        )
        for mode in MODES:
            selected = [s for s in slots if s["point_index"] == point and s["mode"] == mode]
            finite = [
                s
                for s in selected
                if s["parameters_SI"] is not None and np.isfinite(s["parameters_SI"]).all()
            ]
            stats: dict[str, Any] = dict(
                declared_slots=len(selected),
                finite_estimates=len(finite),
                interior_converged=sum(s["status"] == "converged" for s in selected),
                boundary_slots=sum(bool(s.get("boundary_indices")) for s in selected),
                status_counts=dict(Counter(s["status"] for s in selected)),
                fit_status_counts=dict(Counter(s.get("fit_status", s["status"]) for s in selected)),
                endpoint_CPU_status_counts=dict(
                    Counter(s.get("endpoint_CPU_status", "unknown") for s in selected)
                ),
            )
            scores = [
                s["synthetic_score"]["common_absolute_errors_SI"]
                for s in finite
                if s.get("synthetic_score") is not None
            ]
            stats["common_error_mean_SI"] = np.mean(scores, axis=0).tolist() if scores else None
            stats["common_error_sample_sd_SI"] = (
                np.std(scores, axis=0, ddof=1).tolist() if len(scores) > 1 else None
            )
            if mode == "constant_velocity":
                values = np.asarray([s["parameters_SI"][2] for s in finite])
                err = values - truth[point][2]
                stats.update(
                    velocity_mean_m_s=float(np.mean(values)) if values.size else None,
                    velocity_bias_m_s=float(np.mean(err)) if values.size else None,
                    velocity_sample_sd_m_s=float(np.std(values, ddof=1))
                    if values.size > 1
                    else None,
                    velocity_rmse_m_s=float(np.sqrt(np.mean(err**2))) if values.size else None,
                )
            row[mode] = stats
        delta = []
        for draw in declared:
            paired = {
                s["mode"]: s for s in slots if s["observation_index"] == draw["observation_index"]
            }
            a, b = paired[MODES[0]], paired[MODES[1]]
            ok = all(
                s.get("chi_square") is not None and np.isfinite(s["chi_square"]) for s in (a, b)
            )
            difference = float(a["chi_square"] - b["chi_square"]) if ok else None
            pairs.append(
                dict(
                    point_index=point,
                    observation_index=draw["observation_index"],
                    wavelength_status=a["status"],
                    velocity_status=b["status"],
                    wavelength_minus_velocity_chi_square=difference,
                    status="finite_pair" if ok else "missing_cost_pair",
                )
            )
            if difference is not None:
                delta.append(difference)
        row.update(
            paired_finite_costs=len(delta),
            missing_pairs=len(declared) - len(delta),
            wavelength_minus_velocity_chi_square=delta,
            velocity_lower_cost_pairs=sum(d > 0 for d in delta),
        )
        points.append(row)
    return dict(
        points=points,
        pairs=pairs,
        finite_estimate_policy="include_bounds_and_nonconverged_finite_estimates_report_statuses",
        confidence_interval_computed=False,
        chi_square_difference_is_model_probability=False,
    )


def export_tables(
    root: Path, draws: list[dict[str, Any]], slots: list[dict[str, Any]], summary: dict[str, Any]
) -> None:
    records = {
        "velocity-noise-draws.csv": draws,
        "velocity-noise-pairs.csv": summary["pairs"],
        "velocity-noise-attempts.csv": [
            dict(
                observation_index=s["observation_index"],
                point_index=s["point_index"],
                mode=s["mode"],
                **a,
            )
            for s in slots
            for a in s["attempts"]
        ],
        "velocity-noise-parameters-SI.csv": [
            dict(
                observation_index=s["observation_index"],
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
    }
    for name, rows in records.items():
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(
            buffer, fieldnames=list(dict.fromkeys(k for row in rows for k in row))
        )
        writer.writeheader()
        writer.writerows(rows)
        (root / name).write_text(buffer.getvalue(), encoding="utf-8", newline="")


def execute_noise(
    root: Path,
    spec: dict[str, Any],
    draws: list[dict[str, Any]],
    slots: list[dict[str, Any]],
    state: dict[str, Any],
) -> None:
    cfg = VelocityNoiseConfig.model_validate(spec["config"])
    directory = Path(spec["task_directory"])
    original = read_json(directory / task.SPEC)
    old_request = task.ObservationTaskRequest.model_validate(original["request"])
    model = task._load_instrument(old_request.instrument_config)
    preview = load_m1_simulation_preview_config(old_request.preview_config).config
    if preview.intrinsic_lorentz_hwhm_m != 0 or preview.max_ilsf_truncated_mass_fraction is None:
        raise ValueError("Gaussian-only source with explicit ILSF truncation limit required")
    with np.load(directory / "continuum-basis.npz", allow_pickle=False) as saved:
        corners = saved["corner_unit_rate_counts_s"].copy()
    backend = build_width_law_forward(
        model,
        original["physical_bindings"],
        np.asarray(old_request.lower_parameters_SI),
        np.asarray(old_request.upper_parameters_SI),
        corners,
    )
    parent_packet = inputs.load_observation_packet(spec["observation_directory"])
    if not np.array_equal(parent_packet.arrays["pixel_edges_m"], model.pixel_edges_m) or (
        parent_packet.manifest.wavelength_medium != model.wavelength_medium.value
    ):
        raise ValueError("saved CPU mean native geometry mismatch")
    n, pixels = len(draws), model.pixel_centers_m.size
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
        i, source = draw["observation_index"], draw["source_observation_index"]
        trace: dict[str, Any] = {}
        try:
            for key in ("sigma_counts", "usable_mask", "exposure_s"):
                observation[key][i] = parent_packet.arrays[key][source]
            y, status, error = sample_saved_expectation(
                parent_packet.arrays["observed_counts"][source],
                model,
                observation["usable_mask"][i],
                cfg.noise_mode,
                draw["seed_sequence_entropy"],
                trace,
            )
            observation["observed_counts"][i] = y
            draw.update(status=status, error=error)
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
                observation_id=f"noise-p{draw['point_index']}-s{draw['seed_index']}-r{draw['replicate_index']}",
                status="ready" if draw["status"] == "ready" else "blocked",
                source_status=draw["status"],
                error_message=None if draw["status"] == "ready" else str(draw["error"]),
                source_global_index=i,
            )
        )
        save_result(root, draws, slots, state)
    atomic_json(
        root / "sampling.manifest.json",
        dict(
            schema_version="1.0.0",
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
        ],
    )
    request = recovery_request(root, spec)
    atomic_json(root / "recovery-request.json", request)
    state["phase"] = "recover_observation_only_packet"
    grid = np.linspace(
        preview.source_wavelength_min_nm * 1e-9,
        preview.source_wavelength_max_nm * 1e-9,
        spec["source_grid_points"],
    )
    arrays = recover_noise_packet(
        request,
        backend,
        grid,
        slots,
        state,
        preview.max_ilsf_truncated_mass_fraction,
        lambda values: save_result(root, draws, slots, state, values),
    )
    state["phase"] = "post_fit_synthetic_scoring"
    # No source-state JSON or selected parent estimates enter the fitting function.
    truth_rows = read_json(Path(cfg.parent_closure_directory) / "generation.manifest.json")["rows"]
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
    summary = summarize_noise(draws, slots, truth_rows)
    for key in COUNTERS:
        if state[key] > spec["budget"][key + "_upper_bound"]:
            raise RuntimeError("predeclared budget exceeded: " + key)
    save_result(
        root,
        draws,
        slots,
        state,
        arrays,
        dict(
            summary=summary,
            display_pivot_wavelength_m=spec["display_pivot_wavelength_m"],
            instrument_ILSF_fixed=True,
            data_origin=spec["data_origin"],
            weights_policy=spec["weights_policy"],
            confidence_interval_computed=False,
            global_minimum_guaranteed=False,
            CPU_scope="six_preselected_endpoints_full_line_plus_source_continuum_others_unchecked",
            source_grid_points=grid.size,
            max_ilsf_truncated_mass_fraction=preview.max_ilsf_truncated_mass_fraction,
        ),
    )
    export_tables(root, draws, slots, summary)
    from arspectwin.infer.m1_velocity_noise_figures import render_noise

    render_noise(root)


def run_noise(directory: str | Path) -> Path:
    root = Path(directory).resolve()
    state = inspect_noise(root)
    if state["status"] != "prepared" or (root / CLAIM).exists():
        raise ValueError("noise study runs once; no resume")
    spec = read_json(root / INPUTS)
    if spec["content_sha256"] != digest({k: v for k, v in spec.items() if k != "content_sha256"}):
        raise ValueError("noise inputs hash mismatch")
    with (root / CLAIM).open("x", encoding="utf-8") as handle:
        handle.write(now())
    draws, slots = spec["draws"], spec["slots"]
    state.update(status="running", phase="sample_saved_CPU_expectations")
    save_result(root, draws, slots, state)
    started = perf_counter()
    try:
        inputs.check_sources(spec["source_bindings"])
        execute_noise(root, spec, draws, slots, state)
        inputs.check_sources(spec["source_bindings"])
        state["status_counts"] = dict(Counter(s["status"] for s in slots))
        state["status"] = (
            "completed"
            if all(s["status"] == "converged" for s in slots)
            else "completed_with_retained_blocks_or_limits"
        )
        state["phase"] = "terminal"
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        for row in [*draws, *slots]:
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
        save_result(root, draws, slots, state)
    return root
