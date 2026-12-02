import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

import workflows.plot_m2_instrument_window as plotting
from workflows.plot_m2_instrument_window import plot

pytestmark = pytest.mark.requires_prepared_venv


def test_svg_marks_profile_colors_case_insensitively(tmp_path: Path) -> None:
    svg = tmp_path / "spectrum.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg">'
        '<path style="stroke: #275d7f"/><path style="stroke: #a75425"/>'
        '<text style="font-size: 8px">tick</text></svg>',
        encoding="utf-8",
    )
    plotting.mark_svg(
        svg,
        {"id": "test", "colors": {"blue": "#275D7F", "orange": "#A75425", "paper": "#FFFFFF"}},
    )
    root = ET.parse(svg).getroot()
    assert root.get("data-style-profile") == "test"
    assert [e.get("data-style-role") for e in root] == ["edge", "secondary-edge", "note"]


def test_plot_rejects_unfinished_source_before_creating_output(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "manifest.json").write_text(json.dumps({"status": "running"}), encoding="utf-8")
    output = tmp_path / "output"
    with pytest.raises(ValueError, match="not completed"):
        plot(source, output)
    assert not output.exists()


def test_plot_rejects_changed_saved_array_before_creating_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(plotting, "check_source", lambda source: None)
    source = tmp_path / "source"
    source.mkdir()
    (source / "manifest.json").write_text(
        json.dumps({"status": "completed", "output_hashes": {"zero_onset.npz": "sha256:bad"}}),
        encoding="utf-8",
    )
    (source / "zero_onset.npz").write_bytes(b"changed")
    output = tmp_path / "output"
    with pytest.raises(ValueError, match="hash mismatch"):
        plot(source, output)
    assert not output.exists()


def test_plot_rejects_negative_expected_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(plotting, "check_source", lambda source: None)
    source = tmp_path / "source"
    source.mkdir()
    array = source / "zero_onset.npz"
    np.savez(array, pixel_center_wavelength_nm=[750.0, 751.0], expected_linear_counts=[1.0, -1.0])
    digest = "sha256:" + hashlib.sha256(array.read_bytes()).hexdigest()
    (source / "manifest.json").write_text(
        json.dumps({"status": "completed", "output_hashes": {array.name: digest}}),
        encoding="utf-8",
    )
    output = tmp_path / "output"
    with pytest.raises(ValueError, match="negative expected counts"):
        plot(source, output)
    assert not output.exists()


def test_plot_rejects_forged_completed_manifest(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "manifest.json").write_text(
        json.dumps({"status": "completed", "content_sha256": "sha256:forged"}),
        encoding="utf-8",
    )
    output = tmp_path / "output"
    with pytest.raises(ValueError, match="source provenance check failed"):
        plot(source, output)
    assert not output.exists()


def test_plot_manifest_binds_source_and_six_outputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(plotting, "check_source", lambda source: None)
    kernel = tmp_path / "kernel.py"
    kernel.write_text("def apply_figure_style(**kwargs): pass\n", encoding="utf-8")
    monkeypatch.setattr(plotting, "KERNEL", kernel)
    source = tmp_path / "source"
    source.mkdir()
    hashes = {}
    for policy in ("zero_onset", "clipped_table"):
        array = source / f"{policy}.npz"
        np.savez(
            array, pixel_center_wavelength_nm=[750.0, 751.0], expected_linear_counts=[1.0, 2.0]
        )
        hashes[array.name] = plotting.file_hash(array)
    source_manifest = source / "manifest.json"
    source_manifest.write_text(json.dumps({"status": "completed", "output_hashes": hashes}))
    output = tmp_path / "figures"
    plot(source, output)
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["source_manifest"]["sha256"] == plotting.file_hash(source_manifest)
    assert manifest["physical_forward_runs"] == 0
    assert len(manifest["output_hashes"]) == 6
    assert all(
        plotting.file_hash(output / name) == digest
        for name, digest in manifest["output_hashes"].items()
    )
