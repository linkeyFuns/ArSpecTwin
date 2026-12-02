"""Finite reference assembly reuses sealed rates; no external solver or old replay."""

import json
from importlib import import_module

import numpy as np
import pytest
from test_electron_reference_workflow import files


def workflow():
    return import_module("workflows.build_m2_maxwellian_network")


def parent(tmp_path):
    raw, atomic, metadata = files(tmp_path)
    source = tmp_path / "rates"
    import_module("workflows.build_m2_electron_reference").build(
        raw,
        atomic,
        metadata,
        source,
        temperatures_eV=(1.0, 3.0, 5.0),
    )
    return source, atomic


def test_actual_matrix_and_reference_population_bundle_preserves_parent(tmp_path):
    source, atomic = parent(tmp_path)
    before = {p.name: p.read_bytes() for p in source.iterdir()}
    out = tmp_path / "network"
    result = workflow().build(source, atomic, out, temperatures_eV=(3.0,), densities_m3=(1e16,))
    assert result["status"] == "completed"
    assert result["reference_population_solves"] == 2
    saved = json.loads((out / "network-reference.json").read_text(encoding="utf-8"))
    assert saved["distribution_model"] == "Maxwellian"
    assert saved["gap_convention"] == "atomic_energy_relative_to_ground_zero"
    assert saved["complete_physical_4s_closure"] is False
    assert saved["spectrum_generated"] is False
    assert saved["cases"][0]["pure_collision_boltzmann_max_relative_error"] < 1e-10
    with np.load(out / "network-arrays.npz", allow_pickle=False) as z:
        assert z["matrix_s"].shape == (1, 2, 2)
        assert np.allclose(z["population_fraction"].sum(axis=1), 1.0, rtol=0, atol=1e-12)
    assert {p.name: p.read_bytes() for p in source.iterdir()} == before
    assert (out / "network-reference.png").is_file()
    assert (out / "processes.csv").is_file()
    with pytest.raises(FileExistsError):
        workflow().build(source, atomic, out)
    (out / "processes.csv").write_text("tampered", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        workflow().inspect(out)


def test_rate_source_drift_rejected_without_creating_network(tmp_path):
    source, atomic = parent(tmp_path)
    (source / "reference-rates.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        workflow().build(source, atomic, tmp_path / "absent")
    assert not (tmp_path / "absent").exists()


def test_missing_exact_temperature_is_not_silently_interpolated(tmp_path):
    source, atomic = parent(tmp_path)
    with pytest.raises(ValueError, match="temperature"):
        workflow().build(source, atomic, tmp_path / "absent", temperatures_eV=(2.0,))
    assert not (tmp_path / "absent").exists()


def test_nested_output_cannot_invalidate_sealed_parent(tmp_path):
    source, atomic = parent(tmp_path)
    with pytest.raises(ValueError):
        workflow().build(source, atomic, source / "child")
    assert not (source / "child").exists()
