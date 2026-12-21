"""Label-free latest M1 feature-model loading and single-observation prediction."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import Field

from arspectwin.atomic import file_sha256
from arspectwin.datasets.m1_learning import TARGET_NAMES, TARGET_UNITS
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_common_ridge import GroupedRidgeModel
from arspectwin.learn.m1_feature_inputs import INPUT_KINDS
from arspectwin.learn.m1_ridge import _physical_status
from arspectwin.schemas import StrictModel

TRAINING_METHOD = "frozen_incremental_intake_six_arm_grouped_ridge"
INPUT_KEYS = (
    "exposure_s",
    "metadata_SI",
    "profile_id",
    "source_physical_groups",
    "frozen_split",
    "eligible_for_model",
    "source_dataset_index",
    "source_sample_index",
    *(kind + "_rate_counts_s" for kind in INPUT_KINDS),
)
ROW_KEYS = (
    "global_sample_index",
    "profile_id",
    "source_physical_group",
    "frozen_split",
    "exposure_s",
    "source_dataset_index",
    "source_sample_index",
    "domain_row_index",
    "realization_id",
    "noise_mode",
    "status",
    "local_eligible_for_model",
    "local_eligibility_reason",
    "cross_source_duplicate_of_global_index",
)


def read_json(path: Path) -> dict[str, Any]:
    import time

    last_error: PermissionError | None = None
    for attempt in range(50):
        try:
            return dict(json.loads(path.read_text("utf-8")))
        except PermissionError as error:
            last_error = error
            if attempt == 49:
                raise
            time.sleep(0.02)
    assert last_error is not None
    raise last_error


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def digest(value: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical(value)).hexdigest()


def pin(path: Path) -> dict[str, str]:
    return dict(role="frozen_prediction_source", path=str(path.resolve()), sha256=file_sha256(path))


def merge_sources(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate repeated lineage without weakening any frozen content binding."""
    unique: dict[str, dict[str, Any]] = {}
    for record in records:
        key = str(Path(record["path"]).resolve())
        if key in unique and unique[key]["sha256"] != record["sha256"]:
            raise ValueError("conflicting frozen source hashes")
        unique[key] = dict(record, path=key)
    return list(unique.values())


def parameters(values: Any = None) -> list[dict[str, Any]]:
    result = []
    for i, (name, unit) in enumerate(zip(TARGET_NAMES, TARGET_UNITS, strict=True)):
        value = None if values is None or not np.isfinite(values[i]) else float(values[i])
        result.append(
            dict(
                name=name,
                unit_SI=unit,
                value_SI=value,
                display_unit="pm" if i == 2 else unit,
                display_value=value * 1e12 if i == 2 and value is not None else value,
            )
        )
    return result


class FeatureObservation(StrictModel):
    """Ordered observable features only; raw spectra need a separate projection adapter."""

    schema_version: Literal["1.0.0"]
    observation_id: str = Field(min_length=1, max_length=200)
    feature_contract_sha256: str
    feature_names: tuple[str, ...]
    rate_counts_s: tuple[float, ...]
    feature_unit: str = "counts/s"
    count_definition: str = "detector_integrated_counts"
    exposure_s: float
    metadata_SI: tuple[float, float, float, float]
    profile_id: str
    instrument_config_sha256: str
    wavelength_medium: str
    eligible: bool = Field(strict=True)
    eligibility_reason: str = Field(min_length=1)


@dataclass(frozen=True)
class LoadedFeatureModel:
    model_id: str
    model: GroupedRidgeModel
    model_sha256: str
    feature_contract_sha256: str
    feature_names: tuple[str, ...]
    profiles: dict[str, Any]
    training_exposure_range_s: tuple[float, float]
    training_feature_min_counts_s: Any
    training_feature_max_counts_s: Any


def predict_observation(
    model: LoadedFeatureModel, observation: FeatureObservation
) -> dict[str, Any]:
    """Retain excluded/failing rows, SI values and unclipped nonphysical outputs."""
    o = observation
    result: dict[str, Any] = dict(
        observation_id=o.observation_id,
        model_id=model.model_id,
        model_sha256=model.model_sha256,
        feature_contract_sha256=model.feature_contract_sha256,
        status="failed_input_contract",
        eligibility_reason=o.eligibility_reason,
        warnings=[],
        error=None,
        parameters=parameters(),
        prediction_evaluation_count=0,
        posterior_uncertainty_available=False,
        applicability="simulation development; known nominal profiles; not experimental accuracy",
    )
    p = model.profiles.get(o.profile_id)
    if (
        o.feature_contract_sha256 != model.feature_contract_sha256
        or o.feature_names != model.feature_names
        or len(o.rate_counts_s) != len(model.feature_names)
        or o.feature_unit != "counts/s"
        or o.count_definition != "detector_integrated_counts"
        or p is None
        or o.instrument_config_sha256 != p["instrument_config_sha256"]
        or o.wavelength_medium != p["wavelength_medium"]
        or not np.array_equal(np.asarray(o.metadata_SI), p["metadata_SI"])
    ):
        result["error"] = dict(
            type="InputContractError", message="feature/profile/unit contract mismatch"
        )
        return result
    if not o.eligible:
        result["status"] = "excluded_source"
        return result
    if not np.isfinite(o.exposure_s) or o.exposure_s <= 0:
        result["status"] = "failed_invalid_exposure"
        return result
    rates = np.asarray([o.rate_counts_s], dtype=float)
    if not np.isfinite(rates).all():
        result["status"] = "failed_nonfinite_features"
        return result
    try:
        result["prediction_evaluation_count"] = 1
        values = model.model.predict(rates, np.asarray([o.exposure_s]), np.asarray([o.metadata_SI]))
        if values.shape != (1, 6) or not np.isfinite(values).all():
            result["status"] = "failed_nonfinite_prediction"
            return result
        result["parameters"] = parameters(values[0])
        lo, hi = model.training_exposure_range_s
        if not lo <= o.exposure_s <= hi:
            result["warnings"].append("exposure_outside_training_range")
        if np.any(
            (rates[0] < model.training_feature_min_counts_s)
            | (rates[0] > model.training_feature_max_counts_s)
        ):
            result["warnings"].append("features_outside_training_range")
        result["status"] = (
            "predicted_nonphysical"
            if _physical_status(values[0]) != "predicted"
            else "predicted_with_warnings"
            if result["warnings"]
            else "predicted"
        )
    except (ValueError, FloatingPointError, np.linalg.LinAlgError) as error:
        result["status"] = "failed_feature_or_numerical"
        result["error"] = dict(type=type(error).__name__, message=str(error))
    return result


def _inventory(root: Path, payload: dict[str, Any]) -> list[dict[str, str]]:
    records = []
    for name, expected in payload["output_hashes"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root) or file_sha256(path) != expected:
            raise ValueError("frozen artifact hash/path mismatch: " + name)
        records.append(pin(path))
    return records


class FrozenFeaturePredictors:
    """Hash-only admission; never load labels or invoke model validation replay."""

    def __init__(self, directory: str | Path) -> None:
        self.root = Path(directory).resolve()
        root = self.root
        manifest_path = root / "feature-comparison.manifest.json"
        p = read_json(manifest_path)
        state = read_json(root / "feature-comparison.state.json")
        if (
            p["method"] != TRAINING_METHOD
            or state["method"] != TRAINING_METHOD
            or state["status"] not in {"completed", "completed_with_failures"}
            or state["directory"] != str(root)
            or state["manifest_sha256"] != file_sha256(manifest_path)
            or state["content_sha256"]
            != digest({k: v for k, v in state.items() if k != "content_sha256"})
        ):
            raise ValueError("completed frozen training identity/hash required")
        self.sources = [
            *p["source_bindings"],
            *_inventory(root, p),
            pin(manifest_path),
            pin(root / "feature-comparison.state.json"),
            pin(Path(__file__)),
        ]
        plan = read_json(root / "intake-ridge.plan.json")
        self.intake_root = Path(plan["source_intake_directory"]).resolve()
        if (
            file_sha256(self.intake_root / "intake.manifest.json")
            != plan["source_intake_manifest_sha256"]
        ):
            raise ValueError("frozen intake identity mismatch")
        parent = read_json(self.intake_root / "intake.manifest.json")
        intake_state = self.intake_root / "intake.state.json"
        if (
            parent["status"] != "completed"
            or read_json(intake_state)["status"] != "completed"
            or parent["state_sha256"] != file_sha256(intake_state)
        ):
            raise ValueError("completed frozen intake required")
        self.sources += [
            *parent["source_bindings"],
            *_inventory(self.intake_root, parent),
            pin(self.intake_root / "intake.manifest.json"),
            pin(intake_state),
        ]
        self.sources = merge_sources(self.sources)
        check_sources(self.sources)
        self.cohort = p["cohort"]
        if self.cohort["target_names"] != list(TARGET_NAMES) or self.cohort["target_units"] != list(
            TARGET_UNITS
        ):
            raise ValueError("six SI target names/units mismatch")
        self.rows = [
            {key: row[key] for key in ROW_KEYS}
            for row in read_json(self.intake_root / "learning-row-index.json")["records"]
        ]
        with np.load(root / "paired-inputs.npz", allow_pickle=False) as raw:
            self.arrays = {key: raw[key].copy() for key in INPUT_KEYS}
        with np.load(root / "predictions.npz", allow_pickle=False) as raw:
            self.saved_predictions = raw["predictions_SI"].copy()
            self.arm_ids = raw["arm_id"].tolist()
        n = len(self.rows)
        if (
            n != self.cohort["sample_count"]
            or self.arm_ids != p["arm_ids"]
            or self.saved_predictions.shape != (len(self.arm_ids), n, 6)
        ):
            raise ValueError("saved prediction/cohort dimensions mismatch")
        for i, row in enumerate(self.rows):
            if row["global_sample_index"] != i or any(
                row[left] != self.arrays[right][i]
                for left, right in (
                    ("profile_id", "profile_id"),
                    ("source_physical_group", "source_physical_groups"),
                    ("frozen_split", "frozen_split"),
                    ("exposure_s", "exposure_s"),
                    ("source_dataset_index", "source_dataset_index"),
                    ("source_sample_index", "source_sample_index"),
                    ("local_eligible_for_model", "eligible_for_model"),
                )
            ):
                raise ValueError("saved observation index identity mismatch")
        profiles = {}
        for name, profile in self.cohort["nominal_profiles"].items():
            fwhm = np.asarray(profile["ilsf_fwhm_m"])
            if not np.all(fwhm == fwhm[0]):
                raise ValueError("constant nominal ILSF profile required")
            profiles[name] = dict(
                instrument_config_sha256=profile["instrument_config_sha256"],
                wavelength_medium=profile["wavelength_medium"],
                metadata_SI=[
                    profile["pixel_width_m"],
                    float(fwhm[0]),
                    *profile["wavelength_bounds_m"],
                ],
            )
        train = self.arrays["eligible_for_model"] & (self.arrays["frozen_split"] == "train")
        if not train.any():
            raise ValueError("saved eligible training range required")
        self.models: dict[str, LoadedFeatureModel | None] = {}
        self.contracts: dict[str, Any] = {}
        self.saved_status = {
            (r["arm_id"], r["global_sample_index"]): r["status"] for r in p["sample_records"]
        }
        if len(self.saved_status) != len(self.arm_ids) * n:
            raise ValueError("saved per-arm status inventory mismatch")
        for arm in self.arm_ids:
            kind, mode = arm.split("__")
            if kind not in INPUT_KINDS or mode not in {"bands_only", "instrument_aware"}:
                raise ValueError("unknown frozen model arm")
            definition = dict(
                input_kind=kind,
                feature_names=self.cohort["feature_names"][kind],
                feature_unit="counts/s",
                count_definition="detector_integrated_counts",
                source_context_id=self.cohort["source_context_id"],
                profiles=profiles,
                training_manifest_sha256=file_sha256(manifest_path),
                protocol="stage106 saved common/local projection; exact order; no imputation",
            )
            contract_hash = digest(definition)
            self.contracts[arm] = dict(definition, feature_contract_sha256=contract_hash)
            selected = p["selected_models"][arm]
            self.models[arm] = None
            if selected is None:
                continue
            path = (root / selected["path"]).resolve()
            if not path.is_relative_to(root) or file_sha256(path) != selected["sha256"]:
                raise ValueError("saved model identity/hash mismatch")
            with np.load(path, allow_pickle=False) as raw:
                numerical = GroupedRidgeModel.from_arrays({key: raw[key] for key in raw.files})
            rates = self.arrays[kind + "_rate_counts_s"][train]
            if (
                numerical.mode != mode
                or numerical.alpha != selected["alpha"]
                or numerical.rate_scale_counts_s.size != rates.shape[1]
                or rates.shape[1] != len(definition["feature_names"])
            ):
                raise ValueError("saved model/feature dimension or selection mismatch")
            self.models[arm] = LoadedFeatureModel(
                arm,
                numerical,
                selected["sha256"],
                contract_hash,
                tuple(definition["feature_names"]),
                profiles,
                (
                    float(self.arrays["exposure_s"][train].min()),
                    float(self.arrays["exposure_s"][train].max()),
                ),
                rates.min(axis=0),
                rates.max(axis=0),
            )
        for i, row in enumerate(self.rows):
            if not np.array_equal(
                self.arrays["metadata_SI"][i], profiles[row["profile_id"]]["metadata_SI"]
            ):
                raise ValueError("saved nominal metadata mismatch")
        check_sources(self.sources)

    def check(self) -> None:
        check_sources(self.sources)

    def row(self, index: int) -> dict[str, Any]:
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(self.rows):
            raise ValueError("known nonnegative observation index required")
        return self.rows[index]

    def observation(self, index: int, model_id: str) -> FeatureObservation:
        row = self.row(index)
        if model_id not in self.models:
            raise ValueError("unknown model ID")
        c = self.contracts[model_id]
        profile = c["profiles"][row["profile_id"]]
        return FeatureObservation(
            schema_version="1.0.0",
            observation_id=f"saved:{index}",
            feature_contract_sha256=c["feature_contract_sha256"],
            feature_names=tuple(c["feature_names"]),
            rate_counts_s=tuple(self.arrays[c["input_kind"] + "_rate_counts_s"][index]),
            exposure_s=float(self.arrays["exposure_s"][index]),
            metadata_SI=tuple(self.arrays["metadata_SI"][index]),
            profile_id=row["profile_id"],
            instrument_config_sha256=profile["instrument_config_sha256"],
            wavelength_medium=profile["wavelength_medium"],
            eligible=row["local_eligible_for_model"],
            eligibility_reason=row["local_eligibility_reason"],
        )

    def predict(self, index: int, model_id: str) -> dict[str, Any]:
        observation = self.observation(index, model_id)
        return self.predict_features(model_id, observation)

    def predict_features(self, model_id: str, observation: FeatureObservation) -> dict[str, Any]:
        """Public source-checked boundary for a future external feature adapter."""
        self.check()
        if model_id not in self.models:
            raise ValueError("unknown model ID")
        model = self.models[model_id]
        if model is None:
            return dict(
                observation_id=observation.observation_id,
                model_id=model_id,
                status="model_unavailable",
                parameters=parameters(),
                warnings=[],
                error=None,
                prediction_evaluation_count=0,
            )
        result = predict_observation(model, observation)
        self.check()
        return result

    def saved(self, index: int, model_id: str) -> dict[str, Any]:
        self.row(index)
        if model_id not in self.models:
            raise ValueError("unknown model ID")
        mi = self.arm_ids.index(model_id)
        return dict(
            model_id=model_id,
            observation_id=f"saved:{index}",
            status=self.saved_status[model_id, index],
            parameters=parameters(self.saved_predictions[mi, index]),
            prediction_evaluation_count=0,
            result_kind="stage107_saved_prediction",
        )
