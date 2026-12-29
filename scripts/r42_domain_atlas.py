"""Build a local applicability atlas from checked archives and replay attestations.

Replay attestations describe historical executions. Missing or failed attestations
trigger a fresh calculation; corrupt archives always fail closed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any

for _var in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ.setdefault(_var, "2")

from arspectwin.atomic.data_hub.registry import sha256_file  # noqa: E402
from arspectwin.kinetics.atomic_dataset_solver import require_solution_acceptance  # noqa: E402
from arspectwin.simulate.cr_model_registry import ROOT, match_condition  # noqa: E402
from arspectwin.simulate.cr_research import (  # noqa: E402
    CRForwardOptions,
    CRResearchRequest,
    CRResearchResult,
    LoadedCRResearchModel,
    load_cr_research_model,
    run_cr_research_spectrum,
)
from arspectwin.simulate.external_verification import ExternalVerificationReport  # noqa: E402
from backend.cr_research_archive import _validate_bound_identity, compare_results  # noqa: E402

MODEL45 = "crv13_mcelroy45_explicit_560"
MISMATCH_FIELDS = (
    "identity_mismatches",
    "numerical_mismatches",
    "quality_mismatches",
    "provenance_mismatches",
)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def checked_archive(root: Path, row: dict[str, Any]) -> CRResearchResult:
    path = (root / row["result"]).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("archive path outside matrix root")
    raw = path.read_bytes()
    if digest(raw) != row["result_sha256"]:
        raise ValueError("archive SHA-256 mismatch")
    result = CRResearchResult.model_validate_json(raw)
    if (
        result.input != CRResearchRequest.model_validate(row["request"])
        or result.dataset_sha256 != row["dataset_sha256"]
        or result.condition_identity != row["condition_identity"]
        or result.observation_identity != row["observation_identity"]
        or result.model_id != result.input.model_id
    ):
        raise ValueError("archive/index identity mismatch")
    _validate_bound_identity(result, allow_legacy_read=True)
    if not all(math.isfinite(v) and v >= 0 for v in result.fractions.values()):
        raise ValueError("invalid archived fractions")
    if not math.isclose(sum(result.fractions.values()), 1.0, abs_tol=1e-8):
        raise ValueError("archived fractions do not sum to one")
    if (
        not math.isfinite(result.visible_line_radiance_W_m2_sr)
        or result.visible_line_radiance_W_m2_sr < 0
    ):
        raise ValueError("invalid archived radiance")
    return result


def replay_attested(record: dict[str, Any] | None, key: str, baseline_sha: str) -> bool:
    return bool(
        record
        and record.get("case") == key
        and record.get("baseline_sha256") == baseline_sha
        and record.get("verified") is True
        and "error" not in record
        and all(record.get(field) == [] for field in MISMATCH_FIELDS)
    )


def matched_external(
    result: CRResearchResult,
    reports: list[ExternalVerificationReport],
    source_hashes: set[str],
) -> list[str]:
    """Only exact model, condition and source-bound reports can be displayed."""
    return sorted(
        {
            report.category
            for report in reports
            if report.arspectwin_model_id == result.model_id
            and report.arspectwin_dataset_sha256.removeprefix("sha256:") == result.dataset_sha256
            and report.run_condition_identity == result.condition_identity
            and external_source_matches(report, source_hashes)
            and not report.validates_physical_data_truth
        }
    )


def external_source_matches(report: ExternalVerificationReport, source_hashes: set[str]) -> bool:
    reference = report.reference
    members = reference.asset_sha256_by_role
    if reference.kind == "ADF11" and not {"scd", "acd"} <= members.keys():
        return False
    required = {value.removeprefix("sha256:") for value in members.values()}
    if reference.dataset_sha256 is not None:
        required.add(reference.dataset_sha256.removeprefix("sha256:"))
    return bool(required and required <= source_hashes)


def source_sensitivity(result: CRResearchResult, entry: dict[str, Any]) -> dict[str, Any] | None:
    # The single-factor study used total Ar density 1e18 m^-3.
    if (
        result.input.temperature_policy not in (None, "frozen_default")
        or result.input.total_ar_m3 != 1e18
    ):
        return None
    req = result.input
    match = match_condition(
        entry, mode=req.mode, te_eV=req.te_eV, ne_m3=req.ne_m3, total_ar_m3=req.total_ar_m3
    )
    row = match.get("matched_row")
    if not row or result.model_id != MODEL45:
        return None
    evidence = json.loads((ROOT / entry["evidence_summary"]).read_bytes())
    binding = evidence.get("source_sensitivity_vs_M10_reference_only", {})
    if not binding.get("summary_path") or not binding.get("summary_sha256"):
        return None
    raw = (ROOT / binding["summary_path"]).read_bytes()
    if digest(raw) != binding["summary_sha256"]:
        raise ValueError("source sensitivity summary digest mismatch")
    comparison = json.loads(raw)
    if comparison["model"]["dataset_sha256"] != result.dataset_sha256:
        raise ValueError("source sensitivity model mismatch")
    candidates = [
        c
        for c in comparison["conditions"]
        if c["condition"] == row["condition"]
        and c["mode"] == req.mode
        and c["te_eV"] == req.te_eV
        and c.get("ne_m3") == req.ne_m3
    ]
    if len(candidates) != 1:
        return None
    c = candidates[0]
    return {
        "kind": "SOURCE_COMPARISON_ONLY",
        "reference_model": comparison["base_model"]["model_id"],
        "summary_sha256": binding["summary_sha256"],
        "all_criteria_met": c["all_criteria_met"],
        "visible_NIR_abs_relative_change": c["visible_NIR_abs_relative_change"],
    }


def domain_row(
    result: CRResearchResult,
    origin: str,
    external: list[ExternalVerificationReport],
    entry: dict[str, Any],
    source_hashes: set[str] | None = None,
) -> dict[str, Any]:
    req = result.input
    continuous = req.temperature_policy not in (None, "frozen_default")
    on_node = result.applicability_status.endswith("_ONNODE")
    if not continuous and result.model_id in (
        MODEL45,
        "crv13_mcelroy250_internal_ar2",
        "crv13_mcelroy45_r42_t03_candidate",
        "crv13_mcelroy250_r42_zero_gap_candidate",
    ):
        on_node = req.te_eV in tuple(1 + i * 0.25 for i in range(15))
        coverage = "FROZEN_NODE" if on_node else "OUTSIDE_FROZEN_NODES"
    elif continuous:
        coverage = "CONTINUOUS_ON_NODE" if on_node else "CONTINUOUS_OFFGRID"
    else:
        coverage = "MODEL_RATE_TABLE_POLICY"
    return {
        "model_id": result.model_id,
        "dataset_sha256": result.dataset_sha256,
        "condition_identity": result.condition_identity,
        "observation_identity": result.observation_identity,
        "input": req.model_dump(mode="json"),
        "execution_evidence": origin,
        "fractions": result.fractions,
        "visible_line_radiance_W_m2_sr": result.visible_line_radiance_W_m2_sr,
        "full_matrix_normalized_residual": result.full_matrix_normalized_residual,
        "domains": {
            "numerical": result.solver_acceptance,
            "data_coverage": coverage,
            "truncation_convergence": result.truncation_passed if not continuous else None,
            "source_sensitivity": source_sensitivity(result, entry),
            "external_comparison": matched_external(result, external, source_hashes or set()),
            "composite": result.applicability_status,
        },
    }


def build_atlas(
    matrix: Path,
    replay: Path | None,
    asset_root: Path,
    external: list[ExternalVerificationReport],
    source_hashes: set[str] | None = None,
) -> dict[str, Any]:
    index = json.loads((matrix / "batch-index.json").read_bytes())
    records: dict[str, dict[str, Any]] = {}
    if replay is not None:
        for line in replay.read_text(encoding="utf-8").splitlines():
            item = json.loads(line)
            if item["case"] in records:
                raise ValueError("duplicate replay case")
            records[item["case"]] = item
        if set(records) - set(index):
            raise ValueError("replay contains unknown cases")
    rows = []
    loaded: LoadedCRResearchModel | None = None
    for key, row in index.items():
        archived = checked_archive(matrix, row)
        if loaded is None or loaded.entry["model_id"] != archived.model_id:
            loaded = None
            loaded = load_cr_research_model(archived.model_id, asset_root=asset_root)
        if loaded.entry["dataset_sha256"] != archived.dataset_sha256:
            raise ValueError("registered model digest differs from archive")
        sources = {
            source.source_id: source.source_version for source in loaded.dataset.snapshot.sources
        }
        if (
            archived.source_versions != sources
            or archived.snapshot_id != loaded.dataset.snapshot.snapshot_id
        ):
            raise ValueError("registered source versions or snapshot differ from archive")
        if replay_attested(records.get(key), key, row["result_sha256"]):
            origin = "HISTORICAL_REPLAY_ATTESTATION"
            result = archived
        else:
            result = run_cr_research_spectrum(archived.input, loaded=loaded)
            check = compare_results(archived, result, replay_archive=True)
            if not check.verified or not check.provenance_matched:
                raise ValueError(f"current replay mismatch: {key}")
            origin = "CURRENT_RECOMPUTATION"
        rows.append(
            {
                "case": key,
                "baseline_sha256": row["result_sha256"],
                **domain_row(result, origin, external, loaded.entry, source_hashes),
            }
        )
    return {
        "schema_version": "r4.2-applicability-atlas/2",
        "replay_attestation_sha256": digest(replay.read_bytes()) if replay else None,
        "external_source_sha256": sorted(source_hashes or set()),
        "external_reports": [
            {
                "category": report.category,
                "model_id": report.arspectwin_model_id,
                "dataset_sha256": report.arspectwin_dataset_sha256,
                "condition_identity": report.run_condition_identity,
                "reference_name": report.reference.name,
                "reference_sha256": report.reference.dataset_sha256,
                "reference_asset_sha256_by_role": report.reference.asset_sha256_by_role,
            }
            for report in external
        ],
        "rows": rows,
    }


def run_scans(asset_root: Path) -> list[dict[str, Any]]:
    """Run the optional expanded temperature and density study on the verified model."""
    loaded = load_cr_research_model(MODEL45, asset_root=asset_root)
    conditions = [
        ("fixed_ne", te, ne, 1e18, "continuous_upsilon_logte_v1")
        for te in (1.1, 1.3, 1.7, 2.35, 3.25, 4.35)
        for ne in (1e16, 1e17, 1e18)
    ]
    conditions.extend(
        ("fixed_ne", 1.0, 1e18, total, "frozen_default") for total in (1e17, 1e18, 1e19, 1e20)
    )
    rows = []
    for mode, te, ne, total, policy in conditions:
        request = CRResearchRequest(
            model_id=MODEL45,
            mode=mode,
            te_eV=te,
            ne_m3=ne,
            total_ar_m3=total,
            min_nm=400.0,
            max_nm=850.0,
            temperature_policy=policy,
            forward=CRForwardOptions(),
        )
        result = run_cr_research_spectrum(request, loaded=loaded)
        require_solution_acceptance(result.solver_acceptance, mode=mode)
        rows.append(domain_row(result, "CURRENT_RECOMPUTATION", [], loaded.entry))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", type=Path, default=Path("reports/r4-1/matrix"))
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--asset-root", type=Path, default=Path("outputs/r4-1-restored"))
    parser.add_argument("--external-report", type=Path, action="append", default=[])
    parser.add_argument(
        "--external-source",
        type=Path,
        action="append",
        default=[],
        help="Local reference data file whose SHA-256 must match the report.",
    )
    parser.add_argument(
        "--scan", action="store_true", help="Also recompute the 18 temperature and 4 density cases."
    )
    parser.add_argument("--out", type=Path, default=Path("reports/r4-2/applicability-atlas.json"))
    args = parser.parse_args()
    external = []
    for path in args.external_report:
        raw = json.loads(path.read_bytes())
        reports = raw.get("external_verification_reports", [raw])
        external.extend(ExternalVerificationReport.model_validate(item) for item in reports)
    source_hashes = {sha256_file(path) for path in args.external_source}
    payload = build_atlas(args.matrix, args.replay, args.asset_root, external, source_hashes)
    if args.scan:
        payload["current_scan"] = run_scans(args.asset_root)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(f"Wrote {len(payload['rows'])} verified archive rows to {args.out}")


if __name__ == "__main__":
    main()
