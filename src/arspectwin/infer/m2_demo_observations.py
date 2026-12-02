"""Minimal observed-count adapter; simulated expectation and truth are not inputs."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.instrument.general import GeneralSpectrometerModel

OBSERVATION_FIELDS = ("noisy_ADC_counts", "exposures_s", "pixel_centers_m")


@dataclass(frozen=True)
class ObservedFrames:
    observed_counts: NDArray[np.float64]
    exposures_s: NDArray[np.float64]
    pixel_centers_m: NDArray[np.float64]
    valid_mask: NDArray[np.bool_]


def require_matching_spectrum_contract(
    observed: Mapping[str, Any], reference: Mapping[str, Any]
) -> None:
    """Require the same fixed forward assumptions; per-frame exposures are separate."""

    def identity(request: Mapping[str, Any]) -> dict[str, Any]:
        instrument = dict(request["instrument"])
        instrument.pop("exposure_s", None)
        return dict(request, instrument=instrument)

    if identity(observed) != identity(reference):
        raise ValueError("observed and library spectrum contract mismatch")


def extract_observed_frames(
    arrays: Mapping[str, Any],
    model: GeneralSpectrometerModel,
    library_pixel_centers_m: ArrayLike,
    *,
    valid_mask: ArrayLike | None = None,
) -> ObservedFrames:
    """Read three observational arrays only; provenance must be verified by the caller.

    Saturation/bad-pixel selection and variance remain in rank_multiexposure_counts.
    In particular, neither nominal saturation nor simulated sigma/expectation is read.
    No interpolation, dark clipping or resampling is performed.
    """
    try:
        counts, times, pixels = (
            np.array(arrays[key], dtype=np.float64, copy=True) for key in OBSERVATION_FIELDS
        )
    except KeyError as error:
        raise ValueError("required observed frame arrays missing") from error
    library_pixels = np.asarray(library_pixel_centers_m, dtype=np.float64)
    if (
        times.ndim != 1
        or times.size == 0
        or not np.isfinite(times).all()
        or np.any(times <= 0)
        or counts.shape != (times.size, model.pixel_centers_m.size)
        or not np.isfinite(counts).all()
        or np.any(counts < 0)
        or not np.array_equal(pixels, model.pixel_centers_m)
        or not np.array_equal(pixels, library_pixels)
    ):
        raise ValueError(
            "finite observed frames/exposures on the exact library pixel grid required"
        )
    valid = (
        np.ones(counts.shape, dtype=bool) if valid_mask is None else np.array(valid_mask, copy=True)
    )
    if valid.shape != counts.shape or valid.dtype != bool:
        raise ValueError("valid mask must be boolean and observation shaped")
    for array in (counts, times, pixels, valid):
        array.setflags(write=False)
    return ObservedFrames(counts, times, pixels, valid)
