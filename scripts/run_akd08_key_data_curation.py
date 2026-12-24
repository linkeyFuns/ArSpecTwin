# ruff: noqa: E501
"""AKD-08: curate key traceable atomic data (Ar I/II/III diagnostic lines, Ar III states, gap priorities).

Research-only curation of locally retained public data plus Ar I/Ar II model outputs.
No production code, gates or frozen contracts are modified; restricted raw data remain local.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from arspectwin.atomic.nist import inspect_nist_asd_tsv
from arspectwin.simulate.ar_coupled_theory import build_atm01_dataset
from arspectwin.spectra.photon_energy import vacuum_to_air_wavelength
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json, write_yaml

ARIII_RAW = ROOT / "data/raw/nist_asd_ArIII_vacuum_20261224.tsv"
ARIII_MANIFEST = ROOT / "data/manifests/ar_iii_nist_asd_5.12_full_vacuum_20261224.yaml"
ARII_MANIFEST = ROOT / "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml"
LATEST_AUDIT_RUN = "akd0103-f6a7b8c9d0e1"
LATEST_VALIDATION_RUN = "akd0407-b8c9d0e1f2a3"
LATEST_WAVELENGTH_RUN = "akd06-53a5772210c1"


def _air_nm(vacuum_nm: float) -> float | None:
    if vacuum_nm < 185.0 or vacuum_nm > 1700.0:
        return None
    return float(vacuum_to_air_wavelength(np.asarray([vacuum_nm * 1e-9]))[0] * 1e9)


def _parity(configuration: str | None) -> str:
    if not configuration:
        return "unknown"
    text = configuration.replace(" ", "")
    odd = 0
    index = 0
    while index < len(text):
        if text[index] in "spdf":
            orbital = text[index]
            index += 1
            digits = ""
            while index < len(text) and text[index].isdigit():
                digits += text[index]
                index += 1
            count = int(digits) if digits else 1
            if orbital in {"p", "f"} and count % 2:
                odd += 1
        else:
            index += 1
    return "odd" if odd % 2 else "even"


def _parse_ar_iii_rows() -> list[dict[str, str]]:
    with ARIII_RAW.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    return rows


def _ar_iii_manifest(raw_sha: str, rows: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "manifest_id": "ar-iii-nist-asd-5.12-full-vacuum-20261224",
        "review_status": "machine_parsed_pending_human_review",
        "source": {
            "name": "NIST Atomic Spectra Database",
            "database_version": "5.12",
            "species": "Ar III",
            "access_date": "2026-12-24",
            "url": "https://physics.nist.gov/cgi-bin/ASD/lines1.pl?spectra=Ar+III&output_type=0&low_w=&upp_w=&unit=1&de=0&format=3&line_out=0&en_unit=1&output=0&bibrefs=1&show_obs_wl=1&show_calc_wl=1&unc_out=1&order_out=0&show_av=3&A_out=0&intens_out=on&conf_out=on&term_out=on&enrg_out=on&J_out=on&g_out=on&allowed_out=1&forbid_out=1&submit=Retrieve+Data",
            "holdings_url": "https://physics.nist.gov/cgi-bin/ASD/lines_hold.pl?el=Ar",
            "rights_status": "review_required_before_redistribution_or_commercial_use",
        },
        "raw_artifact": {
            "path": ARIII_RAW.relative_to(ROOT).as_posix(),
            "sha256": raw_sha,
            "tracked_in_release": False,
        },
        "query_scope": {
            "wavelength_medium": "vacuum",
            "wavelength_unit": "nm",
            "wavelength_range_nm": None,
            "energy_unit": "eV",
            "line_selection": "all_listed_lines",
        },
        "counts": {
            "source_rows": len(rows),
            "rows_with_transition_probability": sum(1 for row in rows if (row.get("Aki(s^-1)") or "").strip()),
            "complete_transitions_manual_parse": sum(1 for row in rows if (row.get("Aki(s^-1)") or "").strip() and (row.get("obs_wl_vac(nm)") or row.get("ritz_wl_vac(nm)"))),
        },
        "limitations": [
            "Local raw file is retained only under data/raw and is not tracked in release.",
            "Existing strict AtomicSnapshot parser rejected duplicate NIST Ar III transition IDs; manual row parser used for curation only, not production admission.",
            "Strict parser requires complete A-values; manual curation retains 300-950 nm rows with or without A and marks duplicate wavelength/level groups.",
            "Ar III kinetic collision/recombination data are still absent; this manifest covers atomic structure/lines only.",
        ],
    }


def _curate_ar_iii(rows: list[dict[str, str]], raw_sha: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    line_rows = []
    state_map: dict[tuple[str, str, str, float], dict[str, Any]] = {}
    for index, row in enumerate(rows):
        wavelength_text = (row.get("obs_wl_vac(nm)") or row.get("ritz_wl_vac(nm)") or "").strip()
        if not wavelength_text:
            continue
        wavelength_vac = float(wavelength_text)
        if not 300.0 <= wavelength_vac <= 950.0:
            continue
        a_text = (row.get("Aki(s^-1)") or "").strip()
        try:
            einstein_a = float(a_text) if a_text else 0.0
        except ValueError:
            einstein_a = 0.0
        ei, ek = float(row["Ei(eV)"]), float(row["Ek(eV)"])
        air = _air_nm(wavelength_vac)
        line_rows.append({
            "source": "NIST ASD 5.12 Ar III local vacuum export",
            "raw_sha256": raw_sha,
            "source_row": index + 1,
            "wavelength_vacuum_nm": wavelength_vac,
            "wavelength_standard_air_nm": air,
            "einstein_a_s": einstein_a if einstein_a > 0 else None,
            "relative_intensity": row.get("intens"),
            "lower_configuration": row.get("conf_i"),
            "lower_term": row.get("term_i"),
            "lower_j": row.get("J_i"),
            "lower_g": int(float(row["g_i"])) if row.get("g_i") else None,
            "lower_energy_eV": ei,
            "upper_configuration": row.get("conf_k"),
            "upper_term": row.get("term_k"),
            "upper_j": row.get("J_k"),
            "upper_g": int(float(row["g_k"])) if row.get("g_k") else None,
            "upper_energy_eV": ek,
            "transition_type": row.get("Type"),
            "line_reference": row.get("line_ref"),
            "duplicate_transition_group_size": 1,
            "duplicate_component_note": "",
            "review_status": "machine_parsed_pending_human_review; structure/lines only, no kinetics",
        })
        for side, _label in (("i", "lower"), ("k", "upper")):
            conf = row.get(f"conf_{side}")
            term = row.get(f"term_{side}")
            j = row.get(f"J_{side}")
            energy = float(row[f"E{side}(eV)"])
            deg = int(float(row[f"g_{side}"]))
            key = (str(conf), str(term), str(j), round(energy, 8))
            state_map.setdefault(key, {
                "species": "Ar III (Ar2+)",
                "configuration": conf, "term": term, "j": j,
                "parity": _parity(conf), "degeneracy": deg, "energy_eV": energy,
                "source": "NIST ASD 5.12 Ar III local vacuum export (manual row parse)",
                "raw_sha256": raw_sha,
                "review_status": "machine_parsed_pending_human_review; boundary structure only; no validated Ar III kinetics",
            })
    # Include all 3s2 3p4 ground-configuration states from either side using their actual NIST energies.
    for row in rows:
        for side, _label in (("i", "lower"), ("k", "upper")):
            conf, term, j = row[f"conf_{side}"], row[f"term_{side}"], row[f"J_{side}"]
            if conf != "3s2.3p4":
                continue
            energy = float(row[f"E{side}(eV)"])
            key = (str(conf), str(term), str(j), round(energy, 8))
            state_map.setdefault(key, {
                "species": "Ar III (Ar2+)", "configuration": conf, "term": term, "j": j,
                "parity": _parity(conf), "degeneracy": int(float(row[f"g_{side}"])),
                "energy_eV": energy,
                "source": "NIST ASD 5.12 Ar III local vacuum export (manual row parse)",
                "raw_sha256": raw_sha,
                "review_status": "machine_parsed_pending_human_review; boundary ground-configuration state only",
            })
    # Invariant: one energy per unique level identity; only Ar III ground 3P2 may be 0 eV.
    by_identity: dict[tuple[str, str, str], float] = {}
    for state in state_map.values():
        ident = (str(state["configuration"]), str(state["term"]), str(state["j"]))
        energy = float(state["energy_eV"])
        if ident in by_identity and abs(by_identity[ident] - energy) > 1e-6:
            raise ValueError(f"conflicting energies for Ar III state {ident}: {by_identity[ident]} vs {energy}")
        by_identity[ident] = energy
        if abs(energy) < 1e-9 and not (state["configuration"] == "3s2.3p4" and state["term"] == "3P" and state["j"] == "2"):
            raise ValueError(f"unexpected zero-energy excited Ar III state: {state}")
    group_counts: dict[tuple[Any, ...], int] = {}
    for row in line_rows:
        key = (round(row["wavelength_vacuum_nm"], 4), row["lower_configuration"], row["lower_term"], row["lower_j"], row["upper_configuration"], row["upper_term"], row["upper_j"])
        group_counts[key] = group_counts.get(key, 0) + 1
    for row in line_rows:
        key = (round(row["wavelength_vacuum_nm"], 4), row["lower_configuration"], row["lower_term"], row["lower_j"], row["upper_configuration"], row["upper_term"], row["upper_j"])
        row["duplicate_transition_group_size"] = group_counts[key]
        if group_counts[key] > 1:
            row["duplicate_component_note"] = "multiple NIST rows share wavelength/levels (e.g. M1/E2 components); retained separately"
    line_rows.sort(key=lambda item: (-(item["einstein_a_s"] or 0.0), item["wavelength_vacuum_nm"]))
    states = sorted(state_map.values(), key=lambda item: (item["energy_eV"], str(item["configuration"]), str(item["term"]), str(item["j"])))
    unique_transition_keys = len(group_counts)
    visible_with_a = [row for row in line_rows if row["einstein_a_s"] is not None]
    return line_rows, states, {
        "visible_lines_300_950_with_or_without_A": len(line_rows),
        "unique_transition_groups": unique_transition_keys,
        "duplicate_component_rows": len(line_rows) - unique_transition_keys,
        "visible_lines_with_A": len(visible_with_a),
        "unique_states_in_visible_or_ground": len(states),
        "shortest_wavelength_nm": min((row["wavelength_vacuum_nm"] for row in line_rows), default=None),
        "longest_wavelength_nm": max((row["wavelength_vacuum_nm"] for row in line_rows), default=None),
        "note": "Manual parse due duplicate-ID rejection of strict snapshot parser; all 3s2 3p4 ground-configuration states use actual NIST energies (ground 3P2=0 eV, other fine-structure/terms non-zero); kinetics still missing.",
    }


def _curate_ar_i() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    dataset = build_atm01_dataset()
    rows = []
    for transition in dataset.snapshot.transitions:
        if not transition.transition_id.startswith("ArI:") or "resonance_escape" in transition.transition_id:
            continue
        vac = float(transition.wavelength_nm)
        rows.append({
            "transition_id": transition.transition_id,
            "wavelength_vacuum_nm": vac,
            "wavelength_standard_air_nm": _air_nm(vac),
            "einstein_a_s": transition.einstein_a_s,
            "upper_level_id": transition.upper_level_id,
            "lower_level_id": transition.lower_level_id,
            "source_id": transition.source_id,
            "quality": "NIST ASD Ar I reference atomic parameter; machine parsed pending human review",
            "diagnostic_role": "Ar I visible/NIR target line in aligned 29-line set",
        })
    rows.sort(key=lambda row: row["wavelength_vacuum_nm"])
    return rows, {"count": len(rows), "wavelength_range_nm": [min(r["wavelength_vacuum_nm"] for r in rows), max(r["wavelength_vacuum_nm"] for r in rows)]}


def _curate_ar_ii() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    manifest = yaml.safe_load(ARII_MANIFEST.read_text(encoding="utf-8"))
    raw_path = ROOT / manifest["raw_artifact"]["path"]
    snapshot, _ = inspect_nist_asd_tsv(
        raw_path,
        access_date=date.fromisoformat(str(manifest["source"]["access_date"])),
        source_version=str(manifest["source"]["database_version"]),
        expected_sha256=str(manifest["raw_artifact"]["sha256"]),
        species=str(manifest["source"]["species"]),
    )
    if snapshot is None:
        raise ValueError("Ar II NIST snapshot parse failed")
    rows = []
    for transition in snapshot.transitions:
        vac = float(transition.wavelength_nm)
        if not 300.0 <= vac <= 950.0:
            continue
        rows.append({
            "transition_id": transition.transition_id,
            "wavelength_vacuum_nm": vac,
            "wavelength_standard_air_nm": _air_nm(vac),
            "einstein_a_s": transition.einstein_a_s,
            "upper_level_id": transition.upper_level_id,
            "lower_level_id": transition.lower_level_id,
            "source_id": transition.source_id,
            "raw_sha256": manifest["raw_artifact"]["sha256"],
            "quality": "NIST ASD Ar II reference; machine parsed pending human review; air/vacuum convention explicit",
            "diagnostic_role": "candidate Ar II UV/visible diagnostic line",
        })
    rows.sort(key=lambda row: (-row["einstein_a_s"], row["wavelength_vacuum_nm"]))
    selected = rows[:120]
    observed_range = [min(r["wavelength_vacuum_nm"] for r in selected), max(r["wavelength_vacuum_nm"] for r in selected)] if selected else None
    return selected, {"total_300_950_lines": len(rows), "curated_top_A_rows": min(120, len(rows)), "actual_curated_wavelength_range_nm": observed_range, "filter_window_nm": [300.0, 950.0]}


def _curate_gap_priorities(audit_dir: Path) -> list[dict[str, Any]]:
    gap_csv = audit_dir / "atomic_data_gap_matrix.csv"
    with gap_csv.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    priority_actions = {
        "ArII_electron_impact_excitation": ("P0", "obtain licensed fine-structure effective collision strengths / author tables; map unique NIST states"),
        "ArII_electron_impact_deexcitation": ("P0", "derive from reviewed excitation via detailed balance; keep reverse convention explicit"),
        "ArII_electron_impact_ionization": ("P0", "obtain ADF07/author state-resolved ionization data and map Ar II->Ar III boundary"),
        "electron_impact_ionization_ground": ("P0", "replace parameterized ground-state Ar I ionization with reviewed public cross sections/rates"),
        "electron_impact_stepwise_ionization": ("P0", "obtain reviewed excited-state/stepwise ionization cross sections and reverse TBR consistency"),
        "radiative_recombination": ("P0", "obtain state-resolved Ar II->Ar I radiative recombination rates/cross sections or reviewed Milne derivation"),
        "dielectronic_recombination": ("P0", "obtain Ar II->Ar I dielectronic recombination data or independent reviewed evaluation"),
        "three_body_recombination": ("P0", "validate Ar II->Ar I three-body recombination against detailed balance/statistical weights"),
        "electron_impact_ionization_ArII_ArIII": ("P0", "obtain Ar II->Ar III ionization cross sections/rates; validate charge-state boundary"),
        "photoionization": ("P1", "obtain Ar I ground photoionization data for radiation-transport extension"),
        "photoionization_excited": ("P1", "obtain excited-state Ar I photoionization or document no-access gap"),
        "photoionization_ArII_ArIII": ("P1", "obtain Ar II photoionization data for Ar III boundary"),
        "radiative_dielectronic_recombination_ArIII": ("P0", "obtain state-resolved Ar III RR/DR or independent FAC evaluation with detailed balance"),
        "three_body_recombination_ArIII": ("P0", "obtain/derive TBR with explicit statistical weights for high-density boundary"),
        "ArIII_excitation": ("P1", "obtain FAC/NIST/OPEN-ADAS Ar III excitation data for boundary spectrum"),
        "ArII_excitation_data_validated": ("P0", "replace synthetic Ar II excitation with reviewed public/author/FAC candidate and map lines"),
        "public_54_channel_ground": ("P1", "resolve LXCat local-use/licence review and human signoff for Puech ground channels"),
        "public_54_channel_stepwise": ("P0", "resolve NGFSRDW unreviewed status, threshold model and human review for 34 channels"),
        "public_54_channel_mixing": ("P0", "resolve NGFSRDW mixing unreviewed status and human review for 6 channels"),
    }
    priorities = []
    for row in rows:
        category = row["process_category"]
        if category in priority_actions:
            priority, action = priority_actions[category]
            priorities.append({
                "priority": priority, "process_category": category,
                "example_from": row["from_level_id"], "example_to": row["to_level_id"],
                "status": row["status"],
                "blocks_capability": row["blocks_capability"],
                "current_source": row["current_source"],
                "next_action": action,
                "target_sensitivity": row["sensitivity_target_lines_and_parameters"],
            })
    priority_order = {"P0": 0, "P1": 1}
    priorities.sort(key=lambda item: (priority_order.get(item["priority"], 9), item["process_category"]))
    # Deduplicate by category while keeping the first representative row.
    unique = {}
    for item in priorities:
        unique.setdefault((item["priority"], item["process_category"]), item)
    return list(unique.values())


def run_curation(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    run_id, output_dir = new_run_dir("akd08", run_id)
    raw_sha = sha256_file(ARIII_RAW)
    ariii_rows = _parse_ar_iii_rows()
    ariii_manifest = _ar_iii_manifest(raw_sha, ariii_rows)
    write_yaml(ARIII_MANIFEST, ariii_manifest)
    ariii_lines, ariii_states, ariii_summary = _curate_ar_iii(ariii_rows, raw_sha)
    ar_i_lines, ar_i_summary = _curate_ar_i()
    ar_ii_lines, ar_ii_summary = _curate_ar_ii()
    audit_dir = ROOT / "outputs/akd01-akd07/runs" / LATEST_AUDIT_RUN
    if not (audit_dir / "atomic_data_gap_matrix.csv").is_file():
        raise FileNotFoundError(f"missing audit gap matrix: {audit_dir}")
    priorities = _curate_gap_priorities(audit_dir)
    write_csv(output_dir / "akd_ar_iii_nist_key_lines.csv", ariii_lines)
    write_csv(output_dir / "akd_ar_iii_boundary_states.csv", ariii_states)
    write_csv(output_dir / "akd_ar_i_key_lines.csv", ar_i_lines)
    write_csv(output_dir / "akd_ar_ii_nist_key_lines.csv", ar_ii_lines)
    write_csv(output_dir / "akd_key_gap_priorities.csv", priorities)
    files = {
        "akd_ar_iii_nist_key_lines.csv": len(ariii_lines),
        "akd_ar_iii_boundary_states.csv": len(ariii_states),
        "akd_ar_i_key_lines.csv": len(ar_i_lines),
        "akd_ar_ii_nist_key_lines.csv": len(ar_ii_lines),
        "akd_key_gap_priorities.csv": len(priorities),
    }
    index_payload = {
        "schema_version": "akd-key-data-index/1.0.0",
        "curation_run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "generated_at": datetime.now(UTC).isoformat(),
        "evidence_level": "E2 curation/provenance of local public atomic structure and lines; E3 model references; no E4-E6",
        "sources": {
            "NIST_ArIII": {"raw_path": ARIII_RAW.relative_to(ROOT).as_posix(), "raw_sha256": raw_sha, "manifest": ARIII_MANIFEST.relative_to(ROOT).as_posix(), "manifest_sha256": sha256_file(ARIII_MANIFEST), "review_status": "machine_parsed_pending_human_review", "license_status": "review_required_before_redistribution_or_commercial_use"},
            "NIST_ArII": {
                "manifest": ARII_MANIFEST.relative_to(ROOT).as_posix(),
                "manifest_sha256": sha256_file(ARII_MANIFEST),
                "raw_path": yaml.safe_load(ARII_MANIFEST.read_text(encoding="utf-8"))["raw_artifact"]["path"],
                "raw_sha256": yaml.safe_load(ARII_MANIFEST.read_text(encoding="utf-8"))["raw_artifact"]["sha256"],
                "review_status": "machine_parsed_pending_human_review",
                "license_status": "review_required_before_redistribution_or_commercial_use",
            },
            "NIST_ArI_model": {
                "manifest": "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml",
                "manifest_sha256": sha256_file(ROOT / "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml"),
                "raw_path": yaml.safe_load((ROOT / "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml").read_text(encoding="utf-8"))["raw_artifact"]["path"],
                "raw_sha256": yaml.safe_load((ROOT / "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml").read_text(encoding="utf-8"))["raw_artifact"]["sha256"],
                "source_ids": sorted({row["source_id"] for row in ar_i_lines}),
                "review_status": "machine_parsed_pending_human_review",
                "license_status": "review_required_before_redistribution_or_commercial_use",
            },
        },
        "files": {name: {"rows": count, "path": (output_dir / name).relative_to(ROOT).as_posix(), "sha256": sha256_file(output_dir / name)} for name, count in files.items()},
        "summaries": {"ar_iii": ariii_summary, "ar_i": ar_i_summary, "ar_ii": ar_ii_summary, "gap_priority_count": len(priorities)},
        "related_runs": {"audit": LATEST_AUDIT_RUN, "validation": LATEST_VALIDATION_RUN, "wavelength_audit": LATEST_WAVELENGTH_RUN},
        "known_gaps": [
            "Ar III kinetic electron-impact excitation/ionization/recombination data absent; only NIST structure/lines curated.",
            "Strict AtomicSnapshot parser rejected duplicate Ar III transition IDs; manual parser used for curation, no production snapshot created.",
            "NIST/LXCat human review and licence confirmation pending; Ar II/Ar III energy mappings and air/vacuum labels explicit.",
            "No licensed experimental OES spectra; E4-E6 not performed.",
        ],
        "no_fabrication": True,
    }
    write_json(output_dir / "akd_key_data_index.json", index_payload)
    (ROOT / "docs/AKD_KEY_DATA_INDEX.json").write_text(json.dumps(index_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    summary = {
        "run_id": run_id, "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "ar_iii_rows": len(ariii_rows), "ar_iii_key_lines_300_950": len(ariii_lines),
        "ar_iii_states": len(ariii_states), "ar_i_lines": len(ar_i_lines),
        "ar_ii_key_lines": len(ar_ii_lines), "gap_priorities": len(priorities),
        "ar_iii_manifest": ARIII_MANIFEST.relative_to(ROOT).as_posix(),
        "ar_iii_raw_sha256": raw_sha,
        "key_data_index_tracked": "docs/AKD_KEY_DATA_INDEX.json",
    }
    write_json(output_dir / "summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    summary = run_curation(args.run_id)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
