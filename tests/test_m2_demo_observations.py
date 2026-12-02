"""Observation extraction never consumes simulated truth or expectation arrays."""

from copy import deepcopy

import numpy as np
import pytest

from arspectwin.infer.m2_demo_observations import (
    extract_observed_frames,
    require_matching_spectrum_contract,
)
from arspectwin.infer.m2_multiexposure_library import rank_multiexposure_counts
from arspectwin.learn.m1_frozen_predictor import digest, pin
from arspectwin.platform.m1_native_jobs import atomic_json
from tests.test_adjacent_pixel_preview import model
from workflows.retrieve_m2_simulation_demo import checked_library, retrieve


def fixture():
    instrument = model()
    counts = np.ones((2, instrument.pixel_centers_m.size)) * 5
    return instrument, dict(
        noisy_ADC_counts=counts,
        exposures_s=np.array([0.02, 0.2]),
        pixel_centers_m=instrument.pixel_centers_m.copy(),
    )


def test_only_three_observational_arrays_accessed_and_input_not_modified():
    instrument, values = fixture()

    class ObservedOnly(dict):
        def __getitem__(self, key):
            assert key in {"noisy_ADC_counts", "exposures_s", "pixel_centers_m"}
            return super().__getitem__(key)

    values.update(
        expected_linear_counts=object(), population_fraction=object(), temperature_eV=object()
    )
    result = extract_observed_frames(ObservedOnly(values), instrument, instrument.pixel_centers_m)
    np.testing.assert_array_equal(result.observed_counts, values["noisy_ADC_counts"])
    assert not result.observed_counts.flags.writeable
    assert result.valid_mask.all()
    assert values["noisy_ADC_counts"].flags.writeable


@pytest.mark.parametrize(
    "field,value",
    [
        ("exposures_s", [0, 0.2]),
        ("exposures_s", [0.2]),
        ("pixel_centers_m", np.ones(1800)),
        ("noisy_ADC_counts", np.ones((3, 1800))),
        ("noisy_ADC_counts", np.full((2, 1800), np.nan)),
    ],
)
def test_bad_time_coordinate_and_frame_contract_rejected(field, value):
    instrument, arrays = fixture()
    arrays[field] = value
    with pytest.raises(ValueError):
        extract_observed_frames(arrays, instrument, instrument.pixel_centers_m)


def test_explicit_mask_and_exposure_only_instrument_difference():
    instrument, arrays = fixture()
    mask = np.ones((2, 1800), dtype=bool)
    mask[:, 0] = False
    result = extract_observed_frames(
        arrays, instrument, instrument.pixel_centers_m, valid_mask=mask
    )
    assert not result.valid_mask[:, 0].any()
    with pytest.raises(ValueError):
        extract_observed_frames(
            arrays, instrument, instrument.pixel_centers_m, valid_mask=mask.astype(int)
        )
    reference = dict(
        gaussian_sigma_nm=0.02, instrument=dict(exposure_s=0.1, read_noise_std_counts=3)
    )
    other = deepcopy(reference)
    other["instrument"]["exposure_s"] = 0.2
    require_matching_spectrum_contract(other, reference)
    other["instrument"]["read_noise_std_counts"] = 4
    with pytest.raises(ValueError, match="spectrum contract"):
        require_matching_spectrum_contract(other, reference)


def test_extracted_frames_give_same_original_ranking():
    instrument, arrays = fixture()
    frames = extract_observed_frames(arrays, instrument, instrument.pixel_centers_m)
    rates = np.stack([np.ones(1800), np.linspace(1, 2, 1800)])
    aperture = np.arange(1800) < 20
    adapted = rank_multiexposure_counts(
        frames.observed_counts,
        frames.exposures_s,
        rates,
        ("a", "b"),
        instrument,
        aperture,
        valid_mask=frames.valid_mask,
    )
    direct = rank_multiexposure_counts(
        arrays["noisy_ADC_counts"], arrays["exposures_s"], rates, ("a", "b"), instrument, aperture
    )
    assert adapted == direct


def miniature_library(tmp_path):
    library = tmp_path / "library"
    library.mkdir()
    payload = library / "array.npz"
    payload.write_bytes(b"template bytes")
    source = tmp_path / "source.txt"
    source.write_text("parent", encoding="utf-8")
    value = dict(
        status="completed",
        output_hashes={payload.name: pin(payload)["sha256"]},
        source_bindings=[pin(source)],
    )
    value["content_sha256"] = digest(value)
    atomic_json(library / "full-library.manifest.json", value)
    return library, source


@pytest.mark.parametrize("change", ["extra_output", "changed_output", "changed_source"])
def test_library_provenance_rejects_changes(tmp_path, change):
    library, source = miniature_library(tmp_path)
    checked_library(library)
    if change == "extra_output":
        (library / "extra.txt").write_text("extra", encoding="utf-8")
    elif change == "changed_output":
        (library / "array.npz").write_bytes(b"changed")
    else:
        source.write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError):
        checked_library(library)


def test_existing_output_rejected_before_loading_inputs(tmp_path):
    output = tmp_path / "existing"
    output.mkdir()
    sentinel = output / "keep.txt"
    sentinel.write_bytes(b"unchanged")
    with pytest.raises(FileExistsError, match="no overwrite"):
        retrieve(tmp_path / "missing", output, tmp_path / "lib", tmp_path / "ap.npz")
    assert sentinel.read_bytes() == b"unchanged"


def test_paths_checked_before_resolution(tmp_path, monkeypatch):
    calls = []

    def reject(path):
        calls.append(path)
        raise ValueError("link rejected")

    monkeypatch.setattr("workflows.retrieve_m2_simulation_demo.no_links", reject)
    with pytest.raises(ValueError, match="link rejected"):
        retrieve(tmp_path / "job", tmp_path / "output")
    assert calls == [(tmp_path / "job").absolute()]
