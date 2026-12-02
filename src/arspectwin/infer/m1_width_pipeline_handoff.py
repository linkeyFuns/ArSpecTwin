"""Rebuild width report and figures using the new detector pipeline's nominal sources."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin import __version__
from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_width_ablation_figures import (
    build_m1_width_ablation_figures,
    validate_m1_width_ablation_figures,
    write_m1_width_ablation_figures,
)
from arspectwin.infer.m1_width_ablation_report import (
    build_m1_width_ablation_report,
    validate_m1_width_ablation_report,
    write_m1_width_ablation_report,
)
from arspectwin.instrument import load_general_spectrometer_config
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_detector_pipeline import validate_m1_detector_pipeline
from arspectwin.simulate.m1_source_continuum import validate_m1_source_continuum

TRUTH_LABELS = ("ilsf_0p09", "ilsf_0p11")
WIDTH_FILES = ("m1-width-ablation.manifest.json", "m1-width-ablation.npz")
FIGURE_FILES = (
    "m1-width-figures.manifest.json", "m1-width-spectra.png",
    "m1-width-errors.png",
)
METHOD = "pipeline_nominal_and_reference_with_explicit_ilsf_truth_sources"
RunStatus = Literal["completed", "failed"]


class WidthTruthSource(StrictModel):
    path: str = Field(min_length=1)
    manifest_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    expected_ilsf_fwhm_m: float = Field(gt=0.0)

    @model_validator(mode="after")
    def relative_path(self) -> WidthTruthSource:
        if Path(self.path).is_absolute():
            raise ValueError("width truth source paths must be config-relative")
        return self


class M1WidthTruthConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    truth_set_id: str = Field(min_length=1)
    figure_scenario_id: str = Field(min_length=1)
    truths: dict[str, WidthTruthSource]

    @model_validator(mode="after")
    def exact_truths(self) -> M1WidthTruthConfig:
        if set(self.truths) != set(TRUTH_LABELS):
            raise ValueError("width handoff requires exactly 0.09 and 0.11 nm truth sources")
        if self.truths[TRUTH_LABELS[0]].expected_ilsf_fwhm_m >= (
            self.truths[TRUTH_LABELS[1]].expected_ilsf_fwhm_m
        ):
            raise ValueError("width truth FWHM values must be increasing")
        return self


@dataclass(frozen=True)
class LoadedM1WidthTruthConfig:
    config: M1WidthTruthConfig
    path: Path
    sha256: str
    truths: tuple[tuple[str, Path, str, float], ...]


@dataclass(frozen=True)
class WrittenM1WidthPipelineHandoff:
    directory: Path
    manifest_path: Path
    status: RunStatus


@dataclass(frozen=True)
class ValidatedM1WidthPipelineHandoff:
    status: RunStatus
    completed_step_count: int
    manifest_file_sha256: str


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _source_ilsf_fwhm_m(directory: Path) -> float:
    manifest = json.loads(
        (directory / "m1-source-continuum.manifest.json").read_text(encoding="utf-8")
    )
    inputs = {item["label"]: item for item in manifest["input_files"]}
    model = load_general_spectrometer_config(inputs["instrument_config"]["path"]).model
    values = model.ilsf_fwhm_m
    if not np.allclose(values, values[0], rtol=1e-12, atol=0.0):
        raise ValueError("width truth source requires constant ILSF FWHM")
    return float(values[0])


def _truth_list(loaded: LoadedM1WidthTruthConfig) -> list[dict[str, Any]]:
    return [{
        "label": label, "path": str(path), "manifest_sha256": digest,
        "expected_ilsf_fwhm_m": expected,
    } for label, path, digest, expected in loaded.truths]


def _assert_truths(loaded: LoadedM1WidthTruthConfig) -> None:
    if file_sha256(loaded.path) != loaded.sha256:
        raise ValueError("width truth config file hash mismatch")
    for label, root, digest, expected in loaded.truths:
        if file_sha256(root / "m1-source-continuum.manifest.json") != digest:
            raise ValueError(f"width truth manifest hash mismatch: {label}")
        validate_m1_source_continuum(root)
        if not np.isclose(_source_ilsf_fwhm_m(root), expected, rtol=1e-12, atol=0.0):
            raise ValueError(f"width truth FWHM differs from declared assumption: {label}")


def load_m1_width_truth_config(path: str | Path) -> LoadedM1WidthTruthConfig:
    config_path = Path(path).resolve()
    payload: Any = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("width truth config must be a YAML mapping")
    config = M1WidthTruthConfig.model_validate(payload)
    loaded = LoadedM1WidthTruthConfig(
        config, config_path, file_sha256(config_path),
        tuple((label, (config_path.parent / config.truths[label].path).resolve(),
               config.truths[label].manifest_sha256,
               config.truths[label].expected_ilsf_fwhm_m) for label in TRUTH_LABELS),
    )
    _assert_truths(loaded)
    return loaded


def _pipeline_source_root(pipeline_root: Path) -> tuple[Path, str]:
    valid = validate_m1_detector_pipeline(pipeline_root)
    if valid.status != "completed" or valid.completed_pilot_step_count != 8:
        raise ValueError("width handoff requires a completed detector pipeline")
    manifest_path = pipeline_root / "m1-detector-pipeline.manifest.json"
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    source_root = Path(payload["source_run_path"]).resolve()
    for label in ("baseline_2048", "pixel_8192"):
        validate_m1_source_continuum(source_root / label / "source")
    return source_root, file_sha256(manifest_path)


def _files(
    directory: Path, names: tuple[str, ...], *, existing: bool = False,
) -> list[dict[str, str]]:
    return [{"path": str(directory / name), "sha256": file_sha256(directory / name)}
            for name in names if not existing or (directory / name).is_file()]


def _failed(name: str, error: Exception, directory: Path, names: tuple[str, ...]) -> dict[str, Any]:
    return {
        "name": name, "status": "failed", "files": _files(directory, names, existing=True),
        "error_type": type(error).__name__, "error_message": str(error),
    }


def execute_m1_width_pipeline_handoff(
    detector_pipeline_directory: str | Path,
    truth_config_path: str | Path,
    output_directory: str | Path,
) -> WrittenM1WidthPipelineHandoff:
    """Use the new nominal/reference sources; retain older truth sources explicitly."""
    pipeline_root = Path(detector_pipeline_directory).resolve()
    output_root = Path(output_directory).resolve()
    source_root, pipeline_hash = _pipeline_source_root(pipeline_root)
    truths = load_m1_width_truth_config(truth_config_path)
    if output_root.exists():
        raise FileExistsError(f"refusing to overwrite width pipeline handoff: {output_root}")
    output_root.mkdir(parents=True, exist_ok=False)
    nominal = source_root / "pixel_8192" / "source"
    reference = source_root / "baseline_2048" / "source"
    truth_directories = [nominal, *(path for _, path, _, _ in truths.truths)]
    steps: list[dict[str, Any]] = []
    report_root = output_root / "width_report"
    figures_root = output_root / "figures"
    try:
        _pipeline_source_root(pipeline_root)
        _assert_truths(truths)
        report = build_m1_width_ablation_report(nominal, reference, truth_directories)
        write_m1_width_ablation_report(report, report_root)
        valid_r = validate_m1_width_ablation_report(report_root)
        steps.append({
            "name": "width_report", "status": "completed",
            "files": _files(report_root, WIDTH_FILES),
            "row_count": valid_r.row_count, "case_count": valid_r.case_count,
            "not_identifiable_count": valid_r.not_identifiable_count,
        })
    except Exception as error:
        steps.append(_failed("width_report", error, report_root, WIDTH_FILES))
    if steps[0]["status"] == "completed":
        try:
            figures = build_m1_width_ablation_figures(
                report_root, scenario_id=truths.config.figure_scenario_id
            )
            write_m1_width_ablation_figures(figures, figures_root)
            valid_f = validate_m1_width_ablation_figures(figures_root)
            steps.append({
                "name": "figures", "status": "completed",
                "files": _files(figures_root, FIGURE_FILES),
                "case_count": valid_f.case_count,
                "scenario_count": valid_f.scenario_count,
                "omitted_fixed_count": valid_f.omitted_fixed_count,
            })
        except Exception as error:
            steps.append(_failed("figures", error, figures_root, FIGURE_FILES))
    else:
        steps.append({"name": "figures", "status": "skipped_due_to_width_failure", "files": []})
    status: RunStatus = "completed" if all(
        step["status"] == "completed" for step in steps
    ) else "failed"
    payload: dict[str, Any] = {
        "schema_version": "1.0.0", "validation_status": "simulation_assumptions_only",
        "software_version": __version__, "method": METHOD,
        "detector_pipeline_path": str(pipeline_root),
        "detector_pipeline_manifest_sha256": pipeline_hash,
        "source_run_path": str(source_root),
        "truth_config_path": str(truths.path), "truth_config_sha256": truths.sha256,
        "truth_sources": _truth_list(truths),
        "nominal_source_path": str(nominal), "amplitude_reference_path": str(reference),
        "figure_scenario_id": truths.config.figure_scenario_id,
        "status": status, "steps": steps,
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest = output_root / "m1-width-pipeline-handoff.manifest.json"
    manifest.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return WrittenM1WidthPipelineHandoff(output_root, manifest, status)


def validate_m1_width_pipeline_handoff(
    directory: str | Path,
) -> ValidatedM1WidthPipelineHandoff:
    root = Path(directory).resolve()
    manifest = root / "m1-width-pipeline-handoff.manifest.json"
    payload: dict[str, Any] = json.loads(manifest.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (payload.get("schema_version") != "1.0.0"
            or payload.get("validation_status") != "simulation_assumptions_only"
            or payload.get("method") != METHOD
            or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()):
        raise ValueError("width pipeline handoff identity is invalid")
    pipeline_root = Path(payload["detector_pipeline_path"]).resolve()
    source_root, pipeline_hash = _pipeline_source_root(pipeline_root)
    truths = load_m1_width_truth_config(payload["truth_config_path"])
    if (payload.get("detector_pipeline_manifest_sha256") != pipeline_hash
            or payload.get("source_run_path") != str(source_root)
            or payload.get("truth_config_sha256") != truths.sha256
            or payload.get("truth_sources") != _truth_list(truths)
            or payload.get("nominal_source_path") != str(source_root / "pixel_8192" / "source")
            or payload.get("amplitude_reference_path") != str(
                source_root / "baseline_2048" / "source"
            )
            or payload.get("figure_scenario_id") != truths.config.figure_scenario_id):
        raise ValueError("width pipeline handoff source identity differs")
    steps = payload.get("steps")
    if not isinstance(steps, list) or [x.get("name") for x in steps] != [
        "width_report", "figures"
    ]:
        raise ValueError("width pipeline handoff step topology is invalid")
    for index, (name, names) in enumerate((
        ("width_report", WIDTH_FILES), ("figures", FIGURE_FILES),
    )):
        step = steps[index]
        target = root / name
        if step["status"] == "completed":
            if step.get("files") != _files(target, names):
                raise ValueError(f"width pipeline handoff file hashes differ: {name}")
            if name == "width_report":
                valid_r = validate_m1_width_ablation_report(target)
                expected = (valid_r.row_count, valid_r.case_count,
                            valid_r.not_identifiable_count)
                saved = (step.get("row_count"), step.get("case_count"),
                         step.get("not_identifiable_count"))
            else:
                valid_f = validate_m1_width_ablation_figures(target)
                expected = (valid_f.case_count, valid_f.scenario_count,
                            valid_f.omitted_fixed_count)
                saved = (step.get("case_count"), step.get("scenario_count"),
                         step.get("omitted_fixed_count"))
                if steps[0]["status"] != "completed":
                    raise ValueError("width figures lack completed report")
            if saved != expected:
                raise ValueError(f"width pipeline handoff summary differs: {name}")
        elif step["status"] == "failed":
            if step.get("files") != _files(target, names, existing=True) or not step.get(
                "error_type"
            ):
                raise ValueError(f"width pipeline handoff failure lacks status: {name}")
        elif step["status"] == "skipped_due_to_width_failure":
            if name != "figures" or steps[0]["status"] != "failed" or step.get("files") != []:
                raise ValueError("width pipeline handoff skip is inconsistent")
        else:
            raise ValueError(f"width pipeline handoff step status is invalid: {name}")
    expected_status: RunStatus = "completed" if all(
        step["status"] == "completed" for step in steps
    ) else "failed"
    if payload.get("status") != expected_status:
        raise ValueError("width pipeline handoff status is inconsistent")
    return ValidatedM1WidthPipelineHandoff(
        expected_status, sum(step["status"] == "completed" for step in steps),
        file_sha256(manifest),
    )
