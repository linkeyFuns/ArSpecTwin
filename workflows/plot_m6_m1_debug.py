"""Plot representative M1 debug spectra and the saturation boundary without recomputation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

from arspectwin.instrument import load_general_spectrometer_config

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    artifact_directory = root / "reports" / "m6_ar_i_m1_debug_assumption_v0.1.0"
    arrays_path = artifact_directory / "ar-i-m1-debug-assumption-v0.1.0.npz"
    manifest_path = artifact_directory / "ar-i-m1-debug-assumption-v0.1.0.manifest.json"
    instrument_path = root / "configs" / "instruments" / "generic_silicon_oes_v1.yaml"
    output_path = artifact_directory / "m1_debug_inspection_v0.1.0.png"
    report_path = artifact_directory / "INSPECTION.md"
    for path in (output_path, report_path):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite existing inspection artifact: {path}")

    raw: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("samples"), list):
        raise ValueError("invalid M1 debug manifest")
    samples = raw["samples"]
    with np.load(arrays_path, allow_pickle=False) as archive:
        parameters = np.asarray(archive["parameter_values"], dtype=np.float64)
        outputs = np.asarray(archive["outputs"], dtype=np.float64)
    instrument = load_general_spectrometer_config(instrument_path).model
    wavelength_nm = instrument.pixel_centers_m * 1e9
    density = parameters[:, 1]
    temperature = parameters[:, 0]
    maximum = np.nanmax(outputs, axis=1)
    qc_failed = np.asarray([sample["status"] == "qc_failed" for sample in samples])
    successful_indices = np.flatnonzero(~qc_failed)
    ranked = successful_indices[np.argsort(density[successful_indices])]
    quantile_indices = [
        round(fraction * (ranked.size - 1)) for fraction in (0.1, 0.5, 0.9)
    ]
    representative = ranked[
        np.asarray(quantile_indices)
    ]

    figure, axes = plt.subplots(2, 1, figsize=(10.5, 8.0), constrained_layout=True)
    for index in representative:
        axes[0].plot(
            wavelength_nm,
            outputs[index],
            linewidth=1.0,
            label=(
                f"sample {index}: Texc={temperature[index]:.2f} eV, "
                f"N4p={density[index]:.2e} m$^{{-2}}$"
            ),
        )
    axes[0].set_xlim(650.0, 950.0)
    axes[0].set_xlabel("Air wavelength (nm)")
    axes[0].set_ylabel("Detector counts")
    axes[0].set_title("Representative M1 debug spectra — generic instrument assumptions")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.2)

    axes[1].scatter(density[~qc_failed], maximum[~qc_failed], s=18, label="success", alpha=0.75)
    axes[1].scatter(
        density[qc_failed], maximum[qc_failed], s=28, color="#c43c39", label="qc_failed: saturation"
    )
    axes[1].axhline(
        instrument.full_well_counts,
        color="#555555",
        linestyle="--",
        linewidth=1.0,
        label="full well",
    )
    axes[1].set_xscale("log")
    axes[1].set_xlabel("Selected-upper-level column density (m$^{-2}$)")
    axes[1].set_ylabel("Maximum detector counts")
    axes[1].set_title("QC saturation boundary; flagged outputs are retained")
    axes[1].legend(fontsize=8)
    axes[1].grid(alpha=0.2)
    figure.savefig(output_path, dpi=180)
    plt.close(figure)

    report_path.write_text(
        """# M1 debug inspection

![M1 debug spectra and QC saturation boundary](m1_debug_inspection_v0.1.0.png)

This figure is a software-oriented inspection of the assumption-domain debug set. It is not a
calibrated spectrum, an experimental comparison, or evidence that the parameter ranges are plasma
priors. `Texc` denotes effective excitation temperature, not electron temperature.

The lower panel shows every retained sample. Red points are spectra whose detector output reached
the generic model's full-well limit and therefore received `qc_failed` status.
""",
        encoding="utf-8",
        newline="\n",
    )
    print(output_path)
    print(report_path)


if __name__ == "__main__":
    main()
