"""Adapter from unit-named M1 parameters to the generic batch-output contract."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from arspectwin.instrument import GeneralSpectrometerModel, simulate_general_spectrometer
from arspectwin.schemas import AtomicSnapshot, Transition
from arspectwin.simulate.batch import BatchForward, BatchForwardOutput
from arspectwin.spectra import atomic_m1_spectrum

FloatArray = NDArray[np.float64]
M1_BATCH_PARAMETER_NAMES = frozenset(
    {
        "excitation_temperature_eV",
        "total_upper_column_density_m2",
        "intrinsic_gaussian_sigma_m",
    }
)


@dataclass(frozen=True)
class M1BatchContext:
    """Fixed, identity-bound inputs shared by every M1 batch sample."""

    atomic_snapshot: AtomicSnapshot
    transitions: tuple[Transition, ...]
    instrument: GeneralSpectrometerModel
    source_wavelength_m: FloatArray
    atomic_snapshot_file_sha256: str
    line_selection_id: str
    line_selection_file_sha256: str
    instrument_config_sha256: str
    intrinsic_lorentz_hwhm_m: float = 0.0
    stochastic_detector: bool = True
    cosmic_ray_probability: float = 0.0
    cosmic_ray_mean_counts: float = 0.0

    def __post_init__(self) -> None:
        wavelength = np.asarray(self.source_wavelength_m, dtype=np.float64)
        if wavelength.ndim != 1 or wavelength.size < 3 or not np.all(np.isfinite(wavelength)):
            raise ValueError("M1 batch wavelength grid must be finite and one-dimensional")
        if np.any(np.diff(wavelength) <= 0.0):
            raise ValueError("M1 batch wavelength grid must be strictly increasing")
        if (
            wavelength[0] > self.instrument.pixel_edges_m[0]
            or wavelength[-1] < self.instrument.pixel_edges_m[-1]
        ):
            raise ValueError("M1 batch wavelength grid must cover all instrument pixel edges")
        if not self.transitions:
            raise ValueError("M1 batch requires selected transitions")
        identities = (
            self.atomic_snapshot_file_sha256,
            self.line_selection_file_sha256,
            self.instrument_config_sha256,
        )
        if any(not re.fullmatch(r"sha256:[0-9a-f]{64}", value) for value in identities):
            raise ValueError("M1 batch file identities must be sha256-prefixed lowercase hashes")
        if not self.line_selection_id:
            raise ValueError("M1 batch line-selection identity is required")
        media = {transition.wavelength_medium for transition in self.transitions}
        if len(media) != 1 or next(iter(media)) is not self.instrument.wavelength_medium:
            raise ValueError("M1 transition and instrument wavelength medium do not match")
        if (
            not np.isfinite(self.intrinsic_lorentz_hwhm_m)
            or self.intrinsic_lorentz_hwhm_m < 0.0
        ):
            raise ValueError("intrinsic Lorentz HWHM must be non-negative and finite")
        if self.cosmic_ray_probability < 0.0 or self.cosmic_ray_probability > 1.0:
            raise ValueError("cosmic ray probability must lie between zero and one")
        if not np.isfinite(self.cosmic_ray_mean_counts) or self.cosmic_ray_mean_counts < 0.0:
            raise ValueError("cosmic ray mean counts must be non-negative and finite")
        object.__setattr__(self, "source_wavelength_m", wavelength)

    def input_identity(self) -> dict[str, str]:
        """Return all fixed M1 input identities, including the generated wavelength grid."""

        wavelength = np.ascontiguousarray(self.source_wavelength_m)
        digest = hashlib.sha256()
        digest.update(wavelength.dtype.str.encode("ascii"))
        digest.update(json.dumps(wavelength.shape).encode("ascii"))
        digest.update(wavelength.tobytes())
        return {
            "atomic_snapshot_id": self.atomic_snapshot.snapshot_id,
            "atomic_snapshot_file_sha256": self.atomic_snapshot_file_sha256,
            "line_selection_id": self.line_selection_id,
            "line_selection_file_sha256": self.line_selection_file_sha256,
            "instrument_model_id": self.instrument.model_id,
            "instrument_config_sha256": self.instrument_config_sha256,
            "source_wavelength_grid_sha256": f"sha256:{digest.hexdigest()}",
            "intrinsic_lorentz_hwhm_m": f"{self.intrinsic_lorentz_hwhm_m:.17g}",
            "stochastic_detector": str(self.stochastic_detector).lower(),
        }


def validate_m1_batch_input_identity(
    context: M1BatchContext,
    configured_identity: dict[str, str],
) -> None:
    """Fail before execution if any configured fixed input is missing or stale."""

    expected = context.input_identity()
    for key, expected_value in expected.items():
        actual = configured_identity.get(key)
        if actual != expected_value:
            raise ValueError(
                f"M1 batch input identity mismatch for {key}: "
                f"expected {expected_value}, received {actual}"
            )


def make_m1_batch_forward(context: M1BatchContext) -> BatchForward:
    """Create a batch callback for effective excitation-temperature M1 spectra.

    ``excitation_temperature_eV`` is an effective level-population temperature and is never
    interpreted as electron temperature.
    """

    def forward(
        parameters: dict[str, float], rng: np.random.Generator
    ) -> BatchForwardOutput:
        if set(parameters) != M1_BATCH_PARAMETER_NAMES:
            missing = sorted(M1_BATCH_PARAMETER_NAMES - set(parameters))
            extra = sorted(set(parameters) - M1_BATCH_PARAMETER_NAMES)
            message = f"M1 batch parameter names do not match; missing={missing}, extra={extra}"
            raise ValueError(message)
        intrinsic = atomic_m1_spectrum(
            context.atomic_snapshot,
            context.transitions,
            context.source_wavelength_m,
            total_upper_column_density_m2=parameters["total_upper_column_density_m2"],
            excitation_temperature_eV=parameters["excitation_temperature_eV"],
            gaussian_sigma_m=parameters["intrinsic_gaussian_sigma_m"],
            lorentz_hwhm_m=context.intrinsic_lorentz_hwhm_m,
            wavelength_medium=context.instrument.wavelength_medium,
        )
        observation = simulate_general_spectrometer(
            intrinsic.wavelength_m,
            intrinsic.spectral_density_W_m2_sr_m,
            context.instrument,
            rng=rng if context.stochastic_detector else None,
            cosmic_ray_probability=context.cosmic_ray_probability,
            cosmic_ray_mean_counts=context.cosmic_ray_mean_counts,
            wavelength_medium=context.instrument.wavelength_medium,
        )
        return BatchForwardOutput(
            values=observation.counts,
            saturated_mask=observation.saturated_mask,
            bad_pixel_mask=observation.bad_pixel_mask,
            cosmic_ray_mask=observation.cosmic_ray_mask,
        )

    return forward
