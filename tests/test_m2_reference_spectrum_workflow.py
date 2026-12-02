"""Saved reference populations connect to spectra without a kinetic replay."""

import json
from importlib import import_module

import numpy as np
import pytest
import yaml
from test_m2_population_spectrum import settings, simulate
from test_reduced_cr import _atomic_snapshot

from arspectwin.atomic import write_atomic_snapshot_yaml
from arspectwin.atomic.io import file_sha256


def workflow():
    return import_module("workflows.build_m2_reference_spectra_checked")


def inputs(tmp_path):
    raw = tmp_path / "cross-sections.txt"
    text = "DATABASE: test database\n"
    for state, threshold in (("4s", 1.0), ("4p", 2.0)):
        text += (
            f"EXCITATION\nAr -> Ar({state})\n{threshold}\n-----\n{threshold} 0\n100 1e-20\n-----\n"
        )
    raw.write_text(text, encoding="utf-8")
    atomic = tmp_path / "atomic.yaml"
    write_atomic_snapshot_yaml(_atomic_snapshot(), atomic)
    metadata = tmp_path / "source.yaml"
    metadata.write_text(
        yaml.safe_dump(
            dict(
                source=dict(database="test", retrieval_date="2026-09-11"),
                raw_artifact=dict(sha256=file_sha256(raw).removeprefix("sha256:")),
                rights=dict(redistribution_allowed=False),
                review_status="synthetic_only",
            )
        ),
        encoding="utf-8",
    )
    rates = tmp_path / "rates"
    import_module("workflows.build_m2_electron_reference").build(
        raw, atomic, metadata, rates, temperatures_eV=(3.0,)
    )
    network = tmp_path / "network"
    import_module("workflows.build_m2_maxwellian_network").build(
        rates, atomic, network, temperatures_eV=(3.0,), densities_m3=(1e16,)
    )
    config = tmp_path / "spectrum.yaml"
    config.write_text(
        yaml.safe_dump(settings(ground_state_id="ar-i-ground").model_dump(mode="json")),
        encoding="utf-8",
    )
    return network, atomic, config


def test_saved_population_spectrum_bundle_has_no_new_population_solves(tmp_path):
    network, atomic, config = inputs(tmp_path)
    before = {p.name: p.read_bytes() for p in network.iterdir()}
    out = tmp_path / "spectra"
    result = workflow().build(network, atomic, config, out)
    assert result["status"] == "completed"
    assert result["new_CR_solves"] == 0
    assert result["completed_spectra"] == 1
    assert result["instrument_forward_calls"] == 1
    assert result["random_noise_draws"] == 0
    saved = json.loads((out / "spectrum-reference.json").read_text(encoding="utf-8"))
    assert saved["complete_physical_4s_closure"] is False
    assert saved["photon_energy_convention"] == "atomic_level_difference"
    assert saved["cases"][0]["relative_line_integral_error"] < 1e-10
    with np.load(out / "spectra.npz", allow_pickle=False) as z:
        assert z["expected_linear_counts"].shape == (1, 64)
        assert z["integrated_line_radiance_W_m2_sr"].shape == (1, 1)
    assert (out / "spectra.png").is_file()
    assert (out / "pixel-spectra.csv").is_file()
    assert {p.name: p.read_bytes() for p in network.iterdir()} == before
    with pytest.raises(FileExistsError):
        workflow().build(network, atomic, config, out)
    (out / "line-radiances.csv").write_text("tampered", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        workflow().inspect(out)


def test_changed_population_source_rejected_before_spectrum_writes(tmp_path):
    network, atomic, config = inputs(tmp_path)
    (network / "network-arrays.npz").write_bytes(b"tampered")
    with pytest.raises(ValueError):
        workflow().build(network, atomic, config, tmp_path / "absent")
    assert not (tmp_path / "absent").exists()


def test_new_spectrum_cannot_be_nested_in_sealed_population_output(tmp_path):
    network, atomic, config = inputs(tmp_path)
    with pytest.raises(ValueError):
        workflow().build(network, atomic, config, network / "child")
    assert not (network / "child").exists()


def test_sparse_pixel_zoom_does_not_destroy_valid_reference_plot(tmp_path):
    request = settings()
    request = request.model_copy(
        update={"instrument": request.instrument.model_copy(update={"pixel_count": 2})}
    )
    result = simulate(request)
    workflow()._plot(
        tmp_path,
        [result],
        [dict(electron_density_m3=1e16, electron_temperature_eV=3.0)],
        _atomic_snapshot().transitions,
        request,
    )
    assert (tmp_path / "spectra.png").is_file()
