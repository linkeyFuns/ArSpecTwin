"""Account for saved residual SSE by disjoint windows; reuse earlier attribution."""

import argparse
import csv
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.identifiability.feature_window_attribution import FEATURES, feature_window_sse
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_te2p5_holdout import checked_parent

ROOT = Path(__file__).resolve().parents[1]
RESIDUALS = ROOT / "reports/m2_pixel_residuals_20261028_v0.1.0"
LEGACY = ROOT / "reports/m2_residual_attribution_20261026_v0.1.0"
POLICIES = ("zero_onset", "clipped_table")
MODES = ("fixed", "profiled")
COLORS = {2.25: "#24557a", 2.75: "#b85c28"}


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def figures(
    root: Path,
    partitions: list[dict[str, Any]],
    contrasts: list[dict[str, Any]],
    closures: list[dict[str, Any]],
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(12, 7), layout="constrained")
    for pi, policy in enumerate(POLICIES):
        for mi, mode in enumerate(MODES):
            ax = axes[pi, mi]
            for ti, te in enumerate((2.25, 2.75)):
                values = [
                    next(
                        r["sse_fraction"] * 100
                        for r in partitions
                        if (r["policy"], r["mode"], r["temperature_eV"], r["feature"])
                        == (policy, mode, te, feature)
                    )
                    for feature in FEATURES
                ]
                ax.bar(
                    np.arange(4) + (ti - 0.5) * 0.36,
                    values,
                    width=0.36,
                    color=COLORS[te],
                    label=f"Te={te:g} eV",
                )
            ax.set(
                xticks=np.arange(4),
                xticklabels=FEATURES,
                ylim=(0, 100),
                title=f"{policy} / {mode}",
                ylabel="Share of candidate full SSE / %",
            )
            ax.legend()
    for ext in ("png", "svg"):
        fig.savefig(root / f"feature-shares.{ext}", dpi=170)
    plt.close(fig)
    fig, axes = plt.subplots(2, 2, figsize=(12, 7), layout="constrained")
    for pi, policy in enumerate(POLICIES):
        for mi, mode in enumerate(MODES):
            values = [
                next(
                    r["delta_sse_2p25_minus_2p75"]
                    for r in contrasts
                    if (r["policy"], r["mode"], r["feature"]) == (policy, mode, f)
                )
                for f in FEATURES
            ]
            full = [r for r in closures if (r["policy"], r["mode"]) == (policy, mode)]
            total = next(r["full_sse"] for r in full if r["temperature_eV"] == 2.25) - next(
                r["full_sse"] for r in full if r["temperature_eV"] == 2.75
            )
            ax = axes[pi, mi]
            ax.barh(
                [*FEATURES, "Total"],
                [*values, total],
                color=[COLORS[2.75] if v >= 0 else COLORS[2.25] for v in [*values, total]],
            )
            ax.axvline(0, color="#788895", lw=0.6)
            ax.set(title=f"{policy} / {mode}", xlabel="SSE(2.25) − SSE(2.75) / counts²")
            ax.invert_yaxis()
    for ext in ("png", "svg"):
        fig.savefig(root / f"ranking-contributions.{ext}", dpi=170)
    plt.close(fig)


def build(output: Path) -> dict[str, Any]:
    sources = []
    for directory, name, expected in (
        (
            RESIDUALS,
            "pixel-residuals.manifest.json",
            "sha256:f68d82d8d5b358baf22edf86f02d0a8b188360dfd41a555eaa179336d0fd96fa",
        ),
        (
            LEGACY,
            "residual-attribution.manifest.json",
            "sha256:84610de6c24e3a5cbf94d45c171fe546ccf3e0f8537588272935b50beb4460e3",
        ),
    ):
        parent, bound = checked_parent(directory, name)
        if parent["content_sha256"] != expected:
            raise ValueError("registered completed parent identity required")
        sources.extend(bound)
    sources = merge_sources(
        [
            *sources,
            pin(Path(__file__)),
            pin(ROOT / "src/arspectwin/identifiability/feature_window_attribution.py"),
        ]
    )
    root = output.resolve()
    safe_output(root, [RESIDUALS, LEGACY])
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=sources,
        new_forwards=0,
        new_fits=0,
    )
    try:
        partitions: list[dict[str, Any]] = []
        closures: list[dict[str, Any]] = []
        summaries = read_rows(RESIDUALS / "residual-summary.csv")
        with np.load(RESIDUALS / "residuals.npz", allow_pickle=False) as arrays:
            for row in summaries:
                policy, mode, te = row["onset_policy"], row["mode"], float(row["temperature_eV"])
                residual = arrays[f"{policy}--{te}--{mode}"]
                totals, counts = feature_window_sse(arrays[policy + "--wavelength_nm"], residual)
                full = float(np.sum(residual**2))
                if counts.sum() != 8192 or full != float(row["raw_sse"]):
                    raise ValueError("complete saved pixel inventory and exact source SSE required")
                closures.append(
                    dict(
                        policy=policy,
                        mode=mode,
                        temperature_eV=te,
                        full_sse=full,
                        sum_partition_sse=float(totals.sum()),
                        closure_difference=float(totals.sum()) - full,
                        pixel_count=int(counts.sum()),
                    )
                )
                for feature, sse, count in zip(FEATURES, totals, counts, strict=True):
                    partitions.append(
                        dict(
                            policy=policy,
                            mode=mode,
                            temperature_eV=te,
                            feature=feature,
                            pixel_count=int(count),
                            sse=float(sse),
                            sse_fraction=float(sse / full) if full else 0.0,
                        )
                    )
        contrasts = []
        for policy in POLICIES:
            for mode in MODES:
                for feature in FEATURES:
                    pair = [
                        r
                        for r in partitions
                        if (r["policy"], r["mode"], r["feature"]) == (policy, mode, feature)
                    ]
                    delta = next(r["sse"] for r in pair if r["temperature_eV"] == 2.25) - next(
                        r["sse"] for r in pair if r["temperature_eV"] == 2.75
                    )
                    contrasts.append(
                        dict(
                            policy=policy,
                            mode=mode,
                            feature=feature,
                            delta_sse_2p25_minus_2p75=delta,
                        )
                    )
        reused = []
        for old in read_rows(LEGACY / "summary.csv"):
            if old["domain"] != "pixel_counts":
                continue
            current = next(
                r
                for r in summaries
                if (r["onset_policy"], r["temperature_eV"], r["mode"])
                == (old["onset_policy"], old["temperature_eV"], "profiled")
            )
            if float(old["raw_sse"]) != float(current["raw_sse"]) or float(
                old["brightness_scale"]
            ) != float(current["brightness_scale"]):
                raise ValueError("legacy profiled comparison must match saved RP conditions")
            reused.append(
                dict(
                    policy=old["onset_policy"],
                    temperature_eV=float(old["temperature_eV"]),
                    raw_sse=float(old["raw_sse"]),
                    brightness_scale=float(old["brightness_scale"]),
                )
            )
        lines = [
            dict(r)
            for r in read_rows(LEGACY / "line-contributions.csv")
            if r["wavelength_nm"] in FEATURES[:3]
        ]
        for name, rows in (
            ("partitions.csv", partitions),
            ("ranking-contributions.csv", contrasts),
            ("closure.csv", closures),
            ("legacy-profiled-checks.csv", reused),
            ("legacy-three-lines.csv", lines),
        ):
            write_rows(root / name, rows)
        figures(root, partitions, contrasts, closures)
        for lang, text in (
            ("zh", "正ΔSSE偏好2.75 eV，负值偏好2.25 eV。窗口为中心±0.4nm，其他像素全部保留。"),
            (
                "en",
                "Positive delta favors 2.75eV; negative favors 2.25eV. "
                "Center±0.4nm windows retain all other pixels.",
            ),
        ):
            table = "|policy|mode|750|751|811|other|\n|---|---|---:|---:|---:|---:|\n"
            for policy in POLICIES:
                for mode in MODES:
                    values = [
                        next(
                            r["delta_sse_2p25_minus_2p75"]
                            for r in contrasts
                            if (r["policy"], r["mode"], r["feature"]) == (policy, mode, f)
                        )
                        for f in FEATURES
                    ]
                    table += f"|{policy}|{mode}|" + "|".join(f"{v:.9g}" for v in values) + "|\n"
            (root / f"results.{lang}.md").write_text(
                f"# Feature-window SSE / 局部窗口SSE\n\n{text}\n\n{table}\n"
                "![Shares](feature-shares.png)\n\n![Ranking](ranking-contributions.png)\n\n"
                f"[Mechanisms](../../docs/m2/m2_mechanism_platform.{lang}.md) · "
                f"[Earlier25nm/line results](../../docs/m2/m2_residual_attribution.{lang}.md)\n",
                encoding="utf-8",
            )
        parallel_check(sources)
        manifest.update(
            status="completed",
            partition_rows=len(partitions),
            contrast_rows=len(contrasts),
            closure_rows=len(closures),
            reused_pixel_cases=len(reused),
            reused_line_rows=len(lines),
            output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir()},
        )
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        manifest["content_sha256"] = digest(manifest)
        atomic_json(root / "feature-windows.manifest.json", manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    result = build(parser.parse_args().output)
    print(result["status"], result["partition_rows"], result["contrast_rows"])


if __name__ == "__main__":
    main()
