"""Audit AKD-82 radiative provenance and assemble the R4.9.4 research candidate."""

from __future__ import annotations

import argparse
import csv
import io
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.fac_backend import parse_fac_transition_table
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.io import read_verified_bytes
from arspectwin.atomic.kinetic_data import AtomicKineticDataset, KineticProcess
from arspectwin.schemas import AtomicLevel, SourceRecord, Transition
from scripts.r46_convergence_reassessment import write_exclusive_payload
from scripts.r47_ce_excitation_calibration import FAC_INDEX_TO_LOW_STATE, fac_high_state_id
from scripts.r492_cross_charge_and_l017 import EXPECTED_R492_SHA256
from scripts.r492_keyline_puech_audit import PUECH_SOURCE_ID, R47_LOW_SOURCE_ID

RUN_ROOT = Path("outputs/akd01-akd07/runs")
AKD82_ROOT = RUN_ROOT / "akd82-b247032590ef"
RAW_TR = RUN_ROOT / "akd82_fac_network/fast/net.tr.txt"
RAW_TR_SHA = "6ed96c6440869ac8dc8c557a9e804c3e8fe56f8898b063045ff6f10649db9eb5"
AKD82_SHA = "1e3ffbd49946d95317533cdda439470d7bfca278ccb0942a8f0a1f84b964f946"
PROVENANCE_SHA = "1c99d6b74194457406a537b37a1ccfcdcc153a3b0437fd1f0a9af81e2b9d41c8"
STEPWISE_SHA = "de3b8cfe759ed529f0270e7bdacfec163562c66176dc2d0bb6faae6413c325a4"
MODEL_ID = "crv13_mcelroy45_r494_integrated_research_candidate"
FAC_SOURCE_ID = "fac-akd82-network-tr-verified"
FAC_PREFIX = "fac82_rad:"


def fac_state_id(index: int) -> str:
    return FAC_INDEX_TO_LOW_STATE.get(index, fac_high_state_id(index))


def index_raw_fac_transitions(
    raw_rows: Sequence[Mapping[str, Any]],
    *,
    expected_count: int | None = 4219,
) -> dict[str, dict[str, Any]]:
    raw_by_id: dict[str, dict[str, Any]] = {}
    for row in raw_rows:
        upper_id = fac_state_id(int(row["upper_index"]))
        lower_id = fac_state_id(int(row["lower_index"]))
        tid = f"{FAC_PREFIX}{upper_id}->{lower_id}"
        if tid in raw_by_id:
            raise ValueError(f"duplicate AKD-82 FAC transition id: {tid}")
        raw_by_id[tid] = dict(row)
    if expected_count is not None and len(raw_by_id) != expected_count:
        raise ValueError("unexpected AKD-82 raw transition roster")
    return raw_by_id


def collect_donor_processes(
    calibrated_processes: Sequence[KineticProcess],
    *,
    source_ids: set[str],
    expected_counts: Mapping[str, int],
) -> dict[str, KineticProcess]:
    selected: dict[str, KineticProcess] = {}
    for process in calibrated_processes:
        if process.source_id not in source_ids:
            continue
        if process.process_id in selected:
            raise ValueError(f"duplicate donor process id: {process.process_id}")
        selected[process.process_id] = process
    if Counter(process.source_id for process in selected.values()) != dict(expected_counts):
        raise ValueError("unexpected Puech or low-to-AKD82 process roster")
    return selected


def audit_and_relabel_transitions(
    base_transitions: Sequence[Transition],
    levels_by_id: Mapping[str, AtomicLevel],
    raw_by_id: Mapping[str, Mapping[str, Any]],
    historical_rows: Mapping[str, Mapping[str, Any]],
    provenance: Mapping[str, Mapping[str, Any]],
) -> tuple[tuple[Transition, ...], list[dict[str, Any]], dict[str, Any]]:
    transitions: list[Transition] = []
    audit_rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for transition in base_transitions:
        tid = transition.transition_id
        if tid in seen_ids:
            raise ValueError(f"duplicate transition id in parent dataset: {tid}")
        seen_ids.add(tid)
        if not tid.startswith(FAC_PREFIX):
            transitions.append(transition)
            continue
        if tid not in raw_by_id or tid not in historical_rows or tid not in provenance:
            raise ValueError(f"missing AKD-82 audit record for {tid}")
        row, old, origin = raw_by_id[tid], historical_rows[tid], provenance[tid]
        upper, lower = transition.upper_level_id, transition.lower_level_id
        fac_pair = (fac_state_id(int(row["upper_index"])), fac_state_id(int(row["lower_index"])))
        if (
            (upper, lower) != (old["upper_level_id"], old["lower_level_id"])
            or (upper, lower) != fac_pair
            or transition.einstein_a_s != row["a_s"]
            or transition.einstein_a_s != old["einstein_a_s"]
            or transition.source_id != "nist-radiative"
            or origin["process_group"] != "ArI_radiative_FAC82_high_rydberg"
            or levels_by_id[upper].degeneracy != row["upper_two_j"] + 1
            or levels_by_id[lower].degeneracy != row["lower_two_j"] + 1
        ):
            raise ValueError(f"AKD-82 source mismatch for {tid}")
        candidate_energy_gap_eV = (
            float(levels_by_id[upper].energy_eV) - float(levels_by_id[lower].energy_eV)
        )
        fac_energy_gap_eV = float(row["energy_eV"])
        gap_delta_eV = candidate_energy_gap_eV - fac_energy_gap_eV
        candidate_wavelength_nm = float(transition.wavelength_nm)
        transitions.append(transition.model_copy(update={"source_id": FAC_SOURCE_ID}))
        audit_rows.append({
            "transition_id": tid,
            "prior_source": transition.source_id,
            **dict(row),
            "candidate_energy_gap_eV": candidate_energy_gap_eV,
            "fac_energy_gap_eV": fac_energy_gap_eV,
            "gap_delta_eV": gap_delta_eV,
            "candidate_wavelength_nm": candidate_wavelength_nm,
        })
    if {str(row["transition_id"]) for row in audit_rows} != set(raw_by_id):
        raise ValueError("incomplete candidate coverage of AKD-82 radiative transitions")
    abs_deltas = [abs(float(item["gap_delta_eV"])) for item in audit_rows]
    gap_summary: dict[str, Any] = {
        "count": len(audit_rows),
        "max_abs_gap_delta_eV": max(abs_deltas, default=0.0),
        "count_abs_delta_gt_0p01_eV": sum(delta > 0.01 for delta in abs_deltas),
        "count_abs_delta_gt_0p1_eV": sum(delta > 0.1 for delta in abs_deltas),
        "count_abs_delta_gt_1p0_eV": sum(delta > 1.0 for delta in abs_deltas),
    }
    return tuple(transitions), audit_rows, gap_summary


def merge_calibrated_processes(
    base_processes: Sequence[KineticProcess],
    selected_by_id: Mapping[str, KineticProcess],
) -> tuple[KineticProcess, ...]:
    remaining = dict(selected_by_id)
    seen_ids: set[str] = set()
    combined_processes: list[KineticProcess] = []
    for process in base_processes:
        if process.process_id in seen_ids:
            raise ValueError(f"duplicate process id in parent dataset: {process.process_id}")
        seen_ids.add(process.process_id)
        donor = remaining.pop(process.process_id, None)
        if donor is not None:
            if process.source_id.startswith(("r492-", "r493-")) or process.model_dump(
                exclude={"source_id", "values"}
            ) != donor.model_dump(exclude={"source_id", "values"}):
                raise ValueError(f"conflicting or incompatible rate update: {process.process_id}")
            process = donor
        combined_processes.append(process)
    if remaining:
        raise ValueError("calibrated processes are missing in the stepwise parent")
    return tuple(combined_processes)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("outputs/r4-9-4/integrated"))
    args = parser.parse_args()
    out = args.out
    if sha256_file(RAW_TR) != RAW_TR_SHA:
        raise ValueError("AKD-82 FAC transition table SHA-256 mismatch")
    raw_rows = parse_fac_transition_table(RAW_TR)
    raw_by_id = index_raw_fac_transitions(raw_rows, expected_count=4219)
    historical = json.loads(read_verified_bytes(
        AKD82_ROOT / "akd82_extended_network_dataset.json", AKD82_SHA,
    )[0])
    historical_rows = {row["transition_id"]: row for row in historical["snapshot"]["transitions"]}
    csv_data = read_verified_bytes(
        AKD82_ROOT / "akd82_process_provenance.csv", PROVENANCE_SHA,
    )[0].decode("utf-8-sig")
    provenance = {row["process_id"]: row for row in csv.DictReader(io.StringIO(csv_data))}

    puech_path = Path(
        "outputs/r4-9-2/candidate/crv13_mcelroy45_r492_physics_candidate/dataset.json"
    )
    calibrated = AtomicKineticDataset.model_validate_json(
        read_verified_bytes(puech_path, EXPECTED_R492_SHA256)[0]
    )
    source_ids = {PUECH_SOURCE_ID, R47_LOW_SOURCE_ID}
    selected = collect_donor_processes(
        calibrated.processes,
        source_ids=source_ids,
        expected_counts={PUECH_SOURCE_ID: 34, R47_LOW_SOURCE_ID: 2408},
    )
    added_sources = tuple(s for s in calibrated.snapshot.sources if s.source_id in source_ids)
    calibrated_levels = calibrated.snapshot.levels
    del calibrated

    base_path = Path("outputs/r4-9-3/variants/r493_rydberg_4s4p_calibrated/dataset.json")
    base = AtomicKineticDataset.model_validate_json(read_verified_bytes(base_path, STEPWISE_SHA)[0])
    if base.snapshot.levels != calibrated_levels:
        raise ValueError("candidate energy levels differ across parents")
    levels = {level.level_id: level for level in base.snapshot.levels}
    transitions, audit_rows, gap_summary = audit_and_relabel_transitions(
        base.snapshot.transitions, levels, raw_by_id, historical_rows, provenance,
    )
    combined_processes = merge_calibrated_processes(base.processes, selected)

    fac_source = SourceRecord(
        source_id=FAC_SOURCE_ID,
        source_version="Historical AKD-82 FAC PrintTR table",
        access_date=date(2027, 1, 1),
        source_hash=f"sha256:{RAW_TR_SHA}",
        license_status="unknown",
    )
    snapshot = base.snapshot.model_copy(update={
        "snapshot_id": MODEL_ID,
        "sources": (*base.snapshot.sources, *added_sources, fac_source),
        "transitions": transitions,
    })
    candidate = base.model_copy(update={
        "snapshot": snapshot, "processes": combined_processes,
    })
    out.mkdir(parents=True, exist_ok=True)
    audit_path, candidate_path = out / "radiative-audit.json", out / "dataset.json"
    write_exclusive_payload(audit_path, json.dumps(audit_rows, indent=2, allow_nan=False) + "\n")
    write_exclusive_payload(candidate_path, candidate.model_dump_json() + "\n")
    manifest = {
        "model_id": MODEL_ID,
        "dataset_sha256": sha256_file(candidate_path),
        "radiative_audit_sha256": sha256_file(audit_path),
        "input_sha256": {
            "stepwise_candidate": STEPWISE_SHA, "puech_candidate": EXPECTED_R492_SHA256,
            "fac_tr": RAW_TR_SHA, "akd82_original": AKD82_SHA, "akd82_provenance": PROVENANCE_SHA,
        },
        "radiative_provenance_verified": len(audit_rows),
        "radiative_values_replaced": 0,
        "radiative_gap_audit_summary": gap_summary,
        "rate_replacements": {PUECH_SOURCE_ID: 34, R47_LOW_SOURCE_ID: 2408},
        "research_only": True,
        "production_admission": False,
    }
    write_exclusive_payload(out / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
