"""R4.13 real 585-state pure-argon forward core verification suite.

Writes untracked local evidence under ``outputs/r4-13/run-<id>/`` without modifying
frozen models, registries, manifests, or historical artifacts.
"""

from __future__ import annotations

import csv
import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.kinetics.dcms_boundary import DCMSBoundarySpec
from arspectwin.simulate.cr_research import (
    MCELROY45_R494_MODEL_ID,
    CRForwardOptions,
    CRResearchRequest,
    load_cr_research_model,
    run_cr_research_spectrum,
)
from arspectwin.simulate.dcms_global import (
    DCMSGlobalNode,
    DCMSGlobalRequest,
    DCMSPhysicsPowerSpec,
    run_dcms_global,
)
from backend.cr_research_archive import CrResearchArchiveService, compare_results

ASSET_ROOT = Path("outputs/r4-9-4/asset-root")
OUT_BASE = Path("outputs/r4-13")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _check_three_layer_additivity(res: Any) -> dict[str, float]:
    assert res.forward is not None
    fwd = res.forward
    assert fwd.emissivity_W_m3_sr_nm is not None
    assert fwd.species_emissivity_W_m3_sr_nm is not None
    assert fwd.species_radiance_W_m2_sr_nm is not None
    em_tot = np.asarray(fwd.emissivity_W_m3_sr_nm, dtype=np.float64)
    em_sum = sum(
        np.asarray(v, dtype=np.float64) for v in fwd.species_emissivity_W_m3_sr_nm.values()
    )
    rad_tot = np.asarray(res.theory_radiance_W_m2_sr_nm, dtype=np.float64)
    rad_sum = sum(
        np.asarray(v, dtype=np.float64) for v in fwd.species_radiance_W_m2_sr_nm.values()
    )

    def _max_rel(a: np.ndarray, b: np.ndarray) -> float:
        denom = max(float(np.max(np.abs(a))), 1.0e-300)
        return float(np.max(np.abs(a - b)) / denom)

    out = {
        "emissivity_max_rel_err": _max_rel(em_tot, em_sum),
        "radiance_max_rel_err": _max_rel(rad_tot, rad_sum),
    }
    if fwd.species_instrument_expected_counts is not None:
        cnt_tot = np.asarray(res.instrument_expected_counts, dtype=np.float64)
        cnt_sum = sum(
            np.asarray(v, dtype=np.float64)
            for v in fwd.species_instrument_expected_counts.values()
        )
        out["instrument_counts_max_rel_err"] = _max_rel(cnt_tot, cnt_sum)
    return out


def _write_source_csv(path: Path, res: Any) -> None:
    fwd = res.forward
    assert fwd is not None
    sp_keys = sorted(fwd.species_radiance_W_m2_sr_nm.keys())
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "vacuum_wavelength_nm",
            "emergent_radiance_W_m2_sr_nm",
            "emissivity_W_m3_sr_nm",
            *[f"{sp}_radiance_W_m2_sr_nm" for sp in sp_keys],
            *[f"{sp}_emissivity_W_m3_sr_nm" for sp in sp_keys],
        ])
        for idx, wl in enumerate(res.theory_wavelength_nm):
            writer.writerow([
                wl,
                res.theory_radiance_W_m2_sr_nm[idx],
                fwd.emissivity_W_m3_sr_nm[idx],
                *[fwd.species_radiance_W_m2_sr_nm[sp][idx] for sp in sp_keys],
                *[fwd.species_emissivity_W_m3_sr_nm[sp][idx] for sp in sp_keys],
            ])


def _summarize_case(label: str, res: Any) -> dict[str, Any]:
    additivity = _check_three_layer_additivity(res)
    assert (
        res.forward is not None
        and res.charge_balance is not None
        and res.state_constraint is not None
    )
    sc = res.state_constraint
    return {
        "label": label,
        "mode": res.input.mode,
        "te_eV": res.input.te_eV,
        "ne_m3": res.ne_m3,
        "total_ar_m3": sc.total_argon_density_m3,
        "applicability_status": res.applicability_status,
        "full_matrix_normalized_residual": res.full_matrix_normalized_residual,
        "total_density_relative_error": res.total_density_relative_error,
        "solver_acceptance": res.solver_acceptance,
        "charge_balance": res.charge_balance.model_dump(mode="json"),
        "excluded_cross_charge_process_count": sc.excluded_cross_charge_process_count,
        "per_species_matrix_normalized_residual": sc.per_species_matrix_normalized_residual,
        "per_species_density_relative_error": sc.per_species_density_relative_error,
        "quantity_semantics": (
            res.forward.quantity_semantics.model_dump(mode="json")
            if res.forward.quantity_semantics
            else None
        ),
        "species_summary": (
            {k: v.model_dump(mode="json") for k, v in res.forward.species_summary.items()}
            if res.forward.species_summary
            else None
        ),
        "additivity": additivity,
        "observation_identity": res.observation_identity,
        "condition_identity": res.condition_identity,
        "timings_s": res.timings_s,
    }


def main() -> None:
    run_dir = OUT_BASE / f"run-{uuid.uuid4().hex[:8]}"
    run_dir.mkdir(parents=True, exist_ok=False)
    loaded = load_cr_research_model(MCELROY45_R494_MODEL_ID, asset_root=ASSET_ROOT)
    results: dict[str, Any] = {}

    # 1. Pure Ar I specified-state (2.0 eV, 200-1100 nm, observe=True).
    req_ar1 = CRResearchRequest(
        model_id=MCELROY45_R494_MODEL_ID,
        mode="specified_state",
        te_eV=2.0,
        ne_m3=5e16,
        total_ar_m3=9.95e19,
        species_densities_m3={"ArI": 9.95e19, "ArII": 0.0, "ArIII": 0.0},
        los_m=0.05,
        min_nm=200.0,
        max_nm=1100.0,
        forward=CRForwardOptions(policy="thin_gaussian_v1", observe=True),
    )
    res_ar1 = run_cr_research_spectrum(req_ar1, loaded=loaded)
    results["specified_pure_ar1"] = _summarize_case("specified_pure_ar1", res_ar1)

    # 2. Pure Ar II specified-state (3.0 eV, 200-1100 nm, observe=True).
    req_ar2 = CRResearchRequest(
        model_id=MCELROY45_R494_MODEL_ID,
        mode="specified_state",
        te_eV=3.0,
        ne_m3=5e16,
        total_ar_m3=5e16,
        species_densities_m3={"ArI": 0.0, "ArII": 5e16, "ArIII": 0.0},
        los_m=0.05,
        min_nm=200.0,
        max_nm=1100.0,
        forward=CRForwardOptions(policy="thin_gaussian_v1", observe=True),
    )
    res_ar2 = run_cr_research_spectrum(req_ar2, loaded=loaded)
    results["specified_pure_ar2"] = _summarize_case("specified_pure_ar2", res_ar2)

    # 3. Mixed specified-state DCMS (2.5 eV node & 2.35 eV continuous) + LOS emissivity invariance.
    req_mix_05 = CRResearchRequest(
        model_id=MCELROY45_R494_MODEL_ID,
        mode="specified_state",
        te_eV=2.5,
        ne_m3=5e16,
        total_ar_m3=9.955e19,
        species_densities_m3={"ArI": 9.95e19, "ArII": 5e16, "ArIII": 0.0},
        gas_temperature_K=400.0,
        los_m=0.05,
        min_nm=200.0,
        max_nm=1100.0,
        forward=CRForwardOptions(
            policy="thin_gaussian_v1", observe=True, transfer="uniform_slab_isolated_v1",
        ),
    )
    res_mix_05 = run_cr_research_spectrum(req_mix_05, loaded=loaded)
    res_mix_02 = run_cr_research_spectrum(
        req_mix_05.model_copy(update={"los_m": 0.02}), loaded=loaded,
    )
    em_05 = np.asarray(res_mix_05.forward.emissivity_W_m3_sr_nm, dtype=np.float64)  # type: ignore[union-attr]
    em_02 = np.asarray(res_mix_02.forward.emissivity_W_m3_sr_nm, dtype=np.float64)  # type: ignore[union-attr]
    em_los_rel = float(np.max(np.abs(em_05 - em_02)) / max(float(np.max(np.abs(em_05))), 1e-300))
    mix_summary = _summarize_case("specified_mixed_dcms_2p5eV", res_mix_05)
    mix_summary["emissivity_los_0p02_vs_0p05_max_rel_err"] = em_los_rel
    results["specified_mixed_dcms_2p5eV"] = mix_summary
    mix_csv = run_dir / "specified_mixed_2p5eV_source.csv"
    _write_source_csv(mix_csv, res_mix_05)

    req_mix_cont = req_mix_05.model_copy(
        update={"te_eV": 2.35, "temperature_policy": "continuous_upsilon_logte_v1"}
    )
    res_mix_cont = run_cr_research_spectrum(req_mix_cont, loaded=loaded)
    results["specified_mixed_dcms_2p35eV_continuous"] = _summarize_case(
        "specified_mixed_dcms_2p35eV_continuous", res_mix_cont
    )

    # 4. Open-boundary coupled CR DCMS (non-quasineutral warning + archive save/verify roundtrip).
    req_open = CRResearchRequest(
        model_id=MCELROY45_R494_MODEL_ID,
        mode="fixed_ne",
        te_eV=2.0,
        ne_m3=5e16,
        gas_temperature_K=400.0,
        pressure_Pa=0.55,
        pressure_eos="heavy_ideal_gas",
        los_m=0.05,
        min_nm=200.0,
        max_nm=1100.0,
        boundary=DCMSBoundarySpec(
            ion_loss_mode="bohm_unmagnetized_ref_v1",
            effective_loss_length_m=0.02,
            sheath_edge_factor=0.5,
            metastable_wall_loss_s=1000.0,
            escape_factor_mode="voigt_slab_self_consistent_v1",
        ),
        forward=CRForwardOptions(
            policy="thin_gaussian_v1", observe=True, transfer="uniform_slab_isolated_v1",
        ),
    )
    res_open = run_cr_research_spectrum(req_open, loaded=loaded)
    open_summary = _summarize_case("coupled_open_dcms_2p0eV", res_open)
    archive_svc = CrResearchArchiveService(run_dir / "archive")
    saved = archive_svc.save(res_open)
    stored = archive_svc.read_for_verify(saved.run_id)
    recomputed = run_cr_research_spectrum(stored.request, loaded=loaded)
    cmp_res = compare_results(stored.result, recomputed, replay_archive=True)
    open_summary["archive_roundtrip"] = {
        "run_id": saved.run_id,
        "verified": cmp_res.verified,
        "identity_matched": cmp_res.identity_matched,
        "numerical_matched": cmp_res.numerical_matched,
        "quality_matched": cmp_res.quality_matched,
        "provenance_matched": cmp_res.provenance_matched,
        "result_content_sha256": cmp_res.recomputed_result_content_sha256,
    }
    results["coupled_open_dcms_2p0eV"] = open_summary
    open_csv = run_dir / "coupled_open_2p0eV_source.csv"
    _write_source_csv(open_csv, res_open)

    # 5. Narrow-window pointwise Voigt uniform_slab_grid_v1 (810-813 nm, observe=True).
    req_grid = CRResearchRequest(
        model_id=MCELROY45_R494_MODEL_ID,
        mode="specified_state",
        te_eV=2.5,
        ne_m3=5e16,
        total_ar_m3=9.955e19,
        species_densities_m3={"ArI": 9.95e19, "ArII": 5e16, "ArIII": 0.0},
        gas_temperature_K=400.0,
        los_m=0.05,
        min_nm=810.0,
        max_nm=813.0,
        forward=CRForwardOptions(
            policy="physical_voigt_v1", observe=True, transfer="uniform_slab_grid_v1",
        ),
    )
    res_grid = run_cr_research_spectrum(req_grid, loaded=loaded)
    results["specified_grid_slab_810_813nm"] = _summarize_case(
        "specified_grid_slab_810_813nm", res_grid,
    )

    # 6. dcms-global/2 single-state consistency with classical_collisional_v1 + Puech.
    req_global = DCMSGlobalRequest(
        schema_version="dcms-global/2",
        model_id=MCELROY45_R494_MODEL_ID,
        pressure_Pa=0.55,
        gas_temperature_K=400.0,
        pressure_eos="heavy_ideal_gas",
        boundary=DCMSBoundarySpec(
            ion_loss_mode="cylinder_bohm_magnetized_v1",
            chamber_radius_m=0.05,
            chamber_length_m=0.10,
            magnetic_field_T=0.03,
            cross_field_transport_model="classical_collisional_v1",
            escape_factor_mode="voigt_slab_self_consistent_v1",
        ),
        transport_reference="R4.13 single-state consistency verification",
        physics_power=DCMSPhysicsPowerSpec(
            volume_m3=1e-3,
            absorbed_power_W=20.0,
            power_tolerance_W=0.1,
            elastic_model="lxcat_puech_local_v1",
            reference="R4.13 Puech local check",
        ),
        temperature_policy="continuous_upsilon_logte_v1",
        nodes=(DCMSGlobalNode(te_eV=3.0, ne_m3=5e16),),
        min_nm=200.0,
        max_nm=1100.0,
        los_m=0.05,
        spectrum="uniform_slab_isolated_v1",
    )
    global_res = run_dcms_global(req_global, loaded=loaded)
    pt = global_res.points[0]
    assert (
        pt.spectrum is not None
        and pt.species_density_m3 is not None
        and pt.spectrum.state_constraint is not None
    )
    max_sp_diff = max(
        abs(pt.spectrum.state_constraint.species_densities_m3[sp] - val) / max(val, 1e-300)
        for sp, val in pt.species_density_m3.items()
    )
    results["dcms_global_single_state_classical"] = {
        "status": pt.status,
        "reason": pt.reason,
        "te_eV": pt.te_eV,
        "ne_m3": pt.ne_m3,
        "ledger_species_density_m3": pt.species_density_m3,
        "spectrum_species_density_m3": pt.spectrum.state_constraint.species_densities_m3,
        "max_species_density_rel_diff": max_sp_diff,
        "cross_field_transport_model": (
            pt.spectrum.boundary_diagnostics.get("cross_field_transport_model")
            if pt.spectrum.boundary_diagnostics
            else None
        ),
        "trapping_iterations": (
            pt.spectrum.boundary_diagnostics.get("trapping_iterations")
            if pt.spectrum.boundary_diagnostics
            else None
        ),
        "additivity": _check_three_layer_additivity(pt.spectrum),
    }

    summary = {
        "run_dir": run_dir.as_posix(),
        "model_id": MCELROY45_R494_MODEL_ID,
        "dataset_sha256": str(loaded.entry["dataset_sha256"]),
        "cases": results,
    }
    summary_path = run_dir / "summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )

    artifacts = [summary_path, mix_csv, open_csv]
    print(f"RUN_DIR={run_dir.as_posix()}")
    for art in artifacts:
        print(f"ARTIFACT {art.as_posix()} {art.stat().st_size} {_sha256_file(art)}")


if __name__ == "__main__":
    main()
