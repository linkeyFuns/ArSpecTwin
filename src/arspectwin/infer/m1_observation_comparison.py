"""Paired multi-instrument diagnostics from saved observations, never a new fit."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.infer import m1_observation_inputs as inputs
from arspectwin.infer import m1_observation_task as task
from arspectwin.infer.m1_observation_workbench import ObservationWorkbench
from arspectwin.simulate.m1_simulation_job import _canonical

PROTOCOL_FIELDS = (
    "atomic_snapshot",
    "line_selection",
    "preview_config",
    "fit_wavelength_bounds_m",
    "lower_parameters_SI",
    "upper_parameters_SI",
    "initial_bound_fractions",
    "fit_arms",
    "fixed_shapes",
    "relative_solution_tolerance",
    "minimum_fit_pixels",
)
OBJECTIVE_RTOL = 1e-10
OBJECTIVE_ATOL = 1e-8


def common_protocol(configs: list[dict[str, Any]]) -> dict[str, Any]:
    if not configs:
        raise ValueError("at least one declared protocol required")
    first = {k: configs[0][k] for k in PROTOCOL_FIELDS}
    if any({k: c[k] for k in PROTOCOL_FIELDS} != first for c in configs[1:]):
        raise ValueError("shared fit protocol mismatch; comparison cannot retune requests")
    return first


def summarize_arm(arm: dict[str, Any]) -> dict[str, Any]:
    row = arm["record"]
    residual = np.asarray(arm["weighted_residual"], dtype=np.float64)
    valid = np.isfinite(residual)
    n = int(valid.sum())
    chi = (
        float(residual[valid] @ residual[valid])
        if n and row["estimated_physical"] is not None
        else None
    )
    saved = row["data_chi_square"]
    if (chi is None) != (saved is None) or (
        chi is not None and not np.isclose(chi, saved, rtol=OBJECTIVE_RTOL, atol=OBJECTIVE_ATOL)
    ):
        raise ValueError("saved residual objective mismatch")
    return dict(
        record=row,
        parameter_is_fixed=arm["parameter_is_fixed"],
        valid_residual_pixel_count=n,
        replay_data_chi_square=chi,
        data_chi_square_per_valid_pixel=chi / n if chi is not None else None,
        weighted_residual_rms=float(np.sqrt(chi / n)) if chi is not None else None,
    )


def summarize_tasks(
    app: ObservationWorkbench, identifiers: list[str]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Single saved observation per distinct instrument, paired using source metadata only."""
    if not 2 <= len(identifiers) <= 16 or len(set(identifiers)) != len(identifiers):
        raise ValueError("two to sixteen unique saved task identifiers required")
    bindings = dict(app.bindings)
    bindings[str(Path(__file__).resolve())] = file_sha256(Path(__file__))
    workflow = Path(__file__).resolve().parents[3] / "workflows/report_observation_comparison.py"
    bindings[str(workflow)] = file_sha256(workflow)
    summaries, spectra, configs, groups = [], [], [], []
    for identifier in identifiers:
        state = app.status(identifier)
        result = app.results(identifier)
        root = app.job_root(identifier)
        packet = inputs.load_observation_packet(root)
        if (
            len(packet.manifest.records) != 1
            or packet.manifest.source_kind != "simulation_development"
        ):
            raise ValueError(
                "paired development report requires one frozen simulation observation per task"
            )
        observation = packet.manifest.records[0]
        source = next(
            b.path for b in packet.manifest.source_bindings if b.role == "source_manifest"
        )
        metadata = json.loads(source.read_bytes())
        # Deliberately access only grouping/split/status metadata, not parameter fields.
        rows = [
            r
            for r in metadata["sample_records"]
            if r["arm"] == metadata["config"]["fit_arms"][0]
            and r["profile_id"] == observation.source_profile_id
            and r["global_sample_index"] == observation.source_global_index
        ]
        if len(rows) != 1 or rows[0]["status"] == "excluded_noise_off_reference":
            raise ValueError("unique noisy source observation required; no reference substitution")
        groups.append((str(source), rows[0]["source_physical_group"], rows[0]["frozen_split"]))
        configs.append(result["config"])
        spec = app.spectrum(identifier, 0)
        spectra.append(spec)
        edges = np.asarray(spec["pixel_edges_m"])
        instrument = task._load_instrument(Path(result["config"]["instrument_config"]))
        task._geometry(
            task.ObservationTaskRequest.model_validate(result["config"]), packet, instrument
        )
        arms = {name: summarize_arm(arm) for name, arm in spec["arms"].items()}
        admission = json.loads((root / task.ADMISSION).read_bytes())
        summaries.append(
            dict(
                task_alias=identifier,
                task_id=result["task_id"],
                task_directory=str(root),
                read_only_at_workbench=state["read_only"],
                status=state["status"],
                observation=observation.model_dump(mode="json"),
                native_pixel_count=int(edges.size - 1),
                detector_wavelength_bounds_m=[float(edges[0]), float(edges[-1])],
                native_pixel_width_bounds_m=[
                    float(np.diff(edges).min()),
                    float(np.diff(edges).max()),
                ],
                instrument_config=result["config"]["instrument_config"],
                instrument_config_sha256=file_sha256(Path(result["config"]["instrument_config"])),
                exposure_s=spec["exposure_s"],
                arms=arms,
                duration_s=state["duration_s"],
                cpu_count_complete=state["cpu_count_complete"],
                new_cpu_propagation_count=state["new_cpu_propagation_count"],
                optimizer_attempt_count=state["optimizer_attempt_count"],
                new_noise_draw_count=state["new_noise_draw_count"],
                backend_admission=admission,
                result_manifest_sha256=file_sha256(root / task.RESULT),
            )
        )
        for name in (task.STATE, *state["output_hashes"]):
            bindings[str((root / name).resolve())] = file_sha256(root / name)
        source_bindings = json.loads((root / task.SPEC).read_bytes())["source_bindings"]
        for binding in source_bindings:
            key, digest = binding["path"], binding["sha256"]
            if key in bindings and bindings[key] != digest:
                raise ValueError("inconsistent source identity")
            bindings[key] = digest
    if len(set(groups)) != 1:
        raise ValueError("same frozen source, physical group and split required")
    if len({r["observation"]["source_profile_id"] for r in summaries}) != len(summaries):
        raise ValueError("distinct instrument profiles required")
    payload = dict(
        schema_version="1.0.0",
        method="read_only_paired_native_observation_diagnostics",
        source_physical_group=groups[0][1],
        source_split=groups[0][2],
        shared_protocol=common_protocol(configs),
        tasks=summaries,
        target_names=list(task.TARGET_NAMES),
        target_units=list(task.TARGET_UNITS),
        truth_policy="no_parameter_truth_access_no_truth_scoring_no_new_fit",
        diagnostic_policy="chi_square_per_pixel_is_not_reduced_chi_square_or_accuracy",
        report_cpu_propagation_count=0,
        report_optimizer_attempt_count=0,
        objective_replay_tolerance=dict(rtol=OBJECTIVE_RTOL, atol=OBJECTIVE_ATOL),
        source_bindings=[
            dict(path=p, sha256=h, role="comparison_input") for p, h in sorted(bindings.items())
        ],
    )
    inputs.check_sources(payload["source_bindings"])
    return payload, spectra


def _plot(root: Path, payload: dict[str, Any], spectra: list[dict[str, Any]]) -> None:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    with plt.rc_context({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False}):
        fig, axes = plt.subplots(len(spectra), 2, figsize=(13.5, 3.3 * len(spectra)), squeeze=False)
        for i, (row, spec) in enumerate(zip(payload["tasks"], spectra, strict=True)):
            x = np.asarray(spec["pixel_centers_m"]) * 1e9
            edges = np.asarray(spec["pixel_edges_m"]) * 1e9
            axes[i, 0].stairs(
                np.asarray(spec["observed_counts"]) / spec["exposure_s"],
                edges,
                color="#64748b",
                label="Saved observation",
                linewidth=0.9,
            )
            for name, color in (("joint_shapes", "#2563eb"), ("fixed_shapes", "#8b5cf6")):
                if name not in spec["arms"]:
                    continue
                arm = spec["arms"][name]
                axes[i, 0].stairs(
                    np.asarray(arm["predicted_counts"], dtype=float) / spec["exposure_s"],
                    edges,
                    color=color,
                    linewidth=1.1,
                    label=name,
                )
                axes[i, 1].plot(
                    x,
                    np.asarray(arm["weighted_residual"], dtype=float),
                    ".",
                    color=color,
                    markersize=1.6,
                    alpha=0.6,
                    label=name,
                )
            axes[i, 0].set_ylabel("Native pixel count rate / s$^{-1}$")
            axes[i, 1].set_ylabel("(prediction - observation) / sigma")
            axes[i, 1].axhline(0, color="#94a3b8", linewidth=0.7)
            for ax in axes[i]:
                ax.set_xlim(650, 950)
                ax.set_xlabel("Air wavelength / nm")
                ax.grid(alpha=0.15)
            axes[i, 0].set_title(
                f"{row['observation']['source_profile_id']} | "
                f"{row['native_pixel_count']} native pixels",
                loc="left",
            )
            axes[i, 1].set_title("Saved masked residuals; no interpolation or new fit", loc="left")
        axes[0, 0].legend(fontsize=8)
        fig.suptitle(
            "Paired instrument observations / independent native grids",
            color="#142b49",
            fontsize=15,
        )
        fig.tight_layout(rect=(0, 0.035, 1, 0.95))
        fig.text(
            0.02,
            0.01,
            "Count rates are per native pixel, not spectral density. "
            "Different pixel widths and ILSF: no accuracy ranking.",
            fontsize=9,
        )
        fig.savefig(root / "native-instrument-comparison.png", dpi=150)
        plt.close(fig)


def _report(payload: dict[str, Any], chinese: bool) -> str:
    title = "多仪器原生观测对照" if chinese else "Paired native observation comparison"
    warning = (
        "同一冻结物理组；不读取参数真值，不重拟合。χ²/像素只是残差诊断，不是约化 χ²或参数准确率。"
        if chinese
        else "One frozen physical group; no parameter truth access or refit. "
        "Chi-square per pixel is a residual diagnostic, "
        "not reduced chi-square or parameter accuracy."
    )
    lines = [
        "# " + title,
        "",
        warning,
        "",
        "![原生网格与保存残差 / Native grids](native-instrument-comparison.png)",
        "",
        (
            "| 仪器 | 像素数 | 方案 | 状态 | 拟合像素 | χ² | χ² / 有效像素 | 残差 RMS |"
            if chinese
            else "| Instrument | Pixels | Arm | Status | Fitted pixels | χ² | "
            "χ² / valid pixel | RMS |"
        ),
        "|---|---:|---|---|---:|---:|---:|---:|",
    ]
    for item in payload["tasks"]:
        for name, arm in item["arms"].items():
            r = arm["record"]

            def fmt(value: float | None) -> str:
                return "—" if value is None else f"{value:.6g}"

            lines.append(
                f"| {item['observation']['source_profile_id']} | {item['native_pixel_count']} | "
                f"{name} | {r['status']} | {r['fit_pixel_count']} | "
                f"{fmt(arm['replay_data_chi_square'])} | "
                f"{fmt(arm['data_chi_square_per_valid_pixel'])} | "
                f"{fmt(arm['weighted_residual_rms'])} |"
            )
    lines += [
        "",
        "## SI 参数估计" if chinese else "## SI estimates",
        "",
        "激发温度不是电子温度。"
        if chinese
        else "Excitation temperature is not electron temperature.",
        "",
        "| Instrument / arm | " + " | ".join(payload["target_names"]) + " |",
        "|---|" + "---:|" * 6,
    ]
    for item in payload["tasks"]:
        for name, arm in item["arms"].items():
            values = arm["record"]["estimated_physical"]
            cells = (
                ["—"] * 6
                if values is None
                else [
                    f"{value:.8g}" + (" [fixed]" if fixed else "")
                    for value, fixed in zip(values, arm["parameter_is_fixed"], strict=True)
                ]
            )
            lines.append(
                f"| {item['observation']['source_profile_id']} / {name} | "
                + " | ".join(cells)
                + " |"
            )
    lines += [
        "",
        ("SI 单位：" if chinese else "SI units: ") + ", ".join(payload["target_units"]),
        "",
        (
            "来源哈希、后端入场检查、失败／边界记录及原任务路径："
            "[comparison.manifest.json](comparison.manifest.json)。"
            if chinese
            else "All source hashes, admission checks, failure/boundary records "
            "and original task paths: "
            "[comparison.manifest.json](comparison.manifest.json)."
        ),
        "",
    ]
    return "\n".join(lines)


def write_comparison(
    config_path: str | Path, identifiers: list[str], directory: str | Path
) -> Path:
    app = ObservationWorkbench(config_path)
    output = Path(directory).absolute()
    if any(p.is_symlink() for p in (output, *output.parents)):
        raise ValueError("comparison output symlink forbidden")
    output = output.resolve()
    protected = [
        app.workspace,
        Path(__file__).resolve().parents[1],
        Path(__file__).resolve().parents[3] / "workflows",
        *(p.directory for p in app.packets.values()),
        *app.saved.values(),
        *(
            b.path.parent
            for p in app.packets.values()
            for b in p.manifest.source_bindings
            if b.role in {"native_observation_source", "source_manifest", "source_state"}
        ),
    ]
    if any(output.is_relative_to(p) or p.is_relative_to(output) for p in protected):
        raise ValueError("comparison output must stay outside frozen inputs and task workspaces")
    if output.exists():
        raise FileExistsError("refusing to overwrite comparison")
    payload, spectra = summarize_tasks(app, identifiers)
    output.mkdir(parents=True, exist_ok=False)
    _plot(output, payload, spectra)
    for chinese, suffix in ((True, "zh"), (False, "en")):
        (output / f"comparison.{suffix}.md").write_text(_report(payload, chinese), encoding="utf-8")
    inputs.check_sources(payload["source_bindings"])
    payload["output_hashes"] = {p.name: file_sha256(p) for p in sorted(output.iterdir())}
    (output / "comparison.manifest.json").write_bytes(_canonical(payload) + b"\n")
    return output
