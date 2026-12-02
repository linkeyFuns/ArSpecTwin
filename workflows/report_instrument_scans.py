"""Read explicitly selected saved scans and plot native pixels; no forward generation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.simulate.m1_instrument_scan import MANIFEST, STATE, validate_instrument_scan
from arspectwin.simulate.m1_simulation_job import _canonical

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def report(scans: list[Path], output: Path) -> dict[str, Any]:
    if output.exists():
        raise FileExistsError("report directory exists; no overwrite")
    roots = [root.resolve() for root in scans]
    if len(set(roots)) != len(roots) or any(
        output.resolve().is_relative_to(root.parent) or root.parent.is_relative_to(output.resolve())
        for root in roots
    ):
        raise ValueError("distinct scans and an independent report directory required")
    datasets: list[tuple[dict[str, Any], dict[str, Any], np.ndarray, np.ndarray]] = []
    sources: list[dict[str, str]] = []
    summaries: list[dict[str, Any]] = []
    for root in roots:
        validate_instrument_scan(root)
        payload = json.loads((root / MANIFEST).read_text("utf-8"))
        core_path = root.parent / "outputs/m1-operating-sweep.manifest.json"
        core = json.loads(core_path.read_text("utf-8"))
        job_state = json.loads((root.parent / "job.state.json").read_text("utf-8"))
        arrays_path = root.parent / "outputs/m1-operating-sweep.npz"
        with np.load(arrays_path, allow_pickle=False) as saved:
            x = saved["pixel_centers_m"].copy()
            counts = saved["cpu_expected_counts"].copy()
        if datasets and (
            core["base_physical"] != datasets[0][1]["base_physical"]
            or payload["line_inventory"] != datasets[0][0]["line_inventory"]
            or payload["atomic_sources"] != datasets[0][0]["atomic_sources"]
        ):
            raise ValueError("saved scans have different physical/atomic reference contexts")
        if core["config"]["source_case_id"] != "control":
            raise ValueError("source-bound control required")
        ideal = [r for r in payload["records"] if r["kind"] == "cpu_ideal"]
        focus = min(payload["line_inventory"], key=lambda r: abs(r["wavelength_m"] - 751.4652e-9))
        focus_rows = [r for r in ideal if r["transition_id"] == focus["transition_id"]]
        summaries.append(
            dict(
                profile_id=payload["profile_id"],
                axis=payload["axis"],
                job_id=payload["job_id"],
                job_directory=payload["job_directory"],
                instrument=payload["instrument_profile"],
                case_count=len(payload["case_records"]),
                sample_count=len(payload["sample_records"]),
                window_count=len(payload["records"]),
                window_status_counts=payload["window_status_counts"],
                cpu_duration_s=job_state["duration_s"],
                generation_result=job_state["result"],
                coarse_fine_relative_l2_max=max(
                    r["coarse_fine_relative_l2"] for r in core["case_records"]
                ),
                exposure_rate_max_absolute_ratio_error=(
                    max(abs(r["reference_rate_ratio"] - 1) for r in ideal)
                    if payload["axis"] == "exposure"
                    and all(r["ratio_status"] == "ready" for r in ideal)
                    else None
                ),
                focus_transition=focus,
                focus_native_windows=focus_rows,
                ideal_rate_ratios=[
                    dict(
                        case_id=r["case_id"],
                        transition_id=r["transition_id"],
                        ratio=r["reference_rate_ratio"],
                        status=r["ratio_status"],
                    )
                    for r in ideal
                ],
            )
        )
        datasets.append((payload, core, x, counts))
        for path in (
            root / MANIFEST,
            root / STATE,
            core_path,
            arrays_path,
            root.parent / "job.state.json",
        ):
            sources.append(dict(path=str(path), sha256=file_sha256(path)))
    exposure = [d for d in datasets if d[0]["axis"] == "exposure"]
    column = [d for d in datasets if d[0]["axis"] == "column_density"]
    if len(exposure) != 3 or len(column) != 1:
        raise ValueError(
            "three exposure scans and one column-density scan required for this report"
        )
    output.mkdir(parents=True, exist_ok=False)
    colors = ["#275879", "#aa7837", "#657782"]
    with plt.rc_context({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False}):
        fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
        for index, (color, (p, _core, x, counts)) in enumerate(zip(colors, exposure, strict=True)):
            width_nm = float(np.diff(x)[0]) * 1e9
            rate = counts[0] / p["case_records"][0]["exposure_s"] / width_nm
            selected = (x >= 750.5e-9) & (x <= 752.3e-9)
            axes[0, 0].step(
                x[selected] * 1e9, rate[selected], where="mid", color=color, label=p["profile_id"]
            )
            focus = min(p["line_inventory"], key=lambda r: abs(r["wavelength_m"] - 751.4652e-9))
            row = next(
                r
                for r in p["records"]
                if r["kind"] == "cpu_ideal"
                and r["case_id"] == "reference"
                and r["transition_id"] == focus["transition_id"]
            )
            axes[0, 1].plot(
                [row["native_lower_m"] * 1e9, row["native_upper_m"] * 1e9],
                [index, index],
                color=color,
                marker="|",
                markersize=13,
                linewidth=4,
            )
            axes[0, 1].text(
                row["native_lower_m"] * 1e9,
                index + 0.16,
                f"{p['profile_id']}: {row['pixel_count']} pixels",
                color=color,
            )
        focus_m = min(
            exposure[0][0]["line_inventory"], key=lambda r: abs(r["wavelength_m"] - 751.4652e-9)
        )["wavelength_m"]
        axes[0, 1].axvline(focus_m * 1e9 - 0.45, color="#333333", linestyle="--", linewidth=1)
        axes[0, 1].axvline(
            focus_m * 1e9 + 0.45,
            color="#333333",
            linestyle="--",
            linewidth=1,
            label="Requested bounds (center +/- 0.45 nm)",
        )
        axes[0, 1].set_ylim(-0.4, 2.6)
        axes[0, 1].set_yticks([])
        p, core, x, counts = column[0]
        width_nm = float(np.diff(x)[0]) * 1e9
        for i, case in enumerate(p["case_records"]):
            selected = (x >= 750.5e-9) & (x <= 752.3e-9)
            axes[1, 0].step(
                x[selected] * 1e9,
                counts[i, selected] / case["exposure_s"] / width_nm,
                where="mid",
                color=colors[i],
                label=case["case_id"],
            )
            if case["case_id"] != "reference":
                rows = [
                    r
                    for r in p["records"]
                    if r["kind"] == "cpu_ideal" and r["case_id"] == case["case_id"]
                ]
                axes[1, 1].plot(
                    [r["wavelength_m"] * 1e9 for r in rows],
                    [
                        np.nan if r["reference_rate_ratio"] is None else r["reference_rate_ratio"]
                        for r in rows
                    ],
                    marker="o",
                    color=colors[i],
                    label=case["case_id"],
                )
        axes[0, 0].set_title("A. Same source, different native detector grids")
        axes[0, 1].set_title("B. Effective whole-pixel window edges")
        axes[1, 0].set_title("C. Narrow-band column-scale scan (0.5 / 1 / 1.5)")
        axes[1, 1].set_title("D. Total-window response, not isolated-line radiance")
        for ax in axes.flat:
            ax.set_xlabel("Air wavelength / nm")
            ax.grid(alpha=0.15)
            ax.legend(fontsize=8)
        for ax in (axes[0, 0], axes[1, 0]):
            ax.set_ylabel("CPU counts / s / nm")
        axes[1, 1].set_ylabel("Count-rate ratio to same-instrument reference")
        axes[1, 1].axhline(1, color="#333333", linewidth=0.8, linestyle="--")
        fig.suptitle(
            "ArSpecTwin | saved instrument-bound scans | no fit or resampling", fontsize=12
        )
        fig.savefig(output / "instrument-scans.png", dpi=160)
        plt.close(fig)
    sources.append(dict(path=str(Path(__file__).resolve()), sha256=file_sha256(__file__)))
    for source in sources:
        if file_sha256(source["path"]) != source["sha256"]:
            raise ValueError("report source changed during reading")
    result = dict(
        schema_version="1.0.0",
        method="saved_instrument_scan_summary_without_generation",
        scans=summaries,
        case_count=sum(r["case_count"] for r in summaries),
        sample_count=sum(r["sample_count"] for r in summaries),
        window_count=sum(r["window_count"] for r in summaries),
        recorded_tolerances=dict(coarse_fine_relative_l2=1e-3, exposure_rate_ratio_absolute=1e-12),
        source_bindings=sources,
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
        figure_sha256=file_sha256(output / "instrument-scans.png"),
        scope="Native whole pixels; continuum/dark included; no calibrated radiance or Te claim",
    )
    (output / "summary.manifest.json").write_bytes(_canonical(result) + b"\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scans", nargs="+", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = report(args.scans, args.output)
    print(
        json.dumps(
            {k: result[k] for k in ("case_count", "sample_count", "window_count")}, sort_keys=True
        )
    )
