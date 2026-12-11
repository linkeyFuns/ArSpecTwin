"""Import the real upstream JSON shape and verify the explicit exchange profile."""

from __future__ import annotations

import json
from pathlib import Path
from shutil import copyfile

import pytest
from typer.testing import CliRunner

from arspectwin.atomic.io import file_sha256
from arspectwin.cli import app
from arspectwin.experiment.spectra_object import import_spectra_object

FIXTURE = Path(__file__).parent / "fixtures" / "spectra_object_v04"


def test_profile_preserves_raw_processed_and_provenance(tmp_path: Path) -> None:
    path = FIXTURE / "object.json"
    digest = file_sha256(path)
    out = tmp_path / "import.json"
    command = [
        "experiment", "import-spectra-object", str(path), str(FIXTURE),
        "--sha256", digest, "--output", str(out),
    ]
    runner = CliRunner()
    result = runner.invoke(app, command)
    assert result.exit_code == 0, result.output
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["scientific_approval"] == "not_evaluated"
    assert payload["semantic_tags"] == ["synthetic_test_only"]
    assert payload["upstream_object_file_sha256"] == digest
    assert payload["wavelength_m"] == pytest.approx([811e-9, 811.1e-9, 811.2e-9])
    assert payload["wavelength_medium"] == "air"
    assert payload["raw_counts"] == [10, 7, 0]
    assert payload["processed_intensity"] == [4.5, 3.0, None]
    assert payload["processed_intensity_unit"] == "count/s"
    assert payload["variance"] == [0.36, 0.25, None]
    assert payload["usable_mask"] == [True, True, False]
    assert payload["mask_reasons"] == [[], [], ["synthetic_bad_point"]]
    assert payload["exposure_s"] == [2.0, 2.0, 3.0]
    assert payload["acquired_at"] == "2026-12-11T08:00:00+08:00"
    assert payload["calibration_sha256"] == file_sha256(FIXTURE / "calibration.json")
    assert list(payload["parent_sha256"].values()) == [file_sha256(FIXTURE / "raw.csv")]
    assert payload["processing_history"][1] == {"operation": "divide_by_live_time_s"}
    original_output = out.read_bytes()
    assert runner.invoke(app, command).exit_code == 1
    assert out.read_bytes() == original_output
    assert file_sha256(path) == digest


def _change(tmp_path: Path, update):
    path = tmp_path / "object.json"
    payload = json.loads((FIXTURE / "object.json").read_text(encoding="utf-8"))
    fields = payload["extensions"]["arspectwin_oes_exchange"]["fields"]
    update(payload, fields)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return import_spectra_object(path, expected_sha256=file_sha256(path), data_root=FIXTURE)


@pytest.mark.parametrize(("change", "message"), [
    (lambda _, f: f.pop("wavelength_medium"), "wavelength_medium"),
    (lambda p, _: p["axes"][0].update(values=[811.0, 811.2, 811.1]), "increasing wavelength"),
    (lambda _, f: f.update(raw_measure=f["processed_measure"]), "distinct named raw"),
    (lambda p, _: p["measures"][0].update(values=[10.0, 7, 0]), "original counts"),
    (lambda _, f: f.update(usable_mask=[True, True]), "must align"),
    (lambda p, _: p["measures"][1].update(sigma=[0.5, None, None]), "missing at usable"),
    (lambda _, f: f.update(parent_source_paths={"wrong-object": "raw.csv"}), "derived_from"),
])
def test_profile_rejects_missing_or_conflicting_mappings(tmp_path, change, message) -> None:
    with pytest.raises(ValueError, match=message):
        _change(tmp_path, change)


def test_source_bytes_must_match_provenance(tmp_path: Path) -> None:
    for name in ("raw.csv", "calibration.json", "object.json"):
        copyfile(FIXTURE / name, tmp_path / name)
    path = tmp_path / "object.json"
    with (tmp_path / "raw.csv").open("ab") as stream:
        stream.write(b"# changed\n")
    with pytest.raises(ValueError, match="SHA-256 hash mismatch"):
        import_spectra_object(path, expected_sha256=file_sha256(path), data_root=tmp_path)


def test_covariance_retains_point_order(tmp_path: Path) -> None:
    covariance = [[0.36, 0.12, 0.0], [0.12, 0.25, 0.0], [0.0, 0.0, 0.0]]

    def update(payload, fields):
        payload["measures"][1]["sigma"] = None
        fields["covariance"] = covariance

    result = _change(tmp_path, update)
    assert result.covariance == tuple(map(tuple, covariance))
    assert result.variance is None

    covariance[0][1] = 1.2
    covariance[1][0] = 1.2
    with pytest.raises(ValueError, match="positive semidefinite"):
        _change(tmp_path, update)
