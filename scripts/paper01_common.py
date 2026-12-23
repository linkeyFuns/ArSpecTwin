"""Shared helpers for Paper 1 milestone scripts (ATM-03R through ATM-07).

Only orchestrates existing authoritative CR/forward/inference modules; it does
not add a parallel solver or modify production physics and gates.
"""

from __future__ import annotations

import csv
import dataclasses
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from arspectwin.identifiability.scene_identifiability import (
    analyze_local_identifiability,
)
from arspectwin.infer.mismatch_diagnostics import assess_diagnostic_reliability
from arspectwin.infer.unified_problem import (
    BoundInferenceProblem,
    DiagnosticObservation,
    ForwardModelIdentity,
    InferenceProblem,
    ParameterSpec,
    solve_inference_problem,
)
from arspectwin.schemas import WavelengthMedium
from arspectwin.simulate.ar_coupled_theory import (
    ATM01Assumptions,
    atm01_line_table,
    atm01_model_identity,
    build_atm01_dataset,
    solve_atm01_steady,
)
from arspectwin.simulate.ar_eedf_theory import (
    build_atm02_distributions,
    run_public_15state_eedf_case,
)

ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_TRUTH_KEYS = {
    "truth", "truth_model", "true_temperature", "true_density",
    "electron_temperature_eV_truth", "electron_density_m3_truth",
    "reference_temperature_eV", "true_model", "answer", "score",
}


def _leak_paths(payload: Any, path: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(payload, dict):
        for key, value in payload.items():
            key_text = str(key)
            current = f"{path}.{key_text}" if path else key_text
            if key_text in FORBIDDEN_TRUTH_KEYS or key_text.startswith("truth_"):
                found.append(current)
            found.extend(_leak_paths(value, current))
    elif isinstance(payload, (list, tuple)):
        for index, item in enumerate(payload):
            found.extend(_leak_paths(item, f"{path}[{index}]"))
    return found


def assert_truth_isolated(fit_payload: dict[str, Any]) -> None:
    violations = _leak_paths(fit_payload)
    if violations:
        raise ValueError(f"truth leakage keys in fit payload: {violations}")

EVIDENCE_ROOT = ROOT / "outputs" / "paper01-instrument-aware-identifiability"
DEFAULT_REFERENCE = {
    "electron_temperature_eV": 2.0,
    "electron_density_m3": 1.0e17,
    "total_argon_m3": 1.0e18,
    "line_of_sight_m": 0.05,
}


def write_json_artifact(path: Path, payload: Any) -> None:
    if not isinstance(payload, (dict, list)):
        raise TypeError("JSON artifact payload must be a mapping or list")
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(
        payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False,
    )
    path.write_text(serialized + "\n", encoding="utf-8", newline="\n")


def _cell(value: Any, field: str) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"non-finite CSV value {field}: {number}")
        return f"{number:.17g}"
    return str(value)


def write_csv_artifact(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"refusing empty CSV artifact: {path}")
    columns = list(rows[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _cell(row.get(key), key) for key in columns})


def assumptions_by_name(name: str) -> ATM01Assumptions:
    variants = {
        "nominal": {},
        "rate_high": {
            "ionization_scale": 3.0,
            "stepwise_ionization_scale": 3.0,
            "tbr_mode": "independent_scale",
            "tbr_scale": 10.0,
        },
        "rate_low": {"ionization_scale": 0.3},
    }
    if name not in variants:
        raise ValueError(f"unknown assumptions variant: {name}")
    base = ATM01Assumptions().validated()
    if not variants[name]:
        return base
    return dataclasses.replace(base, **variants[name]).validated()


_DATASETS: dict[str, Any] = {}


def dataset_by_name(name: str) -> Any:
    if name not in _DATASETS:
        _DATASETS[name] = build_atm01_dataset(assumptions_by_name(name))
    return _DATASETS[name]


class LineVectorModel:
    """29-line visible/Ar I proxy model built from the existing aligned CR solver."""

    def __init__(self, n_ar: float = 1.0e18, line_of_sight_m: float = 0.05) -> None:
        self.n_ar = float(n_ar)
        self.line_of_sight_m = float(line_of_sight_m)
        dataset = dataset_by_name("nominal")
        steady = solve_atm01_steady(
            dataset,
            electron_temperature_eV=2.0,
            electron_density_m3=1.0e17,
            total_argon_m3=self.n_ar,
        )
        table = atm01_line_table(
            dataset, steady.state_ids, steady.population_m3,
            line_of_sight_m=self.line_of_sight_m,
        )
        selected = [
            row for row in table
            if row["species"] == "ArI"
            and "resonance_escape" not in str(row["transition_id"])
            and 300.0 <= float(row["wavelength_nm"]) <= 1200.0
        ]
        selected.sort(key=lambda row: float(row["wavelength_nm"]))
        self.ids = tuple(str(row["transition_id"]) for row in selected)
        self.wavelengths_nm = np.asarray(
            [float(row["wavelength_nm"]) for row in selected], dtype=np.float64,
        )
        self.nominal_identity = atm01_model_identity(dataset)

    def vector(self, te: float, ne: float, assumptions: str = "nominal") -> np.ndarray:
        dataset = dataset_by_name(assumptions)
        steady = solve_atm01_steady(
            dataset,
            electron_temperature_eV=float(te),
            electron_density_m3=float(ne),
            total_argon_m3=self.n_ar,
        )
        table = atm01_line_table(
            dataset, steady.state_ids, steady.population_m3,
            line_of_sight_m=self.line_of_sight_m,
        )
        lookup = {
            str(row["transition_id"]): float(row["integrated_line_radiance_W_m2_sr"])
            for row in table
        }
        return np.asarray([lookup[item] for item in self.ids], dtype=np.float64)


def public_line_vector(
    loaded: Any,
    *,
    distribution_family: str,
    energy_gap_convention: str,
    reference_temperature_eV: float,
    electron_density_m3: float,
    neutral_argon_density_m3: float,
    expected_count: int = 29,
) -> np.ndarray:
    distributions = build_atm02_distributions(reference_temperature_eV)
    chosen = next(item for item in distributions if item.name == distribution_family)
    case = run_public_15state_eedf_case(
        loaded,
        chosen.distribution,
        distribution_name=chosen.name,
        case_id=f"paper01-public-{distribution_family}",
        energy_gap_convention=energy_gap_convention,  # type: ignore[arg-type]
        electron_density_m3=electron_density_m3,
        neutral_argon_density_m3=neutral_argon_density_m3,
        line_of_sight_m=0.05,
        wavelength_medium=WavelengthMedium.VACUUM,
        source_bounds_m=(650.0e-9, 1200.0e-9),
        sampling_fwhm_m=0.10e-9,
        intrinsic_gaussian_sigma_pm=20.0,
        source_grid_points=101,
    )
    line_map = case.line_radiance_by_transition
    transitions = [
        item for item in loaded.atomic_loaded.snapshot.transitions
        if item.transition_id in line_map
    ]
    transitions.sort(key=lambda item: float(item.wavelength_nm))
    vector = np.asarray(
        [float(line_map[item.transition_id]) for item in transitions], dtype=np.float64,
    )
    if vector.size != expected_count:
        raise ValueError(f"public line vector count {vector.size} != {expected_count}")
    return vector


def make_line_observation(
    observation_id: str,
    wavelength_nm: np.ndarray,
    values: np.ndarray,
    sigma: np.ndarray,
    provenance: dict[str, str],
) -> DiagnosticObservation:
    wavelength_m = np.asarray(wavelength_nm, dtype=np.float64) * 1e-9
    edges = np.empty(wavelength_m.size + 1, dtype=np.float64)
    edges[0] = wavelength_m[0] * 0.95
    edges[-1] = wavelength_m[-1] * 1.05
    edges[1:-1] = 0.5 * (wavelength_m[:-1] + wavelength_m[1:])
    channel_key = hashlib.sha256(
        b"paper01-line-channels|" + np.round(wavelength_m, 15).tobytes()
    ).hexdigest()
    return DiagnosticObservation(
        observation_id=observation_id,
        observation_kind="array_pixels",
        wavelength_medium=WavelengthMedium.VACUUM,
        coordinate_m=wavelength_m,
        coordinate_edges_m=edges,
        values=np.asarray(values, dtype=np.float64),
        raw_counts=None,
        valid_mask=np.ones(wavelength_m.shape, dtype=np.bool_),
        variance=np.asarray(sigma, dtype=np.float64) ** 2,
        data_semantics="calibrated_radiance",
        data_origin="synthetic_simulation",
        evidence_level="E3",
        instrument_config_sha256="sha256:" + channel_key,
        source_provenance=dict(provenance),
    )


def noisy_line_observation(
    observation_id: str,
    truth_vector: np.ndarray,
    wavelength_nm: np.ndarray,
    *,
    relative_sigma: float,
    seed: int,
    provenance: dict[str, str],
    include_noise: bool = True,
) -> tuple[DiagnosticObservation, np.ndarray]:
    if include_noise:
        rng = np.random.default_rng(int(seed))
        factor = np.exp(
            float(relative_sigma) * rng.standard_normal(truth_vector.size)
            - 0.5 * float(relative_sigma) ** 2
        )
    else:
        factor = np.ones(truth_vector.size, dtype=np.float64)
    observed = np.asarray(truth_vector, dtype=np.float64) * factor
    sigma = float(relative_sigma) * np.maximum(observed, np.max(observed) * 1.0e-6)
    return (
        make_line_observation(observation_id, wavelength_nm, observed, sigma, provenance),
        observed,
    )


def parameter_specs_line(
    bounds_te: tuple[float, float],
    bounds_ne: tuple[float, float],
    *,
    initial_te: float = 2.0,
    initial_ne: float = 1.0e17,
    map_priors: bool = False,
    prior_std_log: float = 0.5,
    prior_center_te: float = 2.0,
    prior_center_ne: float = 1.0e17,
) -> tuple[ParameterSpec, ParameterSpec]:
    te_spec = ParameterSpec(
        name="electron_temperature_eV",
        unit="eV",
        role="free",
        value=float(np.clip(initial_te, bounds_te[0] * 1.001, bounds_te[1] * 0.999)),
        lower=bounds_te[0],
        upper=bounds_te[1],
        transform="log",
        scale=1.0,
        prior_mean_transformed=math.log(prior_center_te) if map_priors else None,
        prior_std_transformed=prior_std_log if map_priors else None,
    )
    ne_spec = ParameterSpec(
        name="electron_density_m3",
        unit="m-3",
        role="free",
        value=float(np.clip(initial_ne, bounds_ne[0] * 1.001, bounds_ne[1] * 0.999)),
        lower=bounds_ne[0],
        upper=bounds_ne[1],
        transform="log",
        scale=1.0,
        prior_mean_transformed=math.log(prior_center_ne) if map_priors else None,
        prior_std_transformed=prior_std_log if map_priors else None,
    )
    return te_spec, ne_spec


def fit_line_vector(
    model: LineVectorModel,
    observation: DiagnosticObservation,
    *,
    problem_id: str,
    bounds_te: tuple[float, float] = (1.0, 4.5),
    bounds_ne: tuple[float, float] = (1.0e15, 1.0e18),
    initial_te: float = 2.0,
    initial_ne: float = 1.0e17,
    additional_starts: tuple[tuple[float, float], ...] = (),
    max_evaluations: int = 300,
    relative_tolerance: float = 1.0e-3,
    method: str = "wls",
) -> dict[str, Any]:
    assert_truth_isolated(dict(observation.source_provenance))
    if method not in ("wls", "map"):
        raise ValueError("method must be wls or map")
    te_spec, ne_spec = parameter_specs_line(
        bounds_te,
        bounds_ne,
        initial_te=initial_te,
        initial_ne=initial_ne,
        map_priors=method == "map",
    )
    problem = InferenceProblem(
        problem_id=problem_id,
        forward_model=ForwardModelIdentity(
            model_id="paper01-line-vector-model",
            model_family="custom",
            population_model="aligned_23state_line_vector_proxy",
            transfer_mode="optically_thin",
            source_hashes={"aligned_23state_identity": model.nominal_identity},
            review_status="simulation_assumption_only",
        ),
        parameters=(te_spec, ne_spec),
        likelihood="gaussian_map" if method == "map" else "gaussian_wls",
        optimizer="trf_map_multistart" if method == "map" else "trf_wls_multistart",
        additional_starts_physical=tuple((float(a), float(b)) for a, b in additional_starts),
        max_evaluations=max_evaluations,
        relative_solution_tolerance=relative_tolerance,
        evidence_level="E3",
    )
    forward_calls = {"count": 0}

    def audited_forward(physical: dict[str, float]) -> np.ndarray:
        allowed = {"electron_temperature_eV", "electron_density_m3"}
        if not set(physical).issubset(allowed):
            raise ValueError(f"unexpected predictor input keys: {sorted(physical)}")
        assert_truth_isolated(physical)
        forward_calls["count"] += 1
        return model.vector(
            physical["electron_temperature_eV"], physical["electron_density_m3"],
        )

    bound = BoundInferenceProblem(
        problem=problem,
        observation=observation,
        forward_predictor=audited_forward,
    )
    result = solve_inference_problem(bound)
    estimated = result.estimated_physical
    evaluation = {
        "electron_temperature_eV": (
            float(te_spec.value) if estimated is None
            else float(estimated["electron_temperature_eV"])
        ),
        "electron_density_m3": (
            float(ne_spec.value) if estimated is None
            else float(estimated["electron_density_m3"])
        ),
    }
    identifiability = analyze_local_identifiability(
        bound,
        evaluation_physical=evaluation,
        relative_steps=1.0e-4,
        relative_threshold=1.0e-8,
    )
    reliability = assess_diagnostic_reliability(
        result, is_locally_full_rank=identifiability.is_locally_full_rank,
    )
    return {
        "result": result,
        "bound": bound,
        "evaluation_physical": evaluation,
        "identifiability": identifiability,
        "reliability": reliability,
        "estimated_temperature_eV": (
            None if estimated is None
            else float(estimated["electron_temperature_eV"])
        ),
        "estimated_density_m3": (
            None if estimated is None
            else float(estimated["electron_density_m3"])
        ),
        "identifiability_evaluation_point": evaluation,
        "evaluation_point_origin": (
            "estimated_solution" if result.status == "converged" and estimated is not None
            else "initial_point_after_nonconvergence"
        ),
        "fit_status": result.status,
        "truth_isolation_forward_calls": forward_calls["count"],
    }


def line_vector_predictor(model: LineVectorModel) -> Any:
    return lambda physical: model.vector(
        physical["electron_temperature_eV"], physical["electron_density_m3"],
    )
