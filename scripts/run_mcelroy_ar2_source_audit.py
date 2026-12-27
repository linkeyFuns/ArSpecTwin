# ruff: noqa: E501
"""McElroy 2024 Ar II source ingestion audit: fixed-column ADF04 parse, hand check, ColRadPy cross-check."""

from __future__ import annotations

import argparse
import importlib
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.atomic.adf_parsers import parse_adf04_fixed_ityp3
from arspectwin.atomic.data_hub.adapters import parse_asset
from arspectwin.atomic.data_hub.quality import QualityGate
from arspectwin.atomic.data_hub.registry import SourceRegistry, sha256_file
from arspectwin.atomic.kinetic_adapters import (
    KELVIN_TO_EV,
    _maxwellian_rate_from_upsilon,
)
from scripts.akd_common import new_run_dir, write_json

ROOT = Path(__file__).resolve().parents[1]
TRACKED = ROOT / "docs/MCELROY_2024_AR2_SOURCE_AUDIT_SUMMARY.json"
ASSET_ID = "mcelroy_ar2_2024_correct_bp_3"
EXPECTED_SHA = "2326a928c4cb42478844e59eafa69d3604003bc48b6b22d55472b086d6791100"
EXPECTED_COUNTS = {"levels": 250, "transitions": 31125, "temperatures": 20, "positive_upsilon": 622500}


def _colradpy_crosscheck(raw_path: Path, parsed: Any) -> dict[str, Any]:
    try:
        module = importlib.import_module("colradpy.read_adf04_py3_class")
    except Exception as exc:  # optional local cross-check package
        return {"colradpy_available": False, "reason": f"{type(exc).__name__}: {exc}"}
    try:
        read_adf04 = module.read_adf04
        data = read_adf04(str(raw_path))
        configs = list(data["atomic"]["config"])
        energy = np.asarray(data["atomic"]["energy"], dtype=np.float64)
        temp = np.asarray(data["input_file"]["temp_grid"], dtype=np.float64)
        excit = np.asarray(data["rates"]["excit"]["col_excit"], dtype=np.float64)
        pairs = np.asarray(data["rates"]["excit"]["col_transitions"], dtype=np.int64)
        a_values = np.asarray(data["rates"]["a_val"], dtype=np.float64)
        inf_energy = np.asarray(data["rates"]["inf_engy"], dtype=np.float64)
        ours_energy = np.asarray([lv.excitation_energy_cm1 for lv in parsed.levels], dtype=np.float64)
        ours_temp = np.asarray(parsed.temperatures_K, dtype=np.float64)
        ours_ups = np.asarray([tr.effective_collision_strengths for tr in parsed.transitions], dtype=np.float64)
        ours_a = np.asarray([tr.einstein_a_s for tr in parsed.transitions], dtype=np.float64)
        ours_limits = np.asarray([tr.born_bethe_limit for tr in parsed.transitions], dtype=np.float64)
        ours_pairs = np.asarray([[tr.upper_index, tr.lower_index] for tr in parsed.transitions], dtype=np.int64)
        sign_mismatch = int(np.sum(np.sign(np.asarray(inf_energy)) != np.sign(ours_limits)))
        return {
            "colradpy_available": True,
            "colradpy_version": _package_version("colradpy"),
            "levels_count": len(configs),
            "levels_match": len(configs) == len(parsed.levels),
            "configuration_prefix_match_count": sum(1 for c, lv in zip(configs, parsed.levels, strict=False) if str(c).strip() == lv.raw_configuration),
            "temperature_count": int(temp.size),
            "temperature_max_abs_diff_K": float(np.max(np.abs(temp - ours_temp))) if temp.shape == ours_temp.shape else None,
            "energy_max_abs_diff_cm1": float(np.max(np.abs(energy - ours_energy))) if energy.shape == ours_energy.shape else None,
            "transition_count": int(pairs.shape[0]),
            "pair_order_match": bool(pairs.shape == ours_pairs.shape and np.array_equal(pairs, ours_pairs)),
            "upsilon_shape": list(excit.shape),
            "upsilon_max_abs_diff": float(np.max(np.abs(excit - ours_ups))) if excit.shape == ours_ups.shape else None,
            "a_max_abs_diff": float(np.max(np.abs(a_values - ours_a))) if a_values.shape == ours_a.shape else None,
            "limit_field_count": int(inf_energy.size),
            "limit_max_abs_diff_vs_abs_ours": float(np.max(np.abs(inf_energy - np.abs(ours_limits)))) if inf_energy.shape == ours_limits.shape else None,
            "limit_sign_mismatch_count": sign_mismatch,
            "colradpy_limit_min": float(inf_energy.min()) if inf_energy.size else None,
            "colradpy_limit_max": float(inf_energy.max()) if inf_energy.size else None,
            "signed_limit_min": float(ours_limits.min()),
            "signed_limit_max": float(ours_limits.max()),
            "finding": (
                "ColRadPy 1.1 read_adf04 reproduces 250 levels, 20 temperatures, 31125 pairs, A and Upsilon, "
                "but its whitespace tokenization loses the sign of negative full-width Born/Bethe limits; "
                "the fixed-column parser preserves all signs and agrees with abs-value magnitudes."
            ),
        }
    except Exception as exc:
        return {"colradpy_available": True, "colradpy_crosscheck_failed": f"{type(exc).__name__}: {exc}"}


def _package_version(name: str) -> str | None:
    try:
        from importlib.metadata import version
        return version(name)
    except Exception:
        return None


def run_study(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, out_dir = new_run_dir("mcelroy_ar2_source_audit", run_id)
    # Allow locally installed optional ColRadPy target directory without adding a project dependency.
    optional_target = ROOT / "outputs/colradpy_pkg"
    if optional_target.is_dir() and str(optional_target) not in sys.path:
        sys.path.insert(0, str(optional_target))
    registry = SourceRegistry(ROOT)
    asset = registry.get(ASSET_ID)
    raw_paths = [ROOT / f.path for f in asset.files if (ROOT / f.path).is_file()]
    if not raw_paths:
        raise FileNotFoundError("McElroy raw DAT file missing locally")
    raw_path = raw_paths[0]
    raw_sha = sha256_file(raw_path)
    text = raw_path.read_text(encoding="utf-8", errors="replace")
    parsed = parse_adf04_fixed_ityp3(text, filename=raw_path.name, source_sha256=raw_sha)
    positive_upsilon = sum(
        1 for tr in parsed.transitions for value in tr.effective_collision_strengths if value > 0.0
    )
    # Exact hand check at 10000 K for ground fine-structure transition 2->1.
    levels = {lv.index: lv for lv in parsed.levels}
    first = next(tr for tr in parsed.transitions if tr.upper_index == 2 and tr.lower_index == 1)
    temp_index_10000 = parsed.temperatures_K.index(10000.0)
    upsilon_10000 = float(first.effective_collision_strengths[temp_index_10000])
    gap_eV = float(levels[2].excitation_energy_eV - levels[1].excitation_energy_eV)
    te_10000_eV = 10000.0 * KELVIN_TO_EV
    k_exc_arr, k_deexc_arr, hand_balance_error = _maxwellian_rate_from_upsilon(
        np.asarray([upsilon_10000], dtype=np.float64),
        np.asarray([te_10000_eV], dtype=np.float64),
        gap_eV=gap_eV,
        lower_degeneracy=int(levels[1].degeneracy),
        upper_degeneracy=int(levels[2].degeneracy),
    )
    hand = {
        "transition": "2->1",
        "temperature_K": 10000.0,
        "temperature_eV": te_10000_eV,
        "A_s-1": float(first.einstein_a_s),
        "upsilon": upsilon_10000,
        "delta_E_eV": gap_eV,
        "lower_degeneracy_g1": int(levels[1].degeneracy),
        "upper_degeneracy_g2": int(levels[2].degeneracy),
        "k_exc_m3_s": float(k_exc_arr[0]),
        "k_deexc_m3_s": float(k_deexc_arr[0]),
        "expected_A": 0.0527,
        "expected_upsilon": 3.50,
        "expected_delta_E_eV": 0.17750,
        "expected_k_exc_m3_s": 6.145e-14,
        "expected_k_deexc_m3_s": 1.510e-13,
        "relative_errors": {
            "A": abs(float(first.einstein_a_s) - 0.0527) / 0.0527,
            "upsilon": abs(upsilon_10000 - 3.50) / 3.50,
            "delta_E": abs(gap_eV - 0.17750) / 0.17750,
            "k_exc": abs(float(k_exc_arr[0]) - 6.145e-14) / 6.145e-14,
            "k_deexc": abs(float(k_deexc_arr[0]) - 1.510e-13) / 1.510e-13,
        },
        "detailed_balance_relative_error": hand_balance_error,
    }
    # Validate all native-grid transitions for detailed balance and signed limits.
    max_balance = 0.0
    equal_energy_pairs = []
    poor_detailed_balance = []
    for tr in parsed.transitions:
        lo, up = levels[tr.lower_index], levels[tr.upper_index]
        gap = up.excitation_energy_eV - lo.excitation_energy_eV
        if gap <= 0.0:
            equal_energy_pairs.append([tr.upper_index, tr.lower_index])
            continue
        ups = np.asarray(tr.effective_collision_strengths, dtype=np.float64)
        te_native = np.asarray(parsed.temperatures_K, dtype=np.float64) * KELVIN_TO_EV
        _, _, rel = _maxwellian_rate_from_upsilon(
            ups, te_native, gap_eV=gap,
            lower_degeneracy=int(lo.degeneracy), upper_degeneracy=int(up.degeneracy),
        )
        max_balance = max(max_balance, rel)
        if rel >= 1.0e-12:
            poor_detailed_balance.append([tr.upper_index, tr.lower_index, rel])
    negative_limits = sum(1 for tr in parsed.transitions if tr.born_bethe_limit < 0.0)
    positive_limits = sum(1 for tr in parsed.transitions if tr.born_bethe_limit > 0.0)
    zero_limits = sum(1 for tr in parsed.transitions if tr.born_bethe_limit == 0.0)
    tiny_a = sum(1 for tr in parsed.transitions if 0.0 < tr.einstein_a_s <= 1.0e-20)
    bundle = parse_asset(ROOT, asset)
    quality = QualityGate().evaluate(asset, bundle).to_dict()
    colradpy = _colradpy_crosscheck(raw_path, parsed)
    checks = {
        "raw_sha_matches_expected": raw_sha == EXPECTED_SHA,
        "raw_bytes_preserved_local": raw_path.stat().st_size == 5772799,
        "expected_counts_match": (
            len(parsed.levels) == EXPECTED_COUNTS["levels"]
            and len(parsed.transitions) == EXPECTED_COUNTS["transitions"]
            and len(parsed.temperatures_K) == EXPECTED_COUNTS["temperatures"]
            and positive_upsilon == EXPECTED_COUNTS["positive_upsilon"]
        ),
        "unique_pairs_match_combination": len(parsed.transitions) == 250 * 249 // 2 and len({(t.upper_index, t.lower_index) for t in parsed.transitions}) == len(parsed.transitions),
        "hand_check_matches_expected": (
            hand["relative_errors"]["A"] < 1e-9
            and hand["relative_errors"]["upsilon"] < 1e-9
            and hand["relative_errors"]["delta_E"] < 1e-5
            and hand["relative_errors"]["k_exc"] < 1e-4
            and hand["relative_errors"]["k_deexc"] < 1e-4
        ),
        "hand_detailed_balance_ok": hand_balance_error < 1.0e-12,
        "all_native_transitions_detailed_balance_ok": max_balance < 1.0e-12 and not poor_detailed_balance,
        "signed_limit_preserved_and_counted": negative_limits == 8101 and positive_limits == 22846 and zero_limits == 178,
        "tiny_a_count_audited": tiny_a == 6662,
        "equal_or_reversed_energy_pairs_audited": len(equal_energy_pairs) == 7,
        "adapter_quality_gate_not_rejected": quality["state"] != "rejected_conflict" and bundle.summary.adapter == "mcelroy_ar2_adf04_fixed",
        "upsilon_and_limit_not_cross_section": not bundle.cross_sections and bundle.summary.processes == 0,
        "colradpy_crosscheck_completed": bool(colradpy.get("colradpy_available") and "colradpy_crosscheck_failed" not in colradpy and colradpy.get("levels_match") and colradpy.get("upsilon_max_abs_diff") == 0.0 and colradpy.get("a_max_abs_diff") == 0.0),
    }
    summary = {
        "milestone": "McElroy 2024 Ar II author-authorized ADF04 ITYP=3 source ingestion and parse audit",
        "date": "2026-12-27", "run_id": run_id, "output_root": out_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started, "research_only": True, "production_admission": False,
        "asset_id": ASSET_ID,
        "source_record": "docs/MCELROY_2024_AR2_SOURCE_RECORD.json",
        "manifest": "data/manifests/mcelroy_ar2_2024.yaml",
        "raw": {
            "path": raw_path.relative_to(ROOT).as_posix(), "bytes": raw_path.stat().st_size,
            "sha256": raw_sha, "expected_sha256": EXPECTED_SHA, "local_only": True,
        },
        "license_citation": {
            "doi": "10.1016/j.jqsrt.2024.109080",
            "citation": "McElroy 2024, Journal of Quantitative Spectroscopy and Radiative Transfer, DOI: 10.1016/j.jqsrt.2024.109080",
            "authorization_scope": "Author permits commercial and non-commercial use with mandatory DOI citation.",
            "authorization_date": "2026-12-27",
            "authorization_date_basis": "Recorded from the user-provided author authorization statement in the task input on 2026-12-27; original correspondence date not separately supplied.",
            "license_status": asset.license_status,
        },
        "parser": {
            "format": "real ADF04 ITYP=3 fixed-column layout: 4+4 index columns; 22 x 8-char fields A+20 Upsilon+signed Born/Bethe limit",
            "level_count": len(parsed.levels), "transition_count": len(parsed.transitions),
            "temperature_count": len(parsed.temperatures_K),
            "temperatures_K": list(parsed.temperatures_K),
            "temperatures_eV": [float(v) * KELVIN_TO_EV for v in parsed.temperatures_K],
            "positive_upsilon_count": positive_upsilon,
            "negative_limit_count": negative_limits, "positive_limit_count": positive_limits, "zero_limit_count": zero_limits,
            "tiny_a_le_1e-20_count": tiny_a,
            "equal_or_reversed_energy_pair_count": len(equal_energy_pairs),
            "equal_or_reversed_energy_pairs": equal_energy_pairs,
            "max_native_detailed_balance_relative_error": max_balance,
            "upsilon_min": float(min(v for t in parsed.transitions for v in t.effective_collision_strengths)),
            "upsilon_max": float(max(v for t in parsed.transitions for v in t.effective_collision_strengths)),
            "a_min": float(min(t.einstein_a_s for t in parsed.transitions)),
            "a_max": float(max(t.einstein_a_s for t in parsed.transitions)),
            "born_bethe_limit_min": float(min(t.born_bethe_limit for t in parsed.transitions)),
            "born_bethe_limit_max": float(max(t.born_bethe_limit for t in parsed.transitions)),
            "semantics_note": "Upsilon is effective collision strength (dimensionless) and Born/Bethe limit is signed model parameter; neither is cross section or direct rate; fixed-column slicing preserves negative signs.",
        },
        "hand_check_10000K": hand,
        "adapter": {"summary": bundle.summary.to_dict(), "quality": quality, "normalized_levels": len(bundle.levels), "normalized_collision_strengths": len(bundle.collision_strengths), "cross_section_records": len(bundle.cross_sections)},
        "colradpy_crosscheck": colradpy,
        "checks": checks,
        "status": "PASS_RESEARCH_CANDIDATE" if all(checks.values()) else "CHECK",
        "limitations": [
            "Raw McElroy DAT bytes remain local-only under the repository data boundary; tracked records preserve source version, SHA-256, DOI, authorization scope/date and manifest.",
            "ColRadPy 1.1 whitespace reader agrees on levels/temperatures/A/Upsilon but its negative limit sign handling is not reliable for glued fixed-width fields; fixed-column parser is authoritative for signed limits.",
            "Upsilon/Born-Bethe values are not converted to cross sections; conversion to Maxwellian rates is performed separately with detailed-balance validation.",
            "All values are theoretical/author-provided research candidate data; production_admission=false and default crv12_306state remains unchanged.",
        ],
    }
    write_json(out_dir / "summary.json", summary)
    write_json(TRACKED, summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_study(args.run_id)
    print(json.dumps({
        "run_id": summary["run_id"], "status": summary["status"], "checks": summary["checks"],
        "parser_counts": {k: summary["parser"][k] for k in ("level_count", "transition_count", "temperature_count", "positive_upsilon_count", "negative_limit_count", "equal_or_reversed_energy_pair_count")},
        "hand": summary["hand_check_10000K"], "colradpy": summary["colradpy_crosscheck"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
