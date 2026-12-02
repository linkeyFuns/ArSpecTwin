from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from arspectwin.simulate import (
    BatchForwardOutput,
    BatchRunConfig,
    load_batch_run_config,
    run_configured_batch,
)

SYNTHETIC_CONFIG = """\
schema_version: 1.0.0
dataset_id: synthetic-tiny-contract-v0.1.0
tier: tiny
purpose: deterministic software-contract test only
validation_status: software_test_only
forward_model_id: synthetic-linear-function
sample_count: 16
design_method: sobol
design_seed: 17
random_seed: 23
parameters:
  - name: synthetic_x
    unit: dimensionless
    lower: 0.0
    upper: 1.0
    scale: linear
input_identity:
  fixture: synthetic-test-only
qc_policy:
  max_saturated_fraction: 0.0
  max_bad_pixel_fraction: 1.0
  max_cosmic_ray_fraction: 1.0
  reject_nonfinite: true
  reject_negative: true
"""


def test_batch_config_loads_and_binds_config_hash(tmp_path: Path) -> None:
    path = tmp_path / "batch.yaml"
    path.write_text(SYNTHETIC_CONFIG, encoding="utf-8")
    loaded = load_batch_run_config(path)

    def forward(parameters: dict[str, float], rng: np.random.Generator) -> BatchForwardOutput:
        del rng
        return BatchForwardOutput(values=np.array([parameters["synthetic_x"]]))

    result = run_configured_batch(loaded, forward)
    assert result.parameter_values.shape == (16, 1)
    assert result.input_identity["batch_config_sha256"] == loaded.file_hash
    assert result.validation_status == "software_test_only"


@pytest.mark.parametrize(
    "tier, sample_count",
    [("tiny", 9), ("debug", 99), ("benchmark", 1999), ("full", 9999)],
)
def test_batch_config_enforces_tier_size_floor(tier: str, sample_count: int) -> None:
    payload = {
        "schema_version": "1.0.0",
        "dataset_id": "synthetic-invalid-size",
        "tier": tier,
        "purpose": "unit test only",
        "validation_status": "software_test_only",
        "forward_model_id": "synthetic",
        "sample_count": sample_count,
        "design_method": "lhs",
        "design_seed": 1,
        "random_seed": 2,
        "parameters": [
            {
                "name": "synthetic_x",
                "unit": "dimensionless",
                "lower": 0.0,
                "upper": 1.0,
                "scale": "linear",
            }
        ],
        "input_identity": {"fixture": "synthetic"},
        "qc_policy": {},
    }
    with pytest.raises(ValidationError, match="sample_count"):
        BatchRunConfig.model_validate(payload)


def test_batch_config_requires_parameter_units() -> None:
    payload = {
        "schema_version": "1.0.0",
        "dataset_id": "synthetic-no-unit",
        "tier": "tiny",
        "purpose": "unit test only",
        "validation_status": "software_test_only",
        "forward_model_id": "synthetic",
        "sample_count": 16,
        "design_method": "sobol",
        "design_seed": 1,
        "random_seed": 2,
        "parameters": [{"name": "x", "lower": 0.0, "upper": 1.0, "scale": "linear"}],
        "input_identity": {"fixture": "synthetic"},
        "qc_policy": {},
    }
    with pytest.raises(ValidationError, match="unit"):
        BatchRunConfig.model_validate(payload)
