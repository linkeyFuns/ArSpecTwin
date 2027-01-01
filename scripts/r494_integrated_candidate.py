"""Audit AKD-82 radiative provenance and assemble the R4.9.4 research candidate."""

from __future__ import annotations

import argparse
import csv
import io
import json
from collections import Counter
from datetime import date
from pathlib import Path

from arspectwin.atomic.data_hub.fac_backend import parse_fac_transition_table
from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.io import read_verified_bytes
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.schemas import SourceRecord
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("outputs/r4-9-4/integrated"))
    args = parser.parse_args()
    out = args.out
    if sha256_file(RAW_TR) != RAW_TR_SHA:
        raise ValueError("AKD-82 FAC transition table SHA-256 mismatch")
    raw_rows = parse_fac_transition_table(RAW_TR)
    raw_by_id = {
        f"{FAC_PREFIX}{fac_state_id(row['upper_index'])}->{fac_state_id(row['lower_index'])}": row
        for row in raw_rows
    }
    if len(raw_rows) != len(raw_by_id) or len(raw_by_id) != 4219:
        raise ValueError("unexpected AKD-82 raw transition roster")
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
    selected = {p.process_id: p for p in calibrated.processes if p.source_id in source_ids}
    if Counter(p.source_id for p in selected.values()) != {
        PUECH_SOURCE_ID: 34, R47_LOW_SOURCE_ID: 2408,
    }:
        raise ValueError("unexpected Puech or low-to-AKD82 process roster")
    added_sources = tuple(s for s in calibrated.snapshot.sources if s.source_id in source_ids)
    calibrated_levels = calibrated.snapshot.levels
    del calibrated

    base_path = Path("outputs/r4-9-3/variants/r493_rydberg_4s4p_calibrated/dataset.json")
    base = AtomicKineticDataset.model_validate_json(read_verified_bytes(base_path, STEPWISE_SHA)[0])
    if base.snapshot.levels != calibrated_levels:
        raise ValueError("candidate energy levels differ across parents")
    levels = {level.level_id: level for level in base.snapshot.levels}
    transitions = []
    audit_rows = []
    for transition in base.snapshot.transitions:
        tid = transition.transition_id
        if not tid.startswith(FAC_PREFIX):
            transitions.append(transition)
            continue
        row, old, origin = raw_by_id[tid], historical_rows[tid], provenance[tid]
        upper, lower = transition.upper_level_id, transition.lower_level_id
        fac_pair = (fac_state_id(row["upper_index"]), fac_state_id(row["lower_index"]))
        if (
            (upper, lower) != (old["upper_level_id"], old["lower_level_id"])
            or (upper, lower) != fac_pair
            or transition.einstein_a_s != row["a_s"]
            or transition.einstein_a_s != old["einstein_a_s"]
            or transition.source_id != "nist-radiative"
            or origin["process_group"] != "ArI_radiative_FAC82_high_rydberg"
            or levels[upper].degeneracy != row["upper_two_j"] + 1
            or levels[lower].degeneracy != row["lower_two_j"] + 1
        ):
            raise ValueError(f"AKD-82 source mismatch for {tid}")
        transitions.append(transition.model_copy(update={"source_id": FAC_SOURCE_ID}))
        audit_rows.append({"transition_id": tid, "prior_source": transition.source_id, **row})
    if {row["transition_id"] for row in audit_rows} != set(raw_by_id) or len(audit_rows) != 4219:
        raise ValueError("incomplete candidate coverage of AKD-82 radiative transitions")

    combined_processes = []
    for process in base.processes:
        donor = selected.pop(process.process_id, None)
        if donor is not None:
            if process.source_id.startswith(("r492-", "r493-")) or process.model_dump(
                exclude={"source_id", "values"}
            ) != donor.model_dump(exclude={"source_id", "values"}):
                raise ValueError(f"conflicting or incompatible rate update: {process.process_id}")
            process = donor
        combined_processes.append(process)
    if selected:
        raise ValueError("calibrated processes are missing in the stepwise parent")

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
        "transitions": tuple(transitions),
    })
    candidate = base.model_copy(update={
        "snapshot": snapshot, "processes": tuple(combined_processes),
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
        "rate_replacements": {PUECH_SOURCE_ID: 34, R47_LOW_SOURCE_ID: 2408},
        "research_only": True,
        "production_admission": False,
    }
    write_exclusive_payload(out / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
