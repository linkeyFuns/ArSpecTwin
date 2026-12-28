"""Protect the identity of scan results used in research figures."""

import hashlib
import json
from pathlib import Path

import pytest

from arspectwin.simulate.cr_model_registry import condition_identity
from arspectwin.simulate.cr_research import CRResearchRequest
from scripts.r2_2_parameter_scan import name
from scripts.r3_ar_cr_study import M45, verified_scan_row


@pytest.fixture
def scan(tmp_path: Path) -> tuple[Path, dict, dict]:
    request = CRResearchRequest(
        model_id=M45, mode="fixed_ne", te_eV=1.0, ne_m3=1e18,
        total_ar_m3=1e18, min_nm=200, max_nm=1100, pixel_count=4096,
        instrument_fwhm_nm=1.0, include_lines=True,
    )
    digest = "a" * 64
    result = {
        "input": request.model_dump(mode="json"),
        "model_id": M45,
        "dataset_sha256": digest,
        "source_versions": {"source": "v1"},
        "condition_identity": condition_identity(
            model_id=M45, dataset_sha256=digest, mode=request.mode,
            te_eV=request.te_eV, ne_m3=request.ne_m3, total_ar_m3=request.total_ar_m3,
        ),
        "observation_identity": hashlib.sha256(
            f"cr-research/1:{digest}:{request.model_dump_json()}".encode()
        ).hexdigest(),
        "key_lines": [{"name": "line", "radiance_W_m2_sr": 1.0}],
        "fractions": {"ArI": 1.0},
        "applicability_status": "RESEARCH",
        "line_count": 1,
    }
    path = tmp_path / name(M45, 1.0, 1e18, 1.0)
    path.write_text(json.dumps(result), encoding="utf-8")
    row = {**result, "file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    assets = {M45: {"dataset_sha256": digest, "source_versions": {"source": "v1"}}}
    return tmp_path / "scan-index.json", row, assets


def test_verified_scan_reads_result(scan: tuple[Path, dict, dict]) -> None:
    index, row, assets = scan
    assert verified_scan_row(index, row, assets)["key_lines"][0]["radiance_W_m2_sr"] == 1


@pytest.mark.parametrize("field", ["key_lines", "fractions", "condition_identity", "input"])
def test_modified_index_rejected(scan: tuple[Path, dict, dict], field: str) -> None:
    index, row, assets = scan
    row[field] = "tampered"
    with pytest.raises(ValueError, match=field):
        verified_scan_row(index, row, assets)


def test_wrong_asset_and_modified_file_rejected(scan: tuple[Path, dict, dict]) -> None:
    index, row, assets = scan
    assets[M45]["dataset_sha256"] = "b" * 64
    with pytest.raises(ValueError, match="dataset"):
        verified_scan_row(index, row, assets)
    (index.parent / row["file"]).write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        verified_scan_row(index, row, assets)


def test_scan_path_escape_rejected(scan: tuple[Path, dict, dict]) -> None:
    index, row, assets = scan
    row["file"] = "../outside.json"
    with pytest.raises(ValueError, match="filename"):
        verified_scan_row(index, row, assets)


def test_conflicting_result_model_rejected(scan: tuple[Path, dict, dict]) -> None:
    index, row, assets = scan
    path = index.parent / row["file"]
    result = json.loads(path.read_bytes())
    result["model_id"] = "other-model"
    path.write_text(json.dumps(result), encoding="utf-8")
    row["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="model mismatch"):
        verified_scan_row(index, row, assets)
