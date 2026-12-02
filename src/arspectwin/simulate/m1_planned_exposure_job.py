"""Run-once detector jobs preserving the physics of a sealed CPU-derived mean spectrum."""

from __future__ import annotations

import csv
import os
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer.m1_velocity_exposure_run import scale_cpu_mean_and_sigma_counts
from arspectwin.infer.m1_velocity_noise_run import sample_saved_expectation
from arspectwin.instrument.config import load_general_spectrometer_config
from arspectwin.instrument.exposure_plan import plan_exposure_from_expected_counts
from arspectwin.learn.m1_frozen_predictor import canonical, digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel
from arspectwin.simulate import m1_saved_exposure_plan as planning
from arspectwin.simulate import m1_simulation_job as durable

METHOD = "durable_run_once_saved_cpu_mean_exposure"
SNAPSHOTS = ("request.yaml", "request.resolved.json", "instrument.snapshot.json", "reference.npz")


class PlannedExposureJobRequest(StrictModel):
    schema_version: Literal["1.0.0"]
    job_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    backend: Literal["saved_linear_cpu_mean_detector"]
    plan_directory: Path
    plan_manifest_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    source_exposure_directory: Path
    plan_row_index: int = Field(ge=0, le=511)
    exposure_s: float = Field(gt=0, allow_inf_nan=False)
    random_seed: int = Field(ge=0, le=2**32 - 1)
    noisy_replicates: int = Field(ge=0, le=8)
    noise_mode: Literal["shot_only", "shot_read"]
    plot_wavelength_bounds_m: tuple[float, float]
    focus_wavelength_bounds_m: tuple[float, float]

    @model_validator(mode="after")
    def ordered_bounds(self) -> PlannedExposureJobRequest:
        lo, hi = self.plot_wavelength_bounds_m
        a, b = self.focus_wavelength_bounds_m
        if not np.isfinite([lo, hi, a, b]).all() or not 0 < lo <= a < b <= hi:
            raise ValueError("positive finite focus bounds inside plot bounds required")
        return self


def resolved(request: PlannedExposureJobRequest, origin: Path) -> PlannedExposureJobRequest:
    return request.model_copy(
        update={
            key: (origin.parent / getattr(request, key)).resolve()
            for key in ("plan_directory", "source_exposure_directory")
        }
    )


def load_bound_plan(directory: Path, expected_sha256: str) -> dict[str, Any]:
    path = directory / planning.MANIFEST
    if pin(path)["sha256"] != expected_sha256:
        raise ValueError("plan manifest hash mismatch")
    parent = read_json(path)
    if (
        parent["schema_version"] != "1.0.0"
        or parent["status"] not in {"completed", "completed_with_retained_constraints_or_failures"}
        or parent["source_integrity_error"] is not None
        or parent["input_kind"] != "saved_stationary_linear_pre_ADC_means_including_dark"
    ):
        raise ValueError("completed source-bound linear-mean plan required")
    inputs.check_sources(parent["source_bindings"])
    for record in parent["outputs"]:
        output = Path(record["path"]).resolve()
        if output.parent != directory or pin(output)["sha256"] != record["sha256"]:
            raise ValueError("plan output identity/hash mismatch")
    return parent


def _source_context(parent: dict[str, Any], source: Path) -> dict[str, Any]:
    reference = source / "linear-scaled-means.npz"
    matches = [r for r in parent["source_bindings"] if Path(r["path"]).resolve() == reference]
    if len(matches) != 1 or pin(reference)["sha256"] != matches[0]["sha256"]:
        raise ValueError("requested mean source is not bound to this plan")
    context = planning._load_saved_context(source)
    spec = read_json(source / "velocity-exposure.inputs.json")
    request = read_json(Path(spec["task_directory"]) / "request.resolved.json")
    context["instrument_config"] = Path(request["instrument_config"])
    return context


def _verified_row(
    request: PlannedExposureJobRequest,
    parent: dict[str, Any],
    context: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    if request.plan_row_index >= len(parent["rows"]):
        raise ValueError("plan_row_index absent")
    row = parent["rows"][request.plan_row_index]
    if row["status"] != "ready" or row["error"] is not None or row["plan"] is None:
        raise ValueError("only ready plans can create executable tasks")
    plan = row["plan"]
    if (
        request.exposure_s != plan["selected_exposure_s"]
        or request.exposure_s not in (plan["eligible_exposures_s"])
    ):
        raise ValueError("requested exposure differs from selected eligible plan")
    source_rows = [r for r in context["source_rows"] if r["mean_index"] == row["mean_index"]]
    policies = [p for p in parent["config"]["policies"] if p["policy_id"] == row["policy_id"]]
    if len(source_rows) != 1 or len(policies) != 1:
        raise ValueError("unique source row and policy required")
    source_row = source_rows[0]
    if (
        source_row["status"] != "scaled"
        or source_row["exposure_s"] != row["reference_exposure_s"]
        or any(source_row[k] != row[k] for k in ("point_index", "source_observation_index"))
    ):
        raise ValueError("planning/source row identity mismatch")
    policy = planning.NamedExposurePolicy.model_validate(policies[0]).policy
    computed = plan_exposure_from_expected_counts(
        context["expected_linear_counts"][row["mean_index"]],
        reference_exposure_s=row["reference_exposure_s"],
        model=context["model"],
        signal_target_mask=context["signal_target_mask"],
        policy=policy,
    )
    if digest(asdict(computed)) != digest(plan):
        raise ValueError("planning replay differs from saved interval/candidates")
    forecast = next(c for c in plan["candidates"] if c["exposure_s"] == request.exposure_s)
    if not forecast["eligible"] or forecast["reason_codes"]:
        raise ValueError("selected forecast is not eligible")
    return row, source_row, forecast


def safe_output(root: Path, protected: list[Path]) -> None:
    workspace = Path(__file__).resolve().parents[3]
    protected = [
        *protected,
        *(
            workspace / p
            for p in (
                "src",
                "tests",
                "configs",
                "docs",
                "workflows",
                "data",
            )
        ),
    ]
    if root.exists() or root.is_symlink():
        raise FileExistsError("new independent output required; no overwrite")
    if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
        raise ValueError("output overlaps sources or implementation trees")
    if any(p.is_symlink() or p.is_junction() for p in root.parents):
        raise ValueError("output through symlink/junction is unsupported")


def submit_planned_exposure_job(request_path: str | Path, directory: str | Path) -> Path:
    """Freeze a faithful saved-spectrum request. Do not propagate, sample, fit or train."""
    origin, root = Path(request_path).resolve(), Path(directory).resolve()
    if root.exists():
        raise FileExistsError("refusing to overwrite planned exposure job")
    raw = origin.read_bytes()
    request = resolved(PlannedExposureJobRequest.model_validate(yaml.safe_load(raw)), origin)
    safe_output(root, [request.plan_directory, request.source_exposure_directory])
    parent = load_bound_plan(request.plan_directory, request.plan_manifest_sha256)
    context = _source_context(parent, request.source_exposure_directory)
    row, source_row, forecast = _verified_row(request, parent, context)
    loaded = load_general_spectrometer_config(context["instrument_config"])
    for lo, hi in (request.plot_wavelength_bounds_m, request.focus_wavelength_bounds_m):
        pixels = loaded.model.pixel_centers_m
        if (
            lo < loaded.model.pixel_edges_m[0]
            or hi > loaded.model.pixel_edges_m[-1]
            or not np.any((pixels >= lo) & (pixels <= hi))
        ):
            raise ValueError("display bounds outside native detector geometry")
    workspace = Path(__file__).resolve().parents[3]
    bindings = merge_sources(
        [
            *parent["source_bindings"],
            *parent["outputs"],
            pin(request.plan_directory / planning.MANIFEST),
            pin(loaded.path),
            pin(Path(__file__)),
            pin(workspace / "src/arspectwin/simulate/m1_exposure_job_bundle.py"),
            pin(workspace / "workflows/planned_exposure_jobs.py"),
        ]
    )
    inputs.check_sources(bindings)
    root.mkdir(parents=True, exist_ok=False)
    (root / "request.yaml").write_bytes(raw)
    (root / "request.resolved.json").write_bytes(canonical(request.model_dump(mode="json")))
    (root / "instrument.snapshot.json").write_bytes(
        canonical(loaded.config.model_dump(mode="json"))
    )
    np.savez(
        root / "reference.npz",
        expected_linear_counts=context["expected_linear_counts"][row["mean_index"]],
        signal_target_mask=context["signal_target_mask"],
    )
    slots = [
        dict(
            draw_index=i,
            noise_mode="off" if i == 0 else request.noise_mode,
            seed_entropy=[request.random_seed, 123, row["source_observation_index"], i],
            status="pending",
            error=None,
        )
        for i in range(1 + request.noisy_replicates)
    ]
    spec = dict(
        schema_version="1.0.0",
        method=METHOD,
        job_id=request.job_id,
        request_origin=str(origin),
        snapshot_hashes={p: pin(root / p)["sha256"] for p in SNAPSHOTS},
        source_bindings=bindings,
        reference_exposure_s=source_row["exposure_s"],
        source_identity=dict(
            mean_index=row["mean_index"],
            point_index=row["point_index"],
            source_observation_index=row["source_observation_index"],
            policy_id=row["policy_id"],
            width_law_inherited_without_reconstruction=True,
            data_kind="sealed_CPU_derived_unrounded_linear_mean_including_dark",
        ),
        forecast=forecast,
        sample_slots=slots,
        budgets=dict(
            scaled_mean_rows=1,
            noise_draws=request.noisy_replicates,
            CPU_propagations=0,
            fits=0,
            training=0,
        ),
        preparation_scientific_calls=dict(CPU_propagations=0, noise_draws=0, fits=0, training=0),
    )
    atomic_json(root / durable.SPEC_NAME, spec)
    durable._write_state(
        root,
        dict(
            schema_version="1.0.0",
            method=METHOD,
            job_id=request.job_id,
            status="queued",
            input_manifest_sha256=pin(root / durable.SPEC_NAME)["sha256"],
            history=[dict(status="queued", timestamp_utc=now())],
            duration_s=None,
            result=None,
            error=None,
            artifacts=[],
            sample_statuses=slots,
            counters=dict(
                scaled_mean_rows=0, noise_draws=0, CPU_propagations=0, fits=0, training=0
            ),
        ),
    )
    return root


def _load_spec(
    root: Path, state: dict[str, Any]
) -> tuple[dict[str, Any], PlannedExposureJobRequest]:
    if pin(root / durable.SPEC_NAME)["sha256"] != state["input_manifest_sha256"]:
        raise ValueError("job input manifest hash mismatch")
    spec = read_json(root / durable.SPEC_NAME)
    if (
        spec["method"] != METHOD
        or spec["job_id"] != state["job_id"]
        or set(spec["snapshot_hashes"]) != set(SNAPSHOTS)
    ):
        raise ValueError("planned job identity mismatch")
    for name, expected in spec["snapshot_hashes"].items():
        if pin(root / name)["sha256"] != expected:
            raise ValueError("planned job snapshot hash mismatch: " + name)
    request = resolved(
        PlannedExposureJobRequest.model_validate(
            yaml.safe_load((root / "request.yaml").read_bytes())
        ),
        Path(spec["request_origin"]),
    )
    if read_json(root / "request.resolved.json") != request.model_dump(mode="json"):
        raise ValueError("normalized request snapshot differs")
    return spec, request


def inspect_planned_exposure_job(directory: str | Path) -> dict[str, Any]:
    """Read state/snapshots/output index without re-running physics or external sources."""
    root = Path(directory).resolve()
    state = read_json(root / durable.STATE_NAME)
    if (
        state["method"] != METHOD
        or state["schema_version"] != "1.0.0"
        or state["status"] not in {"queued", "running", "completed", "failed"}
        or state["content_sha256"]
        != digest({k: v for k, v in state.items() if k != "content_sha256"})
    ):
        raise ValueError("planned job state identity/hash mismatch")
    spec, request = _load_spec(root, state)
    status = state["status"]
    history = ["queued"] + ([] if status == "queued" else ["running"])
    if status in {"completed", "failed"}:
        history.append(status)
    if [r["status"] for r in state["history"]] != history:
        raise ValueError("planned job lifecycle mismatch")
    if any(
        datetime.fromisoformat(r["timestamp_utc"]).utcoffset() != UTC.utcoffset(None)
        for r in state["history"]
    ):
        raise ValueError("UTC lifecycle timestamps required")
    if len(state["sample_statuses"]) != 1 + request.noisy_replicates:
        raise ValueError("sample status slots missing")
    if status != "queued":
        claim = read_json(root / durable.CLAIM_NAME)
        if (
            claim["job_id"] != state["job_id"]
            or type(claim["pid"]) is not int
            or claim["pid"] <= 0
            or claim["timestamp_utc"] != state["history"][1]["timestamp_utc"]
        ):
            raise ValueError("planned job claim mismatch")
    if status in {"queued", "running"}:
        if state["result"] is not None or state["error"] is not None or state["artifacts"]:
            raise ValueError("nonterminal job cannot claim final outcomes")
    else:
        if (
            state["duration_s"] is None
            or not np.isfinite(state["duration_s"])
            or state["duration_s"] < 0
            or state["artifacts"] != durable._inventory(root)
        ):
            raise ValueError("planned job terminal artifact/duration mismatch")
        if (status == "completed" and (state["result"] is None or state["error"] is not None)) or (
            status == "failed" and (state["result"] is not None or state["error"] is None)
        ):
            raise ValueError("planned job terminal result/error mismatch")
    if any(state["counters"][k] > spec["budgets"][k] for k in state["counters"]):
        raise ValueError("planned job budget exceeded")
    return state


def _execute(root: Path, spec: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    request = PlannedExposureJobRequest.model_validate(read_json(root / "request.resolved.json"))
    model = replace(
        load_general_spectrometer_config(root / "instrument.snapshot.json").model,
        exposure_s=request.exposure_s,
    )
    with np.load(root / "reference.npz", allow_pickle=False) as saved:
        reference = saved["expected_linear_counts"].copy()
        target_mask = saved["signal_target_mask"].copy()
    mean, sigma = scale_cpu_mean_and_sigma_counts(
        reference,
        model,
        spec["reference_exposure_s"],
        request.exposure_s,
    )
    state["counters"]["scaled_mean_rows"] += 1
    output = root / "outputs"
    output.mkdir(exist_ok=False)
    np.savez(output / "expected-counts.npz", expected_linear_counts=mean, sigma_counts=sigma)
    count = 1 + request.noisy_replicates
    arrays = dict(
        pixel_centers_m=model.pixel_centers_m.copy(),
        pixel_edges_m=model.pixel_edges_m.copy(),
        observed_counts=np.full((count, mean.size), np.nan),
        sigma_counts=np.repeat(sigma[np.newaxis, :], count, axis=0),
        usable_mask=np.zeros((count, mean.size), dtype=bool),
        exposure_s=np.full(count, request.exposure_s),
    )
    records = []
    trace: dict[str, Any] = {}
    for slot in state["sample_statuses"]:
        i = slot["draw_index"]
        try:
            sampled, status, message = sample_saved_expectation(
                mean,
                model,
                np.ones(mean.size, dtype=bool),
                slot["noise_mode"],
                slot["seed_entropy"],
                trace,
            )
            if sampled.shape != mean.shape or not np.isfinite(sampled).all():
                raise ValueError("invalid sampled detector geometry/counts")
            arrays["observed_counts"][i] = sampled
            if status == "ready":
                arrays["usable_mask"][i] = target_mask
            slot.update(
                status=status,
                error=None
                if status == "ready"
                else dict(
                    type="SaturationBlocked",
                    message=message,
                ),
            )
        except Exception as error:
            slot.update(
                status="sample_failed", error=dict(type=type(error).__name__, message=str(error))
            )
        finally:
            state["counters"]["noise_draws"] = trace.get("noise_draws", 0)
        records.append(
            dict(
                observation_id=f"draw-{i:03d}",
                status="ready" if slot["status"] == "ready" else "blocked",
                source_status=slot["status"],
                error_message=None if slot["error"] is None else str(slot["error"]),
                source_global_index=i,
            )
        )
        durable._write_state(root, state)
    inputs.write_observation_packet(
        output / "observations",
        packet_id=request.job_id,
        source_kind="simulation_development",
        wavelength_medium=model.wavelength_medium.value,
        arrays=arrays,
        records=records,
        source_bindings=[
            *spec["source_bindings"],
            pin(root / durable.SPEC_NAME),
            *(pin(root / p) for p in SNAPSHOTS),
        ],
    )
    summary = dict(
        job_id=request.job_id,
        exposure_s=request.exposure_s,
        source_identity=spec["source_identity"],
        sample_count=count,
        noise_draws=state["counters"]["noise_draws"],
        all_samples_ready=all(s["status"] == "ready" for s in state["sample_statuses"]),
        peak_expected_counts=float(np.max(mean)),
        expected_total_counts=float(np.sum(mean)),
        sample_rows=state["sample_statuses"],
        mean_origin="linear_scaling_of_saved_CPU_mean_not_new_CPU_transport",
        fresh_CPU_propagations=0,
        fresh_fits=0,
        training=0,
        inference_precision_validated=False,
    )
    atomic_json(output / "exposure-job.manifest.json", summary)
    with (output / "draws.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=["draw_index", "noise_mode", "seed_entropy", "status", "error"]
        )
        writer.writeheader()
        writer.writerows(state["sample_statuses"])
    render_planned_exposure_job(root)
    return summary


def run_planned_exposure_job(directory: str | Path) -> dict[str, Any]:
    """Explicit single execution; preserve failures/interruptions and reject rerun/resume."""
    root = Path(directory).resolve()
    state = inspect_planned_exposure_job(root)
    if state["status"] != "queued":
        raise ValueError("only a queued planned exposure job can run")
    claim = dict(job_id=state["job_id"], pid=os.getpid(), timestamp_utc=now())
    with (root / durable.CLAIM_NAME).open("xb") as stream:
        stream.write(canonical(claim))
        stream.flush()
        os.fsync(stream.fileno())
    start = perf_counter()
    state.update(status="running")
    state["history"].append(dict(status="running", timestamp_utc=claim["timestamp_utc"]))
    durable._write_state(root, state)
    try:
        spec, _ = _load_spec(root, state)
        inputs.check_sources(spec["source_bindings"])
        if (root / "outputs").exists():
            raise FileExistsError("planned job outputs already exist")
        summary = _execute(root, spec, state)
        _load_spec(root, state)
        inputs.check_sources(spec["source_bindings"])
        state.update(status="completed", result=summary)
    except BaseException as error:
        state.update(
            status="failed", result=None, error=dict(type=type(error).__name__, message=str(error))
        )
        for slot in state["sample_statuses"]:
            if slot["status"] == "pending":
                slot.update(status="job_blocked", error=state["error"])
        if not isinstance(error, Exception):
            raise
    finally:
        state["duration_s"] = perf_counter() - start
        state["artifacts"] = durable._inventory(root)
        state["history"].append(dict(status=state["status"], timestamp_utc=now()))
        durable._write_state(root, state)
    return state


def render_planned_exposure_job(root: Path) -> None:
    """Render native saved outputs, not a smooth intrinsic spectrum or inverse estimate."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    request = PlannedExposureJobRequest.model_validate(read_json(root / "request.resolved.json"))
    packet = inputs.load_observation_packet(root / "outputs/observations")
    summary = read_json(root / "outputs/exposure-job.manifest.json")
    model = load_general_spectrometer_config(root / "instrument.snapshot.json").model
    x = packet.arrays["pixel_centers_m"] * 1e9
    colors = ("#27618C", "#C16B2C", "#8B5868")
    with plt.rc_context(
        {
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.2,
        }
    ):
        fig, axes = plt.subplots(1, 2, figsize=(13, 4.3), layout="constrained")
        for ax, bounds, title in zip(
            axes,
            (request.plot_wavelength_bounds_m, request.focus_wavelength_bounds_m),
            ("Selected Ar I range", "Strong native-pixel peak"),
            strict=True,
        ):
            window = (x >= bounds[0] * 1e9) & (x <= bounds[1] * 1e9)
            for slot, observed in zip(
                summary["sample_rows"], packet.arrays["observed_counts"], strict=True
            ):
                i = slot["draw_index"]
                ax.plot(
                    x[window],
                    observed[window],
                    "-" if i == 0 else "o-",
                    ms=3,
                    lw=1.2,
                    color=colors[i % len(colors)],
                    label="Saved CPU mean scaled"
                    if i == 0
                    else f"Noise draw {i}: {slot['status']}",
                )
            ax.axhline(model.full_well_counts, color="#777777", ls=":", lw=1)
            ax.set(
                xlabel="Air wavelength (nm)"
                if model.wavelength_medium.value == "air"
                else "Vacuum wavelength (nm)",
                ylabel="Native counts",
                title=title,
            )
        handles, labels = axes[0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="outside upper center", ncol=3, fontsize=9)
        fig.suptitle(f"Planned exposure {request.exposure_s:g} s | saved-mean detector job", y=1.07)
        for suffix in ("png", "svg"):
            fig.savefig(
                root / "outputs" / f"exposure-spectrum.{suffix}",
                dpi=160,
                bbox_inches="tight",
                facecolor="white",
            )
        plt.close(fig)
    for lang in ("zh", "en"):
        heading = (
            "# 规划曝光的模拟光谱\n\n"
            if lang == "zh"
            else "# Simulated spectrum at planned exposure\n\n"
        )
        text = (
            "保存的CPU期望谱按曝光比线性缩放，保持源、展宽规律和仪器不变；不是新CPU整谱计算。"
            "噪声关闭行作为消融，含噪行使用既有泊松/读出/ADC过程。未进行反演或精度评估。\n\n"
            if lang == "zh"
            else "Saved CPU means were scaled linearly without changing source, "
            "width law or instrument; "
            "no new full CPU propagation. Noise-off is an ablation; noisy rows use existing "
            "shot/read/ADC sampling. No inverse fit or accuracy assessment.\n\n"
        )
        lines = [
            heading,
            text,
            f"Exposure: {request.exposure_s:g} s; "
            f"expected peak: {summary['peak_expected_counts']:.3f} counts.\n\n",
            "|Draw|Mode|Status|\n|---:|---|---|\n",
        ]
        for slot in summary["sample_rows"]:
            lines.append(f"|{slot['draw_index']}|{slot['noise_mode']}|{slot['status']}|\n")
        lines.append(
            "\n![Native spectrum](exposure-spectrum.png)\n\n"
            "[CSV](draws.csv) / [Manifest](exposure-job.manifest.json)\n"
        )
        (root / "outputs" / f"exposure-job.{lang}.md").write_text("".join(lines), encoding="utf-8")
