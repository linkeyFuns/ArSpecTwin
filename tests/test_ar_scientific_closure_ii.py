"""Ar Scientific Closure II: readiness strictness, exit status, precision, and plot gaps."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import matplotlib
import pytest
import yaml

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from scripts import run_ar_scientific_closure as closure  # noqa: E402


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _write_bytes(root: Path, relative: str, data: bytes) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _write_manifest(root: Path, relative: str, payload: dict) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return path


def _readiness_fixture(root: Path) -> dict[str, Path]:
    paths: dict[str, Path] = {}
    for name, relative in closure._STANDARD_REQUIRED_MANIFESTS:
        raw_rel = f"data/raw/{name}.txt"
        raw_bytes = f"synthetic fixture for {name}\n".encode()
        raw_path = _write_bytes(root, raw_rel, raw_bytes)
        payload = {
            "schema_version": "1.0.0",
            "review_status": "machine_parsed_pending_human_review",
            "source": {
                "name": "fixture source",
                "database_version": "5.12",
                "rights_status": "review_required",
            },
            "raw_artifact": {"path": raw_rel, "sha256": _sha256(raw_bytes)},
        }
        if name == "ar_i_4p4s_650_950":
            processed_rel = "data/processed/ar_i_4p4s.yaml"
            processed_bytes = b"processed fixture\n"
            _write_bytes(root, processed_rel, processed_bytes)
            payload["processed_artifact"] = {
                "path": processed_rel,
                "sha256": _sha256(processed_bytes),
            }
        paths[name] = _write_manifest(root, relative, payload)
        paths[f"{name}:raw"] = raw_path
    for name, relative in closure._MULTIFILE_REQUIRED_MANIFESTS:
        files = []
        file_count = 4 if "stepwise" in name else 3
        for index in range(file_count):
            raw_rel = f"data/raw/{name}_{index}.txt"
            raw_bytes = f"ngfsrdw fixture {name} {index}\n".encode()
            raw_path = _write_bytes(root, raw_rel, raw_bytes)
            paths[f"{name}:file{index}"] = raw_path
            files.append(
                {
                    "path": raw_rel,
                    "sha256": _sha256(raw_bytes),
                    "initial_state": f"1s{index}",
                    "selected_process_ids": [1, 2],
                }
            )
        payload = {
            "schema_version": "1.0.0",
            "review_status": "unreviewed",
            "human_review_granted": False,
            "threshold_model_physically_validated": False,
            "redistribution_allowed": False,
            "commercial_use_allowed": False,
            "files": files,
        }
        paths[name] = _write_manifest(root, relative, payload)
    snapshot_rel = closure._M2_ATOMIC_SNAPSHOT_REL
    snapshot_bytes = b"schema_version: 1.0.0\nlevels: []\ntransitions: []\n"
    snapshot_path = _write_bytes(root, snapshot_rel, snapshot_bytes)
    paths["m2_atomic_snapshot"] = snapshot_path
    binding_rel = closure._M2_ATOMIC_MANIFEST_REL
    _write_bytes(
        root,
        binding_rel,
        json.dumps({"output_hashes": {"candidate-atomic.yaml": _sha256(snapshot_bytes)}}).encode(),
    )
    return paths


def test_readiness_verifies_all_required_manifests_and_ngfsrdw(tmp_path: Path) -> None:
    paths = _readiness_fixture(tmp_path)
    result = closure._check_required_data(tmp_path)
    assert result["all_manifest_raw_hashes_verified"] is True
    assert result["required_manifest_count"] == 8
    assert result["verified_manifest_count"] == 8
    assert result["required_raw_file_count"] == 14
    assert result["verified_raw_file_count"] == 14
    assert result["failed_manifest_names"] == []
    ngfsrdw = [item for item in result["manifests"] if item["name"].startswith("ngfsrdw_")]
    assert len(ngfsrdw) == 2
    assert all(item["verified"] for item in ngfsrdw)
    assert paths["ngfsrdw_stepwise_stage157"].is_file()


@pytest.mark.parametrize(
    ("mutation", "expected_error"),
    [
        ("missing_manifest", "manifest_missing"),
        ("empty_mapping", "manifest_not_mapping"),
        ("invalid_yaml", "manifest_parse_error"),
        ("missing_raw_field", "missing_raw_artifact"),
        ("missing_raw_file", "file_missing"),
        ("wrong_digest", "sha256_mismatch"),
        ("invalid_digest", "invalid_sha256_format"),
    ],
)
def test_readiness_rejects_bad_manifest_or_raw_file(
    tmp_path: Path,
    mutation: str,
    expected_error: str,
) -> None:
    paths = _readiness_fixture(tmp_path)
    manifest_rel = "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml"
    manifest_path = tmp_path / manifest_rel
    if mutation == "missing_manifest":
        manifest_path.unlink()
    elif mutation == "empty_mapping":
        manifest_path.write_text("{}\n", encoding="utf-8")
    elif mutation == "invalid_yaml":
        manifest_path.write_text("raw_artifact: [unterminated\n", encoding="utf-8")
    elif mutation == "missing_raw_field":
        payload = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        payload.pop("raw_artifact")
        manifest_path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    elif mutation == "missing_raw_file":
        paths["ar_i_full_vacuum:raw"].unlink()
    elif mutation == "wrong_digest":
        paths["ar_i_full_vacuum:raw"].write_text("tampered\n", encoding="utf-8")
    elif mutation == "invalid_digest":
        payload = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        payload["raw_artifact"]["sha256"] = "not-a-sha256"
        manifest_path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    result = closure._check_required_data(tmp_path)
    assert result["all_manifest_raw_hashes_verified"] is False
    entry = next(item for item in result["manifests"] if item["name"] == "ar_i_full_vacuum")
    errors = list(entry["errors"]) + [
        error for item in entry["files"] for error in item.get("errors", [])
    ]
    assert expected_error in errors


def test_readiness_all_empty_mappings_cannot_pass(tmp_path: Path) -> None:
    _readiness_fixture(tmp_path)
    for relative in (
        "data/manifests/ar_i_nist_asd_5.12_full_vacuum_20261211.yaml",
        "data/manifests/ar_ii_nist_asd_5.12_full_vacuum_20261211.yaml",
        "data/manifests/ar_i_4p4s_650_950_v0.1.0.yaml",
        "data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml",
        "data/manifests/lxcat_puech_ar_complete_20260911.yaml",
        "data/manifests/ar_i_ngfsrdw_stage157_v0.2.0.yaml",
        "data/manifests/ar_i_4s_mixing_stage158_v0.2.0.yaml",
    ):
        (tmp_path / relative).write_text("{}\n", encoding="utf-8")
    result = closure._check_required_data(tmp_path)
    assert result["all_manifest_raw_hashes_verified"] is False
    assert result["verified_raw_file_count"] < result["required_raw_file_count"]
    assert len(result["failed_manifest_names"]) >= 7


def test_readiness_rejects_ngfsrdw_file_missing_or_tampered(tmp_path: Path) -> None:
    paths = _readiness_fixture(tmp_path)
    paths["ngfsrdw_4s_mixing_stage158:file0"].unlink()
    result = closure._check_required_data(tmp_path)
    assert result["all_manifest_raw_hashes_verified"] is False
    assert "ngfsrdw_4s_mixing_stage158" in result["failed_manifest_names"]
    # Restore file bytes then tamper with content hash.
    content = b"tampered ngfsrdw fixture\n"
    path = _write_bytes(tmp_path, "data/raw/ngfsrdw_4s_mixing_stage158_0.txt", content)
    result = closure._check_required_data(tmp_path)
    assert result["all_manifest_raw_hashes_verified"] is False
    assert "ngfsrdw_4s_mixing_stage158" in result["failed_manifest_names"]
    assert path.is_file()


def test_main_returns_nonzero_on_validation_failure_and_keeps_report(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "out"

    def fake_run_all(path: Path) -> dict:
        path.mkdir(parents=True, exist_ok=True)
        report = {
            "schema_version": "ar-scientific-closure-verification/2",
            "checks": [{"name": "failed_check", "passed": False, "details": {}}],
            "passed_count": 0,
            "failed_count": 1,
            "all_passed": False,
        }
        (path / "verification.json").write_text(json.dumps(report), encoding="utf-8")
        return {
            "output": str(path),
            "manifest": {"cases": [{}, {}]},
            "verification": report,
        }

    monkeypatch.setattr(closure, "run_all", fake_run_all)
    monkeypatch.setattr("sys.argv", ["run_ar_scientific_closure", str(output)])
    with pytest.raises(SystemExit) as raised:
        closure.main()
    assert raised.value.code == 1
    assert (output / "verification.json").is_file()
    assert json.loads((output / "verification.json").read_text())["failed_count"] == 1


def test_run_all_preserves_verification_report_when_aborted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "aborted"

    def explode(path: Path) -> dict:
        path.mkdir(parents=True, exist_ok=True)
        raise RuntimeError("injected mid-run failure")

    monkeypatch.setattr(closure, "_run_all_impl", explode)
    with pytest.raises(RuntimeError, match="injected mid-run failure"):
        closure.run_all(output)
    report = json.loads((output / "verification.json").read_text(encoding="utf-8"))
    assert report["failed_count"] == 1
    assert report["all_passed"] is False
    assert report["checks"][0]["name"] == "run_aborted_before_completion"
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "aborted"


def test_run_all_existing_path_preserves_error_without_aborted_report(tmp_path: Path) -> None:
    existing_dir = tmp_path / "existing"
    existing_dir.mkdir()
    with pytest.raises(FileExistsError):
        closure.run_all(existing_dir)
    assert not (existing_dir / "verification.json").exists()
    existing_file = tmp_path / "existing-file.txt"
    existing_file.write_text("keep-me", encoding="utf-8")
    with pytest.raises(FileExistsError):
        closure.run_all(existing_file)
    assert existing_file.read_text(encoding="utf-8") == "keep-me"


def test_csv_coordinate_precision_preserves_sub_ulp_wavelengths(tmp_path: Path) -> None:
    first_m = 6.704e-7
    second_m = first_m + 1.06e-22
    encoded_first = closure._nm_coordinate_text(first_m)
    encoded_second = closure._nm_coordinate_text(second_m)
    assert encoded_first != encoded_second
    path = tmp_path / "coords.csv"
    closure._write_csv(
        path,
        ["wavelength_m", "wavelength_nm"],
        [[first_m, encoded_first], [second_m, encoded_second]],
    )
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    assert lines[1].split(",")[1] != lines[2].split(",")[1]


def test_csv_uses_rfc_escaping_and_roundtrip_precision(tmp_path: Path) -> None:
    path = tmp_path / "escaped.csv"
    value = 1.2345678901234567
    closure._write_csv(
        path,
        ["text", "number", "note"],
        [['comma, quote" and line', value, "plain"]],
    )
    import csv as csv_module

    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv_module.DictReader(stream))
    assert len(rows) == 1
    assert rows[0]["text"] == 'comma, quote" and line'
    assert float(rows[0]["number"]) == value
    assert rows[0]["note"] == "plain"


def test_plot_masked_spectrum_never_connects_across_blank_gap() -> None:
    figure, axis = plt.subplots()
    wavelength_nm = [500.0, 500.01, 600.0, 600.01]
    values = [1.0, 2.0, 3.0, 4.0]
    info = closure._plot_masked_spectrum(
        axis,
        __import__("numpy").asarray(wavelength_nm),
        __import__("numpy").asarray(values),
        threshold=0.5,
        gap_nm=0.5,
    )
    assert info["no_connected_point_exceeds_gap_limit"] is True
    assert info["max_connected_gap_nm"] <= 0.5
    assert info["segments"] >= 2
    line = axis.lines[0]
    assert __import__("numpy").isnan(line.get_ydata()).any()
    plt.close(figure)


def test_uniform_slab_analytic_reference_passes() -> None:
    result = closure._uniform_slab_analytic_reference()
    assert result["max_relative_difference"] < 1.0e-12
