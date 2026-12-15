"""Versioned virtual datasets retain arrays and enforce the same leak checks on reload."""

from pathlib import Path

import numpy as np
import pytest
from test_v08_virtual_instrument_twin import _make_gaussian_line_spectrum

from arspectwin.datasets.virtual_experiment_sweep import PhysicalSweepCondition
from arspectwin.datasets.virtual_sweep_dataset import (
    VirtualSweepDefinition,
    build_virtual_sweep_dataset,
    load_virtual_sweep_dataset,
    verify_virtual_sweep_replay,
    write_virtual_sweep_dataset,
)
from arspectwin.instrument.virtual_twin import builtin_virtual_instrument_presets
from arspectwin.schemas import DatasetRole
from arspectwin.spectra.contract_v2 import SpectrumV2


def test_versioned_virtual_dataset_replays_native_coordinates_and_rejects_tampering(
    tmp_path: Path,
) -> None:
    presets = [cfg for cfg in builtin_virtual_instrument_presets()
               if cfg.config_id in ("array-standard-v08", "scanning-sr430-parametric-v08")]
    definition = VirtualSweepDefinition(
        dataset_id="virtual-portability-test", model_id="test-gaussian-line",
        model_input={"center_nm": 750.39}, code_sha256="sha256:" + "c" * 64,
        source_sha256_by_role={"synthetic_reference": "sha256:" + "d" * 64},
        physical_conditions=tuple(PhysicalSweepCondition(
            physical_group_id=f"state-{idx}", parameters={"amplitude": float(idx)},
        ) for idx in range(1, 7)),
        instrument_configs=tuple(cfg.model_copy(update={
            "band_min_nm": 747.0, "band_max_nm": 754.0,
        }) for cfg in presets),
        instrument_groups={cfg.config_id: cfg.kind for cfg in presets},
        base_noise_seed=4123, split_ratios=(0.5, 1 / 6, 1 / 3),
    )

    def synthesize(point: PhysicalSweepCondition) -> SpectrumV2:
        return _make_gaussian_line_spectrum(amplitude=point.parameters["amplitude"])

    dataset = build_virtual_sweep_dataset(definition, synthesize)
    path = write_virtual_sweep_dataset(dataset, tmp_path / "sweep")
    assert len(dataset.manifest.records) == 12
    loaded = load_virtual_sweep_dataset(path)
    assert loaded.manifest == dataset.manifest
    assert not loaded.arrays["0_wavelength_m"].flags.writeable
    assert loaded.arrays["0_expected"].shape != loaded.arrays["1_expected"].shape
    assert verify_virtual_sweep_replay(path, synthesize) == dataset.manifest.dataset_sha256
    holdout = definition.model_copy(update={"cohort_role": DatasetRole.BLIND_TEST})
    holdout_data = build_virtual_sweep_dataset(holdout, synthesize)
    holdout_path = write_virtual_sweep_dataset(holdout_data, tmp_path / "holdout")
    saved_holdout = load_virtual_sweep_dataset(holdout_path)
    assert {row.split for row in saved_holdout.manifest.records} == {DatasetRole.BLIND_TEST}
    assert saved_holdout.manifest.leakage_audit.empty_development
    assert not saved_holdout.manifest.leakage_audit.requires_development
    with pytest.raises(ValueError, match="replay digest mismatch"):
        verify_virtual_sweep_replay(path, lambda point: _make_gaussian_line_spectrum(
            amplitude=point.parameters["amplitude"] * 1.01,
        ))
    with pytest.raises(FileExistsError):
        write_virtual_sweep_dataset(dataset, path)

    changed = dict(dataset.arrays)
    changed["0_expected"] = changed["0_expected"] + 1.0
    with (path / "dataset.npz").open("wb") as stream:
        np.savez(stream, **changed)
    with pytest.raises(ValueError, match="array digest mismatch"):
        load_virtual_sweep_dataset(path)
