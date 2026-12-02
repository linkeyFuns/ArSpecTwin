"""Run only the missing policy controls and reuse the completed zero-onset report."""

import argparse
import csv
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.identifiability.single_factor_response import signal_response
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_saved_nodes import SavedTemperatureNodes
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.noninteger_node import NonintegerNodeConfig
from workflows.build_m2_one_factor_controls import BASE, CHANGES
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.run_m2_noninteger_node import run, write_rows

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "reports/m2_one_factor_controls_20261028_v0.1.0"


def control_config(name: str, policy: str) -> NonintegerNodeConfig:
    field, value = CHANGES[name]
    return NonintegerNodeConfig.model_validate(dict(BASE, **{field: value, "onset_policy": policy}))


def read_rows(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def aligned_response(zero: dict[str, Any], clipped: dict[str, Any]) -> dict[str, Any]:
    if zero["onset_policy"] != "zero_onset" or clipped["onset_policy"] != "clipped_table":
        raise ValueError("explicit distinct onset policies required")
    for key in (
        "case",
        "changed_field",
        "temperature_eV",
        "electron_density_m3",
        "beta_1s4",
        "beta_1s2",
    ):
        left, right = zero[key], clipped[key]
        if key not in ("case", "changed_field"):
            left, right = float(left), float(right)
        if left != right:
            raise ValueError("same case and physical coordinates required")
    za, ca = float(zero["total_signal_ratio"]), float(clipped["total_signal_ratio"])
    zs, cs = (
        float(zero["normalized_shape_relative_l2"]),
        float(clipped["normalized_shape_relative_l2"]),
    )
    if not np.isfinite([za, ca, zs, cs]).all() or min(za, ca) <= 0 or min(zs, cs) < 0:
        raise ValueError("finite positive signals and nonnegative shape response required")
    return dict(
        case=zero["case"],
        zero_signal_ratio=za,
        clipped_signal_ratio=ca,
        zero_shape_relative_l2=zs,
        clipped_shape_relative_l2=cs,
        shape_metric_difference=cs - zs,
        same_amplitude_direction=bool(np.sign(za - 1) == np.sign(ca - 1)),
    )


def build(output: Path) -> dict[str, Any]:
    old, bound = checked_parent(OLD, "one-factor.manifest.json")
    if (
        old["content_sha256"]
        != "sha256:2f96ac6b36bccaf92309291b4b372712704d35ddc1fec592c0db948109912253"
    ):
        raise ValueError("registered completed zero-onset report required")
    nodes = SavedTemperatureNodes()
    root = output.resolve()
    safe_output(root, [OLD, *{p.parent for p in nodes.artifacts.values()}])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("independent output outside frozen artifacts required")
    root.mkdir(parents=True, exist_ok=False)
    (root / "requests").mkdir()
    sources = merge_sources([*bound, *nodes.sources, pin(Path(__file__))])
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        new_rate_averages=0,
        population_solves=0,
        full_spectrum_forwards=0,
        reused_zero_onset_cases=3,
        source_review_status="unreviewed",
        human_review_granted=False,
    )
    completed: list[str] = []
    atomic_json(root / "checkpoint.json", dict(status="running", completed_cases=completed))
    try:
        zero = read_rows(OLD / "metrics.csv")
        clipped = []
        ratios = [dict(r, onset_policy="zero_onset") for r in read_rows(OLD / "line-ratios.csv")]
        reference = nodes.view("2.5", "clipped_table")
        q = np.array(reference["counts"])
        instrument = reference["request"]["spectrum_request"]["instrument"]
        dark = instrument["dark_rate_counts_s"] * instrument["exposure_s"]
        baseline = {
            float(r["wavelength_nm"]): float(r["line_radiance_W_m2_sr"]) for r in reference["lines"]
        }
        for name in CHANGES:
            config = control_config(name, "clipped_table")
            path = root / "requests" / (name + ".json")
            atomic_json(path, config.model_dump(mode="json"))
            child = run(path, root / name)
            sources = merge_sources(
                [
                    *sources,
                    *child["source_bindings"],
                    pin(root / name / "configured-node.manifest.json"),
                ]
            )
            manifest["population_solves"] += child["population_solves"]
            manifest["full_spectrum_forwards"] += child["full_spectrum_forwards"]
            with np.load(root / name / "spectra.npz", allow_pickle=False) as arrays:
                response = signal_response(q, arrays["expected_linear_counts"], dark=dark)
                peak = float(arrays["expected_linear_counts"].max())
            field, _ = CHANGES[name]
            clipped.append(
                dict(
                    case=name,
                    changed_field=field,
                    **config.model_dump(mode="json"),
                    **response,
                    peak_expected_counts=peak,
                )
            )
            current = {
                float(r["wavelength_nm"]): float(r["radiance_W_m2_sr"])
                for r in read_rows(root / name / "lines.csv")
            }
            for numerator in (811.5311, 751.4652):
                before = baseline[numerator] / baseline[750.3869]
                after = current[numerator] / current[750.3869]
                ratios.append(
                    dict(
                        case=name,
                        numerator_nm=numerator,
                        denominator_nm=750.3869,
                        baseline_ratio=before,
                        ratio=after,
                        relative_change=after / before - 1,
                        onset_policy="clipped_table",
                    )
                )
            completed.append(name)
            atomic_json(root / "checkpoint.json", dict(status="running", completed_cases=completed))
        comparisons = [
            aligned_response(next(r for r in zero if r["case"] == c["case"]), c) for c in clipped
        ]
        write_rows(root / "metrics.csv", [*zero, *clipped])
        write_rows(root / "comparison.csv", comparisons)
        write_rows(root / "line-ratios.csv", ratios)
        fig, axes = plt.subplots(3, 2, figsize=(10, 9), layout="constrained")
        for i, name in enumerate(CHANGES):
            pair = [next(r for r in rows if r["case"] == name) for rows in (zero, clipped)]
            for j, (field, label) in enumerate(
                (
                    ("total_signal_ratio", "Total signal change / %"),
                    ("normalized_shape_relative_l2", "Normalized-shape relative L2 / %"),
                )
            ):
                values = [100 * (float(r[field]) - (1 if j == 0 else 0)) for r in pair]
                ax = axes[i, j]
                ax.bar(["zero_onset", "clipped_table"], values, color=["#24557a", "#b85c28"])
                ax.axhline(0, color="#788895", lw=0.5)
                ax.set(title=name, ylabel=label)
                for x, v in enumerate(values):
                    ax.annotate(
                        f"{v:.6g}",
                        (x, v),
                        xytext=(0, 4 if v >= 0 else -12),
                        textcoords="offset points",
                        ha="center",
                        fontsize=8,
                    )
                ax.margins(y=0.2)
        for ext in ("png", "svg"):
            fig.savefig(root / f"policy-controls.{ext}", dpi=170)
        plt.close(fig)
        for lang, text in (
            ("zh", "三组clipped_table新计算，zero_onset三组按原值复用；不新增阈值或置信规则。"),
            (
                "en",
                "Three new clipped-table controls; three zero-onset controls reused. "
                "No confidence rule.",
            ),
        ):
            (root / f"results.{lang}.md").write_text(
                f"# Onset-policy controls\n\n{text}\n\n![Comparison](policy-controls.png)\n",
                encoding="utf-8",
            )
        parallel_check(sources)
        atomic_json(root / "checkpoint.json", dict(status="completed", completed_cases=completed))
        manifest.update(
            status="completed",
            output_hashes={
                str(p.relative_to(root)): pin(p)["sha256"] for p in root.rglob("*") if p.is_file()
            },
        )
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        manifest["source_bindings"] = sources
        manifest["content_sha256"] = digest(manifest)
        atomic_json(root / "onset-controls.manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    result = build(parser.parse_args().output)
    print(result["status"], result["population_solves"], result["full_spectrum_forwards"])


if __name__ == "__main__":
    main()
