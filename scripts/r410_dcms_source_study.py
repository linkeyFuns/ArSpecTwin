"""R4.10 Phase 1: DCMS open-boundary ablation, sweep, slab cross-check, and anomaly share."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from tempfile import mkdtemp
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.kinetics.dcms_boundary import DCMSBoundarySpec
from arspectwin.simulate.cr_research import (
    CRForwardOptions,
    CROpticalDiagnosticOptions,
    CRResearchRequest,
    CRResearchResult,
    load_cr_research_model,
    run_cr_research_spectrum,
)

MODEL_ID = "crv13_mcelroy45_r494_integrated_research_candidate"
EXPECTED_DATASET_SHA256 = "eb1943c1e99e89e3f7a9c807347347ea2f3a4f3453e690d6c70be93673deaff5"
EXPECTED_ANOMALY_SHA256 = "ecdc07b9265fda43ad1b3d1efdca1175d8163b8f8762939f92c5cfbc3a413272"
ASSET_ROOT = Path("outputs/r4-9-4/asset-root")
ANOMALY_PATH = Path("outputs/r4-9-3/nist-and-coronal-recheck.json")
OUT_ROOT = Path("outputs/r4-10")

DCMS_PRESSURE_PA = 0.55
DCMS_TG_K = 400.0
DCMS_NE_M3 = 5.0e16
DCMS_LOS_M = 0.05
DEFAULT_LEFF_M = 0.02
DEFAULT_META_WALL_S = 1000.0
DEFAULT_ESCAPE_LENGTH_M = 0.025


def _summarize(result: CRResearchResult, label: str) -> dict[str, Any]:
    pops = result.populations_m3
    assert result.lines is not None
    in_band = [line for line in result.lines if 200.0 <= (line.vacuum_center_nm or -1.0) <= 1100.0]
    line_sum = float(sum(line.radiance_W_m2_sr for line in in_band))
    by_tid = {line.transition_id: line.radiance_W_m2_sr for line in result.lines}
    r811 = float(by_tid.get("rad:ArI:T07->ArI:T02", 0.0))
    r750 = float(by_tid.get("rad:ArI:T15->ArI:T05", 0.0))
    r763 = float(by_tid.get("rad:ArI:T10->ArI:T02", 0.0))
    r912 = float(by_tid.get("rad:ArI:T06->ArI:T02", 0.0))
    r434 = float(by_tid.get("rad:ArII:T27->ArII:T08", 0.0))
    r480 = float(by_tid.get("rad:ArII:T24->ArII:T08", 0.0))
    cont = result.optical_diagnostics.continuum if result.optical_diagnostics else None
    cont_tot = (
        float(cont.integrated_free_free_W_m2_sr + cont.integrated_approximate_free_bound_W_m2_sr)
        if cont is not None
        else 0.0
    )
    top10 = sorted(in_band, key=lambda item: item.radiance_W_m2_sr, reverse=True)[:10]
    return {
        "label": label,
        "te_eV": result.input.te_eV,
        "ne_m3": result.ne_m3,
        "resolved_total_ar_m3": (
            result.state_conversion["resolved_total_ar_m3"]
            if result.state_conversion
            else result.input.total_ar_m3
        ),
        "applicability_status": result.applicability_status,
        "fractions": result.fractions,
        "n_4s_meta_m3": float(pops.get("ArI:T02", 0.0) + pops.get("ArI:T04", 0.0)),
        "n_4s_res_m3": float(pops.get("ArI:T03", 0.0) + pops.get("ArI:T05", 0.0)),
        "boundary_diagnostics": result.boundary_diagnostics,
        "transfer_summary": result.forward.transfer_summary if result.forward else None,
        "in_band_line_radiance_200_1100_W_m2_sr": line_sum,
        "continuum_total_W_m2_sr": cont_tot,
        "continuum_over_lines": cont_tot / line_sum if line_sum > 0.0 else None,
        "emergent_lines_W_m2_sr": {
            "ArI_811p75": r811,
            "ArI_750p59": r750,
            "ArI_763p72": r763,
            "ArI_912p55": r912,
            "ArII_434p93": r434,
            "ArII_480p74": r480,
        },
        "ratio_811_over_750": (r811 / r750) if r750 > 0.0 else None,
        "ratio_434_over_750": (r434 / r750) if r750 > 0.0 else None,
        "top_10_lines": [
            {
                "transition_id": line.transition_id,
                "species": line.species,
                "vacuum_center_nm": line.vacuum_center_nm,
                "radiance_W_m2_sr": line.radiance_W_m2_sr,
            }
            for line in top10
        ],
        "full_matrix_normalized_residual": result.full_matrix_normalized_residual,
        "total_density_relative_error": result.total_density_relative_error,
    }


def _export_spectrum_csv(result: CRResearchResult, path: Path) -> None:
    assert result.forward is not None
    assert result.optical_diagnostics is not None
    assert result.optical_diagnostics.continuum is not None
    cont = result.optical_diagnostics.continuum
    zeros = [0.0] * len(result.theory_wavelength_nm)
    emissivity = result.forward.emissivity_W_m3_sr_nm or zeros
    ar1 = result.forward.species_radiance_W_m2_sr_nm.get("ArI", zeros)
    ar2 = result.forward.species_radiance_W_m2_sr_nm.get("ArII", zeros)
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "wavelength_nm",
            "emergent_radiance_W_m2_sr_nm",
            "intrinsic_emissivity_W_m3_sr_nm",
            "ArI_radiance_W_m2_sr_nm",
            "ArII_radiance_W_m2_sr_nm",
            "continuum_ff_W_m2_sr_nm",
            "continuum_fb_W_m2_sr_nm",
        ])
        for row in zip(
            result.theory_wavelength_nm,
            result.theory_radiance_W_m2_sr_nm,
            emissivity,
            ar1,
            ar2,
            cont.free_free_W_m2_sr_nm,
            cont.approximate_free_bound_W_m2_sr_nm,
            strict=True,
        ):
            writer.writerow(row)


def _anomaly_share(result: CRResearchResult) -> dict[str, Any]:
    if sha256_file(ANOMALY_PATH) != EXPECTED_ANOMALY_SHA256:
        raise ValueError("R4.9.3 NIST anomaly audit SHA-256 mismatch")
    data = json.loads(ANOMALY_PATH.read_text(encoding="utf-8"))
    anomalies = data["anomalies"]
    high_conf_ids = {
        str(row["transition_id"])
        for row in anomalies
        if "low_upper_level_fingerprint_confidence" not in row.get("needs_source_review", [])
    }
    assert result.lines is not None
    in_band = [line for line in result.lines if 200.0 <= (line.vacuum_center_nm or -1.0) <= 1100.0]
    total_rad = float(sum(line.radiance_W_m2_sr for line in in_band))
    hit_lines = [line for line in in_band if line.transition_id in high_conf_ids]
    hit_rad = float(sum(line.radiance_W_m2_sr for line in hit_lines))
    top_hits = sorted(hit_lines, key=lambda item: item.radiance_W_m2_sr, reverse=True)[:10]
    return {
        "anomaly_audit_sha256": EXPECTED_ANOMALY_SHA256,
        "high_confidence_total_count": len(high_conf_ids),
        "in_band_200_1100_count": len(hit_lines),
        "in_band_total_radiance_W_m2_sr": total_rad,
        "high_confidence_radiance_W_m2_sr": hit_rad,
        "radiance_share": (hit_rad / total_rad) if total_rad > 0.0 else 0.0,
        "top_10_high_confidence_anomalies": [
            {
                "transition_id": line.transition_id,
                "vacuum_center_nm": line.vacuum_center_nm,
                "radiance_W_m2_sr": line.radiance_W_m2_sr,
                "share": (line.radiance_W_m2_sr / total_rad) if total_rad > 0.0 else 0.0,
            }
            for line in top_hits
        ],
    }


def _make_req(
    te_eV: float,
    *,
    boundary: DCMSBoundarySpec | None,
    transfer: str | None = None,
    policy: str = "thin_gaussian_v1",
    min_nm: float = 200.0,
    max_nm: float = 1100.0,
) -> CRResearchRequest:
    return CRResearchRequest(
        model_id=MODEL_ID,
        mode="fixed_ne",
        te_eV=te_eV,
        ne_m3=DCMS_NE_M3,
        pressure_Pa=DCMS_PRESSURE_PA,
        gas_temperature_K=DCMS_TG_K,
        pressure_eos="heavy_ideal_gas",
        los_m=DCMS_LOS_M,
        min_nm=min_nm,
        max_nm=max_nm,
        gaussian_sigma_nm=0.05,
        include_lines=True,
        forward=CRForwardOptions(
            policy=policy,  # type: ignore[arg-type]
            observe=False,
            transfer=transfer,  # type: ignore[arg-type]
        ),
        optical_diagnostics=CROpticalDiagnosticOptions(continuum=True),
        boundary=boundary,
    )


def main() -> None:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    output_dir = Path(mkdtemp(prefix="dcms-study-", dir=OUT_ROOT))
    print(f"Writing R4.10 source study to {output_dir}", flush=True)
    loaded = load_cr_research_model(MODEL_ID, asset_root=ASSET_ROOT)
    if loaded.entry["dataset_sha256"] != EXPECTED_DATASET_SHA256:
        raise ValueError("R4.9.4 dataset SHA-256 mismatch")

    s1_bound = DCMSBoundarySpec(
        ion_loss_mode="bohm_unmagnetized_ref_v1",
        effective_loss_length_m=DEFAULT_LEFF_M,
        sheath_edge_factor=0.5,
        metastable_wall_loss_s=DEFAULT_META_WALL_S,
        escape_factor_mode="none",
    )
    s2_bound = DCMSBoundarySpec(
        ion_loss_mode="bohm_unmagnetized_ref_v1",
        effective_loss_length_m=DEFAULT_LEFF_M,
        sheath_edge_factor=0.5,
        metastable_wall_loss_s=DEFAULT_META_WALL_S,
        escape_factor_mode="voigt_slab_self_consistent_v1",
        escape_length_m=DEFAULT_ESCAPE_LENGTH_M,
        trapping_scope="ar1_ground_and_4s",
    )

    ablation: list[dict[str, Any]] = []
    canonical_s3: CRResearchResult | None = None
    for te in (2.0, 2.5):
        for stage, bspec, xfer in (
            ("S0_closed_thin", None, None),
            ("S1_wall_bohm", s1_bound, None),
            ("S2_wall_trapping", s2_bound, None),
            ("S3_wall_trapping_slab", s2_bound, "uniform_slab_isolated_v1"),
        ):
            print(f"Ablation Te={te} {stage}...", flush=True)
            req = _make_req(te, boundary=bspec, transfer=xfer)
            res = run_cr_research_spectrum(req, loaded=loaded)
            ablation.append(_summarize(res, f"Te{te:g}_{stage}"))
            if te == 2.0 and stage == "S3_wall_trapping_slab":
                canonical_s3 = res

    assert canonical_s3 is not None
    csv_path = output_dir / "dcms_te2p0_leff0p02_source_spectrum.csv"
    _export_spectrum_csv(canonical_s3, csv_path)
    (output_dir / "dcms_te2p0_leff0p02_result.json").write_text(
        canonical_s3.model_dump_json() + "\n", encoding="utf-8",
    )

    sweep: list[dict[str, Any]] = []
    for te in (1.5, 2.0, 2.5, 3.0):
        for leff in (0.01, 0.02, 0.05):
            if te == 2.0 and leff == DEFAULT_LEFF_M:
                sweep.append(_summarize(canonical_s3, f"Te{te:g}_Leff{leff:g}"))
                continue
            print(f"Sweep Te={te} Leff={leff}...", flush=True)
            bspec = DCMSBoundarySpec(
                ion_loss_mode="bohm_unmagnetized_ref_v1",
                effective_loss_length_m=leff,
                sheath_edge_factor=0.5,
                metastable_wall_loss_s=DEFAULT_META_WALL_S,
                escape_factor_mode="voigt_slab_self_consistent_v1",
                escape_length_m=DEFAULT_ESCAPE_LENGTH_M,
                trapping_scope="ar1_ground_and_4s",
            )
            res = run_cr_research_spectrum(
                _make_req(te, boundary=bspec, transfer="uniform_slab_isolated_v1"), loaded=loaded,
            )
            sweep.append(_summarize(res, f"Te{te:g}_Leff{leff:g}"))

    grid_checks: list[dict[str, Any]] = []
    for name, lo, hi, target_key in (
        ("ArI_811p75", 811.35, 812.15, "ArI_811p75"),
        ("ArI_750p59", 750.20, 751.00, "ArI_750p59"),
    ):
        print(f"Narrow Voigt grid slab check {name}...", flush=True)
        res_grid = run_cr_research_spectrum(
            _make_req(
                2.0, boundary=s2_bound, transfer="uniform_slab_grid_v1",
                policy="physical_voigt_v1", min_nm=lo, max_nm=hi,
            ),
            loaded=loaded,
        )
        assert res_grid.forward is not None and res_grid.forward.transfer_summary is not None
        assert canonical_s3.forward is not None
        assert canonical_s3.forward.transfer_summary is not None
        iso_info = canonical_s3.forward.transfer_summary["key_line_transmission"][target_key]
        grid_sum = res_grid.forward.transfer_summary
        grid_checks.append({
            "line": name,
            "window_nm": [lo, hi],
            "grid_intervals": (
                res_grid.forward.broadening_summary.get("grid_intervals")
                if res_grid.forward.broadening_summary else None
            ),
            "grid_thin_window_W_m2_sr": grid_sum["thin_window_radiance_W_m2_sr"],
            "grid_emergent_window_W_m2_sr": grid_sum["emergent_window_radiance_W_m2_sr"],
            "grid_max_tau": grid_sum["max_grid_optical_depth"],
            "isolated_line_tau0": iso_info["tau0"],
            "isolated_line_transmission": iso_info["transmission"],
            "isolated_thin_radiance_W_m2_sr": iso_info["thin_radiance_W_m2_sr"],
            "isolated_emergent_radiance_W_m2_sr": iso_info["emergent_radiance_W_m2_sr"],
            "window_over_isolated_emergent": (
                float(grid_sum["emergent_window_radiance_W_m2_sr"])
                / max(float(iso_info["emergent_radiance_W_m2_sr"]), 1.0e-300)
            ),
        })

    anomaly = _anomaly_share(canonical_s3)
    summary = {
        "model_id": MODEL_ID,
        "dataset_sha256": EXPECTED_DATASET_SHA256,
        "conditions": {
            "pressure_Pa": DCMS_PRESSURE_PA,
            "gas_temperature_K": DCMS_TG_K,
            "ne_m3": DCMS_NE_M3,
            "los_m": DCMS_LOS_M,
            "default_effective_loss_length_m": DEFAULT_LEFF_M,
            "default_metastable_wall_loss_s": DEFAULT_META_WALL_S,
            "default_escape_length_m": DEFAULT_ESCAPE_LENGTH_M,
        },
        "ablation": ablation,
        "sweep": sweep,
        "narrow_grid_slab_crosscheck": grid_checks,
        "high_confidence_nist_anomaly_share_at_te2p0_leff0p02": anomaly,
        "csv_spectrum": str(csv_path.as_posix()),
        "csv_sha256": sha256_file(csv_path),
        "research_only": True,
        "simulation_assumption_only": True,
    }
    summary_path = output_dir / "summary.json"
    summary_text = json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
    summary_path.write_text(summary_text, encoding="utf-8")
    print(f"Wrote {summary_path} (SHA-256: {sha256_file(summary_path)})")


if __name__ == "__main__":
    main()
