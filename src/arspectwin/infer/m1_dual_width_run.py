"""Run once on saved stage147 means; no source generation, truth-conditioned fit or noise."""

from __future__ import annotations

import platform
from dataclasses import replace
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.infer import m1_saved_mean_robustness as seals
from arspectwin.infer.m1_dual_width import WidthFitSettings, fit_widths
from arspectwin.infer.m1_response_tilt_mismatch import response_tilt_model
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.instrument.gaussian_width_basis import GaussianWidthBasis
from arspectwin.learn.m1_frozen_predictor import canonical, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_pixel_sampling_scan as sampling
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.m1_scenario_pipeline import clean

INPUTS = "dual-width.inputs.json"
STATE = "dual-width.state.json"
RESULT = "dual-width.manifest.json"
ARRAYS = "dual-width.npz"
COUNTERS = (
    "parent_archive_loads",
    "instrument_config_loads",
    "fits_completed",
    "optimizer_attempts",
    "basis_calls",
)
MODES = ("known_ilsf", "joint_widths")


class RecoveryConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    study_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    parent_directory: Path
    parent_inputs_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    parent_state_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    pixel_counts: tuple[int, ...] = Field(min_length=1, max_length=4)
    phase_fractions: tuple[float, ...] = Field(min_length=1, max_length=4)
    known_ilsf_fwhm_nm: float = Field(gt=0, allow_inf_nan=False)
    known_response_tilt_fraction: float = Field(gt=-1, lt=1, allow_inf_nan=False)
    settings: WidthFitSettings

    @model_validator(mode="after")
    def unique(self) -> RecoveryConfig:
        if (
            tuple(sorted(set(self.pixel_counts))) != self.pixel_counts
            or tuple(sorted(set(self.phase_fractions))) != self.phase_fractions
            or any(p < 8 for p in self.pixel_counts)
            or any(not np.isfinite(p) or not 0 <= p < 1 for p in self.phase_fractions)
        ):
            raise ValueError("unique ordered positive pixel counts and finite grid phases required")
        return self


def preview(config: str | Path) -> dict[str, Any]:
    path = Path(config).absolute()
    no_links(path)
    cfg = RecoveryConfig.model_validate(yaml.safe_load(path.read_bytes()))
    raw = path.parent / cfg.parent_directory
    no_links(raw)
    parent = raw.resolve()
    if (
        pin(parent / sampling.INPUTS)["sha256"] != cfg.parent_inputs_sha256
        or pin(parent / sampling.STATE)["sha256"] != cfg.parent_state_sha256
    ):
        raise ValueError("saved sampling parent identity mismatch")
    state = sampling.inspect(parent)
    if state["status"] != "completed" or state["error"] is not None:
        raise ValueError("completed sampling parent required")
    old, result = read_json(parent / sampling.INPUTS), read_json(parent / sampling.RESULT)
    seals.check_seal(result)
    if (
        old["scope"] != "line_only_fixed_optical_width_density_grid_phase"
        or old["config"]["ilsf_fwhm_nm"] != cfg.known_ilsf_fwhm_nm
    ):
        raise ValueError("matched line-only scope and explicit nominal ILSF required")
    selected = [
        r
        for r in result["rows"]
        if r["pixel_count"] in cfg.pixel_counts and r["phase_fraction"] in cfg.phase_fractions
    ]
    points = {p["point_index"]: p for p in old["points"]}
    expected = {(pi, n, p) for pi in points for n in cfg.pixel_counts for p in cfg.phase_fractions}
    if (
        not selected
        or len(selected) > 32
        or {(r["point_index"], r["pixel_count"], r["phase_fraction"]) for r in selected} != expected
        or len(selected) != len(expected)
        or any(r["saturated_line_only"] for r in selected)
    ):
        raise ValueError("complete unique nonsaturated saved condition selection required")
    observations: list[dict[str, Any]] = []
    for row in selected:
        for generator in ("analytic_mean", "CPU_reference_mean"):
            if generator == "CPU_reference_mean" and not row["CPU_status"].endswith(
                "within_tolerance"
            ):
                continue
            observations.append(
                dict(
                    observation_index=len(observations),
                    generator=generator,
                    **{
                        k: row[k]
                        for k in (
                            "condition_index",
                            "point_index",
                            "pixel_count",
                            "phase_fraction",
                            "geometry_index",
                            "exposure_s",
                        )
                    },
                )
            )
    slots = [
        dict(
            fit_index=i,
            **o,
            mode=mode,
            status="not_executed",
            error=None,
            parameters_SI=None,
            line_radiances_W_m2_sr=None,
            chi_square=None,
            basis_calls=0,
            attempts=[],
            velocity_error_m_s=None,
            ilsf_error_nm=None,
        )
        for i, (o, mode) in enumerate((o, mode) for o in observations for mode in MODES)
    ]
    task = Path(old["context"]["task_directory"]) / "task.inputs.manifest.json"
    instrument = Path(read_json(task)["request"]["instrument_config"])
    bindings = merge_sources(
        [
            *old["source_bindings"],
            pin(parent / sampling.STATE),
            *(pin(parent / name) for name in state["output_hashes"]),
            pin(path),
            pin(task),
            pin(instrument),
            pin(Path(__file__)),
            pin(Path(__file__).with_name("m1_dual_width.py")),
            pin(Path(__file__).with_name("m1_dual_width_report.py")),
            pin(Path(__file__).resolve().parents[1] / "instrument/gaussian_width_basis.py"),
            pin(Path(__file__).resolve().parents[3] / "workflows/run_dual_width_recovery.py"),
        ]
    )
    seals.check_sources(bindings)
    attempts = len(slots) * len(cfg.settings.initial_log_fractions)
    return dict(
        schema_version="1.0.0",
        config=cfg.model_dump(mode="json") | {"parent_directory": str(parent)},
        instrument_config=str(instrument),
        observations=observations,
        slots=slots,
        source_bindings=bindings,
        truth_references=[
            dict(
                point_index=pi,
                velocity_sigma_m_s=p["parameters_velocity_SI"][2],
                ilsf_fwhm_m=old["config"]["ilsf_fwhm_nm"] * 1e-9,
            )
            for pi, p in points.items()
        ],
        budget=dict(
            parent_archive_loads_upper_bound=1,
            instrument_config_loads_upper_bound=1,
            fits_completed_upper_bound=len(slots),
            optimizer_attempts_upper_bound=attempts,
            basis_calls_upper_bound=attempts * cfg.settings.max_basis_calls_per_attempt,
        ),
        scope="noiseless_saved_line_means_independent_NNLS_amplitudes_fixed_calibration",
        preparation_array_loads=0,
        preparation_scientific_calls=0,
        new_source_generations=0,
        new_CPU_propagations=0,
        noise_draws=0,
        confidence_interval_computed=False,
    )


def checkpoint(root: Path, state: dict[str, Any]) -> None:
    state.update(
        output_hashes={
            p.name: pin(p)["sha256"]
            for p in sorted(root.iterdir())
            if p.is_file() and p.name != STATE
        },
        updated_utc=now(),
    )
    atomic_json(root / STATE, seals.seal(state))


def inspect(directory: str | Path) -> dict[str, Any]:
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    spec, state = read_json(root / INPUTS), read_json(root / STATE)
    seals.check_seal(spec)
    seals.check_seal(state)
    inventory = {}
    for path in root.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat output inventory required")
        if path.name != STATE:
            inventory[path.name] = pin(path)["sha256"]
    if (
        state["directory"] != str(root)
        or spec["directory"] != str(root)
        or state["inputs_sha256"] != pin(root / INPUTS)["sha256"]
        or state["budget"] != spec["budget"]
        or state["output_hashes"] != inventory
        or state["status"]
        not in {"prepared", "running", "completed", "completed_with_retained_limits", "failed"}
        or any(
            type(state[k]) is not int or not 0 <= state[k] <= spec["budget"][k + "_upper_bound"]
            for k in COUNTERS
        )
    ):
        raise ValueError("dual-width identity/inventory/budget mismatch")
    return state


def prepare(config: str | Path, directory: str | Path) -> Path:
    spec = preview(config)
    raw = Path(directory).absolute()
    no_links(raw)
    root = raw.resolve()
    safe_output(root, [Path(spec["config"]["parent_directory"]), Path(spec["instrument_config"])])
    root.mkdir(parents=True, exist_ok=False)
    spec.update(directory=str(root), created_utc=now())
    atomic_json(root / INPUTS, seals.seal(spec))
    checkpoint(
        root,
        dict(
            directory=str(root),
            status="prepared",
            error=None,
            duration_s=None,
            inputs_sha256=pin(root / INPUTS)["sha256"],
            budget=spec["budget"],
            **dict.fromkeys(COUNTERS, 0),
        ),
    )
    return root


def run(directory: str | Path) -> Path:
    root = Path(directory).resolve()
    state = inspect(root)
    if state["status"] != "prepared" or (root / "runner.claim.json").exists():
        raise ValueError("prepared recovery runs once; no replay/resume")
    spec = read_json(root / INPUTS)
    seals.check_sources(spec["source_bindings"])
    with (root / "runner.claim.json").open("xb") as stream:
        stream.write(canonical(dict(started_utc=now(), inputs_sha256=state["inputs_sha256"])))
    cfg = RecoveryConfig.model_validate(spec["config"])
    start = perf_counter()
    fits, arrays = spec["slots"], {}

    def persist_result() -> None:
        atomic_json(
            root / RESULT,
            seals.seal(
                clean(
                    dict(
                        schema_version="1.0.0",
                        study_id=cfg.study_id,
                        status=state["status"],
                        error=state["error"],
                        fits=fits,
                        counters={k: state[k] for k in COUNTERS},
                        duration_s=state["duration_s"],
                        scope=spec["scope"],
                        new_CPU_propagations=0,
                        new_source_generations=0,
                        noise_draws=0,
                        confidence_interval_computed=False,
                    )
                )
            ),
        )
        checkpoint(root, state)

    try:
        state["status"] = "running"
        persist_result()
        state["instrument_config_loads"] += 1
        base = load_general_spectrometer_config(spec["instrument_config"]).model
        if base.bad_pixel_indices:
            raise ValueError("changed native geometries require explicitly mapped bad pixels")
        state["parent_archive_loads"] += 1
        with np.load(Path(cfg.parent_directory) / sampling.ARRAYS, allow_pickle=False) as stored:
            saved = {k: stored[k].copy() for k in stored.files}
        centers = saved["line_centers_m"]
        basis_cache = {}
        observations = {o["observation_index"]: o for o in spec["observations"]}
        truth = {r["point_index"]: r for r in spec["truth_references"]}
        for slot in fits:
            oi = slot["observation_index"]
            observation = observations[oi]
            ci, gi = observation["condition_index"], observation["geometry_index"]
            prefix = f"case_{ci:03d}_"
            mask = saved[prefix + "fit_mask"]
            edges = saved[f"geometry_{gi:03d}_pixel_edges_m"]
            if (
                mask.dtype != np.bool_
                or mask.shape != (observation["pixel_count"],)
                or edges.shape != (observation["pixel_count"] + 1,)
            ):
                raise ValueError("native geometry and saved fit-mask mismatch")
            sigma = saved[prefix + "sigma_shot_read_ADC"][mask]
            key = prefix + (
                "line_counts" if observation["generator"] == "analytic_mean" else "CPU_counts"
            )
            y = saved[key][mask]
            arrays[f"observation_{oi:03d}_counts"] = y
            arrays[f"observation_{oi:03d}_sigma"] = sigma
            arrays[f"observation_{oi:03d}_pixel_centers_m"] = ((edges[:-1] + edges[1:]) / 2)[mask]
            if ci not in basis_cache:
                model = response_tilt_model(
                    replace(
                        base,
                        pixel_edges_m=edges,
                        exposure_s=observation["exposure_s"],
                        dark_rate_counts_s=0,
                    ),
                    cfg.known_response_tilt_fraction,
                )
                basis_cache[ci] = GaussianWidthBasis.from_model(
                    model, centers, np.flatnonzero(mask)
                )
            record = fit_widths(
                basis_cache[ci].matrix,
                y,
                sigma,
                slot["mode"],
                cfg.settings,
                known_ilsf_fwhm_m=cfg.known_ilsf_fwhm_nm * 1e-9,
            )
            arrays[f"fit_{slot['fit_index']:03d}_prediction"] = record.pop("predicted_counts")
            arrays[f"fit_{slot['fit_index']:03d}_residual"] = record.pop("weighted_residuals")
            slot.update(record)
            # Truth is consulted only after the truth-free optimizer returns.
            reference = truth[slot["point_index"]]
            if record["parameters_SI"] is not None:
                slot.update(
                    velocity_error_m_s=record["parameters_SI"][0] - reference["velocity_sigma_m_s"],
                    ilsf_error_nm=(record["parameters_SI"][1] - reference["ilsf_fwhm_m"]) * 1e9,
                )
            state["fits_completed"] += 1
            state["optimizer_attempts"] += len(record["attempts"])
            state["basis_calls"] += record["basis_calls"]
            persist_result()
        state["status"] = (
            "completed"
            if all(r["status"] == "interior_consistent" for r in fits)
            else "completed_with_retained_limits"
        )
        seals.check_sources(spec["source_bindings"])
    except Exception as error:
        state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    state["duration_s"] = perf_counter() - start
    state["runtime_environment"] = dict(
        python=platform.python_version(),
        numpy=version("numpy"),
        scipy=version("scipy"),
        pydantic=version("pydantic"),
    )
    if arrays:
        np.savez_compressed(root / ARRAYS, **arrays)
    persist_result()
    if state["status"].startswith("completed"):
        from arspectwin.infer.m1_dual_width_report import write_report

        try:
            write_report(root, spec, read_json(root / RESULT), arrays)
        except Exception as error:
            state.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    persist_result()
    return root
