"""Read-only import of the ArSpecTwin profile for spectra-object/1."""

from __future__ import annotations

from itertools import pairwise
from math import isfinite
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from pydantic import AwareDatetime, ConfigDict, Field, JsonValue

from arspectwin.atomic.io import normalize_sha256, read_verified_bytes
from arspectwin.schemas import StrictModel, WavelengthMedium

_DIGEST = Annotated[str, Field(pattern=r"^(sha256:)?[0-9a-fA-F]{64}$")]
_FINITE = Annotated[float, Field(strict=True, allow_inf_nan=False)]
_POSITIVE = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]
_NONNEGATIVE = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
_COUNTS = Annotated[int, Field(strict=True, ge=0)]
_EXTENSION = "arspectwin_oes_exchange"


class _ObjectField(StrictModel):
    """Project the used fields of the independently versioned upstream schema."""

    model_config = ConfigDict(extra="ignore")


class _Axis(_ObjectField):
    quantity: Literal["wavelength"]
    unit: Literal["nm", "m"]
    values: tuple[_POSITIVE, ...] = Field(min_length=1)
    interpolated: bool = False


class _Measure(_ObjectField):
    name: str
    quantity: str
    unit: str
    values: tuple[JsonValue, ...]
    sigma: tuple[_NONNEGATIVE | None, ...] | None = None
    sigma_origin: str = "none"
    missing_semantics: dict[str, JsonValue] = Field(default_factory=dict)


class _Provenance(_ObjectField):
    source_paths: tuple[str, ...] = Field(min_length=1)
    source_sha256: dict[str, _DIGEST]
    recipe: dict[str, JsonValue] = Field(min_length=1)


class _Quality(_ObjectField):
    state: Literal["complete"]


class _SpectraObject(_ObjectField):
    schema_version: Literal["spectra-object/1"]
    id: str = Field(min_length=1)
    version: int = Field(strict=True, gt=0)
    created_at: str = Field(min_length=1)
    content_sha256: _DIGEST
    raw_bytes: int = Field(strict=True, gt=0)
    axes: tuple[_Axis, ...] = Field(min_length=1, max_length=1)
    measures: tuple[_Measure, ...]
    provenance: _Provenance
    quality: _Quality
    relations: tuple[dict[str, JsonValue], ...]
    extensions: dict[str, JsonValue]
    semantic_tags: tuple[str, ...] = ()


class _ExchangeFields(StrictModel):
    acquisition_id: str = Field(min_length=1)
    acquired_at: AwareDatetime
    exposure_s: tuple[_POSITIVE, ...]
    instrument_id: str = Field(min_length=1)
    calibration_id: str = Field(min_length=1)
    calibration_path: str = Field(min_length=1)
    wavelength_medium: WavelengthMedium
    primary_raw_path: str = Field(min_length=1)
    raw_measure: str
    processed_measure: str
    usable_mask: tuple[Annotated[bool, Field(strict=True)], ...]
    mask_reasons: tuple[tuple[str, ...], ...]
    covariance: tuple[tuple[_FINITE, ...], ...] | None = None
    parent_source_paths: dict[str, str] = Field(min_length=1)
    processing_history: tuple[dict[str, JsonValue], ...] = Field(min_length=1)


class _ExchangeExtension(StrictModel):
    schema_version: Literal["arspectwin-oes-exchange/1"]
    fields: _ExchangeFields


class ImportedSpectraObject(StrictModel):
    """Interchange result. The EXP-AR gate is independent of successful import."""

    schema_version: Literal["arspectwin-imported-spectra/1"] = "arspectwin-imported-spectra/1"
    scientific_approval: Literal["not_evaluated"] = "not_evaluated"
    upstream_object_id: str
    upstream_version: int
    upstream_created_at: str
    upstream_object_file_sha256: _DIGEST
    content_sha256: _DIGEST
    wavelength_medium: WavelengthMedium
    wavelength_m: tuple[_POSITIVE, ...]
    raw_counts: tuple[_COUNTS, ...]
    processed_intensity: tuple[_FINITE | None, ...]
    processed_intensity_unit: str
    processed_missing_semantics: dict[str, JsonValue]
    usable_mask: tuple[bool, ...]
    mask_reasons: tuple[tuple[str, ...], ...]
    variance: tuple[_NONNEGATIVE | None, ...] | None
    covariance: tuple[tuple[_FINITE, ...], ...] | None
    uncertainty_basis: str
    acquisition_id: str
    acquired_at: AwareDatetime
    exposure_s: tuple[_POSITIVE, ...]
    instrument_id: str
    calibration_id: str
    calibration_sha256: _DIGEST
    source_sha256: dict[str, _DIGEST]
    parent_sha256: dict[str, _DIGEST]
    relations: tuple[dict[str, JsonValue], ...]
    processing_history: tuple[dict[str, JsonValue], ...]
    upstream_recipe: dict[str, JsonValue]
    semantic_tags: tuple[str, ...] = ()


def _verify_sources(
    obj: _SpectraObject, fields: _ExchangeFields, root: Path,
) -> tuple[dict[str, str], dict[str, str]]:
    paths = obj.provenance.source_paths
    if len(paths) != len(set(paths)) or set(paths) != set(obj.provenance.source_sha256):
        raise ValueError("spectra-object source paths and digests must match one-to-one")
    if any(
        path not in paths for path in (
            fields.primary_raw_path, fields.calibration_path, *fields.parent_source_paths.values(),
        )
    ):
        raise ValueError("raw, calibration and parent paths must be listed sources")
    parents = {record.get("target") for record in obj.relations
               if record.get("type") == "derived_from" and isinstance(record.get("target"), str)}
    if parents != set(fields.parent_source_paths) or obj.id in parents:
        raise ValueError("spectra-object parent sources must match the derived_from relations")
    source_hashes = {}
    for path in paths:
        relative = Path(path)
        resolved = (root / relative).resolve()
        if relative.anchor or not resolved.is_relative_to(root):
            raise ValueError("spectra-object source paths must remain below the data root")
        raw, digest = read_verified_bytes(resolved, obj.provenance.source_sha256[path])
        if path == fields.primary_raw_path and (
            len(raw) != obj.raw_bytes or digest != normalize_sha256(obj.content_sha256)
        ):
            raise ValueError("spectra-object raw size or content digest differs")
        source_hashes[path] = digest
    return source_hashes, {
        parent: source_hashes[path] for parent, path in fields.parent_source_paths.items()
    }


def import_spectra_object(
    path: Path, *, expected_sha256: str, data_root: Path,
) -> ImportedSpectraObject:
    """Read a declared wavelength profile and preserve the measured/processed separation."""
    content, digest = read_verified_bytes(path, expected_sha256)
    obj = _SpectraObject.model_validate_json(content)
    fields = _ExchangeExtension.model_validate(obj.extensions.get(_EXTENSION)).fields
    if fields.wavelength_medium not in (WavelengthMedium.AIR, WavelengthMedium.VACUUM):
        raise ValueError("spectra-object requires an explicit air or vacuum wavelength medium")
    sources, parents = _verify_sources(obj, fields, data_root.resolve())
    axis = obj.axes[0]
    if axis.interpolated or any(right <= left for left, right in pairwise(axis.values)):
        raise ValueError("spectra-object requires an unresampled increasing wavelength axis")

    measures = {measure.name: measure for measure in obj.measures}
    raw, processed = measures.get(fields.raw_measure), measures.get(fields.processed_measure)
    if len(measures) != len(obj.measures) or raw is None or processed is None or raw is processed:
        raise ValueError("spectra-object requires distinct named raw and processed measures")
    if raw.quantity != "raw_counts" or raw.unit != "count" or any(
        type(value) is not int or value < 0 for value in raw.values
    ):
        raise ValueError("raw-count measure requires nonnegative integer original counts")
    if processed.quantity != "processed_intensity" or not processed.unit.strip():
        raise ValueError("processed measure requires explicit intensity semantics and unit")
    size = len(axis.values)
    if any(len(values) != size for values in (
        raw.values, processed.values, fields.exposure_s, fields.usable_mask, fields.mask_reasons,
    )):
        raise ValueError("spectra-object values, exposures and masks must align with wavelength")
    for value, usable, reasons in zip(
        processed.values, fields.usable_mask, fields.mask_reasons, strict=True,
    ):
        if usable != (not reasons):
            raise ValueError("spectra-object masks must have explicit reasons for rejected points")
        if value is None and not usable:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
            raise ValueError("spectra-object processed intensity must be finite at usable points")
    variance: tuple[float | None, ...] | None = None
    covariance = fields.covariance
    if covariance is not None:
        if processed.sigma is not None or len(covariance) != size or any(
            len(row) != size for row in covariance
        ):
            raise ValueError("spectra-object covariance must align and cannot duplicate sigma")
        matrix = np.asarray(covariance, dtype=np.float64)
        scale = max(float(np.max(np.abs(matrix))), np.finfo(np.float64).tiny)
        if not np.array_equal(matrix, matrix.T) or np.any(matrix.diagonal() < 0) or (
            np.linalg.eigvalsh(matrix / scale)[0] < -1e-12
        ):
            raise ValueError("spectra-object covariance must be symmetric positive semidefinite")
        uncertainty_basis = "supplied_covariance"
    elif processed.sigma is not None:
        if processed.sigma_origin not in {"native", "poisson", "empirical"} or len(
            processed.sigma
        ) != size:
            raise ValueError("spectra-object sigma needs an origin and wavelength alignment")
        if any(sigma is None and usable for sigma, usable in zip(
            processed.sigma, fields.usable_mask, strict=True,
        )):
            raise ValueError("spectra-object sigma is missing at usable points")
        variance = tuple(None if sigma is None else sigma * sigma for sigma in processed.sigma)
        uncertainty_basis = processed.sigma_origin
    else:
        raise ValueError("spectra-object profile requires processed intensity uncertainty")
    return ImportedSpectraObject.model_validate({
        "upstream_object_id": obj.id,
        "upstream_version": obj.version,
        "upstream_created_at": obj.created_at,
        "upstream_object_file_sha256": digest,
        "content_sha256": normalize_sha256(obj.content_sha256),
        "wavelength_medium": fields.wavelength_medium,
        "wavelength_m": tuple(value * 1e-9 for value in axis.values)
        if axis.unit == "nm" else axis.values,
        "raw_counts": raw.values,
        "processed_intensity": processed.values,
        "processed_intensity_unit": processed.unit,
        "processed_missing_semantics": processed.missing_semantics,
        "usable_mask": fields.usable_mask,
        "mask_reasons": fields.mask_reasons,
        "variance": variance,
        "covariance": covariance,
        "uncertainty_basis": uncertainty_basis,
        "acquisition_id": fields.acquisition_id,
        "acquired_at": fields.acquired_at,
        "exposure_s": fields.exposure_s,
        "instrument_id": fields.instrument_id,
        "calibration_id": fields.calibration_id,
        "calibration_sha256": sources[fields.calibration_path],
        "source_sha256": sources,
        "parent_sha256": parents,
        "relations": obj.relations,
        "processing_history": fields.processing_history,
        "upstream_recipe": obj.provenance.recipe,
        "semantic_tags": obj.semantic_tags,
    })
