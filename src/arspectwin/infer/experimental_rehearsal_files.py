"""Read-only, hash-checked file entry for experimental M1 forward rehearsals."""

from __future__ import annotations

import csv
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256, load_atomic_snapshot
from arspectwin.experiment import (
    assemble_experimental_observations,
    load_experiment_intake_manifest,
    load_experiment_intake_report,
    load_experimental_preprocessing_config,
    preprocess_experimental_observations,
)
from arspectwin.infer.experimental_m1 import M1_LOG_PARAMETER_NAMES
from arspectwin.infer.experimental_rehearsal import (
    ExperimentalM1Rehearsal,
    run_experimental_m1_rehearsal,
)
from arspectwin.instrument import (
    load_calibrated_instrument_compile_config,
    load_detector_electronics_snapshot,
)
from arspectwin.schemas import StrictModel

FloatArray = NDArray[np.float64]
InputBlock = tuple[Literal["source_grid_file_error", "trial_candidate_file_error"], str]
NumericInputs = tuple[
    Mapping[str, FloatArray],
    Mapping[str, tuple[FloatArray, ...]],
    Mapping[str, InputBlock],
]


class HashedRelativeAsset(StrictModel):
    relative_path: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")


class M1RehearsalMeasurementFiles(StrictModel):
    measurement_id: str = Field(min_length=1)
    source_grid_csv: HashedRelativeAsset
    log_parameter_trials_csv: HashedRelativeAsset


class M1RehearsalFileConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    run_id: str = Field(min_length=1)
    review_policy: Literal["approved_only", "machine_valid"]
    raw_data_root_relative_path: str = Field(min_length=1)
    intake_manifest: HashedRelativeAsset
    intake_report: HashedRelativeAsset
    preprocessing_config: HashedRelativeAsset
    instrument_compile_config: HashedRelativeAsset
    detector_electronics_snapshot: HashedRelativeAsset
    detector_electronics_source: HashedRelativeAsset
    atomic_snapshot: HashedRelativeAsset
    line_selection: HashedRelativeAsset
    intrinsic_lorentz_hwhm_m: float = Field(ge=0.0)
    measurements: tuple[M1RehearsalMeasurementFiles, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_measurements(self) -> M1RehearsalFileConfig:
        ids = [item.measurement_id for item in self.measurements]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate measurement IDs in M1 rehearsal file config")
        return self


@dataclass(frozen=True)
class LoadedM1RehearsalFileConfig:
    config: M1RehearsalFileConfig
    path: Path
    file_hash: str


@dataclass(frozen=True)
class FileBackedM1Rehearsal:
    run_id: str
    config_file_sha256: str
    rehearsal: ExperimentalM1Rehearsal


def load_m1_rehearsal_file_config(path: str | Path) -> LoadedM1RehearsalFileConfig:
    """Load an externally authored run file without making scientific-use decisions."""

    config_path = Path(path).resolve()
    payload: Any = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("M1 rehearsal file config must be a YAML mapping")
    return LoadedM1RehearsalFileConfig(
        config=M1RehearsalFileConfig.model_validate(payload),
        path=config_path,
        file_hash=file_sha256(config_path),
    )


def _confined_path(relative_path: str, *, bundle_root: Path) -> Path:
    root = bundle_root.resolve()
    relative = Path(relative_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("rehearsal asset path must be confined to bundle root")
    resolved = (root / relative).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("rehearsal asset path must be confined to bundle root")
    return resolved


def resolve_hashed_asset(asset: HashedRelativeAsset, *, bundle_root: Path) -> Path:
    """Resolve one file without traversal or symlink escape and verify exact content."""

    path = _confined_path(asset.relative_path, bundle_root=bundle_root)
    if not path.is_file():
        raise ValueError(f"rehearsal asset is not a file: {asset.relative_path}")
    if file_sha256(path) != asset.sha256:
        raise ValueError(f"rehearsal asset hash changed: {asset.relative_path}")
    return path


def _read_csv(path: Path, *, columns: tuple[str, ...]) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != list(columns):
            raise ValueError(f"CSV columns must be exactly {','.join(columns)}")
        rows = list(reader)
    if not rows:
        raise ValueError("CSV must contain at least one data row")
    if any(set(row) != set(columns) or any(row[column] is None for column in columns)
           for row in rows):
        raise ValueError("CSV row has missing or extra fields")
    return rows


def _read_numeric_asset(
    asset: HashedRelativeAsset,
    *,
    bundle_root: Path,
    columns: tuple[str, ...],
) -> FloatArray:
    path = resolve_hashed_asset(asset, bundle_root=bundle_root)
    rows = _read_csv(path, columns=columns)
    values = np.asarray(
        [[float(row[column]) for column in columns] for row in rows], dtype=np.float64
    )
    if file_sha256(path) != asset.sha256:
        raise ValueError(f"rehearsal asset hash changed during read: {asset.relative_path}")
    values.flags.writeable = False
    return values


def load_m1_rehearsal_numeric_inputs(
    loaded: LoadedM1RehearsalFileConfig,
    *,
    bundle_root: Path,
) -> NumericInputs:
    """Load measurement-level CSVs; retain a coded block for each bad file."""

    grids: dict[str, FloatArray] = {}
    trials: dict[str, tuple[FloatArray, ...]] = {}
    blocks: dict[str, InputBlock] = {}
    for measurement in loaded.config.measurements:
        try:
            grid = _read_numeric_asset(
                measurement.source_grid_csv,
                bundle_root=bundle_root,
                columns=("wavelength_m",),
            )
            if grid.shape[0] < 3:
                raise ValueError("source grid CSV requires at least three rows")
            grids[measurement.measurement_id] = grid[:, 0].copy()
            grids[measurement.measurement_id].flags.writeable = False
        except (OSError, ValueError) as error:
            blocks[measurement.measurement_id] = (
                "source_grid_file_error", f"{type(error).__name__}: {error}"
            )
            continue
        try:
            candidates = _read_numeric_asset(
                measurement.log_parameter_trials_csv,
                bundle_root=bundle_root,
                columns=M1_LOG_PARAMETER_NAMES,
            )
            trials[measurement.measurement_id] = tuple(candidates[index].copy()
                                                       for index in range(candidates.shape[0]))
            for candidate in trials[measurement.measurement_id]:
                candidate.flags.writeable = False
        except (OSError, ValueError) as error:
            blocks[measurement.measurement_id] = (
                "trial_candidate_file_error", f"{type(error).__name__}: {error}"
            )
    return grids, trials, blocks


def run_m1_rehearsal_from_files(
    config_path: str | Path,
    *,
    bundle_root: str | Path,
) -> FileBackedM1Rehearsal:
    """Join hash-checked source files to the existing per-measurement M1 rehearsal API."""

    loaded = load_m1_rehearsal_file_config(config_path)
    root = Path(bundle_root).resolve()
    if not root.is_dir():
        raise ValueError("rehearsal bundle root must be an existing directory")
    config = loaded.config
    data_root = _confined_path(config.raw_data_root_relative_path, bundle_root=root)
    if not data_root.is_dir():
        raise ValueError("raw data root must be an existing confined directory")
    setup_assets = (
        config.intake_manifest,
        config.intake_report,
        config.preprocessing_config,
        config.instrument_compile_config,
        config.detector_electronics_snapshot,
        config.detector_electronics_source,
        config.atomic_snapshot,
        config.line_selection,
    )
    setup_paths = tuple(resolve_hashed_asset(asset, bundle_root=root) for asset in setup_assets)
    (
        manifest_path, report_path, preprocessing_path, instrument_path,
        electronics_path, electronics_source_path, atomic_path, selection_path,
    ) = setup_paths
    manifest = load_experiment_intake_manifest(manifest_path)
    report = load_experiment_intake_report(report_path)
    observations = assemble_experimental_observations(
        manifest, report, data_root=data_root, review_policy=config.review_policy
    )
    preprocessing_config = load_experimental_preprocessing_config(preprocessing_path)
    preprocessing = preprocess_experimental_observations(
        observations,
        config=preprocessing_config.config,
        config_file_sha256=preprocessing_config.file_hash,
    )
    instrument_config = load_calibrated_instrument_compile_config(instrument_path)
    electronics = load_detector_electronics_snapshot(electronics_path)
    atomic = load_atomic_snapshot(atomic_path)
    grids, trials, input_blocks = load_m1_rehearsal_numeric_inputs(
        loaded, bundle_root=root
    )
    rehearsal = run_experimental_m1_rehearsal(
        preprocessing,
        atomic=atomic,
        selection_path=selection_path,
        instrument_config=instrument_config.config,
        instrument_config_file_sha256=instrument_config.file_hash,
        electronics=electronics,
        electronics_source_path=electronics_source_path,
        source_wavelength_m_by_measurement=grids,
        intrinsic_lorentz_hwhm_m=config.intrinsic_lorentz_hwhm_m,
        log_parameter_candidates_by_measurement=trials,
        input_block_by_measurement=input_blocks,
    )
    if file_sha256(loaded.path) != loaded.file_hash:
        raise ValueError("M1 rehearsal run config hash changed during execution")
    for asset, path in zip(setup_assets, setup_paths, strict=True):
        if file_sha256(path) != asset.sha256:
            raise ValueError(
                "rehearsal setup asset hash changed during execution: "
                f"{asset.relative_path}"
            )
    return FileBackedM1Rehearsal(
        run_id=config.run_id,
        config_file_sha256=loaded.file_hash,
        rehearsal=rehearsal,
    )
