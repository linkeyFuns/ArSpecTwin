"""Figures and summary from a saved shared design; never generate spectra or fit."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_instrument as native
from arspectwin.simulate import m1_shared_design as shared
from arspectwin.simulate import m1_simulation_job as durable

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLORS = ["#374151", "#25577E", "#B17638", "#4F7768", "#795878"]


def report(plan_directory: Path, output: Path) -> dict[str, Any]:
    root, destination = plan_directory.resolve(), output.resolve()
    if destination == root or destination.is_relative_to(root) or root.is_relative_to(destination):
        raise ValueError("report must not overlap the frozen plan")
    if destination.exists():
        raise FileExistsError("refusing to overwrite shared-design report")
    state = shared.validate_shared_design(root)
    if state["status"] not in {"completed", "completed_with_failures"}:
        raise ValueError("recorded terminal shared design with dataset required")
    plan = durable._read(root / shared.MANIFEST)
    dataset = durable._read(root / "dataset" / native.MANIFEST)
    sources = [
        dict(path=str(root / row["path"]), sha256=row["sha256"]) for row in state["artifacts"]
    ]
    sources.extend(
        [
            dict(path=str(root / shared.STATE), sha256=file_sha256(root / shared.STATE)),
            dict(path=str(Path(__file__).resolve()), sha256=file_sha256(__file__)),
        ]
    )
    sources.extend(dict(path=r["path"], sha256=r["sha256"]) for r in plan["source_bindings"])
    sources = list({(r["path"], r["sha256"]): r for r in sources}.values())
    cases = plan["case_design"]
    names = [r["case_id"] for r in cases]
    profile_data = []
    for profile in plan["profiles"]:
        domain = next(r for r in dataset["domains"] if r["profile_id"] == profile["profile_id"])
        with np.load(root / "dataset" / domain["array_file"], allow_pickle=False) as saved:
            arrays = {key: saved[key] for key in saved.files}
        rows = [r for r in dataset["sample_records"] if r["profile_id"] == profile["profile_id"]]
        noiseless = [r for r in rows if r["noise_mode"] == "off"]
        if [r["case_id"] for r in noiseless] != names:
            raise ValueError("saved profile case order differs from frozen design")
        profile_data.append((profile, arrays, noiseless))
    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.facecolor": "white",
        }
    )
    destination.mkdir(parents=True, exist_ok=False)
    values = np.asarray([r["targets_SI"] for r in cases])
    exposures = np.asarray([r["exposure_s"] for r in plan["profiles"][0]["cases"]])
    values = np.column_stack([values, exposures])
    units = ["K", "m^-2", "m", "W m^-2 sr^-1 m^-1", "1", "1", "s"]
    labels = [
        "Excitation temperature / kK",
        "Upper-state column / 1e10 m$^{-2}$",
        "Intrinsic Gaussian sigma / nm",
        "Source background / $10^4$\nW m$^{-2}$ sr$^{-1}$ m$^{-1}$",
        "Response tilt / fraction",
        "Background slope / fraction",
        "Exposure / s",
    ]
    scales = np.asarray([1e3, 1e10, 1e-9, 1e4, 1, 1, 1])
    ranges = plan["joint_design"]["config"]["parameter_ranges"]
    fig, axes = plt.subplots(2, 4, figsize=(14, 6.5), constrained_layout=True)
    for column, ax in enumerate(axes.flat):
        if column == 7:
            ax.axis("off")
            ax.text(
                0.04,
                0.94,
                "Shared truth; separate native detectors\n\n"
                "4 Sobol points + fixed reference\n3 train groups / 1 validation / 1 test\n"
                "(reference belongs to train)\n\n"
                "Shading: declared assumption interval\n"
                "Points: implemented simulation truth\n"
                "Not a measured population or benchmark",
                va="top",
                transform=ax.transAxes,
                linespacing=1.6,
            )
            continue
        lo, hi = ranges[column]["lower"] / scales[column], ranges[column]["upper"] / scales[column]
        ax.axhspan(lo, hi, color="#E5EBF0", alpha=0.8)
        for index in range(len(cases)):
            ax.scatter(
                index,
                values[index, column] / scales[column],
                color=COLORS[index % 5],
                marker="s" if index == 0 else "o",
                s=40,
                zorder=3,
            )
        ax.set_title(labels[column], loc="left", fontsize=10)
        ax.set_xticks(
            range(len(cases)), ["Ref", "J0", "J1", "J2", "J3"] if len(cases) == 5 else names
        )
        ax.grid(axis="y", alpha=0.25)
    fig.suptitle("Shared multi-instrument condition design | simulation assumptions", fontsize=14)
    fig.savefig(destination / "condition-coverage.png", dpi=180)
    plt.close(fig)

    fig, axes = plt.subplots(
        len(profile_data),
        2,
        figsize=(14, 3.2 * len(profile_data)),
        constrained_layout=True,
        squeeze=False,
    )
    for pi, (profile, arrays, rows) in enumerate(profile_data):
        pixel_nm = arrays["pixel_centers_m"] * 1e9
        instrument = profile["instrument"]
        for column, bounds in enumerate(((650.0, 950.0), (749.5, 752.5))):
            ax = axes[pi, column]
            inside = (pixel_nm >= bounds[0]) & (pixel_nm <= bounds[1])
            for index, row in enumerate(rows):
                local = row["domain_row_index"]
                rate = arrays["cpu_expected_counts"][local] / row["exposure_s"]
                ax.step(
                    pixel_nm[inside],
                    rate[inside],
                    where="mid",
                    color=COLORS[index % 5],
                    linewidth=1.0,
                    label=names[index],
                )
                if column == 1:
                    ax.plot(pixel_nm[inside], rate[inside], ".", color=COLORS[index % 5], ms=3)
            ax.set_title(
                f"{profile['profile_id']} | {instrument['pixel_count']} pixels | "
                f"ILSF {instrument['ilsf_fwhm_m'][0] * 1e9:.2f} nm",
                loc="left",
            )
            ax.set_xlabel("Air wavelength / nm")
            ax.set_ylabel("Expected counts per pixel / s")
            ax.set_xlim(bounds)
            ax.grid(alpha=0.22)
    axes[0, 0].legend(ncol=3, fontsize=8)
    fig.suptitle(
        "Saved CPU expected spectra | native pixels; exposure-normalized; dark included\n"
        "Different pixel widths/ILSFs change counts per pixel; no interpolation",
        fontsize=13,
    )
    fig.savefig(destination / "native-spectra.png", dpi=180)
    plt.close(fig)

    summaries = []
    for profile, _, rows in profile_data:
        saved_cases = [
            r for r in dataset["case_records"] if r["profile_id"] == profile["profile_id"]
        ]
        summaries.append(
            dict(
                profile_id=profile["profile_id"],
                pixel_count=profile["instrument"]["pixel_count"],
                pixel_width_m=profile["instrument"]["pixel_width_m"],
                case_statuses=[r["status"] for r in saved_cases],
                coarse_fine_relative_l2=[r.get("coarse_fine_relative_l2") for r in saved_cases],
                peak_expected_counts=[r.get("peak_expected_counts") for r in saved_cases],
                expected_spectrum_count=len(rows),
            )
        )
    fig, ax = plt.subplots(figsize=(10, 4.4), constrained_layout=True)
    x = np.arange(len(cases))
    for index, row in enumerate(summaries):
        y = [float(v) if v is not None else np.nan for v in row["coarse_fine_relative_l2"]]
        ax.bar(
            x + (index - (len(summaries) - 1) / 2) * 0.22,
            y,
            width=0.22,
            color=COLORS[index + 1],
            label=row["profile_id"],
        )
    ax.axhline(
        plan["joint_design"]["config"]["grid_relative_tolerance"],
        color="#374151",
        linestyle="--",
        label="Declared QC tolerance (1e-3)",
    )
    ax.set_xticks(x, names)
    ax.set_ylabel("Coarse/fine relative L2 count error")
    ax.set_title("Saved numerical convergence check | not experimental accuracy", loc="left")
    ax.legend(ncol=2, fontsize=9)
    ax.grid(axis="y", alpha=0.25)
    fig.savefig(destination / "grid-qc.png", dpi=180)
    plt.close(fig)
    result = dict(
        schema_version="1.0.0",
        plan_directory=str(root),
        recorded_status=state["status"],
        result=state["result"],
        source_bindings=sources,
        implemented_conditions=[
            dict(case, exposure_s=float(exposures[i])) for i, case in enumerate(cases)
        ],
        exposure_reference_profile=plan["profiles"][0]["profile_id"],
        parameter_units=units,
        instrument_summaries=summaries,
        new_cpu_propagation_count=0,
        new_noise_draw_count=0,
        new_fit_count=0,
        plot_policy="native expected counts per pixel / exposure; includes dark; no interpolation",
        output_hashes=[
            dict(path=p.name, sha256=file_sha256(p)) for p in sorted(destination.glob("*.png"))
        ],
    )
    for source in sources:
        if file_sha256(source["path"]) != source["sha256"]:
            raise ValueError("report source changed during read-only plotting")
    (destination / "shared-design-summary.manifest.json").write_bytes(
        durable._canonical(result) + b"\n"
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan_directory", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    summary = report(args.plan_directory, args.output_directory)
    print(
        json.dumps(
            dict(recorded_status=summary["recorded_status"], result=summary["result"]),
            ensure_ascii=False,
        )
    )
