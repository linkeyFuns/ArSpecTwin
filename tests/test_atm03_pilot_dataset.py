"""ATM-03 pilot configuration, case expansion and generation tests."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from arspectwin.simulate.ar_coupled_theory import build_atm01_dataset
from scripts.run_atm03_pilot_dataset import (
    DEFAULT_CONFIG,
    expand_pilot_cases,
    generate_pilot_dataset,
    load_pilot_config,
)


def test_pilot_config_expansion_counts_and_deterministic_splits() -> None:
    config = load_pilot_config()
    cases = expand_pilot_cases(config)
    assert len(cases) == 72
    layer_counts = {
        layer["name"]: sum(1 for case in cases if case["layer"] == layer["name"])
        for layer in config["pilot_layers"]
    }
    assert layer_counts == {
        "core_aligned_23state": 24,
        "charge_rate_sensitivity_independent_tbr": 24,
        "eedf_shape_public_ar1": 24,
    }
    ids = [case["sample_id"] for case in cases]
    assert len(set(ids)) == len(ids)
    repeat = expand_pilot_cases(config)
    assert [(case["sample_id"], case["split"]) for case in cases] == [
        (case["sample_id"], case["split"]) for case in repeat
    ]
    train = {case["sample_id"] for case in cases if case["split"] == "train"}
    validation = {case["sample_id"] for case in cases if case["split"] == "validation"}
    blind = {case["sample_id"] for case in cases if case["split"] == "blind"}
    assert train.isdisjoint(validation) and train.isdisjoint(blind) and validation.isdisjoint(blind)
    assert train | validation | blind == set(ids)
    dataset = build_atm01_dataset()
    transition_ids = {transition.transition_id for transition in dataset.snapshot.transitions}
    for line_id in config["trusted_targets"]["candidate_spectral_targets"]["line_ids"]:
        assert line_id in transition_ids


def test_full_config_expansion_counts_and_splits() -> None:
    full_path = (
        Path(__file__).resolve().parents[1]
        / "configs" / "datasets" / "atm03_aligned_theory_full_v0.1.0.yaml"
    )
    config = load_pilot_config(full_path)
    cases = expand_pilot_cases(config)
    assert config["dataset_id"] == "atm03-aligned-theory-full-v0.1.0"
    assert len(cases) == 144
    layer_counts = {
        layer["name"]: sum(1 for case in cases if case["layer"] == layer["name"])
        for layer in config["pilot_layers"]
    }
    assert layer_counts == {
        "core_aligned_23state": 48,
        "charge_rate_sensitivity_independent_tbr": 48,
        "eedf_shape_public_ar1": 48,
    }
    assert len({case["sample_id"] for case in cases}) == 144
    split_counts = {
        split: sum(1 for case in cases if case["split"] == split)
        for split in ("train", "validation", "blind")
    }
    assert split_counts == {"train": 96, "validation": 22, "blind": 26}


def test_pilot_generator_single_aligned_case_and_refuse_overwrite(tmp_path: Path) -> None:
    output_base = tmp_path / "runs"
    result = generate_pilot_dataset(
        DEFAULT_CONFIG,
        run_id="0123456789ab",
        layers=("core_aligned_23state",),
        max_cases_per_layer=1,
        output_root_override=output_base,
    )
    assert result["case_count"] == 1
    assert result["partial_run"] is True
    assert result["credibility_labels_consistent"] is True
    assert result["splits_disjoint_and_complete"] is True
    assert result["undecidable_rows_retained_and_masked"] is True
    directory = output_base / "0123456789ab"
    for name in (
        "config.snapshot.json",
        "sample_index.csv",
        "populations.csv",
        "line_radiances.csv",
        "credibility_mask.csv",
        "spectra.npz",
        "instrument_observations.npz",
        "verification.json",
        "summary.json",
    ):
        assert (directory / name).is_file(), name
    spectra = np.load(directory / "spectra.npz")
    assert spectra["aligned_sample_ids"].shape == (1,)
    assert spectra["aligned_wavelength_m"].size > 10000
    assert spectra["aligned_mixed_spectral_density_W_m2_sr_m"].shape == (
        1, spectra["aligned_wavelength_m"].size,
    )
    observations = np.load(directory / "instrument_observations.npz")
    assert observations["aligned_expected_counts"].shape == (1, 128)
    assert observations["aligned_sampled_counts_seed101"].shape == (1, 128)
    assert observations["aligned_sampled_counts_seed102"].shape == (1, 128)
    with (directory / "populations.csv").open(encoding="utf-8") as stream:
        population_rows = list(csv.DictReader(stream))
    assert len(population_rows) == 23
    assert all(
        (row["label_mask"] == "true") == (row["credibility"] == "credible")
        for row in population_rows
    )
    with (directory / "line_radiances.csv").open(encoding="utf-8") as stream:
        line_rows = list(csv.DictReader(stream))
    assert len(line_rows) == 37
    assert all(
        (row["label_mask"] == "true") == (row["credibility"] == "credible")
        for row in line_rows
    )
    assert any(row["label_mask"] == "false" for row in population_rows)
    verification = json.loads((directory / "verification.json").read_text(encoding="utf-8"))
    assert verification["evidence_level"] == "E3"
    assert verification["experimental_validation"] is False
    assert verification["production_model_release"] == "not_released"
    with pytest.raises(FileExistsError):
        generate_pilot_dataset(
            DEFAULT_CONFIG,
            run_id="0123456789ab",
            layers=("core_aligned_23state",),
            max_cases_per_layer=1,
            output_root_override=output_base,
        )


@pytest.mark.local_reports
@pytest.mark.local_raw_data
def test_pilot_generator_single_eedf_case_uses_public_ar1_layer(tmp_path: Path) -> None:
    output_base = tmp_path / "runs"
    result = generate_pilot_dataset(
        DEFAULT_CONFIG,
        run_id="abcdef012345",
        layers=("eedf_shape_public_ar1",),
        max_cases_per_layer=1,
        output_root_override=output_base,
    )
    assert result["case_count"] == 1
    assert result["eedf_public_binding_count"] == 12
    directory = output_base / "abcdef012345"
    spectra = np.load(directory / "spectra.npz")
    assert spectra["eedf_spectral_density_W_m2_sr_m"].shape == (
        1, spectra["eedf_wavelength_m"].size,
    )
    observations = np.load(directory / "instrument_observations.npz")
    assert observations["eedf_expected_counts"].shape == (1, 128)
    assert np.all(np.isfinite(observations["eedf_expected_counts"]))
    assert float(np.max(observations["eedf_expected_counts"])) > 0.0
    with (directory / "line_radiances.csv").open(encoding="utf-8") as stream:
        line_rows = list(csv.DictReader(stream))
    assert len(line_rows) == 29
