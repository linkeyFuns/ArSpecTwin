"""Plot saved detector-window expectations without running the plasma model."""

import argparse
import hashlib
import importlib.util
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STYLE = Path("docs/assets/academic_figure_style_20261030/profile.json")
KERNEL = Path("C:/Users/15418/.workbuddy/skills/figure-style/kernel.py")
PROJECT_PYTHON = Path(".venv-engineering-20261023/Scripts/python.exe")


def file_hash(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def mark_svg(path: Path, profile: dict) -> None:
    """Annotate Matplotlib's editable SVG with the existing project roles."""
    tree = ET.parse(path)
    tree.getroot().set("data-style-profile", profile["id"])
    for element in tree.iter():
        tag = element.tag.rsplit("}", 1)[-1]
        style = element.get("style", "").lower()
        if tag == "text":
            role = "note" if "font-size: 8px" in style else "body"
        elif tag in {"path", "use"}:
            if profile["colors"]["blue"].lower() in style:
                role = "edge"
            elif profile["colors"]["orange"].lower() in style:
                role = "secondary-edge"
            elif profile["colors"]["paper"].lower() in style:
                role = "canvas"
            else:
                role = "axis"
        else:
            continue
        element.set("data-style-role", role)
    tree.write(path, encoding="utf-8", xml_declaration=True)


def check_source(source: Path) -> None:
    """Use the project environment's existing full provenance verifier."""
    command = (
        "from pathlib import Path; import sys; "
        "from workflows.build_m2_te2p5_holdout import checked_parent; "
        "checked_parent(Path(sys.argv[1]), 'manifest.json')"
    )
    completed = subprocess.run(
        [str(PROJECT_PYTHON), "-B", "-X", "utf8", "-c", command, str(source)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if completed.returncode:
        raise ValueError(f"source provenance check failed: {completed.stderr.strip()}")


def plot(source: Path, output: Path) -> None:
    source_manifest = source / "manifest.json"
    source_hash = file_hash(source_manifest)
    manifest = json.loads(source_manifest.read_text(encoding="utf-8"))
    if manifest.get("status") != "completed":
        raise ValueError("source window is not completed")
    check_source(source)
    arrays = {}
    for policy in ("zero_onset", "clipped_table"):
        name = f"{policy}.npz"
        path = source / name
        actual = file_hash(path)
        if manifest.get("output_hashes", {}).get(name) != actual:
            raise ValueError(f"source output hash mismatch: {name}")
        with np.load(path, allow_pickle=False) as data:
            x = data["pixel_center_wavelength_nm"].copy()
            y = data["expected_linear_counts"].copy()
        if x.ndim != 1 or y.shape != x.shape or len(x) < 2:
            raise ValueError("invalid pixel arrays")
        if not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)) or np.any(np.diff(x) <= 0):
            raise ValueError("nonfinite data or unordered wavelengths")
        if np.any(y < 0):
            raise ValueError("negative expected counts")
        arrays[policy] = (x, y)
    if not np.array_equal(arrays["zero_onset"][0], arrays["clipped_table"][0]):
        raise ValueError("policy wavelength axes differ")

    inputs = {str(path.resolve()): file_hash(path) for path in (STYLE, KERNEL, Path(__file__))}
    style = json.loads(STYLE.read_text(encoding="utf-8"))
    spec = importlib.util.spec_from_file_location("figure_style_kernel", KERNEL)
    if spec is None or spec.loader is None:
        raise RuntimeError("figure style kernel unavailable")
    kernel = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kernel)
    kernel.apply_figure_style(font="Arial", sizes=(9, 8, 8))
    matplotlib.rcParams.update(
        {
            "svg.fonttype": "none",
            "savefig.bbox": None,
            "text.color": style["colors"]["text"],
            "axes.labelcolor": style["colors"]["text"],
            "axes.edgecolor": style["colors"]["gray"],
            "xtick.color": style["colors"]["text"],
            "ytick.color": style["colors"]["text"],
            "axes.linewidth": style["roles"]["axis"]["stroke-width"],
        }
    )
    output.mkdir(parents=True, exist_ok=False)
    for lang in ("zh", "en"):
        fig, ax = plt.subplots(figsize=(150 / 25.4, 82 / 25.4), layout="constrained")
        for policy, color, line, label in (
            ("zero_onset", style["colors"]["blue"], "-", "Zero onset"),
            ("clipped_table", style["colors"]["orange"], "--", "Clipped table"),
        ):
            x, y = arrays[policy]
            ax.plot(x, y, color=color, linestyle=line, linewidth=0.8, label=label)
        ax.set_xlim(x[0], x[-1])
        ax.set_ylim(bottom=0)
        ax.set_xlabel("空气波长 / nm" if lang == "zh" else "Air wavelength / nm")
        ax.set_ylabel("期望计数 / 像素" if lang == "zh" else "Expected counts / pixel")
        if lang == "zh":
            for item in (ax.xaxis.label, ax.yaxis.label):
                item.set_fontfamily("Microsoft YaHei")
        ax.legend(loc="upper right")
        for ext in ("svg", "pdf", "png"):
            fig.savefig(
                output / f"spectrum.{lang}.{ext}", dpi=300, facecolor=style["colors"]["paper"]
            )
        mark_svg(output / f"spectrum.{lang}.svg", style)
        plt.close(fig)
    check_source(source)
    if file_hash(source_manifest) != source_hash or any(
        file_hash(Path(path)) != expected for path, expected in inputs.items()
    ):
        raise ValueError("plot source or rendering inputs changed during plotting")
    result = {
        "status": "completed",
        "source_manifest": {"path": str(source_manifest.resolve()), "sha256": source_hash},
        "render_inputs": inputs,
        "output_hashes": {
            f"spectrum.{lang}.{ext}": file_hash(output / f"spectrum.{lang}.{ext}")
            for lang in ("zh", "en")
            for ext in ("svg", "pdf", "png")
        },
        "physical_forward_runs": 0,
    }
    (output / "manifest.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plot(args.source, args.output)
