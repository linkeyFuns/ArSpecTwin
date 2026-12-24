# ruff: noqa: E501
"""AKD-18: autonomous FAC/pfac Ar I/II/III structure and rate convergence audit (research only)."""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from typing import Any

import numpy as np

from scripts.akd_common import ROOT, sha256_file, write_json
from scripts.akd_open_adas_research import load_nist_ar_ii_states
from scripts.run_akd04_fac_summary import (
    _parse_levels,
    _parse_rate_table,
    _rate_table_summary,
)

FAC_ROOT = ROOT / "outputs/akd01-akd07/fac/akd18"
SPECIES = ("ar1", "ar2", "ar3")
SIZES = ("small", "large")
NIST_RAW = {
    "ar1": ROOT / "data/raw/nist_asd_ArI_vacuum_20261211.tsv",
    "ar2": ROOT / "data/raw/nist_asd_ArII_vacuum_20261211.tsv",
    "ar3": ROOT / "data/raw/nist_asd_ArIII_vacuum_20261224.tsv",
}


def _run_wsl_pfac(species: str, size: str) -> None:
    work_dir = FAC_ROOT / f"{species}_{size}"
    work_dir.mkdir(parents=True, exist_ok=True)
    command = (
        "set -e; "
        f"WD=/mnt/d/Dev/Projects/ArSpecTwin/outputs/akd01-akd07/fac/akd18/{species}_{size}; "
        "mkdir -p \"$WD\"; "
        "cp /mnt/d/Dev/Projects/ArSpecTwin/scripts/fac_inputs/akd18_pfac_species.py \"$WD\"/; "
        "cd \"$WD\"; "
        "PYTHONPATH=$HOME/akd-fac/fac/build/lib.linux-x86_64-cpython-312 "
        f"~/akd-fac/env/bin/python akd18_pfac_species.py --species {species} --size {size}"
    )
    subprocess.run(["wsl", "-e", "bash", "-lc", command], check=True)


def _pfac_key(level: dict[str, Any]) -> tuple[str, int, str]:
    return (str(level["configuration"]), int(level["two_j"]), str(level["tail"]))


def _unique_groups(levels: list[dict[str, Any]]) -> tuple[dict[tuple[str, int, str], dict[str, Any]], int]:
    groups: dict[tuple[str, int, str], list[dict[str, Any]]] = {}
    for level in levels:
        groups.setdefault(_pfac_key(level), []).append(level)
    unique = {key: values[0] for key, values in groups.items() if len(values) == 1}
    return unique, len(groups) - len(unique)


def _compare_rates(
    small_blocks: list[dict[str, Any]],
    large_blocks: list[dict[str, Any]],
    small_levels: list[dict[str, Any]],
    large_levels: list[dict[str, Any]],
    *,
    expected_columns: int,
) -> dict[str, Any]:
    small_unique, small_dup = _unique_groups(small_levels)
    large_unique, large_dup = _unique_groups(large_levels)
    common_keys = set(small_unique) & set(large_unique)
    small_by_index = {level["index"]: key for key, level in small_unique.items() if key in common_keys}
    large_by_index = {level["index"]: key for key, level in large_unique.items() if key in common_keys}
    large_pairs: dict[tuple[Any, Any], list[dict[str, Any]]] = {}
    for block in large_blocks:
        lower = large_by_index.get(block["lower_index"])
        upper = large_by_index.get(block["upper_index"])
        if lower is not None and upper is not None:
            large_pairs.setdefault((lower, upper), []).append(block)
    matched = 0
    ambiguous = 0
    cs_diffs: list[float] = []
    rate_diffs: list[float] = []
    threshold_diffs: list[float] = []
    all_rows: list[list[float]] = []
    for small_block in small_blocks:
        all_rows.extend(small_block["rows"])
        lower = small_by_index.get(small_block["lower_index"])
        upper = small_by_index.get(small_block["upper_index"])
        if lower is None or upper is None:
            continue
        candidates = large_pairs.get((lower, upper), [])
        if len(candidates) != 1:
            if len(candidates) > 1:
                ambiguous += 1
            continue
        large_block = candidates[0]
        small_values = np.asarray(small_block["rows"], dtype=np.float64)
        large_values = np.asarray(large_block["rows"], dtype=np.float64)
        if small_values.shape != large_values.shape or small_values.size == 0:
            continue
        matched += 1
        threshold_diffs.append(abs(float(large_block["threshold_eV"]) - float(small_block["threshold_eV"])))
        cs_diffs.extend(
            np.abs(small_values[:, 1] - large_values[:, 1])
            / np.maximum(np.abs(large_values[:, 1]), 1e-300)
        )
        rate_diffs.extend(
            np.abs(small_values[:, 2] - large_values[:, 2])
            / np.maximum(np.abs(large_values[:, 2]), 1e-300)
        )
    array = np.asarray(all_rows, dtype=np.float64) if all_rows else np.empty((0, expected_columns))
    return {
        "unique_state_keys_small": len(small_unique),
        "unique_state_keys_large": len(large_unique),
        "duplicate_state_keys_small": small_dup,
        "duplicate_state_keys_large": large_dup,
        "unique_common_states": len(common_keys),
        "matched_transitions": matched,
        "unmatched_or_nonunique_transitions_skipped": len(small_blocks) - matched,
        "ambiguous_candidate_matches": ambiguous,
        "comparison_points": len(rate_diffs),
        "max_threshold_difference_eV": float(max(threshold_diffs)) if threshold_diffs else None,
        "cs_integral_median_relative_difference": float(np.median(cs_diffs)) if cs_diffs else None,
        "cs_integral_max_relative_difference": float(max(cs_diffs)) if cs_diffs else None,
        "rate_a_median_relative_difference": float(np.median(rate_diffs)) if rate_diffs else None,
        "rate_a_max_relative_difference": float(max(rate_diffs)) if rate_diffs else None,
        "all_values_finite_nonnegative": bool(
            array.size > 0 and np.isfinite(array).all() and (array[:, 1:] >= 0.0).all()
        ),
        "columns_note": "FAC .cer/.cir rows: temp, cs integral, rate column a (and optional cs1/rate1); these are FAC table columns, not independently validated Upsilon.",
    }


def _nist_level_cross_check(species: str, levels: list[dict[str, Any]], nist_states: list[dict[str, Any]]) -> dict[str, Any]:
    # J/parity nearest-energy check only; not an identity mapping.
    first = levels[:20]
    target_counts: dict[tuple[str, str, str, float], list[int]] = {}
    rows = []
    for level in first:
        parity = level["parity"]
        candidates = [
            state
            for state in nist_states
            if state["parity"] == parity and abs(float(state["j"]) * 2.0 - int(level["two_j"])) < 1e-6
        ]
        if not candidates:
            rows.append({"fac_index": level["index"], "status": "no_nist_j_parity_candidate"})
            continue
        best = min(candidates, key=lambda state: abs(float(state["energy_eV"]) - float(level["energy_eV"])))
        key = (str(best["conf"]), str(best["term"]), str(best["j_text"]), round(float(best["energy_eV"]), 6))
        target_counts.setdefault(key, []).append(int(level["index"]))
        rows.append(
            {
                "fac_index": level["index"],
                "fac_energy_eV": level["energy_eV"],
                "fac_parity": level["parity"],
                "fac_two_j": level["two_j"],
                "nist_conf": best["conf"],
                "nist_term": best["term"],
                "nist_j": best["j_text"],
                "nist_energy_eV": best["energy_eV"],
                "abs_energy_diff_eV": abs(float(best["energy_eV"]) - float(level["energy_eV"])),
            }
        )
    matched = [row for row in rows if "abs_energy_diff_eV" in row]
    unique_rows = [
        row
        for row in matched
        if len(target_counts[(row["nist_conf"], row["nist_term"], row["nist_j"], round(row["nist_energy_eV"], 6))]) == 1
    ]
    return {
        "status": "J/parity nearest-energy cross-check only; duplicate nearest targets excluded from unique counts; not an identity mapping",
        "first20_rows": len(first),
        "candidate_rows": len(matched),
        "unique_nearest_within_0.05_eV": sum(row["abs_energy_diff_eV"] <= 0.05 for row in unique_rows),
        "unique_nearest_within_0.2_eV": sum(row["abs_energy_diff_eV"] <= 0.2 for row in unique_rows),
        "duplicate_nearest_target_rows": len(matched) - len(unique_rows),
        "median_abs_energy_diff_eV": float(np.median([row["abs_energy_diff_eV"] for row in matched])) if matched else None,
    }


def run_audit(*, run_fac: bool = False) -> dict[str, Any]:
    started = time.perf_counter()
    if run_fac:
        for species in SPECIES:
            for size in SIZES:
                _run_wsl_pfac(species, size)
    nist_states = {
        species: load_nist_ar_ii_states(path)[0] for species, path in NIST_RAW.items()
    }
    summary: dict[str, Any] = {
        "milestone": "AKD-18 FAC/pfac Ar I/II/III autonomous structure and rate convergence audit",
        "generated_date": "2026-12-24",
        "evidence_level": "E2 independent theoretical calculation audit; no experimental validation; no production admission",
        "research_only": True,
        "production_admission": False,
        "fac_version": "1.1.5",
        "fac_license": "GPL-3.0 independent WSL environment; outputs used as data only",
        "temperature_grid_eV": [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5],
        "config_spaces": {
            "small": ["g", "s", "p", "d"],
            "large": ["g", "s", "p", "d", "s5", "p5", "d4"],
        },
        "species": {},
    }
    for species in SPECIES:
        entries: dict[str, Any] = {}
        for size in SIZES:
            directory = FAC_ROOT / f"{species}_{size}"
            prefix = f"{species}_{size}"
            lev_path = directory / f"{prefix}.lev"
            cer_path = directory / f"{prefix}.cer"
            cir_path = directory / f"{prefix}.cir"
            levels = _parse_levels(lev_path)
            cer = _parse_rate_table(cer_path)
            cir = _parse_rate_table(cir_path)
            entries[size] = {
                "levels": levels,
                "cer": cer,
                "cir": cir,
                "files": {
                    name: {"path": path.relative_to(ROOT).as_posix(), "bytes": path.stat().st_size, "sha256": sha256_file(path)}
                    for name, path in (("lev", lev_path), ("cer", cer_path), ("cir", cir_path))
                },
            }
        small_levels = entries["small"]["levels"]
        large_levels = entries["large"]["levels"]
        small_unique, small_dup = _unique_groups(small_levels)
        large_unique, large_dup = _unique_groups(large_levels)
        common_keys = set(small_unique) & set(large_unique)
        energy_diffs = [
            abs(float(small_unique[key]["energy_eV"]) - float(large_unique[key]["energy_eV"]))
            for key in common_keys
        ]
        species_summary = {
            "file_hashes": {
                size: entries[size]["files"] for size in SIZES
            },
            "level_counts": {size: len(entries[size]["levels"]) for size in SIZES},
            "duplicate_state_keys": {"small": small_dup, "large": large_dup},
            "unique_state_key_counts": {"small": len(small_unique), "large": len(large_unique)},
            "common_unique_states": len(common_keys),
            "level_config_convergence": {
                "matching_rule": "unique (configuration, 2J, FAC parent tail) state key in both configs; duplicate keys excluded",
                "common_state_count": len(common_keys),
                "median_abs_energy_difference_eV": float(np.median(energy_diffs)) if energy_diffs else None,
                "max_abs_energy_difference_eV": float(max(energy_diffs)) if energy_diffs else None,
            },
            "excitation_rate_convergence": _compare_rates(
                entries["small"]["cer"], entries["large"]["cer"], small_levels, large_levels, expected_columns=5
            ),
            "ionization_rate_convergence": _compare_rates(
                entries["small"]["cir"], entries["large"]["cir"], small_levels, large_levels, expected_columns=3
            ),
            "small_rate_table_summaries": {
                "cer": _rate_table_summary(entries["small"]["cer"], expected_columns=5),
                "cir": _rate_table_summary(entries["small"]["cir"], expected_columns=3),
            },
            "large_rate_table_summaries": {
                "cer": _rate_table_summary(entries["large"]["cer"], expected_columns=5),
                "cir": _rate_table_summary(entries["large"]["cir"], expected_columns=3),
            },
            "nist_first20_cross_check_small": _nist_level_cross_check(
                species, small_levels, nist_states[species]
            ),
            "nist_first20_cross_check_large": _nist_level_cross_check(
                species, large_levels, nist_states[species]
            ),
        }
        summary["species"][species] = species_summary
    summary["elapsed_s"] = time.perf_counter() - started
    summary["limitations"] = [
        "All FAC/pfac data are independent theoretical candidates; near-threshold resonance physics is absent in distorted-wave mode and no arbitrary scaling is applied.",
        "Rate columns are FAC .cer/.cir table columns (cs integral and rate column a/a1); absolute rate units and conversion to effective collision strength require manual FAC documentation verification.",
        "Configuration convergence compares unique (configuration, 2J, FAC parent tail) state identities; unmatched or duplicate keys are excluded.",
        "NIST first-20 comparison is J/parity nearest-energy cross-check only and is not a unique state-identity mapping.",
        "Energy-grid / quadrature convergence, detailed balance inversion and uncertainty propagation remain pending AKD-18 follow-up / AKD-19/20.",
        "No production admission, no frozen-contract changes and no E4-E6 validation.",
    ]
    write_json(FAC_ROOT / "akd18_fac_autonomous_summary.json", summary)
    tracked = {
        **summary,
        "summary_path": (FAC_ROOT / "akd18_fac_autonomous_summary.json").relative_to(ROOT).as_posix(),
        "summary_sha256": sha256_file(FAC_ROOT / "akd18_fac_autonomous_summary.json"),
    }
    write_json(ROOT / "docs/AKD_18_FAC_AUTONOMOUS_SUMMARY.json", tracked)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-fac", action="store_true")
    args = parser.parse_args()
    summary = run_audit(run_fac=args.run_fac)
    compact = {
        species: {
            "levels": data["level_counts"],
            "common_unique_states": data["common_unique_states"],
            "energy_median_max_eV": [
                data["level_config_convergence"]["median_abs_energy_difference_eV"],
                data["level_config_convergence"]["max_abs_energy_difference_eV"],
            ],
            "excitation_matched": data["excitation_rate_convergence"]["matched_transitions"],
            "excitation_rate_median_max": [
                data["excitation_rate_convergence"]["rate_a_median_relative_difference"],
                data["excitation_rate_convergence"]["rate_a_max_relative_difference"],
            ],
            "ionization_matched": data["ionization_rate_convergence"]["matched_transitions"],
            "nist_small": data["nist_first20_cross_check_small"],
        }
        for species, data in summary["species"].items()
    }
    print(json.dumps({"species": compact, "elapsed_s": summary["elapsed_s"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
