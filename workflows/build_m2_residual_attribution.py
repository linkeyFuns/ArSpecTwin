"""Attribute saved local-node errors; no new rates, populations, forwards or fits."""

import argparse
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.identifiability.spectral_residual_attribution import (
    decompose_residual,
    partition_wavelength_bands,
)
from arspectwin.learn.m1_frozen_predictor import canonical, digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows
from workflows.build_m2_te2p5_holdout import checked_parent

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "reports/m2_local_temperature_nodes_20261026_v0.1.1"
MANIFEST = "residual-attribution.manifest.json"
TEMPERATURES = (2.25, 2.75)
POLICIES = ("zero_onset", "clipped_table")
EDGES_NM = np.arange(650.0, 1100.1, 25.0)


def figures(root: Path, arrays: dict[str, Any]) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(12, 7), layout="constrained")
    centers = (EDGES_NM[:-1] + EDGES_NM[1:]) / 2
    for p, policy in enumerate(POLICIES):
        # Six displayed lines selected by mean within-candidate SSE share.
        important = np.argsort(-arrays["line_sse_fraction"][p].mean(axis=0), kind="stable")[:6]
        x = np.arange(len(important))
        for t, te in enumerate(TEMPERATURES):
            offset = (t - 0.5) * 0.38
            axes[p, 0].bar(
                x + offset,
                100 * arrays["line_sse_fraction"][p, t, important],
                width=0.38,
                label=f"Te={te:g} eV",
            )
            axes[p, 1].bar(
                centers + (t - 0.5) * 10,
                100 * arrays["band_sse_fraction"][p, t],
                width=10,
                label=f"Te={te:g} eV",
            )
        axes[p, 0].set_xticks(x, [f"{arrays['line_wavelength_nm'][i]:.2f}" for i in important])
        axes[p, 0].set(
            title=f"{policy}: integrated lines",
            xlabel="Air wavelength / nm",
            ylabel="Share of line-domain SSE / %",
        )
        axes[p, 1].set(
            title=f"{policy}: disjoint 25 nm detector bands",
            xlabel="Band center / nm",
            ylabel="Share of pixel-domain SSE / %",
        )
        for ax in axes[p]:
            ax.legend(fontsize=8)
            ax.grid(axis="y", alpha=0.2)
    for ext in ("png", "svg"):
        fig.savefig(root / f"contributions.{ext}", dpi=170)
    plt.close(fig)
    fig, axes = plt.subplots(2, 1, figsize=(11, 6), layout="constrained", sharex=True)
    for p, policy in enumerate(POLICIES):
        for t, te in enumerate(TEMPERATURES):
            axes[p].plot(
                arrays["pixel_wavelength_nm"],
                arrays["pixel_residual"][p, t],
                label=f"Te={te:g} eV",
                lw=0.8,
            )
        axes[p].axhline(0, color="black", lw=0.5)
        axes[p].set(title=policy, ylabel="Query - scaled candidate / counts")
        axes[p].legend()
    axes[-1].set_xlabel("Air wavelength / nm")
    for ext in ("png", "svg"):
        fig.savefig(root / f"signed-residuals.{ext}", dpi=170)
    plt.close(fig)


def build(output: Path) -> dict[str, Any]:
    start = perf_counter()
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [PARENT])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("independent output outside frozen artifacts required")
    _, sources = checked_parent(PARENT, "local-nodes.manifest.json")
    sources = merge_sources(
        [
            *sources,
            pin(Path(__file__)),
            pin(ROOT / "src/arspectwin/identifiability/spectral_residual_attribution.py"),
            pin(ROOT / "tests/test_spectral_residual_attribution.py"),
        ]
    )
    parallel_check(sources)
    request = read_json(PARENT / "request.snapshot.json")
    atomic = load_atomic_snapshot(Path(request["atomic_path"])).snapshot
    scores = _rows(PARENT / "holdout-scores.csv")
    with np.load(PARENT / "holdout.npz", allow_pickle=False) as h:
        saved = {k: h[k] for k in h.files}
    with np.load(PARENT / "nodes.npz", allow_pickle=False) as z:
        np.testing.assert_array_equal(
            z["transition_ids"], [t.transition_id for t in atomic.transitions]
        )
        np.testing.assert_array_equal(z["onset_policies"], POLICIES)
        pixels = z["pixel_centers_m"] * 1e9
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=sources,
        new_rate_averages=0,
        population_solves=0,
        full_spectrum_forwards=0,
        random_noise_frames=0,
        physical_parameter_optimizations=0,
        new_brightness_fits=0,
        source_review_status="unreviewed",
        default_promoted=False,
    )
    atomic_json(root / MANIFEST, m)
    try:
        line_rows: list[dict[str, Any]] = []
        pixel_rows: list[dict[str, Any]] = []
        band_rows: list[dict[str, Any]] = []
        summaries: list[dict[str, Any]] = []
        arrays: dict[str, Any] = dict(
            temperature_eV=np.array(TEMPERATURES),
            onset_policies=np.array(POLICIES),
            pixel_wavelength_nm=pixels,
            line_wavelength_nm=np.array([t.wavelength_nm for t in atomic.transitions]),
            transition_ids=np.array([t.transition_id for t in atomic.transitions]),
            band_edges_nm=EDGES_NM,
        )
        for domain, kind, offset in (
            ("line_radiance", "line", 0.0),
            ("pixel_counts", "pixel", float(saved["known_dark_counts"])),
        ):
            all_residuals, all_squared, all_fractions, all_band_fractions = [], [], [], []
            for p, policy in enumerate(POLICIES):
                for te in TEMPERATURES:
                    selected = [
                        r
                        for r in scores
                        if (r["onset_policy"], r["domain"], r["mode"], float(r["temperature_eV"]))
                        == (policy, domain, "profiled", te)
                    ]
                    if len(selected) != 1:
                        raise ValueError(
                            "one saved profiled score per policy/domain/temperature required"
                        )
                    row = selected[0]
                    i = list(saved["temperature_eV"]).index(te)
                    key = "line_radiance" if kind == "line" else "expected_counts"
                    result = decompose_residual(
                        saved["query_" + key][p],
                        saved["candidate_" + key][p, i],
                        float(row["brightness_scale"]),
                        dark_counts=offset,
                    )
                    np.testing.assert_allclose(
                        [result.total_sse, result.relative_l2],
                        [float(row["raw_sse"]), float(row["relative_l2"])],
                        rtol=1e-12,
                        atol=0,
                    )
                    common = dict(
                        onset_policy=policy,
                        temperature_eV=te,
                        candidate_id=row["candidate_id"],
                        brightness_scale=float(row["brightness_scale"]),
                    )
                    all_residuals.append(result.residual)
                    all_squared.append(result.squared_residual)
                    all_fractions.append(result.sse_fraction)
                    if kind == "line":
                        for j, transition in enumerate(atomic.transitions):
                            line_rows.append(
                                dict(
                                    common,
                                    transition_id=transition.transition_id,
                                    upper_level_id=transition.upper_level_id,
                                    lower_level_id=transition.lower_level_id,
                                    wavelength_nm=transition.wavelength_nm,
                                    residual=float(result.residual[j]),
                                    squared_residual=float(result.squared_residual[j]),
                                    sse_fraction=float(result.sse_fraction[j]),
                                )
                            )
                        parts = result.squared_residual
                    else:
                        for j, nm in enumerate(pixels):
                            pixel_rows.append(
                                dict(
                                    common,
                                    pixel_index=j,
                                    wavelength_nm=float(nm),
                                    residual=float(result.residual[j]),
                                    squared_residual=float(result.squared_residual[j]),
                                    sse_fraction=float(result.sse_fraction[j]),
                                )
                            )
                        parts, counts = partition_wavelength_bands(
                            pixels, result.squared_residual, EDGES_NM
                        )
                        shares = (
                            parts / result.total_sse
                            if result.total_sse > 0
                            else np.zeros_like(parts)
                        )
                        all_band_fractions.append(shares)
                        for j, total in enumerate(parts):
                            band_rows.append(
                                dict(
                                    common,
                                    band_index=j,
                                    left_nm=float(EDGES_NM[j]),
                                    right_nm=float(EDGES_NM[j + 1]),
                                    pixel_count=int(counts[j]),
                                    squared_residual=float(total),
                                    sse_fraction=float(shares[j]),
                                )
                            )
                    summaries.append(
                        dict(
                            common,
                            domain=domain,
                            raw_sse=result.total_sse,
                            relative_l2=result.relative_l2,
                            query_energy=result.query_energy,
                            contribution_sum=float(parts.sum()),
                            top_three_fraction=float(np.sort(parts)[-3:].sum() / result.total_sse)
                            if result.total_sse > 0
                            else 0.0,
                        )
                    )
            size = 29 if kind == "line" else 8192
            for suffix, values in (
                ("residual", all_residuals),
                ("squared_residual", all_squared),
                ("sse_fraction", all_fractions),
            ):
                arrays[f"{kind}_{suffix}"] = np.stack(values).reshape(2, 2, size)
            if kind == "pixel":
                arrays["band_sse_fraction"] = np.stack(all_band_fractions).reshape(2, 2, 18)
        contrasts = []
        for domain, rows, identity in (
            ("line_radiance", line_rows, "transition_id"),
            ("pixel_counts", band_rows, "band_index"),
        ):
            for policy in POLICIES:
                low = [
                    r for r in rows if r["onset_policy"] == policy and r["temperature_eV"] == 2.25
                ]
                high = [
                    r for r in rows if r["onset_policy"] == policy and r["temperature_eV"] == 2.75
                ]
                for lower, upper in zip(low, high, strict=True):
                    assert lower[identity] == upper[identity]
                    contrasts.append(
                        dict(
                            onset_policy=policy,
                            domain=domain,
                            identity=lower[identity],
                            wavelength_nm=lower.get("wavelength_nm", lower.get("left_nm")),
                            lower_sse=lower["squared_residual"],
                            upper_sse=upper["squared_residual"],
                            delta_sse=lower["squared_residual"] - upper["squared_residual"],
                        )
                    )
        for name, rows in (
            ("line-contributions.csv", line_rows),
            ("pixel-residuals.csv", pixel_rows),
            ("band-contributions.csv", band_rows),
            ("adjacent-contrast.csv", contrasts),
            ("summary.csv", summaries),
        ):
            _csv(root / name, rows)
        np.savez_compressed(root / "residuals.npz", **arrays)
        figures(root, arrays)
        for lang in ("zh", "en"):
            text = (
                "# 保存谱残差分解\n\n复用原亮度系数，无新拟合或物理计算。\n\n"
                if lang == "zh"
                else "# Saved residual attribution\n\n"
                "Reuse saved scales; no new fits or physical calculations.\n\n"
            )
            text += (
                "![Contributions](contributions.png)\n\n"
                "![Signed residuals](signed-residuals.png)\n\n"
                "|policy|Te/eV|domain|SSE|relative L2|top-three share|\n"
                "|---|---:|---|---:|---:|---:|\n"
            )
            for summary_row in summaries:
                text += (
                    f"|{summary_row['onset_policy']}|{summary_row['temperature_eV']:g}|"
                    f"{summary_row['domain']}|{summary_row['raw_sse']:.9g}|"
                    f"{summary_row['relative_l2']:.9g}|{summary_row['top_three_fraction']:.9g}|\n"
                )
            text += (
                "\n积分谱线与像素波段分别计账；波段不等于单条支线。贡献不是参数灵敏度或因果归因。"
                "ΔSSE>0表示该项有利于2.75eV；不推断统计显著性或实验精度。\n"
                if lang == "zh"
                else "\nIntegrated lines and detector bands are separate accounts. "
                "Bands do not identify "
                "individual branches; contributions are not sensitivities or causal attribution. "
                "Positive delta-SSE favors 2.75 eV. "
                "No statistical or experimental-accuracy claims.\n"
            )
            (root / f"results.{lang}.md").write_text(text, encoding="utf-8")
        parallel_check(sources)
        m.update(
            status="completed",
            duration_s=perf_counter() - start,
            summaries=summaries,
            line_rows=len(line_rows),
            pixel_rows=len(pixel_rows),
            band_rows=len(band_rows),
            contrast_rows=len(contrasts),
            output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir() if p.name != MANIFEST},
        )
        m["content_sha256"] = digest(m)
    except Exception as error:
        m.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        raise
    finally:
        atomic_json(root / MANIFEST, m)
    return m


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    result = build(parser.parse_args().output)
    print(canonical({k: result[k] for k in ("status", "duration_s", "summaries")}).decode())
