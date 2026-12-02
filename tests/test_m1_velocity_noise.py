"""Paired detector draws, truth-free requests and failure-preserving summaries."""

from types import SimpleNamespace

import numpy as np
import pytest

from arspectwin.infer import m1_velocity_noise_run as runner
from arspectwin.instrument import build_generic_silicon_oes_model
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json


def model():
    return build_generic_silicon_oes_model(
        exposure_s=0.1,
        conversion_counts_m2_sr_per_joule=1e8,
        ilsf_fwhm_m=0.1e-9,
        dark_rate_counts_s=0.1,
        read_noise_std_counts=3.0,
        full_well_counts=65535,
        wavelength_min_m=650e-9,
        wavelength_max_m=950e-9,
        pixel_count=16,
    )


def config(tmp_path, monkeypatch):
    marker = tmp_path / "software.txt"
    marker.write_text("synthetic software fixture", encoding="utf-8")
    domains = {}
    for mode in runner.MODES:
        lo = [14000, 5e9, 2e-11, 15000, -0.15, -0.25]
        hi = [21000, 2e10, 3.5e-11, 45000, 0.15, 0.35]
        if mode == "constant_velocity":
            lo[2], hi[2] = 6000, 12000
        domains[mode] = dict(
            mode=mode,
            lower_parameters_SI=lo,
            upper_parameters_SI=hi,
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
            observation_directory=str(tmp_path / "parent/observations"),
            fit_wavelength_bounds_m=[650e-9, 950e-9],
            source_grid_points=360001,
            relative_l2_tolerance=1e-3,
            active_max_relative_tolerance=7e-3,
            display_pivot_wavelength_m=800e-9,
        ),
    )
    path = tmp_path / "config.yaml"
    path.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                study_id="software-noise",
                parent_closure_directory=str(tmp_path / "parent"),
                source_observation_indices=[0, 2, 4],
                seeds=[20261005, 20261006],
                replicates_per_seed=3,
                noise_mode="shot_read",
                max_nfev=120,
                max_forward_calls_per_attempt=400,
            )
        )
    )
    return path


def test_preparation_matrix_and_truth_free_request(tmp_path, monkeypatch):
    root = runner.prepare_noise(config(tmp_path, monkeypatch), tmp_path / "out")
    spec = read_json(root / runner.INPUTS)
    assert len(spec["draws"]) == 18 and len(spec["slots"]) == 36
    assert sum(s["endpoint_CPU_selected"] for s in spec["slots"]) == 6
    assert spec["budget"]["optimization_forward_calls_upper_bound"] == 43200
    assert spec["budget"]["noise_draws_upper_bound"] == 18
    assert runner.inspect_noise(root)["noise_draws"] == 0
    request = runner.recovery_request(root, spec)
    assert not {"seeds", "draws", "source_observation_indices", "truth", "source_state"} & set(
        request
    )
    assert all(s["observation_index"] == i // 2 for i, s in enumerate(spec["slots"]))


@pytest.mark.parametrize(
    "update",
    [
        dict(seeds=[1, 1]),
        dict(seeds=[-1]),
        dict(replicates_per_seed=0),
        dict(source_observation_indices=[2, 0]),
        dict(noise_mode="invented"),
        dict(resume=True),
        dict(max_nfev=0),
    ],
)
def test_bad_config_rejected_before_output(tmp_path, monkeypatch, update):
    path = config(tmp_path, monkeypatch)
    path.write_bytes(canonical(read_json(path) | update))
    with pytest.raises(ValueError):
        runner.prepare_noise(path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_once_failure_retains_all_draws_branches_starts(tmp_path, monkeypatch):
    root = runner.prepare_noise(config(tmp_path, monkeypatch), tmp_path / "out")

    def fail(*args):
        raise RuntimeError("deliberate fixture failure")

    monkeypatch.setattr(runner, "execute_noise", fail)
    with pytest.raises(RuntimeError, match="deliberate"):
        runner.run_noise(root)
    result = read_json(root / runner.RESULT)
    assert all(d["status"] == "study_failed" for d in result["draws"])
    assert all(s["status"] == "study_failed" for s in result["slots"])
    assert all(a["status"] == "study_failed" for s in result["slots"] for a in s["attempts"])
    assert runner.inspect_noise(root)["status"] == "failed"
    with pytest.raises(ValueError, match="once"):
        runner.run_noise(root)


def test_drift_prevents_science(tmp_path, monkeypatch):
    root = runner.prepare_noise(config(tmp_path, monkeypatch), tmp_path / "out")
    (tmp_path / "software.txt").write_text("changed", encoding="utf-8")
    calls = []
    monkeypatch.setattr(runner, "execute_noise", lambda *args: calls.append(True))
    with pytest.raises(ValueError):
        runner.run_noise(root)
    assert not calls


def test_sampling_reproducible_independent_substreams_and_off_ablation():
    mean = np.full(16, 900.0)
    mask = np.ones(16, dtype=bool)
    trace = {}
    a, status, error = runner.sample_saved_expectation(
        mean, model(), mask, "shot_read", [7, 0, 0], trace
    )
    b, _, _ = runner.sample_saved_expectation(mean, model(), mask, "shot_read", [7, 0, 0], {})
    c, _, _ = runner.sample_saved_expectation(mean, model(), mask, "shot_read", [7, 0, 1], {})
    assert status == "ready" and error is None and trace["noise_draws"] == 1
    np.testing.assert_array_equal(a, b)
    assert not np.array_equal(a, c)
    off_trace = {}
    off, status, _ = runner.sample_saved_expectation(
        mean, model(), mask, "off", [7, 0, 0], off_trace
    )
    np.testing.assert_array_equal(off, mean)
    assert status == "ready" and off_trace.get("noise_draws", 0) == 0


def test_saturation_blocks_draw_without_dropping_pixels(monkeypatch):
    mask = np.ones(16, dtype=bool)
    mask[0] = False
    sampled = np.ones(16)
    sampled[1] = 65535
    monkeypatch.setattr(runner, "sample_m1_detector_counts", lambda *args: sampled.copy())
    y, status, error = runner.sample_saved_expectation(
        np.ones(16), model(), mask, "shot_read", [1, 0, 0], {}
    )
    assert status == "saturation_blocked" and "saturation" in error
    assert y[1] == 65535 and mask[1]
    sampled[1], sampled[0] = 1, 65535
    assert (
        runner.sample_saved_expectation(np.ones(16), model(), mask, "shot_read", [1, 0, 0], {})[1]
        == "ready"
    )


def test_summary_keeps_boundary_and_failed_denominators():
    draws = [dict(point_index=0, observation_index=i, status="ready") for i in range(3)]
    slots = []
    for i in range(3):
        for mode in runner.MODES:
            status = ["converged", "boundary_limited", "slot_failed"][i]
            slots.append(
                dict(
                    point_index=0,
                    observation_index=i,
                    mode=mode,
                    status=status,
                    fit_status=status,
                    boundary_indices=[2] if i == 1 else [],
                    parameters_SI=None if i == 2 else [1, 1, 8100 + i * 100, 1, 0, 0],
                    chi_square=None if i == 2 else 10 + (mode == "constant_wavelength"),
                    synthetic_score=None if i == 2 else dict(common_absolute_errors_SI=[0] * 6),
                )
            )
    result = runner.summarize_noise(
        draws, slots, [dict(point_index=0, parameters_velocity_SI=[1, 1, 8000, 1, 0, 0])]
    )
    v = result["points"][0]["constant_velocity"]
    assert v["declared_slots"] == 3 and v["finite_estimates"] == 2 and v["interior_converged"] == 1
    assert v["boundary_slots"] == 1 and v["velocity_bias_m_s"] == 150
    assert v["velocity_sample_sd_m_s"] == pytest.approx(70.71067811865476)
    assert result["points"][0]["paired_finite_costs"] == 2
    assert result["points"][0]["missing_pairs"] == 1
    assert result["points"][0]["wavelength_minus_velocity_chi_square"] == [1, 1]


def test_blocked_packet_never_enters_fit_or_cpu(tmp_path, monkeypatch):
    root = runner.prepare_noise(config(tmp_path, monkeypatch), tmp_path / "out")
    spec = read_json(root / runner.INPUTS)
    m = model()
    packet = SimpleNamespace(
        manifest=SimpleNamespace(
            wavelength_medium="air",
            records=[
                SimpleNamespace(status="blocked", error_message="retained fixture block")
                for _ in spec["draws"]
            ],
        ),
        arrays=dict(
            pixel_centers_m=m.pixel_centers_m,
            pixel_edges_m=m.pixel_edges_m,
            observed_counts=np.zeros((18, 16)),
            sigma_counts=np.ones((18, 16)),
            usable_mask=np.ones((18, 16), dtype=bool),
            exposure_s=np.full(18, 0.1),
        ),
    )
    monkeypatch.setattr(runner.inputs, "load_observation_packet", lambda *args: packet)

    def forbidden(*args, **kwargs):
        raise AssertionError("blocked source must not compute")

    monkeypatch.setattr(runner, "fit_width_law_observation", forbidden)
    monkeypatch.setattr(runner, "cpu_total_counts", forbidden)
    state = runner.inspect_noise(root)
    arrays = runner.recover_noise_packet(
        runner.recovery_request(root, spec),
        SimpleNamespace(model=m),
        np.arange(7),
        spec["slots"],
        state,
        1e-3,
        lambda *args: None,
    )
    assert arrays["fitted_counts"].shape == (36, 16)
    assert all(s["status"] == "source_blocked" for s in spec["slots"])
    assert state["optimization_forward_calls"] == state["endpoint_cpu_propagations"] == 0


def ready_packet(tmp_path, monkeypatch):
    root = runner.prepare_noise(config(tmp_path, monkeypatch), tmp_path / "out")
    spec = read_json(root / runner.INPUTS)
    m = model()
    packet = SimpleNamespace(
        manifest=SimpleNamespace(
            wavelength_medium="air",
            records=[SimpleNamespace(status="ready", error_message=None) for _ in spec["draws"]],
        ),
        arrays=dict(
            pixel_centers_m=m.pixel_centers_m,
            pixel_edges_m=m.pixel_edges_m,
            observed_counts=np.full((18, 16), 5.0),
            sigma_counts=np.ones((18, 16)),
            usable_mask=np.ones((18, 16), dtype=bool),
            exposure_s=np.full(18, 0.1),
        ),
    )
    monkeypatch.setattr(runner.inputs, "load_observation_packet", lambda *args: packet)
    return root, spec, SimpleNamespace(model=m)


def test_exact_preselected_cpu_subset_and_shared_pair_inputs(tmp_path, monkeypatch):
    root, spec, backend = ready_packet(tmp_path, monkeypatch)
    calls, cpu_calls = [], []

    def fit(forward, y, sigma, mask, exposure, domain, **kwargs):
        calls.append((y.copy(), sigma.copy(), mask.copy(), exposure))
        attempts = [
            dict(attempt_index=j, status="optimizer_converged", parameters_SI=None)
            for j in range(3)
        ]
        kwargs["trace"].update(attempts=attempts, forward_calls=3)
        return dict(
            status="converged",
            parameters_SI=[
                16500,
                1.1e10,
                9000 if domain.mode == "constant_velocity" else 2.5e-11,
                30000,
                0.04,
                0.1,
            ],
            predicted_counts=y,
            weighted_residuals=np.zeros(16),
            attempt_predicted_counts=np.tile(y, (3, 1)),
            attempts=attempts,
        )

    def cpu(*args):
        cpu_calls.append(args[3])
        args[-1]["cpu_propagations"] = 1
        return np.full(16, 5.0)

    monkeypatch.setattr(runner, "fit_width_law_observation", fit)
    monkeypatch.setattr(runner, "cpu_total_counts", cpu)
    state = runner.inspect_noise(root)
    arrays = runner.recover_noise_packet(
        runner.recovery_request(root, spec),
        backend,
        np.arange(7),
        spec["slots"],
        state,
        1e-3,
        lambda *args: None,
    )
    assert len(cpu_calls) == 6 and state["optimizer_attempts"] == 108
    assert state["optimization_forward_calls"] == 108
    for a, b in zip(calls[::2], calls[1::2], strict=True):
        for j in range(3):
            np.testing.assert_array_equal(a[j], b[j])
        assert a[3] == b[3]
    selected = [i for i, s in enumerate(spec["slots"]) if s["endpoint_CPU_selected"]]
    assert selected == [0, 1, 12, 13, 24, 25]
    assert np.isfinite(arrays["endpoint_CPU_total_counts"][selected]).all()
    assert np.isnan(arrays["endpoint_CPU_total_counts"][[2, 3]]).all()


def test_partial_fitter_exception_retains_unattempted_stubs(tmp_path, monkeypatch):
    root, spec, backend = ready_packet(tmp_path, monkeypatch)

    def fail(*args, **kwargs):
        kwargs["trace"].update(
            attempts=[
                dict(
                    attempt_index=0,
                    status="numerical_failed",
                    parameters_SI=None,
                    error="software fixture failure",
                )
            ],
            forward_calls=2,
        )
        raise RuntimeError("deliberate partial fixture")

    monkeypatch.setattr(runner, "fit_width_law_observation", fail)
    state = runner.inspect_noise(root)
    runner.recover_noise_packet(
        runner.recovery_request(root, spec),
        backend,
        np.arange(7),
        spec["slots"],
        state,
        1e-3,
        lambda *args: None,
    )
    assert all(len(s["attempts"]) == 3 for s in spec["slots"])
    assert all(
        [a["status"] for a in s["attempts"]] == ["numerical_failed", "slot_failed", "slot_failed"]
        for s in spec["slots"]
    )
    assert state["optimizer_attempts"] == 36 and state["optimization_forward_calls"] == 72
    assert all(
        s["endpoint_CPU_status"] == "fit_failed_before_check"
        for s in spec["slots"]
        if s["endpoint_CPU_selected"]
    )


def test_directory_inventory_contract(tmp_path, monkeypatch):
    path = config(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="independent"):
        runner.prepare_noise(path, tmp_path / "old-task/child")
    root = runner.prepare_noise(path, tmp_path / "out")
    with pytest.raises(FileExistsError):
        runner.prepare_noise(path, root)
    (root / "unexpected.txt").write_text("fixture mutation", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        runner.inspect_noise(root)
