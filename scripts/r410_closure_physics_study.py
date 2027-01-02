"""R4.10 closure study: 44-anomaly sensitivity, F019 audit, EEDF/confinement, archive replay."""

from __future__ import annotations

import csv
import json
import math
import os
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from scipy.constants import c as speed_of_light
from scipy.constants import e as elementary_charge
from scipy.constants import h as planck_h

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.kinetics.atomic_dataset_solver import solve_cr_condition
from arspectwin.kinetics.continuous_temperature import evaluate_dataset_processes
from arspectwin.kinetics.dcms_boundary import (
    DCMSBoundarySpec,
    compute_bohm_ion_wall_loss_s,
    solve_atomic_kinetic_dataset_open_boundary,
)
from arspectwin.simulate.cr_research import (
    CRForwardOptions,
    CRResearchRequest,
    CRResearchResult,
    LoadedCRResearchModel,
    _build_escape_evaluator,
    _effective_temperature_policy,
    _resolve_total_ar_density,
    load_cr_research_model,
    run_cr_research_spectrum,
)

MODEL_ID = "crv13_mcelroy45_r494_integrated_research_candidate"
EXPECTED_DATASET_SHA256 = "eb1943c1e99e89e3f7a9c807347347ea2f3a4f3453e690d6c70be93673deaff5"
EXPECTED_ANOMALY_SHA256 = "ecdc07b9265fda43ad1b3d1efdca1175d8163b8f8762939f92c5cfbc3a413272"
ASSET_ROOT = Path("outputs/r4-9-4/asset-root")
REPLAY_ASSET_ROOT = Path("outputs/r4-9-4/replay-assets")
ANOMALY_PATH = Path("outputs/r4-9-3/nist-and-coronal-recheck.json")
OUT_ROOT = Path("outputs/r4-10")

DCMS_PRESSURE_PA = 0.55
DCMS_TG_K = 400.0
DCMS_NE_M3 = 5.0e16
DCMS_LOS_M = 0.05
DEFAULT_LEFF_M = 0.02
DEFAULT_META_WALL_S = 1000.0
DEFAULT_ESC_M = 0.025


def _dcms_req(
    te_eV: float,
    boundary: DCMSBoundarySpec,
    *,
    min_nm: float = 200.0,
    max_nm: float = 1100.0,
    transfer: str = "uniform_slab_isolated_v1",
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
            policy="thin_gaussian_v1",
            observe=False,
            transfer=transfer,  # type: ignore[arg-type]
        ),
        boundary=boundary,
    )


def _closed_req(te_eV: float, ne_m3: float, total_m3: float = 1.0e18) -> CRResearchRequest:
    return CRResearchRequest(
        model_id=MODEL_ID,
        mode="fixed_ne",
        te_eV=te_eV,
        ne_m3=ne_m3,
        total_ar_m3=total_m3,
        los_m=DCMS_LOS_M,
        min_nm=200.0,
        max_nm=1100.0,
        gaussian_sigma_nm=0.05,
        include_lines=True,
        forward=CRForwardOptions(policy="thin_gaussian_v1", observe=False),
    )


def _summarize_spectrum(result: CRResearchResult, label: str) -> dict[str, Any]:
    assert result.lines is not None
    in_band = [ln for ln in result.lines if 200.0 <= (ln.vacuum_center_nm or -1.0) <= 1100.0]
    blue_5p = [ln for ln in result.lines if 415.0 <= (ln.vacuum_center_nm or -1.0) <= 455.0]
    by_tid = {ln.transition_id: ln.radiance_W_m2_sr for ln in result.lines}
    r811 = float(by_tid.get("rad:ArI:T07->ArI:T02", 0.0))
    r750 = float(by_tid.get("rad:ArI:T15->ArI:T05", 0.0))
    r763 = float(by_tid.get("rad:ArI:T10->ArI:T02", 0.0))
    r434 = float(by_tid.get("rad:ArII:T27->ArII:T08", 0.0))
    return {
        "label": label,
        "ar2_fraction": result.fractions.get("ArII", 0.0),
        "ar1_200_1100_W_m2_sr": float(
            sum(ln.radiance_W_m2_sr for ln in in_band if ln.species == "ArI")
        ),
        "total_200_1100_W_m2_sr": float(sum(ln.radiance_W_m2_sr for ln in in_band)),
        "band_415_455_W_m2_sr": float(sum(ln.radiance_W_m2_sr for ln in blue_5p)),
        "ArI_811p75": r811,
        "ArI_750p59": r750,
        "ArI_763p72": r763,
        "ArII_434p93": r434,
        "ratio_811_over_750": (r811 / r750) if r750 > 0.0 else None,
        "ratio_434_over_750": (r434 / r750) if r750 > 0.0 else None,
        "n_4s_meta_m3": float(
            result.populations_m3.get("ArI:T02", 0.0)
            + result.populations_m3.get("ArI:T04", 0.0)
        ),
        "boundary_diagnostics": result.boundary_diagnostics,
        "transfer_key_811": (
            result.forward.transfer_summary["key_line_transmission"]["ArI_811p75"]
            if result.forward and result.forward.transfer_summary
            else None
        ),
    }


def _clone_with_nist_a(
    dataset: AtomicKineticDataset,
    replacements: dict[str, float],
) -> AtomicKineticDataset:
    new_transitions = tuple(
        tr.model_copy(update={"einstein_a_s": replacements[tr.transition_id]})
        if tr.transition_id in replacements
        else tr
        for tr in dataset.snapshot.transitions
    )
    new_snapshot = dataset.snapshot.model_copy(update={"transitions": new_transitions})
    return dataset.model_copy(update={"snapshot": new_snapshot})


def _study_44_anomalies(loaded: LoadedCRResearchModel) -> dict[str, Any]:
    if sha256_file(ANOMALY_PATH) != EXPECTED_ANOMALY_SHA256:
        raise ValueError("R4.9.3 NIST anomaly audit SHA-256 mismatch")
    data = json.loads(ANOMALY_PATH.read_text(encoding="utf-8"))
    high_conf = [
        row for row in data["anomalies"]
        if "low_upper_level_fingerprint_confidence" not in row.get("needs_source_review", [])
    ]
    rep_all: dict[str, float] = {}
    rep_bc: dict[str, float] = {}
    energy_diffs: list[float] = []
    wl_diffs: list[float] = []
    for row in high_conf:
        tid = str(row["transition_id"])
        nist_a = float(row["nist_A_s-1"])
        rep_all[tid] = nist_a
        raw_rows = row.get("nist_raw_rows") or []
        if raw_rows:
            raw0 = raw_rows[0]
            acc = str(raw0.get("Acc", ""))
            if acc in ("B+", "B", "C+", "C"):
                rep_bc[tid] = nist_a
            ek_str = str(raw0.get("Ek(eV)", "")).strip()
            if ek_str:
                energy_diffs.append(abs(float(row["model_upper_energy_eV"]) - float(ek_str)))
            wl_str = str(raw0.get("ritz_wl_vac(nm)") or raw0.get("obs_wl_vac(nm)") or "").strip()
            if wl_str:
                wl_diffs.append(abs(float(row["wavelength_nm_model"]) - float(wl_str)))

    ds_all = _clone_with_nist_a(loaded.dataset, rep_all)
    ds_bc = _clone_with_nist_a(loaded.dataset, rep_bc)
    variants = (
        ("baseline_r494", loaded),
        ("sens_nist_A_44_high_conf", LoadedCRResearchModel(loaded.entry, ds_all, "in-mem", 0.0)),
        ("sens_nist_A_high_grade_BC", LoadedCRResearchModel(loaded.entry, ds_bc, "in-mem", 0.0)),
    )
    dcms_bound = DCMSBoundarySpec(
        ion_loss_mode="bohm_unmagnetized_ref_v1",
        effective_loss_length_m=DEFAULT_LEFF_M,
        sheath_edge_factor=0.5,
        metastable_wall_loss_s=DEFAULT_META_WALL_S,
        escape_factor_mode="voigt_slab_self_consistent_v1",
        escape_length_m=DEFAULT_ESC_M,
    )
    dcms_rows: list[dict[str, Any]] = []
    closed_rows: list[dict[str, Any]] = []
    for name, mdl in variants:
        print(f"Anomaly sensitivity DCMS {name}...", flush=True)
        res_dcms = run_cr_research_spectrum(_dcms_req(2.0, dcms_bound), loaded=mdl)
        dcms_rows.append(_summarize_spectrum(res_dcms, name))
        for te_c in (1.0, 1.5):
            res_c = run_cr_research_spectrum(_closed_req(te_c, 1.0e16), loaded=mdl)
            closed_rows.append(_summarize_spectrum(res_c, f"{name}_Te{te_c:g}"))

    base_d = dcms_rows[0]
    for row in dcms_rows[1:]:
        row["delta_vs_baseline_pct"] = {
            "total_200_1100": 100.0 * (
                row["total_200_1100_W_m2_sr"] - base_d["total_200_1100_W_m2_sr"]
            ) / base_d["total_200_1100_W_m2_sr"],
            "band_415_455": 100.0 * (
                row["band_415_455_W_m2_sr"] - base_d["band_415_455_W_m2_sr"]
            ) / base_d["band_415_455_W_m2_sr"],
            "ArI_811p75": 100.0 * (row["ArI_811p75"] - base_d["ArI_811p75"]) / base_d["ArI_811p75"],
            "ArI_750p59": 100.0 * (row["ArI_750p59"] - base_d["ArI_750p59"]) / base_d["ArI_750p59"],
            "ratio_811_over_750": 100.0 * (
                row["ratio_811_over_750"] - base_d["ratio_811_over_750"]
            ) / base_d["ratio_811_over_750"],
        }
    return {
        "anomaly_audit_sha256": EXPECTED_ANOMALY_SHA256,
        "high_conf_count": len(rep_all),
        "high_grade_BC_count": len(rep_bc),
        "upper_energy_diff_eV_min": min(energy_diffs) if energy_diffs else None,
        "upper_energy_diff_eV_max": max(energy_diffs) if energy_diffs else None,
        "wavelength_diff_nm_min": min(wl_diffs) if wl_diffs else None,
        "wavelength_diff_nm_max": max(wl_diffs) if wl_diffs else None,
        "dcms_te2p0_leff0p02": dcms_rows,
        "closed_0d_ne1e16": closed_rows,
        "in_memory_sensitivity_only": True,
    }


def _decompose_level(
    dataset: AtomicKineticDataset,
    pops: dict[str, float],
    te_eV: float,
    ne_m3: float,
    target_id: str,
    escape_map: dict[str, float] | None = None,
) -> dict[str, Any]:
    evals, _ = evaluate_dataset_processes(dataset, te_eV, policy="frozen_default")
    inflows: dict[str, float] = defaultdict(float)
    outflows: dict[str, float] = defaultdict(float)
    k_iz_sum = 0.0
    for proc, ev in zip(dataset.processes, evals, strict=True):
        rate_s = ev.per_second(ne_m3)
        if proc.to_level_id == target_id:
            key = f"in:{proc.kind}:{proc.recombination_mechanism or 'none'}"
            inflows[key] += rate_s * pops[proc.from_level_id]
        if proc.from_level_id == target_id:
            key = f"out:{proc.kind}:{proc.recombination_mechanism or 'none'}"
            outflows[key] += rate_s * pops[target_id]
            if proc.kind == "ionization":
                k_iz_sum += rate_s
    sum_a = 0.0
    rad_out = 0.0
    rad_in = 0.0
    for tr in dataset.snapshot.transitions:
        beta = (escape_map or {}).get(tr.transition_id, 1.0)
        if tr.upper_level_id == target_id:
            sum_a += float(tr.einstein_a_s) * beta
            rad_out += float(tr.einstein_a_s) * beta * pops[target_id]
        if tr.lower_level_id == target_id:
            rad_in += float(tr.einstein_a_s) * beta * pops[tr.upper_level_id]
    inflows["in:radiative_cascade"] = rad_in
    outflows["out:radiative_decay"] = rad_out
    tot_in = sum(inflows.values())
    tot_out = sum(outflows.values())
    return {
        "level_id": target_id,
        "population_m3": pops[target_id],
        "sum_A_s": sum_a,
        "ne_k_iz_s": k_iz_sum,
        "sum_A_over_ne_k_iz": (sum_a / k_iz_sum) if k_iz_sum > 0.0 else None,
        "inflows_m3_s": dict(inflows),
        "outflows_m3_s": dict(outflows),
        "total_in_m3_s": tot_in,
        "total_out_m3_s": tot_out,
        "balance_rel_err": abs(tot_in - tot_out) / max(tot_in, tot_out, 1.0e-300),
    }


def _study_f019(loaded: LoadedCRResearchModel) -> dict[str, Any]:
    ds = loaded.dataset
    lv_by_id = {lv.level_id: lv for lv in ds.snapshot.levels}
    # Closed-0D 1.0 eV, 1e16 m^-3
    s_closed = solve_cr_condition(
        ds, mode="fixed_ne", te_eV=1.0, ne_m3=1.0e16, total_ar_m3=1.0e18,
    )
    pops_c = s_closed["population_m3"]
    f019_closed = _decompose_level(ds, pops_c, 1.0, 1.0e16, "ArI:AKD82_F019")

    # Check 811.75 nm upper level T07 inflow share from F019->T07 radiative cascade
    t07_in_rad: dict[str, float] = {}
    t07_in_tot = 0.0
    evals_c, _ = evaluate_dataset_processes(ds, 1.0, policy="frozen_default")
    for proc, ev in zip(ds.processes, evals_c, strict=True):
        if proc.to_level_id == "ArI:T07":
            t07_in_tot += ev.per_second(1.0e16) * pops_c[proc.from_level_id]
    for tr in ds.snapshot.transitions:
        if tr.lower_level_id == "ArI:T07":
            fl = float(tr.einstein_a_s) * pops_c[tr.upper_level_id]
            t07_in_rad[tr.transition_id] = fl
            t07_in_tot += fl
    f019_to_t07_fl = t07_in_rad.get("fac82_rad:ArI:AKD82_F019->ArI:T07", 0.0)

    # DCMS 2.0 eV, 5e16 m^-3, S3
    dcms_bound = DCMSBoundarySpec(
        ion_loss_mode="bohm_unmagnetized_ref_v1",
        effective_loss_length_m=DEFAULT_LEFF_M,
        sheath_edge_factor=0.5,
        metastable_wall_loss_s=DEFAULT_META_WALL_S,
        escape_factor_mode="voigt_slab_self_consistent_v1",
        escape_length_m=DEFAULT_ESC_M,
    )
    request = _dcms_req(2.0, dcms_bound)
    temperature_policy = _effective_temperature_policy(request)
    total, _ = _resolve_total_ar_density(request, ds, temperature_policy)
    solved = solve_atomic_kinetic_dataset_open_boundary(
        ds, te_eV=request.te_eV, ne_m3=DCMS_NE_M3, total_ar_m3=total, boundary=dcms_bound,
        temperature_policy=temperature_policy,
        escape_evaluator=_build_escape_evaluator(ds, request, ne_m3=DCMS_NE_M3),
    )
    f019_dcms = _decompose_level(
        ds, solved["population_m3"], 2.0, DCMS_NE_M3, "ArI:AKD82_F019",
        escape_map=solved["radiative_escape_factors"],
    )

    # Sibling 3d RR comparison from ArII:T01 at 1.0 eV
    rr_siblings = []
    tot_rr_t01 = 0.0
    for proc in ds.processes:
        if (
            proc.kind == "recombination"
            and proc.recombination_mechanism == "radiative"
            and proc.from_level_id == "ArII:T01"
        ):
            val = float(proc.values[0])
            tot_rr_t01 += val
            if proc.to_level_id in {
                "ArI:AKD82_F018", "ArI:AKD82_F019", "ArI:AKD82_F020",
                "ArI:AKD82_F022", "ArI:AKD82_F023",
            }:
                lv = lv_by_id[proc.to_level_id]
                rr_siblings.append({
                    "level_id": lv.level_id,
                    "degeneracy": lv.degeneracy,
                    "energy_eV": lv.energy_eV,
                    "rr_rate_1eV_m3_s": val,
                    "rr_per_g_1eV_m3_s": val / float(lv.degeneracy),
                    "source_id": proc.source_id,
                })
    for row in rr_siblings:
        row["share_of_ar2_t01_rr"] = row["rr_rate_1eV_m3_s"] / tot_rr_t01

    rr_in_c = f019_closed["inflows_m3_s"].get("in:recombination:radiative", 0.0)
    ci_out_c = f019_closed["outflows_m3_s"].get("out:ionization:none", 0.0)
    rad_out_c = f019_closed["outflows_m3_s"].get("out:radiative_decay", 0.0)
    f019_rad_t07_wl_m = (
        planck_h * speed_of_light
        / ((lv_by_id["ArI:AKD82_F019"].energy_eV - lv_by_id["ArI:T07"].energy_eV)
           * elementary_charge)
    )
    return {
        "closed_0d_1eV_1e16": {
            **f019_closed,
            "rr_over_ci_flux_ratio": rr_in_c / max(ci_out_c, 1.0e-300),
            "rad_over_ci_flux_ratio": rad_out_c / max(ci_out_c, 1.0e-300),
            "f019_to_t07_wavelength_nm": f019_rad_t07_wl_m * 1.0e9,
            "f019_to_t07_share_of_t07_total_inflow": f019_to_t07_fl / max(t07_in_tot, 1.0e-300),
        },
        "dcms_2eV_5e16_s3": {
            **f019_dcms,
            "rr_over_ci_flux_ratio": (
                f019_dcms["inflows_m3_s"].get("in:recombination:radiative", 0.0)
                / max(f019_dcms["outflows_m3_s"].get("out:ionization:none", 0.0), 1.0e-300)
            ),
        },
        "sibling_3d_rr_from_ar2_t01_at_1eV": sorted(rr_siblings, key=lambda r: r["level_id"]),
        "total_ar2_t01_rr_1eV_m3_s": tot_rr_t01,
    }


def _study_confinement_and_bimaxwellian(
    loaded: LoadedCRResearchModel, output_dir: Path,
) -> tuple[dict[str, Any], Path]:
    confinement_results: list[dict[str, Any]] = []
    qn_canon_res: CRResearchResult | None = None
    for te in (2.0, 2.5):
        nu_bohm_ref = compute_bohm_ion_wall_loss_s(
            te, effective_loss_length_m=DEFAULT_LEFF_M, sheath_edge_factor=0.5,
        )
        # Bracket and bisect nu_wall for n_i / n_e == 1.0
        def ratio_at(nu_val: float, te_val: float = te) -> tuple[float, CRResearchResult]:
            spec = DCMSBoundarySpec(
                ion_loss_mode="explicit_frequency",
                ion_wall_loss_s=nu_val,
                metastable_wall_loss_s=DEFAULT_META_WALL_S,
                escape_factor_mode="voigt_slab_self_consistent_v1",
                escape_length_m=DEFAULT_ESC_M,
            )
            res = run_cr_research_spectrum(_dcms_req(te_val, spec), loaded=loaded)
            assert res.boundary_diagnostics is not None
            return float(res.boundary_diagnostics["charge_balance_ratio_ni_over_ne"]), res

        lo_nu, hi_nu = 50.0, nu_bohm_ref
        r_lo, _ = ratio_at(lo_nu)
        r_hi, _ = ratio_at(hi_nu)
        print(f"Confinement Te={te}: bracket [{lo_nu:.1f}->{r_lo:.3f}, {hi_nu:.1f}->{r_hi:.3f}]",
              flush=True)
        mid_res: CRResearchResult | None = None
        mid_nu = 0.0
        for _ in range(18):
            mid_nu = math.sqrt(lo_nu * hi_nu)
            r_mid, mid_res = ratio_at(mid_nu)
            if abs(r_mid - 1.0) <= 5.0e-3:
                break
            if r_mid > 1.0:
                lo_nu = mid_nu
            else:
                hi_nu = mid_nu
        assert mid_res is not None
        item = _summarize_spectrum(mid_res, f"Te{te:g}_qn_confinement")
        item["nu_qn_s"] = mid_nu
        item["nu_bohm_ref_s"] = nu_bohm_ref
        item["confinement_ratio_nu_over_bohm"] = mid_nu / nu_bohm_ref
        confinement_results.append(item)
        if te == 2.0:
            qn_canon_res = mid_res

    assert qn_canon_res is not None and qn_canon_res.forward is not None
    csv_path = output_dir / "dcms_quasineutral_source_spectrum.csv"
    zeros = [0.0] * len(qn_canon_res.theory_wavelength_nm)
    emiss = qn_canon_res.forward.emissivity_W_m3_sr_nm or zeros
    ar1 = qn_canon_res.forward.species_radiance_W_m2_sr_nm.get("ArI", zeros)
    ar2 = qn_canon_res.forward.species_radiance_W_m2_sr_nm.get("ArII", zeros)
    with csv_path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "wavelength_nm", "emergent_radiance_W_m2_sr_nm", "intrinsic_emissivity_W_m3_sr_nm",
            "ArI_radiance_W_m2_sr_nm", "ArII_radiance_W_m2_sr_nm",
        ])
        for row in zip(
            qn_canon_res.theory_wavelength_nm, qn_canon_res.theory_radiance_W_m2_sr_nm,
            emiss, ar1, ar2, strict=True,
        ):
            writer.writerow(row)

    bimax_rows: list[dict[str, Any]] = []
    for t_bulk in (1.5, 2.0):
        for f_hot in (0.0, 0.01, 0.03, 0.05, 0.10):
            print(f"Bi-Maxwellian Tb={t_bulk} Th=4.5 f_hot={f_hot}...", flush=True)
            spec = DCMSBoundarySpec(
                ion_loss_mode="bohm_unmagnetized_ref_v1",
                effective_loss_length_m=DEFAULT_LEFF_M,
                sheath_edge_factor=0.5,
                metastable_wall_loss_s=DEFAULT_META_WALL_S,
                escape_factor_mode="voigt_slab_self_consistent_v1",
                escape_length_m=DEFAULT_ESC_M,
                hot_electron_fraction=f_hot,
                hot_electron_temperature_eV=(4.5 if f_hot > 0.0 else None),
            )
            res = run_cr_research_spectrum(_dcms_req(t_bulk, spec), loaded=loaded)
            row = _summarize_spectrum(res, f"Tb{t_bulk:g}_Th4.5_f{f_hot:g}")
            # Compute TBR flux over ion wall loss flux directly from solved matrix
            solved_tmp = solve_atomic_kinetic_dataset_open_boundary(
                loaded.dataset, te_eV=t_bulk, ne_m3=DCMS_NE_M3,
                total_ar_m3=float(res.state_conversion["resolved_total_ar_m3"])
                if res.state_conversion else 9.959e19,
                boundary=DCMSBoundarySpec(
                    ion_loss_mode="bohm_unmagnetized_ref_v1",
                    effective_loss_length_m=DEFAULT_LEFF_M,
                    sheath_edge_factor=0.5,
                    metastable_wall_loss_s=DEFAULT_META_WALL_S,
                    escape_factor_mode="explicit",
                    beta_1s4=float(res.boundary_diagnostics["effective_beta_1s4"])
                    if res.boundary_diagnostics else 1.0,
                    beta_1s2=float(res.boundary_diagnostics["effective_beta_1s2"])
                    if res.boundary_diagnostics else 1.0,
                    hot_electron_fraction=f_hot,
                    hot_electron_temperature_eV=(4.5 if f_hot > 0.0 else None),
                ),
            )
            evals_m = solved_tmp["rate_evaluations"]
            tbr_flux = 0.0
            for proc, ev in zip(loaded.dataset.processes, evals_m, strict=True):
                if proc.kind == "recombination" and proc.recombination_mechanism == "three_body":
                    tbr_flux += ev.per_second(DCMS_NE_M3) * res.populations_m3[proc.from_level_id]
            wall_flux = float(
                res.boundary_diagnostics["ion_wall_loss_flux_m3_s"]
                if res.boundary_diagnostics else 1.0
            )
            row["tbr_flux_m3_s"] = tbr_flux
            row["tbr_over_wall_loss_ratio"] = tbr_flux / max(wall_flux, 1.0e-300)
            bimax_rows.append(row)

    return {
        "quasineutral_confinement_crossings": confinement_results,
        "bi_maxwellian_sweep_th4p5_leff0p02": bimax_rows,
        "quasineutral_csv": csv_path.as_posix(),
        "quasineutral_csv_sha256": sha256_file(csv_path),
    }, csv_path


def _verify_archive_replay(
    run_id: str, archive_root: Path, second_root: Path, output_path: Path,
) -> None:
    os.environ["ARSPECTWIN_CR_ASSET_ROOT"] = str(second_root.resolve())
    sys.path.insert(0, str(Path.cwd()))
    from fastapi.testclient import TestClient

    from backend.cr_research_archive import CrResearchArchiveService
    from backend.main import app
    from backend.routers import run, scene_lab

    svc = CrResearchArchiveService(archive_root.resolve())
    scene_lab.cr_research_archive_service = svc  # type: ignore[attr-defined]
    run.cr_research_archive_service = svc  # type: ignore[attr-defined]
    client = TestClient(app)
    resp = client.post(f"/api/scene-lab/virtual/coupled-cr/research/runs/{run_id}/verify")
    if resp.status_code != 200:
        raise RuntimeError(f"verify failed ({resp.status_code}): {resp.text}")
    payload = resp.json()
    with output_path.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    for key in ("verified", "identity_matched", "numerical_matched",
                "quality_matched", "provenance_matched"):
        if payload.get(key) is not True:
            raise RuntimeError(f"archive replay mismatch: {key}={payload.get(key)}")


def _run_archive_replay(loaded: LoadedCRResearchModel, output_dir: Path) -> dict[str, Any]:
    second_root = REPLAY_ASSET_ROOT
    if not second_root.exists():
        raise FileNotFoundError(f"second asset root missing: {second_root}")
    sys.path.insert(0, str(Path.cwd()))
    from fastapi.testclient import TestClient

    from backend.cr_research_archive import CrResearchArchiveService
    from backend.main import app
    from backend.routers import run, scene_lab

    spec = DCMSBoundarySpec(
        ion_loss_mode="bohm_unmagnetized_ref_v1",
        effective_loss_length_m=DEFAULT_LEFF_M,
        sheath_edge_factor=0.5,
        metastable_wall_loss_s=DEFAULT_META_WALL_S,
        escape_factor_mode="voigt_slab_self_consistent_v1",
        escape_length_m=DEFAULT_ESC_M,
        hot_electron_fraction=0.03,
        hot_electron_temperature_eV=4.5,
    )
    req = _dcms_req(2.0, spec, min_nm=740.0, max_nm=825.0)
    res = run_cr_research_spectrum(req, loaded=loaded)
    replay_path = output_dir / "archive-replay-r410.json"
    with tempfile.TemporaryDirectory(prefix="arspectwin_r410_replay_") as tmp_dir:
        archive_root = Path(tmp_dir) / "archive"
        os.environ["ARSPECTWIN_CR_ASSET_ROOT"] = str(ASSET_ROOT.resolve())
        svc = CrResearchArchiveService(archive_root.resolve())
        scene_lab.cr_research_archive_service = svc  # type: ignore[attr-defined]
        run.cr_research_archive_service = svc  # type: ignore[attr-defined]
        client = TestClient(app)
        save_resp = client.post(
            "/api/scene-lab/virtual/coupled-cr/research/runs",
            json={"result": res.model_dump(mode="json")},
        )
        if save_resp.status_code != 200:
            raise RuntimeError(f"archive save failed ({save_resp.status_code}): {save_resp.text}")
        run_id = str(save_resp.json()["run_id"])
        env = dict(os.environ)
        env["OPENBLAS_NUM_THREADS"] = "1"
        env["PYTHONPATH"] = ""
        env["ARSPECTWIN_CR_ASSET_ROOT"] = str(second_root.resolve())
        proc = subprocess.run(
            [
                sys.executable, __file__, "--verify-archive",
                run_id, str(archive_root), str(second_root), str(replay_path),
            ],
            env=env,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"fresh-subprocess archive replay exited {proc.returncode}")
    replay = json.loads(replay_path.read_text(encoding="utf-8"))
    return {
        "run_id": replay["run_id"],
        "verified": replay["verified"],
        "identity_matched": replay["identity_matched"],
        "numerical_matched": replay["numerical_matched"],
        "quality_matched": replay["quality_matched"],
        "provenance_matched": replay["provenance_matched"],
        "result_content_sha256": replay["archived_result_content_sha256"],
        "replay_json_sha256": sha256_file(replay_path),
    }


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--verify-archive":
        if len(sys.argv) != 6:
            raise SystemExit(
                "--verify-archive requires run id, archive root, replay asset root, and output file"
            )
        _verify_archive_replay(sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]), Path(sys.argv[5]))
        return
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    output_dir = Path(tempfile.mkdtemp(prefix="closure-study-", dir=OUT_ROOT))
    print(f"Writing R4.10 closure study to {output_dir}", flush=True)
    loaded = load_cr_research_model(MODEL_ID, asset_root=ASSET_ROOT)
    if loaded.entry["dataset_sha256"] != EXPECTED_DATASET_SHA256:
        raise ValueError("R4.9.4 dataset SHA-256 mismatch")

    anomalies = _study_44_anomalies(loaded)
    f019 = _study_f019(loaded)
    conf_bi, _csv_path = _study_confinement_and_bimaxwellian(loaded, output_dir)
    replay_summary = _run_archive_replay(loaded, output_dir)

    summary = {
        "model_id": MODEL_ID,
        "dataset_sha256": EXPECTED_DATASET_SHA256,
        "anomaly_44_sensitivity": anomalies,
        "f019_reflux_audit": f019,
        "confinement_and_bi_maxwellian": conf_bi,
        "archive_replay_r410": replay_summary,
        "research_only": True,
        "simulation_assumption_only": True,
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    print(f"Wrote {summary_path} (SHA-256: {sha256_file(summary_path)})")


if __name__ == "__main__":
    main()
