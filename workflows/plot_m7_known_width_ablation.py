"""Compare the known-width oracle ablation with the three-parameter baseline."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    baseline_path = (
        root
        / "reports"
        / "m7_ar_i_m1_count_recovery_v0.1.0"
        / "ar-i-m1-count-recovery-v0.1.0.json"
    )
    output_directory = root / "reports" / "m7_ar_i_m1_known_width_ablation_v0.1.0"
    ablation_path = output_directory / "ar-i-m1-known-width-ablation-v0.1.0.json"
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    ablation = json.loads(ablation_path.read_text(encoding="utf-8"))
    baseline_records = baseline["records"]
    ablation_records = ablation["records"]
    baseline_errors = np.asarray(
        [record["relative_absolute_errors"][:2] for record in baseline_records]
    )
    ablation_errors = np.asarray(
        [record["relative_absolute_errors"] for record in ablation_records]
    )
    peak_counts = np.asarray(
        [record["maximum_line_window_counts"] for record in ablation_records]
    )

    fig, axes = plt.subplots(2, 2, figsize=(10.8, 8.3), constrained_layout=True)
    labels = ("Excitation temperature", "Selected-upper column density")
    for parameter_index, axis in enumerate(axes.flat[:2]):
        baseline_value = np.maximum(baseline_errors[:, parameter_index], 1.0e-6)
        ablation_value = np.maximum(ablation_errors[:, parameter_index], 1.0e-6)
        scatter = axis.scatter(
            baseline_value,
            ablation_value,
            c=np.log10(peak_counts),
            cmap="viridis",
            s=25,
            alpha=0.8,
        )
        lower = float(min(baseline_value.min(), ablation_value.min()))
        upper = float(max(baseline_value.max(), ablation_value.max()))
        axis.plot([lower, upper], [lower, upper], "k--", linewidth=1.0)
        axis.set_xscale("log")
        axis.set_yscale("log")
        axis.set_xlabel("Three-parameter baseline relative error")
        axis.set_ylabel("Known-width relative error")
        axis.set_title(labels[parameter_index])
        axis.grid(alpha=0.25)
        fig.colorbar(scatter, ax=axis, label="log10 peak detector counts")

    bins = np.array([0.0, 100.0, 1_000.0, 10_000.0, 65_536.0])
    centers = np.arange(bins.size - 1)
    baseline_rates = []
    ablation_rates = []
    for lower, upper in zip(bins[:-1], bins[1:], strict=True):
        selected = (peak_counts >= lower) & (peak_counts < upper)
        baseline_rates.append(
            np.mean(
                [
                    baseline_records[index]["recovery_status"] == "success"
                    for index in np.flatnonzero(selected)
                ]
            )
        )
        ablation_rates.append(
            np.mean(
                [
                    ablation_records[index]["recovery_status"] == "success"
                    for index in np.flatnonzero(selected)
                ]
            )
        )
    rate_axis = axes[1, 0]
    rate_axis.bar(centers - 0.18, baseline_rates, width=0.36, label="3 parameters")
    rate_axis.bar(centers + 0.18, ablation_rates, width=0.36, label="Known width")
    rate_axis.set_xticks(centers, ["<100", "100–1k", "1k–10k", "10k–FW"])
    rate_axis.set_ylim(0.0, 1.0)
    rate_axis.set_ylabel("Software-QC pass fraction")
    rate_axis.set_xlabel("Peak detector-count interval")
    rate_axis.grid(axis="y", alpha=0.25)
    rate_axis.legend(frameon=False)

    summary_axis = axes[1, 1]
    metrics = ("QC pass", "Boundary hit", "T-exc >10%", "Column >10%")
    baseline_values = (
        baseline["recovery_status_counts"]["success"],
        sum(
            record["diagnostics"]["best_solution_on_boundary"]
            for record in baseline_records
        ),
        sum(
            "excitation_temperature_error_exceeded" in record["recovery_qc_flags"]
            for record in baseline_records
        ),
        sum(
            "total_upper_column_density_error_exceeded"
            in record["recovery_qc_flags"]
            for record in baseline_records
        ),
    )
    ablation_values = (
        ablation["recovery_status_counts"]["success"],
        sum(
            record["diagnostics"]["best_solution_on_boundary"]
            for record in ablation_records
        ),
        sum(
            "excitation_temperature_error_exceeded" in record["recovery_qc_flags"]
            for record in ablation_records
        ),
        sum(
            "total_upper_column_density_error_exceeded"
            in record["recovery_qc_flags"]
            for record in ablation_records
        ),
    )
    metric_positions = np.arange(len(metrics))
    summary_axis.bar(
        metric_positions - 0.18,
        baseline_values,
        width=0.36,
        label="3 parameters",
    )
    summary_axis.bar(
        metric_positions + 0.18,
        ablation_values,
        width=0.36,
        label="Known width",
    )
    summary_axis.set_xticks(metric_positions, metrics, rotation=18, ha="right")
    summary_axis.set_ylabel("Sample count")
    summary_axis.grid(axis="y", alpha=0.25)
    summary_axis.legend(frameon=False)
    fig.suptitle(
        "Known-intrinsic-width oracle ablation\n"
        "conditional software upper bound; not deployable",
        fontsize=13,
    )
    figure_path = output_directory / "known_width_ablation_inspection_v0.1.0.png"
    fig.savefig(figure_path, dpi=180)
    plt.close(fig)

    inspection_path = output_directory / "INSPECTION.md"
    inspection_path.write_text(
        "# Known-intrinsic-width oracle ablation inspection\n\n"
        "This comparison fixes every sample to its synthetic true intrinsic width. It is a "
        "non-deployable conditional upper bound, not a practical or experimental result.\n\n"
        f"- Baseline software-QC pass: {baseline_values[0]}/128\n"
        f"- Known-width software-QC pass: {ablation_values[0]}/128\n"
        f"- Boundary hits: {baseline_values[1]} → {ablation_values[1]}\n"
        f"- Excitation-temperature error above 10%: "
        f"{baseline_values[2]} → {ablation_values[2]}\n"
        f"- Column-density error above 10%: {baseline_values[3]} → {ablation_values[3]}\n"
        f"- Baseline median errors [excitation temperature, column density]: "
        f"`{np.median(baseline_errors, axis=0).tolist()}`\n"
        f"- Known-width median errors: `{np.median(ablation_errors, axis=0).tolist()}`\n\n"
        "Fixing the true width removes many width-boundary solutions but changes the "
        "excitation-temperature failure count by zero and raises the overall pass count by only "
        "six. In this synthetic configuration, low-count line-ratio information—not width "
        "coupling—is the dominant limitation on excitation-temperature recovery.\n",
        encoding="utf-8",
    )
    print(figure_path)
    print(inspection_path)


if __name__ == "__main__":
    main()
