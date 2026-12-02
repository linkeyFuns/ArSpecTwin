"""Analytic Gaussian intrinsic/ILSF-width identifiability audit for M1."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_systematic_mismatch import (
    _load_source,
    validate_m1_systematic_mismatch,
)

EquivalentStatus = Literal[
    "no_real_solution", "below_lower_bound", "inside_bounds", "above_upper_bound"
]
METHOD = "analytic_gaussian_variance_sum_and_fixed_ilsf_bound_audit"
PHYSICAL_IDENTITY = (
    "combined_sigma_m^2 = intrinsic_sigma_m^2 + "
    "(ilsf_fwhm_m / 2sqrt(2ln2))^2"
)
GAUSSIAN_FWHM_FACTOR = 2.0 * np.sqrt(2.0 * np.log(2.0))


@dataclass(frozen=True)
class M1IlsfWidthIdentifiabilityRow:
    case_id: str
    scenario_id: str
    truth_intrinsic_sigma_m: float
    truth_ilsf_fwhm_m: float
    nominal_ilsf_fwhm_m: float
    combined_sigma_m: float
    nominal_equivalent_intrinsic_sigma_m: float | None
    equivalent_status: EquivalentStatus
    observed_nominal_fit_status: str
    predicted_boundary_matches_observed: bool


@dataclass(frozen=True)
class M1IlsfWidthIdentifiability:
    input_files: tuple[tuple[str, Path, str], ...]
    lower_intrinsic_sigma_m: float
    upper_intrinsic_sigma_m: float
    rows: tuple[M1IlsfWidthIdentifiabilityRow, ...]


@dataclass(frozen=True)
class WrittenM1IlsfWidthIdentifiability:
    directory: Path
    manifest_path: Path


@dataclass(frozen=True)
class ValidatedM1IlsfWidthIdentifiability:
    row_count: int
    predicted_boundary_count: int
    observed_boundary_count: int
    agreement_count: int
    manifest_file_sha256: str


def _equivalent_intrinsic_sigma_m(
    truth_intrinsic_sigma_m: float,
    truth_ilsf_fwhm_m: float,
    nominal_ilsf_fwhm_m: float,
) -> float | None:
    """Keep combined Gaussian variance fixed under a changed assumed ILSF width."""
    values = (truth_intrinsic_sigma_m, truth_ilsf_fwhm_m, nominal_ilsf_fwhm_m)
    if not all(np.isfinite(value) and value > 0.0 for value in values):
        raise ValueError("Gaussian widths must be positive and finite")
    variance_m2 = (
        truth_intrinsic_sigma_m**2
        + (truth_ilsf_fwhm_m / GAUSSIAN_FWHM_FACTOR) ** 2
        - (nominal_ilsf_fwhm_m / GAUSSIAN_FWHM_FACTOR) ** 2
    )
    return float(np.sqrt(variance_m2)) if variance_m2 > 0.0 else None


def _equivalent_status(
    equivalent_intrinsic_sigma_m: float | None,
    lower_intrinsic_sigma_m: float,
    upper_intrinsic_sigma_m: float,
) -> EquivalentStatus:
    if not (
        np.isfinite(lower_intrinsic_sigma_m)
        and np.isfinite(upper_intrinsic_sigma_m)
        and 0.0 < lower_intrinsic_sigma_m < upper_intrinsic_sigma_m
    ):
        raise ValueError("intrinsic-width bounds must be positive and ordered")
    if equivalent_intrinsic_sigma_m is None:
        return "no_real_solution"
    if not np.isfinite(equivalent_intrinsic_sigma_m) or equivalent_intrinsic_sigma_m <= 0.0:
        raise ValueError("equivalent intrinsic width must be positive and finite")
    if equivalent_intrinsic_sigma_m < lower_intrinsic_sigma_m:
        return "below_lower_bound"
    if equivalent_intrinsic_sigma_m > upper_intrinsic_sigma_m:
        return "above_upper_bound"
    return "inside_bounds"


def build_m1_ilsf_width_identifiability(
    mismatch_directory: str | Path,
) -> M1IlsfWidthIdentifiability:
    """Explain fixed-ILSF boundary results without pretending to fit two free widths."""
    root = Path(mismatch_directory).resolve()
    validated = validate_m1_systematic_mismatch(root)
    mismatch_manifest_path = root / "m1-systematic-mismatch.manifest.json"
    mismatch_arrays_path = root / "m1-systematic-mismatch.npz"
    payload: dict[str, Any] = json.loads(mismatch_manifest_path.read_text(encoding="utf-8"))
    nominal_source_path = Path(payload["input_files"][0]["path"]).parent
    nominal = _load_source(nominal_source_path)
    nominal_fwhm_m = float(nominal.model.ilsf_fwhm_m[0])
    lower_m = float(nominal.config.lower_bounds[2])
    upper_m = float(nominal.config.upper_bounds[2])
    specs = {item.scenario_id: item for item in nominal.specs}
    rows: list[M1IlsfWidthIdentifiabilityRow] = []
    for item in payload["rows"]:
        if item["kind"] != "ilsf_fwhm" or item["arm"] != "nominal_assumption":
            continue
        scenario_id = item["scenario_id"]
        if scenario_id not in specs:
            raise ValueError("ILSF audit scenario is absent from nominal source")
        intrinsic_m = float(specs[scenario_id].intrinsic_gaussian_sigma_m)
        truth_fwhm_m = float(item["truth_ilsf_fwhm_nm"]) * 1e-9
        equivalent_m = _equivalent_intrinsic_sigma_m(intrinsic_m, truth_fwhm_m, nominal_fwhm_m)
        equivalent_status = _equivalent_status(equivalent_m, lower_m, upper_m)
        expected_boundary = equivalent_status != "inside_bounds"
        observed_boundary = item["status"] == "boundary_limited"
        combined_m = float(np.hypot(intrinsic_m, truth_fwhm_m / GAUSSIAN_FWHM_FACTOR))
        rows.append(
            M1IlsfWidthIdentifiabilityRow(
                case_id=item["case_id"],
                scenario_id=scenario_id,
                truth_intrinsic_sigma_m=intrinsic_m,
                truth_ilsf_fwhm_m=truth_fwhm_m,
                nominal_ilsf_fwhm_m=nominal_fwhm_m,
                combined_sigma_m=combined_m,
                nominal_equivalent_intrinsic_sigma_m=equivalent_m,
                equivalent_status=equivalent_status,
                observed_nominal_fit_status=item["status"],
                predicted_boundary_matches_observed=expected_boundary == observed_boundary,
            )
        )
    if not rows:
        raise ValueError("ILSF audit requires at least one ILSF mismatch row")
    inputs = (
        ("mismatch_manifest", mismatch_manifest_path, validated.manifest_file_sha256),
        ("mismatch_arrays", mismatch_arrays_path, file_sha256(mismatch_arrays_path)),
        ("nominal_source_manifest", nominal.manifest_path, nominal.manifest_sha256),
    )
    return M1IlsfWidthIdentifiability(inputs, lower_m, upper_m, tuple(rows))


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_m1_ilsf_width_identifiability(
    result: M1IlsfWidthIdentifiability, directory: str | Path
) -> WrittenM1IlsfWidthIdentifiability:
    for label, path, digest in result.input_files:
        if file_sha256(path) != digest:
            raise ValueError(f"ILSF width audit input changed before write: {label}")
    root = Path(directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite ILSF width audit: {root}")
    root.mkdir(parents=True, exist_ok=False)
    manifest_path = root / "m1-ilsf-width-identifiability.manifest.json"
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "physical_identity": PHYSICAL_IDENTITY,
        "independent_width_information_from_this_line_operator": False,
        "lower_intrinsic_sigma_m": result.lower_intrinsic_sigma_m,
        "upper_intrinsic_sigma_m": result.upper_intrinsic_sigma_m,
        "input_files": [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in result.input_files
        ],
        "rows": [asdict(row) for row in result.rows],
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return WrittenM1IlsfWidthIdentifiability(root, manifest_path)


def validate_m1_ilsf_width_identifiability(
    directory: str | Path,
) -> ValidatedM1IlsfWidthIdentifiability:
    root = Path(directory).resolve()
    manifest_path = root / "m1-ilsf-width-identifiability.manifest.json"
    payload: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (
        payload.get("schema_version") != "1.0.0"
        or payload.get("validation_status") != "simulation_assumptions_only"
        or payload.get("method") != METHOD
        or payload.get("physical_identity") != PHYSICAL_IDENTITY
        or payload.get("independent_width_information_from_this_line_operator") is not False
        or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    ):
        raise ValueError("ILSF width audit manifest identity is invalid")
    inputs = payload.get("input_files")
    if not isinstance(inputs, list) or [item["label"] for item in inputs] != [
        "mismatch_manifest",
        "mismatch_arrays",
        "nominal_source_manifest",
    ]:
        raise ValueError("ILSF width audit inputs are invalid")
    for item in inputs:
        if file_sha256(Path(item["path"])) != item["sha256"]:
            raise ValueError(f"ILSF width audit input hash mismatch: {item['label']}")
    rebuilt = build_m1_ilsf_width_identifiability(Path(inputs[0]["path"]).parent)
    if (
        payload.get("lower_intrinsic_sigma_m") != rebuilt.lower_intrinsic_sigma_m
        or payload.get("upper_intrinsic_sigma_m") != rebuilt.upper_intrinsic_sigma_m
        or payload.get("rows") != [asdict(row) for row in rebuilt.rows]
        or inputs
        != [
            {"label": label, "path": str(path), "sha256": digest}
            for label, path, digest in rebuilt.input_files
        ]
    ):
        raise ValueError("ILSF width audit differs from replayed input")
    rows = rebuilt.rows
    return ValidatedM1IlsfWidthIdentifiability(
        row_count=len(rows),
        predicted_boundary_count=sum(row.equivalent_status != "inside_bounds" for row in rows),
        observed_boundary_count=sum(
            row.observed_nominal_fit_status == "boundary_limited" for row in rows
        ),
        agreement_count=sum(row.predicted_boundary_matches_observed for row in rows),
        manifest_file_sha256=file_sha256(manifest_path),
    )
