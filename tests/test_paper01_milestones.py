"""Paper 1 milestone protocol, leakage and integrity negative tests."""

from __future__ import annotations

import dataclasses
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.build_paper01_figures import _save, _style
from scripts.paper01_common import (
    assert_truth_isolated,
    fit_line_vector,
    make_line_observation,
    write_csv_artifact,
)
from scripts.run_atm03r_audit import (
    ATM01Assumptions,
    _assert_file_sha256,
    _assert_observation_shape,
    _make_tiny_dataset,
    build_atm01_dataset,
    build_split_protocol,
    quasineutral_audit,
    solve_atm01_steady,
    validate_dataset_files,
)
from scripts.run_atm04_robust_inversion import LOW_SIGNAL_LINE_SUM, _classify
from scripts.run_atm06_instrument_limits import (
    exposure_for_target_snr,
    poisson_readout_fisher_metrics,
)
from scripts.run_atm07_mismatch_uncertainty import (
    _signed_bias,
    mean_mcse,
    proportion_mcse,
    rmse_with_mcse,
    summarize_draw_statistics,
)


def _sample_row(index: int, layer: str, te: float, ne: float) -> dict[str, str]:
    return {
        "sample_id": f"s{index}",
        "layer": layer,
        "model_family": (
            "public_ar1_15state_eedf" if layer == "eedf_shape_public_ar1"
            else "aligned_23state_maxwellian"
        ),
        "distribution_family": (
            "maxwellian_reference" if layer != "eedf_shape_public_ar1"
            else ("maxwellian_reference" if index % 2 else "druyvesteyn_same_mean")
        ),
        "energy_gap_convention": "atomic_gap" if layer == "eedf_shape_public_ar1" else "",
        "tbr_mode": "detailed_balance",
        "electron_temperature_eV": str(te),
        "electron_density_m3": str(ne),
        "total_argon_m3": "1e18",
        "neutral_argon_density_m3": "1e20" if layer == "eedf_shape_public_ar1" else "",
    }


def test_truth_isolation_rejects_hidden_truth_keys() -> None:
    assert_truth_isolated({
        "observation": {"shape": [29]},
        "parameter_specs": {"initial_temperature_eV": 2.0},
    })
    with pytest.raises(ValueError):
        assert_truth_isolated({
            "observation": {"shape": [29]},
            "truth_temperature_eV": 2.0,
        })
    with pytest.raises(ValueError):
        assert_truth_isolated({"model": {"true_model": "hidden"}})


def test_fit_line_vector_rejects_leaky_observation_provenance() -> None:
    observation = make_line_observation(
        "leak-negative",
        np.linspace(700.0, 850.0, 29),
        np.ones(29),
        np.full(29, 0.05),
        {"origin": "synthetic", "truth_temperature_eV": "2.0"},
    )
    with pytest.raises(ValueError, match="truth leakage"):
        fit_line_vector(SimpleNamespace(), observation, problem_id="leak-check")


def test_split_protocol_groups_no_leakage_and_keeps_noise_seeds_together() -> None:
    rows = [
        _sample_row(i, "core_aligned_23state", 1.5 if i % 2 else 2.5, 1e17 if i < 5 else 3e17)
        for i in range(8)
    ] + [
        _sample_row(i + 8, "eedf_shape_public_ar1", 2.0, 1e17)
        for i in range(4)
    ]
    protocol = build_split_protocol(rows, 123)
    assert protocol["protocol_version"] == "atm03r-split-v0.2.1"
    assert protocol["groups_spanning_splits"] == []
    assert protocol["model_parameter_regions_spanning_splits"] == []
    assert sum(protocol["split_counts"].values()) == len(rows)
    assert all(count > 0 for count in protocol["split_counts"].values())
    grouping = protocol["noise_seed_grouping"]
    assert grouping["same_sample_seeds_kept_together"] is True
    assert grouping["verified_from_realization_mapping"] is True
    mapping = grouping["noise_realization_split"]
    assert len(mapping) == 2 * len(rows)
    for sample in rows:
        sid = sample["sample_id"]
        assert mapping[f"{sid}@seed101"] == protocol["sample_split"][sid]
        assert mapping[f"{sid}@seed102"] == protocol["sample_split"][sid]
    assert protocol["cross_model_holdout"]["held_out_blind_sample_count"] == 4


def test_validate_dataset_files_real_integrity_and_negative_mutations(tmp_path: Path) -> None:
    base = tmp_path / "base"
    base_hashes = _make_tiny_dataset(base)
    kwargs = {
        "expected_sample_count": 4,
        "expected_aligned_shape": (2, 4),
        "expected_eedf_shape": (2, 4),
        "expected_file_hashes": base_hashes,
    }
    ok = validate_dataset_files(base, **kwargs)
    assert ok["validated"] is True
    assert ok["config_sha256_bound"] is True
    assert ok["observation_and_spectra_hashes_verified"] is True
    assert "\\" not in ok["run_dir"]

    def cloned(name: str) -> Path:
        target = tmp_path / name
        shutil.copytree(base, target)
        return target

    with pytest.raises(FileNotFoundError):
        validate_dataset_files(cloned("missing_dir") / "sub", **kwargs)
    missing = cloned("missing_file")
    (missing / "spectra.npz").unlink()
    with pytest.raises(FileNotFoundError):
        validate_dataset_files(missing, **kwargs)

    tampered = cloned("tampered_npz")
    obs = np.load(tampered / "instrument_observations.npz", allow_pickle=False)
    data = {key: np.array(obs[key]) for key in obs.files}
    data["aligned_expected_counts"][0, 0] += 5.0
    np.savez(tampered / "instrument_observations.npz", **data)
    with pytest.raises(ValueError):
        validate_dataset_files(tampered, **kwargs)

    bad_axis = cloned("bad_axis")
    np.savez(
        bad_axis / "instrument_observations.npz",
        aligned_sample_ids=np.asarray(["a0", "a1"]),
        eedf_sample_ids=np.asarray(["e0", "e1"]),
        aligned_expected_counts=np.ones((1, 8), dtype=np.float64),
        eedf_expected_counts=np.ones((2, 4), dtype=np.float64),
    )
    with pytest.raises(ValueError):
        validate_dataset_files(bad_axis, expected_file_hashes=None, **{
            k: v for k, v in kwargs.items() if k != "expected_file_hashes"
        })

    swapped_ids = cloned("swapped_ids")
    np.savez(
        swapped_ids / "instrument_observations.npz",
        aligned_sample_ids=np.asarray(["a1", "a0"]),
        eedf_sample_ids=np.asarray(["e0", "e1"]),
        aligned_expected_counts=np.ones((2, 4), dtype=np.float64),
        eedf_expected_counts=np.ones((2, 4), dtype=np.float64),
    )
    with pytest.raises(ValueError, match="positional order"):
        validate_dataset_files(swapped_ids, **{
            k: v for k, v in kwargs.items() if k != "expected_file_hashes"
        })

    bad_ref = cloned("bad_config_ref")
    (bad_ref / "verification.json").write_text(
        json.dumps({"config_sha256": "sha256:" + "0" * 64}) + "\n", encoding="utf-8",
    )
    with pytest.raises(ValueError):
        validate_dataset_files(bad_ref, **{
            k: v for k, v in kwargs.items() if k != "expected_file_hashes"
        })

    with pytest.raises(ValueError):
        _assert_file_sha256(base / "sample_index.csv", "0" * 64)
    with pytest.raises(ValueError):
        _assert_observation_shape((48, 128), (96, 128))


def test_quasineutral_audit_uses_exact_row_assumptions() -> None:
    row = {
        "sample_id": "custom-rate",
        "layer": "charge_rate_sensitivity_independent_tbr",
        "split": "train",
        "ionization_scale": "0.7",
        "tbr_mode": "independent_scale",
        "tbr_scale": "2.5",
        "electron_temperature_eV": "2.1",
        "electron_density_m3": "8.0e16",
        "total_argon_m3": "1.2e18",
    }
    out = quasineutral_audit([row])
    assert len(out) == 1
    expected_assumptions = dataclasses.replace(
        ATM01Assumptions().validated(),
        ionization_scale=0.7,
        stepwise_ionization_scale=1.0,
        tbr_mode="independent_scale",
        tbr_scale=2.5,
    ).validated()
    steady = solve_atm01_steady(
        build_atm01_dataset(expected_assumptions),
        electron_temperature_eV=2.1,
        electron_density_m3=8.0e16,
        total_argon_m3=1.2e18,
    )
    assert out[0]["model_quasineutral_electron_density_m3"] == pytest.approx(
        float(steady.quasineutral_electron_density_m3), rel=1e-12,
    )
    assert out[0]["ionization_scale"] == 0.7
    assert out[0]["tbr_scale"] == 2.5


def test_atm04_orthogonal_classification_and_signed_bias() -> None:
    fit = {
        "result": SimpleNamespace(status="converged", reason_code=None),
        "identifiability": SimpleNamespace(is_locally_full_rank=True),
        "estimated_temperature_eV": 2.01,
        "estimated_density_m3": 1.05e17,
    }
    label, tag, acc, te_err, ne_err = _classify(fit, 2.0, 1.0e17, observation_sum=1.0)
    assert label == "converged_accurate"
    assert tag == ""
    assert acc is True
    assert te_err == pytest.approx(0.005)
    assert ne_err == pytest.approx(0.05)

    bound_fit = {**fit, "estimated_temperature_eV": 1.0}
    label_b, tag_b, acc_b, _, _ = _classify(bound_fit, 2.0, 1.0e17, observation_sum=1.0)
    assert label_b == "boundary_solution"
    assert tag_b == "boundary_regime"
    assert acc_b is False

    exact_bound = {**fit, "estimated_temperature_eV": 1.0}
    _, _, acc_exact_b, _, _ = _classify(exact_bound, 1.0, 1.0e17, observation_sum=1.0)
    assert acc_exact_b is True

    biased = {**fit, "estimated_density_m3": 1.5e17}
    label_bias, _, acc_bias, _, _ = _classify(biased, 2.0, 1.0e17, observation_sum=1.0)
    assert label_bias == "converged_biased"
    assert acc_bias is False

    blocked = {
        **fit,
        "result": SimpleNamespace(status="blocked", reason_code="fit_budget_exhausted"),
    }
    label_block, _, acc_block, _, _ = _classify(blocked, 2.0, 1.0e17, observation_sum=1.0)
    assert label_block == "budget_exhausted"
    assert acc_block is False

    label_low, _, _, _, _ = _classify(
        biased, 2.0, 1.0e17, observation_sum=LOW_SIGNAL_LINE_SUM * 0.5,
    )
    assert label_low == "low_signal"
    assert _signed_bias(2.1, 2.0) == pytest.approx(0.05)
    assert _signed_bias(1.8, 2.0) == pytest.approx(-0.1)
    assert _signed_bias(None, 2.0) is None


def test_csv_artifact_serializes_dict_as_valid_json(tmp_path: Path) -> None:
    path = tmp_path / "points.csv"
    write_csv_artifact(path, [{
        "point": {"electron_temperature_eV": 2.0, "electron_density_m3": 1e17},
        "p": Path("outputs/run_a"),
        "flag": True,
    }])
    import csv
    row = next(csv.DictReader(path.open(encoding="utf-8")))
    assert json.loads(row["point"]) == {
        "electron_temperature_eV": 2.0, "electron_density_m3": 1e17,
    }
    assert row["p"] == "outputs/run_a"
    assert row["flag"] == "true"


def test_atm06_fisher_physics_monotonicity_saturation_and_dark_limit() -> None:
    signal_rate = np.linspace(1.0, 10.0, 20)
    j_log_rate = np.column_stack((
        np.linspace(0.5, 2.0, 20), np.linspace(-1.0, 1.0, 20),
    ))
    exposure_5 = exposure_for_target_snr(10.0, 0.2, 2.0, 5.0)
    exposure_50 = exposure_for_target_snr(10.0, 0.2, 2.0, 50.0)
    assert exposure_50 > exposure_5
    m_low = poisson_readout_fisher_metrics(
        j_log_rate * exposure_5, signal_rate * exposure_5, 0.2 * exposure_5, 2.0, 1.0e9,
    )
    m_high = poisson_readout_fisher_metrics(
        j_log_rate * exposure_50, signal_rate * exposure_50, 0.2 * exposure_50, 2.0, 1.0e9,
    )
    assert m_high["relative_std_log_te"] < m_low["relative_std_log_te"]
    m_read = poisson_readout_fisher_metrics(
        j_log_rate * exposure_5, signal_rate * exposure_5, 0.2 * exposure_5, 50.0, 1.0e9,
    )
    assert m_read["relative_std_log_te"] > m_low["relative_std_log_te"]
    m_sat = poisson_readout_fisher_metrics(
        j_log_rate * exposure_5, signal_rate * exposure_5, 0.2 * exposure_5, 2.0, 25.0,
    )
    assert m_sat["saturated_pixel_count"] > 0
    assert m_sat["valid_unsaturated_pixel_count"] < 20
    m_all_sat = poisson_readout_fisher_metrics(
        j_log_rate * exposure_5, signal_rate * exposure_5, 0.2 * exposure_5, 2.0, 1.0,
    )
    assert m_all_sat["rank"] == 0
    assert m_all_sat["local_full_rank"] is False
    assert m_all_sat["relative_std_log_te"] is None
    assert m_all_sat["saturated_pixel_count"] == 20


def test_atm07_mcse_and_conditional_false_reliable_definitions() -> None:
    assert proportion_mcse(5, 20) == pytest.approx(np.sqrt(0.25 * 0.75 / 20.0))
    assert mean_mcse([1.0, 2.0, 3.0]) == pytest.approx(1.0 / np.sqrt(3.0))
    rmse, rmse_mcse = rmse_with_mcse([0.0, 2.0])
    assert rmse == pytest.approx(np.sqrt(2.0))
    assert rmse_mcse is not None and rmse_mcse > 0.0

    rows = []
    flags = [True] * 8 + [False] * 2
    accurate = [True] * 6 + [False] * 2 + [True, True]
    verdicts = (["reliable_under_model_assumptions"] * 8)
    for i in range(10):
        if i == 8:
            verdicts.append("rejected_unreliable_diagnostic")
        elif i == 9:
            verdicts.append("caution_elevated_residuals")
    for i in range(10):
        rows.append({
            "fit_status": "converged" if i < 9 else "blocked",
            "signed_relative_bias_temperature": (i - 4.5) * 0.01,
            "signed_relative_bias_density": (4.5 - i) * 0.02,
            "reliability_verdict": verdicts[i],
            "gate_accepted": flags[i],
            "accuracy_pass": accurate[i],
            "false_reliable_joint": flags[i] and not accurate[i],
            "coverage_1sigma_te": True if i < 7 else (False if i < 9 else None),
            "coverage_1sigma_ne": True,
            "coverage_95pct_te": True,
            "coverage_95pct_ne": True,
        })
    summary = summarize_draw_statistics(rows)
    assert summary["gate_accept_rate"] == pytest.approx(0.8)
    assert summary["non_accept_rate"] == pytest.approx(0.2)
    assert summary["reject_verdict_rate"] == pytest.approx(0.1)
    assert summary["caution_rate"] == pytest.approx(0.1)
    assert summary["false_reliable_joint_rate"] == pytest.approx(0.2)
    assert summary["false_reliable_conditional_rate"] == pytest.approx(0.25)
    assert summary["mcse_false_reliable_conditional_rate"] == pytest.approx(
        proportion_mcse(2, 8),
    )
    assert summary["interval_valid_count_te"] == 9
    assert summary["coverage_1sigma_temperature"] == pytest.approx(7 / 9)


def test_figure_save_rejects_text_outside_150mm_canvas(tmp_path: Path) -> None:
    import matplotlib.pyplot as plt

    _style()
    fig, ax = plt.subplots(figsize=(150.0 / 25.4, 2.0))
    fig.subplots_adjust(left=0.15, right=0.85, bottom=0.2, top=0.8)
    ax.set_xlim(1.0, 2.0)
    fig.text(0.90, 0.5, "deliberately overflowing label outside canvas", fontsize=9)
    with pytest.raises(ValueError, match="outside canvas"):
        _save(fig, tmp_path, "overflow_test", "overflow negative test")
    plt.close(fig)


def test_refined_grid_row_chi2_minimized_near_reference() -> None:
    from scripts.paper01_common import LineVectorModel, noisy_line_observation
    from scripts.run_atm05_identifiability import (
        NOISE_SEED,
        SIGMA_REL,
        TRUTH_NE,
        TRUTH_TE,
        _refined_row_chi2,
    )

    model = LineVectorModel(n_ar=1.0e18)
    truth_vector = model.vector(TRUTH_TE, TRUTH_NE)
    observation, _ = noisy_line_observation(
        "refined-grid-test",
        truth_vector,
        model.wavelengths_nm,
        relative_sigma=SIGMA_REL,
        seed=NOISE_SEED,
        provenance={"origin": "unit_test_refined_grid"},
        include_noise=True,
    )
    sigma = np.sqrt(np.asarray(observation.variance, dtype=np.float64))
    observed = np.asarray(observation.values, dtype=np.float64)
    values = _refined_row_chi2((
        TRUTH_TE,
        np.asarray([5.0e16, 1.0e17, 2.0e17], dtype=np.float64),
        observed,
        sigma,
    ))
    assert values.shape == (3,)
    assert np.all(np.isfinite(values))
    assert values[1] < values[0]
    assert values[1] < values[2]


def test_checkpoint_pixel_configuration_constants() -> None:
    from scripts.run_atm04_robust_inversion import (
        PIXEL_MAX_EVALUATIONS_PER_START as ATM04_BUDGET,
    )
    from scripts.run_atm04_robust_inversion import (
        PIXEL_STARTS as ATM04_STARTS,
    )
    from scripts.run_atm04_robust_inversion import (
        _pixel_blind_checks,
    )
    from scripts.run_atm06_instrument_limits import (
        PIXEL_MAX_EVALUATIONS_PER_START as ATM06_BUDGET,
    )
    from scripts.run_atm06_instrument_limits import (
        PIXEL_STARTS as ATM06_STARTS,
    )

    rows, candidates = _pixel_blind_checks([], max_cases=0, workers=1)
    assert rows == []
    assert candidates == []
    assert len(ATM04_STARTS) == 3
    assert ATM04_BUDGET == 160
    assert len(ATM06_STARTS) == 4
    assert ATM06_BUDGET == 100
    assert ATM04_STARTS[0] == (2.0, 1.0e17)
    assert ATM06_STARTS[0] == (2.0, 1.0e17)
