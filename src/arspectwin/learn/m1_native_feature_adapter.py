"""Label-free native observation projection using the exact frozen M1 CPU operators."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal

import numpy as np
from pydantic import Field

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn import common_bands as bands
from arspectwin.learn import native_local_lines as lines
from arspectwin.learn.m1_frozen_predictor import (
    FeatureObservation,
    FrozenFeaturePredictors,
    merge_sources,
    pin,
    read_json,
)
from arspectwin.schemas import StrictModel


class NativeObservation(StrictModel):
    """Observable SI values only. Configuration truth is not part of this boundary."""

    schema_version: Literal["1.0.0"]
    observation_id: str = Field(min_length=1)
    source_kind: Literal["simulation_development"]
    profile_id: str
    instrument_config_sha256: str
    wavelength_medium: Literal["air", "vacuum"]
    metadata_SI: tuple[float, float, float, float]
    pixel_edges_m: tuple[float, ...]
    pixel_centers_m: tuple[float, ...]
    observed_counts: tuple[float, ...]
    sigma_counts: tuple[float, ...]
    usable_mask: tuple[Annotated[bool, Field(strict=True)], ...]
    exposure_s: float
    noise_mode: Literal["off", "shot_read"]
    source_status: str = Field(min_length=1)
    count_definition: Literal["detector_integrated_counts"] = "detector_integrated_counts"


@dataclass(frozen=True)
class ProjectionBundle:
    profile_id: str
    instrument_config_sha256: str
    wavelength_medium: Literal["air", "vacuum"]
    metadata_SI: tuple[float, float, float, float]
    feature_names: dict[str, tuple[str, ...]]
    common: bands.BandGeometry
    local: lines.LocalGeometry


@dataclass(frozen=True)
class ProjectedObservation:
    observation_id: str
    status: str
    eligible: bool
    eligibility_reason: str
    error: dict[str, str] | None
    feature_names: dict[str, tuple[str, ...]]
    common_rate_counts_s: Any
    local_rate_counts_s: Any
    common_plus_local_rate_counts_s: Any
    common_valid_mask: Any
    local_valid_mask: Any
    common_feature_status: Any
    local_feature_status: Any
    joint_covariance_counts2_s2: Any
    projection_evaluation_count: int


def blank(
    observation: NativeObservation,
    bundle: ProjectionBundle,
    status: str,
    error: Exception | None = None,
    count: int = 0,
) -> ProjectedObservation:
    b, q = len(bundle.common.weights), len(bundle.local.operator)
    return ProjectedObservation(
        observation.observation_id,
        status,
        False,
        status,
        None if error is None else dict(type=type(error).__name__, message=str(error)),
        bundle.feature_names,
        np.full(b, np.nan),
        np.full(q, np.nan),
        np.full(b + q, np.nan),
        np.zeros(b, bool),
        np.zeros(q, bool),
        np.full(b, status),
        np.full(q, status),
        np.full((b + q, b + q), np.nan),
        count,
    )


def project_native(o: NativeObservation, bundle: ProjectionBundle) -> ProjectedObservation:
    """Reuse CPU W*c/t, A*c/t and conditional covariance, with no imputation/refitting.

    The primary model uses fractional-overlap common bands and native-centre local
    features. Saved alternate geometries are not compatible model inputs. Complete
    common AND local support is shared by all six arms, exactly as in stage106.
    """
    if bundle.common.mode != "fractional_overlap" or bundle.local.mode != "native_centers":
        raise ValueError("frozen primary geometry required; ablations cannot feed the model")
    if o.source_status not in {"sampled", "saturation_limited"}:
        return blank(o, bundle, "failed_upstream")
    edges, centers, counts, sigma, usable = (
        np.asarray(o.pixel_edges_m),
        np.asarray(o.pixel_centers_m),
        np.asarray(o.observed_counts),
        np.asarray(o.sigma_counts),
        np.asarray(o.usable_mask),
    )
    if (
        o.profile_id != bundle.profile_id
        or o.instrument_config_sha256 != bundle.instrument_config_sha256
        or o.wavelength_medium != bundle.wavelength_medium
        or o.metadata_SI != bundle.metadata_SI
        or not np.array_equal(edges, bundle.common.pixel_edges_m)
        or not np.array_equal(edges, bundle.local.pixel_edges_m)
        or not np.array_equal(centers, bundle.local.pixel_centers_m)
        or counts.shape != centers.shape
        or sigma.shape != centers.shape
        or usable.shape != centers.shape
        or usable.dtype != np.bool_
    ):
        return blank(o, bundle, "failed_input_contract")
    if not np.isfinite(o.exposure_s) or o.exposure_s <= 0:
        return blank(o, bundle, "failed_invalid_exposure")
    # Identical to the frozen native dataset's feature_mask rule, not a zero fill.
    mask = usable & np.isfinite(counts) & np.isfinite(sigma) & (sigma > 0)
    t = np.asarray([o.exposure_s])
    try:
        common = bands.extract_common_bands(bundle.common, counts[None], sigma[None], mask[None], t)
        local = lines.extract_local_lines(bundle.local, counts[None], sigma[None], mask[None], t)
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            cross = (
                (bundle.common.weights * np.where(mask, sigma, 0)[None] ** 2)
                @ bundle.local.operator.T
                / o.exposure_s**2
            )
        if not np.isfinite(cross).all():
            raise FloatingPointError("cross covariance overflow")
        cross = np.where(common.valid[0, :, None] & local.valid[0, None, :], cross, np.nan)
        covariance = np.block(
            [[common.covariance_counts2_s2[0], cross], [cross.T, local.covariance_counts2_s2[0]]]
        )
        complete = bool(common.valid.all() and local.valid.all())
        status = (
            "excluded_noise_off"
            if o.noise_mode == "off"
            else "incomplete_features"
            if not complete
            else "ready"
        )
        return ProjectedObservation(
            o.observation_id,
            status,
            complete and o.noise_mode != "off",
            status,
            None,
            bundle.feature_names,
            common.rate_counts_s[0],
            local.rate_counts_s[0],
            np.concatenate((common.rate_counts_s[0], local.rate_counts_s[0])),
            common.valid[0],
            local.valid[0],
            common.status[0],
            local.status[0],
            covariance,
            1,
        )
    except (ValueError, FloatingPointError, np.linalg.LinAlgError) as error:
        return blank(o, bundle, "failed_projection_numerical", error, 1)


def feature_observation(
    o: NativeObservation, projected: ProjectedObservation, contract: dict[str, Any]
) -> FeatureObservation:
    kind = contract["input_kind"]
    if (
        kind not in projected.feature_names
        or tuple(contract["feature_names"]) != projected.feature_names[kind]
    ):
        raise ValueError("exact frozen feature order required")
    values = {
        "common_only": projected.common_rate_counts_s,
        "local_only": projected.local_rate_counts_s,
        "common_plus_local": projected.common_plus_local_rate_counts_s,
    }[kind]
    return FeatureObservation(
        schema_version="1.0.0",
        observation_id=o.observation_id,
        feature_contract_sha256=contract["feature_contract_sha256"],
        feature_names=tuple(contract["feature_names"]),
        rate_counts_s=tuple(values),
        exposure_s=o.exposure_s,
        metadata_SI=o.metadata_SI,
        profile_id=o.profile_id,
        instrument_config_sha256=o.instrument_config_sha256,
        wavelength_medium=o.wavelength_medium,
        eligible=projected.eligible,
        eligibility_reason=projected.eligibility_reason,
    )


class FrozenProjectionCatalog:
    """Load only already-hash-bound primary operators, not datasets, labels or replay validators."""

    def __init__(self, predictors: FrozenFeaturePredictors, common_root: Path, local_root: Path):
        self.predictors = predictors
        self.common_root, self.local_root = common_root.resolve(), local_root.resolve()
        bound = {r["path"]: r["sha256"] for r in predictors.sources}
        self.sources: list[dict[str, Any]] = []

        def admitted(path: Path) -> Path:
            record = pin(path)
            if bound.get(record["path"]) != record["sha256"]:
                raise ValueError("projection dependency outside frozen training lineage")
            self.sources.append(record)
            return path

        common = read_json(admitted(self.common_root / "common-bands.manifest.json"))
        local = read_json(admitted(self.local_root / "local-lines.manifest.json"))
        names = {kind: tuple(value) for kind, value in predictors.cohort["feature_names"].items()}
        if (
            common["projection_mode"] != "fractional_overlap"
            or local["config"]["projection_mode"] != "native_centers"
            or names["common_only"] != tuple(common["feature_names"])
            or names["local_only"] != tuple(local["feature_names"])
            or names["common_plus_local"] != names["common_only"] + names["local_only"]
            or any(unit != "counts/s" for unit in common["feature_units"] + local["feature_units"])
            or local["cohort"]["source_context_id"] != predictors.cohort["source_context_id"]
        ):
            raise ValueError("projection primary protocol/names/units/context mismatch")
        self.catalog = local["catalog"]
        self.bundles: dict[str, ProjectionBundle] = {}
        common_profiles = {p["profile_id"]: p for p in common["profiles"]}
        local_profiles = {p["profile_id"]: p for p in local["profiles"]}
        if set(common_profiles) != set(local_profiles) or set(local_profiles) != set(
            predictors.cohort["nominal_profiles"]
        ):
            raise ValueError("exact paired nominal profile inventory required")
        for profile, expected in predictors.cohort["nominal_profiles"].items():
            cp, lp = common_profiles[profile], local_profiles[profile]
            if cp["instrument"] != lp["instrument"] or lp["instrument"] != expected:
                raise ValueError("frozen nominal instrument metadata mismatch")
            cgpath = (self.common_root / cp["geometry_file"]).resolve()
            lgpath = (self.local_root / lp["geometry_file"]).resolve()
            if not cgpath.is_relative_to(self.common_root) or not lgpath.is_relative_to(
                self.local_root
            ):
                raise ValueError("projection geometry path escape")
            with np.load(admitted(cgpath), allow_pickle=False) as raw:
                cg = bands.BandGeometry(
                    mode="fractional_overlap",
                    **{
                        k: raw[k].copy()
                        for k in bands.BandGeometry.__dataclass_fields__
                        if k != "mode"
                    },
                )
            with np.load(admitted(lgpath), allow_pickle=False) as raw:
                local_values: dict[str, Any] = {
                    k: str(raw[k].item()) if k == "mode" else raw[k].copy()
                    for k in lines.LocalGeometry.__dataclass_fields__
                }
                lg = lines.LocalGeometry(**local_values)
            for geometry in (cg, lg):
                for key in geometry.__dataclass_fields__:
                    value = getattr(geometry, key)
                    if isinstance(value, np.ndarray):
                        value.setflags(write=False)
            fwhm = expected["ilsf_fwhm_m"]
            metadata = (expected["pixel_width_m"], fwhm[0], *expected["wavelength_bounds_m"])
            if (
                not np.array_equal(cg.pixel_edges_m, lg.pixel_edges_m)
                or lg.mode != "native_centers"
                or cg.weights.shape[0] != len(names["common_only"])
                or lg.operator.shape[0] != len(names["local_only"])
            ):
                raise ValueError("paired primary operator dimensions/grid mismatch")
            self.bundles[profile] = ProjectionBundle(
                profile,
                expected["instrument_config_sha256"],
                expected["wavelength_medium"],
                metadata,
                names,
                cg,
                lg,
            )
        self.sources = merge_sources(
            [
                *predictors.sources,
                *self.sources,
                pin(Path(__file__)),
                pin(Path(bands.__file__)),
                pin(Path(lines.__file__)),
            ]
        )
        self.check()

    def check(self) -> None:
        check_sources(self.sources)
