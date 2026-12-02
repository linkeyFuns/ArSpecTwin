"""File workflow tests patch the forward boundary with an explicit software fixture."""

import json

import numpy as np
import pytest
from test_m1_feature_comparison import _fixture

from arspectwin.atomic import file_sha256
from arspectwin.infer import m1_native_recovery_run as run
from arspectwin.infer.m1_native_forward import NativeForward
from arspectwin.learn import m1_feature_comparison as features


def _prepare(tmp_path, monkeypatch):
    config, _ = _fixture(tmp_path, monkeypatch)
    reference = features.run_feature_comparison(config, tmp_path / "reference")
    setting = tmp_path / "recover.json"
    setting.write_text(
        json.dumps(
            dict(
                schema_version="1.0.0",
                run_id="software-native-recovery",
                feature_comparison_directory=str(reference),
                selected_split="test",
                fit_wavelength_bounds_m=[650e-9, 950e-9],
                lower_parameters_SI=[13925.4217458601, 5e9, 2e-11, 1.5e4, -0.15, -0.25],
                upper_parameters_SI=[20888.13261879015, 2e10, 3.5e-11, 4.5e4, 0.15, 0.35],
                initial_bound_fractions=[0.25, 0.5, 0.75],
                fit_arms=["joint_shapes", "fixed_shapes"],
                fixed_shapes=[0.0, 0.05],
                relative_solution_tolerance=0.1,
                backend="audited_affine_gaussian_cpu_continuum",
                minimum_fit_pixels=7,
            )
        ),
        encoding="utf-8",
    )

    def builder(model, bindings, lower, upper, corners_counts_s=None):
        # This is the existing file-fixture's flat 40*temperature_eV model,
        # not fabricated atomic data or a validated physical backend.
        def forward(encoded):
            return np.full(model.pixel_centers_m.size, 40 * np.exp(encoded[0]))

        return NativeForward(np.zeros((4, model.pixel_centers_m.size)), forward)

    monkeypatch.setattr(run, "_build_backend", builder)
    return setting, reference, builder


def test_native_inputs_admission_before_fits_and_replay_no_cpu_or_optimizer(tmp_path, monkeypatch):
    config, reference, builder = _prepare(tmp_path, monkeypatch)
    before = file_sha256(reference / features.MANIFEST)
    original = run.fit_observation_SI
    root = tmp_path / "recovery"

    def fit(*a, **k):
        assert (root / run.ADMISSION).is_file()
        assert (root / run.INPUTS).is_file()
        return original(*a, **k)

    monkeypatch.setattr(run, "fit_observation_SI", fit)
    run.run_native_recovery(config, root)
    p = json.loads((root / run.MANIFEST).read_text("utf-8"))
    assert len(p["sample_records"]) == 40 and p["requested_observation_count"] == 2
    assert p["optimizer_attempt_count"] == 12
    assert p["new_noise_draw_count"] == 0
    assert p["initialization_policy"] == "declared_bound_fractions_no_truth_or_ridge_initialization"

    def replay_builder(*a, **k):
        assert k.get("corners_counts_s") is not None
        return builder(*a, **k)

    monkeypatch.setattr(run, "_build_backend", replay_builder)
    monkeypatch.setattr(run, "fit_observation_SI", lambda *a, **k: pytest.fail("refit"))
    run.validate_native_recovery(root)
    assert file_sha256(reference / features.MANIFEST) == before
    with pytest.raises(FileExistsError):
        run.run_native_recovery(config, root)
    with pytest.raises(ValueError, match="overlap"):
        run.run_native_recovery(config, reference / "unsafe")


def test_bad_backend_blocks_fitting_and_retains_all_requested_slots(tmp_path, monkeypatch):
    config, _, _ = _prepare(tmp_path, monkeypatch)

    def bad(model, *a, **k):
        return NativeForward(
            np.zeros((4, model.pixel_centers_m.size)),
            lambda e: np.full(model.pixel_centers_m.size, 400 * np.exp(e[0])),
        )

    monkeypatch.setattr(run, "_build_backend", bad)
    monkeypatch.setattr(run, "fit_observation_SI", lambda *a, **k: pytest.fail("unadmitted fit"))
    root = run.run_native_recovery(config, tmp_path / "blocked")
    run.validate_native_recovery(root)
    p = json.loads((root / run.MANIFEST).read_text("utf-8"))
    assert p["optimizer_attempt_count"] == 0
    assert sum(r["status"] == "backend_not_admitted" for r in p["sample_records"]) == 4
    assert run.inspect_native_recovery(root)["status"] == "completed_with_failures"


def test_build_failure_keeps_input_snapshot_and_explicit_backend_error(tmp_path, monkeypatch):
    config, _, _ = _prepare(tmp_path, monkeypatch)

    def fail(*a, **k):
        raise ValueError("explicit software backend unsupported")

    monkeypatch.setattr(run, "_build_backend", fail)
    root = run.run_native_recovery(config, tmp_path / "unsupported")
    run.validate_native_recovery(root)
    p = json.loads((root / run.MANIFEST).read_text("utf-8"))
    assert len(p["sample_records"]) == 40 and all(
        r["error"] for r in p["backend_profiles"].values()
    )


def test_output_tamper_rejected_and_partial_failure_retained(tmp_path, monkeypatch):
    config, _, _ = _prepare(tmp_path, monkeypatch)
    monkeypatch.setattr(
        run, "_plot", lambda *a: (_ for _ in ()).throw(OSError("software disk failure"))
    )
    root = tmp_path / "partial"
    with pytest.raises(OSError, match="disk failure"):
        run.run_native_recovery(config, root)
    assert (root / run.ADMISSION).is_file() and (root / "estimates.npz").is_file()
    assert run.inspect_native_recovery(root)["status"] == "failed"
    (root / "estimates.npz").write_bytes(b"corrupt software fixture")
    with pytest.raises(ValueError, match="inventory|hash"):
        run.inspect_native_recovery(root)
