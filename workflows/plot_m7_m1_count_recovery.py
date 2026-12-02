"""Plot the M7 M1 detector-count recovery diagnostics."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    report_directory = root / "reports" / "m7_ar_i_m1_count_recovery_v0.1.0"
    report_path = report_directory / "ar-i-m1-count-recovery-v0.1.0.json"
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    records = payload["records"]
    truth = np.asarray([record["truth_physical_parameters"] for record in records])
    recovered = np.asarray(
        [record["recovered_physical_parameters"] for record in records]
    )
    errors = np.asarray([record["relative_absolute_errors"] for record in records])
    passed = np.asarray(
        [record["recovery_status"] == "success" for record in records],
        dtype=np.bool_,
    )
    peak_counts = np.asarray(
        [record["maximum_line_window_counts"] for record in records],
        dtype=np.float64,
    )

    fig, axes = plt.subplots(2, 2, figsize=(11.0, 8.5), constrained_layout=True)
    parameter_panels = (
        (0, "Excitation temperature (eV)", False),
        (1, r"Selected-upper column density (m$^{-2}$)", True),
        (2, "Intrinsic Gaussian sigma (nm)", False),
    )
    for axis, (index, label, logarithmic) in zip(
        axes.flat[:3], parameter_panels, strict=True
    ):
        scale = 1.0e9 if index == 2 else 1.0
        true_values = truth[:, index] * scale
        recovered_values = recovered[:, index] * scale
        axis.scatter(
            true_values[passed],
            recovered_values[passed],
            s=23,
            alpha=0.8,
            label="QC pass",
            color="#2474b5",
        )
        axis.scatter(
            true_values[~passed],
            recovered_values[~passed],
            s=25,
            alpha=0.8,
            label="QC fail",
            color="#d1495b",
            marker="x",
        )
        bounds = [
            float(min(true_values.min(), recovered_values.min())),
            float(max(true_values.max(), recovered_values.max())),
        ]
        axis.plot(bounds, bounds, color="black", linewidth=1.0, linestyle="--")
        if logarithmic:
            axis.set_xscale("log")
            axis.set_yscale("log")
        axis.set_xlabel(f"True {label}")
        axis.set_ylabel(f"Recovered {label}")
        axis.grid(alpha=0.25)
        axis.legend(frameon=False)

    error_axis = axes[1, 1]
    labels = ("Excitation temperature", "Column density", "Intrinsic sigma")
    colors = ("#d1495b", "#2a9d8f", "#7b2cbf")
    for index, (label, color) in enumerate(zip(labels, colors, strict=True)):
        error_axis.scatter(
            peak_counts,
            errors[:, index],
            s=19,
            alpha=0.65,
            label=label,
            color=color,
        )
    error_axis.axhline(0.1, color="black", linewidth=1.0, linestyle="--", label="10%")
    error_axis.set_xscale("log")
    error_axis.set_yscale("log")
    error_axis.set_xlabel("Maximum line-window detector counts")
    error_axis.set_ylabel("Relative absolute error")
    error_axis.grid(alpha=0.25)
    error_axis.legend(frameon=False, fontsize=8)
    fig.suptitle(
        "M1 recovery from stochastic generic-instrument counts\n"
        "software assumption study; excitation temperature is not electron temperature",
        fontsize=13,
    )
    figure_path = report_directory / "m1_count_recovery_inspection_v0.1.0.png"
    fig.savefig(figure_path, dpi=180)
    plt.close(fig)

    flag_counts = Counter(
        flag for record in records for flag in record["recovery_qc_flags"]
    )
    bins = ((0, 100), (100, 1_000), (1_000, 10_000), (10_000, 65_536))
    rows = []
    for lower, upper in bins:
        selected = [
            record
            for record in records
            if lower <= record["maximum_line_window_counts"] < upper
        ]
        pass_count = sum(record["recovery_status"] == "success" for record in selected)
        rows.append(f"| {lower:g}–{upper:g} | {len(selected)} | {pass_count} |")
    inspection_path = report_directory / "INSPECTION.md"
    inspection_path.write_text(
        "# M7 M1 count-recovery inspection\n\n"
        "The figure and statistics summarize the full 128-sample run. No samples were "
        "discarded. This is a synthetic generic-instrument assumption study, not experimental "
        "validation.\n\n"
        "## QC outcome\n\n"
        f"- Recovery status counts: `{payload['recovery_status_counts']}`\n"
        f"- QC flag counts: `{dict(flag_counts)}`\n"
        f"- Median relative errors: `{np.median(errors, axis=0).tolist()}`\n"
        f"- 90th-percentile relative errors: `{np.quantile(errors, 0.9, axis=0).tolist()}`\n"
        "- All five source saturation-QC samples passed recovery after saturated pixels were "
        "masked; this result is specific to this synthetic configuration.\n\n"
        "## Pass rate versus peak count\n\n"
        "| Peak-count interval | Samples | QC pass |\n"
        "|---:|---:|---:|\n"
        + "\n".join(rows)
        + "\n\nLow-signal cases dominate excitation-temperature failures. Intrinsic width also "
        "approaches a bound in some samples because the assumed 0.5 nm ILSF is broader than "
        "the simulated intrinsic widths. Optimizer convergence alone is therefore not treated "
        "as successful recovery.\n",
        encoding="utf-8",
    )
    print(figure_path)
    print(inspection_path)


if __name__ == "__main__":
    main()
