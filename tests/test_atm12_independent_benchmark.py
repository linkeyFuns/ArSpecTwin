"""ATM-12 independent benchmark and public-reference audit tests."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from scripts.atm08_13_common import aligned_dataset, m2_repository
from scripts.run_atm12_independent_benchmark import (
    NIST_MANIFESTS,
    _aligned_level_by_energy,
    _interp_process_rate,
    _load_yaml,
    _nearest_by,
    _sha_ok,
)


def test_nearest_helper() -> None:
    index, diff = _nearest_by(np.asarray([1.0, 2.0, 5.0]), 2.2)
    assert index == 1
    assert abs(diff - 0.2) < 1e-12


@pytest.mark.local_raw_data
def test_manifest_hashes_and_nearest_helper() -> None:
    for manifest_path in NIST_MANIFESTS.values():
        manifest = _load_yaml(manifest_path)
        raw_path = Path(manifest["raw_artifact"]["path"])
        if not raw_path.is_absolute():
            raw_path = Path(__file__).resolve().parents[1] / raw_path
        ok, actual = _sha_ok(raw_path, str(manifest["raw_artifact"]["sha256"]))
        assert ok, actual


def test_aligned_process_interpolation_and_level_match() -> None:
    dataset = aligned_dataset()
    process = next(p for p in dataset.processes if p.process_id == "exc:I:ArI:g->ArI:4s1")
    assert _interp_process_rate(process, 2.0) > 0.0
    assert _interp_process_rate(process, 3.0) > _interp_process_rate(process, 2.0)
    level = _aligned_level_by_energy(dataset, 11.54835442, "ArI:")
    assert level is not None and level.level_id == "ArI:4s1"


@pytest.mark.local_raw_data
def test_m2_public_sources_available_and_inventory() -> None:
    repo = m2_repository()
    available, eedf_available = repo.source_availability()
    assert available and eedf_available
    loaded = repo.load_public_inputs()
    assert len(loaded.atomic_loaded.snapshot.levels) == 14
    assert len(loaded.atomic_loaded.snapshot.transitions) == 29
    assert len(loaded.ground_mapped) == 14
    assert len(loaded.stepwise_mapped) == 34
    assert len(loaded.mixing_mapped) == 6
