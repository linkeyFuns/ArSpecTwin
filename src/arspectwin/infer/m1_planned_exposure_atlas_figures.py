"""Render a three-point atlas from saved arrays and scores; no scientific model calls."""

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.infer.m1_planned_exposure_atlas_constants import ARRAYS, MANIFEST
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json

COLORS = {"constant_wavelength": "#244f83", "constant_velocity": "#cf6b2e"}
LABELS = {"constant_wavelength": "Constant wavelength", "constant_velocity": "Constant velocity"}


def _save(fig: Any, root: Path, name: str) -> None:
    for suffix in ("png", "svg"):
        fig.savefig(root / f"{name}.{suffix}", dpi=180, facecolor="white")
    plt.close(fig)


def _legend(ax: Any) -> None:
    if ax.get_legend_handles_labels()[0]:
        ax.legend(fontsize=8)


def render_atlas(root: Path) -> None:
    names = ("three-point-native-fits", "three-point-recovery")
    if any((root / f"{name}.{ext}").exists() for name in names for ext in ("png", "svg")):
        raise FileExistsError("atlas figures are write-once")
    result = read_json(root / MANIFEST)
    observations, slots = result["observations"], result["slots"]
    sources = [pin(root / name) for name in (MANIFEST, ARRAYS)]
    with np.load(root / ARRAYS, allow_pickle=False) as data:
        x, y = data["pixel_centers_m"].copy() * 1e9, data["observed_counts"].copy()
        masks, fits = data["usable_mask"].copy(), data["fitted_counts"].copy()
        residuals = data["weighted_residuals"].copy()
    jobs = list(dict.fromkeys(o["job_key"] for o in observations))
    with plt.rc_context({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False}):
        fig, axes = plt.subplots(len(jobs), 2, figsize=(13, 3.05 * len(jobs)), squeeze=False)
        for j, job in enumerate(jobs):
            candidates = [o for o in observations if o["job_key"] == job and o["status"] == "ready"]
            record = next(
                (o for o in candidates if o["noise_mode"] != "off"),
                candidates[0] if candidates else None,
            )
            left, right = axes[j]
            if record is None:
                left.text(
                    0.5, 0.5, "Source blocked; retained", transform=left.transAxes, ha="center"
                )
                continue
            i = record["observation_index"]
            window = (x >= 810.2) & (x <= 812.8)
            left.step(
                x[window],
                y[i, window],
                where="mid",
                color="#26313d",
                lw=1.4,
                label="Saved observation",
            )
            for si, slot in enumerate(slots):
                if slot["observation_index"] != i:
                    continue
                mode = slot["mode"]
                left.step(
                    x[window],
                    fits[si, window],
                    where="mid",
                    color=COLORS[mode],
                    lw=1.0,
                    ls="--" if mode == "constant_velocity" else "-",
                    label=LABELS[mode],
                )
                right.plot(
                    x[masks[i]],
                    residuals[si, masks[i]],
                    color=COLORS[mode],
                    lw=0.5,
                    alpha=0.8,
                    label=LABELS[mode],
                )
            left.set(
                title=f"{job}, saved draw {record['draw_index']}, {record['exposure_s']:g} s",
                xlabel="Air wavelength / nm",
                ylabel="Native pixel counts",
                xlim=(810.2, 812.8),
            )
            right.set(
                title="Unchanged saved weights and mask",
                xlabel="Air wavelength / nm",
                ylabel="(fit - observation) / saved sigma",
                xlim=(650, 950),
            )
            right.axhline(0, color="#808991", lw=0.6)
            for ax in (left, right):
                ax.grid(alpha=0.18)
        for ax in axes[0]:
            _legend(ax)
        fig.suptitle("Three-point planned-exposure atlas: saved native fits", y=0.985)
        fig.tight_layout(rect=(0, 0.035, 1, 0.955))
        fig.text(
            0.5,
            0.015,
            "Native pixel steps, not intrinsic continuous spectra. "
            "Atlas merging performs no sampling or refitting.",
            ha="center",
            fontsize=9,
        )
        _save(fig, root, names[0])

        fig, axes = plt.subplots(2, 2, figsize=(13.5, 8))
        positions = np.arange(len(observations))
        labels = [f"{o['job_key'][-3:]}/{o['draw_index']}\n{o['noise_mode']}" for o in observations]
        costs = [
            p["wavelength_minus_velocity_chi_square"]
            if p["wavelength_minus_velocity_chi_square"] is not None
            else np.nan
            for p in result["summary"]["pairs"]
        ]
        axes[0, 0].bar(positions, costs, color="#406681", width=0.6)
        axes[0, 0].set(
            title="Same-observation cost difference",
            ylabel="chi-square(wavelength) - chi-square(velocity)",
        )
        velocity, truth = np.full(len(observations), np.nan), np.full(len(observations), np.nan)
        for slot in slots:
            i, mode = slot["observation_index"], slot["mode"]
            if slot["parameters_SI"] is None:
                continue
            if mode == "constant_velocity":
                velocity[i] = slot["parameters_SI"][2]
                reference = slot.get("synthetic_reference_parameters_velocity_SI")
                if reference is not None:
                    truth[i] = reference[2]
            score = slot.get("synthetic_score")
            if score is not None:
                offset = -0.12 if mode == "constant_wavelength" else 0.12
                for ax, index, factor in ((axes[1, 0], 0, 1), (axes[1, 1], 2, 1e12)):
                    ax.scatter(
                        i + offset,
                        score["common_absolute_errors_SI"][index] * factor,
                        s=30,
                        color=COLORS[mode],
                        label=LABELS[mode] if i == 0 else None,
                    )
        axes[0, 1].scatter(
            positions,
            velocity,
            color=COLORS["constant_velocity"],
            s=34,
            label="Recovered velocity sigma",
        )
        axes[0, 1].scatter(
            positions, truth, color="#26313d", marker="x", s=42, label="Declared synthetic source"
        )
        axes[0, 1].set(title="Matched-law recovery", ylabel="Velocity sigma / m s$^{-1}$")
        axes[1, 0].set(
            title="Post-fit excitation-temperature error", ylabel="Estimated - reference / K"
        )
        pivot = result["common_contract"]["context"]["display_pivot_wavelength_m"] * 1e9
        axes[1, 1].set(
            title="Post-fit equivalent wavelength-width error",
            ylabel=f"Sigma error at {pivot:g} nm / pm",
        )
        for ax in axes.flat:
            ax.set_xticks(positions, labels, fontsize=7)
            ax.grid(axis="y", alpha=0.18)
            _legend(ax)
        for ax in (axes[0, 0], axes[1, 0], axes[1, 1]):
            ax.axhline(0, color="#808991", lw=0.7)
        fig.suptitle("Three planned exposures: ideal and noisy rows kept separate", y=0.985)
        fig.tight_layout(rect=(0, 0.07, 1, 0.945))
        fig.text(
            0.5,
            0.025,
            "Saved-only union; no confidence intervals. Two noisy draws per source "
            "are descriptive, not precision estimates.",
            ha="center",
            fontsize=9,
        )
        _save(fig, root, names[1])
    for lang in ("zh", "en"):
        heading = (
            "三速度点规划曝光恢复图谱"
            if lang == "zh"
            else "Three-point planned-exposure recovery atlas"
        )
        note = (
            "只读合并保存结果，不抽样、不重新拟合。理想谱与含噪谱分开；没有置信区间。激发温度不是电子温度。"
            if lang == "zh"
            else "Saved-only union without sampling or refitting. Ideal and noisy "
            "rows are separate; no confidence intervals. "
            "Excitation temperature is not electron temperature."
        )
        table = "\n".join(
            f"|{s['job_key']}/{s['draw_index']}|{s['mode']}|{s['status']}|"
            f"{s.get('chi_square')}|{s['endpoint_CPU_status']}|"
            for s in slots
        )
        (root / f"planned-atlas.{lang}.md").write_text(
            f"# {heading}\n\n{note}\n\n|Source/draw|Law|Status|Cost|CPU check|\n"
            f"|---|---|---|---:|---|\n{table}\n\n![Native fits](three-point-native-fits.png)\n\n"
            "![Recovery diagnostics](three-point-recovery.png)\n\n"
            "[SI parameters](parameters-SI.csv) / [Attempts](attempts.csv) / "
            "[Paired costs](paired-costs.csv)\n",
            encoding="utf-8",
        )
    (root / "render-receipt.json").write_bytes(
        canonical(
            dict(
                status="rendered_pending_manual_layout_review",
                source_bindings=sources,
                outputs=[pin(root / f"{name}.{ext}") for name in names for ext in ("png", "svg")],
                scientific_evaluations=0,
            )
        )
    )
