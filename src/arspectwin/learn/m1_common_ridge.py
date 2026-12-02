"""Group-balanced CPU ridge on saved band count rates; nominal-metadata ablation."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from arspectwin.datasets.m1_common_bands import CommonBandDataset
from arspectwin.learn.m1_ridge import group_metrics

FloatArray = NDArray[np.float64]
Mode = Literal["bands_only", "instrument_aware"]
Batch = tuple[FloatArray, FloatArray, FloatArray, FloatArray, NDArray[np.str_]]
NORMAL_EQUATION_RTOL = 1e-10
REPLAY_NORMALIZED_ATOL = 1e-10
DUPLICATE_FEATURE_RTOL = 1e-12
METADATA_NAMES = (
    "nominal_pixel_width_m",
    "nominal_constant_ilsf_fwhm_m",
    "nominal_wavelength_lower_m",
    "nominal_wavelength_upper_m",
)


def group_weights(groups: NDArray[np.str_]) -> FloatArray:
    """Sum one: equal group weight, then equal observation weight within each group."""
    if groups.ndim != 1 or not groups.size or np.any(groups == ""):
        raise ValueError("nonempty named physical groups required")
    unique, inverse, counts = np.unique(groups, return_inverse=True, return_counts=True)
    return np.asarray(1.0 / (unique.size * counts[inverse]), dtype=float)


def _metadata_coordinates(metadata_SI: FloatArray) -> FloatArray:
    if (
        metadata_SI.ndim != 2
        or metadata_SI.shape[1] != 4
        or (
            not np.isfinite(metadata_SI).all()
            or np.any(metadata_SI <= 0)
            or np.any(metadata_SI[:, 3] <= metadata_SI[:, 2])
        )
    ):
        raise ValueError("positive nominal metadata in metres with increasing bounds required")
    # Logs are dimensionless ratios to one metre; bounds are also divided by one metre.
    return np.column_stack((np.log(metadata_SI[:, :2] / 1.0), metadata_SI[:, 2:] / 1.0))


def _inputs(rates: FloatArray, exposure_s: FloatArray, metadata_SI: FloatArray) -> None:
    if rates.ndim != 2 or not rates.shape[0] or not rates.shape[1] or not np.isfinite(rates).all():
        raise ValueError("complete finite band count rates required; no imputation")
    if (
        exposure_s.shape != (rates.shape[0],)
        or not np.isfinite(exposure_s).all()
        or (np.any(exposure_s <= 0))
    ):
        raise ValueError("positive finite exposure in seconds required")
    if metadata_SI.shape != (rates.shape[0], 4):
        raise ValueError("metadata row alignment mismatch")
    _metadata_coordinates(metadata_SI)


def _mean_scale(values: FloatArray, weights: FloatArray) -> tuple[FloatArray, FloatArray]:
    mean = weights @ values
    scale = np.sqrt(weights @ ((values - mean) ** 2))
    if not np.isfinite(mean).all() or not np.isfinite(scale).all():
        raise ValueError("nonfinite weighted transform")
    return np.asarray(mean, dtype=float), np.asarray(np.where(scale > 1e-12, scale, 1.0))


@dataclass(frozen=True)
class GroupedRidgeModel:
    mode: Mode
    alpha: float
    rate_scale_counts_s: FloatArray
    base_mean: FloatArray
    base_scale: FloatArray
    metadata_mean: FloatArray
    metadata_scale: FloatArray
    feature_mean: FloatArray
    feature_scale: FloatArray
    target_mean_SI: FloatArray
    target_scale_SI: FloatArray
    coefficients: FloatArray

    def _raw_features(
        self,
        rates: FloatArray,
        exposure_s: FloatArray,
        metadata_SI: FloatArray,
    ) -> FloatArray:
        _inputs(rates, exposure_s, metadata_SI)
        if rates.shape[1] != self.rate_scale_counts_s.size:
            raise ValueError("band count differs from fitted model")
        # Input is already counts/s. Do not divide it by exposure again.
        base = np.column_stack(
            (np.arcsinh(rates / self.rate_scale_counts_s), np.log(exposure_s / 1.0))
        )
        base = (base - self.base_mean) / self.base_scale
        if self.mode == "bands_only":
            return np.asarray(base, dtype=float)
        nominal = (_metadata_coordinates(metadata_SI) - self.metadata_mean) / self.metadata_scale
        interactions = (base[:, :-1, None] * nominal[:, None, :]).reshape(rates.shape[0], -1)
        return np.column_stack((base, nominal, interactions))

    def features(
        self, rates: FloatArray, exposure_s: FloatArray, metadata_SI: FloatArray
    ) -> FloatArray:
        x = (
            self._raw_features(rates, exposure_s, metadata_SI) - self.feature_mean
        ) / self.feature_scale
        if not np.isfinite(x).all():
            raise ValueError("nonfinite transformed features")
        return np.asarray(x, dtype=float)

    def predict(
        self, rates: FloatArray, exposure_s: FloatArray, metadata_SI: FloatArray
    ) -> FloatArray:
        """Unclipped six-target SI predictions; no posterior/calibration uncertainty claim."""
        return np.asarray(
            self.features(rates, exposure_s, metadata_SI) @ self.coefficients * self.target_scale_SI
            + self.target_mean_SI,
            dtype=float,
        )

    def arrays(self) -> dict[str, Any]:
        return {k: np.asarray(getattr(self, k)) for k in self.__dataclass_fields__}

    @classmethod
    def from_arrays(cls, arrays: dict[str, Any]) -> GroupedRidgeModel:
        if set(arrays) != set(cls.__dataclass_fields__):
            raise ValueError("model array inventory mismatch")
        values: dict[str, Any] = {
            k: str(v) if k == "mode" else float(v) if k == "alpha" else v.copy()
            for k, v in arrays.items()
        }
        model = cls(**values)
        if model.mode not in {"bands_only", "instrument_aware"}:
            raise ValueError("unsupported metadata mode")
        d = model.rate_scale_counts_s.size
        q = d + 1 if model.mode == "bands_only" else 5 * d + 5
        shapes = dict(
            rate_scale_counts_s=(d,),
            base_mean=(d + 1,),
            base_scale=(d + 1,),
            metadata_mean=(4,),
            metadata_scale=(4,),
            feature_mean=(q,),
            feature_scale=(q,),
            target_mean_SI=(6,),
            target_scale_SI=(6,),
            coefficients=(q, 6),
        )
        if not d or not np.isfinite(model.alpha) or model.alpha <= 0:
            raise ValueError("positive finite alpha and nonempty bands required")
        for name, shape in shapes.items():
            value = getattr(model, name)
            if value.shape != shape or not np.isfinite(value).all():
                raise ValueError("model shape/value mismatch: " + name)
        for name in (
            "rate_scale_counts_s",
            "base_scale",
            "metadata_scale",
            "feature_scale",
            "target_scale_SI",
        ):
            if np.any(getattr(model, name) <= 0):
                raise ValueError("positive model scales required")
        return model


def training_transform(
    rates: FloatArray,
    exposure_s: FloatArray,
    metadata_SI: FloatArray,
    targets_SI: FloatArray,
    groups: NDArray[np.str_],
    mode: Mode,
    alpha: float,
) -> GroupedRidgeModel:
    """Only training data; statistics weighted identically to the fitting objective."""
    _inputs(rates, exposure_s, metadata_SI)
    if mode not in {"bands_only", "instrument_aware"} or not np.isfinite(alpha) or alpha <= 0:
        raise ValueError("valid mode and positive alpha required")
    if (
        targets_SI.shape != (rates.shape[0], 6)
        or groups.shape != (rates.shape[0],)
        or (not np.isfinite(targets_SI).all() or np.unique(groups).size < 2)
    ):
        raise ValueError("six finite targets and at least two training groups required")
    w = group_weights(groups)
    target_mean = w @ targets_SI
    target_scale = np.sqrt(w @ ((targets_SI - target_mean) ** 2))
    if np.any(target_scale <= 0) or not np.isfinite(target_scale).all():
        raise ValueError("constant target or nonfinite training target scale")
    with np.errstate(over="ignore", invalid="ignore"):
        rate_scale = np.sqrt(w @ (rates**2))
    if not np.isfinite(rate_scale).all():
        raise ValueError("nonfinite training rate scale")
    rate_scale = np.where(rate_scale > 0, rate_scale, 1.0)  # One count/s for a zero band.
    base = np.column_stack((np.arcsinh(rates / rate_scale), np.log(exposure_s / 1.0)))
    base_mean, base_scale = _mean_scale(base, w)
    meta_mean, meta_scale = _mean_scale(_metadata_coordinates(metadata_SI), w)
    d = rates.shape[1]
    q = d + 1 if mode == "bands_only" else 5 * d + 5
    initial = GroupedRidgeModel(
        mode,
        alpha,
        rate_scale,
        base_mean,
        base_scale,
        meta_mean,
        meta_scale,
        np.zeros(q),
        np.ones(q),
        target_mean,
        target_scale,
        np.zeros((q, 6)),
    )
    x = initial._raw_features(rates, exposure_s, metadata_SI)
    feature_mean, feature_scale = _mean_scale(x, w)
    return GroupedRidgeModel(
        mode,
        alpha,
        rate_scale,
        base_mean,
        base_scale,
        meta_mean,
        meta_scale,
        feature_mean,
        feature_scale,
        target_mean,
        target_scale,
        np.zeros((q, 6)),
    )


def fit_grouped_ridge(
    rates: FloatArray,
    exposure_s: FloatArray,
    metadata_SI: FloatArray,
    targets_SI: FloatArray,
    groups: NDArray[np.str_],
    mode: Mode,
    alpha: float,
) -> GroupedRidgeModel:
    """Weighted CPU primal solve; centered intercept is unpenalized; weights sum to one."""
    model = training_transform(rates, exposure_s, metadata_SI, targets_SI, groups, mode, alpha)
    x, w = model.features(rates, exposure_s, metadata_SI), group_weights(groups)
    y = (targets_SI - model.target_mean_SI) / model.target_scale_SI
    coefficients = np.linalg.solve(
        x.T @ (w[:, None] * x) + alpha * np.eye(x.shape[1]), x.T @ (w[:, None] * y)
    )
    values = model.arrays()
    values["coefficients"] = coefficients
    fitted = GroupedRidgeModel.from_arrays(values)
    if (
        stationarity_residual(fitted, (rates, exposure_s, metadata_SI, targets_SI, groups))
        > NORMAL_EQUATION_RTOL
    ):
        raise ValueError("weighted ridge normal-equation mismatch")
    return fitted


def stationarity_residual(model: GroupedRidgeModel, batch: Batch) -> float:
    rates, exposure, metadata, targets, groups = batch
    x, w = model.features(rates, exposure, metadata), group_weights(groups)
    y = (targets - model.target_mean_SI) / model.target_scale_SI
    rhs = x.T @ (w[:, None] * y)
    residual = x.T @ (w[:, None] * (x @ model.coefficients - y)) + model.alpha * model.coefficients
    return float(np.linalg.norm(residual) / max(1.0, float(np.linalg.norm(rhs))))


def select_grouped_ridge(
    train: Batch,
    validation: Batch,
    mode: Mode,
    alpha_candidates: tuple[float, ...],
) -> tuple[GroupedRidgeModel | None, list[dict[str, Any]]]:
    """No test argument. Every failed alpha remains in the ordered candidate history."""
    models: list[GroupedRidgeModel | None] = []
    records: list[dict[str, Any]] = []
    for alpha in alpha_candidates:
        try:
            model = fit_grouped_ridge(*train, mode, alpha)
            metrics = group_metrics(
                validation[3], model.predict(*validation[:3]), model.target_scale_SI, validation[4]
            )
            if not np.isfinite(metrics["score"]):
                raise ValueError("nonfinite validation score")
            records.append(
                dict(
                    alpha=alpha,
                    status="fitted",
                    validation_score=metrics["score"],
                    validation_metrics=metrics,
                    error=None,
                )
            )
            models.append(model)
        except Exception as error:
            records.append(
                dict(
                    alpha=alpha,
                    status="fit_failed",
                    validation_score=None,
                    validation_metrics=None,
                    error=dict(type=type(error).__name__, message=str(error)),
                )
            )
            models.append(None)
    valid = [i for i, r in enumerate(records) if r["status"] == "fitted"]
    winner = min(valid, key=lambda i: records[i]["validation_score"]) if valid else None
    return (models[winner] if winner is not None else None), records


@dataclass(frozen=True)
class GroupedBandInputs:
    arrays: dict[str, Any]
    rows: list[dict[str, Any]]
    payload: dict[str, Any]

    def batch(self, split: str) -> Batch:
        a = self.arrays
        selected = (a["frozen_split"] == split) & a["eligible_for_model"]
        return (
            a["rate_counts_s"][selected],
            a["exposure_s"][selected],
            a["metadata_SI"][selected],
            a["targets_SI"][selected],
            a["source_physical_groups"][selected],
        )


def assemble_inputs(datasets: list[CommonBandDataset], contexts: list[str]) -> GroupedBandInputs:
    """Keep all source slots; check exact group partitions and observation identities."""
    if not datasets or len(datasets) != len(contexts) or len(set(contexts)) != 1:
        raise ValueError("one shared physical source context required")
    first = datasets[0]
    keys = (
        "rate_counts_s",
        "sigma_counts_s",
        "covariance_counts2_s2",
        "valid_mask",
        "targets_SI",
        "exposure_s",
        "profile_id",
        "source_physical_groups",
        "frozen_split",
        "eligible_for_model",
    )
    chunks: dict[str, list[Any]] = {k: [] for k in keys}
    rows: list[dict[str, Any]] = []
    profiles: dict[str, Any] = {}
    metadata_rows = []
    for source_index, data in enumerate(datasets):
        n = len(data.payload["sample_records"])
        if any(data.arrays[k].shape[0] != n for k in keys):
            raise ValueError("source slot/array alignment mismatch")
        for key in (
            "feature_names",
            "feature_units",
            "target_names",
            "target_units",
            "wavelength_medium",
            "projection_mode",
            "pixel_covariance_policy",
        ):
            if data.payload[key] != first.payload[key]:
                raise ValueError("incompatible common-band/target semantics: " + key)
        if not np.array_equal(data.arrays["band_edges_m"], first.arrays["band_edges_m"]):
            raise ValueError("incompatible common-band geometry")
        for profile in data.payload["profiles"]:
            name, instrument = profile["profile_id"], profile["instrument"]
            if name in profiles and profiles[name] != instrument:
                raise ValueError("same instrument alias has different nominal identity")
            profiles[name] = instrument
        for key in keys:
            chunks[key].append(data.arrays[key])
        for local_index, record in enumerate(data.payload["sample_records"]):
            if record["sample_index"] != local_index:
                raise ValueError("source sample index/order mismatch")
            row = dict(
                record,
                source_dataset_index=source_index,
                source_sample_index=record["sample_index"],
                global_sample_index=len(rows),
                baseline_eligibility_reason=record["eligibility_reason"],
                cross_source_duplicate_of_global_index=None,
            )
            rows.append(row)
            instrument = profiles[record["profile_id"]]
            fwhm = np.asarray(instrument["ilsf_fwhm_m"])
            if (
                fwhm.ndim != 1
                or not fwhm.size
                or not np.isfinite(fwhm).all()
                or (not np.allclose(fwhm, fwhm[0], rtol=1e-12, atol=0))
            ):
                raise ValueError("baseline supports constant nominal ILSF only")
            metadata_rows.append(
                [instrument["pixel_width_m"], float(fwhm[0]), *instrument["wavelength_bounds_m"]]
            )
    arrays = {k: np.concatenate(v, axis=0) for k, v in chunks.items()}
    arrays["metadata_SI"] = np.asarray(metadata_rows, dtype=float)
    _metadata_coordinates(arrays["metadata_SI"])
    arrays["band_edges_m"] = first.arrays["band_edges_m"].copy()
    arrays["source_dataset_index"] = np.asarray(
        [r["source_dataset_index"] for r in rows], dtype=np.int64
    )
    arrays["source_sample_index"] = np.asarray(
        [r["source_sample_index"] for r in rows], dtype=np.int64
    )
    group_contracts: dict[str, tuple[str, Any]] = {}
    realization_rows: dict[tuple[Any, ...], int] = {}
    for i, row in enumerate(rows):
        group, split = row["source_physical_group"], row["frozen_split"]
        if split not in {"train", "validation", "test"}:
            raise ValueError("frozen group partitions required")
        truth = arrays["targets_SI"][i]
        if group in group_contracts:
            previous_split, previous_truth = group_contracts[group]
            if split != previous_split or not np.array_equal(truth, previous_truth):
                raise ValueError("same physical group crosses partitions or changes truth")
        else:
            group_contracts[group] = split, truth.copy()
        if row["source_physical_group"] != arrays["source_physical_groups"][i] or (
            split != arrays["frozen_split"][i]
            or row["profile_id"] != arrays["profile_id"][i]
            or row["exposure_s"] != arrays["exposure_s"][i]
            or bool(row["eligible_for_model"]) != bool(arrays["eligible_for_model"][i])
        ):
            raise ValueError("row/array identity mismatch")
        if arrays["eligible_for_model"][i] and (
            row["noise_mode"] == "off"
            or not arrays["valid_mask"][i].all()
            or not np.isfinite(arrays["rate_counts_s"][i]).all()
            or not np.isfinite(truth).all()
        ):
            raise ValueError("model eligibility requires complete noisy features and truth")
        if row["status"] in {"sampled", "saturation_limited"}:
            realization_key = (
                group,
                row["profile_id"],
                row["exposure_s"],
                row["noise_mode"],
                "deterministic" if row["noise_mode"] == "off" else row["realization_id"],
            )
            if realization_key in realization_rows:
                previous = realization_rows[realization_key]
                if not np.allclose(
                    arrays["rate_counts_s"][i],
                    arrays["rate_counts_s"][previous],
                    rtol=DUPLICATE_FEATURE_RTOL,
                    atol=0,
                    equal_nan=True,
                ):
                    raise ValueError(
                        "duplicate realization identity has different observed features"
                    )
                row["cross_source_duplicate_of_global_index"] = previous
                if arrays["eligible_for_model"][i]:
                    arrays["eligible_for_model"][i] = False
                    row["baseline_eligibility_reason"] = "cross_source_duplicate"
            else:
                realization_rows[realization_key] = i
    counts = Counter(split for split, _ in group_contracts.values())
    payload = {
        k: first.payload[k]
        for k in (
            "feature_names",
            "feature_units",
            "target_names",
            "target_units",
            "wavelength_medium",
            "pixel_covariance_policy",
        )
    }
    payload.update(
        sample_count=len(rows),
        physical_group_count=len(group_contracts),
        eligible_row_count=int(arrays["eligible_for_model"].sum()),
        group_split_counts=dict(sorted(counts.items())),
        nominal_profiles=profiles,
        source_context_id=contexts[0],
        metadata_names=list(METADATA_NAMES),
        metadata_units=["m"] * 4,
        duplicate_feature_relative_tolerance=DUPLICATE_FEATURE_RTOL,
    )
    return GroupedBandInputs(arrays, rows, payload)
