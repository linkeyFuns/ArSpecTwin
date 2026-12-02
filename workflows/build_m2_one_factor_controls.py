"""Three one-factor forwards through the existing CLI implementation; no rate averaging."""

import argparse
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
from workflows.run_m2_noninteger_node import run, write_rows

ROOT = Path(__file__).resolve().parents[1]
BASE = dict(
    schema_version="1.0.0",
    temperature_eV=2.5,
    electron_density_m3=1e16,
    beta_1s4=0.01,
    beta_1s2=0.1,
    onset_policy="zero_onset",
)
CHANGES = {
    "ne_x2": ("electron_density_m3", 2e16),
    "beta4_x2": ("beta_1s4", 0.02),
    "beta2_x2": ("beta_1s2", 0.2),
}


def build(output: Path) -> dict[str, Any]:
    nodes = SavedTemperatureNodes()
    root = output.resolve()
    safe_output(root, list({p.parent for p in nodes.artifacts.values()}))
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("independent output outside frozen artifacts required")
    root.mkdir(parents=True, exist_ok=False)
    (root / "requests").mkdir()
    sources = merge_sources(
        [
            *nodes.sources,
            pin(Path(__file__)),
            pin(ROOT / "src/arspectwin/identifiability/single_factor_response.py"),
        ]
    )
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        new_rate_averages=0,
        population_solves=0,
        full_spectrum_forwards=0,
        source_review_status="unreviewed",
        human_review_granted=False,
    )
    checkpoint: dict[str, Any] = dict(status="running", completed_cases=[])
    atomic_json(root / "checkpoint.json", checkpoint)
    try:
        reference = nodes.view("2.5", "zero_onset")
        baseline_lines = {
            r["transition_id"]: float(r["line_radiance_W_m2_sr"]) for r in reference["lines"]
        }
        with np.load(nodes.artifacts["center--spectra.npz"], allow_pickle=False) as z:
            pi = z["onset_policies"].tolist().index("zero_onset")
            states = z["state_ids"].tolist()
            baseline_population = z["population_fraction"][pi].copy()
        q = np.array(reference["counts"])
        axis = np.array(reference["wavelength_nm"])
        metrics = []
        lines = []
        populations = []
        ratios = []
        fig, axes = plt.subplots(3, 2, figsize=(12, 10), layout="constrained")
        dark = float(
            reference["request"]["spectrum_request"]["instrument"]["dark_rate_counts_s"]
            * reference["request"]["spectrum_request"]["instrument"]["exposure_s"]
        )
        for ci, (name, (field, value)) in enumerate(CHANGES.items()):
            config = NonintegerNodeConfig.model_validate(dict(BASE, **{field: value}))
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
            with np.load(root / name / "spectra.npz", allow_pickle=False) as z:
                counts = z["expected_linear_counts"].copy()
                population = z["population_fraction"].copy()
                assert z["state_ids"].tolist() == states
                transition_ids = z["transition_ids"].tolist()
                radiances = z["line_radiance_W_m2_sr"].copy()
            response = signal_response(q, counts, dark=dark)
            metrics.append(
                dict(
                    case=name,
                    changed_field=field,
                    **config.model_dump(mode="json"),
                    **response,
                    peak_expected_counts=float(counts.max()),
                )
            )
            for s, f, f0 in zip(states, population, baseline_population, strict=True):
                populations.append(
                    dict(
                        case=name,
                        state_id=s,
                        baseline_fraction=float(f0),
                        fraction=float(f),
                        relative_change=float(f / f0 - 1) if f0 else None,
                    )
                )
            by_wave = {}
            for tid, value_line in zip(transition_ids, radiances, strict=True):
                wavelength = float(
                    next(
                        r["wavelength_nm"] for r in reference["lines"] if r["transition_id"] == tid
                    )
                )
                old = baseline_lines[tid]
                lines.append(
                    dict(
                        case=name,
                        transition_id=tid,
                        wavelength_nm=wavelength,
                        baseline_radiance=old,
                        radiance=float(value_line),
                        relative_change=float(value_line / old - 1),
                    )
                )
                by_wave[wavelength] = (old, float(value_line))
            for numerator in (811.5311, 751.4652):
                before = by_wave[numerator][0] / by_wave[750.3869][0]
                after = by_wave[numerator][1] / by_wave[750.3869][1]
                ratios.append(
                    dict(
                        case=name,
                        numerator_nm=numerator,
                        denominator_nm=750.3869,
                        baseline_ratio=before,
                        ratio=after,
                        relative_change=after / before - 1,
                    )
                )
            rows = [r for r in lines if r["case"] == name]
            axes[ci, 0].plot(
                [r["wavelength_nm"] for r in rows],
                [100 * r["relative_change"] for r in rows],
                "o",
                ms=3,
                color="#24557a",
            )
            axes[ci, 0].axhline(0, color="#788895", lw=0.5)
            axes[ci, 0].set(
                title=name + ": all29 source branches",
                xlabel="Air wavelength / nm",
                ylabel="Radiance change / %",
            )
            normalized = (counts - dark) / (counts - dark).sum() - (q - dark) / (q - dark).sum()
            axes[ci, 1].plot(axis, normalized * 100, color="#b85c28", lw=0.7)
            axes[ci, 1].axhline(0, color="#788895", lw=0.5)
            axes[ci, 1].set(
                title=name + ": normalized detector shape",
                xlabel="Air wavelength / nm",
                ylabel="Difference / percentage points",
                xlim=(650, 1100),
            )
            checkpoint["completed_cases"].append(name)
            atomic_json(root / "checkpoint.json", checkpoint)
        for filename, rows in (
            ("metrics.csv", metrics),
            ("line-responses.csv", lines),
            ("population-responses.csv", populations),
            ("line-ratios.csv", ratios),
        ):
            write_rows(root / filename, rows)
        for ext in ("png", "svg"):
            fig.savefig(root / f"controls.{ext}", dpi=170)
        plt.close(fig)
        for lang, text in (
            ("zh", "三项单因素正演，复用保存基线；亮度与总信号归一化谱形分别比较。"),
            (
                "en",
                "Three one-factor forwards with a saved reference; "
                "amplitude and normalized shape separated.",
            ),
        ):
            (root / f"results.{lang}.md").write_text(
                f"# One-factor controls\n\n{text}\n\n![Controls](controls.png)\n", encoding="utf-8"
            )
        parallel_check(sources)
        checkpoint["status"] = "completed"
        atomic_json(root / "checkpoint.json", checkpoint)
        manifest.update(
            status="completed",
            cases=list(CHANGES),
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
        atomic_json(root / "one-factor.manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    result = build(parser.parse_args().output)
    print(result["status"], result["population_solves"], result["full_spectrum_forwards"])


if __name__ == "__main__":
    main()
