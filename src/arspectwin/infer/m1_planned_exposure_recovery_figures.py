"""Saved-only native fit/residual and post-fit synthetic diagnostics; no model evaluations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json

COLORS = {"constant_wavelength": "#244f83", "constant_velocity": "#cf6b2e"}
LABELS = {"constant_wavelength": "Constant wavelength", "constant_velocity": "Constant velocity"}


def _save(fig: Any, root: Path, name: str) -> None:
    for suffix in ("png", "svg"):
        fig.savefig(root / f"{name}.{suffix}", dpi=180, facecolor="white")
    plt.close(fig)


def render_recovery(root: Path) -> None:
    names = ("planned-recovery-fit", "planned-recovery-diagnostics")
    if any((root / f"{name}.{suffix}").exists() for name in names for suffix in ("png", "svg")):
        raise FileExistsError("saved recovery figures are write-once; use an independent renderer")
    result = read_json(root / "planned-recovery.manifest.json")
    sources = [
        pin(root / name)
        for name in (
            "planned-recovery.inputs.json",
            "planned-recovery.manifest.json",
            "planned-recovery.npz",
        )
    ]
    observations, slots = result["observations"], result["slots"]
    with np.load(root / "planned-recovery.npz", allow_pickle=False) as data:
        x = data["pixel_centers_m"].copy() * 1e9
        y = data["observed_counts"].copy()
        masks = data["usable_mask"].copy()
        fitted = data["fitted_counts"].copy()
        residuals = data["weighted_residuals"].copy()
    jobs = list(dict.fromkeys(r["job_key"] for r in observations))
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(len(jobs), 2, figsize=(12.8, 3.2 * len(jobs)), squeeze=False)
    for row, job in enumerate(jobs):
        candidates = [r for r in observations if r["job_key"] == job and r["status"] == "ready"]
        record = next(
            (r for r in candidates if r["noise_mode"] != "off"),
            candidates[0] if candidates else None,
        )
        if record is None:
            for ax in axes[row]:
                ax.text(
                    0.5, 0.5, "No ready source observation", transform=ax.transAxes, ha="center"
                )
            continue
        i = record["observation_index"]
        selected = (x >= 810.2) & (x <= 812.8)
        ax, residual_ax = axes[row]
        ax.step(
            x[selected],
            y[i, selected],
            where="mid",
            color="#26313d",
            lw=1.5,
            label="Saved observation",
        )
        for si, slot in enumerate(slots):
            if slot["observation_index"] != i:
                continue
            mode = slot["mode"]
            ax.step(
                x[selected],
                fitted[si, selected],
                where="mid",
                color=COLORS[mode],
                lw=1.1,
                ls="--" if mode == "constant_velocity" else "-",
                label=LABELS[mode],
            )
            residual_ax.plot(
                x[masks[i]],
                residuals[si, masks[i]],
                color=COLORS[mode],
                lw=0.55,
                alpha=0.8,
                label=LABELS[mode],
            )
        ax.set(
            title=f"{job}, draw {record['draw_index']}, {record['exposure_s']:g} s",
            xlabel="Air wavelength / nm",
            ylabel="Native pixel counts",
            xlim=(810.2, 812.8),
        )
        residual_ax.set(
            title="Same saved weights and mask",
            xlabel="Air wavelength / nm",
            ylabel="(fit - observation) / saved sigma",
            xlim=(650, 950),
        )
        residual_ax.axhline(0, color="#808991", lw=0.6)
        for panel in (ax, residual_ax):
            panel.grid(alpha=0.18)
    axes[0, 0].legend(fontsize=8, loc="upper left")
    axes[0, 1].legend(fontsize=8, loc="upper left")
    fig.suptitle("Planned exposure: paired native fits and weighted residuals", y=0.985)
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    fig.text(
        0.5,
        0.015,
        "Steps are native pixel counts, not continuous intrinsic profiles. "
        "Fixed nominal ILSF; local WLS fits.",
        ha="center",
        fontsize=9,
    )
    _save(fig, root, names[0])

    fig, axes = plt.subplots(2, 2, figsize=(12.8, 7.7))
    positions = np.arange(len(observations))
    labels = [f"{r['job_key'][-3:]}/{r['draw_index']}\n{r['noise_mode']}" for r in observations]
    deltas = [
        r["wavelength_minus_velocity_chi_square"]
        if r["wavelength_minus_velocity_chi_square"] is not None
        else np.nan
        for r in result["summary"]["pairs"]
    ]
    axes[0, 0].bar(positions, deltas, color="#406681", width=0.58)
    axes[0, 0].set(
        title="Same-observation cost difference",
        ylabel="chi-square(wavelength) - chi-square(velocity)",
    )
    velocity, truth_velocity = (
        np.full(len(observations), np.nan),
        np.full(len(observations), np.nan),
    )
    for slot in slots:
        if slot["parameters_SI"] is None:
            continue
        i, mode = slot["observation_index"], slot["mode"]
        if mode == "constant_velocity":
            velocity[i] = slot["parameters_SI"][2]
            reference = slot.get("synthetic_reference_parameters_velocity_SI")
            if reference is not None:
                truth_velocity[i] = reference[2]
        score = slot.get("synthetic_score")
        if score is not None:
            offset = -0.12 if mode == "constant_wavelength" else 0.12
            axes[1, 0].scatter(
                i + offset,
                score["common_absolute_errors_SI"][0],
                color=COLORS[mode],
                s=32,
                label=LABELS[mode] if i == 0 else None,
            )
            axes[1, 1].scatter(
                i + offset,
                score["common_absolute_errors_SI"][2] * 1e12,
                color=COLORS[mode],
                s=32,
                label=LABELS[mode] if i == 0 else None,
            )
    axes[0, 1].scatter(
        positions,
        velocity,
        color=COLORS["constant_velocity"],
        s=36,
        label="Recovered velocity sigma",
    )
    axes[0, 1].scatter(
        positions,
        truth_velocity,
        color="#26313d",
        marker="x",
        s=42,
        label="Declared synthetic source",
    )
    axes[0, 1].set(title="Matched-law recovery", ylabel="Line-of-sight velocity sigma / m s$^{-1}$")
    axes[0, 1].legend(fontsize=8)
    axes[1, 0].set(
        title="Post-fit excitation-temperature error", ylabel="Estimated - synthetic reference / K"
    )
    axes[1, 1].set(
        title="Post-fit width error at display pivot",
        ylabel="Equivalent sigma error at 800 nm / pm",
    )
    for ax in axes.flat:
        ax.set_xticks(positions, labels, fontsize=8)
        ax.grid(axis="y", alpha=0.18)
    for ax in (axes[0, 0], axes[1, 0], axes[1, 1]):
        ax.axhline(0, color="#808991", lw=0.7)
    axes[1, 0].legend(fontsize=8)
    axes[1, 1].legend(fontsize=8)
    fig.suptitle(
        "Planned 0.4 s exposure: ideal ablation and two noisy draws kept separate", y=0.985
    )
    fig.tight_layout(rect=(0, 0.065, 1, 0.94))
    fig.text(
        0.5,
        0.025,
        "No confidence intervals; two noisy draws per source are descriptive only. "
        "Cost difference is not a model probability.",
        ha="center",
        fontsize=9,
    )
    _save(fig, root, names[1])
    for lang in ("zh", "en"):
        heading = (
            "规划曝光的同观测双展宽恢复"
            if lang == "zh"
            else "Paired width-law recovery of planned exposures"
        )
        note = (
            "同一保存观测、权重、掩码和曝光；不重新抽样。off与含噪行分开；真值仅事后评分，不用于初值。局部拟合，不计算置信区间。激发温度不是电子温度。"
            if lang == "zh"
            else "Same saved observations, weights, masks and exposure; no resampling. "
            "off and noise are separate; truth is post-fit only, not initialization. "
            "Local WLS, no confidence intervals. "
            "Excitation temperature is not electron temperature."
        )
        table = "\n".join(
            f"|{s['job_key']} / {s['draw_index']}|{s['mode']}|{s['status']}|"
            f"{s.get('chi_square')}|{s['endpoint_CPU_status']}|"
            for s in slots
        )
        (root / f"planned-recovery.{lang}.md").write_text(
            f"# {heading}\n\n{note}\n\n|Source/draw|Law|Status|Cost|CPU check|\n"
            f"|---|---|---|---:|---|\n{table}\n\n![Native fits](planned-recovery-fit.png)\n\n"
            "![Diagnostics](planned-recovery-diagnostics.png)\n\n"
            "[SI parameters](parameters-SI.csv) / [Attempts](attempts.csv) / "
            "[Pairs](paired-costs.csv)\n",
            encoding="utf-8",
        )
    outputs = [root / f"{name}.{suffix}" for name in names for suffix in ("png", "svg")]
    (root / "render-receipt.json").write_bytes(
        canonical(
            dict(
                status="rendered_pending_manual_layout_review",
                source_bindings=sources,
                outputs=[pin(p) for p in outputs],
                scientific_evaluations=0,
            )
        )
    )
