"""Source-bound optical-depth inputs for the explicit forward pipeline.

Real optical-depth derivation requires calibrated number densities and cross sections. It is
intentionally blocked here; callers may only load an external, hash-bound τ array or create a
clearly marked synthetic test value.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path

import numpy as np
from numpy.typing import ArrayLike, NDArray

from arspectwin.schemas import WavelengthMedium

FloatArray = NDArray[np.float64]
_SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")


class TauSourceKind(StrEnum):
    SYNTHETIC_TEST_ONLY = "synthetic_test_only"
    EXTERNAL_FILE = "external_file"
    DERIVED = "derived"


class TauBlockedError(RuntimeError):
    def __init__(self, reason_code: str, message: str) -> None:
        self.reason_code = reason_code
        super().__init__(f"{reason_code}: {message}")


@dataclass(frozen=True)
class TauSource:
    kind: TauSourceKind
    source_id: str
    sha256: str | None = None
    synthetic_test_only: bool = False
    numerical_sha256: str | None = None
    note: str = ""

    def __post_init__(self) -> None:
        kind = TauSourceKind(self.kind)
        object.__setattr__(self, "kind", kind)
        if not self.source_id.strip():
            raise ValueError("tau source_id is required")
        if self.sha256 is not None and not _SHA256.fullmatch(self.sha256):
            raise ValueError("tau sha256 must use sha256:<64 lowercase hex>")
        if self.numerical_sha256 is not None and not _SHA256.fullmatch(self.numerical_sha256):
            raise ValueError("tau numerical_sha256 must use sha256:<64 lowercase hex>")
        if kind is TauSourceKind.SYNTHETIC_TEST_ONLY and not self.synthetic_test_only:
            raise ValueError("synthetic tau requires synthetic_test_only=True")
        if kind is not TauSourceKind.SYNTHETIC_TEST_ONLY and self.synthetic_test_only:
            raise ValueError("non-synthetic tau cannot be marked synthetic_test_only")
        if kind in {TauSourceKind.EXTERNAL_FILE, TauSourceKind.DERIVED} and self.sha256 is None:
            raise ValueError("external or derived tau requires a source hash")


def _numerical_sha256(
    wavelength: FloatArray, depth: FloatArray, medium: WavelengthMedium
) -> str:
    digest = hashlib.sha256()
    digest.update(medium.value.encode("ascii"))
    for values in (wavelength, depth):
        array = np.ascontiguousarray(values, dtype="<f8")
        digest.update(str(array.shape).encode("ascii"))
        digest.update(array.tobytes())
    return "sha256:" + digest.hexdigest()


@dataclass(frozen=True)
class OpticalDepth:
    wavelength_m: FloatArray
    wavelength_medium: WavelengthMedium
    optical_depth: FloatArray
    source: TauSource

    def __post_init__(self) -> None:
        wavelength = np.asarray(self.wavelength_m, dtype=np.float64)
        depth = np.asarray(self.optical_depth, dtype=np.float64)
        if wavelength.ndim != 1 or depth.ndim != 1 or wavelength.shape != depth.shape:
            raise ValueError("tau wavelength and depth must be matching 1-D arrays")
        if wavelength.size < 2:
            raise ValueError("at least two tau samples are required")
        if not np.all(np.isfinite(wavelength)) or np.any(wavelength <= 0.0):
            raise ValueError("tau wavelengths must be finite and positive")
        if np.any(np.diff(wavelength) <= 0.0):
            raise ValueError("tau wavelengths must be strictly increasing")
        if not np.all(np.isfinite(depth)) or np.any(depth < 0.0):
            raise ValueError("optical depth must be finite and non-negative")
        if not isinstance(self.source, TauSource):
            raise TypeError("tau source must be an explicit TauSource")
        medium = WavelengthMedium(self.wavelength_medium)
        numerical_sha256 = _numerical_sha256(wavelength, depth, medium)
        if self.source.numerical_sha256 is not None:
            if self.source.numerical_sha256 != numerical_sha256:
                raise ValueError("tau numerical payload does not match its source binding")
        elif self.source.kind is TauSourceKind.SYNTHETIC_TEST_ONLY:
            # Only synthetic tau has no external source file to bind against; its numerical
            # identity is minted here. External and derived tau must already carry a binding
            # established by the hash-verifying loader, never auto-signed at construction.
            object.__setattr__(
                self, "source", replace(self.source, numerical_sha256=numerical_sha256)
            )
        else:
            raise ValueError(
                "external or derived tau requires a numerical binding established by its loader"
            )
        frozen_wavelength = wavelength.copy()
        frozen_depth = depth.copy()
        frozen_wavelength.setflags(write=False)
        frozen_depth.setflags(write=False)
        object.__setattr__(self, "wavelength_m", frozen_wavelength)
        object.__setattr__(self, "wavelength_medium", medium)
        object.__setattr__(self, "optical_depth", frozen_depth)


def validate_optical_depth_binding(tau: OpticalDepth) -> None:
    """Recheck source usability and numerical binding at the consumption boundary."""

    if tau.source.kind is TauSourceKind.DERIVED:
        raise TauBlockedError(
            "tau_derivation_requires_calibrated_density",
            "derived tau cannot be consumed until calibrated derivation and review are available",
        )
    expected = _numerical_sha256(tau.wavelength_m, tau.optical_depth, tau.wavelength_medium)
    if tau.source.numerical_sha256 != expected:
        raise TauBlockedError("tau_source_invalid", "tau numerical payload binding is invalid")


def synthetic_test_optical_depth(
    wavelength_m: ArrayLike,
    *,
    wavelength_medium: WavelengthMedium | str,
    scale: float,
    source_id: str = "synthetic-tau-v1",
    confirm_test_only: bool = False,
) -> OpticalDepth:
    """Create a constant synthetic τ; explicit confirmation is mandatory."""

    if not confirm_test_only:
        raise TauBlockedError(
            "tau_synthetic_confirmation_required",
            "synthetic tau generation requires confirm_test_only=True",
        )
    if not np.isfinite(scale) or scale < 0.0:
        raise ValueError("synthetic tau scale must be finite and non-negative")
    wavelength = np.asarray(wavelength_m, dtype=np.float64)
    return OpticalDepth(
        wavelength_m=wavelength,
        wavelength_medium=WavelengthMedium(wavelength_medium),
        optical_depth=np.full_like(wavelength, scale, dtype=np.float64),
        source=TauSource(
            kind=TauSourceKind.SYNTHETIC_TEST_ONLY,
            source_id=source_id,
            synthetic_test_only=True,
            note="constant synthetic tau for software tests only",
        ),
    )


def load_optical_depth_json(
    path: str | Path,
    *,
    expected_sha256: str,
    source_id: str,
    wavelength_medium: WavelengthMedium | str,
) -> OpticalDepth:
    """Load an external τ JSON file only after verifying its exact byte hash."""

    if not _SHA256.fullmatch(expected_sha256):
        raise ValueError("expected_sha256 must use sha256:<64 lowercase hex>")
    source_path = Path(path)
    try:
        raw = source_path.read_bytes()
    except OSError as error:
        raise TauBlockedError("tau_source_missing", f"cannot read {source_path}") from error
    actual = "sha256:" + hashlib.sha256(raw).hexdigest()
    if actual != expected_sha256:
        raise TauBlockedError("tau_hash_mismatch", f"expected {expected_sha256}, got {actual}")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise TauBlockedError("tau_source_invalid", "tau file is not valid UTF-8 JSON") from error
    if not isinstance(payload, dict) or payload.get("schema_version") != "1.0.0":
        raise TauBlockedError("tau_source_invalid", "tau schema_version must be 1.0.0")
    required_fields = {"schema_version", "wavelength_medium", "wavelength_m", "optical_depth"}
    if set(payload) != required_fields:
        raise TauBlockedError(
            "tau_source_invalid", "tau file fields must match the explicit external-tau schema"
        )
    try:
        payload_medium = WavelengthMedium(payload["wavelength_medium"])
        explicit_medium = WavelengthMedium(wavelength_medium)
        if payload_medium is not explicit_medium:
            raise ValueError("tau payload wavelength_medium conflicts with explicit parameter")
        wavelength = np.asarray(payload["wavelength_m"], dtype=np.float64)
        depth = np.asarray(payload["optical_depth"], dtype=np.float64)
        numerical_sha256 = _numerical_sha256(wavelength, depth, payload_medium)
        return OpticalDepth(
            wavelength_m=wavelength,
            wavelength_medium=payload_medium,
            optical_depth=depth,
            source=TauSource(
                kind=TauSourceKind.EXTERNAL_FILE,
                source_id=source_id,
                sha256=actual,
                numerical_sha256=numerical_sha256,
                note=str(source_path),
            ),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise TauBlockedError("tau_source_invalid", str(error)) from error


def derive_optical_depth(
    *,
    cross_section_m2: ArrayLike,
    number_density_m3: ArrayLike,
    path_length_m: float,
    wavelength_m: ArrayLike,
    wavelength_medium: WavelengthMedium | str,
    source_id: str,
) -> OpticalDepth:
    """Blocked until calibrated density and cross-section identities are available."""

    del cross_section_m2, number_density_m3, path_length_m, wavelength_m
    del wavelength_medium, source_id
    raise TauBlockedError(
        "tau_derivation_requires_calibrated_density",
        "real tau derivation requires calibrated number density, cross-section identity and review",
    )
