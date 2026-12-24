# ruff: noqa: E501
"""AKD-17: research target-state identity, duplicate handling and radiative identity audit.

Builds a research-only target state set for Ar I / Ar II / Ar III from local
NIST structures and ADF04 fine-structure excitation files. It records mapping
evidence and ambiguities; it does not approve mappings, admit production data
or fabricate transition strengths.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

from arspectwin.simulate.ar_coupled_theory import HC_NM_EV, _level_definitions
from scripts.akd_common import ROOT, new_run_dir, sha256_file, write_csv, write_json
from scripts.akd_open_adas_research import (
    load_nist_ar_ii_states,
    map_ssh42_levels_to_nist,
    parse_adf04_research,
)

MANIFESTS = {
    "ArI": ROOT / "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml",
    "ArII": ROOT / "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml",
    "ArIII": ROOT / "data/manifests/ar_iii_nist_asd_5.12_full_vacuum_20261224.yaml",
}
OPEN_ADAS_MANIFEST = ROOT / "data/manifests/open_adas_personal_research_20261224.yaml"
TRACKED_INDEX = ROOT / "docs/AKD_17_TARGET_STATE_MAPPING.json"


def _load_yaml(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"not a mapping: {path}")
    return payload


def _verify_file(path: Path, expected_sha256: str | None = None) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(path)
    digest = sha256_file(path)
    if expected_sha256 is not None and digest != expected_sha256:
        raise ValueError(f"SHA-256 mismatch for {path}: {digest} != {expected_sha256}")
    return {"path": path.relative_to(ROOT).as_posix(), "bytes": path.stat().st_size, "sha256": digest}


def _key(state: dict[str, Any]) -> tuple[str, str, str, float]:
    return (str(state["conf"]), str(state["term"]), str(state["j_text"]), round(float(state["energy_eV"]), 6))


def _state_from_nist_match(states: list[dict[str, Any]], row: dict[str, Any]) -> dict[str, Any]:
    matches = [
        state
        for state in states
        if state["conf"] == row["best_nist_conf"]
        and state["term"] == row["best_nist_term"]
        and state["j_text"] == row["best_nist_j"]
        and abs(state["energy_eV"] - float(row["best_nist_energy_eV"])) < 1e-6
    ]
    if len(matches) != 1:
        raise ValueError(f"expected one NIST state for mapping row, found {len(matches)}: {row}")
    return matches[0]


def _load_species() -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    states: dict[str, list[dict[str, Any]]] = {}
    source_meta: dict[str, Any] = {}
    for species, manifest_path in MANIFESTS.items():
        manifest = _load_yaml(manifest_path)
        raw = manifest["raw_artifact"]
        raw_path = ROOT / raw["path"]
        _verify_file(raw_path, str(raw["sha256"]))
        loaded, info = load_nist_ar_ii_states(raw_path)
        states[species] = loaded
        source_meta[species] = {
            "manifest": manifest_path.relative_to(ROOT).as_posix(),
            "manifest_sha256": sha256_file(manifest_path),
            "raw_path": raw["path"],
            "raw_sha256": raw["sha256"],
            **info,
        }
    return states, source_meta


def _target_rows(
    species: str,
    selected: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    rows = []
    for index, item in enumerate(selected, start=1):
        state = item["state"]
        rows.append(
            {
                "species": species,
                "target_state_id": f"{species}:T{index:02d}",
                "nist_conf": state["conf"],
                "nist_term": state["term"],
                "nist_j": state["j_text"],
                "nist_energy_eV": state["energy_eV"],
                "source_kind": item["source_kind"],
                "source_level_index": item["source_level_index"],
                "source_level_label": item.get("source_level_label", ""),
                "source_level_energy_eV": item["source_level_energy_eV"],
                "abs_energy_diff_eV": abs(float(item["source_level_energy_eV"]) - float(state["energy_eV"])),
                "mapping_basis": item["mapping_basis"],
                "identity_status": "research_candidate_pending_human_review",
                "production_admission": False,
            }
        )
    return rows


def _nist_transition_rows(
    species: str,
    raw_tsv: Path,
    key_to_target: dict[tuple[str, str, str, float], str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    components: list[dict[str, Any]] = []
    with raw_tsv.open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            lower_key = (
                row.get("conf_i", "").strip(),
                row.get("term_i", "").strip(),
                row.get("J_i", "").strip(),
                round(float(row.get("Ei(eV)") or "nan"), 6),
            )
            upper_key = (
                row.get("conf_k", "").strip(),
                row.get("term_k", "").strip(),
                row.get("J_k", "").strip(),
                round(float(row.get("Ek(eV)") or "nan"), 6),
            )
            if lower_key not in key_to_target or upper_key not in key_to_target:
                continue
            wavelength_text = row.get("obs_wl_vac(nm)", "").strip() or row.get("ritz_wl_vac(nm)", "").strip()
            if not wavelength_text:
                continue
            components.append(
                {
                    "species": species,
                    "upper_state_id": key_to_target[upper_key],
                    "lower_state_id": key_to_target[lower_key],
                    "observed_or_ritz_wavelength_vacuum_nm": float(wavelength_text),
                    "einstein_a_s": float(row["Aki(s^-1)"]) if row.get("Aki(s^-1)", "").strip() else "",
                    "intens": row.get("intens", "").strip(),
                    "line_ref": row.get("line_ref", "").strip(),
                    "nist_upper_conf": upper_key[0],
                    "nist_upper_term": upper_key[1],
                    "nist_upper_j": upper_key[2],
                    "nist_lower_conf": lower_key[0],
                    "nist_lower_term": lower_key[1],
                    "nist_lower_j": lower_key[2],
                }
            )
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in components:
        grouped[(row["upper_state_id"], row["lower_state_id"])].append(row)
    output: list[dict[str, Any]] = []
    pair_summary = {"unique_pair": 0, "multi_component_pair": 0, "component_rows": len(components)}
    for (upper_id, lower_id), group in sorted(grouped.items()):
        group.sort(key=lambda r: (r["observed_or_ritz_wavelength_vacuum_nm"], r["einstein_a_s"]))
        status = "unique_pair" if len(group) == 1 else "multi_component_pair"
        pair_summary["unique_pair" if status == "unique_pair" else "multi_component_pair"] += 1
        for component_index, row in enumerate(group, start=1):
            output.append(
                {
                    "species": species,
                    "canonical_transition_id": f"{upper_id}->{lower_id}",
                    "component_index": component_index,
                    "component_count": len(group),
                    "pair_component_status": status,
                    **row,
                    "identity_status": "research_candidate_pending_human_review",
                    "production_admission": False,
                }
            )
    return output, pair_summary


def _adf04_selected_transitions(
    species: str,
    dataset: Any,
    adf_to_target: dict[int, str],
    target_energy: dict[str, float],
    adf_level_energy: dict[int, float],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for transition in dataset.transitions:
        if transition.upper_index not in adf_to_target or transition.lower_index not in adf_to_target:
            continue
        upper_id = adf_to_target[transition.upper_index]
        lower_id = adf_to_target[transition.lower_index]
        pair = (upper_id, lower_id)
        if pair in seen_pairs:
            raise ValueError(f"duplicate selected ADF04 target transition: {pair}")
        seen_pairs.add(pair)
        adf_gap = adf_level_energy[transition.upper_index] - adf_level_energy[transition.lower_index]
        nist_gap = target_energy[upper_id] - target_energy[lower_id]
        rows.append(
            {
                "species": species,
                "canonical_transition_id": f"{upper_id}->{lower_id}",
                "adf_upper_index": transition.upper_index,
                "adf_lower_index": transition.lower_index,
                "adf_energy_gap_eV": adf_gap,
                "nist_energy_gap_eV": nist_gap,
                "adf_wavelength_vacuum_nm": HC_NM_EV / adf_gap if adf_gap > 0 else "",
                "nist_wavelength_vacuum_nm": HC_NM_EV / nist_gap if nist_gap > 0 else "",
                "einstein_a_s": transition.einstein_a_s,
                "effective_collision_strength_count": len(transition.effective_collision_strengths),
                "identity_status": "research_candidate_pending_human_review",
                "production_admission": False,
            }
        )
    return rows, {
        "selected_target_transition_pairs": len(rows),
        "expected_complete_pairs_if_all_present": len(adf_to_target) * (len(adf_to_target) - 1) // 2,
        "duplicate_target_transition_pairs": 0,
    }


def run_audit(run_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    nist_states, nist_meta = _load_species()
    open_manifest = _load_yaml(OPEN_ADAS_MANIFEST)
    open_files = {str(item["filename"]): item for item in open_manifest["files"]}

    # Ar I: existing 15-state research model levels matching unique NIST states by exact energy.
    ar_i_selected: list[dict[str, Any]] = []
    for level_id, species_id, energy, _degeneracy, _configuration, display in _level_definitions():
        if species_id != "ArI":
            continue
        matches = [
            state for state in nist_states["ArI"] if abs(state["energy_eV"] - energy) <= 1e-4
        ]
        if len(matches) != 1:
            raise ValueError(f"Ar I model level {level_id} has {len(matches)} NIST energy matches")
        ar_i_selected.append(
            {
                "state": matches[0],
                "source_kind": "existing_15state_model_level",
                "source_level_index": level_id,
                "source_level_label": display,
                "source_level_energy_eV": energy,
                "mapping_basis": "unique_nist_state_within_1e-4_eV_exact_energy_identity_candidate",
            }
        )
    if len(ar_i_selected) != 15:
        raise ValueError(f"expected 15 Ar I target states, found {len(ar_i_selected)}")

    # Ar II: unique_both candidates below 21 eV from ADF04 ssh42 ar1 vs NIST.
    adf04_ar1_path = ROOT / open_files["ssh42_cs_ic_ar1.dat"]["path"]
    _verify_file(adf04_ar1_path, str(open_files["ssh42_cs_ic_ar1.dat"]["sha256"]))
    adf04_ar1 = parse_adf04_research(
        adf04_ar1_path.read_text(encoding="utf-8", errors="replace"),
        filename=adf04_ar1_path.name,
        source_sha256=sha256_file(adf04_ar1_path),
    )
    ar2_rows, ar2_mapping_summary = map_ssh42_levels_to_nist(adf04_ar1, nist_states["ArII"])
    ar_ii_candidates = [
        row
        for row in ar2_rows
        if row["match_class"] == "unique_both" and float(row["best_nist_energy_eV"]) < 21.0
    ]
    ar_ii_candidates.sort(
        key=lambda row: (
            float(row["best_nist_energy_eV"]),
            str(row["best_nist_conf"]),
            str(row["best_nist_term"]),
            str(row["best_nist_j"]),
        )
    )
    ar_ii_selected: list[dict[str, Any]] = []
    for row in ar_ii_candidates:
        state = _state_from_nist_match(nist_states["ArII"], row)
        ar_ii_selected.append(
            {
                "state": state,
                "source_kind": "adf04_ssh42_ar1_level",
                "source_level_index": int(row["level_index"]),
                "source_level_label": str(row["raw_state"]),
                "source_level_energy_eV": float(row["excitation_energy_eV"]),
                "mapping_basis": "strict_configuration_term_parity_J_unique_both_below_21eV",
            }
        )
    if len(ar_ii_selected) != 33:
        raise ValueError(f"expected 33 Ar II target candidates, found {len(ar_ii_selected)}")

    # Ar III: ground configuration 5 states from ADF04 ssh42 ar2 vs NIST.
    adf04_ar2_path = ROOT / open_files["ssh42_cs_ic_ar2.dat"]["path"]
    _verify_file(adf04_ar2_path, str(open_files["ssh42_cs_ic_ar2.dat"]["sha256"]))
    adf04_ar2 = parse_adf04_research(
        adf04_ar2_path.read_text(encoding="utf-8", errors="replace"),
        filename=adf04_ar2_path.name,
        source_sha256=sha256_file(adf04_ar2_path),
    )
    ar3_rows, ar3_mapping_summary = map_ssh42_levels_to_nist(adf04_ar2, nist_states["ArIII"])
    ar_iii_candidates = [
        row
        for row in ar3_rows
        if row["match_class"] == "unique_both"
        and str(row["best_nist_conf"]).startswith("3s2.3p4")
        and float(row["best_nist_energy_eV"]) < 5.0
    ]
    ar_iii_candidates.sort(
        key=lambda row: (
            float(row["best_nist_energy_eV"]),
            str(row["best_nist_term"]),
            str(row["best_nist_j"]),
        )
    )
    ar_iii_selected: list[dict[str, Any]] = []
    for row in ar_iii_candidates:
        state = _state_from_nist_match(nist_states["ArIII"], row)
        ar_iii_selected.append(
            {
                "state": state,
                "source_kind": "adf04_ssh42_ar2_level",
                "source_level_index": int(row["level_index"]),
                "source_level_label": str(row["raw_state"]),
                "source_level_energy_eV": float(row["excitation_energy_eV"]),
                "mapping_basis": "strict_configuration_term_parity_J_unique_both_ground_configuration",
            }
        )
    if len(ar_iii_selected) != 5:
        raise ValueError(f"expected 5 Ar III target candidates, found {len(ar_iii_selected)}")

    selected_by_species = {
        "ArI": ar_i_selected,
        "ArII": ar_ii_selected,
        "ArIII": ar_iii_selected,
    }
    target_rows: list[dict[str, Any]] = []
    target_key_map: dict[str, dict[tuple[str, str, str, float], str]] = {}
    target_energy_map: dict[str, dict[str, float]] = {}
    for species, selected in selected_by_species.items():
        rows = _target_rows(species, selected)
        target_rows.extend(rows)
        target_key_map[species] = {
            _key(item["state"]): rows[index]["target_state_id"]
            for index, item in enumerate(selected)
        }
        target_energy_map[species] = {
            rows[index]["target_state_id"]: float(item["state"]["energy_eV"])
            for index, item in enumerate(selected)
        }

    transition_rows: list[dict[str, Any]] = []
    transition_summaries: dict[str, Any] = {}
    for species in ("ArI", "ArII", "ArIII"):
        manifest = MANIFESTS[species]
        raw_path = ROOT / _load_yaml(manifest)["raw_artifact"]["path"]
        rows, pair_summary = _nist_transition_rows(
            species,
            raw_path,
            target_key_map[species],
        )
        transition_rows.extend(rows)
        transition_summaries[species] = pair_summary

    # ADF04 selected excitation transitions for Ar II and Ar III target states.
    adf04_transition_rows: list[dict[str, Any]] = []
    adf04_transition_summaries: dict[str, Any] = {}
    for species, dataset, selected in (
        ("ArII", adf04_ar1, ar_ii_selected),
        ("ArIII", adf04_ar2, ar_iii_selected),
    ):
        adf_to_target = {
            int(item["source_level_index"]): target_rows[
                next(
                    index
                    for index, row in enumerate(target_rows)
                    if row["species"] == species
                    and row["source_level_index"] == item["source_level_index"]
                    and row["source_kind"] == item["source_kind"]
                )
            ]["target_state_id"]
            for item in selected
        }
        adf_level_energy = {level.index: level.excitation_energy_eV for level in dataset.levels}
        rows, summary = _adf04_selected_transitions(
            species,
            dataset,
            adf_to_target,
            target_energy_map[species],
            adf_level_energy,
        )
        adf04_transition_rows.extend(rows)
        adf04_transition_summaries[species] = summary

    run_id, output_dir = new_run_dir("akd17", run_id)
    target_csv = output_dir / "akd17_target_states.csv"
    nist_trans_csv = output_dir / "akd17_nist_selected_transition_identities.csv"
    adf_trans_csv = output_dir / "akd17_adf04_selected_excitation_transition_candidates.csv"
    write_csv(target_csv, target_rows)
    if transition_rows:
        write_csv(nist_trans_csv, transition_rows)
    if adf04_transition_rows:
        write_csv(adf_trans_csv, adf04_transition_rows)

    summary = {
        "milestone": "AKD-17 research target-state identity, duplicate and radiative-transition audit",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "elapsed_s": time.perf_counter() - started,
        "evidence_level": "E2 local structure/identity audit; research candidates only; pending human review; no production admission",
        "research_only": True,
        "production_admission": False,
        "selection_criteria": {
            "ArI": "all 15 existing Ar I model levels matched to a unique local NIST Ar I state within 1e-4 eV",
            "ArII": "all strict identity unique_both ADF04 ssh42 ar1 <-> NIST Ar II candidates below 21 eV",
            "ArIII": "strict identity unique_both ADF04 ssh42 ar2 <-> NIST Ar III ground-configuration candidates below 5 eV",
        },
        "nist_sources": nist_meta,
        "target_state_counts": {species: len(selected) for species, selected in selected_by_species.items()},
        "target_state_count": len(target_rows),
        "mapping_summaries": {
            "ArII": ar2_mapping_summary,
            "ArIII": ar3_mapping_summary,
        },
        "nist_radiative_transition_summaries": transition_summaries,
        "adf04_selected_transition_summaries": adf04_transition_summaries,
        "outputs": {
            "target_states": {"path": target_csv.relative_to(ROOT).as_posix(), "rows": len(target_rows), "sha256": sha256_file(target_csv)},
            "nist_selected_transition_identities": {
                "path": nist_trans_csv.relative_to(ROOT).as_posix(),
                "rows": len(transition_rows),
                "sha256": sha256_file(nist_trans_csv) if transition_rows else None,
            },
            "adf04_selected_excitation_transition_candidates": {
                "path": adf_trans_csv.relative_to(ROOT).as_posix(),
                "rows": len(adf04_transition_rows),
                "sha256": sha256_file(adf_trans_csv) if adf04_transition_rows else None,
            },
        },
        "limitations": [
            "All mappings are research candidates pending human scientific review; no nearest-energy automatic approval is asserted.",
            "Ar I uses jK-term NIST notation; identity is based on exact energy equality and raw NIST state fields.",
            "Ar II/Ar III target sets cover only unique_both candidates below the stated energy cutoffs; remaining levels are intentionally not auto-assigned.",
            "NIST transition pairs may contain multiple multipole/component entries; all components are retained and flagged.",
            "OPEN-ADAS/ADF04 derived numerical tables remain local-only and untracked; no production admission or E4-E6 validation.",
        ],
    }
    write_json(output_dir / "summary.json", summary)
    tracked = {
        "schema_version": "akd-17-target-state-mapping/1.0.0",
        "generated_date": "2026-12-24",
        "run_id": run_id,
        "run_root": output_dir.relative_to(ROOT).as_posix(),
        "summary_sha256": sha256_file(output_dir / "summary.json"),
        "target_state_count": len(target_rows),
        "target_state_counts": summary["target_state_counts"],
        "selection_criteria": summary["selection_criteria"],
        "mapping_summaries": summary["mapping_summaries"],
        "nist_radiative_transition_summaries": transition_summaries,
        "adf04_selected_transition_summaries": adf04_transition_summaries,
        "outputs": summary["outputs"],
        "production_admission": False,
        "identity_status": "research_candidate_pending_human_review",
        "limitations": summary["limitations"],
    }
    write_json(TRACKED_INDEX, tracked)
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
                "target_state_counts": summary["target_state_counts"],
                "mapping_summaries": summary["mapping_summaries"],
                "nist_radiative_transition_summaries": summary["nist_radiative_transition_summaries"],
                "adf04_selected_transition_summaries": summary["adf04_selected_transition_summaries"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
