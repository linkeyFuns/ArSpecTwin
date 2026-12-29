# ruff: noqa: E501
"""Build independent, versioned local R4.2 candidate CR datasets (Decision 2A).

Writes strictly under ``outputs/r4-2-candidates/`` with SHA-256 manifests and
D0->D1->D2 provenance. Does NOT modify any frozen model or registry entry.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

for _var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[_var] = "1"

from arspectwin.atomic.data_hub.registry import sha256_file  # noqa: E402
from arspectwin.atomic.mcelroy_product import (  # noqa: E402
    build_mcelroy250_internal_dataset,
    default_raw_path,
    load_parsed_source,
)
from arspectwin.simulate.cr_research import load_cr_research_model  # noqa: E402

ASSET_ROOT = Path("outputs/r4-1-restored")
OUT_ROOT = Path("outputs/r4-2-candidates")
FAC_T03 = Path("reports/r4-1/fac-t03.json")
FAC_UNIT = Path("reports/r4-2/fac-unit-verification.json")


def _write_candidate(cid: str, payload: bytes, manifest: dict[str, object]) -> None:
    target = OUT_ROOT / cid
    target.mkdir(parents=True, exist_ok=True)
    ds_path = target / "dataset.json"
    ds_path.write_bytes(payload)
    manifest_full = {
        **manifest,
        "candidate_id": cid,
        "dataset_path": str(ds_path.as_posix()),
        "dataset_sha256": sha256_file(ds_path),
        "dataset_bytes": len(payload),
        "registry_status": "local_candidate_pending_owner_approval",
        "production_admission": False,
    }
    (target / "manifest.json").write_text(
        json.dumps(manifest_full, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
    )


def main() -> None:
    t0 = time.perf_counter()
    OUT_ROOT.mkdir(parents=True, exist_ok=True)

    # 1. 250-state Ar II internal candidate with 7 zero-gap collisional_mixing pairs
    m10 = load_cr_research_model("crv13_m10_explicit_560", asset_root=ASSET_ROOT)
    parsed, raw_sha = load_parsed_source(default_raw_path())
    ds_250_zg, audit_250 = build_mcelroy250_internal_dataset(
        m10.dataset, parsed, raw_sha, include_zero_gap=True,
    )
    payload_250 = (ds_250_zg.model_dump_json() + "\n").encode("utf-8")
    _write_candidate(
        "crv13_mcelroy250_r42_zero_gap_candidate",
        payload_250,
        {
            "schema_version": "r4.2-candidate-manifest/1",
            "data_layer": "D2",
            "parent_model_id": "crv13_mcelroy250_internal_ar2",
            "raw_adf04_sha256": raw_sha,
            "change": "Added 7 equal-energy Ar II pairs (14 directed collisional_mixing processes).",
            "zero_gap_audit_count": len(audit_250["equal_energy_collision_audit"]),
            "level_count": len(ds_250_zg.snapshot.levels),
            "process_count": len(ds_250_zg.processes),
            "single_factor_evidence": "reports/r4-2/single-factor-equal-energy.json",
        },
    )

    # 2. 560-state candidate with C-source-verified T03 channels (pending mapping approval)
    m45 = load_cr_research_model("crv13_mcelroy45_explicit_560", asset_root=ASSET_ROOT)
    t03_data = json.loads(FAC_T03.read_text(encoding="utf-8"))
    t03_channels = {ch["target"]: ch for ch in t03_data.get("channels", [])}
    updates: dict[str, tuple[float, ...]] = {}
    for p in m45.dataset.processes:
        if p.from_level_id == "ArII:T03" and p.kind == "ionization" and p.to_level_id in t03_channels:
            ch = t03_channels[p.to_level_id]
            k_by_t = {float(row["temperature_eV"]): float(row["k_assuming_m3_s"]) for row in ch["temperatures"]}
            updates[p.process_id] = tuple(k_by_t.get(float(t), float(v)) for t, v in zip(p.grid_eV, p.values, strict=True))
        elif (
            p.to_level_id == "ArII:T03"
            and p.kind == "recombination"
            and p.recombination_mechanism == "three_body"
            and p.from_level_id in t03_channels
        ):
            ch = t03_channels[p.from_level_id]
            b_by_t = {float(row["temperature_eV"]): float(row["beta_assuming_m6_s"]) for row in ch["temperatures"]}
            updates[p.process_id] = tuple(b_by_t.get(float(t), float(v)) for t, v in zip(p.grid_eV, p.values, strict=True))

    new_procs = tuple(
        p.model_copy(update={"values": updates[p.process_id]}) if p.process_id in updates else p
        for p in m45.dataset.processes
    )
    ds_45_t03 = m45.dataset.model_copy(update={"processes": new_procs})
    payload_45 = (ds_45_t03.model_dump_json() + "\n").encode("utf-8")
    _write_candidate(
        "crv13_mcelroy45_r42_t03_candidate",
        payload_45,
        {
            "schema_version": "r4.2-candidate-manifest/1",
            "data_layer": "D2",
            "parent_model_id": "crv13_mcelroy45_explicit_560",
            "parent_dataset_sha256": m45.entry["dataset_sha256"],
            "change": "Substituted 3 Ar II:T03 -> Ar III ionization + 3 TBR channels using FAC 1.1.5 C-source-verified unit 1e-16 m^3/s.",
            "updated_process_ids": sorted(updates.keys()),
            "fac_unit_evidence": str(FAC_UNIT.as_posix()),
            "single_factor_evidence": "reports/r4-2/fac-gap-single-factor.json",
            "mapping_approval_required": True,
            "mapping_warning": "T03 energy-order offset ~0.44 eV requires independent review before admission.",
        },
    )
    print(f"Built 2 local R4.2 candidate datasets in {round(time.perf_counter() - t0, 2)} s")


if __name__ == "__main__":
    main()
