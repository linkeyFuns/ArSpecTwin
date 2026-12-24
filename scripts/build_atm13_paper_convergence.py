# ruff: noqa: E501
"""ATM-13: Paper 1 convergence package, synthesis figure, figure catalog and claim registry.

Reads authoritative ATM-08 to ATM-12 local run artifacts, creates the 20th candidate
synthesis figure (diagnostic capability phase diagram), verifies figure hashes, and
writes a machine-readable claim registry binding claims to runs, data, model identity
and replay script. Research-only; no production change.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from scripts.atm08_13_common import (
    ROOT,
    configure_figure_style,
    new_run_dir,
    save_figure,
    write_csv,
    write_json,
)

OUT_ROOT = ROOT / "outputs/paper01-atm08-atm13"
AUTHORITATIVE = {
    "atm08": ("a08c08c08c08", OUT_ROOT / "atm08-runs/a08c08c08c08"),
    "atm09": ("a09a09a09a09", OUT_ROOT / "atm09-runs/a09a09a09a09"),
    "atm10": ("a10a10a10a10", OUT_ROOT / "atm10-runs/a10a10a10a10"),
    "atm11": ("a11d11d11d11", OUT_ROOT / "atm11-runs/a11d11d11d11"),
    "atm12": ("a12e12e12e12", OUT_ROOT / "atm12-runs/a12e12e12e12"),
}
MAIN_FIGURES = {
    "fig08_quasineutral_domain",
    "fig08_population_fraction",
    "fig09_method_metrics",
    "fig09_error_attribution",
    "fig10_risk_coverage",
    "fig11_design_criteria",
    "fig11_nonlinear_validation",
    "fig12_puech_ground_rates",
    "fig12_m2_comparison",
    "fig13_capability_phase_diagram",
}
REPLAY_SCRIPT = "scripts/replay_atm08_atm13.py"
SYNTHESIS_NAME = "fig13_capability_phase_diagram"
REGISTRY_PATH = ROOT / "docs/ATM_13_CLAIM_REGISTRY.json"


def _read_summary(run_dir: Path) -> dict[str, Any]:
    return json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))


def _clean_hash(value: str) -> str:
    return value.removeprefix("sha256:")


def _sha_file(path: Path) -> str:
    import hashlib
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _build_synthesis_figure(output_dir: Path, atm10_dir: Path) -> dict[str, Any]:
    import csv

    import matplotlib.pyplot as plt

    configure_figure_style()
    with (atm10_dir / "atm10_diagnostics_results.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    layer_markers = {
        "core_aligned_23state": "o",
        "charge_rate_sensitivity_independent_tbr": "s",
        "eedf_shape_public_ar1": "^",
    }
    baseline_categories = [
        ("accurate_accepted", "#2E7D32"),
        ("false_reliable", "#C62828"),
        ("false_rejected", "#A75425"),
        ("correct_reject", "#6B7280"),
    ]
    grade_categories = [
        ("partial_constrained", "#1F4E79"),
        ("range_only", "#5B8DB8"),
        ("model_mismatch", "#A75425"),
        ("undiagnosable_or_reject", "#6B7280"),
        ("numerical_failure", "#C62828"),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(150.0 / 25.4, 3.45), sharex=True, sharey=True)
    fig.subplots_adjust(left=0.13, right=0.98, top=0.91, bottom=0.35, wspace=0.16)
    def outcome(row: dict[str, str]) -> str:
        accept = row["baseline_gate_accept"] == "true"
        accurate = row["accuracy_pass"] == "true"
        if accept and accurate:
            return "accurate_accepted"
        if accept and not accurate:
            return "false_reliable"
        if not accept and accurate:
            return "false_rejected"
        return "correct_reject"
    for label, color in baseline_categories:
        for layer, marker in layer_markers.items():
            subset = [r for r in rows if r["layer"] == layer and outcome(r) == label]
            if not subset:
                continue
            axes[0].scatter(
                [float(r["truth_temperature_eV"]) for r in subset],
                [float(r["truth_density_m3"]) for r in subset],
                s=16, marker=marker, color=color, edgecolors="none", alpha=0.85,
            )
    for label, color in grade_categories:
        for layer, marker in layer_markers.items():
            subset = [r for r in rows if r["layer"] == layer and r["candidate_grade"] == label]
            if not subset:
                continue
            axes[1].scatter(
                [float(r["truth_temperature_eV"]) for r in subset],
                [float(r["truth_density_m3"]) for r in subset],
                s=16, marker=marker, color=color, edgecolors="none", alpha=0.85,
            )
    for ax in axes:
        ax.set_yscale("log")
        ax.set_ylim(0.7e16, 4.0e20)
        ax.set_xlabel(r"true $T_{\mathrm{e}}$ (eV)")
        ax.set_xticks([1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0])
    axes[0].set_ylabel(r"true $n_{\mathrm{e}}$ (m$^{-3}$)")
    axes[0].set_title("(a) residual gate outcome", fontsize=6.5, pad=3)
    axes[1].set_title("(b) candidate grade", fontsize=6.5, pad=3)
    from matplotlib.lines import Line2D
    handles_a = [Line2D([0], [0], marker="o", color="none", markerfacecolor=color, markersize=4, label=label) for label, color in baseline_categories]
    handles_b = [Line2D([0], [0], marker="o", color="none", markerfacecolor=color, markersize=4, label=label) for label, color in grade_categories]
    handles_l = [Line2D([0], [0], marker=marker, color="none", markerfacecolor="black", markersize=4, label=layer.replace("_aligned_23state", "").replace("_rate_sensitivity_independent_tbr", "").replace("_shape_public_ar1", "")) for layer, marker in layer_markers.items()]
    fig.legend(handles=handles_a, title="baseline outcome", frameon=False, fontsize=4.6, title_fontsize=5, loc="lower left", bbox_to_anchor=(0.08, 0.01), ncol=2, handletextpad=0.2, columnspacing=0.7)
    fig.legend(handles=handles_b + handles_l, title="grade / layer", frameon=False, fontsize=4.6, title_fontsize=5, loc="lower right", bbox_to_anchor=(0.99, 0.01), ncol=3, handletextpad=0.2, columnspacing=0.7)
    return save_figure(
        fig, output_dir, SYNTHESIS_NAME,
        "Figure 13.1. Diagnostic capability phase diagram on 96 historical validation/blind observations: baseline residual-gate outcomes and candidate composite grades versus true Te and ne; marker shape denotes model mismatch layer.",
    )


def _catalog_rows(run_dirs: dict[str, Path], synthesis_meta: dict[str, Any], synthesis_run_id: str, synthesis_output_root: str) -> list[dict[str, Any]]:
    rows = []
    counter = 1
    for stage in ("atm08", "atm09", "atm10", "atm11", "atm12"):
        run_dir = run_dirs[stage]
        summary = _read_summary(run_dir)
        for figure in summary["figures"]:
            name = str(figure["name"])
            files = figure["files"]
            png_path = ROOT / files["png"]
            hash_ok = png_path.is_file() and _sha_file(png_path) == _clean_hash(str(figure["sha256"]["png"]))
            rows.append({
                "candidate_figure_id": f"F{counter:02d}",
                "stage": stage, "figure_name": name,
                "caption": figure["caption"],
                "run_id": str(summary["run_id"]),
                "output_root": summary["output_root"],
                "svg_path": files["svg"], "pdf_path": files["pdf"], "png_path": files["png"],
                "png_sha256": _clean_hash(str(figure["sha256"]["png"])),
                "figure_hash_verified": bool(hash_ok),
                "main_figure_selected": name in MAIN_FIGURES,
            })
            counter += 1
    files = synthesis_meta["files"]
    rows.append({
        "candidate_figure_id": f"F{counter:02d}",
        "stage": "atm13", "figure_name": SYNTHESIS_NAME,
        "caption": synthesis_meta["caption"],
        "run_id": synthesis_run_id, "output_root": synthesis_output_root,
        "svg_path": files["svg"], "pdf_path": files["pdf"], "png_path": files["png"],
        "png_sha256": _clean_hash(str(synthesis_meta["sha256"]["png"])),
        "figure_hash_verified": True,
        "main_figure_selected": SYNTHESIS_NAME in MAIN_FIGURES,
    })
    return rows


def _claim_registry(run_dirs: dict[str, Path] | None = None) -> list[dict[str, Any]]:
    active_dirs = dict(run_dirs) if run_dirs is not None else {
        stage: info[1] for stage, info in AUTHORITATIVE.items()
    }
    summaries = {stage: _read_summary(run_dir) for stage, run_dir in active_dirs.items() if stage in AUTHORITATIVE}
    missing_stages = sorted(set(AUTHORITATIVE) - set(summaries))
    if missing_stages:
        raise ValueError(f"ATM-13 claim registry requires all stages; missing {missing_stages}")
    ids = {stage: str(summaries[stage]["run_id"]) for stage in summaries}
    model_ids = {stage: str(summaries[stage].get("model_identity_sha256", "")) for stage in summaries}
    output_roots = {
        stage: str(summaries[stage].get("output_root", active_dirs[stage].relative_to(ROOT).as_posix()))
        for stage in summaries
    }
    def claim(claim_id: str, stage: str, statement: str, evidence_level: str, data_files: list[str], config: dict[str, Any], figure_ids: list[str], report_section: str) -> dict[str, Any]:
        return {
            "claim_id": claim_id, "stage": stage, "statement": statement,
            "evidence_level": evidence_level,
            "run_id": ids[stage] if stage in ids else ids["atm10"],
            "model_identity_sha256": model_ids.get(stage, model_ids["atm10"]),
            "data_files": data_files, "config": config,
            "replay_script": REPLAY_SCRIPT,
            "figure_ids": figure_ids, "report_section": report_section,
        }
    def stage_root(stage: str) -> str:
        return output_roots[stage]

    claims = [
        claim("C01", "atm08", "Aligned Ar I atomic structure has 15/15 levels and 31/31 transitions matching local NIST ASD vacuum exports within 0.02 eV and 0.05 nm.", "E1/E2 source verification", [f"{stage_root('atm08')}/atomic_provenance_audit.json"], {"nist_tolerance_nm": 0.05}, ["F16"], "Section 3, 4"),
        claim("C02", "atm08", "Aligned 23-state model has 23 levels, 37 transitions and 152 processes; all rates are parameterized theoretical hypotheses and no experimental kinetics are present.", "E1/E2 provenance audit", [f"{stage_root('atm08')}/atomic_provenance_audit.json"], {"model": "atm01-aligned-assumptions/2.0.0"}, ["F02", "F03"], "Section 3, 4"),
        claim("C03", "atm08", "Quasineutral scan covers 180 states (144 initial + 36 adaptive), yields 141 candidate states and 39 root_above_ne_search_max failures without relaxing physical requirements.", "E3 synthetic closed-loop", [f"{stage_root('atm08')}/quasineutral_scan.csv", f"{stage_root('atm08')}/summary.json"], {"te_eV": [1.0, 4.5], "pressure_pa": [1.0, 1000.0], "gas_temperature_k": [300.0, 1000.0]}, ["F01", "F02"], "Section 6, 7"),
        claim("C04", "atm09", "Pixel transfer matrix agrees with full forward total counts to relative difference -1.997e-4; oracle/observed/model variance separation and bad-pixel/saturation masks are audited.", "E2/E3 numerical audit", [f"{stage_root('atm09')}/summary.json", f"{stage_root('atm09')}/atm09_variance_audit.csv"], {"pixels": 128, "band_nm": [300.0, 950.0], "fwhm_nm": 0.15}, ["F06"], "Section 4, 5"),
        claim("C05", "atm09", "ATM-06 exposure/read-noise inconsistency is corrected from 1.96575 s (read noise 0) to 1.96889 s (read noise 2.0 counts), +0.160%, with expected peak SNR 50.00 and seed101 sampled SNR 50.84.", "E2/E3 numerical audit", [f"{stage_root('atm09')}/summary.json"], {"read_noise_counts": 2.0, "dark_rate_counts_s": 0.2}, ["F06"], "Section 4, 5"),
        claim("C06", "atm09", "Across 60 observations x 6 statistical methods on historical blind plus unseen-region cases, no method simultaneously achieves high accuracy, coverage and low failure; blind accuracy pass rate spans 0.096-0.346 and local Fisher 95% coverage is 0.52-0.67.", "E3 synthetic closed-loop", [f"{stage_root('atm09')}/atm09_method_metrics.csv", f"{stage_root('atm09')}/summary.json"], {"observations": 60, "methods": 6, "max_evaluations": 80}, ["F04", "F05", "F07"], "Section 8, 11"),
        claim("C07", "atm10", "Fixed baseline residual gate accepts 29/52 blind observations with coverage 0.558 and conditional false-reliable rate 0.655 (false-reject 0.286); it does not guarantee accepted parameters meet accuracy tolerances.", "E3 synthetic closed-loop", [f"{stage_root('atm10')}/summary.json", f"{stage_root('atm10')}/atm10_diagnostics_results.csv"], {"design_validation_observations": 44, "evaluation_blind_observations": 52}, ["F08", "F09", "F20"], "Section 8, 9"),
        claim("C08", "atm10", "Candidate composite diagnostic selected risk<=6 on validation (coverage 0.341, conditional false-reliable 0.600) and on blind accepts 15/52 with coverage 0.288, conditional false-reliable 0.667, false-reject 0.643; it does not beat the baseline and is marked unreviewed research method.", "E3 synthetic closed-loop", [f"{stage_root('atm10')}/summary.json", f"{stage_root('atm10')}/atm10_risk_coverage.csv"], {"threshold": "risk<=6", "threshold_rule": "validation conditional false-reliable <= 0.65, maximize coverage"}, ["F08", "F09", "F10", "F11", "F20"], "Section 9"),
        claim("C09", "atm11", "Under fixed total signal budget 2000 counts, full 32-line design has relative CRLB std Te 0.273 and ne 1.800; top8 Ar I lines improve to 0.251 and 1.649; normalized ratios lose absolute ne identifiability.", "E2/E3 design calculation", [f"{stage_root('atm11')}/atm11_design_metrics.csv", f"{stage_root('atm11')}/summary.json"], {"photon_budget_counts": 2000.0, "scale_counts_per_radiance": 1.0e7}, ["F12", "F13"], "Section 10, 11"),
        claim("C10", "atm11", "Ar II 3 synthetic candidate lines are too weak under fixed photons (required exposure 4.1e6 s; std Te 0.710/ne 6.422); multi-exposure and static two-gate proxy do not improve over single exposure; greedy 2-line set has higher local Fisher D-opt but only 0.240 nonlinear accuracy pass (full 32-line 0.107).", "E3 nonlinear repeated validation", [f"{stage_root('atm11')}/atm11_nonlinear_summary.csv", f"{stage_root('atm11')}/summary.json"], {"nonlinear_draws_per_design": 150, "reference_te_eV": 2.0, "reference_ne_m3": 1.0e17}, ["F12", "F14", "F15"], "Section 10, 11"),
        claim("C11", "atm12", "Local NIST ASD and LXCat raw files pass SHA-256 verification; NIST review remains pending and LXCat files disallow redistribution; Ar II visible lines show ~0.13 nm vacuum-coordinate offset against NIST.", "E1/E2 source verification", [f"{stage_root('atm12')}/atm12_source_audit.csv", f"{stage_root('atm12')}/atm12_nist_line_match.csv", f"{stage_root('atm12')}/summary.json"], {"nist_version": "5.12", "line_tolerance_nm": 0.05}, ["F16"], "Section 3, 5"),
        claim("C12", "atm12", "Single-process Maxwellian rates differ substantially: Puech/aligned ground rate ratios 0.0745-1.331 (median 0.184), NGFSRDW/aligned stepwise-mixing ratios 0.372-1126 (median 33.7); public data are reference/theory inputs, not experimental calibration.", "E2 numerical comparison", [f"{stage_root('atm12')}/atm12_puech_ground_rate_comparison.csv", f"{stage_root('atm12')}/atm12_ngfsrdw_rate_comparison.csv"], {"temperatures_eV": [2.0, 3.0, 4.0], "ngfsrdw_onset_policy": "zero_onset"}, ["F17", "F18"], "Section 5, 12"),
        claim("C13", "atm12", "Independent public M2 15-state model solves full rank (relative residual 9.4e-24) and differs from the aligned model in population partitioning (ratios 0.0014-0.582) and absolute radiance (ratio median 0.161) despite 0.980 log-radiance correlation.", "E2/E3 independent model comparison", [f"{stage_root('atm12')}/atm12_m2_population_comparison.csv", f"{stage_root('atm12')}/atm12_m2_line_comparison.csv", f"{stage_root('atm12')}/summary.json"], {"reference_te_eV": 2.0, "reference_ne_m3": 1.0e17, "reference_total_ar_m3": 1.0e18}, ["F19"], "Section 5, 12"),
        claim("C14", "atm12", "No licensed local public experimental OES spectrum or experimental line-ratio dataset was available; E4-E6 claims are not made and no experimental data, uncertainties or citations are fabricated.", "E3 boundary statement", [f"{stage_root('atm12')}/summary.json"], {"validation_gap": "E5/E6 unavailable locally"}, ["F16", "F19"], "Section 12, 13"),
    ]
    return claims


def build_convergence(
    run_id: str | None = None,
    *,
    run_dirs: dict[str, Path] | None = None,
    write_tracked_registry: bool = True,
) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("atm13", run_id)
    active_dirs = dict(run_dirs) if run_dirs is not None else {stage: info[1] for stage, info in AUTHORITATIVE.items()}
    synthesis_meta = _build_synthesis_figure(output_dir, active_dirs["atm10"])
    catalog = _catalog_rows(active_dirs, synthesis_meta, run_id, output_dir.relative_to(ROOT).as_posix())
    if len(catalog) != 20:
        raise RuntimeError(f"expected 20 candidate figures, found {len(catalog)}")
    claims = _claim_registry(active_dirs)
    write_csv(output_dir / "atm13_figure_catalog.csv", catalog)
    write_json(output_dir / "atm13_figure_catalog.json", {"figures": catalog, "main_figure_names": sorted(MAIN_FIGURES), "candidate_count": len(catalog), "main_count": sum(1 for row in catalog if row["main_figure_selected"])})
    write_json(output_dir / "atm13_claim_registry.json", {"claims": claims, "replay_script": REPLAY_SCRIPT, "model_identity_sha256": claims[0]["model_identity_sha256"]})
    if write_tracked_registry:
        payload = json.dumps({"claims": claims, "replay_script": REPLAY_SCRIPT, "model_identity_sha256": claims[0]["model_identity_sha256"]}, ensure_ascii=False, indent=2) + "\n"
        REGISTRY_PATH.write_bytes(payload.encode("utf-8"))
    figure_verified = sum(1 for row in catalog if row["figure_hash_verified"])
    elapsed = time.perf_counter() - started
    summary = {
        "milestone": "ATM-13", "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": elapsed,
        "evidence_level": "E3 synthesis; source verification E1/E2; no E4-E6 claims",
        "production_modified": False,
        "candidate_figure_count": len(catalog),
        "main_figure_count": sum(1 for row in catalog if row["main_figure_selected"]),
        "main_figure_names": sorted(MAIN_FIGURES),
        "figure_hash_verified_count": figure_verified,
        "claim_count": len(claims),
        "claim_registry_path": "docs/ATM_13_CLAIM_REGISTRY.json" if write_tracked_registry else None,
        "authoritative_run_ids": {stage: info[0] for stage, info in AUTHORITATIVE.items()},
        "figures": [synthesis_meta],
        "catalog_path": f"{output_dir.relative_to(ROOT).as_posix()}/atm13_figure_catalog.csv",
        "note": "Candidate figures F01-F19 are existing ATM-08..ATM-12 style-v2 figures; F20 is the synthesis diagnostic-capability phase diagram.",
    }
    write_json(output_dir / "summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = build_convergence(args.run_id)
    print(json.dumps({
        "milestone": summary["milestone"], "run_id": summary["run_id"],
        "elapsed_s": summary["elapsed_s"],
        "candidate_figure_count": summary["candidate_figure_count"],
        "main_figure_count": summary["main_figure_count"],
        "figure_hash_verified_count": summary["figure_hash_verified_count"],
        "claim_count": summary["claim_count"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
