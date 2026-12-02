"""Fair frame selection and amplitude-independent shape display contracts."""

import numpy as np
import pytest

from arspectwin.simulate.m2_simulation_demo import SimulationDemoConfig
from workflows.build_m2_temperature_demo_comparison import normalize_shapes, select_frame


def config(**changes):
    values = dict(
        schema_version="1.0.0",
        temperature_eV=3.0,
        electron_density_m3=1e16,
        beta_1s4=0.01,
        beta_1s2=0.1,
        onset_policy="clipped_table",
        exposures_s=[0.01, 0.1, 1.0],
        noise_seed=20261024,
    )
    values.update(changes)
    return SimulationDemoConfig.model_validate(values)


def target():
    return config(temperature_eV=1.0, exposures_s=[0.1], noise_seed=20261025)


def test_saved_frame_reused_only_at_same_effective_conditions_and_seed():
    assert select_frame(config(), target()) == 1
    assert select_frame(target(), target()) == 0


@pytest.mark.parametrize(
    "changes",
    [
        dict(electron_density_m3=2e16),
        dict(beta_1s4=0.02),
        dict(beta_1s2=0.2),
        dict(onset_policy="zero_onset"),
        dict(exposures_s=[0.01, 1]),
        dict(noise_seed=20261023),
        dict(exposures_s=[0.1, 0.1]),
    ],
)
def test_mismatched_or_ambiguous_comparison_conditions_fail(changes):
    with pytest.raises(ValueError):
        select_frame(config(**changes), target())


def test_normalization_removes_only_amplitude_and_keeps_source_units():
    spectra = np.array([[1.0, 3.0, 2.0], [5.0, 15.0, 10.0]])
    pixels = normalize_shapes(spectra)
    np.testing.assert_allclose(pixels, [[1 / 6, 3 / 6, 2 / 6]] * 2)
    wavelength_m = np.array([1.0, 2.0, 4.0]) * 1e-9
    source = normalize_shapes(spectra, wavelength_m)
    np.testing.assert_allclose(source[0], source[1])
    np.testing.assert_allclose(np.trapezoid(source, wavelength_m, axis=1), [1, 1])


@pytest.mark.parametrize(
    "values,grid",
    [
        (np.zeros((2, 3)), None),
        (np.array([[1, -1, 2]]), None),
        (np.array([[1, np.nan, 2]]), None),
        (np.ones(3), None),
        (np.ones((1, 3)), np.array([1, 1, 2])),
        (np.ones((1, 3)), np.array([1, 2])),
    ],
)
def test_invalid_shapes_or_coordinates_are_not_repaired(values, grid):
    with pytest.raises(ValueError):
        normalize_shapes(values, grid)


def test_demo_reader_rejects_changed_output(tmp_path):
    import json

    from arspectwin.learn.m1_frozen_predictor import digest, pin
    from workflows.build_m2_temperature_demo_comparison import read_case

    np.savez(tmp_path / "spectra.npz", sample=np.array([1.0]))
    (tmp_path / "request.snapshot.json").write_text("{}", encoding="utf-8")
    manifest = dict(
        status="completed",
        source_bindings=[],
        output_hashes={p.name: pin(p)["sha256"] for p in tmp_path.iterdir()},
    )
    manifest["content_sha256"] = digest(manifest)
    (tmp_path / "demo.manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert read_case(tmp_path)["arrays"]["sample"][0] == 1
    (tmp_path / "request.snapshot.json").write_text('{"changed":true}', encoding="utf-8")
    with pytest.raises(ValueError, match="output changed"):
        read_case(tmp_path)


def test_comparison_rejects_existing_output_before_running_any_demo(tmp_path):
    from workflows.build_m2_temperature_demo_comparison import build

    output = tmp_path / "result"
    output.mkdir()
    marker = output / "keep.txt"
    marker.write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError):
        build(output)
    assert list(output.iterdir()) == [marker]


def cases():
    records = []
    for temperature in (1.0, 2.0, 3.0, 4.0, 5.0):
        c = config(temperature_eV=temperature, exposures_s=[0.1], noise_seed=20261025)
        records.append(
            dict(
                snapshot=dict(
                    demo_config=c.model_dump(mode="json"),
                    spectrum_request=dict(instrument=dict(dark_rate_counts_s=0.2)),
                ),
                arrays=dict(
                    state_ids=np.array(["g", "e"]),
                    transition_ids=np.array(["line"]),
                    source_wavelength_m=np.array([1.0, 2.0, 3.0]) * 1e-9,
                    pixel_centers_m=np.array([1.0, 2.0, 3.0]) * 1e-9,
                    exposures_s=np.array([0.1]),
                    population_fraction=np.array([0.9, 0.1]),
                    source_spectral_density_W_m2_sr_m=np.array([1.0, 3.0, 2.0]) * temperature,
                    line_radiance_W_m2_sr=np.array([6.0]) * temperature,
                    expected_linear_counts=np.array([[1.0, 3.0, 2.0]]) * temperature + 0.02,
                    noisy_ADC_counts=np.array([[1.0, 3.0, 2.0]]) * temperature,
                    nominal_saturated_mask=np.zeros((1, 3), dtype=bool),
                    noisy_saturated_mask=np.zeros((1, 3), dtype=bool),
                ),
            )
        )
    return records


def test_collection_uses_common_grid_and_removes_dark_before_normalizing():
    from workflows.build_m2_temperature_demo_comparison import collect_cases

    result = collect_cases(cases(), target())
    np.testing.assert_allclose(
        result["arrays"]["pixel_signal_unit_sum"], np.array([[1 / 6, 3 / 6, 2 / 6]] * 5)
    )
    assert len(result["rows"]) == 5


@pytest.mark.parametrize("problem", ["instrument", "grid", "exposure", "temperature"])
def test_collection_refuses_incomparable_cases(problem):
    from workflows.build_m2_temperature_demo_comparison import collect_cases

    records = cases()
    if problem == "instrument":
        records[1]["snapshot"]["spectrum_request"]["instrument"]["dark_rate_counts_s"] = 0.3
    elif problem == "grid":
        records[1]["arrays"]["pixel_centers_m"] *= 1.1
    elif problem == "exposure":
        records[1]["arrays"]["exposures_s"] *= 2
    else:
        records[1]["snapshot"]["demo_config"]["temperature_eV"] = 3.0
    with pytest.raises(ValueError):
        collect_cases(records, target())
