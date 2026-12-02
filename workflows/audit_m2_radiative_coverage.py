"""One-shot M2 radiative-input audit; no CR solve, rate fabrication or old replay."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.atomic import (
    load_atomic_snapshot,
    snapshot_from_nist_asd_tsv,
    write_atomic_snapshot_yaml,
)
from arspectwin.kinetics.radiative_coverage import compare_radiative_coverage
from arspectwin.learn.m1_frozen_predictor import digest, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.simulate.m1_planned_exposure_job import safe_output

MANIFEST = "radiative-coverage.manifest.json"
WORKSPACE = Path(__file__).resolve().parents[1]


def inspect(directory: Path) -> dict[str, Any]:
    no_links(directory.absolute())
    root = directory.resolve()
    result = read_json(root / MANIFEST)
    if result["content_sha256"] != digest(
        {k: v for k, v in result.items() if k != "content_sha256"}
    ):
        raise ValueError("audit manifest content mismatch")
    actual = {}
    for path in root.iterdir():
        no_links(path)
        if not path.is_file():
            raise ValueError("flat radiative audit inventory required")
        if path.name != MANIFEST:
            actual[path.name] = pin(path)["sha256"]
    if result["directory"] != str(root) or actual != result["output_hashes"]:
        raise ValueError("radiative audit identity/inventory mismatch")
    for record in result["source_bindings"]:
        path = Path(record["path"])
        no_links(path)
        if pin(path)["sha256"] != record["sha256"]:
            raise ValueError("radiative audit source identity mismatch")
    return result


def build(raw: Path, baseline: Path, output: Path) -> dict[str, Any]:
    for path in (raw.absolute(), baseline.absolute(), output.absolute()):
        no_links(path)
    raw, baseline, root = raw.resolve(), baseline.resolve(), output.resolve()
    safe_output(root, [raw, baseline])
    if any(list(p.glob("*.manifest.json")) or list(p.glob("*.state.json")) for p in root.parents):
        raise ValueError("output inside a frozen result directory is forbidden")
    paths = [
        raw,
        baseline,
        Path(__file__),
        WORKSPACE / "src/arspectwin/kinetics/radiative_coverage.py",
        WORKSPACE / "src/arspectwin/atomic/nist.py",
        WORKSPACE / "src/arspectwin/atomic/io.py",
        WORKSPACE / "src/arspectwin/schemas.py",
    ]
    bindings = [pin(path) for path in paths]
    loaded = load_atomic_snapshot(baseline)
    if (
        len(loaded.snapshot.sources) != 1
        or loaded.snapshot.sources[0].source_hash != pin(raw)["sha256"]
    ):
        raise ValueError("raw export identity differs from baseline source")
    source = loaded.snapshot.sources[0]
    candidate = snapshot_from_nist_asd_tsv(
        raw,
        wavelength_min_nm=600,
        wavelength_max_nm=1500,
        access_date=source.access_date,
        source_version=source.source_version,
        only_4p_to_4s=True,
        require_observed_wavelength=False,
    )
    result = compare_radiative_coverage(loaded.snapshot, candidate, window_nm=(650, 950))
    for record in bindings:
        if pin(Path(record["path"]))["sha256"] != record["sha256"]:
            raise ValueError("source identity changed while reading")
    root.mkdir(parents=True, exist_ok=False)
    manifest: dict[str, Any] = dict(
        status="running",
        directory=str(root),
        created_utc=now(),
        source_bindings=bindings,
        error=None,
        physical_lifetime_completeness_proven=False,
        human_review_granted=False,
        CR_solves=0,
        fits=0,
        new_collision_rates=0,
    )
    try:
        write_atomic_snapshot_yaml(candidate, root / "candidate-atomic.yaml")
        atomic_json(root / "radiative-coverage.json", result)
        for name, rows, fields in (
            ("upper-level-losses.csv", result["upper_levels"], list(result["upper_levels"][0])),
            (
                "added-branches.csv",
                result["added_branches"],
                [
                    "transition_id",
                    "upper_level_id",
                    "lower_level_id",
                    "wavelength_nm",
                    "wavelength_kind",
                    "einstein_a_s",
                    "reason",
                ],
            ),
        ):
            with (root / name).open("x", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        rows = result["upper_levels"]
        x = np.arange(len(rows))
        fig, axes = plt.subplots(1, 2, figsize=(13, 4.9), layout="constrained")
        for offset, field, label, color in (
            (-0.24, "baseline_A_sum_s", "Baseline: observed 650-950 nm", "#34576F"),
            (0, "candidate_in_window_A_sum_s", "Candidate: all in-window", "#D17B34"),
            (0.24, "candidate_A_sum_s", "Candidate: 600-1500 nm", "#599C9A"),
        ):
            axes[0].bar(
                x + offset, [r[field] / 1e6 for r in rows], width=0.24, label=label, color=color
            )
        labels = [f"{r['energy_eV']:.3f}\nJ={r['j_value'] or '?'}" for r in rows]
        axes[0].set(
            xticks=x,
            xticklabels=labels,
            xlabel="Upper-level energy / eV and J",
            ylabel="Known branch sum / 10$^6$ s$^{-1}$",
            title="Display selection is not a kinetic loss inventory",
        )
        axes[0].legend(fontsize=8)
        axes[1].bar(
            x, [100 * (1 - r["baseline_over_candidate_A_sum"]) for r in rows], color="#D17B34"
        )
        axes[1].set(
            xticks=x,
            xticklabels=labels,
            xlabel="Upper-level energy / eV and J",
            ylabel="Added A / candidate known sum / %",
            title="Newly admitted branches, not total physical coverage",
        )
        for axis in axes:
            axis.tick_params(axis="x", labelrotation=45, labelsize=8)
            axis.grid(axis="y", alpha=0.2)
            axis.set_axisbelow(True)
        for extension in ("png", "svg"):
            fig.savefig(root / f"radiative-losses.{extension}", dpi=170)
        plt.close(fig)
        for language in ("zh", "en"):
            title = (
                "M2辐射分支覆盖核对" if language == "zh" else "M2 radiative-branch coverage audit"
            )
            note = (
                "同一NIST原始导出、相同能级和保留跃迁；新快照只是更宽的候选集，不证明寿命完整，不授予人工审核，不修改旧输入。本步不解CR、不生成碰撞速率、不拟合。"
                if language == "zh"
                else (
                    "Same raw NIST export, levels and retained transitions. Wider candidate only, "
                    "not proof of complete lifetime data or human approval. No old input edits, "
                    "CR solve, collision-rate generation or fit."
                )
            )
            text = (
                f"# {title}\n\n{note}\n\nBaseline: {len(loaded.snapshot.transitions)}; "
                f"candidate: {len(candidate.transitions)}; "
                f"added: {len(result['added_branches'])}.\n\n"
                "![Known radiative losses](radiative-losses.png)\n\n"
                "[Upper levels](upper-level-losses.csv) / [Added branches](added-branches.csv) / "
                "[Candidate input](candidate-atomic.yaml)\n"
            )
            with (root / f"results.{language}.md").open("x", encoding="utf-8") as stream:
                stream.write(text)
        manifest.update(status="completed")
    except Exception as error:
        manifest.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
    for record in bindings:
        if pin(Path(record["path"]))["sha256"] != record["sha256"]:
            manifest.update(
                status="failed", error=dict(type="SourceIdentityChanged", message=record["path"])
            )
    manifest["output_hashes"] = {p.name: pin(p)["sha256"] for p in root.iterdir() if p.is_file()}
    manifest["content_sha256"] = digest(manifest)
    atomic_json(root / MANIFEST, manifest)
    return inspect(root)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--raw", type=Path, default=WORKSPACE / "data/raw/nist_asd_ArI_nist_export_20260911.txt"
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        default=WORKSPACE / "data/processed/ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml",
    )
    args = parser.parse_args()
    result = build(args.raw, args.baseline, args.output)
    print(json.dumps({k: result[k] for k in ("status", "directory", "error")}, ensure_ascii=False))
    if result["status"] != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
