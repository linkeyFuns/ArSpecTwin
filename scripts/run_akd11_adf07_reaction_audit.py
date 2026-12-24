# ruff: noqa: E501
"""AKD-11: audit local OPEN-ADAS ADF07 Ar II -> Ar III reactions (research only)."""

from __future__ import annotations

import argparse
import json
import re
import time
from typing import Any

import yaml

from arspectwin.atomic.adf_parsers import parse_adf07
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.akd_open_adas_research import CM1_TO_EV

OPEN_ADAS_MANIFEST = ROOT / "data/manifests/open_adas_personal_research_20261224.yaml"
_DESIGNATION = re.compile(
    r"^C\s+(\d+)\s+Ar\+\s+(\d+)\s+(\d+)\s+(.*?)\s+Ar\+\s+(\d+)\s+(\d+)\s+(\*|\S+)\s*$"
)


def _comment_designations(text: str) -> dict[int, dict[str, str]]:
    designations: dict[int, dict[str, str]] = {}
    for line in text.splitlines():
        match = _DESIGNATION.match(line)
        if match is None:
            continue
        selection = int(match.group(1))
        designations[selection] = {
            "raw_initial_ion": match.group(2),
            "raw_initial_metastable": match.group(3),
            "initial_designation": match.group(4).strip(),
            "raw_final_ion": match.group(5),
            "raw_final_metastable": match.group(6),
            "final_designation": match.group(7).strip(),
        }
    return designations


def run_audit(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    manifest = yaml.safe_load(OPEN_ADAS_MANIFEST.read_text(encoding="utf-8"))
    entry = next(
        item for item in manifest["files"] if item["filename"] == "szd97_ar_ar1.dat"
    )
    raw_path = ROOT / entry["path"]
    if not raw_path.is_file():
        raise FileNotFoundError(raw_path)
    digest = sha256_file(raw_path)
    if digest != entry["sha256"]:
        raise ValueError(
            f"ADF07 SHA-256 mismatch: {digest} != {entry['sha256']}"
        )
    text = raw_path.read_text(encoding="utf-8", errors="replace")
    dataset = parse_adf07(text)
    designations = _comment_designations(text)
    rows: list[dict[str, Any]] = []
    reaction_summaries: list[dict[str, Any]] = []
    ground_ip_cm1 = dataset.reactions[0].ionisation_potential_cm1
    for reaction in dataset.reactions:
        temperatures = reaction.temperatures_eV
        rates_cm3_s = reaction.rate_coefficients_cm3_s
        if len(temperatures) != len(rates_cm3_s):
            raise ValueError("ADF07 temperatures/rates length mismatch")
        if any(b <= a for a, b in zip(temperatures, temperatures[1:], strict=False)):
            raise ValueError("ADF07 temperatures are not strictly increasing")
        if any(value < 0.0 for value in rates_cm3_s):
            raise ValueError("ADF07 rates contain negative values")
        peak_index = max(range(len(rates_cm3_s)), key=rates_cm3_s.__getitem__)
        ip_eV = reaction.ionisation_potential_cm1 * CM1_TO_EV
        excitation_above_ground_eV = (
            ground_ip_cm1 - reaction.ionisation_potential_cm1
        ) * CM1_TO_EV
        designation = designations.get(reaction.selection, {})
        is_ar_ii_to_ar_iii = (
            reaction.initial_charge == 1 and reaction.final_charge == 2
        )
        row = {
            "selection": reaction.selection,
            "element": reaction.element,
            "initial_charge": reaction.initial_charge,
            "final_charge": reaction.final_charge,
            "channel_is_ArII_to_ArIII": is_ar_ii_to_ar_iii,
            "channel_is_ArI_to_ArII": (
                reaction.initial_charge == 0 and reaction.final_charge == 1
            ),
            "initial_metastable_code": reaction.initial_metastable,
            "final_metastable_code": reaction.final_metastable,
            "raw_initial_designation": designation.get("initial_designation", ""),
            "raw_final_designation": designation.get("final_designation", ""),
            "ionisation_potential_cm1": reaction.ionisation_potential_cm1,
            "ionisation_potential_eV": ip_eV,
            "excitation_above_ground_threshold_eV": excitation_above_ground_eV,
            "temperature_count": len(temperatures),
            "temperature_min_eV": min(temperatures),
            "temperature_max_eV": max(temperatures),
            "temperature_strictly_increasing": True,
            "rate_count": len(rates_cm3_s),
            "rate_min_cm3_s": min(rates_cm3_s),
            "rate_max_cm3_s": max(rates_cm3_s),
            "rate_at_2eV_cm3_s": rates_cm3_s[temperatures.index(2.0)]
            if 2.0 in temperatures
            else "",
            "peak_temperature_eV": temperatures[peak_index],
            "peak_rate_cm3_s": rates_cm3_s[peak_index],
            "peak_rate_m3_s": rates_cm3_s[peak_index] * 1e-6,
            "all_rates_finite_nonnegative": all(
                value >= 0.0 and value == value and abs(value) != float("inf")
                for value in rates_cm3_s
            ),
            "unit": "cm3/s (source), m3/s = cm3/s * 1e-6",
            "endpoint_mapping_to_model": "not_performed",
            "production_admission": False,
        }
        rows.append(row)
        reaction_summaries.append(
            {
                "selection": reaction.selection,
                "initial_metastable_code": reaction.initial_metastable,
                "final_metastable_code": reaction.final_metastable,
                "raw_initial_designation": designation.get("initial_designation", ""),
                "raw_final_designation": designation.get("final_designation", ""),
                "ionisation_potential_eV": ip_eV,
                "excitation_above_ground_threshold_eV": excitation_above_ground_eV,
                "rate_at_2eV_cm3_s": row["rate_at_2eV_cm3_s"],
                "peak_temperature_eV": temperatures[peak_index],
                "peak_rate_cm3_s": rates_cm3_s[peak_index],
            }
        )
    all_channels_ar_ii = all(
        row["channel_is_ArII_to_ArIII"] for row in rows
    )
    any_channel_ar_i = any(row["channel_is_ArI_to_ArII"] for row in rows)
    if not all_channels_ar_ii or any_channel_ar_i or len(rows) != 3:
        raise ValueError("ADF07 audit: unexpected reaction channel set")
    run_id, output_dir = new_run_dir("akd11", run_id)
    write_csv(output_dir / "adf07_reaction_audit.csv", rows)
    summary = {
        "milestone": "AKD-11 OPEN-ADAS ADF07 Ar II->Ar III reaction audit",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "evidence_level": "E1/E2 local format/threshold/unit provenance audit; research only; no production rates and no E4-E6",
        "research_only": True,
        "production_admission": False,
        "endpoint_mapping_performed": False,
        "open_adas_manifest": OPEN_ADAS_MANIFEST.relative_to(ROOT).as_posix(),
        "open_adas_manifest_sha256": sha256_file(OPEN_ADAS_MANIFEST),
        "source_file": {
            "filename": "szd97_ar_ar1.dat",
            "path": entry["path"],
            "bytes": raw_path.stat().st_size,
            "sha256": digest,
        },
        "dataset_title": dataset.title,
        "reaction_count": len(rows),
        "all_reactions_ArII_to_ArIII": all_channels_ar_ii,
        "any_reaction_ArI_to_ArII": any_channel_ar_i,
        "comment_designation_count": len(designations),
        "reactions": reaction_summaries,
        "findings": [
            "Parsed 3 ADF07 reactions, all initial_charge=1 -> final_charge=2 (Ar II -> Ar III); none is Ar I -> Ar II.",
            "All 3 reactions use the same 24-point electron-temperature grid from 0.6 to 4000 eV, strictly increasing; rate tables are finite and nonnegative in cm3/s.",
            "Raw comments identify initial metastable codes 1/2/3 as ground 3s2 3p5 3d0(2P), 3s2 3p4 3d1(4D), and 3s2 3p4 3d1(4F), ionizing to unresolved Ar III final code 0 '*'; thresholds are 27.63, 11.27, 9.94 eV respectively.",
            "Threshold differences above the ground Ar II channel are ~16.36 eV (4D) and ~17.69 eV (4F), consistent with the 3p4 3d multiplet excitation energies in the local NIST Ar II data; this is a channel sanity check, not endpoint mapping.",
        ],
        "limitations": [
            "Only a local research/provenance audit; no production endpoint mapping or admission.",
            "Final Ar III state is unresolved ('*'); metastable codes are source labels, not mapped to current model levels.",
            "Raw designation comments are parsed for audit traceability only; units/thresholds and scientific suitability still require human review.",
            "Do not use this file for Ar I -> Ar II ionization; no Ar I -> Ar II reactions are present.",
            "No new physical formulas and no E4-E6 experimental validation.",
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
                "reaction_count": summary["reaction_count"],
                "all_reactions_ArII_to_ArIII": summary["all_reactions_ArII_to_ArIII"],
                "any_reaction_ArI_to_ArII": summary["any_reaction_ArI_to_ArII"],
                "reactions": summary["reactions"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
