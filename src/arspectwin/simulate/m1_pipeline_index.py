"""Index the completed detector/width chain without mixing independent runs."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_width_pipeline_handoff import validate_m1_width_pipeline_handoff
from arspectwin.simulate.m1_detector_pipeline import validate_m1_detector_pipeline
from arspectwin.simulate.m1_detector_source_recipe import validate_m1_detector_source_recipe_run
from arspectwin.simulate.m1_pre_experiment_index import (
    build_m1_pre_experiment_index,
    validate_m1_pre_experiment_index,
    write_m1_pre_experiment_index,
)

CHAIN_FILE = "m1-pipeline-source-chain.manifest.json"
PIPELINE_FILE = "m1-detector-pipeline.manifest.json"
WIDTH_FILE = "m1-width-pipeline-handoff.manifest.json"
SOURCE_FILE = "m1-detector-source-recipe-run.manifest.json"
INDEX_FILE = "m1-pre-experiment-index.manifest.json"
TRUTH_LABELS = ("ilsf_0p09", "ilsf_0p11")


@dataclass(frozen=True)
class WrittenM1PipelineIndex:
    directory: Path
    index_manifest_path: Path
    chain_manifest_path: Path
    chinese_path: Path
    english_path: Path


def _payload(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"pipeline index manifest must be an object: {path}")
    return value


def _digest(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                           separators=(",", ":"), allow_nan=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(canonical).hexdigest()


def resolve_m1_pipeline_index_sources(
    detector_pipeline_directory: str | Path,
    width_handoff_directory: str | Path,
    truth_source_run_directory: str | Path,
) -> tuple[Path, Path, Path, Path, Path]:
    """Preflight the chain and return the five existing artifact directories."""
    pipeline = Path(detector_pipeline_directory).resolve()
    width = Path(width_handoff_directory).resolve()
    truth = Path(truth_source_run_directory).resolve()
    valid_pipeline = validate_m1_detector_pipeline(pipeline)
    valid_width = validate_m1_width_pipeline_handoff(width)
    valid_truth = validate_m1_detector_source_recipe_run(truth)
    if valid_pipeline.status != "completed" or valid_pipeline.completed_pilot_step_count != 8:
        raise ValueError("pipeline index requires eight completed detector pilot steps")
    if valid_width.status != "completed" or valid_width.completed_step_count != 2:
        raise ValueError("pipeline index requires completed width report and figures")
    if valid_truth.status != "completed" or valid_truth.completed_stage_count != 10:
        raise ValueError("pipeline index requires ten completed truth-source stages")
    detector = _payload(pipeline / PIPELINE_FILE)
    handoff = _payload(width / WIDTH_FILE)
    source = Path(detector["source_run_path"]).resolve()
    if (detector.get("source_run_manifest_sha256") != file_sha256(source / SOURCE_FILE)
            or Path(detector["pilot_directory"]).resolve() != pipeline / "pilot"):
        raise ValueError("pipeline index detector source identity differs")
    if (Path(handoff["detector_pipeline_path"]).resolve() != pipeline
            or handoff.get("detector_pipeline_manifest_sha256")
            != file_sha256(pipeline / PIPELINE_FILE)):
        raise ValueError("pipeline index width handoff uses a different detector pipeline")
    if (Path(handoff["source_run_path"]).resolve() != source
            or Path(handoff["nominal_source_path"]).resolve()
            != source / "pixel_8192" / "source"
            or Path(handoff["amplitude_reference_path"]).resolve()
            != source / "baseline_2048" / "source"):
        raise ValueError("pipeline index width nominal/reference sources differ")
    sources = handoff.get("truth_sources")
    if not isinstance(sources, list) or [item.get("label") for item in sources] != list(
        TRUTH_LABELS
    ):
        raise ValueError("pipeline index truth labels differ")
    if any(
        Path(item["path"]).resolve() != truth / label / "source"
        or item["manifest_sha256"] != file_sha256(
            truth / label / "source" / "m1-source-continuum.manifest.json"
        )
        for item, label in zip(sources, TRUTH_LABELS, strict=True)
    ):
        raise ValueError("pipeline index truth source paths or hashes differ")
    return (
        source / "pixel_8192" / "preview",
        pipeline / "pilot" / "pixel_comparison",
        pipeline / "pilot" / "electronics_comparison",
        width / "width_report",
        width / "figures",
    )


def write_m1_pipeline_index(
    detector_pipeline_directory: str | Path,
    width_handoff_directory: str | Path,
    truth_source_run_directory: str | Path,
    output_directory: str | Path,
) -> WrittenM1PipelineIndex:
    """Write a five-role index and an additional hash-bound run-chain record."""
    pipeline = Path(detector_pipeline_directory).resolve()
    width = Path(width_handoff_directory).resolve()
    truth = Path(truth_source_run_directory).resolve()
    source_dirs = resolve_m1_pipeline_index_sources(pipeline, width, truth)
    index = build_m1_pre_experiment_index(*source_dirs)
    chain_inputs = [
        {"role": role, "path": str(root), "manifest_sha256": file_sha256(root / name)}
        for role, root, name in (
            ("detector_pipeline", pipeline, PIPELINE_FILE),
            ("width_handoff", width, WIDTH_FILE),
            ("truth_source_run", truth, SOURCE_FILE),
        )
    ]
    written = write_m1_pre_experiment_index(index, output_directory)
    chain: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": "completed_pipeline_chain_plus_five_validated_artifacts_no_pooled_accuracy",
        "inputs": chain_inputs,
        "index_manifest_sha256": file_sha256(written.manifest_path),
    }
    chain["content_sha256"] = _digest(chain)
    chain_path = written.directory / CHAIN_FILE
    chain_path.write_text(json.dumps(chain, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8", newline="\n")
    return WrittenM1PipelineIndex(written.directory, written.manifest_path, chain_path,
                                  written.chinese_path, written.english_path)


def validate_m1_pipeline_index(directory: str | Path) -> None:
    root = Path(directory).resolve()
    chain = _payload(root / CHAIN_FILE)
    checksum = chain.pop("content_sha256", None)
    if (chain.get("schema_version") != "1.0.0"
            or chain.get("validation_status") != "simulation_assumptions_only"
            or chain.get("method")
            != "completed_pipeline_chain_plus_five_validated_artifacts_no_pooled_accuracy"
            or checksum != _digest(chain)):
        raise ValueError("pipeline index chain identity is invalid")
    inputs = chain.get("inputs")
    if not isinstance(inputs, list) or [item.get("role") for item in inputs] != [
        "detector_pipeline", "width_handoff", "truth_source_run"
    ]:
        raise ValueError("pipeline index chain inputs are invalid")
    paths = [Path(item["path"]).resolve() for item in inputs]
    for item, path, name in zip(inputs, paths, (PIPELINE_FILE, WIDTH_FILE, SOURCE_FILE),
                                strict=True):
        if item["manifest_sha256"] != file_sha256(path / name):
            raise ValueError("pipeline index upstream manifest hash differs")
    source_dirs = resolve_m1_pipeline_index_sources(*paths)
    valid_index = validate_m1_pre_experiment_index(root)
    if valid_index.source_count != 5:
        raise ValueError("pipeline index must contain five artifacts")
    index = _payload(root / INDEX_FILE)
    if ([Path(item["manifest_path"]).resolve().parent for item in index["sources"]]
            != list(source_dirs)):
        raise ValueError("pipeline index artifacts are not from the bound run chain")
    if chain["index_manifest_sha256"] != file_sha256(root / INDEX_FILE):
        raise ValueError("pipeline index five-role manifest hash differs")
