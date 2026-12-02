"""Strict configuration for reproducible batch-simulation tiers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic.io import file_sha256
from arspectwin.schemas import StrictModel
from arspectwin.simulate.batch import (
    BatchDataset,
    BatchForward,
    BatchQCPolicy,
    DatasetTier,
    run_batch_simulation,
)
from arspectwin.simulate.design import (
    DesignMethod,
    ParameterRange,
    ParameterScale,
    sample_parameter_design,
)


class BatchParameterConfig(StrictModel):
    name: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    lower: float
    upper: float
    scale: ParameterScale = "linear"

    @model_validator(mode="after")
    def valid_range(self) -> BatchParameterConfig:
        ParameterRange(self.name, self.lower, self.upper, self.scale)
        return self

    def to_range(self) -> ParameterRange:
        return ParameterRange(self.name, self.lower, self.upper, self.scale)


class BatchQCConfig(StrictModel):
    max_saturated_fraction: float = Field(default=0.0, ge=0.0, le=1.0)
    max_bad_pixel_fraction: float = Field(default=1.0, ge=0.0, le=1.0)
    max_cosmic_ray_fraction: float = Field(default=1.0, ge=0.0, le=1.0)
    reject_nonfinite: bool = True
    reject_negative: bool = True

    def to_policy(self) -> BatchQCPolicy:
        return BatchQCPolicy(**self.model_dump())


class BatchRunConfig(StrictModel):
    schema_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    dataset_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    tier: DatasetTier
    purpose: str = Field(min_length=1)
    validation_status: str = Field(min_length=1)
    forward_model_id: str = Field(min_length=1)
    sample_count: int = Field(gt=0)
    design_method: DesignMethod
    design_seed: int
    random_seed: int
    parameters: tuple[BatchParameterConfig, ...]
    input_identity: dict[str, str]
    qc_policy: BatchQCConfig = BatchQCConfig()

    @model_validator(mode="after")
    def tier_size_and_identity(self) -> BatchRunConfig:
        ranges: dict[str, tuple[int, int]] = {
            "tiny": (10, 50),
            "debug": (100, 500),
            "benchmark": (2_000, 5_000),
            "full": (10_000, 100_000),
            "audit": (1, 100_000),
        }
        lower, upper = ranges[self.tier]
        if not lower <= self.sample_count <= upper:
            raise ValueError(
                f"sample_count for {self.tier} must be between {lower} and {upper}"
            )
        if self.design_method == "sobol" and not np.log2(self.sample_count).is_integer():
            raise ValueError("Sobol sample_count must be a power of two")
        names = [parameter.name for parameter in self.parameters]
        if not names or len(names) != len(set(names)):
            raise ValueError("batch parameters must be non-empty with unique names")
        if not self.input_identity or any(
            not key or not value for key, value in self.input_identity.items()
        ):
            raise ValueError("batch input identities must be non-empty")
        return self


@dataclass(frozen=True)
class LoadedBatchRunConfig:
    config: BatchRunConfig
    file_hash: str
    path: Path


def load_batch_run_config(path: str | Path) -> LoadedBatchRunConfig:
    """Load a strict batch configuration and retain its exact content hash."""

    file_path = Path(path).resolve()
    with file_path.open("r", encoding="utf-8") as stream:
        payload: Any = yaml.safe_load(stream)
    if not isinstance(payload, dict):
        raise ValueError("batch run config must be a YAML mapping")
    return LoadedBatchRunConfig(
        config=BatchRunConfig.model_validate(payload),
        file_hash=file_sha256(file_path),
        path=file_path,
    )


def run_configured_batch(
    loaded: LoadedBatchRunConfig,
    forward: BatchForward,
) -> BatchDataset:
    """Generate a design and run it while binding the exact config-file identity."""

    config = loaded.config
    design = sample_parameter_design(
        tuple(parameter.to_range() for parameter in config.parameters),
        config.sample_count,
        method=config.design_method,
        seed=config.design_seed,
    )
    identity = {**config.input_identity, "batch_config_sha256": loaded.file_hash}
    return run_batch_simulation(
        design,
        forward,
        dataset_id=config.dataset_id,
        tier=config.tier,
        purpose=config.purpose,
        validation_status=config.validation_status,
        forward_model_id=config.forward_model_id,
        input_identity=identity,
        random_seed=config.random_seed,
        qc_policy=config.qc_policy.to_policy(),
    )
