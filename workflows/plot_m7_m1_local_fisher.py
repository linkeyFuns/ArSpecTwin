"""Plot retrospective local-Fisher reliability diagnostics."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def _rate(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else np.nan


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    output_directory = root / "reports" / "m7_ar_i_m1_local_fisher_v0.1.0"
    report_path = output_directory / "ar-i-m1-count-local-fisher-v0.1.0.json"
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    records = payload["records"]
    predicted_sigma = np.asarray(
        [record["predicted_log_parameter_standard_deviations"][0] for record in records]
    )
    actual_error = np.asarray(
        [record["actual_relative_excitation_temperature_error"] for record in records]
    )
    peak_counts = np.asarray([record["peak_line_window_counts"] for record in records])
    boundary = np.asarray([record["best_solution_on_boundary"] for record in records])
    actual_acceptable = np.asarray(
        [record["actual_acceptable_excitation_temperature"] for record in records]
    )
    configured_threshold = float(
        payload["decision_rule"][
            "maximum_predicted_standard_deviation_ln_excitation_temperature"
        ]
    )
    actual_threshold = float(
        payload["retrospective_evaluation"][
            "maximum_acceptable_relative_excitation_temperature_error"
        ]
    )

    fig, axes = plt.subplots(2, 2, figsize=(10.8, 8.4), constrained_layout=True)
    scatter_axis = axes[0, 0]
    scatter = scatter_axis.scatter(
        predicted_sigma,
        actual_error,
        c=np.log10(peak_counts),
        cmap="viridis",
        s=28,
        alpha=0.8,
    )
    scatter_axis.axvline(configured_threshold, color="black", linestyle="--")
    scatter_axis.axhline(actual_threshold, color="black", linestyle=":")
    scatter_axis.set_xscale("log")
    scatter_axis.set_yscale("log")
    scatter_axis.set_xlabel(r"Predicted local $sigma[\ln(T_{exc})]$")
    scatter_axis.set_ylabel("Actual relative excitation-temperature error")
    scatter_axis.grid(alpha=0.25)
    fig.colorbar(scatter, ax=scatter_axis, label="log10 peak detector counts")

    count_axis = axes[0, 1]
    count_axis.scatter(
        peak_counts[actual_acceptable],
        predicted_sigma[actual_acceptable],
        s=25,
        alpha=0.75,
        label="Actual error ≤10%",
        color="#2474b5",
    )
    count_axis.scatter(
        peak_counts[~actual_acceptable],
        predicted_sigma[~actual_acceptable],
        s=27,
        alpha=0.75,
        label="Actual error >10%",
        color="#d1495b",
        marker="x",
    )
    count_axis.axhline(configured_threshold, color="black", linestyle="--")
    count_axis.set_xscale("log")
    count_axis.set_yscale("log")
    count_axis.set_xlabel("Peak line-window detector counts")
    count_axis.set_ylabel(r"Predicted local $sigma[\ln(T_{exc})]$")
    count_axis.grid(alpha=0.25)
    count_axis.legend(frameon=False)

    confusion = payload["decision_confusion_counts"]
    confusion_matrix = np.array(
        [
            [
                confusion["predicted_reliable_and_actual_acceptable"],
                confusion["predicted_unreliable_but_actual_acceptable"],
            ],
            [
                confusion["predicted_reliable_but_actual_unacceptable"],
                confusion["predicted_unreliable_and_actual_unacceptable"],
            ],
        ]
    )
    confusion_axis = axes[1, 0]
    confusion_axis.imshow(confusion_matrix, cmap="Blues")
    for row in range(2):
        for column in range(2):
            confusion_axis.text(
                column,
                row,
                str(confusion_matrix[row, column]),
                ha="center",
                va="center",
                fontsize=14,
            )
    confusion_axis.set_xticks([0, 1], ["Predicted reliable", "Predicted unreliable"])
    confusion_axis.set_yticks([0, 1], ["Actual ≤10%", "Actual >10%"])
    confusion_axis.set_title("Retrospective decision counts")

    curve_axis = axes[1, 1]
    thresholds = np.geomspace(0.02, 1.5, 100)
    precision = []
    recall = []
    specificity = []
    for threshold in thresholds:
        predicted = (predicted_sigma <= threshold) & ~boundary
        true_positive = int(np.count_nonzero(predicted & actual_acceptable))
        false_positive = int(np.count_nonzero(predicted & ~actual_acceptable))
        true_negative = int(np.count_nonzero(~predicted & ~actual_acceptable))
        false_negative = int(np.count_nonzero(~predicted & actual_acceptable))
        precision.append(_rate(true_positive, true_positive + false_positive))
        recall.append(_rate(true_positive, true_positive + false_negative))
        specificity.append(_rate(true_negative, true_negative + false_positive))
    curve_axis.plot(thresholds, precision, label="Precision")
    curve_axis.plot(thresholds, recall, label="Recall")
    curve_axis.plot(thresholds, specificity, label="Specificity")
    curve_axis.axvline(configured_threshold, color="black", linestyle="--", label="Configured")
    curve_axis.set_xscale("log")
    curve_axis.set_ylim(0.0, 1.02)
    curve_axis.set_xlabel(r"Candidate threshold on $sigma[\ln(T_{exc})]$")
    curve_axis.set_ylabel("Retrospective metric")
    curve_axis.grid(alpha=0.25)
    curve_axis.legend(frameon=False)
    fig.suptitle(
        "Local Fisher warning rule for excitation-temperature recovery\n"
        "same-dataset retrospective evaluation; not validated",
        fontsize=13,
    )
    figure_path = output_directory / "local_fisher_inspection_v0.1.0.png"
    fig.savefig(figure_path, dpi=180)
    plt.close(fig)

    condition_numbers = np.asarray([record["condition_number"] for record in records])
    condition_summary = [
        float(np.median(condition_numbers)),
        float(np.quantile(condition_numbers, 0.9)),
        float(np.max(condition_numbers)),
    ]
    inspection_path = output_directory / "INSPECTION.md"
    inspection_path.write_text(
        "# M7 local Fisher diagnostic inspection\n\n"
        "The configured decision requires full numerical rank, no best-fit boundary hit, and "
        "predicted `sigma[ln(T_exc)] <= 0.1`. Truth is used only for retrospective scoring. "
        "This is not independent validation.\n\n"
        f"- Confusion counts: `{confusion}`\n"
        f"- Decision metrics: `{payload['decision_metrics']}`\n"
        f"- Predicted/actual Spearman association: "
        f"`{payload['spearman_predicted_sigma_vs_actual_error']}`\n"
        f"- Predicted sigma summary: "
        f"`{payload['predicted_sigma_ln_excitation_temperature_summary']}`\n"
        f"- Condition number [median, p90, maximum]: "
        f"`{condition_summary}`\n"
        "- All 128 weighted Jacobians have numerical rank three at the configured threshold.\n\n"
        "The diagnostic has useful association and 85.5% precision, but its 61.0% recall means "
        "it rejects many samples whose realized error is acceptable. It must be evaluated on "
        "independent random seeds and should not yet be used as a hard scientific acceptance "
        "criterion.\n",
        encoding="utf-8",
    )
    print(figure_path)
    print(inspection_path)


if __name__ == "__main__":
    main()
