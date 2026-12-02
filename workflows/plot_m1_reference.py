"""Render the M1 reference counts without recomputing or altering the data artifact."""

from __future__ import annotations

from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    data_path = root / "data" / "processed" / "m1_reference_v0.1.0.npz"
    output_path = root / "reports" / "figures" / "m1_reference_counts_v0.1.0.png"
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite existing figure: {output_path}")
    with np.load(data_path) as data:
        wavelength_nm = data["pixel_centers_m"] * 1e9
        counts = data["detector_counts"]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure, axis = plt.subplots(figsize=(11.0, 4.8), constrained_layout=True)
    axis.plot(wavelength_nm, counts, color="#2864a5", linewidth=1.0)
    axis.set_xlim(650.0, 950.0)
    axis.set_xlabel("Air wavelength (nm)")
    axis.set_ylabel("Deterministic detector counts")
    axis.set_title("ArSpecTwin M1 reference — generic instrument assumptions")
    axis.grid(True, alpha=0.2)
    axis.text(
        0.995,
        0.97,
        "Synthetic assumptions; not calibrated experimental data",
        transform=axis.transAxes,
        ha="right",
        va="top",
        fontsize=9,
        color="#8a3b12",
    )
    figure.savefig(output_path, dpi=180)
    plt.close(figure)
    print(output_path)


if __name__ == "__main__":
    main()
