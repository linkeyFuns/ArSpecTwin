"""R4.12 multifactor DCMS domain, interpolation error, EEDF, and identifiability study.

All plasma states and spectra are computed from genuine 585-state CR matrix solves
(no spectral interpolation). Outputs go to an exclusive folder under
``outputs/r4-12/multifactor-study/``.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from pathlib import Path
from tempfile import mkdtemp
from typing import Any

import numpy as np

from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_research import (
    CRForwardOptions,
    CRResearchRequest,
    LoadedCRResearchModel,
    load_cr_research_model,
    run_cr_research_spectrum,
)
from arspectwin.simulate.dcms_global import (
    MODEL_ID,
    DCMSGlobalRequest,
    DCMSJointSolution,
    run_dcms_global,
)

ASSET_ROOT = Path("outputs/r4-9-4/asset-root")
OUT_ROOT = Path("outputs/r4-12/multifactor-study")
RADIUS_M = 0.05
LENGTH_M = 0.05
VOL_CYL_M3 = math.pi * RADIUS_M**2 * LENGTH_M
KEY_LINE_NAMES = ("ArI_811p75", "ArI_750p59", "ArI_763p72", "ArI_912p55")


def _drop_node_from_dataset(dataset: AtomicKineticDataset, drop_te: float) -> AtomicKineticDataset:
    new_procs = []
    for p in dataset.processes:
        if (
            p.axis == "electron_temperature_eV"
            and len(p.grid_eV) >= 3
            and any(math.isclose(g, drop_te, rel_tol=0.0, abs_tol=1e-12) for g in p.grid_eV)
            and p.density_grid_m3 == ()
        ):
            keep_g = []
            keep_v = []
            for g, v in zip(p.grid_eV, p.values, strict=True):
                if not math.isclose(g, drop_te, rel_tol=0.0, abs_tol=1e-12):
                    keep_g.append(g)
                    keep_v.append(v)
            if len(keep_g) >= 2:
                new_procs.append(
                    p.model_copy(update={"grid_eV": tuple(keep_g), "values": tuple(keep_v)})
                )
                continue
        new_procs.append(p)
    return dataset.model_copy(update={"processes": tuple(new_procs)})


def _cyl_boundary(b_t: float, f_hot: float, esc_mode: str) -> dict[str, Any]:
    out: dict[str, Any] = {
        "ion_loss_mode": "cylinder_bohm_magnetized_v1",
        "chamber_radius_m": RADIUS_M,
        "chamber_length_m": LENGTH_M,
        "magnetic_field_T": b_t,
        "cross_field_transport_model": "bohm_diffusion_v1",
        "metastable_wall_loss_s": 1000.0,
        "escape_factor_mode": esc_mode,
        "hot_electron_fraction": f_hot,
        "hot_electron_temperature_eV": 4.5 if f_hot > 0.0 else None,
    }
    if esc_mode != "none":
        out["escape_length_m"] = 0.025
    return out


def _line_map(spec: Any) -> dict[str, float]:
    if spec is None:
        return {}
    out = {
        ln.name: float(ln.radiance_W_m2_sr)
        for ln in spec.key_lines
        if ln.radiance_W_m2_sr is not None
    }
    transfer = spec.forward.transfer_summary if spec.forward else None
    klt = transfer.get("key_line_transmission", {}) if transfer else {}
    for name, info in klt.items():
        if name not in out and info.get("emergent_radiance_W_m2_sr") is not None:
            out[name] = float(info["emergent_radiance_W_m2_sr"])
    return out


def _tau_map(spec: Any) -> dict[str, float | None]:
    transfer = spec.forward.transfer_summary if spec is not None and spec.forward else None
    klt = transfer.get("key_line_transmission", {}) if transfer else {}
    return {name: klt.get(name, {}).get("tau0") for name in KEY_LINE_NAMES}


def _export_spectrum_csv(spec: Any, out_csv: Path) -> None:
    fwd = spec.forward
    if fwd is None or not spec.theory_wavelength_nm or not spec.theory_radiance_W_m2_sr_nm:
        raise ValueError("cannot export spectrum CSV without source grid")
    em = fwd.emissivity_W_m3_sr_nm or [0.0] * len(spec.theory_wavelength_nm)
    with out_csv.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow([
            "wavelength_vac_nm",
            "emergent_radiance_W_m2_sr_nm",
            "intrinsic_emissivity_W_m3_sr_nm",
        ])
        for wl, rad, j_em in zip(
            spec.theory_wavelength_nm, spec.theory_radiance_W_m2_sr_nm, em, strict=True
        ):
            writer.writerow([wl, rad, j_em])


def _run_interpolation_study(model: LoadedCRResearchModel) -> dict[str, Any]:
    print("[1/5] Interpolation error & leave-one-node-out study...", flush=True)
    on_node_checks = []
    for te in (2.0, 3.0):
        base_payload = {
            "schema_version": "dcms-global/2",
            "pressure_Pa": 0.55,
            "gas_temperature_K": 400.0,
            "pressure_eos": "heavy_ideal_gas",
            "transport_reference": "R4.12 interp on-node check",
            "los_m": 0.05,
            "spectrum": "uniform_slab_isolated_v1",
            "boundary": _cyl_boundary(0.03, 0.0, "none"),
            "physics_power": {
                "volume_m3": VOL_CYL_M3,
                "absorbed_power_W": 20.0,
                "power_tolerance_W": 0.05,
                "reference": "R4.12 interp check",
            },
            "nodes": [{"te_eV": te, "ne_m3": 1.0e17}],
        }
        ref = run_dcms_global(
            DCMSGlobalRequest.model_validate(
                {**base_payload, "temperature_policy": "frozen_default"}
            ),
            loaded=model,
        ).points[0]
        row: dict[str, Any] = {"te_eV": te}
        for pol in ("continuous_upsilon_logte_v1", "continuous_upsilon_te_v1"):
            tst = run_dcms_global(
                DCMSGlobalRequest.model_validate({**base_payload, "temperature_policy": pol}),
                loaded=model,
            ).points[0]
            assert ref.species_density_m3 is not None and tst.species_density_m3 is not None
            assert ref.required_absorbed_power_W is not None
            assert tst.required_absorbed_power_W is not None
            row[pol] = {
                "max_species_rel_err": max(
                    abs(tst.species_density_m3[k] - ref.species_density_m3[k])
                    / max(ref.species_density_m3[k], 1e-300)
                    for k in ref.species_density_m3
                ),
                "power_rel_err": abs(tst.required_absorbed_power_W - ref.required_absorbed_power_W)
                / max(abs(ref.required_absorbed_power_W), 1e-300),
            }
        on_node_checks.append(row)

    off_grid_spread = []
    for te in (1.875, 2.625, 3.125):
        payload = {
            "schema_version": "dcms-global/2",
            "pressure_Pa": 0.55,
            "gas_temperature_K": 400.0,
            "pressure_eos": "heavy_ideal_gas",
            "transport_reference": "R4.12 off-grid logte vs te",
            "los_m": 0.05,
            "spectrum": "uniform_slab_isolated_v1",
            "boundary": _cyl_boundary(0.03, 0.0, "none"),
            "physics_power": {
                "volume_m3": VOL_CYL_M3,
                "absorbed_power_W": 20.0,
                "power_tolerance_W": 0.05,
                "reference": "R4.12 off-grid spread",
            },
            "nodes": [{"te_eV": te, "ne_m3": 1.0e17}],
        }
        r_log = run_dcms_global(
            DCMSGlobalRequest.model_validate(
                {**payload, "temperature_policy": "continuous_upsilon_logte_v1"}
            ),
            loaded=model,
        ).points[0]
        r_lin = run_dcms_global(
            DCMSGlobalRequest.model_validate(
                {**payload, "temperature_policy": "continuous_upsilon_te_v1"}
            ),
            loaded=model,
        ).points[0]
        assert r_log.species_density_m3 and r_lin.species_density_m3
        assert r_log.required_absorbed_power_W and r_lin.required_absorbed_power_W
        ll_log, ll_lin = _line_map(r_log.spectrum), _line_map(r_lin.spectrum)
        ratio_log = ll_log["ArI_811p75"] / ll_log["ArI_750p59"]
        ratio_lin = ll_lin["ArI_811p75"] / ll_lin["ArI_750p59"]
        off_grid_spread.append({
            "te_eV": te,
            "ArII_rel_diff": (
                abs(r_log.species_density_m3["ArII"] - r_lin.species_density_m3["ArII"])
                / max(r_log.species_density_m3["ArII"], 1e-300)
            ),
            "P_req_rel_diff": (
                abs(r_log.required_absorbed_power_W - r_lin.required_absorbed_power_W)
                / max(abs(r_log.required_absorbed_power_W), 1e-300)
            ),
            "ratio_811_750_rel_diff": abs(ratio_log - ratio_lin) / max(ratio_log, 1e-300),
        })

    loo_results = []
    for drop_te, boundary, vol in (
        (
            2.0,
            {"ion_loss_mode": "explicit_frequency", "ion_wall_loss_s": 842.3,
             "metastable_wall_loss_s": 1000.0, "escape_factor_mode": "none"},
            1.0e-3,
        ),
        (3.5, _cyl_boundary(0.03, 0.0, "none"), VOL_CYL_M3),
    ):
        dropped_ds = _drop_node_from_dataset(model.dataset, drop_te)
        dropped_model = LoadedCRResearchModel(model.entry, dropped_ds, "loo-in-memory", 0.0)
        payload = {
            "schema_version": "dcms-global/2",
            "pressure_Pa": 0.55,
            "gas_temperature_K": 400.0,
            "pressure_eos": "heavy_ideal_gas",
            "transport_reference": f"R4.12 LOO node {drop_te} eV",
            "los_m": 0.05,
            "spectrum": "uniform_slab_isolated_v1",
            "boundary": boundary,
            "physics_power": {
                "volume_m3": vol,
                "absorbed_power_W": 1.0 if drop_te == 2.0 else 20.0,
                "power_tolerance_W": 0.05,
                "reference": "R4.12 LOO",
            },
            "nodes": [{"te_eV": drop_te, "density_bracket_m3": [1.0e16, 5.0e18]}],
        }
        exact = run_dcms_global(
            DCMSGlobalRequest.model_validate({**payload, "temperature_policy": "frozen_default"}),
            loaded=model,
        ).points[0]
        entry: dict[str, Any] = {
            "dropped_te_eV": drop_te,
            "exact_status": exact.status,
            "exact_ne_m3": exact.ne_m3,
            "exact_P_req_W": exact.required_absorbed_power_W,
        }
        ll_ex = _line_map(exact.spectrum)
        ex_ratio = (
            ll_ex["ArI_811p75"] / ll_ex["ArI_750p59"]
            if "ArI_811p75" in ll_ex and "ArI_750p59" in ll_ex
            else None
        )
        for pol in ("continuous_upsilon_logte_v1", "continuous_upsilon_te_v1"):
            approx = run_dcms_global(
                DCMSGlobalRequest.model_validate({**payload, "temperature_policy": pol}),
                loaded=dropped_model,
            ).points[0]
            ll_ap = _line_map(approx.spectrum)
            ap_ratio = (
                ll_ap["ArI_811p75"] / ll_ap["ArI_750p59"]
                if "ArI_811p75" in ll_ap and "ArI_750p59" in ll_ap
                else None
            )
            entry[pol] = {
                "status": approx.status,
                "ne_m3": approx.ne_m3,
                "ne_rel_err": (
                    abs(approx.ne_m3 - exact.ne_m3) / exact.ne_m3
                    if approx.ne_m3 and exact.ne_m3
                    else None
                ),
                "P_req_W": approx.required_absorbed_power_W,
                "P_req_rel_err": (
                    abs(approx.required_absorbed_power_W - exact.required_absorbed_power_W)
                    / abs(exact.required_absorbed_power_W)
                    if approx.required_absorbed_power_W and exact.required_absorbed_power_W
                    else None
                ),
                "ratio_811_750_rel_err": (
                    abs(ap_ratio - ex_ratio) / ex_ratio if ap_ratio and ex_ratio else None
                ),
            }
        loo_results.append(entry)
    return {
        "on_node_checks": on_node_checks,
        "off_grid_policy_spread": off_grid_spread,
        "leave_one_node_out": loo_results,
    }


def _summarize_sol(sol: DCMSJointSolution) -> dict[str, Any]:
    spec = sol.spectrum
    lines = _line_map(spec)
    meta_4s = (
        float(spec.populations_m3.get("ArI:T02", 0.0) + spec.populations_m3.get("ArI:T04", 0.0))
        if spec is not None
        else None
    )
    return {
        "branch_type": sol.branch_type,
        "te_eV": sol.te_eV,
        "ne_m3": sol.ne_m3,
        "total_argon_m3": sol.total_argon_m3,
        "ArII_fraction": sol.species_density_m3["ArII"] / sol.total_argon_m3,
        "ArIII_fraction": sol.species_density_m3.get("ArIII", 0.0) / sol.total_argon_m3,
        "ArI_4s_metastable_m3": meta_4s,
        "charge_relative_residual": sol.charge_relative_residual,
        "electron_particle_relative_residual": sol.electron_particle_relative_residual,
        "atomic_energy_relative_residual": sol.atomic_energy_relative_residual,
        "required_absorbed_power_W": sol.required_absorbed_power_W,
        "power_residual_W": sol.power_residual_W,
        "power_relative_residual": sol.power_relative_residual,
        "escaping_bound_bound_photon_power_W_m3": sol.escaping_bound_bound_photon_power_W_m3,
        "electron_energy_W_m3": sol.electron_energy_W_m3,
        "boundary_diagnostics": sol.boundary_diagnostics,
        "physics_model_summary": sol.physics_model_summary,
        "key_lines_W_m2_sr": lines,
        "tau0": _tau_map(spec),
    }


def _run_showcase_closed_discharges(
    model: LoadedCRResearchModel, out_dir: Path
) -> dict[str, Any]:
    print("[2/5] WP1 self-consistent Voigt-trapped showcase discharges...", flush=True)
    specs = (
        (
            "cyl_B003_20W_voigt",
            {
                "schema_version": "dcms-global/2",
                "pressure_Pa": 0.55,
                "gas_temperature_K": 400.0,
                "pressure_eos": "heavy_ideal_gas",
                "transport_reference": "R4.12 cylinder Bohm B=0.03T Voigt trapped",
                "los_m": 0.05,
                "spectrum": "uniform_slab_isolated_v1",
                "boundary": _cyl_boundary(0.03, 0.0, "voigt_slab_self_consistent_v1"),
                "physics_power": {
                    "volume_m3": VOL_CYL_M3,
                    "absorbed_power_W": 20.0,
                    "power_tolerance_W": 0.05,
                    "reference": "Puech LXCat + floating sheath + Kramers + thermal capture",
                },
                "joint_solve": {
                    "te_bracket_eV": [3.40, 3.85],
                    "density_bracket_m3": [2.0e16, 4.0e17],
                    "te_scan_points": 5,
                    "density_scan_points": 9,
                },
            },
            True,
        ),
        (
            "unmag_bohm_50W_voigt",
            {
                "schema_version": "dcms-global/2",
                "pressure_Pa": 0.55,
                "gas_temperature_K": 400.0,
                "pressure_eos": "heavy_ideal_gas",
                "transport_reference": "R4.12 unmagnetized Bohm L_eff=0.05m Voigt trapped",
                "los_m": 0.05,
                "spectrum": "uniform_slab_isolated_v1",
                "boundary": {
                    "ion_loss_mode": "bohm_unmagnetized_ref_v1",
                    "effective_loss_length_m": 0.05,
                    "sheath_edge_factor": 0.5,
                    "metastable_wall_loss_s": 1000.0,
                    "escape_factor_mode": "voigt_slab_self_consistent_v1",
                    "escape_length_m": 0.025,
                },
                "physics_power": {
                    "volume_m3": 1.0e-3,
                    "absorbed_power_W": 50.0,
                    "power_tolerance_W": 0.05,
                    "reference": "Puech LXCat + floating sheath + Kramers + thermal capture",
                },
                "joint_solve": {
                    "te_bracket_eV": [2.80, 3.40],
                    "density_bracket_m3": [3.0e16, 1.0e18],
                    "te_scan_points": 5,
                    "density_scan_points": 9,
                },
            },
            False,
        ),
        (
            "r411_842_1W_voigt",
            {
                "schema_version": "dcms-global/2",
                "pressure_Pa": 0.55,
                "gas_temperature_K": 400.0,
                "pressure_eos": "heavy_ideal_gas",
                "transport_reference": "R4.10/R4.11 842.3 s^-1 continuity check",
                "los_m": 0.05,
                "spectrum": "uniform_slab_isolated_v1",
                "boundary": {
                    "ion_loss_mode": "explicit_frequency",
                    "ion_wall_loss_s": 842.3,
                    "metastable_wall_loss_s": 1000.0,
                    "escape_factor_mode": "voigt_slab_self_consistent_v1",
                    "escape_length_m": 0.025,
                },
                "electron_power": {
                    "volume_m3": 1.0e-3,
                    "absorbed_power_W": 1.0,
                    "power_tolerance_W": 0.01,
                    "elastic_loss_coefficient_W_m3": 0.0,
                    "free_free_loss_coefficient_W_m3": 0.0,
                    "electron_wall_energy_eV": 4.0,
                    "secondary_yield_per_lost_charge": 0.0,
                    "secondary_energy_eV": 0.0,
                    "rr_captured_energy_eV": 0.0,
                    "dr_captured_energy_eV": 0.0,
                    "reference": "R4.11 continuity check",
                },
                "joint_solve": {
                    "te_bracket_eV": [1.85, 2.15],
                    "density_bracket_m3": [1.5e16, 5.0e17],
                    "te_scan_points": 5,
                    "density_scan_points": 9,
                },
            },
            False,
        ),
    )
    results: dict[str, Any] = {}
    for name, payload, export_csv in specs:
        t0 = time.perf_counter()
        res = run_dcms_global(DCMSGlobalRequest.model_validate(payload), loaded=model)
        js = res.joint_solve
        assert js is not None
        print(
            f"  {name}: status={js.status} sols={len(js.solutions)} "
            f"({time.perf_counter() - t0:.1f}s)",
            flush=True,
        )
        results[name] = {
            "condition_identity": res.condition_identity,
            "dataset_sha256": res.dataset_sha256,
            "status": js.status,
            "reason": js.reason,
            "multiplicity_detected": js.multiplicity_detected,
            "solutions": [_summarize_sol(s) for s in js.solutions],
        }
        if export_csv and js.solutions and js.solutions[0].spectrum is not None:
            _export_spectrum_csv(
                js.solutions[0].spectrum, out_dir / "cyl_b003_self_consistent_theory.csv"
            )
    return results


def _run_eedf_comparison(model: LoadedCRResearchModel) -> dict[str, Any]:
    print("[3/5] Maxwell vs bi-Maxwellian energy-loss decomposition...", flush=True)
    fixed_rows = []
    sc_rows = []
    for f_hot in (0.0, 0.02, 0.05, 0.10):
        base_common = {
            "schema_version": "dcms-global/2",
            "pressure_Pa": 0.55,
            "gas_temperature_K": 400.0,
            "pressure_eos": "heavy_ideal_gas",
            "transport_reference": "R4.12 EEDF energy-loss comparison",
            "los_m": 0.05,
            "spectrum": "none",
            "boundary": _cyl_boundary(0.03, f_hot, "none"),
            "physics_power": {
                "volume_m3": VOL_CYL_M3,
                "absorbed_power_W": 20.0,
                "power_tolerance_W": 0.05,
                "reference": "R4.12 EEDF energy-loss breakdown",
            },
        }
        fx = run_dcms_global(
            DCMSGlobalRequest.model_validate(
                {**base_common, "nodes": [{"te_eV": 2.0, "ne_m3": 5.0e16}]}
            ),
            loaded=model,
        ).points[0]
        assert fx.electron_energy_W_m3 is not None
        tot_fx = sum(v for v in fx.electron_energy_W_m3.values() if v > 0.0) or 1.0
        fixed_rows.append({
            "f_hot": f_hot,
            "te_eV": 2.0,
            "ne_m3": 5.0e16,
            "required_absorbed_power_W": fx.required_absorbed_power_W,
            "electron_energy_W_m3": fx.electron_energy_W_m3,
            "positive_loss_shares": {
                k: v / tot_fx for k, v in fx.electron_energy_W_m3.items() if v > 0.0
            },
        })
        sc = run_dcms_global(
            DCMSGlobalRequest.model_validate({
                **base_common,
                "joint_solve": {
                    "te_bracket_eV": [1.5, 4.25 if f_hot > 0.0 else 4.5],
                    "density_bracket_m3": [1.0e15, 5.0e18],
                    "te_scan_points": 12,
                    "density_scan_points": 17,
                },
            }),
            loaded=model,
        ).joint_solve
        assert sc is not None
        sol = sc.solutions[0] if sc.solutions else None
        tot_sc = (
            sum(v for v in sol.electron_energy_W_m3.values() if v > 0.0) or 1.0
            if sol is not None
            else 1.0
        )
        sc_rows.append({
            "f_hot": f_hot,
            "status": sc.status,
            "reason": sc.reason,
            "te_eV": sol.te_eV if sol else None,
            "ne_m3": sol.ne_m3 if sol else None,
            "electron_energy_W_m3": sol.electron_energy_W_m3 if sol else None,
            "positive_loss_shares": (
                {k: v / tot_sc for k, v in sol.electron_energy_W_m3.items() if v > 0.0}
                if sol
                else None
            ),
        })
    return {"fixed_reference": fixed_rows, "self_consistent_20W": sc_rows}


def _run_multifactor_scan(
    model: LoadedCRResearchModel,
    out_dir: Path,
    *,
    existing_scan_csv: Path | None = None,
    existing_summary_json: Path | None = None,
) -> dict[str, Any]:
    print("[4/5] WP4 multifactor domain scan (>=100 valid closed conditions)...", flush=True)
    pressures = (0.2, 0.55, 0.75, 1.0)
    powers = (5.0, 15.0, 40.0, 100.0)
    b_fields = (0.0, 0.02, 0.05)
    hot_fracs = (0.0, 0.05)
    los_list = (0.02, 0.05, 0.10)

    csv_rows: list[dict[str, Any]] = []
    existing_keys: set[tuple[float, float, float, float]] = set()
    fieldnames: list[str] | None = None
    if existing_scan_csv is not None and existing_scan_csv.is_file():
        with existing_scan_csv.open("r", encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            fieldnames = list(reader.fieldnames or [])
            for raw_row in reader:
                row: dict[str, Any] = dict(raw_row)
                csv_rows.append(row)
                existing_keys.add((
                    float(row["pressure_Pa"]),
                    float(row["P_abs_W"]),
                    float(row["B_T"]),
                    float(row["f_hot"]),
                ))
        print(
            f"  Loaded {len(existing_keys)} existing discharges ({len(csv_rows)} rows) "
            f"from {existing_scan_csv}",
            flush=True,
        )

    unique_total = len(pressures) * len(powers) * len(b_fields) * len(hot_fracs)
    idx = 0
    for f_hot in hot_fracs:
        for p_pa in pressures:
            for p_abs in powers:
                for b_t in b_fields:
                    idx += 1
                    key = (float(p_pa), float(p_abs), float(b_t), float(f_hot))
                    if key in existing_keys:
                        continue
                    boundary = _cyl_boundary(b_t, f_hot, "none")
                    req = DCMSGlobalRequest.model_validate({
                        "schema_version": "dcms-global/2",
                        "pressure_Pa": p_pa,
                        "gas_temperature_K": 400.0,
                        "pressure_eos": "heavy_ideal_gas",
                        "transport_reference": "R4.12 multifactor scan (cylinder Bohm)",
                        "los_m": 0.05,
                        "spectrum": "none",
                        "boundary": boundary,
                        "physics_power": {
                            "volume_m3": VOL_CYL_M3,
                            "absorbed_power_W": p_abs,
                            "power_tolerance_W": max(0.02, 1.0e-3 * p_abs),
                            "reference": "Puech + floating sheath + Kramers + thermal capture",
                        },
                        "joint_solve": {
                            "te_bracket_eV": [1.5, 4.25 if f_hot > 0.0 else 4.5],
                            "density_bracket_m3": [1.0e15, 1.0e19],
                            "te_scan_points": 13,
                            "density_scan_points": 17,
                        },
                    })
                    res = run_dcms_global(req, loaded=model)
                    js = res.joint_solve
                    assert js is not None
                    if idx % 6 == 0 or idx == unique_total:
                        print(
                            f"  discharge {idx}/{unique_total} "
                            f"(p={p_pa}, P={p_abs}, B={b_t}, fh={f_hot}): {js.status}",
                            flush=True,
                        )
                    if not js.solutions:
                        for los_m in los_list:
                            csv_rows.append({
                                "pressure_Pa": p_pa,
                                "P_abs_W": p_abs,
                                "B_T": b_t,
                                "f_hot": f_hot,
                                "los_m": los_m,
                                "status": js.status,
                                "reason": js.reason,
                                "branch_type": None,
                                "te_eV": None,
                                "ne_m3": None,
                                "ArII_fraction": None,
                                "ArIII_fraction": None,
                                "ArI_4s_meta_m3": None,
                                "charge_rel_res": None,
                                "power_rel_res": None,
                                "elastic_share": None,
                                "excitation_share": None,
                                "ionization_share": None,
                                "wall_share": None,
                                "ArI_811p75_W_m2_sr": None,
                                "ArI_750p59_W_m2_sr": None,
                                "ratio_811_750": None,
                                "ratio_763_750": None,
                                "ratio_912_750": None,
                                "tau0_811p75": None,
                            })
                        continue
                    sol = js.solutions[0]
                    ee = sol.electron_energy_W_m3
                    pos_tot = sum(v for v in ee.values() if v > 0.0) or 1.0
                    # Compute real CR spectrum for each los_m at the converged (Te*, ne*).
                    for los_m in los_list:
                        spec_req = CRResearchRequest(
                            model_id=MODEL_ID,
                            te_eV=sol.te_eV,
                            ne_m3=sol.ne_m3,
                            pressure_Pa=p_pa,
                            gas_temperature_K=400.0,
                            pressure_eos="heavy_ideal_gas",
                            los_m=los_m,
                            min_nm=200.0,
                            max_nm=1100.0,
                            include_lines=False,
                            temperature_policy="continuous_upsilon_logte_v1",
                            boundary=req.boundary,
                            forward=CRForwardOptions(
                                observe=False, transfer="uniform_slab_isolated_v1"
                            ),
                        )
                        spec = run_cr_research_spectrum(spec_req, loaded=model)
                        lm = _line_map(spec)
                        tm = _tau_map(spec)
                        d750 = lm.get("ArI_750p59", 0.0)
                        meta = float(
                            spec.populations_m3.get("ArI:T02", 0.0)
                            + spec.populations_m3.get("ArI:T04", 0.0)
                        )
                        csv_rows.append({
                            "pressure_Pa": p_pa,
                            "P_abs_W": p_abs,
                            "B_T": b_t,
                            "f_hot": f_hot,
                            "los_m": los_m,
                            "status": js.status,
                            "reason": js.reason,
                            "branch_type": sol.branch_type,
                            "te_eV": sol.te_eV,
                            "ne_m3": sol.ne_m3,
                            "ArII_fraction": sol.species_density_m3["ArII"] / sol.total_argon_m3,
                            "ArIII_fraction": sol.species_density_m3.get("ArIII", 0.0)
                            / sol.total_argon_m3,
                            "ArI_4s_meta_m3": meta,
                            "charge_rel_res": sol.charge_relative_residual,
                            "power_rel_res": sol.power_relative_residual,
                            "elastic_share": max(0.0, ee.get("elastic", 0.0)) / pos_tot,
                            "excitation_share": max(0.0, ee.get("excitation_net", 0.0)) / pos_tot,
                            "ionization_share": max(0.0, ee.get("ionization", 0.0)) / pos_tot,
                            "wall_share": max(0.0, ee.get("electron_wall", 0.0)) / pos_tot,
                            "ArI_811p75_W_m2_sr": lm.get("ArI_811p75"),
                            "ArI_750p59_W_m2_sr": d750,
                            "ratio_811_750": lm.get("ArI_811p75", 0.0) / d750 if d750 else None,
                            "ratio_763_750": lm.get("ArI_763p72", 0.0) / d750 if d750 else None,
                            "ratio_912_750": lm.get("ArI_912p55", 0.0) / d750 if d750 else None,
                            "tau0_811p75": tm.get("ArI_811p75"),
                        })

    csv_rows.sort(
        key=lambda r: (
            float(r["pressure_Pa"]),
            float(r["P_abs_W"]),
            float(r["B_T"]),
            float(r["f_hot"]),
            float(r["los_m"]),
        )
    )
    out_fields = fieldnames if fieldnames else list(csv_rows[0])
    scan_csv = out_dir / "multifactor_scan.csv"
    tmp_csv = out_dir / "multifactor_scan.csv.tmp"
    with tmp_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=out_fields)
        writer.writeheader()
        writer.writerows(csv_rows)
    tmp_csv.replace(scan_csv)

    status_by_discharge: dict[tuple[float, float, float, float], str] = {}
    for r in csv_rows:
        dk = (
            float(r["pressure_Pa"]),
            float(r["P_abs_W"]),
            float(r["B_T"]),
            float(r["f_hot"]),
        )
        status_by_discharge.setdefault(dk, str(r["status"]))
    status_counts: dict[str, int] = {}
    for st in status_by_discharge.values():
        status_counts[st] = status_counts.get(st, 0) + 1

    # Reuse completed 6-point Voigt comparison when resuming.
    trapping_cmp: list[dict[str, Any]] | None = None
    if existing_summary_json is not None and existing_summary_json.is_file():
        prev = json.loads(existing_summary_json.read_text(encoding="utf-8"))
        if isinstance(prev.get("trapping_vs_none_comparison"), list) and prev[
            "trapping_vs_none_comparison"
        ]:
            trapping_cmp = prev["trapping_vs_none_comparison"]
            print(
                f"  Reusing {len(trapping_cmp)} existing Voigt trapping pairs "
                f"from {existing_summary_json}",
                flush=True,
            )
    if trapping_cmp is None:
        # Representative 6-point Voigt self-consistent trapping vs thin escape comparison.
        print("  Running 6-point Voigt trapping vs none comparison...", flush=True)
        trapping_cmp = []
        for p_pa, p_abs, b_t in (
            (0.2, 15.0, 0.03),
            (0.55, 20.0, 0.0),
            (0.55, 20.0, 0.03),
            (0.55, 40.0, 0.03),
            (1.0, 20.0, 0.03),
            (1.0, 40.0, 0.05),
        ):
            pair: dict[str, Any] = {"pressure_Pa": p_pa, "P_abs_W": p_abs, "B_T": b_t}
            thin_sol: DCMSJointSolution | None = None
            for esc_mode in ("none", "voigt_slab_self_consistent_v1"):
                if esc_mode == "voigt_slab_self_consistent_v1" and thin_sol is not None:
                    te_lo = max(1.0, thin_sol.te_eV - 0.35)
                    te_hi = min(4.5, thin_sol.te_eV + 0.35)
                    ne_lo = max(1.0e15, thin_sol.ne_m3 / 6.0)
                    ne_hi = min(1.0e19, thin_sol.ne_m3 * 6.0)
                    joint_cfg = {
                        "te_bracket_eV": [te_lo, te_hi],
                        "density_bracket_m3": [ne_lo, ne_hi],
                        "te_scan_points": 5,
                        "density_scan_points": 9,
                    }
                else:
                    joint_cfg = {
                        "te_bracket_eV": [2.25, 4.5],
                        "density_bracket_m3": [1.0e15, 1.0e19],
                        "te_scan_points": 10,
                        "density_scan_points": 15,
                    }
                req = DCMSGlobalRequest.model_validate({
                    "schema_version": "dcms-global/2",
                    "pressure_Pa": p_pa,
                    "gas_temperature_K": 400.0,
                    "pressure_eos": "heavy_ideal_gas",
                    "transport_reference": "R4.12 trapping impact check",
                    "los_m": 0.05,
                    "spectrum": "uniform_slab_isolated_v1",
                    "boundary": _cyl_boundary(b_t, 0.0, esc_mode),
                    "physics_power": {
                        "volume_m3": VOL_CYL_M3,
                        "absorbed_power_W": p_abs,
                        "power_tolerance_W": max(0.02, 1.0e-3 * p_abs),
                        "reference": "R4.12 trapping comparison",
                    },
                    "joint_solve": joint_cfg,
                })
                js = run_dcms_global(req, loaded=model).joint_solve
                assert js is not None
                if js.solutions:
                    s = js.solutions[0]
                    if esc_mode == "none":
                        thin_sol = s
                    lm = _line_map(s.spectrum)
                    d750 = lm.get("ArI_750p59", 0.0)
                    meta = (
                        float(
                            s.spectrum.populations_m3.get("ArI:T02", 0.0)
                            + s.spectrum.populations_m3.get("ArI:T04", 0.0)
                        )
                        if s.spectrum
                        else None
                    )
                    pair[esc_mode] = {
                        "status": js.status,
                        "te_eV": s.te_eV,
                        "ne_m3": s.ne_m3,
                        "ArI_4s_meta_m3": meta,
                        "ratio_811_750": lm.get("ArI_811p75", 0.0) / d750 if d750 else None,
                        "tau0_811p75": _tau_map(s.spectrum).get("ArI_811p75"),
                    }
                else:
                    pair[esc_mode] = {"status": js.status, "reason": js.reason}
            trapping_cmp.append(pair)

    valid_closed = sum(r["status"] in ("closed", "multiple_solutions") for r in csv_rows)
    return {
        "total_conditions": len(csv_rows),
        "unique_discharge_conditions": len(status_by_discharge),
        "valid_closed_conditions": valid_closed,
        "discharge_status_counts": status_counts,
        "trapping_vs_none_comparison": trapping_cmp,
    }


def _run_identifiability(model: LoadedCRResearchModel) -> dict[str, Any]:
    print("[5/5] Local Jacobian OES identifiability analysis...", flush=True)
    nominal = {"p_pa": 0.55, "p_abs": 20.0, "b_t": 0.03, "los_m": 0.05}

    def eval_obs(
        p_pa: float, p_abs: float, b_t: float, los_m: float, f_hot: float = 0.0
    ) -> np.ndarray:
        req = DCMSGlobalRequest.model_validate({
            "schema_version": "dcms-global/2",
            "pressure_Pa": p_pa,
            "gas_temperature_K": 400.0,
            "pressure_eos": "heavy_ideal_gas",
            "transport_reference": "R4.12 local Jacobian",
            "los_m": los_m,
            "spectrum": "uniform_slab_isolated_v1",
            "boundary": _cyl_boundary(b_t, f_hot, "none"),
            "physics_power": {
                "volume_m3": VOL_CYL_M3,
                "absorbed_power_W": p_abs,
                "power_tolerance_W": 0.02,
                "reference": "R4.12 Jacobian",
            },
            "joint_solve": {
                "te_bracket_eV": [3.35, 3.95],
                "density_bracket_m3": [1.0e15, 2.0e18],
                "te_scan_points": 13,
                "density_scan_points": 15,
            },
        })
        js = run_dcms_global(req, loaded=model).joint_solve
        if js is None or not js.solutions:
            raise RuntimeError(
                f"identifiability point failed: p={p_pa}, P={p_abs}, B={b_t}, "
                f"los={los_m}, f_hot={f_hot}, "
                f"status={None if js is None else js.status}, "
                f"reason={None if js is None else js.reason}"
            )
        lm = _line_map(js.solutions[0].spectrum)
        d750 = lm["ArI_750p59"]
        return np.array([
            lm["ArI_811p75"] / d750,
            lm["ArI_763p72"] / d750,
            lm["ArI_912p55"] / d750,
            lm["ArI_811p75"],
        ], dtype=np.float64)

    y0 = eval_obs(**nominal)
    params = list(nominal)
    rel_step = 0.05
    cols = []
    for key in params:
        p_plus = dict(nominal)
        p_minus = dict(nominal)
        p_plus[key] *= 1.0 + rel_step
        p_minus[key] *= 1.0 - rel_step
        yp = eval_obs(**p_plus)
        ym = eval_obs(**p_minus)
        col = ((yp - ym) / (2.0 * rel_step)) / y0
        cols.append(col)
    jac = np.column_stack(cols)
    svd_vals = np.linalg.svd(jac, compute_uv=False)
    cond = float(svd_vals[0] / svd_vals[-1]) if svd_vals[-1] > 0.0 else math.inf

    y_hot = eval_obs(**nominal, f_hot=0.02)
    hot_sens = ((y_hot - y0) / y0 / 0.02).tolist()
    return {
        "nominal": nominal,
        "observables": [
            "ArI_811p75/ArI_750p59",
            "ArI_763p72/ArI_750p59",
            "ArI_912p55/ArI_750p59",
            "ArI_811p75_W_m2_sr",
        ],
        "parameters": params,
        "nominal_values": y0.tolist(),
        "normalized_jacobian": jac.tolist(),
        "singular_values": svd_vals.tolist(),
        "condition_number": cond,
        "forward_sensitivity_per_unit_f_hot_0_to_0p02": hot_sens,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--resume-dir",
        type=Path,
        default=None,
        help="Existing run directory to resume missing stages or pressures.",
    )
    args = parser.parse_args()

    t0 = time.perf_counter()
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    if args.resume_dir is not None:
        out_dir = args.resume_dir
        if not out_dir.is_dir():
            raise FileNotFoundError(f"resume directory does not exist: {out_dir}")
        print(f"Resuming R4.12 multifactor study in {out_dir}", flush=True)
    else:
        out_dir = Path(mkdtemp(prefix="run-", dir=OUT_ROOT))
        print(f"Writing R4.12 multifactor study to {out_dir}", flush=True)
    model = load_cr_research_model(MODEL_ID, asset_root=ASSET_ROOT)

    interp_path = out_dir / "interpolation_error_study.json"
    if not (args.resume_dir is not None and interp_path.is_file()):
        interp = _run_interpolation_study(model)
        interp_path.write_text(
            json.dumps(interp, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
    else:
        print(f"[1/5] Skipping existing {interp_path.name}", flush=True)

    showcase_path = out_dir / "showcase_closed_discharges.json"
    if not (args.resume_dir is not None and showcase_path.is_file()):
        showcase = _run_showcase_closed_discharges(model, out_dir)
        showcase_path.write_text(
            json.dumps(showcase, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
    else:
        print(f"[2/5] Skipping existing {showcase_path.name}", flush=True)

    eedf_path = out_dir / "eedf_energy_loss_comparison.json"
    if not (args.resume_dir is not None and eedf_path.is_file()):
        eedf = _run_eedf_comparison(model)
        eedf_path.write_text(
            json.dumps(eedf, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
    else:
        print(f"[3/5] Skipping existing {eedf_path.name}", flush=True)

    scan_csv = out_dir / "multifactor_scan.csv"
    summary_path = out_dir / "multifactor_summary.json"
    mf = _run_multifactor_scan(
        model,
        out_dir,
        existing_scan_csv=scan_csv if args.resume_dir is not None else None,
        existing_summary_json=summary_path if args.resume_dir is not None else None,
    )
    summary_path.write_text(
        json.dumps(mf, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    ident = _run_identifiability(model)
    (out_dir / "identifiability_local_jacobian.json").write_text(
        json.dumps(ident, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(
        f"DONE in {time.perf_counter() - t0:.1f}s -> {out_dir} "
        f"(valid_closed={mf['valid_closed_conditions']}/{mf['total_conditions']}, "
        f"cond={ident['condition_number']:.2f})",
        flush=True,
    )


if __name__ == "__main__":
    main()
