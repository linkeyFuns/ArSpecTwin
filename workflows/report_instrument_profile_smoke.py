"""Summarize explicitly selected saved instrument jobs; no spectra generation or inference."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.simulate.m1_instrument_job import validate_instrument_job
from arspectwin.simulate.m1_simulation_job import _canonical, inspect_m1_simulation_job

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def report(reference: Path, jobs: list[Path], output: Path) -> None:
    if any(
        output.resolve().is_relative_to(job.resolve())
        or job.resolve().is_relative_to(output.resolve())
        for job in [reference, *jobs]
    ):
        raise ValueError("smoke summary must not overlap frozen input jobs")
    if output.exists():
        raise FileExistsError("report directory exists; no overwrite")
    sources, rows, datasets = [], [], []
    for i, job in enumerate([reference, *jobs]):
        state = inspect_m1_simulation_job(job) if i == 0 else validate_instrument_job(job)
        if state["status"] != "completed" or not state["result"]["all_cases_ready"]:
            raise ValueError("explicit completed, all-ready smoke-test jobs required")
        manifest = job / "outputs/m1-operating-sweep.manifest.json"
        payload = json.loads(manifest.read_text("utf-8"))
        arrays_path = job / "outputs/m1-operating-sweep.npz"
        with np.load(arrays_path, allow_pickle=False) as saved:
            arrays = {key: saved[key] for key in saved.files}
        if payload["config"]["source_case_id"] != "control":
            raise ValueError("same source-bound control required for comparison")
        if datasets and payload["base_physical"] != datasets[0][0]["base_physical"]:
            raise ValueError("reference populations differ; not a controlled instrument comparison")
        label = (
            "Original / 8192 / 0.10 nm"
            if i == 0
            else (
                f"{payload['instrument_profile']['profile_id']} / "
                f"{payload['instrument_profile']['pixel_count']}"
            )
        )
        for path in (
            job / "job.state.json",
            job / "job.inputs.manifest.json",
            manifest,
            arrays_path,
        ):
            sources.append(dict(path=str(path.resolve()), sha256=file_sha256(path)))
        pixel = arrays["pixel_centers_m"]
        width_nm = float(pixel[1] - pixel[0]) * 1e9
        counts = arrays["cpu_expected_counts"][0]
        row = dict(
            label=label,
            job_id=state["job_id"],
            duration_s=state["duration_s"],
            pixel_count=len(pixel),
            pixel_width_m=width_nm * 1e-9,
            result=state["result"],
            coarse_fine_relative_l2=[c["coarse_fine_relative_l2"] for c in payload["case_records"]],
            exposure_scaling_max_relative_error=None,
        )
        if i > 0:
            reference_signal = (
                counts - payload["dark_rate_counts_s"] * (payload["case_records"][0]["exposure_s"])
            )
            requested_signal = arrays["cpu_expected_counts"][1] - (
                payload["dark_rate_counts_s"] * payload["case_records"][1]["exposure_s"]
            )
            ratio = (
                payload["case_records"][1]["exposure_s"]
                / (payload["case_records"][0]["exposure_s"])
            )
            error = float(
                np.max(np.abs(requested_signal - ratio * reference_signal))
                / np.max(np.abs(ratio * reference_signal))
            )
            row["exposure_scaling_max_relative_error"] = error
            if error > 1e-12:
                raise ValueError("linear exposure relationship failed the recorded 1e-12 tolerance")
        rows.append(row)
        datasets.append((payload, arrays, label))
    original = datasets[0][1]["cpu_expected_counts"][0]
    sampling = next(
        (p, a)
        for p, a, _ in datasets[1:]
        if p["instrument_profile"]["profile_id"] == "sampling-4096"
    )
    expected = original.reshape(4096, 2).sum(axis=1) - (
        datasets[0][0]["dark_rate_counts_s"] * datasets[0][0]["base_exposure_s"]
    )
    error = float(
        np.linalg.norm(sampling[1]["cpu_expected_counts"][0] - expected) / np.linalg.norm(expected)
    )
    if error > 1e-10:
        raise ValueError("8192-to-4096 pixel sum failed the recorded 1e-10 relative-L2 tolerance")
    output.mkdir(parents=True, exist_ok=False)
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.6), constrained_layout=True)
    for bounds, ax in zip(((749.5, 752.5), (763.0, 764.0)), axes, strict=True):
        for payload, arrays, label in datasets:
            pixel_nm = arrays["pixel_centers_m"] * 1e9
            width_nm = float(pixel_nm[1] - pixel_nm[0])
            rate_density = arrays["cpu_expected_counts"][0] / (
                payload["case_records"][0]["exposure_s"] * width_nm
            )
            mask = (pixel_nm >= bounds[0]) & (pixel_nm <= bounds[1])
            ax.plot(pixel_nm[mask], rate_density[mask], ".-", ms=3, lw=1.1, label=label)
        ax.set_xlim(*bounds)
        ax.set_xlabel("Air wavelength / nm")
        ax.set_ylabel("Bin-averaged count rate / (counts s$^{-1}$ nm$^{-1}$)")
        ax.grid(alpha=0.2)
    axes[0].legend(fontsize=7.5)
    fig.suptitle("Same Ar I source | CPU golden kernels | declared instrument assumptions")
    fig.savefig(output / "instrument-sampling-detail.png", dpi=170)
    plt.close(fig)
    sources.append(dict(path=str(Path(__file__).resolve()), sha256=file_sha256(__file__)))
    payload: dict[str, Any] = dict(
        schema_version="1.0.0",
        method="saved_instrument_profile_smoke_summary",
        source_bindings=sources,
        jobs=rows,
        sampling_8192_to_4096_relative_l2=error,
        sampling_relative_l2_tolerance=1e-10,
        exposure_max_relative_tolerance=1e-12,
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
        plot_semantics=(
            "Saved ideal reference counts divided by exposure and native pixel width; "
            "adjacent native pixels connected, no fit/interpolation/rescaling to peak"
        ),
        scope=(
            "Selected Ar I M1 assumptions only; excitation temperature is not electron temperature"
        ),
        output_hashes={
            "instrument-sampling-detail.png": file_sha256(output / "instrument-sampling-detail.png")
        },
    )
    (output / "instrument-profile-smoke.manifest.json").write_bytes(_canonical(payload) + b"\n")
    print(json.dumps({"jobs": rows, "sampling_relative_l2": error}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--job", required=True, type=Path, action="append")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report(args.reference, args.job, args.output)
