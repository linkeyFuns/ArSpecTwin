"""ATM-05 systematic identifiability: objective scan, Jacobian/SVD/Fisher,
profile likelihood, multistart and nuisance-parameter sensitivity (E3).
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from typing import Any
from uuid import uuid4

import numpy as np

from arspectwin.identifiability.local import fisher_diagnostics, svd_diagnostics
from arspectwin.identifiability.profile import profile_wls
from arspectwin.simulate.ar_coupled_theory import (
    ATM01Assumptions,
    atm01_line_table,
    build_atm01_dataset,
    solve_atm01_steady,
)

try:
    from .paper01_common import (
        EVIDENCE_ROOT,
        ROOT,
        LineVectorModel,
        fit_line_vector,
        noisy_line_observation,
        write_csv_artifact,
        write_json_artifact,
    )
except ImportError:
    from paper01_common import (
        EVIDENCE_ROOT,
        ROOT,
        LineVectorModel,
        fit_line_vector,
        noisy_line_observation,
        write_csv_artifact,
        write_json_artifact,
    )

TRUTH_TE = 2.0
TRUTH_NE = 1.0e17
SIGMA_REL = 0.05
NOISE_SEED = 20261223
BOUNDS_TE = (1.2, 3.8)
BOUNDS_NE = (1.0e16, 3.0e17)


def _vector_with_ion_scale(
    model: LineVectorModel, te: float, ne: float, ion_scale: float,
) -> np.ndarray:
    assumptions = dataclasses.replace(
        ATM01Assumptions().validated(), ionization_scale=float(ion_scale),
    ).validated()
    dataset = build_atm01_dataset(assumptions)
    steady = solve_atm01_steady(
        dataset,
        electron_temperature_eV=te,
        electron_density_m3=ne,
        total_argon_m3=model.n_ar,
    )
    table = atm01_line_table(
        dataset, steady.state_ids, steady.population_m3,
        line_of_sight_m=model.line_of_sight_m,
    )
    lookup = {
        str(item["transition_id"]): float(item["integrated_line_radiance_W_m2_sr"])
        for item in table
    }
    return np.asarray([lookup[item] for item in model.ids], dtype=np.float64)


def _log_jacobian(
    model: LineVectorModel, te: float, ne: float, step: float = 1.0e-4,
) -> np.ndarray:
    jac = np.column_stack((
        (
            model.vector(te * math.exp(step), ne)
            - model.vector(te * math.exp(-step), ne)
        ) / (2.0 * step),
        (
            model.vector(te, ne * math.exp(step))
            - model.vector(te, ne * math.exp(-step))
        ) / (2.0 * step),
    ))
    return jac


def _diagnostic_summary(
    matrix: np.ndarray, relative_threshold: float = 1.0e-8,
) -> dict[str, Any]:
    svd = svd_diagnostics(matrix, relative_threshold=relative_threshold)
    fisher = fisher_diagnostics(matrix, relative_threshold=relative_threshold)
    weakest = svd.right_singular_vectors[-1]
    correlation = (
        None if fisher.correlation_matrix is None
        else np.asarray(fisher.correlation_matrix, dtype=np.float64).tolist()
    )
    return {
        "rank": int(svd.numerical_rank),
        "condition_number": float(svd.condition_number)
        if math.isfinite(float(svd.condition_number)) else None,
        "singular_values": [float(value) for value in svd.singular_values],
        "weakest_direction": [float(value) for value in weakest],
        "correlation_matrix": correlation,
        "fisher_std": (
            None if fisher.parameter_standard_deviations is None
            else [float(v) for v in fisher.parameter_standard_deviations]
        ),
    }



def _refined_row_chi2(
    task: tuple[float, np.ndarray, np.ndarray, np.ndarray],
) -> np.ndarray:
    te, ne_values, observed, sigma = task
    model = LineVectorModel(n_ar=1.0e18)
    row = np.empty(ne_values.size, dtype=np.float64)
    for j, ne in enumerate(ne_values):
        pred = model.vector(float(te), float(ne))
        row[j] = float(np.sum(((pred - observed) / sigma) ** 2))
    return row


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--refined-points", type=int, default=81)
    arguments = parser.parse_args()
    run_id = arguments.run_id or uuid4().hex[:12]
    if len(run_id) != 12 or any(ch not in "0123456789abcdef" for ch in run_id):
        raise ValueError("run_id must be 12 lowercase hexadecimal characters")
    output_dir = EVIDENCE_ROOT / "atm05-runs" / run_id
    if output_dir.exists():
        raise FileExistsError(f"ATM-05 run directory exists: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    model = LineVectorModel(n_ar=1.0e18)
    truth_vector = model.vector(TRUTH_TE, TRUTH_NE)
    observation, observed_values = noisy_line_observation(
        "atm05-reference-noisy",
        truth_vector,
        model.wavelengths_nm,
        relative_sigma=SIGMA_REL,
        seed=NOISE_SEED,
        provenance={"origin": "paper01_atm05_objective_proxy"},
        include_noise=True,
    )
    sigma = np.sqrt(np.asarray(observation.variance, dtype=np.float64))
    observed = np.asarray(observation.values, dtype=np.float64)

    # 1) Te-ne 2D objective scan.
    te_grid = np.linspace(BOUNDS_TE[0], BOUNDS_TE[1], 17)
    ne_grid = np.geomspace(BOUNDS_NE[0], BOUNDS_NE[1], 17)
    chi2 = np.empty((te_grid.size, ne_grid.size), dtype=np.float64)
    for i, te in enumerate(te_grid):
        for j, ne in enumerate(ne_grid):
            pred = model.vector(float(te), float(ne))
            chi2[i, j] = float(np.sum(((pred - observed) / sigma) ** 2))
    min_chi2 = float(np.min(chi2))
    delta_chi2 = chi2 - min_chi2
    np.savez_compressed(
        output_dir / "objective_surface.npz",
        te_grid=te_grid, ne_grid=ne_grid, chi2=chi2, delta_chi2=delta_chi2,
        observed=observed, sigma=sigma, truth_te=TRUTH_TE, truth_ne=TRUTH_NE,
    )
    objective_rows = []
    for i, te in enumerate(te_grid):
        for j, ne in enumerate(ne_grid):
            objective_rows.append({
                "temperature_eV": float(te),
                "density_m3": float(ne),
                "chi_square": float(chi2[i, j]),
                "delta_chi_square": float(delta_chi2[i, j]),
            })
    write_csv_artifact(output_dir / "objective_surface.csv", objective_rows)

    # 2) Jacobian, SVD, Fisher and correlation at truth.
    jacobian_log = _log_jacobian(model, TRUTH_TE, TRUTH_NE)
    weighted_jacobian = jacobian_log / sigma[:, np.newaxis]
    base_diagnostics = _diagnostic_summary(weighted_jacobian)
    fisher = fisher_diagnostics(weighted_jacobian, relative_threshold=1.0e-8)
    cov_log = None if fisher.covariance is None else np.asarray(fisher.covariance, dtype=np.float64)
    # Local linear confidence-region area vs profiled grid region area in log space.
    region_stats: dict[str, Any] = {}
    log_te = np.log(te_grid)
    log_ne = np.log(ne_grid)
    cell_area = float((log_te[1] - log_te[0]) * (log_ne[1] - log_ne[0]))
    for label, threshold in (("1sigma", 1.0), ("95pct", 3.841458820694124)):
        mask = delta_chi2 <= threshold
        grid_area = float(np.count_nonzero(mask) * cell_area)
        ellipse_area = None
        if cov_log is not None:
            ellipse_area = float(
                math.pi * threshold
                * math.sqrt(max(float(np.linalg.det(cov_log)), 0.0))
            )
        region_stats[label] = {
            "threshold_delta_chi2": threshold,
            "grid_point_count": int(np.count_nonzero(mask)),
            "grid_area_log_space": grid_area,
            "local_ellipse_area_log_space": ellipse_area,
            "grid_to_ellipse_area_ratio": (
                None if ellipse_area is None or ellipse_area <= 0.0
                else grid_area / ellipse_area
            ),
        }

    # 2b) Locally refined grid around the reference for confidence-region statistics.
    refined_points = max(21, int(arguments.refined_points))
    refined_te_bounds = (1.5, 2.7)
    refined_ne_bounds = (float(BOUNDS_NE[0]), float(BOUNDS_NE[1]))
    te_refined = np.linspace(refined_te_bounds[0], refined_te_bounds[1], refined_points)
    ne_refined = np.geomspace(refined_ne_bounds[0], refined_ne_bounds[1], refined_points)
    refined_tasks = [
        (float(te), ne_refined, observed, sigma) for te in te_refined
    ]
    with ProcessPoolExecutor(max_workers=max(1, int(arguments.workers))) as pool:
        refined_rows_chi2 = list(pool.map(_refined_row_chi2, refined_tasks))
    chi2_refined = np.vstack(refined_rows_chi2)
    min_chi2_refined = float(np.min(chi2_refined))
    delta_refined = chi2_refined - min_chi2_refined
    min_refined_index = np.unravel_index(int(np.argmin(chi2_refined)), chi2_refined.shape)
    np.savez_compressed(
        output_dir / "objective_surface_refined.npz",
        te_grid=te_refined, ne_grid=ne_refined, chi2=chi2_refined,
        delta_chi2=delta_refined, observed=observed, sigma=sigma,
        truth_te=TRUTH_TE, truth_ne=TRUTH_NE,
    )
    refined_objective_rows = []
    for i, te_value in enumerate(te_refined):
        for j, ne_value in enumerate(ne_refined):
            refined_objective_rows.append({
                "temperature_eV": float(te_value),
                "density_m3": float(ne_value),
                "chi_square": float(chi2_refined[i, j]),
                "delta_chi_square": float(delta_refined[i, j]),
            })
    write_csv_artifact(output_dir / "objective_surface_refined.csv", refined_objective_rows)
    refined_log_te = np.log(te_refined)
    refined_log_ne = np.log(ne_refined)
    refined_cell_area = float(
        (refined_log_te[1] - refined_log_te[0])
        * (refined_log_ne[1] - refined_log_ne[0])
    )
    refined_region_stats: dict[str, Any] = {}
    for label, threshold in (("1sigma", 1.0), ("95pct", 3.841458820694124)):
        mask = delta_refined <= threshold
        grid_area = float(np.count_nonzero(mask) * refined_cell_area)
        ellipse_area = None
        if cov_log is not None:
            ellipse_area = float(
                math.pi * threshold
                * math.sqrt(max(float(np.linalg.det(cov_log)), 0.0))
            )
        border_mask = np.zeros_like(mask, dtype=bool)
        border_mask[0, :] = True
        border_mask[-1, :] = True
        border_mask[:, 0] = True
        border_mask[:, -1] = True
        refined_region_stats[label] = {
            "threshold_delta_chi2": threshold,
            "grid_point_count": int(np.count_nonzero(mask)),
            "grid_area_log_space": grid_area,
            "local_ellipse_area_log_space": ellipse_area,
            "grid_to_ellipse_area_ratio": (
                None if ellipse_area is None or ellipse_area <= 0.0
                else grid_area / ellipse_area
            ),
            "boundary_masked_point_count": int(np.count_nonzero(mask & border_mask)),
        }

    # 3) Profile likelihood for Te and ne.
    profile_rows: list[dict[str, Any]] = []
    reference = np.asarray([TRUTH_TE, TRUTH_NE], dtype=np.float64)
    lower = np.asarray([BOUNDS_TE[0], BOUNDS_NE[0]], dtype=np.float64)
    upper = np.asarray([BOUNDS_TE[1], BOUNDS_NE[1]], dtype=np.float64)

    def forward(parameters: np.ndarray) -> np.ndarray:
        return model.vector(float(parameters[0]), float(parameters[1]))

    te_profile_grid = np.unique(np.concatenate((
        np.linspace(BOUNDS_TE[0], BOUNDS_TE[1], 21), [TRUTH_TE],
    )))
    ne_profile_grid = np.unique(np.concatenate((
        np.geomspace(BOUNDS_NE[0], BOUNDS_NE[1], 21), [TRUTH_NE],
    )))
    profile_te = profile_wls(
        observed, sigma, forward, reference, parameter_index=0,
        grid=te_profile_grid, bounds=(lower, upper),
    )
    profile_ne = profile_wls(
        observed, sigma, forward, reference, parameter_index=1,
        grid=ne_profile_grid, bounds=(lower, upper),
    )
    for kind, result, other_index in (
        ("electron_temperature_eV", profile_te, 1),
        ("electron_density_m3", profile_ne, 0),
    ):
        best = float(np.min(result.chi_square))
        for idx, value in enumerate(result.parameter_values):
            profile_rows.append({
                "parameter": kind,
                "grid_value": float(value),
                "chi_square": float(result.chi_square[idx]),
                "delta_chi_square": float(result.chi_square[idx] - best),
                "fitted_other_parameter": float(result.fitted_parameters[idx, other_index]),
                "success": bool(result.success[idx]),
            })
    write_csv_artifact(output_dir / "profile_likelihood.csv", profile_rows)

    # 4) Multi-start global candidate comparison.
    multicandidate_starts = (
        ("start_ref", 2.0, 1.0e17),
        ("start_low_te_low_ne", 1.3, 2.0e16),
        ("start_high_te_high_ne", 3.2, 2.0e17),
        ("start_low_te_high_ne", 1.3, 2.0e17),
        ("start_high_te_low_ne", 3.2, 2.0e16),
        ("start_mid_high_ne", 2.6, 3.0e17),
    )
    multistart_rows: list[dict[str, Any]] = []
    for start_id, te0, ne0 in multicandidate_starts:
        fit = fit_line_vector(
            model, observation, problem_id=f"atm05-{start_id}",
            bounds_te=BOUNDS_TE, bounds_ne=BOUNDS_NE,
            initial_te=te0, initial_ne=ne0,
            max_evaluations=240, relative_tolerance=1.0e-3, method="wls",
        )
        est_te = fit["estimated_temperature_eV"]
        est_ne = fit["estimated_density_m3"]
        pred = (
            model.vector(est_te, est_ne)
            if est_te is not None and est_ne is not None
            else None
        )
        chi_square = (
            None if pred is None else float(np.sum(((pred - observed) / sigma) ** 2))
        )
        multistart_rows.append({
            "start_id": start_id,
            "start_temperature_eV": te0,
            "start_density_m3": ne0,
            "status": fit["result"].status,
            "reason_code": fit["result"].reason_code,
            "evaluations": int(fit["result"].evaluations),
            "estimated_temperature_eV": est_te,
            "estimated_density_m3": est_ne,
            "chi_square": chi_square,
            "temperature_relative_error": (
                None if est_te is None else abs(est_te - TRUTH_TE) / TRUTH_TE
            ),
            "density_relative_error": (
                None if est_ne is None else abs(est_ne - TRUTH_NE) / TRUTH_NE
            ),
            "reliability_verdict": fit["reliability"].verdict,
            "local_full_rank": bool(fit["identifiability"].is_locally_full_rank),
        })
    write_csv_artifact(output_dir / "multistart_candidates.csv", multistart_rows)

    # 5) Observable-form and band comparison.
    band_mask = (
        (model.wavelengths_nm >= 700.0) & (model.wavelengths_nm <= 950.0)
    )
    base_candidates = {
        "all_model_lines": np.ones(model.ids.__len__(), dtype=bool),
        "p1_band_700_950": band_mask,
    }
    reference_id = "ArI:4p2->4s1"
    reference_index = model.ids.index(reference_id)
    observable_rows: list[dict[str, Any]] = []
    for scope_name, mask in base_candidates.items():
        indices = np.where(mask)[0]
        sensitivity = (jacobian_log / truth_vector[:, np.newaxis])[indices]
        local_ref = int(np.where(indices == reference_index)[0][0])
        weights = truth_vector[indices] / float(np.sum(truth_vector[indices]))
        matrices = {
            "absolute_log_intensity": sensitivity,
            "sum_normalized": sensitivity - np.sum(
                weights[:, np.newaxis] * sensitivity, axis=0
            )[np.newaxis, :],
            "ratio_to_reference": sensitivity - sensitivity[local_ref, :][np.newaxis, :],
        }
        for observable_name, matrix in matrices.items():
            diagnostics = _diagnostic_summary(matrix)
            observable_rows.append({
                "line_scope": scope_name,
                "observable": observable_name,
                "line_count": int(indices.size),
                "numerical_rank": diagnostics["rank"],
                "condition_number": diagnostics["condition_number"],
                "singular_value_1": diagnostics["singular_values"][0],
                "singular_value_2": diagnostics["singular_values"][1],
                "weakest_direction_log_temperature": diagnostics["weakest_direction"][0],
                "weakest_direction_log_density": diagnostics["weakest_direction"][1],
            })
    write_csv_artifact(output_dir / "observable_comparison.csv", observable_rows)

    # 6) Candidate nuisance-parameter sensitivity at truth.
    step = 1.0e-4
    nuisance_columns: dict[str, tuple[str, np.ndarray]] = {}
    # wavelength-dependent response tilt (synthetic log-derivative)
    centered_wavelength = (model.wavelengths_nm - np.mean(model.wavelengths_nm)) / (
        np.max(model.wavelengths_nm) - np.min(model.wavelengths_nm)
    )
    nuisance_columns["response_tilt"] = (
        "log",
        truth_vector * centered_wavelength,
    )
    nuisance_columns["path_length"] = ("log", truth_vector.copy())
    nuisance_columns["absolute_scale"] = ("log", truth_vector.copy())
    nuisance_columns["background_offset"] = (
        "linear",
        np.full(truth_vector.size, float(np.mean(truth_vector))),
    )
    n_ar_high = LineVectorModel(n_ar=1.0e18 * math.exp(step))
    n_ar_low = LineVectorModel(n_ar=1.0e18 * math.exp(-step))
    nuisance_columns["neutral_argon_inventory"] = (
        "log",
        (n_ar_high.vector(TRUTH_TE, TRUTH_NE) - n_ar_low.vector(TRUTH_TE, TRUTH_NE))
        / (2.0 * step),
    )
    ion_high = _vector_with_ion_scale(model, TRUTH_TE, TRUTH_NE, math.exp(step))
    ion_low = _vector_with_ion_scale(model, TRUTH_TE, TRUTH_NE, math.exp(-step))
    nuisance_columns["ionization_rate_scale"] = (
        "log",
        (ion_high - ion_low) / (2.0 * step),
    )
    nuisance_rows: list[dict[str, Any]] = []
    fixed_std = base_diagnostics["fisher_std"]
    base_cond = base_diagnostics["condition_number"]
    for nuisance_name, (scale_kind, derivative) in nuisance_columns.items():
        # derivative column is d(y)/d nuisance in the declared parameter scale
        weighted_nuisance = derivative / sigma
        if scale_kind == "log":
            augmented = np.column_stack((weighted_jacobian, weighted_nuisance))
        else:
            # normalize linear background column by a 1% fraction of mean radiance
            augmented = np.column_stack((
                weighted_jacobian, weighted_nuisance * float(np.mean(truth_vector)),
            ))
        fisher_aug = augmented.T @ augmented
        diag = _diagnostic_summary(augmented)
        try:
            cov_aug = np.linalg.inv(fisher_aug)
            marginalized_std = np.sqrt(np.maximum(np.diag(cov_aug)[:2], 0.0))
        except np.linalg.LinAlgError:
            cov_aug = None
            marginalized_std = np.asarray([math.inf, math.inf])
        nuisance_rows.append({
            "nuisance_parameter": nuisance_name,
            "parameter_scale": scale_kind,
            "numerical_rank": diag["rank"],
            "condition_number": diag["condition_number"],
            "fixed_nuisance_std_temperature": None if fixed_std is None else fixed_std[0],
            "fixed_nuisance_std_density": None if fixed_std is None else fixed_std[1],
            "marginalized_std_temperature": float(marginalized_std[0]),
            "marginalized_std_density": float(marginalized_std[1]),
            "std_inflation_factor_temperature": (
                None if fixed_std is None or not math.isfinite(float(marginalized_std[0]))
                or fixed_std[0] <= 0.0
                else float(marginalized_std[0] / fixed_std[0])
            ),
            "std_inflation_factor_density": (
                None if fixed_std is None or not math.isfinite(float(marginalized_std[1]))
                or fixed_std[1] <= 0.0
                else float(marginalized_std[1] / fixed_std[1])
            ),
            "correlation_te_ne": (
                None if diag["correlation_matrix"] is None
                else diag["correlation_matrix"][0][1]
            ),
            "correlation_te_nuisance": (
                None if diag["correlation_matrix"] is None
                else diag["correlation_matrix"][0][2]
            ),
            "correlation_ne_nuisance": (
                None if diag["correlation_matrix"] is None
                else diag["correlation_matrix"][1][2]
            ),
            "base_condition_number": base_cond,
        })
    write_csv_artifact(output_dir / "nuisance_sensitivity.csv", nuisance_rows)

    # Save matrices as CSV for reproducibility.
    jacobian_rows = []
    for line_index, transition_id in enumerate(model.ids):
        jacobian_rows.append({
            "transition_id": transition_id,
            "wavelength_nm": float(model.wavelengths_nm[line_index]),
            "radiance_W_m2_sr": float(truth_vector[line_index]),
            "dlogI_dlogTe": float(jacobian_log[line_index, 0] / truth_vector[line_index]),
            "dlogI_dlogNe": float(jacobian_log[line_index, 1] / truth_vector[line_index]),
            "weighted_jacobian_te": float(weighted_jacobian[line_index, 0]),
            "weighted_jacobian_ne": float(weighted_jacobian[line_index, 1]),
        })
    write_csv_artifact(output_dir / "jacobian_sensitivity.csv", jacobian_rows)

    elapsed = time.perf_counter() - started
    summary = {
        "milestone": "ATM-05",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "evidence_level": "E3",
        "reference_temperature_eV": TRUTH_TE,
        "reference_density_m3": TRUTH_NE,
        "noise_sigma_relative": SIGMA_REL,
        "noise_seed": NOISE_SEED,
        "objective_grid": {
            "te_points": len(te_grid),
            "ne_points": len(ne_grid),
            "cell_area_log": cell_area,
        },
        "min_chi_square": min_chi2,
        "local_diagnostics": base_diagnostics,
        "confidence_region_vs_local": region_stats,
        "refined_objective_grid": {
            "te_points": len(te_refined),
            "ne_points": len(ne_refined),
            "te_bounds_eV": list(refined_te_bounds),
            "ne_bounds_m3": list(refined_ne_bounds),
            "cell_area_log": refined_cell_area,
            "min_chi_square": min_chi2_refined,
            "min_grid_temperature_eV": float(te_refined[min_refined_index[0]]),
            "min_grid_density_m3": float(ne_refined[min_refined_index[1]]),
        },
        "confidence_region_vs_local_refined": refined_region_stats,
        "profile_rows": len(profile_rows),
        "multistart_rows": multistart_rows,
        "nuisance_sensitivity_rows": nuisance_rows,
        "observable_comparison_rows": observable_rows,
        "total_elapsed_s": elapsed,
    }
    write_json_artifact(output_dir / "summary.json", summary)
    write_json_artifact(output_dir / "config.snapshot.json", {
        "run_id": run_id,
        "milestone": "ATM-05",
        "noise_sigma_relative": SIGMA_REL,
        "noise_seed": NOISE_SEED,
        "refined_grid_points_per_axis": refined_points,
        "refined_te_bounds_eV": list(refined_te_bounds),
        "refined_ne_bounds_m3": list(refined_ne_bounds),
        "evidence_level": "E3",
    })
    print(json.dumps({
        "milestone": "ATM-05",
        "run_id": run_id,
        "output_root": output_dir.relative_to(ROOT).as_posix(),
        "local_rank": base_diagnostics["rank"],
        "condition_number": base_diagnostics["condition_number"],
        "weakest_direction": base_diagnostics["weakest_direction"],
        "region_stats": region_stats,
        "region_stats_refined": refined_region_stats,
        "nuisance_rows": len(nuisance_rows),
        "total_elapsed_s": elapsed,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
