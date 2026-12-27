# ruff: noqa: E501
"""R2 McElroy evidence: channel source comparison (981 common + 9 new), key-line/detailed-balance audit and spectral attribution."""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from scipy.constants import c as SPEED_OF_LIGHT
from scipy.constants import e as ELEMENTARY_CHARGE
from scipy.constants import h as PLANCK

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_adapters import (
    KELVIN_TO_EV,
    _maxwellian_rate_from_upsilon,
)
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.atomic.mcelroy_product import (
    default_raw_path,
    load_parsed_source,
    mapping_rows_from_audit,
)
from arspectwin.kinetics.rate_evaluation import evaluate_kinetic_process
from arspectwin.simulate.cr_metrics import (
    DEFAULT_CONVERGENCE_BUDGET,
    DEFAULT_LOS_M,
    compare_cr_metrics,
    solve_and_measure,
)
from arspectwin.simulate.cr_model_registry import (
    ROOT,
    get_model_entry,
    load_registry,
    resolve_model_asset,
    state_roles_for_derived_dataset,
)
from arspectwin.spectra.cr_observables import thin_line_radiances
from scripts.akd_common import write_json

TRACKED = ROOT / "docs/R2_MCELROY_EVIDENCE_SUMMARY.json"
DEFAULT_OUTPUT = ROOT / "reports/r2-final-freeze/historical-rate-audit.json"
OLD_ID = "crv13_m10_explicit_560"
NEW_ID = "crv13_mcelroy45_explicit_560"
BASE_ROLE_ID = "crv12_306state"
TE_GRID = tuple(round(1.0 + 0.25 * i, 2) for i in range(15))
CONDITIONS = (
    {"condition": "fixed_Te1.5_ne1e+17", "mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 1e17, "total_ar_m3": 1e18},
    {"condition": "fixed_Te1.5_ne1e+18", "mode": "fixed_ne", "te_eV": 1.5, "ne_m3": 1e18, "total_ar_m3": 1e18},
    {"condition": "fixed_Te2_ne1e+18", "mode": "fixed_ne", "te_eV": 2.0, "ne_m3": 1e18, "total_ar_m3": 1e18},
)
KEY_TRANSITIONS = {
    "ArII_480p74": "rad:ArII:T24->ArII:T08",
    "ArII_434p93": "rad:ArII:T27->ArII:T08",
}


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.generic):
        return value.item()
    return value


def _load_model(model_id: str) -> tuple[dict[str, Any], AtomicKineticDataset, Path]:
    entry = get_model_entry(load_registry(), model_id)
    path = Path(resolve_model_asset(entry)["path"])
    if sha256_file(path) != str(entry["dataset_sha256"]):
        raise ValueError(f"model hash mismatch: {model_id}")
    return entry, AtomicKineticDataset.model_validate_json(path.read_text(encoding="utf-8")), path


def _process_map(dataset: AtomicKineticDataset, *, source_id: str | None = None, kinds: tuple[str, ...] = ("excitation", "deexcitation")) -> dict[tuple[str, str, str], Any]:
    out = {}
    for proc in dataset.processes:
        if proc.kind not in kinds:
            continue
        if source_id is not None and proc.source_id != source_id:
            continue
        out[(proc.from_level_id, proc.to_level_id, proc.kind)] = proc
    return out


def _relative(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.abs(b - a) / np.maximum(np.abs(a), 1e-300)


def run_study(*, output: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    if output.resolve() == TRACKED:
        raise ValueError("the historical rate evidence is frozen; select a report output path")
    started = time.perf_counter()
    registry = load_registry()
    old_entry, old_model, old_path = _load_model(OLD_ID)
    new_entry, new_model, new_path = _load_model(NEW_ID)
    parsed, raw_sha = load_parsed_source(default_raw_path())
    mapping_rows = mapping_rows_from_audit(old_model, parsed)
    mapped_ids = {str(r["state_id"]) for r in mapping_rows}
    mc_levels = {lv.index: lv for lv in parsed.levels}
    index_by_state = {str(r["state_id"]): int(r["mcelroy_index"]) for r in mapping_rows}

    # 1. Per-channel source comparison and common/new pair split.
    old_internal = {
        key: proc for key, proc in _process_map(old_model, source_id="openadas-adf04-ssh42").items()
        if key[0] in mapped_ids and key[1] in mapped_ids
    }
    new_internal = _process_map(new_model, source_id="mcelroy-2024-ar2-adf04")
    if len(old_internal) != 1962 or len(new_internal) != 1980:
        raise ValueError(f"unexpected internal channel counts: old={len(old_internal)} new={len(new_internal)}")
    old_pairs = sorted({(f, t) for f, t, kind in old_internal if kind == "excitation"})
    new_pairs = sorted({(f, t) for f, t, kind in new_internal if kind == "excitation"})
    common_pairs = sorted(set(old_pairs) & set(new_pairs))
    new_only_pairs = sorted(set(new_pairs) - set(old_pairs))
    old_only_pairs = sorted(set(old_pairs) - set(new_pairs))
    if len(common_pairs) != 981 or len(new_only_pairs) != 9 or old_only_pairs:
        raise ValueError(f"unexpected pair split: common={len(common_pairs)} new={len(new_only_pairs)} old_only={len(old_only_pairs)}")
    channel_differences = []
    for frm, to in common_pairs:
        old_exc = np.asarray(old_internal[(frm, to, "excitation")].values, dtype=np.float64)
        new_exc = np.asarray(new_internal[(frm, to, "excitation")].values, dtype=np.float64)
        rel = float(np.max(_relative(old_exc, new_exc)))
        channel_differences.append((rel, frm, to, float(old_exc[2]), float(new_exc[2]), old_exc.tolist(), new_exc.tolist()))
    channel_differences.sort(key=lambda row: -row[0])
    level_by_id = {lv.level_id: lv for lv in new_model.snapshot.levels}
    new_pair_details = []
    for frm, to in new_only_pairs:
        idx_from = index_by_state[frm]
        idx_to = index_by_state[to]
        proc_exc = new_internal[(frm, to, "excitation")]
        proc_deexc = new_internal[(to, frm, "deexcitation")]
        if float(level_by_id[to].energy_eV) >= float(level_by_id[frm].energy_eV):
            lower_state, upper_state, idx_lo, idx_up = frm, to, idx_from, idx_to
        else:
            lower_state, upper_state, idx_lo, idx_up = to, frm, idx_to, idx_from
        mc_lo, mc_up = mc_levels[idx_lo], mc_levels[idx_up]
        new_pair_details.append({
            "lower_state": lower_state, "upper_state": upper_state,
            "lower_mcelroy_index": idx_lo, "upper_mcelroy_index": idx_up,
            "excitation_direction_from_to": [frm, to],
            "lower_configuration": str(level_by_id[lower_state].configuration), "upper_configuration": str(level_by_id[upper_state].configuration),
            "lower_term": str(level_by_id[lower_state].term), "upper_term": str(level_by_id[upper_state].term),
            "lower_energy_eV": float(level_by_id[lower_state].energy_eV), "upper_energy_eV": float(level_by_id[upper_state].energy_eV),
            "gap_eV": float(level_by_id[upper_state].energy_eV) - float(level_by_id[lower_state].energy_eV),
            "lower_degeneracy": int(level_by_id[lower_state].degeneracy), "upper_degeneracy": int(level_by_id[upper_state].degeneracy),
            "source_upsilon_ref": {
                "lower_configuration": mc_lo.configuration if mc_lo else None,
                "upper_configuration": mc_up.configuration if mc_up else None,
            },
            "rate_at_Te1p5_excitation_m3_s": float(proc_exc.values[2]),
            "rate_at_Te1p5_deexcitation_m3_s": float(proc_deexc.values[2]),
        })
    channel_comparison = {
        "old_source_id": "openadas-adf04-ssh42", "new_source_id": "mcelroy-2024-ar2-adf04",
        "old_direction_processes": len(old_internal), "new_direction_processes": len(new_internal),
        "old_pairs": len(old_pairs), "new_pairs": len(new_pairs), "common_pairs": len(common_pairs),
        "new_only_pairs": len(new_only_pairs), "old_only_pairs": len(old_only_pairs),
        "common_pair_rate_comparison": {
            "max_abs_relative_difference_over_15_TE_grid": channel_differences[0][0],
            "median_max_abs_relative_difference": float(np.median([row[0] for row in channel_differences])),
            "pairs_with_rate_change_gt_10pct": sum(1 for row in channel_differences if row[0] > 0.10),
            "pairs_with_rate_change_gt_factor_2": sum(1 for row in channel_differences if row[0] > 1.0),
            "top_10_changed_pairs": [
                {
                    "lower_state": row[1], "upper_state": row[2], "max_abs_relative_change": row[0],
                    "old_exc_at_Te1p5_m3_s": row[3], "new_exc_at_Te1p5_m3_s": row[4],
                    "old_exc_rates_TE_GRID_m3_s": row[5], "new_exc_rates_TE_GRID_m3_s": row[6],
                }
                for row in channel_differences[:10]
            ],
        },
        "new_9_pairs": new_pair_details,
    }

    # Common-981 variant removes the 9 newly added pairs from the McElroy replacement.
    new_only_process_ids = set()
    for frm, to in new_only_pairs:
        new_only_process_ids.add(f"mcelroy2024:exc:{frm}->{to}")
        new_only_process_ids.add(f"mcelroy2024:deexc:{to}->{frm}")
    common_procs = tuple(p for p in new_model.processes if p.process_id not in new_only_process_ids)
    if len(common_procs) != len(new_model.processes) - 18:
        raise ValueError("failed to isolate 9 new pairs in common-981 model")
    common_payload = new_model.model_dump(mode="json")
    common_payload["snapshot"]["snapshot_id"] = str(new_model.snapshot.snapshot_id) + "-common981-r2"
    common_payload["processes"] = [p.model_dump(mode="json") for p in common_procs]
    common_model = AtomicKineticDataset.model_validate(common_payload)

    # 2. Key-line identity, wavelength/medium/gap/degeneracy and detailed-balance audit at solver Te.
    def find_line(wavelength_nm: float, model: AtomicKineticDataset) -> list[Any]:
        return sorted(
            [t for t in model.snapshot.transitions if abs(float(t.wavelength_nm) - wavelength_nm) <= 0.01],
            key=lambda t: abs(float(t.wavelength_nm) - wavelength_nm),
        )
    key_line_checks = []
    for name, tid in KEY_TRANSITIONS.items():
        tr_new = next(t for t in new_model.snapshot.transitions if t.transition_id == tid)
        tr_old = next(t for t in old_model.snapshot.transitions if t.transition_id == tid)
        upper = level_by_id[tr_new.upper_level_id]
        lower = level_by_id[tr_new.lower_level_id]
        gap = float(upper.energy_eV) - float(lower.energy_eV)
        lambda_from_gap = float(PLANCK * SPEED_OF_LIGHT / (gap * ELEMENTARY_CHARGE) * 1e9)
        near_new = find_line(float(tr_new.wavelength_nm), new_model)
        key_line_checks.append({
            "name": name, "transition_id": tid,
            "old_equals_new_transition": (
                tr_new.upper_level_id == tr_old.upper_level_id
                and tr_new.lower_level_id == tr_old.lower_level_id
                and float(tr_new.wavelength_nm) == float(tr_old.wavelength_nm)
                and float(tr_new.einstein_a_s) == float(tr_old.einstein_a_s)
            ),
            "upper_level_id": tr_new.upper_level_id, "lower_level_id": tr_new.lower_level_id,
            "upper_configuration": upper.configuration, "upper_term": upper.term, "upper_j": upper.j_value,
            "lower_configuration": lower.configuration, "lower_term": lower.term, "lower_j": lower.j_value,
            "upper_degeneracy": int(upper.degeneracy), "lower_degeneracy": int(lower.degeneracy),
            "upper_energy_eV": float(upper.energy_eV), "lower_energy_eV": float(lower.energy_eV),
            "gap_eV": gap, "energy_gap_wavelength_nm": lambda_from_gap,
            "transition_wavelength_nm": float(tr_new.wavelength_nm),
            "wavelength_from_gap_abs_difference_nm": abs(lambda_from_gap - float(tr_new.wavelength_nm)),
            "wavelength_medium": tr_new.wavelength_medium.value,
            "einstein_a_s": float(tr_new.einstein_a_s),
            "source_id": tr_new.source_id,
            "nist_priority_preserved": tr_new.source_id == "nist-radiative" and tr_new.source_id == tr_old.source_id,
            "nearby_transition_count": len(near_new),
            "self_transition_matches_gap": (
                abs(lambda_from_gap - float(tr_new.wavelength_nm)) < 0.01
                and tr_new.wavelength_medium.value == "vacuum"
            ),
        })
    # Detailed balance at actual solver temperatures (on-grid strict) and interpolation residuals off-grid.
    on_grid_temperatures = (1.0, 1.5, 2.0, 4.5)
    off_grid_temperatures = (1.3, 1.75)
    native_te = np.asarray(parsed.temperatures_K, dtype=np.float64) * KELVIN_TO_EV
    raw_by_pair = {(tr.upper_index, tr.lower_index): tr for tr in parsed.transitions}
    on_grid_db_error = 0.0
    on_grid_reconstruction_error = 0.0
    off_grid_db_error = 0.0
    off_grid_reconstruction_error = 0.0
    max_native_db_error = 0.0
    checked_pairs = 0
    for (frm, to, kind), exc_proc in sorted(new_internal.items()):
        if kind != "excitation":
            continue
        deexc_proc = new_internal.get((to, frm, "deexcitation"))
        if deexc_proc is None:
            continue
        idx_from, idx_to = index_by_state[frm], index_by_state[to]
        source_tr = raw_by_pair.get((idx_to, idx_from))
        if source_tr is None:
            continue
        mc_lo, mc_up = mc_levels[idx_from], mc_levels[idx_to]
        gap = float(mc_up.excitation_energy_eV) - float(mc_lo.excitation_energy_eV)
        if gap <= 0.0:
            continue
        g_lo, g_up = int(mc_lo.degeneracy), int(mc_up.degeneracy)
        for te in on_grid_temperatures + off_grid_temperatures:
            if te in on_grid_temperatures:
                k_exc = evaluate_kinetic_process(exc_proc, te).coefficient_si
                k_deexc = evaluate_kinetic_process(deexc_proc, te).coefficient_si
            else:
                # Reproduce the frozen interpolation audit without using this
                # historical method to evaluate the current solver.
                k_exc = float(np.interp(te, exc_proc.grid_eV, exc_proc.values_si()))
                k_deexc = float(np.interp(te, deexc_proc.grid_eV, deexc_proc.values_si()))
            expected = (g_lo / g_up) * np.exp(gap / te) * k_exc
            db_err = abs(k_deexc - expected) / max(abs(expected), 1e-300)
            ups_model = float(np.interp(te, native_te, np.asarray(source_tr.effective_collision_strengths, dtype=np.float64)))
            k_exc_ref, k_deexc_ref, _ = _maxwellian_rate_from_upsilon(
                np.asarray([ups_model]), np.asarray([te]), gap_eV=gap,
                lower_degeneracy=g_lo, upper_degeneracy=g_up,
            )
            rec_err = max(
                abs(k_exc - float(k_exc_ref[0])) / max(abs(float(k_exc_ref[0])), 1e-300),
                abs(k_deexc - float(k_deexc_ref[0])) / max(abs(float(k_deexc_ref[0])), 1e-300),
            )
            if te in on_grid_temperatures:
                on_grid_db_error = max(on_grid_db_error, db_err)
                on_grid_reconstruction_error = max(on_grid_reconstruction_error, rec_err)
            else:
                off_grid_db_error = max(off_grid_db_error, db_err)
                off_grid_reconstruction_error = max(off_grid_reconstruction_error, rec_err)
        checked_pairs += 1
    for tr in parsed.transitions:
        gap = float(mc_levels[tr.upper_index].excitation_energy_eV - mc_levels[tr.lower_index].excitation_energy_eV)
        if gap <= 0.0:
            continue
        _, _, rel = _maxwellian_rate_from_upsilon(
            np.asarray(tr.effective_collision_strengths, dtype=np.float64), native_te, gap_eV=gap,
            lower_degeneracy=int(mc_levels[tr.lower_index].degeneracy), upper_degeneracy=int(mc_levels[tr.upper_index].degeneracy),
        )
        max_native_db_error = max(max_native_db_error, rel)
    detailed_balance_audit = {
        "on_grid_solver_temperatures_eV": list(on_grid_temperatures),
        "off_grid_interpolation_temperatures_eV": list(off_grid_temperatures),
        "pairs_checked_for_conversion_consistency": checked_pairs,
        "max_on_grid_detailed_balance_relative_error": on_grid_db_error,
        "max_on_grid_rate_reconstruction_error_vs_raw_upsilon": on_grid_reconstruction_error,
        "max_off_grid_detailed_balance_relative_error_after_linear_rate_interpolation": off_grid_db_error,
        "max_off_grid_rate_reconstruction_error_after_linear_rate_interpolation": off_grid_reconstruction_error,
        "max_native_grid_detailed_balance_relative_error": max_native_db_error,
        "units_and_quantity_checked": all(p.quantity == "maxwellian_rate" and p.unit == "m3/s" for p in new_internal.values()),
        "interpolation": "rates tabulated at TE_GRID 1.0..4.5 eV from linear Upsilon interpolation on native 20-point McElroy grid; solver linearly interpolates stored rates between TE_GRID points; all 12 acceptance/solver conditions use 1.0/1.5/2.0 eV on-grid points, where detailed balance is strict. Off-grid linear rate interpolation breaks exact detailed balance by the quantified residual for near-threshold pairs.",
        "finding": "At solver grid temperatures detailed balance is exact; at off-grid temperatures (1.3, 1.75 eV) independent linear interpolation of excitation/deexcitation rates produces a quantified residual up to the reported value. No model default or 12-condition acceptance temperature is affected; future off-grid use should use detailed-balance-consistent interpolation.",
    }

    # 3. Attribution: solve old, common-981 and full McElroy45 for 3 key conditions; separate 981 vs 9 contributions.
    roles = {}
    role_base_entry = get_model_entry(registry, BASE_ROLE_ID)
    for name, ds in (("M10_old", old_model), ("McElroy45_common981", common_model), ("McElroy45_full", new_model)):
        roles[name] = state_roles_for_derived_dataset(role_base_entry, ds)
    solve_results: dict[str, dict[str, Any]] = defaultdict(dict)
    solve_seconds = {}
    for name, ds in (("M10_old", old_model), ("McElroy45_common981", common_model), ("McElroy45_full", new_model)):
        t0 = time.perf_counter()
        for cond in CONDITIONS:
            solve_results[name][cond["condition"]] = solve_and_measure(
                ds, roles=roles[name], mode=cond["mode"], te_eV=cond["te_eV"],
                ne_m3=cond["ne_m3"], total_ar_m3=cond["total_ar_m3"], los_m=DEFAULT_LOS_M,
            )
        solve_seconds[name] = time.perf_counter() - t0
        print(f"R2 evidence solved {name} {len(CONDITIONS)} conditions in {solve_seconds[name]:.1f}s", flush=True)
    attribution_rows = []
    for cond in CONDITIONS:
        c = cond["condition"]
        old_m = solve_results["M10_old"][c]
        common_m = solve_results["McElroy45_common981"][c]
        full_m = solve_results["McElroy45_full"][c]
        replacement_cmp = compare_cr_metrics(old_m, common_m)
        new9_cmp = compare_cr_metrics(common_m, full_m)
        total_cmp = compare_cr_metrics(old_m, full_m)
        attribution_rows.append({
            "condition": c, "te_eV": cond["te_eV"], "ne_m3": cond["ne_m3"],
            "old_m10_fractions": old_m["fractions"], "common981_fractions": common_m["fractions"], "mcelroy45_fractions": full_m["fractions"],
            "common981_source_replacement_only": {
                "charge_fraction_max_abs_change_pp": replacement_cmp["charge_fraction_max_change_pp"],
                "visible_NIR_abs_relative_change": replacement_cmp["visible_NIR_relative_change"],
                "visible_NIR_signed_relative_change": (common_m["visible_NIR_300_900_line_sum_W_m2_sr"] - old_m["visible_NIR_300_900_line_sum_W_m2_sr"]) / old_m["visible_NIR_300_900_line_sum_W_m2_sr"],
                "main_nonweak_line_max_abs_relative_change": replacement_cmp["main_nonweak_line_max_relative_change"],
                "key_line_ratio_relative_changes": replacement_cmp["key_line_ratio_relative_changes"],
            },
            "new_9_pairs_only": {
                "charge_fraction_max_abs_change_pp": new9_cmp["charge_fraction_max_change_pp"],
                "visible_NIR_abs_relative_change": new9_cmp["visible_NIR_relative_change"],
                "visible_NIR_signed_relative_change": (full_m["visible_NIR_300_900_line_sum_W_m2_sr"] - common_m["visible_NIR_300_900_line_sum_W_m2_sr"]) / common_m["visible_NIR_300_900_line_sum_W_m2_sr"],
                "main_nonweak_line_max_abs_relative_change": new9_cmp["main_nonweak_line_max_relative_change"],
                "key_line_ratio_relative_changes": new9_cmp["key_line_ratio_relative_changes"],
            },
            "combined_M10_to_Mcelroy45": {
                "charge_fraction_max_abs_change_pp": total_cmp["charge_fraction_max_change_pp"],
                "visible_NIR_abs_relative_change": total_cmp["visible_NIR_relative_change"],
                "visible_NIR_signed_relative_change": (full_m["visible_NIR_300_900_line_sum_W_m2_sr"] - old_m["visible_NIR_300_900_line_sum_W_m2_sr"]) / old_m["visible_NIR_300_900_line_sum_W_m2_sr"],
                "main_nonweak_line_max_abs_relative_change": total_cmp["main_nonweak_line_max_relative_change"],
                "key_line_ratio_relative_changes": total_cmp["key_line_ratio_relative_changes"],
                "all_criteria_met": total_cmp["all_criteria_met"],
            },
        })

    # 4. Spectral attribution: species-resolved visible/full radiance + upper-level flux decomposition for key lines.
    spectral_rows = []
    for cond, result_key in ((CONDITIONS[0], "fixed_Te1.5_ne1e+17"), (CONDITIONS[2], "fixed_Te2_ne1e+18")):
        c = result_key
        old_m = solve_results["M10_old"][c]
        full_m = solve_results["McElroy45_full"][c]
        row: dict[str, Any] = {"condition": c, "te_eV": cond["te_eV"], "ne_m3": cond["ne_m3"], "species_decomposition": {}}
        for label, model, metrics in (("M10_old", old_model, old_m), ("McElroy45_full", new_model, full_m)):
            rad = thin_line_radiances(model, metrics["populations_m3"], line_of_sight_m=DEFAULT_LOS_M)
            species_by_level = {lv.level_id: lv.species for lv in model.snapshot.levels}
            visible = {sp: 0.0 for sp in ("ArI", "ArII", "ArIII")}
            full = {sp: 0.0 for sp in ("ArI", "ArII", "ArIII")}
            for tr in model.snapshot.transitions:
                sp = species_by_level[tr.upper_level_id]
                full[sp] += float(rad[tr.transition_id])
                if 300.0 <= float(tr.wavelength_nm) <= 900.0:
                    visible[sp] += float(rad[tr.transition_id])
            if label == "M10_old":
                row["old_visible_by_species_W_m2_sr"] = visible
                row["old_full_by_species_W_m2_sr"] = full
            else:
                row["new_visible_by_species_W_m2_sr"] = visible
                row["new_full_by_species_W_m2_sr"] = full
        for band in ("visible", "full"):
            old_band = row[f"old_{band}_by_species_W_m2_sr"]
            new_band = row[f"new_{band}_by_species_W_m2_sr"]
            old_total = sum(old_band.values())
            new_total = sum(new_band.values())
            row[f"{band}_total_old_W_m2_sr"] = old_total
            row[f"{band}_total_new_W_m2_sr"] = new_total
            row[f"{band}_absolute_delta_W_m2_sr"] = new_total - old_total
            row[f"{band}_signed_relative_difference"] = (new_total - old_total) / old_total if old_total else None
            row[f"{band}_abs_relative_difference"] = abs(new_total - old_total) / abs(old_total) if old_total else None
            row[f"{band}_species_delta_W_m2_sr"] = {sp: new_band[sp] - old_band[sp] for sp in old_band}
            row[f"{band}_species_signed_relative_difference"] = {
                sp: (new_band[sp] - old_band[sp]) / old_band[sp] if old_band[sp] else None for sp in old_band
            }
        # Upper-level population and flux decomposition for the two key Ar II lines.
        line_attributions = []
        for name, tid in KEY_TRANSITIONS.items():
            tr_old = next(t for t in old_model.snapshot.transitions if t.transition_id == tid)
            tr_new = next(t for t in new_model.snapshot.transitions if t.transition_id == tid)
            upper_id = tr_new.upper_level_id
            old_pop = float(old_m["populations_m3"].get(upper_id, 0.0))
            new_pop = float(full_m["populations_m3"].get(upper_id, 0.0))
            def flux_budget(
                model: AtomicKineticDataset, metrics: dict[str, Any],
                *, te: float = float(cond["te_eV"]), ne: float = float(cond["ne_m3"]), upper_id: str = upper_id,
            ) -> dict[str, float]:
                pops = metrics["populations_m3"]
                budget = defaultdict(float)
                for proc in model.processes:
                    if proc.to_level_id == upper_id or proc.from_level_id == upper_id:
                        rate = evaluate_kinetic_process(proc, te).per_second(ne)
                        flux = rate * float(pops.get(proc.from_level_id, 0.0))
                        if proc.to_level_id == upper_id:
                            if proc.kind == "excitation":
                                upper_energy = float(level_by_id[upper_id].energy_eV)
                                source_energy = float(level_by_id[proc.from_level_id].energy_eV)
                                key = "excitation_from_lower" if source_energy < upper_energy else "excitation_from_higher"
                            elif proc.kind == "deexcitation":
                                key = "deexcitation_from_higher"
                            elif proc.kind == "recombination":
                                key = f"in_recombination_{proc.recombination_mechanism}"
                            else:
                                key = f"in_{proc.kind}"
                            budget[key] += flux
                        else:
                            key = f"out_{proc.kind}" + (f"_{proc.recombination_mechanism}" if proc.recombination_mechanism else "")
                            budget[key] += flux
                for transition in model.snapshot.transitions:
                    if transition.upper_level_id == upper_id:
                        budget["radiative_out"] += float(pops[upper_id]) * float(transition.einstein_a_s)
                    if transition.lower_level_id == upper_id:
                        budget["radiative_in_from_higher"] += float(pops[transition.upper_level_id]) * float(transition.einstein_a_s)
                return {key: float(value) for key, value in sorted(budget.items())}
            old_budget = flux_budget(old_model, old_m)
            new_budget = flux_budget(new_model, full_m)
            keys = sorted(set(old_budget) | set(new_budget))
            line_radiance_old = float(thin_line_radiances(old_model, old_m["populations_m3"], line_of_sight_m=DEFAULT_LOS_M)[tid])
            line_radiance_new = float(thin_line_radiances(new_model, full_m["populations_m3"], line_of_sight_m=DEFAULT_LOS_M)[tid])
            line_attributions.append({
                "name": name, "transition_id": tid, "upper_level_id": upper_id,
                "upper_population_old_m-3": old_pop, "upper_population_new_m-3": new_pop,
                "upper_population_signed_relative_difference": (new_pop - old_pop) / old_pop if old_pop else None,
                "radiance_old_W_m2_sr": line_radiance_old, "radiance_new_W_m2_sr": line_radiance_new,
                "radiance_signed_relative_difference": (line_radiance_new - line_radiance_old) / line_radiance_old if line_radiance_old else None,
                "radiance_absolute_delta_W_m2_sr": line_radiance_new - line_radiance_old,
                "flux_budget_old_m-3_s-1": old_budget,
                "flux_budget_new_m-3_s-1": new_budget,
                "flux_budget_delta_m-3_s-1": {key: new_budget.get(key, 0.0) - old_budget.get(key, 0.0) for key in keys},
                "direct_excitation_from_lower_delta": new_budget.get("excitation_from_lower", 0.0) - old_budget.get("excitation_from_lower", 0.0),
                "cascade_like_in_from_higher_delta": (
                    new_budget.get("excitation_from_higher", 0.0) - old_budget.get("excitation_from_higher", 0.0)
                    + new_budget.get("deexcitation_from_higher", 0.0) - old_budget.get("deexcitation_from_higher", 0.0)
                    + new_budget.get("in_recombination_radiative", 0.0) - old_budget.get("in_recombination_radiative", 0.0)
                    + new_budget.get("radiative_in_from_higher", 0.0) - old_budget.get("radiative_in_from_higher", 0.0)
                ),
                "cross_charge_net_flux_delta": (
                    new_budget.get("out_ionization", 0.0) - old_budget.get("out_ionization", 0.0)
                    + new_budget.get("in_recombination_radiative", 0.0) - old_budget.get("in_recombination_radiative", 0.0)
                    + new_budget.get("in_recombination_dielectric", 0.0) - old_budget.get("in_recombination_dielectric", 0.0)
                    + new_budget.get("in_recombination_three_body", 0.0) - old_budget.get("in_recombination_three_body", 0.0)
                ),
            })
        row["key_line_attribution"] = line_attributions
        spectral_rows.append(row)

    checks = {
        "channel_split_981_common_9_new_0_old_only": len(common_pairs) == 981 and len(new_only_pairs) == 9 and not old_only_pairs,
        "common_pair_rates_compared": len(channel_differences) == 981,
        "new_9_pairs_documented": len(new_pair_details) == 9,
        "key_lines_identity_and_units_verified": all(
            item["old_equals_new_transition"] and item["nist_priority_preserved"] and item["self_transition_matches_gap"] and item["wavelength_medium"] == "vacuum"
            for item in key_line_checks
        ) and len(key_line_checks) == 2,
        "detailed_balance_on_solver_grid_strict": on_grid_db_error < 1e-12 and on_grid_reconstruction_error < 1e-12 and max_native_db_error < 1e-12,
        "off_grid_interpolation_residual_quantified": bool(np.isfinite(off_grid_db_error) and np.isfinite(off_grid_reconstruction_error) and off_grid_db_error >= 0.0),
        "all_models_solved_three_key_conditions": len(attribution_rows) == 3 and all(len(per) == 3 for per in solve_results.values()),
        "attribution_models_validated": all(
            solve_results[name][c]["solution_acceptance"]["full_matrix_residual_ok"] is True
            and solve_results[name][c]["solution_acceptance"]["nonnegative_ok"] is True
            and solve_results[name][c]["solution_acceptance"]["particle_number_conservation_ok"] is True
            for name in solve_results for c in solve_results[name]
        ),
        "spectral_species_decomposition_complete": all(
            set(row["old_visible_by_species_W_m2_sr"]) == {"ArI", "ArII", "ArIII"}
            and set(row["old_full_by_species_W_m2_sr"]) == {"ArI", "ArII", "ArIII"}
            and len(row["key_line_attribution"]) == 2 for row in spectral_rows
        ),
        "model_hashes_bound": sha256_file(old_path) == str(old_entry["dataset_sha256"]) and sha256_file(new_path) == str(new_entry["dataset_sha256"]),
        "frozen_budget_reference_unchanged": dict(DEFAULT_CONVERGENCE_BUDGET) == {
            "charge_fraction_max_change_pp": 2.0, "visible_NIR_radiance_relative_change": 0.10,
            "main_nonweak_line_relative_change": 0.10, "key_line_ratio_relative_change": 0.10,
            "high_state_effective_rate_relative_change": 0.10,
        },
    }
    summary = {
        "milestone": "R2 McElroy evidence: 981+9 channel comparison, key-line/detailed-balance audit, spectral/species attribution",
        "date": "2026-12-27", "elapsed_s": time.perf_counter() - started,
        "research_only": True, "production_admission": False,
        "model_identities": {
            "M10_old": {"model_id": OLD_ID, "dataset_sha256": str(old_entry["dataset_sha256"])},
            "McElroy45_full": {"model_id": NEW_ID, "dataset_sha256": str(new_entry["dataset_sha256"])},
                    },
        "source_sha256": raw_sha,
        "channel_comparison": channel_comparison,
        "key_line_checks": key_line_checks,
        "detailed_balance_audit": detailed_balance_audit,
        "source_vs_new9_attribution": attribution_rows,
        "spectral_attribution": spectral_rows,
        "solve_seconds": solve_seconds,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "All values are theoretical research-candidate spectra; no experimental validation is claimed.",
            "Signed and absolute relative differences are reported separately; old report table labels that printed absolute changes without sign are superseded by these signed/absolute fields.",
            "Attribution conditions are three key fixed-density conditions; they do not replace full 12-condition truncation acceptance.",
            "Upsilon interpolation is linear in Te on the native 20-point grid; log-interpolation sensitivity is not computed here. Off-grid linear interpolation of stored rates does not preserve exact detailed balance; the quantified residual is reported and all solver/acceptance conditions remain on-grid.",
            "The McElroy45 common-981 variant is a derived attribution model only and is not a registered candidate.",
        ],
    }
    summary = _json_safe(summary)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    summary = run_study(output=args.output)
    print(json.dumps({
        "status": summary["status"], "checks": summary["checks"],
        "channel_comparison": {k: v for k, v in summary["channel_comparison"].items() if k not in ("new_9_pairs", "common_pair_rate_comparison")},
        "key_lines": [{k: v for k, v in item.items() if k in ("name", "transition_id", "transition_wavelength_nm", "gap_eV", "wavelength_medium", "self_transition_matches_gap", "nist_priority_preserved")} for item in summary["key_line_checks"]],
        "detailed_balance_audit": summary["detailed_balance_audit"],
        "source_vs_new9_attribution": summary["source_vs_new9_attribution"],
        "solve_seconds": summary["solve_seconds"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
