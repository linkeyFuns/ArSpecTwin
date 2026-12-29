"""Run or resume a local batch using the registered CR research service."""

from __future__ import annotations

import argparse
import json
import time
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from arspectwin import __version__ as ARSPECTWIN_VERSION
from arspectwin.atomic_io import replace_with_retry
from arspectwin.simulate.cr_model_registry import get_model_entry, load_registry
from arspectwin.simulate.cr_research import (
    CRStandardCase,
    load_cr_research_model,
    run_cr_research_spectrum,
)

BATCH_IMPLEMENTATION_VERSION = f"r4.2-forward-batch/1:{ARSPECTWIN_VERSION}"


def write_atomic(path: Path, payload: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(payload)
    try:
        replace_with_retry(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def run_batch(
    cases: list[CRStandardCase], asset_root: Path, destination: Path,
) -> dict[str, dict[str, Any]]:
    if not cases or len({case.case_id for case in cases}) != len(cases):
        raise ValueError("batch requires nonempty, unique case IDs")
    destination.mkdir(parents=True, exist_ok=True)
    registry = load_registry()
    model = None  # Load one model at a time to cap peak memory.
    ledger: dict[str, dict[str, Any]] = {}
    for case in sorted(cases, key=lambda item: item.request.model_id):
        request = case.request
        try:
            dataset_sha = get_model_entry(registry, request.model_id)["dataset_sha256"]
        except KeyError as error:
            ledger[case.case_id] = {
                "status": "failed", "request": request.model_dump(mode="json"), "error": str(error),
            }
            continue
        identity = (
            f"{BATCH_IMPLEMENTATION_VERSION}\n{case.case_id}"
            f"\n{dataset_sha}\n{request.model_dump_json()}"
        )
        job_id = sha256(identity.encode()).hexdigest()
        result_path = destination / f"{job_id}.json"
        receipt_path = destination / f"{job_id}.receipt.json"
        if receipt_path.is_file():
            try:
                receipt = json.loads(receipt_path.read_bytes())
                if (
                    not isinstance(receipt, dict)
                    or receipt.get("job_id") != job_id
                    or receipt.get("implementation_version") != BATCH_IMPLEMENTATION_VERSION
                    or receipt.get("result") != result_path.name
                    or sha256(result_path.read_bytes()).hexdigest() != receipt.get("result_sha256")
                ):
                    raise ValueError(
                        "checkpoint identity, implementation version, or hash mismatch"
                    )
            except (OSError, ValueError) as error:
                ledger[case.case_id] = {"status": "failed", "error": str(error), "job_id": job_id}
            else:
                ledger[case.case_id] = {**receipt, "status": "reused"}
            continue
        try:
            if model is None or model.entry["model_id"] != request.model_id:
                model = None
                model = load_cr_research_model(request.model_id, asset_root=asset_root)
            result = run_cr_research_spectrum(request, loaded=model)
            payload = (result.model_dump_json() + "\n").encode()
            receipt = {
                "job_id": job_id, "status": "completed",
                "implementation_version": BATCH_IMPLEMENTATION_VERSION,
                "request": request.model_dump(mode="json"),
                "result": result_path.name, "result_sha256": sha256(payload).hexdigest(),
                "dataset_sha256": dataset_sha, "condition_identity": result.condition_identity,
                "observation_identity": result.observation_identity,
                "source_identity": result.forward.source_identity if result.forward else None,
                "applicability_status": result.applicability_status,
                "failed_criteria": result.failed_criteria,
                "solver_acceptance": result.solver_acceptance, "timings_s": result.timings_s,
            }
            write_atomic(result_path, payload)
            write_atomic(receipt_path, json.dumps(receipt, ensure_ascii=False).encode())
            ledger[case.case_id] = receipt
        except (KeyError, OSError, ValueError, RuntimeError) as error:
            failure = {"status": "failed", "job_id": job_id, "error": str(error)}
            ledger[case.case_id] = failure
            write_atomic(
                destination / f"{job_id}.failure-{time.time_ns()}.json",
                json.dumps(failure, ensure_ascii=False).encode(),
            )
    index_payload = json.dumps(ledger, ensure_ascii=False, indent=2).encode()
    write_atomic(destination / "batch-index.json", index_payload)
    return ledger


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    cases = [CRStandardCase.model_validate(row) for row in json.loads(args.config.read_bytes())]
    ledger = run_batch(cases, args.asset_root, args.out)
    print({status: sum(row["status"] == status for row in ledger.values())
           for status in ("completed", "reused", "failed")})
    if any(row["status"] == "failed" for row in ledger.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
