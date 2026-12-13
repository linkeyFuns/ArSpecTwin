"""V06-08 and V06-09 tests: versioned synthetic sweep datasets and leakage audits."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from arspectwin.datasets import synthetic_sweep as sweep_mod
from arspectwin.datasets.leakage_audit import audit_synthetic_dataset_leakage
from arspectwin.datasets.synthetic_sweep import (
    SyntheticConditionPoint,
    SyntheticSweepSpec,
    build_synthetic_sweep_dataset,
    load_and_verify_synthetic_sweep_dataset,
    write_synthetic_sweep_dataset,
)
from arspectwin.instrument.acquisition import ScanAxis, TimeBinSpec
from arspectwin.instrument.config import GeneralSpectrometerConfig
from arspectwin.instrument.sr430 import SR430Configuration, SR430SyntheticCalibration
from arspectwin.schemas import DatasetRole, WavelengthMedium
from arspectwin.simulate.m2_forward import M2SourceInput
from arspectwin.simulate.scene_observation import ArraySceneAcquisition, SR430SceneAcquisition
from tests.test_v06_m2_eedf_scenes import _synthetic_15_state_inputs
from tests.test_v06_synthetic_recovery import _ar_i_source, _array_acq


def _sweep_conditions() -> tuple[SyntheticConditionPoint, ...]:
    grid_texc = (0.65, 0.75, 0.85, 0.95, 1.10, 1.25)
    grid_col = (2.0e12, 4.0e12, 5.0e12, 7.0e12, 9.0e12, 1.2e13)
    items: list[SyntheticConditionPoint] = []
    for g_idx, (te, col) in enumerate(zip(grid_texc, grid_col, strict=True)):
        gid = f"phys-group-{g_idx:02d}"
        for rep in range(2):
            items.append(
                SyntheticConditionPoint(
                    condition_id=f"cond-{g_idx:02d}-r{rep}",
                    physical_group_id=gid,
                    parameters={
                        "excitation_temperature_eV": te,
                        "total_upper_column_density_m2": col,
                    },
                    replicate_index=rep,
                    random_seed=1000 + g_idx * 10 + rep,
                )
            )
    return tuple(items)


def test_versioned_array_sweep_dataset_persistence_verification_and_leakage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base_src = _ar_i_source(texc=0.85, upper_col=5.0e12, sigma_pm=25.0)
    acq = _array_acq(seed=None)
    spec = SyntheticSweepSpec(
        dataset_id="v06-ar-i-sweep-v1",
        model_family="vacuum_boltzmann",
        observation_kind="array_pixels",
        conditions=_sweep_conditions(),
        split_ratios=(0.66, 0.17, 0.17),
        split_seed=20261213,
        use_sampled_counts=True,
    )

    # Spy on synthesize_scene to guarantee single synthesis per unique physical_group_id (R1).
    orig_synth = sweep_mod.synthesize_scene
    synth_calls = 0

    def _counting_synth(*args: Any, **kwargs: Any) -> Any:
        nonlocal synth_calls
        synth_calls += 1
        return orig_synth(*args, **kwargs)

    monkeypatch.setattr(sweep_mod, "synthesize_scene", _counting_synth)

    ds = build_synthetic_sweep_dataset(spec, base_src, acq)
    assert synth_calls == 6
    assert ds.manifest.sample_count == 12
    assert ds.manifest.group_count == 6
    assert ds.manifest.experimental_validation is False
    assert ds.manifest.simulation_assumption_only is True
    assert ds.coordinate_edges_m is not None
    assert ds.time_bin_edges_s is None

    # Replicates in the same physical group share identical emergent_sha256 & split.
    by_group: dict[str, list[tuple[DatasetRole, str]]] = {}
    for rec in ds.manifest.samples:
        by_group.setdefault(rec.physical_group_id, []).append((rec.split, rec.emergent_sha256))
    for entries in by_group.values():
        assert len(entries) == 2
        assert entries[0] == entries[1]

    # Deterministic split assignment is invariant to input condition ordering.
    reversed_spec = spec.model_copy(update={"conditions": tuple(reversed(spec.conditions))})
    ds_rev = build_synthetic_sweep_dataset(reversed_spec, base_src, acq)
    splits_orig = {s.physical_group_id: s.split for s in ds.manifest.samples}
    splits_rev = {s.physical_group_id: s.split for s in ds_rev.manifest.samples}
    assert splits_orig == splits_rev

    # Leakage audit passes cleanly on honest group-split dataset.
    audit = audit_synthetic_dataset_leakage(ds)
    assert audit.passed is True
    assert len(audit.violations) == 0
    assert audit.coverage_by_split[DatasetRole.DEVELOPMENT].group_count == 4
    assert audit.coverage_by_split[DatasetRole.VALIDATION].group_count == 1
    assert audit.coverage_by_split[DatasetRole.BLIND_TEST].group_count == 1

    # Write, reload, and verify exact integrity; refuse overwrite and detect tampering.
    dest = tmp_path / "sweep_bundle"
    write_synthetic_sweep_dataset(ds, dest)
    with pytest.raises(FileExistsError):
        write_synthetic_sweep_dataset(ds, dest)

    reloaded = load_and_verify_synthetic_sweep_dataset(dest)
    assert reloaded.manifest.dataset_digest == ds.manifest.dataset_digest
    np.testing.assert_array_equal(reloaded.values, ds.values)
    np.testing.assert_array_equal(reloaded.parameter_matrix, ds.parameter_matrix)

    # Tampering with manifest.json (e.g. changing a sample split or medium) MUST fail (C1).
    manifest_path = dest / "manifest.json"
    orig_manifest_text = manifest_path.read_text(encoding="utf-8")
    tampered_manifest = json.loads(orig_manifest_text)
    tampered_manifest["samples"][0]["split"] = (
        "blind_test" if tampered_manifest["samples"][0]["split"] != "blind_test" else "development"
    )
    manifest_path.write_text(json.dumps(tampered_manifest, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="dataset_digest mismatch"):
        load_and_verify_synthetic_sweep_dataset(dest)

    # Restore manifest, tamper with dataset.npz -> verification must reject!
    manifest_path.write_text(orig_manifest_text, encoding="utf-8")
    with np.load(dest / "dataset.npz", allow_pickle=False) as orig:
        tampered = {k: orig[k].copy() for k in orig.files}
    tampered["values"][0, 0] += 123.0
    np.savez(dest / "dataset.npz", **tampered)
    with pytest.raises(ValueError, match="hash mismatch"):
        load_and_verify_synthetic_sweep_dataset(dest)


def test_sr430_sweep_acquired_windows_integrity_and_all_leakage_modes(tmp_path: Path) -> None:
    base_src = _ar_i_source(texc=0.85, upper_col=5.0e12, sigma_pm=20.0)
    cfg = SR430Configuration(
        instrument_id="v06-sweep-sr430",
        grating=2,
        entrance_slit_m=50e-6,
        exit_slit_m=100e-6,
        counting_settings_id="v06-pmt",
    )
    cal = SR430SyntheticCalibration(
        configuration=cfg,
        response_axis=ScanAxis(np.array([749.0, 755.0]) * 1e-9, WavelengthMedium.VACUUM),
        quantum_efficiency=(0.25, 0.25),
        collection_etendue_m2_sr=2.0e-14,
        monochromator_passband_m=0.08e-9,
        monochromator_transmission=0.30,
        wavelength_offset_m=0.0,
        dark_rate_counts_s=5.0,
        maximum_linear_rate_counts_s=1.0e7,
    )
    sr_acq = SR430SceneAcquisition(
        setpoints=ScanAxis(np.array([750.50, 752.00, 753.50]) * 1e-9, WavelengthMedium.VACUUM),
        time_bins=TimeBinSpec(0.01, 5, time_zero_s=0.0),
        acquired_windows=(4, 4, 4),
        configuration=cfg,
        calibration=cal,
        synthetic_test_only=True,
        random_seed=None,
    )
    # Create two DIFFERENT group IDs with IDENTICAL physical parameters & deterministic counts!
    dup_conditions = (
        SyntheticConditionPoint(
            condition_id="sr-0",
            physical_group_id="g-0",
            parameters={"excitation_temperature_eV": 0.80, "total_upper_column_density_m2": 3e12},
            replicate_index=0,
            random_seed=1,
        ),
        SyntheticConditionPoint(
            condition_id="sr-1",
            physical_group_id="g-1-alias",
            parameters={"excitation_temperature_eV": 0.80, "total_upper_column_density_m2": 3e12},
            replicate_index=0,
            random_seed=2,
        ),
        SyntheticConditionPoint(
            condition_id="sr-2",
            physical_group_id="g-2",
            parameters={"excitation_temperature_eV": 1.35, "total_upper_column_density_m2": 9e12},
            replicate_index=0,
            random_seed=3,
        ),
    )
    spec = SyntheticSweepSpec(
        dataset_id="v06-sr430-leak-check",
        model_family="vacuum_boltzmann",
        observation_kind="sr430_scan_bins",
        conditions=dup_conditions,
        split_ratios=(0.5, 0.5, 0.0),
        split_seed=1,
        use_sampled_counts=False,
    )
    ds = build_synthetic_sweep_dataset(spec, base_src, sr_acq)
    assert ds.manifest.observation_kind == "sr430_scan_bins"
    assert ds.time_bin_edges_s is not None and ds.live_time_s is not None
    assert ds.acquired_windows == (4, 4, 4)
    assert ds.coordinate_edges_m is None

    # Persist SR430 bundle and verify tampering with acquired_windows is caught (C1).
    sr_dir = tmp_path / "sr430_bundle"
    write_synthetic_sweep_dataset(ds, sr_dir)
    reloaded = load_and_verify_synthetic_sweep_dataset(sr_dir)
    assert reloaded.acquired_windows == (4, 4, 4)
    with np.load(sr_dir / "dataset.npz", allow_pickle=False) as orig:
        tampered = {k: orig[k].copy() for k in orig.files}
    tampered["acquired_windows"][0] = 999
    np.savez(sr_dir / "dataset.npz", **tampered)
    with pytest.raises(ValueError, match="hash mismatch"):
        load_and_verify_synthetic_sweep_dataset(sr_dir)

    # 1. Cross-split identical observation payload + emergent spectrum + parameter duplicate (R2).
    mutated_samples = (
        ds.manifest.samples[0].model_copy(update={"split": DatasetRole.DEVELOPMENT}),
        ds.manifest.samples[1].model_copy(update={"split": DatasetRole.VALIDATION}),
        ds.manifest.samples[2].model_copy(update={"split": DatasetRole.DEVELOPMENT}),
    )
    mutated_ds = replace(ds, manifest=ds.manifest.model_copy(update={"samples": mutated_samples}))
    audit = audit_synthetic_dataset_leakage(mutated_ds, near_duplicate_rel_tol=1e-6)
    assert audit.passed is False
    kinds = {v.kind for v in audit.violations}
    assert "emergent_spectrum_overlap" in kinds
    assert "parameter_duplicate_overlap" in kinds
    assert "observation_digest_overlap" in kinds

    # 2. Cross-split group_id_overlap + extrapolation detection.
    group_leak = (
        ds.manifest.samples[0].model_copy(update={"split": DatasetRole.DEVELOPMENT}),
        ds.manifest.samples[1].model_copy(
            update={"physical_group_id": "g-0", "split": DatasetRole.VALIDATION}
        ),
        ds.manifest.samples[2].model_copy(update={"split": DatasetRole.BLIND_TEST}),
    )
    audit_group = audit_synthetic_dataset_leakage(
        ds.manifest.model_copy(update={"samples": group_leak})
    )
    assert audit_group.passed is False
    assert "group_id_overlap" in {v.kind for v in audit_group.violations}
    assert "excitation_temperature_eV" in (
        audit_group.coverage_by_split[DatasetRole.BLIND_TEST].extrapolated_parameters
    )

    # 3. Empty development split must FAIL leakage audit (R2).
    no_dev = tuple(
        s.model_copy(update={"split": DatasetRole.BLIND_TEST}) for s in ds.manifest.samples
    )
    audit_empty_dev = audit_synthetic_dataset_leakage(
        ds.manifest.model_copy(update={"samples": no_dev})
    )
    assert audit_empty_dev.passed is False
    assert "empty_development_split" in {v.kind for v in audit_empty_dev.violations}


def test_m2_maxwellian_cr_sweep_and_spec_validation_guards() -> None:
    # R3: use_sampled_counts=True must require explicit distinct random_seed per replicate.
    with pytest.raises(ValueError, match="random_seed is required"):
        SyntheticSweepSpec(
            dataset_id="missing-seed",
            model_family="vacuum_boltzmann",
            observation_kind="array_pixels",
            conditions=(
                SyntheticConditionPoint(
                    condition_id="c0",
                    physical_group_id="g0",
                    parameters={"excitation_temperature_eV": 0.8},
                    random_seed=None,
                ),
            ),
            use_sampled_counts=True,
        )

    with pytest.raises(ValueError, match="reuses random_seed"):
        SyntheticSweepSpec(
            dataset_id="dup-seed",
            model_family="vacuum_boltzmann",
            observation_kind="array_pixels",
            conditions=(
                SyntheticConditionPoint(
                    condition_id="c0",
                    physical_group_id="g0",
                    parameters={"excitation_temperature_eV": 0.8},
                    replicate_index=0,
                    random_seed=42,
                ),
                SyntheticConditionPoint(
                    condition_id="c1",
                    physical_group_id="g0",
                    parameters={"excitation_temperature_eV": 0.8},
                    replicate_index=1,
                    random_seed=42,
                ),
            ),
            use_sampled_counts=True,
        )

    # M2 Maxwellian CR sweep across 2 physical groups (development + validation).
    atomic, resonance, ground, stepwise, mixing = _synthetic_15_state_inputs()
    m2_base = M2SourceInput(
        atomic=atomic,
        resonance=resonance,
        resonance_1s4_id="ar-i-1s4",
        resonance_1s2_id="ar-i-1s2",
        ground_mapped=ground,
        stepwise_mapped=stepwise,
        mixing_mapped=mixing,
        electron_temperature_eV=2.0,
        electron_density_m3=1.0e16,
        neutral_argon_density_m3=1.0e21,
        line_of_sight_m=0.05,
        beta_1s4=0.05,
        beta_1s2=0.1,
        onset_policy="zero_onset",
        wavelength_medium=WavelengthMedium.AIR,
        source_bounds_m=(748.0e-9, 800.0e-9),
        sampling_fwhm_m=0.15e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=401,
    )
    arr_acq = ArraySceneAcquisition(
        instrument=GeneralSpectrometerConfig(
            schema_version="1.0.0",
            model_id="v06-m2-sweep-array",
            simulation_assumption_only=True,
            wavelength_medium=WavelengthMedium.AIR,
            wavelength_min_nm=749.5,
            wavelength_max_nm=798.5,
            pixel_count=120,
            ilsf_wavelength_nm=(747.0, 801.0),
            ilsf_fwhm_nm=(0.25, 0.25),
            ilsf_lorentz_fraction=(0.0, 0.0),
            response_wavelength_nm=(747.0, 801.0),
            relative_response=(1.0, 1.0),
            exposure_s=0.05,
            conversion_counts_m2_sr_per_joule=1.0e4,
            dark_rate_counts_s=5.0,
            read_noise_std_counts=1.0,
            full_well_counts=1.0e8,
            adc_bits=24,
            nonlinearity_curvature=0.0,
        ),
        random_seed=None,
    )
    m2_spec = SyntheticSweepSpec(
        dataset_id="v06-m2-sweep",
        model_family="m2_maxwellian_cr",
        observation_kind="array_pixels",
        conditions=(
            SyntheticConditionPoint(
                condition_id="m2-g0",
                physical_group_id="m2-g0",
                parameters={"electron_temperature_eV": 1.8},
                random_seed=11,
            ),
            SyntheticConditionPoint(
                condition_id="m2-g1",
                physical_group_id="m2-g1",
                parameters={"electron_temperature_eV": 2.6},
                random_seed=22,
            ),
        ),
        split_ratios=(0.5, 0.5, 0.0),
        split_seed=7,
        use_sampled_counts=True,
    )
    m2_ds = build_synthetic_sweep_dataset(m2_spec, m2_base, arr_acq)
    assert m2_ds.manifest.model_family == "m2_maxwellian_cr"
    assert m2_ds.manifest.wavelength_medium is WavelengthMedium.AIR
    assert m2_ds.manifest.group_count == 2
    m2_audit = audit_synthetic_dataset_leakage(m2_ds)
    assert m2_audit.passed is True
    assert m2_audit.coverage_by_split[DatasetRole.DEVELOPMENT].group_count == 1
    assert m2_audit.coverage_by_split[DatasetRole.VALIDATION].group_count == 1
