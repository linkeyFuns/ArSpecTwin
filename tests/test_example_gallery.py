"""Single-coordinate contracts and self-contained export, with explicit software fixtures."""

import csv
import json
import re

import numpy as np
import pytest

from arspectwin.platform.m2_example_gallery import make_case, render
from workflows import export_m2_example_gallery as exporter

BASE = dict(
    schema_version="1.0.0",
    temperature_eV=2.5,
    electron_density_m3=1e16,
    beta_1s4=0.01,
    beta_1s2=0.1,
    onset_policy="zero_onset",
)
LINES = [
    dict(transition_id=f"fixture-{i}", wavelength_nm=700.0 + i, radiance_W_m2_sr=float(i))
    for i in range(29)
]


def case(**changes):
    values = dict(
        key="ne_x2",
        config=dict(BASE, electron_density_m3=2e16),
        baseline=BASE,
        axis=[650.0, 750.0, 850.0, 1100.0],
        baseline_axis=[650.0, 750.0, 850.0, 1100.0],
        counts=[2.02, 4.02, 6.02, 2.02],
        reference=[1.02, 2.02, 3.02, 1.02],
        dark=0.02,
        lines=LINES,
        provenance=dict(software_fixture=True),
    )
    return make_case(**dict(values, **changes))


def fixture_catalog():
    c = case()
    b = case(key="base", config=BASE, counts=[1.02, 2.02, 3.02, 1.02])
    return dict(wavelength_nm=[650.0, 750.0, 850.0, 1100.0], dark_counts=0.02, cases=[b, c])


def test_scaled_signal_keeps_shape_and_preserves_all_values():
    result = case()
    assert result["metrics"]["total_signal_ratio"] == pytest.approx(2)
    assert result["metrics"]["normalized_shape_relative_l2"] == pytest.approx(0)
    np.testing.assert_array_equal(result["counts"], [2.02, 4.02, 6.02, 2.02])
    assert result["baseline_id"] == "base__zero_onset"


@pytest.mark.parametrize(
    "changes",
    [
        dict(config=dict(BASE, onset_policy="clipped_table", electron_density_m3=2e16)),
        dict(config=dict(BASE, electron_density_m3=2e16, beta_1s4=0.02)),
        dict(config=BASE),
        dict(key="unknown"),
        dict(axis=[650.0, 750.0, 850.0, float("nan")]),
        dict(baseline_axis=[650.0, 750.0, 851.0, 1100.0]),
        dict(axis=[650.0, 850.0, 750.0, 1100.0]),
        dict(counts=[2.02, 4.02]),
        dict(counts=[2.02, float("nan"), 6.02, 2.02]),
        dict(counts=[2.02, 4.02, -1.0, 2.02]),
        dict(lines=LINES[:-1]),
        dict(lines=[LINES[0]] * 29),
        dict(lines=[dict(LINES[0], radiance_W_m2_sr=-1), *LINES[1:]]),
    ],
)
def test_invalid_alignment_coordinates_and_lines_are_rejected(changes):
    with pytest.raises(ValueError):
        case(**changes)


@pytest.mark.parametrize("language", ["zh", "en"])
def test_pages_embed_complete_data_without_network_fetch_and_escape_script_data(language):
    data = fixture_catalog()
    data["cases"][0]["provenance"]["note"] = "</script><script>unexpected()</script>"
    html = render(data, language)
    text = re.search(r'<script id="catalog" type="application/json">(.*?)</script>', html, re.S)[1]
    assert json.loads(text) == data and "unexpected()</script>" not in text
    assert "fetch(" not in html and "<script src=" not in html
    assert 'id="raw"' in html and 'id="shape"' in html
    assert 'id="request"' in html and 'id="selected"' in html


def test_export_creates_bilingual_html_and_lossless_json_without_physics(monkeypatch, tmp_path):
    data = fixture_catalog()
    monkeypatch.setattr(exporter, "load_catalog", lambda: (data, []))
    output = tmp_path / "export"
    result = exporter.build(output)
    assert result["status"] == "completed" and result["cases"] == 2
    assert result["new_rate_averages"] == result["population_solves"] == 0
    assert result["full_spectrum_forwards"] == 0
    assert json.loads((output / "cases.json").read_text(encoding="utf-8")) == data
    assert len(result["output_hashes"]) == 5
    with (output / "case-lines.csv").open(encoding="utf-8", newline="") as stream:
        assert len(list(csv.DictReader(stream))) == 58
    before = (output / "cases.json").read_bytes()
    with pytest.raises(FileExistsError):
        exporter.build(output)
    assert (output / "cases.json").read_bytes() == before


def test_export_inside_frozen_parent_is_rejected(monkeypatch, tmp_path):
    monkeypatch.setattr(exporter, "load_catalog", lambda: (fixture_catalog(), []))
    (tmp_path / "parent.manifest.json").write_text("{}")
    with pytest.raises(ValueError, match="frozen"):
        exporter.build(tmp_path / "child")
    assert not (tmp_path / "child").exists()
