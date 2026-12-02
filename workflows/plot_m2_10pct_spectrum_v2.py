"""Plot saved 10% synthetic detector expectations in the project figure style."""

import csv
import importlib.util
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "docs/assets/academic_figure_style_20261030/profile.json"
SOURCE = ROOT / "reports/m2_excited_return_10pct_pixels_20261119_v0.1.0/expected_pixels.csv"
OUTPUT = ROOT / "reports/m2_10pct_spectrum_figure_20261119_v0.1.1"
KERNEL = Path("C:/Users/15418/.workbuddy/skills/figure-style/kernel.py")


def main():
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    spec = importlib.util.spec_from_file_location("figure_style_kernel", KERNEL)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.apply_figure_style(font="Arial", sizes=(9, 8, 8))
    mpl.rcParams.update(
        {
            "svg.fonttype": "none",
            "savefig.bbox": None,
            "pdf.fonttype": 42,
            "font.size": 9,
            "axes.labelsize": 9,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "text.color": profile["colors"]["text"],
            "axes.labelcolor": profile["colors"]["text"],
            "axes.edgecolor": profile["colors"]["gray"],
            "xtick.color": profile["colors"]["text"],
            "ytick.color": profile["colors"]["text"],
            "axes.linewidth": 0.65,
        }
    )
    with SOURCE.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    wave = np.array([float(r["wavelength_center_nm"]) for r in rows])
    zero = np.array([float(r["zero_onset_expected_linear_counts"]) for r in rows])
    clipped = np.array([float(r["clipped_table_expected_linear_counts"]) for r in rows])
    if (
        len(wave) != 8192
        or np.any(np.diff(wave) <= 0)
        or not np.isfinite([wave, zero, clipped]).all()
    ):
        raise ValueError("invalid saved spectrum")
    OUTPUT.mkdir(parents=True, exist_ok=False)
    for lang in ("zh", "en"):
        fig, ax = plt.subplots(figsize=(150 / 25.4, 85 / 25.4))
        ax.plot(wave, zero, color=profile["colors"]["blue"], linewidth=0.8, label="Zero onset")
        ax.plot(
            wave,
            clipped,
            color=profile["colors"]["orange"],
            linewidth=0.8,
            linestyle="--",
            label="Clipped table",
        )
        ax.set_xlim(650, 1100)
        ax.set_ylim(bottom=0)
        if lang == "zh":
            ax.set_xlabel("空气波长 (nm)", fontname="Microsoft YaHei")
            ax.set_ylabel("期望线性计数 / 像素", fontname="Microsoft YaHei")
        else:
            ax.set_xlabel("Air wavelength (nm)")
            ax.set_ylabel("Expected linear counts per pixel")
        ax.legend(frameon=False, fontsize=8, loc="upper right")
        fig.subplots_adjust(left=0.15, right=0.98, bottom=0.19, top=0.96)
        for ext in ("svg", "pdf", "png"):
            fig.savefig(
                OUTPUT / f"spectrum_{lang}.{ext}", dpi=300, facecolor=profile["colors"]["paper"]
            )
        svg = OUTPUT / f"spectrum_{lang}.svg"
        tree = ET.parse(svg)
        tree.getroot().set("data-style-profile", profile["id"])
        for element in tree.iter():
            tag = element.tag.rsplit("}", 1)[-1]
            style = element.get("style", "").lower()
            if tag == "text":
                element.set("data-style-role", "note" if "font-size: 8px" in style else "body")
            elif tag in {"path", "use"}:
                if profile["colors"]["blue"] in style:
                    role = "edge"
                elif profile["colors"]["orange"] in style:
                    role = "secondary-edge"
                elif "#ffffff" in style:
                    role = "canvas"
                else:
                    role = "axis"
                element.set("data-style-role", role)
        tree.write(svg, encoding="utf-8", xml_declaration=True)
        plt.close(fig)
    print("Saved bilingual spectrum plots")


if __name__ == "__main__":
    main()
