"""Hash-bound state-resolved Maxwellian stepwise coefficient CSV input.

Review labels are supplied provenance declarations, not fresh human approval.
No mean-energy/E-N conversion, interpolation, or cross-section inference occurs.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field

from arspectwin.atomic import load_atomic_snapshot
from arspectwin.atomic.io import file_sha256
from arspectwin.common.filesystem import reject_linked_path
from arspectwin.kinetics.maxwellian_network import MaxwellianReferenceNetwork
from arspectwin.kinetics.stepwise_4s4p import (
    StepwiseAssembly,
    StepwiseExcitationCoefficient,
    add_stepwise_pairs,
    validate_stepwise_coefficients,
)
from arspectwin.schemas import AtomicSnapshot, StrictModel

CSV_COLUMNS = (
    "process_id",
    "lower_level_id",
    "upper_level_id",
    "electron_temperature_eV",
    "atomic_gap_eV",
    "rate_coefficient_m3_s",
)


class StepwiseProvenance(StrictModel):
    source_reference: str = Field(min_length=1)
    data_kind: Literal["source_supported", "synthetic_only"]
    review_status: Literal["reviewed", "unreviewed", "test_only"]
    derivation: str = Field(min_length=1)
    redistribution_allowed: bool


class StepwiseRateManifest(StrictModel):
    schema_version: Literal["1.0.0"]
    atomic_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    coefficient_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    distribution_model: Literal["Maxwellian"]
    temperature_axis: Literal["electron_temperature_eV"]
    rate_unit: Literal["m3/s"]
    coverage_mode: Literal["declared_subset", "complete_4s4p"]
    provenance: StepwiseProvenance


@dataclass(frozen=True)
class StepwiseRateSelection:
    coefficients: tuple[StepwiseExcitationCoefficient, ...]
    temperature_eV: float
    atomic_snapshot: AtomicSnapshot
    manifest: StepwiseRateManifest
    source_review_satisfied: bool
    source_bindings: tuple[dict[str, Any], ...]


def load_stepwise_rate_selection(
    coefficient_path: Path,
    manifest_path: Path,
    atomic_path: Path,
    *,
    electron_temperature_eV: float,
    require_source_review: bool = True,
) -> StepwiseRateSelection:
    """Read all rows strictly, then select an exact stored Te without interpolation."""
    if (
        type(require_source_review) is not bool
        or isinstance(electron_temperature_eV, bool)
        or not math.isfinite(electron_temperature_eV)
        or electron_temperature_eV <= 0
    ):
        raise ValueError("positive finite explicit temperature and boolean review policy required")
    for path in (coefficient_path, manifest_path, atomic_path):
        reject_linked_path(path.absolute())
    manifest = StepwiseRateManifest.model_validate(
        yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    )
    if (
        file_sha256(coefficient_path) != manifest.coefficient_sha256
        or file_sha256(atomic_path) != manifest.atomic_sha256
    ):
        raise ValueError("coefficient/atomic file identity mismatch")
    review = (
        manifest.provenance.data_kind == "source_supported"
        and manifest.provenance.review_status == "reviewed"
    )
    if require_source_review and not review:
        raise ValueError("source review declarations do not satisfy scientific-input policy")
    atomic = load_atomic_snapshot(atomic_path).snapshot
    by_temperature: dict[float, list[StepwiseExcitationCoefficient]] = {}
    pair_for_id: dict[str, tuple[str, str]] = {}
    with coefficient_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != CSV_COLUMNS:
            raise ValueError("exact state-resolved coefficient CSV columns required")
        for row in reader:
            if set(row) != set(CSV_COLUMNS) or any(value is None for value in row.values()):
                raise ValueError("malformed coefficient CSV row")
            temperature = float(row["electron_temperature_eV"])
            if not math.isfinite(temperature) or temperature <= 0:
                raise ValueError("positive finite stored electron temperature required")
            record = StepwiseExcitationCoefficient(
                row["process_id"],
                row["lower_level_id"],
                row["upper_level_id"],
                float(row["atomic_gap_eV"]),
                float(row["rate_coefficient_m3_s"]),
            )
            pair = (record.lower_level_id, record.upper_level_id)
            if record.process_id in pair_for_id and pair_for_id[record.process_id] != pair:
                raise ValueError("one stepwise process identity cannot name different state pairs")
            pair_for_id[record.process_id] = pair
            by_temperature.setdefault(temperature, []).append(record)
    if not by_temperature:
        raise ValueError("empty coefficient template is not runnable rate data")
    for records in by_temperature.values():
        validate_stepwise_coefficients(atomic, tuple(records), coverage_mode=manifest.coverage_mode)
    if electron_temperature_eV not in by_temperature:
        raise ValueError("requested temperature absent; no interpolation or mean-energy relabeling")
    return StepwiseRateSelection(
        tuple(by_temperature[electron_temperature_eV]),
        electron_temperature_eV,
        atomic,
        manifest,
        review,
        tuple(
            {
                "role": "frozen_prediction_source",
                "path": str(path.resolve()),
                "sha256": file_sha256(path),
            }
            for path in (coefficient_path, manifest_path, atomic_path)
        ),
    )


def attach_stepwise_selection(
    base: MaxwellianReferenceNetwork,
    selection: StepwiseRateSelection,
    *,
    electron_density_m3: float,
    include_excitation: bool,
    include_deexcitation: bool,
    require_source_review: bool = True,
) -> StepwiseAssembly:
    """Use the loaded atomic identity, Te and coverage together, never a second Te."""
    if type(require_source_review) is not bool:
        raise ValueError("boolean source review policy required")
    if require_source_review and not selection.source_review_satisfied:
        raise ValueError("source review policy not satisfied by selected coefficients")
    return add_stepwise_pairs(
        base,
        selection.atomic_snapshot,
        selection.coefficients,
        electron_temperature_eV=selection.temperature_eV,
        electron_density_m3=electron_density_m3,
        distribution_model=selection.manifest.distribution_model,
        coverage_mode=selection.manifest.coverage_mode,
        include_excitation=include_excitation,
        include_deexcitation=include_deexcitation,
    )
