"""R4.8 WP5: verify the local research candidate through existing API/archive paths.

Reuses ``run_cr_research_spectrum`` (shared by CLI/REST/workbench) with the
explicit local R4.7 candidate dataset, attempts the existing CR research archive
service to record the registry-admission boundary, and does not add any new
frontend architecture.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from arspectwin.atomic.data_hub.registry import sha256_file
from arspectwin.atomic.kinetic_data import AtomicKineticDataset
from arspectwin.simulate.cr_model_registry import get_model_entry, load_registry
from arspectwin.simulate.cr_research import (
    CRForwardOptions,
    CRResearchRequest,
    LoadedCRResearchModel,
    run_cr_research_spectrum,
)
from backend.cr_research_archive import CrResearchArchiveService

MODEL_ID = "crv13_mcelroy45_r47_kinetics_local_candidate"
PARENT_ID = "crv13_mcelroy45_r44_top25_internal_extension_control"
CONDITIONS = (
    {"label": "fixed_Te1_ne1e16", "mode": "fixed_ne", "te_eV": 1.0,
     "ne_m3": 1.0e16, "total_ar_m3": 1.0e18},
    {"label": "quasineutral_Te1", "mode": "quasineutral", "te_eV": 1.0,
     "ne_m3": None, "total_ar_m3": 1.0e18},
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-dataset", type=Path, required=True)
    parser.add_argument("--model-id", default=MODEL_ID)
    parser.add_argument("--parent-model-id", default=PARENT_ID)
    parser.add_argument("--archive-root", type=Path, default=Path("outputs/r4-8/archive"))
    parser.add_argument(
        "--out", type=Path, default=Path("outputs/r4-8/candidate-workflow.json"),
    )
    args = parser.parse_args()
    dataset = AtomicKineticDataset.model_validate_json(
        args.candidate_dataset.read_text(encoding="utf-8")
    )
    entry = dict(get_model_entry(load_registry(), args.parent_model_id))
    entry.update({
        "model_id": args.model_id,
        "dataset_sha256": sha256_file(args.candidate_dataset),
        "research_only": True,
        "production_admission": False,
    })
    loaded = LoadedCRResearchModel(
        entry=entry, dataset=dataset,
        resolution_mode="explicit_local_candidate", load_s=0.0,
    )
    results = []
    for condition in CONDITIONS:
        request = CRResearchRequest.model_validate({
            "model_id": args.model_id,
            "mode": condition["mode"],
            "te_eV": condition["te_eV"],
            "ne_m3": condition["ne_m3"],
            "total_ar_m3": condition["total_ar_m3"],
            "min_nm": 300.0,
            "max_nm": 900.0,
            "forward": CRForwardOptions.model_validate({
                "policy": "thin_gaussian_v1", "observe": False,
            }),
        })
        result = run_cr_research_spectrum(request, loaded=loaded)
        results.append({
            "label": condition["label"],
            "result_model_id": result.model_id,
            "applicability_status": result.applicability_status,
            "line_count": result.line_count,
            "observation_identity": result.observation_identity,
            "fractions": {k: float(v) for k, v in result.fractions.items()},
        })
        print(
            f"API {condition['label']} lines={result.line_count} "
            f"status={result.applicability_status}", flush=True,
        )
    archive_status: dict[str, Any]
    try:
        service = CrResearchArchiveService(args.archive_root)
        request = CRResearchRequest.model_validate({
            "model_id": args.model_id,
            "mode": "fixed_ne",
            "te_eV": 1.0,
            "ne_m3": 1.0e16,
            "total_ar_m3": 1.0e18,
            "min_nm": 300.0,
            "max_nm": 900.0,
            "forward": CRForwardOptions.model_validate({
                "policy": "thin_gaussian_v1", "observe": False,
            }),
        })
        result = run_cr_research_spectrum(request, loaded=loaded)
        summary = service.save(result)
        archive_status = {
            "status": "archived",
            "run_id": summary.run_id,
            "research_only": summary.research_only,
        }
    except ValueError as error:
        if "unknown CR research model id" not in str(error):
            raise
        archive_status = {
            "status": "blocked_by_existing_registry_gate",
            "error_type": type(error).__name__,
            "error": str(error),
            "note": (
                "Existing archive save validates model ids against the frozen registry; "
                "the research candidate is intentionally unregistered and not admitted."
            ),
        }
    payload = {
        "schema_version": "r4.8-candidate-workflow/1",
        "scope": (
            "Existing Python research API path with explicit local candidate; no new "
            "frontend architecture added."
        ),
        "research_only": True,
        "production_admission": False,
        "dataset_sha256": sha256_file(args.candidate_dataset),
        "shared_entry_point": "arspectwin.simulate.cr_research.run_cr_research_spectrum",
        "conditions": results,
        "archive_attempt": archive_status,
        "cli_rest_workbench_note": (
            "CLI cr-research, REST research endpoint and workbench call the same entry "
            "point; none can select an unregistered candidate without registry admission "
            "or explicit local loading."
        ),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, allow_nan=False)
    print(json.dumps({"conditions": results, "archive": archive_status}, indent=2))


if __name__ == "__main__":
    main()
