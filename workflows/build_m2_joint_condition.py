"""One combined condition, reusing three single-factor controls and a two-factor parent."""

import argparse
import json
import shutil
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.identifiability.factor_interaction import multiplicative_line_reference
from arspectwin.identifiability.single_factor_response import signal_response
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_configured_jobs import verified_result
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from arspectwin.simulate.noninteger_node import NonintegerNodeConfig
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.run_m2_noninteger_node import run, write_rows

ROOT = Path(__file__).resolve().parents[1]
GALLERY = ROOT / "reports/m2_example_gallery_20261028_v0.1.0"
TWO_FACTOR = ROOT / "reports/m2_configured_node_20261028_v0.1.0"
CONFIG = ROOT / "configs/simulate/ar_i_joint_condition_v0.1.0.json"


def build(output: Path, *, reuse_completed: Path | None = None) -> dict[str, Any]:
    parent, bound = checked_parent(GALLERY, "examples.manifest.json")
    old, old_bound = checked_parent(TWO_FACTOR, "configured-node.manifest.json")
    if (
        parent["content_sha256"]
        != "sha256:e367473b994299e7ebc146ba03c4f25bb5addc3ce20325728d206b7e2732df43"
        or old["content_sha256"]
        != "sha256:f286544ef6cbbcb3e20bf75c2d59ad0099dfc079e4b4feb29f79be0cc0f2fa20"
    ):
        raise ValueError("registered completed gallery and two-factor reference required")
    config = NonintegerNodeConfig.model_validate(read_json(CONFIG)).model_dump(mode="json")
    expected = dict(
        schema_version="1.0.0",
        temperature_eV=2.5,
        electron_density_m3=2e16,
        beta_1s4=0.02,
        beta_1s2=0.2,
        onset_policy="zero_onset",
    )
    if config != expected or old["coordinates"] != dict(expected, beta_1s2=0.1):
        raise ValueError(
            "registered combined condition and matched two-factor coordinates required"
        )
    catalog = read_json(GALLERY / "cases.json")
    cases = {c["key"]: c for c in catalog["cases"] if c["config"]["onset_policy"] == "zero_onset"}
    baseline = cases["base"]
    sources = merge_sources(
        [
            *bound,
            *old_bound,
            pin(CONFIG),
            pin(Path(__file__)),
            pin(ROOT / "src/arspectwin/identifiability/factor_interaction.py"),
            pin(ROOT / "src/arspectwin/identifiability/single_factor_response.py"),
        ]
    )
    root = output.resolve()
    safe_output(
        root, [GALLERY, TWO_FACTOR, CONFIG, *([] if reuse_completed is None else [reuse_completed])]
    )
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("independent output outside frozen artifacts required")
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        coordinates=config,
        population_solves=0,
        full_spectrum_forwards=0,
        new_rate_averages=0,
        source_review_status="unreviewed",
        human_review_granted=False,
        default_promoted=False,
    )
    try:
        atomic_json(root / "joint-request.json", config)
        if reuse_completed is None:
            child = run(root / "joint-request.json", root / "joint")
        else:
            child = verified_result(reuse_completed)
            saved = read_json(reuse_completed / "request.snapshot.json")
            if child["coordinates"] != config or saved["config"] != config:
                raise ValueError("completed child must match the exact joint coordinates")
            sources = merge_sources(
                [*sources, pin(reuse_completed / "configured-node.manifest.json")]
            )
            shutil.copytree(reuse_completed, root / "joint")
            if verified_result(root / "joint")["content_sha256"] != child["content_sha256"]:
                raise ValueError("reused child identity changed")
        sources = merge_sources(
            [*sources, *child["source_bindings"], pin(root / "joint/configured-node.manifest.json")]
        )
        manifest.update(
            population_solves=child["population_solves"] if reuse_completed is None else 0,
            full_spectrum_forwards=child["full_spectrum_forwards"]
            if reuse_completed is None
            else 0,
            reused_completed_child=0 if reuse_completed is None else 1,
            rights=child["rights"],
        )
        with (
            np.load(root / "joint/spectra.npz", allow_pickle=False) as z,
            np.load(TWO_FACTOR / "spectra.npz", allow_pickle=False) as previous,
        ):
            ids = z["transition_ids"].tolist()
            states = z["state_ids"].tolist()
            if (
                ids != previous["transition_ids"].tolist()
                or states != previous["state_ids"].tolist()
            ):
                raise ValueError("aligned saved transition/state identities required")
            if not np.array_equal(z["pixel_centers_m"] * 1e9, catalog["wavelength_nm"]):
                raise ValueError("same detector grid required")
            current_lines = z["line_radiance_W_m2_sr"].copy()
            counts = z["expected_linear_counts"].copy()
            populations = z["population_fraction"].copy()
            old_populations = previous["population_fraction"].copy()
            old_counts = previous["expected_linear_counts"].copy()
        if (current_lines <= 0).any() or (old_populations <= 0).any():
            raise ValueError("positive denominators required for the chosen relative comparisons")

        def lines(key: str) -> np.ndarray[Any, Any]:
            saved = {r["transition_id"]: r["radiance_W_m2_sr"] for r in cases[key]["lines"]}
            return np.array([saved[k] for k in ids])

        baseline_lines = lines("base")
        prediction = multiplicative_line_reference(
            baseline_lines, np.array([lines(k) for k in ("ne_x2", "beta4_x2", "beta2_x2")])
        )
        relative_error = (prediction - current_lines) / current_lines
        line_l2 = float(np.linalg.norm(prediction - current_lines) / np.linalg.norm(current_lines))
        dark = catalog["dark_counts"]
        metrics = [
            dict(
                comparison="joint_vs_baseline",
                **signal_response(baseline["counts"], counts, dark=dark),
            ),
            dict(
                comparison="beta2_doubling_on_ne_beta4",
                **signal_response(old_counts, counts, dark=dark),
            ),
        ]
        write_rows(root / "metrics.csv", metrics)
        by_id = {r["transition_id"]: r for r in baseline["lines"]}
        write_rows(
            root / "line-comparison.csv",
            [
                dict(
                    transition_id=k,
                    wavelength_nm=by_id[k]["wavelength_nm"],
                    baseline_W_m2_sr=float(baseline_lines[i]),
                    multiplicative_W_m2_sr=float(prediction[i]),
                    joint_W_m2_sr=float(current_lines[i]),
                    multiplicative_relative_error=float(relative_error[i]),
                )
                for i, k in enumerate(ids)
            ],
        )
        population_response = (populations - old_populations) / old_populations
        write_rows(
            root / "population-comparison.csv",
            [
                dict(
                    state_id=k,
                    previous_fraction=float(old_populations[i]),
                    joint_fraction=float(populations[i]),
                    relative_change=float(population_response[i]),
                )
                for i, k in enumerate(states)
            ],
        )
        summary = dict(
            metrics=metrics,
            line_multiplicative_relative_l2=line_l2,
            max_abs_line_multiplicative_relative_error=float(np.max(abs(relative_error))),
            peak_expected_counts=child["diagnostics"]["peak_expected_counts"],
            diagnostics=child["diagnostics"],
        )
        atomic_json(root / "summary.json", summary)
        fig, axes = plt.subplots(2, 1, figsize=(11, 7), layout="constrained")
        axes[0].bar(np.arange(29), 100 * relative_error, color="#235b8a")
        axes[0].set_xticks(
            np.arange(29)[::3], [f"{by_id[k]['wavelength_nm']:.1f}" for k in ids[::3]]
        )
        axes[0].set(
            xlabel="Source branch air wavelength / nm",
            ylabel="(Multiplicative - joint) / joint / %",
        )
        axes[1].bar(np.arange(15), 100 * population_response, color="#c16a27")
        axes[1].set_xticks(np.arange(15), states, rotation=55, ha="right", fontsize=8)
        axes[1].set(ylabel="Population change after beta1s2 doubling / %")
        for ax in axes:
            ax.axhline(0, color="#64748b", lw=0.7)
        fig.suptitle("Te=2.5 eV / zero_onset: combined density and escape-factor condition")
        for ext in ("png", "svg"):
            fig.savefig(root / f"coupling.{ext}", dpi=170)
        plt.close(fig)
        for lang, text in (
            (
                "zh",
                "只新增一组联合CR正演。线强倍率乘积是对照近似，不是替代物理模型；"
                "布居图比较已有ne+β1s4条件与本次仅β1s2翻倍后的结果。",
            ),
            (
                "en",
                "One new combined CR forward. Multiplying line ratios is a comparison surrogate, "
                "not another physical model; population changes isolate beta1s2 doubling "
                "on the saved ne+beta1s4 condition.",
            ),
        ):
            (root / f"results.{lang}.md").write_text(
                f"# Joint condition\n\n{text}\n\n```json\n"
                f"{json.dumps(summary, ensure_ascii=False, indent=2)}\n```\n\n"
                "![Configured spectrum](joint/simulation.png)\n\n![Coupling](coupling.png)\n",
                encoding="utf-8",
            )
        parallel_check(sources)
        manifest.update(
            status="completed",
            summary=summary,
            source_bindings=sources,
            output_hashes={
                str(p.relative_to(root)): pin(p)["sha256"] for p in root.rglob("*") if p.is_file()
            },
        )
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        manifest["content_sha256"] = digest(manifest)
        atomic_json(root / "joint-condition.manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reuse-completed", type=Path)
    args = parser.parse_args()
    result = build(args.output, reuse_completed=args.reuse_completed)
    print(
        result["status"],
        result["population_solves"],
        "CR;",
        result["new_rate_averages"],
        "new averages",
    )


if __name__ == "__main__":
    main()
