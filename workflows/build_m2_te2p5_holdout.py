"""Deterministic saved Te2.5 holdout comparison; no rate/CR/forward/noise calls."""

import argparse
from pathlib import Path
from time import perf_counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from arspectwin.identifiability.deterministic_spectrum_distance import compare_saved_spectra
from arspectwin.infer.m2_demo_observations import require_matching_spectrum_contract
from arspectwin.learn.m1_frozen_predictor import canonical, digest, merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows.build_m2_ngfsrdw_comparison import _csv, _rows

ROOT = Path(__file__).resolve().parents[1]
QUERY = ROOT / "reports/m2_te2p5_forward_20261025_v0.1.1"
LIBRARY = ROOT / "reports/m2_full_pixel_library_20261023_v0.1.0"
POLICIES = ("zero_onset", "clipped_table")
TEMPERATURES = (1.0, 2.0, 3.0, 4.0, 5.0)
MANIFEST = "holdout.manifest.json"


def checked_parent(root: Path, name: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    no_links(root.absolute())
    value = read_json(root / name)
    if (
        value.get("status") != "completed"
        or value.get("error") is not None
        or value.get("content_sha256")
        != digest({k: v for k, v in value.items() if k != "content_sha256"})
    ):
        raise ValueError("completed source-bound artifact required")
    sources = [*value["source_bindings"], pin(root / name)]
    for relative, expected in value["output_hashes"].items():
        path = root / relative
        no_links(path.absolute())
        if not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("parent output escape")
        row = pin(path)
        if row["sha256"] != expected:
            raise ValueError("parent output hash mismatch")
        sources.append(row)
    parallel_check(sources)
    return value, sources


def select_fixed_candidates(
    rows: list[dict[str, str]],
    candidate_ids: list[str],
    query_spec: dict[str, Any],
    library_spec: dict[str, Any],
) -> list[list[int]]:
    require_matching_spectrum_contract(query_spec, library_spec)
    if query_spec["instrument"]["exposure_s"] != library_spec["instrument"]["exposure_s"]:
        raise ValueError("exact saved exposure required; no implicit rescaling")
    if len(rows) != len(candidate_ids) or [r["candidate_id"] for r in rows] != candidate_ids:
        raise ValueError("ordered candidate labels must match the saved pixel library")
    selected = []
    for policy in POLICIES:
        group = []
        for temperature in TEMPERATURES:
            found = [
                i
                for i, r in enumerate(rows)
                if (
                    r["onset_policy"] == policy
                    and float(r["temperature_eV"]) == temperature
                    and float(r["density_m3"]) == 1e16
                    and float(r["beta_1s4"]) == 0.01
                    and float(r["beta_1s2"]) == 0.1
                )
            ]
            if len(found) != 1:
                raise ValueError("one exact same-policy/density/beta candidate per Te required")
            group.append(found[0])
        selected.append(group)
    return selected


def figures(
    root: Path, rows: list[dict[str, Any]], pixels: Any, query: Any, candidates: Any, dark: float
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained")
    for p, policy in enumerate(POLICIES):
        for d, domain in enumerate(("line_radiance", "pixel_counts")):
            for mode, marker in (("fixed", "o"), ("profiled", "s")):
                values = sorted(
                    [
                        r
                        for r in rows
                        if (r["onset_policy"], r["domain"], r["mode"]) == (policy, domain, mode)
                    ],
                    key=lambda r: r["temperature_eV"],
                )
                axes[d, p].plot(
                    TEMPERATURES, [r["relative_l2"] for r in values], marker=marker, label=mode
                )
            axes[d, p].set(
                title=f"{policy} / {domain}",
                xlabel="Candidate Te / eV",
                ylabel="L2 residual / query signal L2",
                yscale="log",
            )
            axes[d, p].legend()
    for extension in ("png", "svg"):
        fig.savefig(root / f"distances.{extension}", dpi=170)
    plt.close(fig)
    fig, axes = plt.subplots(2, 2, figsize=(12, 7), layout="constrained")
    for p, policy in enumerate(POLICIES):
        axes[p, 0].plot(pixels * 1e9, query[p], color="black", label="saved Te2.5 query", lw=0.9)
        for mode in ("fixed", "profiled"):
            winner = next(
                r
                for r in rows
                if (r["onset_policy"], r["domain"], r["mode"], r["rank"])
                == (policy, "pixel_counts", mode, 1)
            )
            index = TEMPERATURES.index(winner["temperature_eV"])
            prediction = dark + winner["brightness_scale"] * (candidates[p, index] - dark)
            label = f"{mode}: Te{winner['temperature_eV']:g}, a={winner['brightness_scale']:.4g}"
            axes[p, 0].plot(pixels * 1e9, prediction, label=label, lw=0.7, alpha=0.8)
            axes[p, 1].plot(pixels * 1e9, prediction - query[p], label=mode, lw=0.7)
        axes[p, 0].set(
            title=f"{policy}: nearest saved candidates", ylabel="Expected counts / pixel"
        )
        axes[p, 1].set(title="Prediction - saved query", ylabel="Count residual")
        for ax in axes[p]:
            ax.set(xlabel="Air wavelength / nm")
            ax.legend(fontsize=8)
    for extension in ("png", "svg"):
        fig.savefig(root / f"spectra-residuals.{extension}", dpi=170)
    plt.close(fig)


def report(root: Path, rows: list[dict[str, Any]], dark: float) -> None:
    for lang in ("zh", "en"):
        text = (
            "# Te2.5确定性留出比较\n\n复用保存结果；ne=1e16 m^-3、β=0.01/0.1固定。"
            "两onset政策分别对照，不合并排名。29支线辐亮度与8192像素期望分别评分，"
            "原始SSE单位不同，不能跨域相加。固定亮度a=1；补偿a=max(0,x·y/x·x)，"
            "x与y均先扣除已知暗计数。相对距离=残差L2/查询信号L2。"
            "像素采用全部预ADC期望，等权、无随机噪声或方差模型；不是χ²。"
            "候选像素来自原29线响应基底库，按保存曝光线性换算，未重新传播。"
            "原keep_first、34/40逐级、unreviewed、外给β和闭合缺项保留。\n\n"
            if lang == "zh"
            else "# Deterministic Te = 2.5 eV holdout comparison\n\n"
            "Reuse saved results at ne = 1e16 m^-3 and betas = 0.01/0.1. Compare onset policies "
            "separately. Score 29 branch radiances and 8192 expected pixels separately; raw SSE "
            "units differ and are never pooled. Fixed brightness uses a = 1. The profile uses "
            "a = max(0, x.y / x.x) after known-dark subtraction. Relative distance is residual "
            "L2 divided by query-signal L2. All pre-ADC pixels have equal weights, without a "
            "noise variance model; this is not chi-square. Candidate pixels reuse the saved "
            "29-line response library at the saved exposure, without new propagation. The "
            "keep_first policy, 34/40 stepwise coverage, unreviewed sources, external betas "
            "and closure gaps remain.\n\n"
        )
        text += f"Exposure=0.1 s; known dark={dark:.17g} counts/pixel.\n\n"
        text += "| onset | domain | mode | first Te/eV | scale | raw SSE | relative L2 |\n"
        text += "|---|---|---|---:|---:|---:|---:|\n"
        for r in rows:
            if r["rank"] == 1:
                text += (
                    f"|{r['onset_policy']}|{r['domain']}|{r['mode']}|{r['temperature_eV']:g}|"
                    f"{r['brightness_scale']:.9g}|{r['raw_sse']:.9g}|{r['relative_l2']:.9g}|\n"
                )
        text += (
            "\n![Distances](distances.png)\n\n"
            "![Saved pixel spectra and residuals](spectra-residuals.png)\n\n"
        )
        text += (
            "40条原始分数见scores.csv；8组排名仅在给定5候选/固定ne与β/同政策内成立。"
            "2.5 eV不在候选库中，首位候选不代表恢复2.5 eV。20次解析亮度投影，"
            "0新速率平均/CR/完整正演/噪声/物理参数优化；不是连续Te恢复、置信区间或实验精度。\n"
            if lang == "zh"
            else "The 40 raw score rows are in scores.csv. Eight rankings apply only to five "
            "candidates at fixed ne/betas within the same policy. Te = 2.5 eV is absent from "
            "the library; the first candidate does not recover 2.5 eV. There are 20 analytic "
            "brightness projections and zero new rate averages, CR solves, full forwards, "
            "noise draws or physical parameter optimizations. No continuous-Te recovery, "
            "confidence interval or experimental accuracy is established.\n"
        )
        (root / f"results.{lang}.md").write_text(text, encoding="utf-8")


def build(output: Path) -> dict[str, Any]:
    start = perf_counter()
    no_links(output.absolute())
    root = output.resolve()
    safe_output(root, [QUERY, LIBRARY])
    if any(list(p.glob("*.manifest.json")) for p in root.parents):
        raise ValueError("output inside frozen artifacts forbidden")
    qm, qs = checked_parent(QUERY, "te2p5.manifest.json")
    _, ls = checked_parent(LIBRARY, "full-library.manifest.json")
    if [qm[k] for k in ("temperature_eV", "electron_density_m3", "beta_1s4", "beta_1s2")] != [
        2.5,
        1e16,
        0.01,
        0.1,
    ]:
        raise ValueError("saved query must match the authorized fixed condition")
    qspec = read_json(QUERY / "request.snapshot.json")["spectrum_request"]
    lspec = read_json(LIBRARY / "request.snapshot.json")["spectrum_request"]
    instrument = qspec["instrument"]
    if instrument["nonlinearity_curvature"] != 0:
        raise ValueError("linear preADC expectation required")
    dark = instrument["exposure_s"] * instrument["dark_rate_counts_s"]
    with (
        np.load(QUERY / "spectra.npz", allow_pickle=False) as q,
        np.load(LIBRARY / "pixel-library.npz", allow_pickle=False) as lib,
        np.load(LIBRARY / "line-basis.npz", allow_pickle=False) as basis,
    ):
        indices = select_fixed_candidates(
            _rows(LIBRARY / "library.csv"), lib["candidate_ids"].tolist(), qspec, lspec
        )
        if (
            not np.array_equal(q["onset_policies"], POLICIES)
            or not np.array_equal(q["pixel_centers_m"], lib["pixel_centers_m"])
            or not np.array_equal(q["transition_ids"], basis["transition_ids"])
        ):
            raise ValueError("exact policy, pixel and branch axes required")
        pixels = q["pixel_centers_m"]
        query_lines, query_counts = q["line_radiance_W_m2_sr"], q["expected_linear_counts"]
        candidate_lines = lib["line_radiance_W_m2_sr"][indices]
        candidate_counts = lib["source_rate_counts_s"][indices] * instrument["exposure_s"] + dark
        candidate_ids = lib["candidate_ids"][indices]
    bindings = merge_sources(
        [
            *qs,
            *ls,
            pin(Path(__file__)),
            pin(ROOT / "src/arspectwin/identifiability/deterministic_spectrum_distance.py"),
        ]
    )
    root.mkdir(parents=True, exist_ok=False)
    m: dict[str, Any] = dict(
        status="running",
        error=None,
        created_utc=now(),
        source_bindings=bindings,
        method="saved_fixed_ne_beta_same_onset_analytic_brightness",
        source_review_status=qm["source_review_status"],
        rights=qm["rights"],
        default_promoted=False,
        continuous_Te_inversion=False,
        sse_units={"line_radiance": "(W m^-2 sr^-1)^2", "pixel_counts": "counts^2"},
        new_rate_averages=0,
        population_solves=0,
        full_spectrum_forwards=0,
        random_noise_frames=0,
        physical_parameter_optimizations=0,
        analytic_brightness_projections=0,
    )
    atomic_json(root / MANIFEST, m)
    try:
        rows: list[dict[str, Any]] = []
        for domain, query, candidates, known_dark in (
            ("line_radiance", query_lines, candidate_lines, 0.0),
            ("pixel_counts", query_counts, candidate_counts, dark),
        ):
            for p, policy in enumerate(POLICIES):
                for t, temperature in enumerate(TEMPERATURES):
                    result = compare_saved_spectra(
                        query[p], candidates[p, t], dark_counts=known_dark
                    )
                    m["analytic_brightness_projections"] += 1
                    for mode in ("fixed", "profiled"):
                        rows.append(
                            dict(
                                onset_policy=policy,
                                domain=domain,
                                mode=mode,
                                candidate_id=str(candidate_ids[p, t]),
                                temperature_eV=temperature,
                                brightness_scale=1.0
                                if mode == "fixed"
                                else result.brightness_scale,
                                raw_sse=getattr(result, mode + "_sse"),
                                relative_l2=getattr(result, mode + "_relative_l2"),
                            )
                        )
        for policy in POLICIES:
            for domain in ("line_radiance", "pixel_counts"):
                for mode in ("fixed", "profiled"):
                    group = [
                        r
                        for r in rows
                        if (r["onset_policy"], r["domain"], r["mode"]) == (policy, domain, mode)
                    ]
                    for rank, r in enumerate(
                        sorted(group, key=lambda r: (r["raw_sse"], r["candidate_id"])), 1
                    ):
                        r["rank"] = rank
        _csv(root / "scores.csv", rows)
        atomic_json(
            root / "request.snapshot.json",
            dict(
                query_directory=str(QUERY),
                library_directory=str(LIBRARY),
                spectrum_request=qspec,
                candidate_indices=indices,
                fixed_density_m3=1e16,
                beta_1s4=0.01,
                beta_1s2=0.1,
                metric="unweighted_source_only_L2",
                query_is_out_of_temperature_library=True,
                policies_compared_separately=True,
            ),
        )
        np.savez_compressed(
            root / "comparison.npz",
            onset_policies=np.array(POLICIES),
            temperature_eV=np.array(TEMPERATURES),
            candidate_ids=candidate_ids,
            pixel_centers_m=pixels,
            query_line_radiance=query_lines,
            candidate_line_radiance=candidate_lines,
            query_expected_counts=query_counts,
            candidate_expected_counts=candidate_counts,
            known_dark_counts=np.array(dark),
        )
        figures(root, rows, pixels, query_counts, candidate_counts, dark)
        report(root, rows, dark)
        parallel_check(bindings)
        m.update(
            status="completed",
            duration_s=perf_counter() - start,
            score_rows=len(rows),
            ranking_groups=8,
            summary=[r for r in rows if r["rank"] == 1],
            output_hashes={p.name: pin(p)["sha256"] for p in root.iterdir() if p.name != MANIFEST},
        )
    except Exception as error:
        m.update(status="failed", error=dict(type=type(error).__name__, message=str(error)))
        atomic_json(root / MANIFEST, m)
        raise
    m["content_sha256"] = digest(m)
    atomic_json(root / MANIFEST, m)
    return m


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    result = build(parser.parse_args().output)
    print(
        canonical(
            {k: result[k] for k in ("status", "duration_s", "score_rows", "summary")}
        ).decode()
    )
