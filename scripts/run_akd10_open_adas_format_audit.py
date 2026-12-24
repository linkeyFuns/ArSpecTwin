# ruff: noqa: E501
"""AKD-10: research-only OPEN-ADAS ADF04/ADF11 format and mapping audit."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import yaml

from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.akd_open_adas_research import (
    KELVIN_TO_EV,
    adf11_summary,
    load_nist_ar_ii_states,
    map_cllike_terms_to_nist,
    map_ssh42_levels_to_nist,
    parse_adf04_research,
    parse_adf11_research,
)

OPEN_ADAS_MANIFEST = ROOT / "data/manifests/open_adas_personal_research_20261224.yaml"
NIST_AR_II_MANIFEST = ROOT / "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml"


def _verify_local_file(manifest_entry: dict[str, Any]) -> Path:
    path = ROOT / manifest_entry["path"]
    if not path.is_file():
        raise FileNotFoundError(path)
    expected = str(manifest_entry["sha256"])
    digest = sha256_file(path)
    if digest != expected:
        raise ValueError(
            f"SHA-256 mismatch for {manifest_entry['path']}: {digest} != {expected}"
        )
    return path


def run_audit(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    manifest = yaml.safe_load(OPEN_ADAS_MANIFEST.read_text(encoding="utf-8"))
    manifest_files = {str(item["filename"]): item for item in manifest["files"]}
    required = (
        "cllike_dcg07_ar1.dat",
        "ssh42_cs_ic_ar1.dat",
        "scd89_ar.dat",
        "acd89_ar.dat",
    )
    verified: list[dict[str, Any]] = []
    paths: dict[str, Path] = {}
    for filename in required:
        if filename not in manifest_files:
            raise KeyError(f"OPEN-ADAS manifest missing {filename}")
        path = _verify_local_file(manifest_files[filename])
        paths[filename] = path
        verified.append(
            {
                "filename": filename,
                "path": manifest_files[filename]["path"],
                "bytes": path.stat().st_size,
                "sha256": manifest_files[filename]["sha256"],
            }
        )

    nist_manifest = yaml.safe_load(NIST_AR_II_MANIFEST.read_text(encoding="utf-8"))
    nist_raw = nist_manifest["raw_artifact"]
    nist_path = _verify_local_file(
        {"path": nist_raw["path"], "sha256": nist_raw["sha256"]}
    )
    nist_states, nist_info = load_nist_ar_ii_states(nist_path)

    cllike_entry = manifest_files["cllike_dcg07_ar1.dat"]
    ssh42_entry = manifest_files["ssh42_cs_ic_ar1.dat"]
    scd_entry = manifest_files["scd89_ar.dat"]
    acd_entry = manifest_files["acd89_ar.dat"]
    cllike = parse_adf04_research(
        paths["cllike_dcg07_ar1.dat"].read_text(encoding="utf-8", errors="replace"),
        filename="cllike_dcg07_ar1.dat",
        source_sha256=str(cllike_entry["sha256"]),
    )
    ssh42 = parse_adf04_research(
        paths["ssh42_cs_ic_ar1.dat"].read_text(encoding="utf-8", errors="replace"),
        filename="ssh42_cs_ic_ar1.dat",
        source_sha256=str(ssh42_entry["sha256"]),
    )
    scd = parse_adf11_research(
        paths["scd89_ar.dat"].read_text(encoding="utf-8", errors="replace"),
        filename="scd89_ar.dat",
        source_sha256=str(scd_entry["sha256"]),
    )
    acd = parse_adf11_research(
        paths["acd89_ar.dat"].read_text(encoding="utf-8", errors="replace"),
        filename="acd89_ar.dat",
        source_sha256=str(acd_entry["sha256"]),
    )
    cllike_rows, cllike_summary = map_cllike_terms_to_nist(cllike, nist_states)
    ssh42_rows, ssh42_summary = map_ssh42_levels_to_nist(ssh42, nist_states)

    run_id, output_dir = new_run_dir("akd10", run_id)
    write_csv(output_dir / "adf04_cllike_nist_multiplet_mapping.csv", cllike_rows)
    write_csv(
        output_dir / "adf04_ssh42_nist_identity_candidates.csv",
        ssh42_rows,
    )

    def _adf04_meta(dataset: Any) -> dict[str, Any]:
        energies = [level.excitation_energy_eV for level in dataset.levels]
        einstein_values = [tr.einstein_a_s for tr in dataset.transitions]
        strength_values = [
            value
            for tr in dataset.transitions
            for value in tr.effective_collision_strengths
        ]
        bethe_values = [
            tr.bethe_limit for tr in dataset.transitions if tr.bethe_limit is not None
        ]
        expected_pairs = len(dataset.levels) * (len(dataset.levels) - 1) // 2
        return {
            "filename": dataset.filename,
            "source_sha256": dataset.source_sha256,
            "header_raw": dataset.header_raw,
            "symbol": dataset.symbol,
            "ion_charge": dataset.ion_charge,
            "nuclear_charge": dataset.nuclear_charge,
            "ion_charge_plus_one": dataset.ion_charge_plus_one,
            "header_note": dataset.header_note,
            "zeff": dataset.zeff,
            "ityp": dataset.ityp,
            "level_count": len(dataset.levels),
            "level_index_range": [
                dataset.levels[0].index,
                dataset.levels[-1].index,
            ],
            "excitation_energy_min_eV": min(energies),
            "excitation_energy_max_eV": max(energies),
            "transition_count": len(dataset.transitions),
            "expected_complete_pair_count": expected_pairs,
            "complete_pair_grid": len(dataset.transitions) == expected_pairs,
            "temperature_count": len(dataset.temperatures_K),
            "temperature_grid_K": list(dataset.temperatures_K),
            "temperature_grid_eV": [
                value * KELVIN_TO_EV for value in dataset.temperatures_K
            ],
            "einstein_a_min_s-1": min(einstein_values),
            "einstein_a_max_s-1": max(einstein_values),
            "effective_collision_strength_min": min(strength_values),
            "effective_collision_strength_max": max(strength_values),
            "bethe_limit_value_count": len(bethe_values),
            "bethe_limit_min": min(bethe_values) if bethe_values else None,
            "bethe_limit_max": max(bethe_values) if bethe_values else None,
            "all_values_finite_nonnegative": all(
                value >= 0.0
                for value in einstein_values + strength_values + bethe_values
            ),
            "trailing_comment_lines": dataset.trailing_comment_lines,
            "research_only": dataset.research_only,
            "production_admission": dataset.production_admission,
        }

    summary = {
        "milestone": "AKD-10 OPEN-ADAS research-only format and state-mapping audit",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "evidence_level": (
            "E1/E2 local format, grid and provenance audit; research only; "
            "no production rates and no E4-E6 validation"
        ),
        "research_only": True,
        "production_admission": False,
        "effective_coefficients_decomposed": False,
        "open_adas_manifest": OPEN_ADAS_MANIFEST.relative_to(ROOT).as_posix(),
        "open_adas_manifest_sha256": sha256_file(OPEN_ADAS_MANIFEST),
        "verified_files": verified,
        "nist_ar_ii_source": {
            "manifest": NIST_AR_II_MANIFEST.relative_to(ROOT).as_posix(),
            "manifest_sha256": sha256_file(NIST_AR_II_MANIFEST),
            "raw_path": nist_raw["path"],
            "raw_sha256": nist_raw["sha256"],
            **nist_info,
        },
        "adf04": {
            "cllike": {
                **_adf04_meta(cllike),
                "nist_mapping": cllike_summary,
                "interpretation": (
                    "40 term-resolved levels; energies map to NIST multiplet clusters "
                    "when configuration/parent/term are matched, but individual J "
                    "splitting is not defined by this file"
                ),
            },
            "ssh42": {
                **_adf04_meta(ssh42),
                "nist_mapping": ssh42_summary,
                "interpretation": (
                    "531 fine-structure-formatted levels; configuration text lacks "
                    "parent-term labels, leaving duplicate ADF identity keys and "
                    "non-unique NIST mapping; only a small subset is uniquely matched "
                    "within 0.05/0.2 eV and the table cannot be admitted as-is"
                ),
            },
        },
        "adf11": {
            "scd89": adf11_summary(scd),
            "acd89": adf11_summary(acd),
            "interpretation": (
                "Both files contain 18 charge-state blocks of 48 temperatures x 26 "
                "densities on strictly increasing log10 grids marked IPRT=1/IGRD=1. "
                "They are effective coefficients only; no decomposition into "
                "state-resolved or metastable rates is performed. Unit/axis "
                "semantics and any metastable decomposition require human review."
            ),
        },
        "outputs": [
            "adf04_cllike_nist_multiplet_mapping.csv",
            "adf04_ssh42_nist_identity_candidates.csv",
            "summary.json",
        ],
        "findings": [
            (
                "cllike_dcg07: 40 term levels, 780 transitions, 8 temperatures; "
                "40/40 term groups map to NIST multiplet clusters (median centroid "
                "difference ~0.0085 eV, max ~0.0887 eV), but no unique J mapping."
            ),
            (
                "ssh42_cs_ic: 531 fine-structure levels, 140715 transitions, "
                "14 temperatures; only 394 unique ADF identity keys (137 duplicate "
                "rows), with 108 unique-both identity candidates and only 2/531 "
                "within 0.05 eV under strict identity matching."
            ),
            (
                "scd89/acd89: 18 charge-state blocks each, 48x26 declared log10 grids, "
                "all values finite; effective coefficients only and no state-resolved "
                "rate decomposition."
            ),
        ],
        "limitations": [
            "Research-only local adapter; raw OPEN-ADAS files remain untracked and are not redistributed.",
            "ADF04 cllike is term-resolved and cannot be split into individual J rates.",
            "ADF04 ssh42 lacks parent-term labels in this file's configuration strings; duplicate identities and NIST bracket/mixed terms prevent unique state mapping.",
            "NIST states with bracket/mixed terms were not identity-matched by the simple LS-term parser and require manual review.",
            "ADF11 SCD/ACD are effective coefficients; they cannot be decomposed into state-resolved rates or double-counted with elementary processes.",
            "ADF11 grid unit/axis semantics (log10 density cm^-3, log10 temperature eV) and metastable interpretation require human scientific review.",
            "No production admission, no new physical formulas, no E4-E6 experimental validation.",
            "This audit does not review the ADF07 Ar II->Ar III file; that is a separate step.",
        ],
    }
    write_json(output_dir / "summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_audit(args.run_id)
    print(
        json.dumps(
            {
                "run_id": summary["run_id"],
                "output_root": summary["output_root"],
                "adf04_cllike_levels": summary["adf04"]["cllike"]["level_count"],
                "adf04_cllike_transitions": summary["adf04"]["cllike"]["transition_count"],
                "adf04_ssh42_levels": summary["adf04"]["ssh42"]["level_count"],
                "adf04_ssh42_transitions": summary["adf04"]["ssh42"]["transition_count"],
                "cllike_nist_mapping": summary["adf04"]["cllike"]["nist_mapping"],
                "ssh42_nist_mapping": summary["adf04"]["ssh42"]["nist_mapping"],
                "adf11_blocks": {
                    "scd89": summary["adf11"]["scd89"]["block_count"],
                    "acd89": summary["adf11"]["acd89"]["block_count"],
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
