"""Declared synthetic matrix, separated recovery request and retained failures."""

from types import SimpleNamespace

import numpy as np
import pytest

from arspectwin.infer import m1_velocity_closure_run as runner
from arspectwin.instrument import build_generic_silicon_oes_model
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json


def config(tmp_path, monkeypatch):
    marker = tmp_path / "software-metadata.txt"
    marker.write_text("software-only fixture", encoding="utf-8")
    lo, hi = [14000, 5e9, 2e-11, 15000, -0.15, -0.25], [21000, 2e10, 3.5e-11, 45000, 0.15, 0.35]
    domains = {}
    for mode in ("constant_wavelength", "constant_velocity"):
        lower, upper = lo.copy(), hi.copy()
        if mode == "constant_velocity":
            lower[2], upper[2] = 6000, 12000
        domains[mode] = dict(
            mode=mode,
            lower_parameters_SI=lower,
            upper_parameters_SI=upper,
            initial_support_fractions=[0.25, 0.5, 0.75],
            boundary_coordinate_tolerance=1e-4,
            inter_start_coordinate_tolerance=0.1,
        )
    monkeypatch.setattr(
        runner,
        "parent_metadata",
        lambda *args: dict(
            source_bindings=[pin(marker)],
            task_directory=str(tmp_path / "old-task"),
            domains=domains,
            fit_wavelength_bounds_m=[650e-9, 950e-9],
            source_grid_points=360001,
            relative_l2_tolerance=1e-3,
            active_max_relative_tolerance=7e-3,
        ),
    )
    path = tmp_path / "config.yaml"
    path.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                study_id="software-test",
                parent_recovery_directory=str(tmp_path / "parent"),
                source_state=dict(
                    excitation_temperature_K=16500,
                    total_upper_column_density_m2=1.1e10,
                    source_background_amplitude_W_m2_sr_m=30000,
                    response_tilt_fraction=0.04,
                    background_slope_fraction=0.1,
                ),
                velocity_sigmas_m_s=[8000, 9500, 11000],
                exposure_s=0.1,
                display_pivot_wavelength_m=800e-9,
                max_nfev=120,
                max_forward_calls_per_attempt=400,
            )
        )
    )
    return path


def test_preparation_declares_all_control_pairs_and_budget_without_science(tmp_path, monkeypatch):
    path = config(tmp_path, monkeypatch)
    root = runner.prepare_closure(path, tmp_path / "out")
    spec = read_json(root / runner.INPUTS)
    assert runner.inspect_closure(root)["status"] == "prepared"
    assert len(spec["generation_rows"]) == 3 and len(spec["slots"]) == 12
    assert sum(len(s["attempts"]) for s in spec["slots"]) == 36
    assert spec["budget"]["optimizer_attempts_upper_bound"] == 36
    assert spec["budget"]["optimization_forward_calls_upper_bound"] == 14400
    assert spec["budget"]["generation_cpu_propagations_upper_bound"] == 3
    assert spec["budget"]["endpoint_cpu_propagations_upper_bound"] == 12
    request = runner.recovery_request(root, spec)
    assert not {"source_state", "velocity_sigmas_m_s", "generation_rows", "truth"} & set(request)
    assert request["domains"] == spec["domains"]


def test_failed_run_retains_every_branch_and_start_no_resume(tmp_path, monkeypatch):
    path = config(tmp_path, monkeypatch)
    root = runner.prepare_closure(path, tmp_path / "out")

    def fail(*args):
        raise RuntimeError("deliberate software failure")

    monkeypatch.setattr(runner, "execute_closure", fail)
    with pytest.raises(RuntimeError, match="deliberate"):
        runner.run_closure(root)
    result = read_json(root / runner.RESULT)
    assert runner.inspect_closure(root)["status"] == "failed"
    assert len(result["slots"]) == 12 and all(
        s["status"] == "study_failed" for s in result["slots"]
    )
    assert all(a["status"] == "study_failed" for s in result["slots"] for a in s["attempts"])
    assert all(g["status"] == "study_failed" for g in result["generation_rows"])
    with pytest.raises(ValueError, match="once"):
        runner.run_closure(root)


def test_drift_rejected_before_science(tmp_path, monkeypatch):
    path = config(tmp_path, monkeypatch)
    root = runner.prepare_closure(path, tmp_path / "out")
    (tmp_path / "software-metadata.txt").write_text("changed", encoding="utf-8")
    called = []
    monkeypatch.setattr(runner, "execute_closure", lambda *args: called.append(True))
    with pytest.raises(ValueError):
        runner.run_closure(root)
    assert not called and runner.inspect_closure(root)["status"] == "failed"


@pytest.mark.parametrize(
    "update",
    [
        dict(velocity_sigmas_m_s=[9500, 8000]),
        dict(velocity_sigmas_m_s=[0]),
        dict(exposure_s=0),
        dict(resume=True),
        dict(display_pivot_wavelength_m=0),
        dict(max_forward_calls_per_attempt=0),
        dict(velocity_sigmas_m_s=[13000]),
    ],
)
def test_bad_config_or_outside_support_rejected_before_output(tmp_path, monkeypatch, update):
    path = config(tmp_path, monkeypatch)
    path.write_bytes(canonical(read_json(path) | update))
    with pytest.raises(ValueError):
        runner.prepare_closure(path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_independent_directory_and_inventory_enforced(tmp_path, monkeypatch):
    path = config(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="independent"):
        runner.prepare_closure(path, tmp_path / "old-task/child")
    root = runner.prepare_closure(path, tmp_path / "out")
    with pytest.raises(FileExistsError):
        runner.prepare_closure(path, root)
    (root / "unexpected.txt").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        runner.inspect_closure(root)


def recovery_fixture(tmp_path, monkeypatch):
    path = config(tmp_path, monkeypatch)
    root = runner.prepare_closure(path, tmp_path / "out")
    spec = read_json(root / runner.INPUTS)
    model = build_generic_silicon_oes_model(
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1e8,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=0.1,
        read_noise_std_counts=3.0,
        full_well_counts=65535,
        wavelength_min_m=200e-9,
        wavelength_max_m=1100e-9,
        pixel_count=32,
    )
    geometry = (model.pixel_centers_m >= 650e-9) & (model.pixel_centers_m < 950e-9)
    packet = SimpleNamespace(
        manifest=SimpleNamespace(
            wavelength_medium=model.wavelength_medium.value,
            records=[SimpleNamespace(status="ready", error_message=None) for _ in range(6)],
        ),
        arrays=dict(
            pixel_centers_m=model.pixel_centers_m.copy(),
            pixel_edges_m=model.pixel_edges_m.copy(),
            observed_counts=np.full((6, 32), 10.0),
            sigma_counts=np.ones((6, 32)),
            usable_mask=np.broadcast_to(geometry, (6, 32)).copy(),
            exposure_s=np.full(6, 0.1),
        ),
    )
    monkeypatch.setattr(runner.inputs, "load_observation_packet", lambda *args: packet)
    backend = SimpleNamespace(model=model, line_centers_m=np.array([]))
    return root, spec, packet, backend


def test_partial_fit_failure_keeps_all_declared_starts_and_does_not_read_generation(
    tmp_path, monkeypatch
):
    root, spec, _, backend = recovery_fixture(tmp_path, monkeypatch)

    def partial_failure(*args, trace, **kwargs):
        trace.update(
            forward_calls=1,
            attempts=[dict(attempt_index=0, status="numerical_failed", forward_calls=1)],
        )
        raise RuntimeError("deliberate partial software failure")

    def forbidden_read(*args):
        raise AssertionError("fitter cannot read generation metadata")

    monkeypatch.setattr(runner, "fit_width_law_observation", partial_failure)
    monkeypatch.setattr(runner, "read_json", forbidden_read)
    state = dict(optimization_forward_calls=0, optimizer_attempts=0, endpoint_cpu_propagations=0)
    runner.recover_packet(
        runner.recovery_request(root, spec),
        backend,
        np.array([]),
        spec["slots"],
        state,
        1e-3,
        lambda values: None,
    )
    assert state["optimization_forward_calls"] == state["optimizer_attempts"] == 12
    assert all(len(s["attempts"]) == 3 and s["status"] == "slot_failed" for s in spec["slots"])
    assert all(s["attempts"][1]["status"] == "slot_failed" for s in spec["slots"])


@pytest.mark.parametrize("change", ["medium", "edges", "mask"])
def test_recovery_requires_original_native_geometry(tmp_path, monkeypatch, change):
    root, spec, packet, backend = recovery_fixture(tmp_path, monkeypatch)
    if change == "medium":
        packet.manifest.wavelength_medium = (
            "vacuum" if backend.model.wavelength_medium.value == "air" else "air"
        )
    elif change == "edges":
        packet.arrays["pixel_edges_m"][0] *= 0.999
    else:
        packet.arrays["usable_mask"][0, 0] = True
    state = dict(optimization_forward_calls=0, optimizer_attempts=0, endpoint_cpu_propagations=0)
    with pytest.raises(ValueError, match="geometry"):
        runner.recover_packet(
            runner.recovery_request(root, spec),
            backend,
            np.array([]),
            spec["slots"],
            state,
            1e-3,
            lambda values: None,
        )
