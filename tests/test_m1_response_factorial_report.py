"""Finite scalar pairs and interaction algebra; no spectra or old science replay."""

from copy import deepcopy

import numpy as np
import pytest

from arspectwin.infer import m1_response_factorial_report as report


def scalars(monkeypatch):
    truth = [15000, 1e10, 9000, 30000, 0.04, 0.1]
    points = [dict(point_index=0, parameters_velocity_SI=truth)]
    baseline = [dict(point_index=0, draw_index=i, observation_index=i) for i in range(2)]
    reference = dict(points=points, baseline=baseline, slots=deepcopy(baseline))
    descriptors = [
        dict(scenario=name, center=center, standard_deviation=sigma, reused=True)
        for name, center, sigma in [
            ("unconstrained", None, None),
            ("low-center", 0.02, 0.01),
            ("weak-low-center", 0.02, 0.03),
            ("aligned-reference", 0.04, 0.01),
            ("high-center", 0.06, 0.01),
            ("weak-high-center", 0.06, 0.03),
        ]
    ]
    fits = []
    for d, error in zip(descriptors, (50, -20, -5, 10, 40, 25), strict=True):
        for i in range(2):
            fits.append(
                d
                | dict(
                    point_index=0,
                    draw_index=i,
                    observation_index=i,
                    finite=i == 0,
                    status="boundary_limited" if i == 0 else "source_blocked",
                    temperature_K=15000 + error if i == 0 else None,
                    temperature_error_K=error if i == 0 else None,
                    response_tilt=d["center"],
                    continuum_slope=0.1,
                )
            )
    monkeypatch.setattr(
        report.six, "summarize_saved", lambda *a: dict(scenarios=descriptors, fits=fits, costs=[])
    )
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("report decoded spectra"))
    constraint = dict(value=0.04, standard_deviation=0.03)
    spec = dict(
        saved_precision_spec={},
        saved_precision_result=dict(reference_saved=reference),
        factorial_config=dict(aligned_center=0.04, weak_standard_deviation=0.03),
        constraint=deepcopy(constraint),
    )
    saved = dict(
        points=points,
        baseline=baseline,
        constraint=constraint,
        study_id="software-factorial",
        status="completed_with_retained_blocks_or_limits",
        counters={},
        budget={},
        slots=[
            baseline[i]
            | dict(
                parameters_SI=[15020, 1e10, 9000, 30000, 0.043, 0.1] if i == 0 else None,
                status="boundary_limited" if i == 0 else "source_blocked",
                spectrum_chi_square=1.0 if i == 0 else None,
                constraint_chi_square=0.01 if i == 0 else None,
                joint_chi_square=1.01 if i == 0 else None,
                endpoint_CPU_selected=i == 0,
                endpoint_CPU_status="within_tolerance" if i == 0 else "not_independently_checked",
            )
            for i in range(2)
        ],
    )
    return spec, saved, descriptors


def test_complete_grid_has_paired_finite_interactions_and_actual_sigma(monkeypatch):
    spec, saved, _ = scalars(monkeypatch)
    data = report.summarize_saved(spec, saved)
    assert len(data["fits"]) == 14 and sum(not r["reused"] for r in data["fits"]) == 2
    assert len(data["cases"]) == 7 and len(data["groups"]) == 7
    assert len(data["pairs"]) == 14 and len(data["comparisons"]) == 7
    assert all(r["declared_pairs"] == 2 and r["finite_pairs"] == 1 for r in data["comparisons"])
    assert all(
        r["status_counts"] == {"boundary_limited": 1, "source_blocked": 1} for r in data["cases"]
    )
    new = next(r for r in data["fits"] if r["scenario"] == report.NEW and r["finite"])
    assert new["constraint_pull"] == pytest.approx(0.1)
    aligned = next(r for r in data["comparisons"] if r["scenario"] == report.NEW)
    assert aligned["mean_T_shift_K"] == 10 and aligned["mean_absolute_T_error_change_K"] == 10
    interactions = [r for r in data["interactions"] if r["finite_four_case_pair"]]
    assert len(interactions) == 2
    assert [r["interaction_T_K"] for r in interactions] == [5, -25]
    assert all(r["temperature_error_K"]["sample_sd"] is None for r in data["groups"])
    assert not data["confidence_interval_computed"] and not data["model_probability_computed"]


@pytest.mark.parametrize("failure", ["observation", "objective", "incomplete-grid"])
def test_misaligned_pair_or_objective_or_incomplete_grid_is_not_silently_scored(
    monkeypatch, failure
):
    spec, saved, descriptors = scalars(monkeypatch)
    if failure == "observation":
        saved["slots"][1]["observation_index"] = 9
    elif failure == "objective":
        saved["slots"][0]["joint_chi_square"] = 1.02
    else:
        descriptors[-1]["standard_deviation"] = 0.031
    with pytest.raises(ValueError):
        report.summarize_saved(spec, saved)
