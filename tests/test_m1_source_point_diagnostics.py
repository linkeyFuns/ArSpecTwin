"""Analytic matrix contracts and tiny stub workflows, not new physics evidence."""

from pathlib import Path

import numpy as np
import pytest
from test_m1_saved_mean_robustness import source as upstream_source  # noqa: F401
from test_m1_scenario_pipeline import fake_recover

from arspectwin.identifiability import m1_source_point_diagnostics as study
from arspectwin.identifiability import m1_source_point_diagnostics_report as report
from arspectwin.infer import m1_saved_mean_robustness as cohort
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json


def test_projection_distinguishes_norm_and_information_fraction():
    j = np.eye(8, 6)
    j[:, 0] = j[:, 1] * 3 + j[:, 0] * 4
    m, g = study.temperature_projection(j, (1,), 1e-10)
    assert m["raw_temperature_norm"] == 5
    assert m["retained_norm_fraction"] == pytest.approx(0.8)
    assert m["retained_information_fraction"] == pytest.approx(0.64)
    assert g @ j[:, 1] == pytest.approx(0)
    absorbed = j.copy()
    absorbed[:, 0] = absorbed[:, 1]
    m, _ = study.temperature_projection(absorbed, (1,), 1e-10)
    assert m["retained_information_fraction"] == pytest.approx(0, abs=1e-25)


def test_rank_deficiency_and_zero_temperature_are_not_finite_confidence_claims():
    j = np.eye(8, 6)
    j[:, 2] = j[:, 1]
    m, _ = study.temperature_projection(j, (1, 2), 1e-10)
    assert m["status"] == "rank_deficient_nuisance" and m["nuisance_rank"] == 1
    j[:, 0] = 0
    m, _ = study.temperature_projection(j, (), 1e-10)
    assert m["retained_information_fraction"] is None
    with pytest.raises(ValueError):
        study.temperature_projection(j, (0,), 1e-10)


def test_disjoint_nearest_line_regions_preserve_energy_and_mask():
    x = np.array([799.0, 800.0, 800.5, 801.0, 802.0, 805.0]) * 1e-9
    mask = np.array([True, True, True, True, False, True])
    lines = np.array([800.0, 801.0]) * 1e-9
    labels = study.partition_regions(x, lines, mask, 1.0)
    assert labels[4] == -1 and labels[-1] == 2
    assert labels[2] in (0, 1)  # Overlap belongs to exactly one nearest region.
    rows = study.region_energy(np.arange(1.0, 6.0), labels[mask], lines)
    assert sum(r["pixel_count"] for r in rows) == mask.sum()
    assert sum(r["projected_temperature_energy_share"] for r in rows) == pytest.approx(1)
    assert sum(r["projected_temperature_energy"] for r in rows) == pytest.approx(55)


@pytest.fixture
def source(upstream_source, tmp_path, monkeypatch):  # noqa: F811 -- Imported pytest fixture.
    config, _, backend = upstream_source
    monkeypatch.setattr(cohort.noise, "recover_noise_packet", fake_recover)
    root = cohort.prepare(config, tmp_path / "cohort")
    cohort.run(root)
    request = tmp_path / "diagnostics.json"
    request.write_bytes(
        canonical(
            dict(
                schema_version="1.0.0",
                study_id="software-diagnostics",
                source_directory=str(root),
                source_inputs_sha256=pin(root / cohort.INPUTS)["sha256"],
                source_state_sha256=pin(root / cohort.STATE)["sha256"],
                support_steps=[0.001, 0.0005],
                maximum_relative_column_change=0.01,
                svd_relative_rank_tolerance=1e-10,
                line_region_half_width_nm=1.0,
                maximum_fast_forward_calls=50,
            )
        )
    )
    # Both fixture points have 300 counts at 0.1 s, scaled to 1200 at selected 0.4 s.
    # This polynomial has zero offset at both points and nonzero width derivatives.
    design = np.random.default_rng(0).normal(size=(32, 6))

    def predict(state, law, exposure):
        v = law.velocity_sigma_m_s
        z = np.array(
            [
                state.excitation_temperature_K / 16500 - 1,
                state.total_upper_column_density_m2 / 1.1e10 - 1,
                (v - 8500) * (v - 10500) / 1e7,
                state.source_background_amplitude_W_m2_sr_m / 30000 - 1,
                state.response_tilt_fraction - 0.04,
                state.background_slope_fraction - 0.1,
            ]
        )
        return (300 + design @ z * 30) * exposure / 0.1

    backend.predict_counts_SI = predict
    return request, root, backend


@pytest.mark.local_reports
def test_prepare_reject_budget_and_drift_before_claim_without_array_decoding(
    source, tmp_path, monkeypatch
):
    config, parent, _ = source
    original = read_json(config)
    config.write_bytes(canonical(original | {"maximum_fast_forward_calls": 49}))
    with pytest.raises(ValueError, match="ceiling"):
        study.prepare(config, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()
    config.write_bytes(canonical(original))
    with monkeypatch.context() as scope:
        scope.setattr(np, "load", lambda *a, **k: pytest.fail("preparation decoded arrays"))
        output = study.prepare(config, tmp_path / "out")
        assert all(study.inspect(output)[k] == 0 for k in study.COUNTERS)
    config.write_bytes(b"drift")
    with pytest.raises(ValueError):
        study.run(output)
    assert not (output / study.CLAIM).exists()
    assert cohort.inspect(parent)["status"] == "completed"


@pytest.mark.local_reports
def test_run_counts_twenty_five_per_point_reuses_weights_and_never_fits(
    source, tmp_path, monkeypatch
):
    config, parent, _ = source
    output = study.prepare(config, tmp_path / "out")
    old = {str(p): pin(p)["sha256"] for p in parent.rglob("*") if p.is_file()}
    monkeypatch.setattr(cohort.noise, "recover_noise_packet", lambda *a: pytest.fail("fitted"))
    monkeypatch.setattr(cohort.noise, "sample_saved_expectation", lambda *a: pytest.fail("sampled"))
    study.run(output)
    state = study.inspect(output)
    assert state["status"] == "completed" and state["fast_forward_calls"] == 50
    assert state["backend_builds"] == 1 and state["source_packet_decodes"] == 1
    saved = read_json(output / study.RESULT)
    assert all(p["prediction_evaluation_count"] == 25 for p in saved["points"])
    assert all(p["metrics"]["numerical_rank"] == 6 for p in saved["points"])
    assert saved["optimizer_calls"] == saved["CPU_propagations"] == saved["noise_draws"] == 0
    with np.load(output / study.ARRAYS) as arrays:
        spec = read_json(output / study.INPUTS)
        packet = study.inputs.load_observation_packet(
            Path(spec["points"][0]["source_directory"]) / "observations"
        )
        assert np.array_equal(arrays["point_000_sigma_counts"], packet.arrays["sigma_counts"][0])
        assert np.array_equal(arrays["point_000_fit_mask"], packet.arrays["usable_mask"][0])
    assert old == {str(p): pin(p)["sha256"] for p in parent.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="once"):
        study.run(output)
    before = study.inspect(output)["output_hashes"]
    with monkeypatch.context() as scope:
        scope.setattr(np, "load", lambda *a, **k: pytest.fail("report decoded arrays"))
        target = report.render(output, tmp_path / "report")
        manifest = report.inspect_report(target)
    assert manifest["scientific_calls"] == manifest["array_decodes"] == 0
    assert len(manifest["output_hashes"]) == 14
    assert study.inspect(output)["output_hashes"] == before
    (target / "extra.txt").write_text("unexpected", encoding="utf-8")
    with pytest.raises(ValueError, match="inventory"):
        report.inspect_report(target)


@pytest.mark.local_reports
def test_failed_prediction_retains_attempts_and_remaining_denominator(source, tmp_path):
    config, _, backend = source
    output = study.prepare(config, tmp_path / "out")

    def fail(*args):
        raise RuntimeError("software forward failure")

    backend.predict_counts_SI = fail
    study.run(output)
    state = study.inspect(output)
    saved = read_json(output / study.RESULT)
    assert state["status"] == "failed" and state["fast_forward_calls"] == 1
    assert [r["status"] for r in saved["points"]] == ["numerical_failed", "not_executed"]
    assert saved["points"][0]["evaluation_status"] == ["failed"]
    assert saved["points"][0]["metrics"] is None
    with pytest.raises(ValueError, match="once"):
        study.run(output)
