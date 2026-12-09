"""Generate the small synthetic gold sample for the spectral v2 contract.

This fixture is software-test-only. It is not an atomic-data source, an instrument
calibration or experimental evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np

from arspectwin.schemas import (
    AtomicLevel,
    AtomicSnapshot,
    LicenseStatus,
    SourceRecord,
    Transition,
    WavelengthMedium,
)
from arspectwin.spectra import (
    AtomicM1Spectrum,
    SpectralGridDeclaration,
    SpectrumV2,
    atomic_m1_spectrum,
    spectrum_v2,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "tests/fixtures/spectral_v2_golden.json"
CONFIG = {
    "fixture_id": "synthetic-au-line-750nm-v1",
    "wavelength_min_m": 730e-9,
    "wavelength_max_m": 770e-9,
    "samples": 401,
    "gaussian_sigma_m": 0.15e-9,
    "lorentz_hwhm_m": 0.0,
    "total_upper_column_density_m2": 1e15,
    "excitation_temperature_eV": 2.0,
    "target_medium": "vacuum",
    "density_unit": "per_nanometre",
    "photon_energy_convention": "hc_over_tabulated_wavelength",
    "relative_tolerance": 1e-9,
}
CODE_FILES = (
    "src/arspectwin/spectra/contract_v2.py",
    "src/arspectwin/spectra/atomic.py",
    "src/arspectwin/spectra/coordinates.py",
)


def build_inputs() -> tuple[AtomicSnapshot, tuple[Transition, ...], np.ndarray]:
    source = SourceRecord(
        source_id="synthetic-au-fixture",
        source_version="1.0.0",
        access_date=date(2026, 12, 3),
        source_hash="sha256:" + "0" * 64,
        license_status=LicenseStatus.UNKNOWN,
    )
    snapshot = AtomicSnapshot(
        schema_version="1.0.0",
        snapshot_id="synthetic-au-750nm-v1",
        sources=(source,),
        levels=(
            AtomicLevel(
                level_id="lower",
                species="Au",
                display_name="synthetic lower",
                energy_eV=0.0,
                degeneracy=1,
                source_id=source.source_id,
            ),
            AtomicLevel(
                level_id="upper",
                species="Au",
                display_name="synthetic upper",
                energy_eV=1.66,
                degeneracy=3,
                source_id=source.source_id,
            ),
        ),
        transitions=(
            Transition(
                transition_id="synthetic-750nm",
                upper_level_id="upper",
                lower_level_id="lower",
                wavelength_nm=750.0,
                wavelength_medium=WavelengthMedium.AIR,
                einstein_a_s=1e7,
                source_id=source.source_id,
            ),
        ),
    )
    wavelength = np.linspace(
        CONFIG["wavelength_min_m"],
        CONFIG["wavelength_max_m"],
        CONFIG["samples"],
    )
    return snapshot, snapshot.transitions, wavelength


def build_legacy() -> AtomicM1Spectrum:
    snapshot, transitions, wavelength = build_inputs()
    return atomic_m1_spectrum(
        snapshot,
        transitions,
        wavelength,
        total_upper_column_density_m2=CONFIG["total_upper_column_density_m2"],
        excitation_temperature_eV=CONFIG["excitation_temperature_eV"],
        gaussian_sigma_m=CONFIG["gaussian_sigma_m"],
        lorentz_hwhm_m=CONFIG["lorentz_hwhm_m"],
        wavelength_medium=WavelengthMedium.AIR,
    )


def build_v2() -> SpectrumV2:
    return spectrum_v2(
        build_legacy(),
        grid=SpectralGridDeclaration(
            wavelength_medium=CONFIG["target_medium"],
            photon_energy_convention=CONFIG["photon_energy_convention"],
            spectral_density_unit=CONFIG["density_unit"],
        ),
        relative_tolerance=CONFIG["relative_tolerance"],
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate_payload() -> dict[str, object]:
    legacy = build_legacy()
    v2 = build_v2()
    config_hash = hashlib.sha256(
        json.dumps(CONFIG, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "schema_version": "1.0.0",
        "fixture_id": CONFIG["fixture_id"],
        "synthetic_test_only": True,
        "generated_at": datetime.now(UTC).isoformat(),
        "config": CONFIG,
        "config_sha256": config_hash,
        "code_sha256": {name: _sha256(ROOT / name) for name in CODE_FILES},
        "legacy": {
            "wavelength_m": legacy.wavelength_m.tolist(),
            "spectral_density_W_m2_sr_m": legacy.spectral_density_W_m2_sr_m.tolist(),
            "integral": float(np.trapezoid(legacy.spectral_density_W_m2_sr_m, legacy.wavelength_m)),
        },
        "v2": {
            "wavelength_m": v2.wavelength_m.tolist(),
            "spectral_density": v2.spectral_density.tolist(),
            "density_coordinate": v2.density_coordinate.tolist(),
            "integral": v2.conservation.target_integral,
            "conservation_integral_relative_error": v2.conservation.integral_relative_error,
            "conservation_roundtrip_max_relative_error": (
                v2.conservation.roundtrip_max_relative_error
            ),
        },
        "tolerances": {
            "wavelength_m": {"rtol": 0.0, "atol": 1e-20},
            "spectral_density": {"rtol": 1e-12, "atol": 0.0},
            "integral": {"rtol": 1e-12, "atol": 0.0},
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    payload = generate_payload()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
