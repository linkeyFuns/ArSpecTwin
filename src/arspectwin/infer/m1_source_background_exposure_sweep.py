"""Provenance-checked pilot exposure screen over paired noisy inverse artifacts."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_source_background_noise import (
    M1SourceBackgroundNoiseConfig,
    validate_m1_source_background_noise,
)
from arspectwin.instrument import load_general_spectrometer_config

ScreenStatus = Literal["pilot_pass", "pilot_fail", "expected_saturated"]
METHOD = "paired_noise_exposure_pilot_interior_fraction_screen"


@dataclass(frozen=True)
class M1SourceBackgroundExposureRow:
    effective_exposure_s: float
    screen_status: ScreenStatus
    draws: int
    modeled_interior_draws: int
    modeled_boundary_draws: int
    ignored_interior_draws: int
    ignored_boundary_draws: int
    expected_saturated_draws: int
    sampled_saturated_draws: int
    modeled_fit_failed_draws: int
    ignored_fit_failed_draws: int
    modeled_interior_fraction: float
    artifact_manifest_sha256: str


@dataclass(frozen=True)
class M1SourceBackgroundExposureSweep:
    required_interior_fraction: float
    noise_mode: str
    seed: int
    replicates_per_scenario: int
    scenario_ids: tuple[str, ...]
    source_manifest_sha256: str
    input_files: tuple[tuple[str, Path, str], ...]
    rows: tuple[M1SourceBackgroundExposureRow, ...]


@dataclass(frozen=True)
class WrittenM1SourceBackgroundExposureSweep:
    directory: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1SourceBackgroundExposureSweep:
    exposure_count: int
    pilot_pass_count: int
    expected_saturated_count: int
    manifest_file_sha256: str


def build_m1_source_background_exposure_sweep(
    artifact_directories: Sequence[str | Path],
    *,
    required_interior_fraction: float = 0.9,
) -> M1SourceBackgroundExposureSweep:
    """Screen saved exposures without interpreting pilot fractions as coverage probabilities."""
    if not 0.0 < required_interior_fraction <= 1.0:
        raise ValueError("required interior fraction must lie in (0, 1]")
    if len(artifact_directories) < 2:
        raise ValueError("exposure screen needs at least two saved exposure artifacts")
    common: tuple[str, int, int, tuple[str, ...], str] | None = None
    rows: list[M1SourceBackgroundExposureRow] = []
    inputs: list[tuple[str, Path, str]] = []
    for root_value in artifact_directories:
        root = Path(root_value).resolve()
        valid = validate_m1_source_background_noise(root)
        manifest_path = root / "m1-source-background-noise.manifest.json"
        arrays_path = root / "m1-source-background-noise.npz"
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        config = M1SourceBackgroundNoiseConfig.model_validate(payload["config"])
        by_label = {item["label"]: item for item in payload["input_files"]}
        source_hash = by_label["source_manifest"]["sha256"]
        identity = (
            config.noise_mode,
            config.seed,
            config.replicates_per_scenario,
            config.scenario_ids,
            source_hash,
        )
        if common is None:
            common = identity
        elif identity != common:
            raise ValueError(
                "exposure artifacts must share source, noise mode, seed, draws, scenarios"
            )
        instrument = load_general_spectrometer_config(by_label["instrument_config"]["path"])
        exposure = (
            config.exposure_s if config.exposure_s is not None else instrument.model.exposure_s
        )
        draws = len(config.scenario_ids) * config.replicates_per_scenario
        modeled = [item for item in payload["rows"] if item["arm"] == "source_modeled"]
        ignored = [item for item in payload["rows"] if item["arm"] == "source_ignored"]
        if len(modeled) != draws or len(ignored) != draws or valid.row_count != 2 * draws:
            raise ValueError("exposure artifact arm count disagrees with configuration")
        def count(arm: list[dict[str, Any]], status: str) -> int:
            return sum(item["status"] == status for item in arm)
        modeled_interior = count(modeled, "recovered")
        expected_saturated = count(modeled, "expected_saturated_fit_pixel")
        fraction = modeled_interior / draws
        if expected_saturated:
            screen: ScreenStatus = "expected_saturated"
        elif fraction >= required_interior_fraction:
            screen = "pilot_pass"
        else:
            screen = "pilot_fail"
        rows.append(
            M1SourceBackgroundExposureRow(
                float(exposure),
                screen,
                draws,
                modeled_interior,
                count(modeled, "boundary_limited"),
                count(ignored, "recovered"),
                count(ignored, "boundary_limited"),
                expected_saturated,
                count(modeled, "saturated_fit_pixel"),
                count(modeled, "fit_failed"),
                count(ignored, "fit_failed"),
                fraction,
                valid.manifest_file_sha256,
            )
        )
        inputs.extend(
            (
                (f"exposure_manifest_{exposure:.12g}s", manifest_path, valid.manifest_file_sha256),
                (f"exposure_arrays_{exposure:.12g}s", arrays_path, file_sha256(arrays_path)),
            )
        )
    assert common is not None
    rows.sort(key=lambda item: item.effective_exposure_s)
    if any(
        left.effective_exposure_s >= right.effective_exposure_s
        for left, right in zip(rows, rows[1:], strict=False)
    ):
        raise ValueError("duplicate exposure in M1 source-background screen")
    return M1SourceBackgroundExposureSweep(
        required_interior_fraction,
        common[0],
        common[1],
        common[2],
        common[3],
        common[4],
        tuple(inputs),
        tuple(rows),
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_source_background_exposure_sweep(
    result: M1SourceBackgroundExposureSweep,
    directory: str | Path,
) -> WrittenM1SourceBackgroundExposureSweep:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"M1 exposure input changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(
            f"refusing to overwrite M1 source-background exposure summary: {root}"
        )
    root.mkdir(parents=True, exist_ok=False)
    manifest_path = root / "m1-source-background-exposure-sweep.manifest.json"
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "screen_interpretation": "pilot_numerical_rule_not_confidence_or_coverage",
        "required_interior_fraction": result.required_interior_fraction,
        "noise_mode": result.noise_mode,
        "seed": result.seed,
        "replicates_per_scenario": result.replicates_per_scenario,
        "scenario_ids": result.scenario_ids,
        "source_manifest_sha256": result.source_manifest_sha256,
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in result.input_files
        ],
        "rows": [asdict(item) for item in result.rows],
        "first_pilot_pass_exposure_s": next(
            (
                item.effective_exposure_s
                for item in result.rows
                if item.screen_status == "pilot_pass"
            ),
            None,
        ),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return WrittenM1SourceBackgroundExposureSweep(root, manifest_path)


def validate_m1_source_background_exposure_sweep(
    directory: str | Path,
) -> ValidatedM1SourceBackgroundExposureSweep:
    root = Path(directory).resolve()
    manifest_path = root / "m1-source-background-exposure-sweep.manifest.json"
    payload: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method") != METHOD
        or payload.get("screen_interpretation") != "pilot_numerical_rule_not_confidence_or_coverage"
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    ):
        raise ValueError("M1 exposure summary manifest identity is invalid")
    inputs = payload.get("input_files")
    if not isinstance(inputs, list) or len(inputs) < 4 or len(inputs) % 2:
        raise ValueError("M1 exposure summary input identities are invalid")
    for item in inputs:
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"M1 exposure summary input hash mismatch: {item['label']}")
    directories = [Path(inputs[index]["path"]).parent for index in range(0, len(inputs), 2)]
    rebuilt = build_m1_source_background_exposure_sweep(
        directories,
        required_interior_fraction=payload["required_interior_fraction"],
    )
    if (
        payload.get("noise_mode") != rebuilt.noise_mode
        or payload.get("seed") != rebuilt.seed
        or payload.get("replicates_per_scenario") != rebuilt.replicates_per_scenario
        or payload.get("scenario_ids") != list(rebuilt.scenario_ids)
        or payload.get("source_manifest_sha256") != rebuilt.source_manifest_sha256
        or payload.get("rows") != [asdict(item) for item in rebuilt.rows]
        or payload.get("first_pilot_pass_exposure_s")
        != next(
            (
                item.effective_exposure_s
                for item in rebuilt.rows
                if item.screen_status == "pilot_pass"
            ),
            None,
        )
    ):
        raise ValueError("M1 exposure summary differs from source artifacts")
    return ValidatedM1SourceBackgroundExposureSweep(
        len(rebuilt.rows),
        sum(item.screen_status == "pilot_pass" for item in rebuilt.rows),
        sum(item.screen_status == "expected_saturated" for item in rebuilt.rows),
        file_sha256(manifest_path),
    )
