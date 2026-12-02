"""Replayable noisy exposures of three matched ILSF preview spectra."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import matplotlib
import numpy as np
import yaml
from numpy.typing import NDArray
from pydantic import Field

from arspectwin.atomic import file_sha256
from arspectwin.infer.m1_source_background_noise import sample_m1_detector_counts
from arspectwin.instrument import GeneralSpectrometerModel, load_general_spectrometer_config
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_ilsf_contrast import (
    ARRAYS_NAME as CONTRAST_ARRAYS_NAME,
)
from arspectwin.simulate.m1_ilsf_contrast import (
    MANIFEST_NAME as CONTRAST_MANIFEST_NAME,
)
from arspectwin.simulate.m1_ilsf_contrast import validate_m1_ilsf_contrast

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

FloatArray = NDArray[np.float64]
NoiseMode = Literal["off", "shot_only", "shot_read"]
LABELS = ("narrow", "nominal", "broad")
MANIFEST_NAME = "m1-ilsf-noisy-ensemble.manifest.json"
ARRAYS_NAME = "m1-ilsf-noisy-ensemble.npz"
FIGURE_NAME = "m1-ilsf-noisy-ensemble.png"
METHOD = "independent_seed_poisson_read_adc_samples_of_matched_ilsf_previews"


class M1IlsfNoisyEnsembleConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    ensemble_id: str = Field(min_length=1)
    noise_mode: NoiseMode
    seed: int = Field(ge=0, le=2**32 - 1)
    replicates_per_width: int = Field(ge=1, le=128)


@dataclass(frozen=True)
class SampledIlsfEnsemble:
    sampled_counts: FloatArray
    rows: tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class BuiltM1IlsfNoisyEnsemble:
    contrast_directory: Path
    contrast_manifest_sha256: str
    config_path: Path
    config_sha256: str
    config: M1IlsfNoisyEnsembleConfig
    pixel_centers_m: FloatArray
    expected_counts: FloatArray
    sampled: SampledIlsfEnsemble
    focus_wavelength_m: float
    width_fwhm_m: tuple[float, float, float]


@dataclass(frozen=True)
class WrittenM1IlsfNoisyEnsemble:
    directory: Path
    manifest_path: Path
    arrays_path: Path
    figure_path: Path


def load_m1_ilsf_noisy_ensemble_config(path: str | Path) -> M1IlsfNoisyEnsembleConfig:
    value: Any = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("ILSF noisy ensemble config must be a YAML mapping")
    return M1IlsfNoisyEnsembleConfig.model_validate(value)


def sample_ilsf_ensemble(
    expected_counts: FloatArray,
    models: tuple[GeneralSpectrometerModel, ...],
    noise_mode: NoiseMode,
    *, seed: int,
    replicates_per_width: int,
) -> SampledIlsfEnsemble:
    """Sample independent width/replicate streams; retain every draw's status."""
    means = np.asarray(expected_counts, dtype=np.float64)
    if (means.ndim != 2 or means.shape[0] != 3 or means.shape[1] < 2
            or not np.all(np.isfinite(means)) or np.any(means < 0.0)
            or len(models) != 3 or noise_mode not in {"off", "shot_only", "shot_read"}
            or seed < 0 or seed > 2**32 - 1
            or replicates_per_width < 1 or replicates_per_width > 128
            or any(model.pixel_centers_m.shape != (means.shape[1],) for model in models)):
        raise ValueError("ILSF noisy ensemble inputs or dimensions are invalid")
    saved = np.full((3, replicates_per_width, means.shape[1]), np.nan, dtype=np.float64)
    rows: list[dict[str, Any]] = []
    for width_index, (label, model) in enumerate(zip(LABELS, models, strict=True)):
        for replicate_index in range(replicates_per_width):
            try:
                rng = np.random.default_rng(np.random.SeedSequence([
                    seed, width_index, replicate_index,
                ]))
                counts = sample_m1_detector_counts(
                    means[width_index], model, noise_mode, rng
                )
                if (counts.shape != means[width_index].shape
                        or not np.all(np.isfinite(counts)) or np.any(counts < 0.0)):
                    raise ValueError("sampled detector counts are invalid")
                saved[width_index, replicate_index] = counts
                saturated = int(np.count_nonzero(counts >= model.full_well_counts))
                rows.append({
                    "label": label, "replicate_index": replicate_index,
                    "status": "saturated" if saturated else "completed",
                    "saturated_pixel_count": saturated,
                    "rms_residual_counts": float(np.sqrt(np.mean(
                        (counts - means[width_index]) ** 2
                    ))),
                    "error_type": None, "error_message": None,
                })
            except Exception as error:
                rows.append({
                    "label": label, "replicate_index": replicate_index,
                    "status": "failed", "saturated_pixel_count": None,
                    "rms_residual_counts": None,
                    "error_type": type(error).__name__, "error_message": str(error),
                })
    return SampledIlsfEnsemble(saved, tuple(rows))


def build_m1_ilsf_noisy_ensemble(
    contrast_directory: str | Path,
    config_path: str | Path,
) -> BuiltM1IlsfNoisyEnsemble:
    contrast_root = Path(contrast_directory).resolve()
    valid_config = Path(config_path).resolve()
    validate_m1_ilsf_contrast(contrast_root)
    config = load_m1_ilsf_noisy_ensemble_config(valid_config)
    payload = json.loads((contrast_root / CONTRAST_MANIFEST_NAME).read_text(encoding="utf-8"))
    sources = payload["source_previews"]
    if [item["label"] for item in sources] != list(LABELS):
        raise ValueError("ILSF noisy ensemble source labels differ")
    models = tuple(
        load_general_spectrometer_config(item["instrument_config_path"]).model
        for item in sources
    )
    with np.load(contrast_root / CONTRAST_ARRAYS_NAME, allow_pickle=False) as arrays:
        pixel = np.asarray(arrays["pixel_centers_m"], dtype=np.float64)
        means = np.stack([
            arrays["narrow_expected_counts"], arrays["nominal_expected_counts"],
            arrays["broad_expected_counts"],
        ]).astype(np.float64)
    if any(not np.array_equal(model.pixel_centers_m, pixel) for model in models):
        raise ValueError("ILSF noisy ensemble pixel axis differs from instrument")
    sampled = sample_ilsf_ensemble(
        means, models, config.noise_mode, seed=config.seed,
        replicates_per_width=config.replicates_per_width,
    )
    saved_widths = payload["ilsf_fwhm_m"]
    return BuiltM1IlsfNoisyEnsemble(
        contrast_root, file_sha256(contrast_root / CONTRAST_MANIFEST_NAME),
        valid_config, file_sha256(valid_config), config, pixel, means, sampled,
        float(payload["focus_wavelength_m"]),
        (float(saved_widths[0]), float(saved_widths[1]), float(saved_widths[2])),
    )


def _canonical(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _figure(built: BuiltM1IlsfNoisyEnsemble, path: Path) -> None:
    x = built.pixel_centers_m * 1e9
    focus_nm = built.focus_wavelength_m * 1e9
    selected = np.abs(x - focus_nm) <= 1.5
    colors = ("#1f77b4", "#ff7f0e", "#2ca02c")
    fig, axes = plt.subplots(3, 1, figsize=(9.2, 8.2), sharex=True, layout="constrained")
    for index, (label, color) in enumerate(zip(LABELS, colors, strict=True)):
        width_nm = built.width_fwhm_m[index] * 1e9
        axes[0].plot(x[selected], built.expected_counts[index, selected], color=color,
                     label=f"{width_nm:.2f} nm {label}")
        rows = [row for row in built.sampled.rows
                if row["label"] == label and row["status"] != "failed"]
        if rows:
            draw = built.sampled.sampled_counts[index, rows[0]["replicate_index"]]
            axes[1].plot(x[selected], draw[selected], color=color,
                         label=f"{width_nm:.2f} nm {label}, draw {rows[0]['replicate_index']}")
            axes[2].plot(x[selected], draw[selected] - built.expected_counts[index, selected],
                         color=color, label=f"{width_nm:.2f} nm {label}")
    axes[0].set_ylabel("Expected counts / pixel")
    axes[1].set_ylabel("One sampled exposure (counts)")
    axes[2].axhline(0.0, color="0.5", linewidth=0.8)
    axes[2].set_ylabel("Sample - own expectation")
    axes[2].set_xlabel("Air wavelength (nm)")
    axes[0].legend()
    axes[1].legend()
    axes[2].legend()
    fig.suptitle(f"Assumed ILSF widths near {focus_nm:.3f} nm; independent noise streams")
    fig.savefig(path, dpi=170)
    plt.close(fig)


def write_m1_ilsf_noisy_ensemble(
    built: BuiltM1IlsfNoisyEnsemble, output_directory: str | Path,
) -> WrittenM1IlsfNoisyEnsemble:
    if (file_sha256(built.contrast_directory / CONTRAST_MANIFEST_NAME)
            != built.contrast_manifest_sha256
            or file_sha256(built.config_path) != built.config_sha256):
        raise ValueError("ILSF noisy ensemble input changed before write")
    root = Path(output_directory).resolve()
    if root.exists():
        raise FileExistsError(f"refusing to overwrite ILSF noisy ensemble: {root}")
    root.mkdir(parents=True, exist_ok=False)
    arrays_path = root / ARRAYS_NAME
    figure_path = root / FIGURE_NAME
    manifest_path = root / MANIFEST_NAME
    np.savez_compressed(
        arrays_path, pixel_centers_m=built.pixel_centers_m,
        expected_counts=built.expected_counts,
        sampled_counts=built.sampled.sampled_counts,
    )
    _figure(built, figure_path)
    statuses = {
        label: dict(sorted(Counter(
            str(row["status"]) for row in built.sampled.rows if row["label"] == label
        ).items())) for label in LABELS
    }
    run_status = ("completed_with_failed_samples" if any(
        row["status"] == "failed" for row in built.sampled.rows
    ) else "completed")
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "validation_status": "simulation_assumptions_only",
        "method": METHOD,
        "interpretation": "illustrative_noisy_exposures_not_width_detectability_or_calibration",
        "contrast_directory": str(built.contrast_directory),
        "contrast_manifest_sha256": built.contrast_manifest_sha256,
        "config_path": str(built.config_path), "config_sha256": built.config_sha256,
        "config": built.config.model_dump(mode="json"),
        "stream_rule": "SeedSequence([seed,width_index,replicate_index]); independent streams",
        "label_order": list(LABELS),
        "focus_wavelength_m": built.focus_wavelength_m,
        "ilsf_fwhm_m": list(built.width_fwhm_m),
        "status": run_status, "status_counts": statuses,
        "rows": list(built.sampled.rows),
        "arrays_file_sha256": file_sha256(arrays_path),
        "figure_file_sha256": file_sha256(figure_path),
    }
    payload["content_sha256"] = "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2,
                                        allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    return WrittenM1IlsfNoisyEnsemble(root, manifest_path, arrays_path, figure_path)


def validate_m1_ilsf_noisy_ensemble(directory: str | Path) -> None:
    root = Path(directory).resolve()
    payload = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    checksum = payload.pop("content_sha256", None)
    if (payload.get("schema_version") != "1.0.0"
            or payload.get("validation_status") != "simulation_assumptions_only"
            or payload.get("method") != METHOD
            or payload.get("interpretation")
            != "illustrative_noisy_exposures_not_width_detectability_or_calibration"
            or payload.get("stream_rule")
            != "SeedSequence([seed,width_index,replicate_index]); independent streams"
            or checksum != "sha256:" + hashlib.sha256(_canonical(payload)).hexdigest()
            or file_sha256(root / ARRAYS_NAME) != payload.get("arrays_file_sha256")
            or file_sha256(root / FIGURE_NAME) != payload.get("figure_file_sha256")):
        raise ValueError("ILSF noisy ensemble manifest or file hash differs")
    rebuilt = build_m1_ilsf_noisy_ensemble(
        payload["contrast_directory"], payload["config_path"]
    )
    expected_status = ("completed_with_failed_samples" if any(
        row["status"] == "failed" for row in rebuilt.sampled.rows
    ) else "completed")
    expected_counts = {
        label: dict(sorted(Counter(
            str(row["status"]) for row in rebuilt.sampled.rows if row["label"] == label
        ).items())) for label in LABELS
    }
    if (payload.get("contrast_directory") != str(rebuilt.contrast_directory)
            or payload.get("contrast_manifest_sha256") != rebuilt.contrast_manifest_sha256
            or payload.get("config_path") != str(rebuilt.config_path)
            or payload.get("config_sha256") != rebuilt.config_sha256
            or payload.get("config") != rebuilt.config.model_dump(mode="json")
            or payload.get("label_order") != list(LABELS)
            or payload.get("focus_wavelength_m") != rebuilt.focus_wavelength_m
            or payload.get("ilsf_fwhm_m") != list(rebuilt.width_fwhm_m)
            or payload.get("status") != expected_status
            or payload.get("status_counts") != expected_counts
            or payload.get("rows") != list(rebuilt.sampled.rows)):
        raise ValueError("ILSF noisy ensemble differs from source replay")
    with np.load(root / ARRAYS_NAME, allow_pickle=False) as arrays:
        expected = {
            "pixel_centers_m": rebuilt.pixel_centers_m,
            "expected_counts": rebuilt.expected_counts,
            "sampled_counts": rebuilt.sampled.sampled_counts,
        }
        if set(arrays.files) != set(expected) or any(
            not np.array_equal(arrays[key], value, equal_nan=True)
            for key, value in expected.items()
        ):
            raise ValueError("ILSF noisy ensemble arrays differ from source replay")
