"""Regression checks for evidence binding and local atlas classification."""

import hashlib
import json
import sys
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from arspectwin.simulate.external_verification import (
    ExternalReferenceSpec,
    ExternalVerificationDiscrepancy,
    ExternalVerificationReport,
)
from scripts import r4_audit_model_sources as audit
from scripts import r42_domain_atlas as atlas
from scripts.r42_domain_atlas import matched_external, replay_attested


@pytest.mark.parametrize(
    "left,right",
    [
        ("a" * 64, "sha256:" + "a" * 64),
        ("sha256:" + "a" * 64, "a" * 64),
    ],
)
def test_same_dataset_prefix_normalization(left, right):
    report = ExternalVerificationReport(
        category="solver_verification",
        run_condition_identity="condition",
        arspectwin_model_id="model",
        arspectwin_dataset_sha256=left,
        reference=ExternalReferenceSpec(
            name="code",
            kind="ColRadPy",
            version="1",
            same_atomic_dataset=True,
            dataset_sha256=right,
        ),
        discrepancy=ExternalVerificationDiscrepancy(),
        applicability_scope="one condition",
    )
    assert not report.validates_physical_data_truth
    wrong = report.model_dump()
    wrong["reference"]["dataset_sha256"] = "sha256:" + "b" * 64
    with pytest.raises(ValidationError, match="matching dataset SHA-256"):
        ExternalVerificationReport.model_validate(wrong)


def test_external_requires_exact_model_condition_and_source():
    report = ExternalVerificationReport(
        category="model_comparison",
        run_condition_identity="condition",
        arspectwin_model_id="model",
        arspectwin_dataset_sha256="a" * 64,
        reference=ExternalReferenceSpec(
            name="ADF11",
            kind="ADF11",
            version="1",
            same_atomic_dataset=False,
            asset_sha256_by_role={"scd": "b" * 64, "acd": "sha256:" + "c" * 64},
        ),
        discrepancy=ExternalVerificationDiscrepancy(),
        applicability_scope="one condition",
    )
    result = SimpleNamespace(
        model_id="model", dataset_sha256="a" * 64, condition_identity="condition"
    )
    hashes = {"b" * 64, "c" * 64}
    assert matched_external(result, [report], hashes) == ["model_comparison"]
    assert matched_external(result, [report], {"c" * 64}) == []
    result.model_id = "other"
    assert matched_external(result, [report], hashes) == []
    result.model_id = "model"
    result.condition_identity = "other"
    assert matched_external(result, [report], hashes) == []
    result.condition_identity = "condition"
    missing = report.model_copy(
        update={
            "reference": report.reference.model_copy(
                update={
                    "asset_sha256_by_role": {"scd": "b" * 64},
                }
            )
        }
    )
    assert matched_external(result, [missing], hashes) == []
    with pytest.raises(ValidationError, match="experimental_validation"):
        ExternalVerificationReport.model_validate(
            {**report.model_dump(), "validates_physical_data_truth": True}
        )


def test_replay_requires_complete_matching_attestation():
    record = dict(
        case="case",
        baseline_sha256="a",
        verified=True,
        identity_mismatches=[],
        numerical_mismatches=[],
        quality_mismatches=[],
        provenance_mismatches=[],
    )
    assert replay_attested(record, "case", "a")
    assert not replay_attested(record, "case", "b")
    assert not replay_attested({**record, "provenance_mismatches": ["source"]}, "case", "a")
    assert not replay_attested({**record, "error": "failed"}, "case", "a")


def test_frozen_node_is_not_offgrid(monkeypatch):
    monkeypatch.setattr(atlas, "source_sensitivity", lambda *_: None)
    request = SimpleNamespace(
        temperature_policy="frozen_default", te_eV=3.25, model_dump=lambda **_: {}
    )
    result = SimpleNamespace(
        input=request,
        model_id=atlas.MODEL45,
        dataset_sha256="a" * 64,
        condition_identity="condition",
        observation_identity="observation",
        fractions={"ArI": 1.0},
        visible_line_radiance_W_m2_sr=0.0,
        full_matrix_normalized_residual=0.0,
        solver_acceptance={},
        truncation_passed=False,
        applicability_status="restricted",
    )
    assert (
        atlas.domain_row(result, "historical", [], {})["domains"]["data_coverage"] == "FROZEN_NODE"
    )
    request.te_eV = 3.125
    assert (
        atlas.domain_row(result, "historical", [], {})["domains"]["data_coverage"]
        == "OUTSIDE_FROZEN_NODES"
    )


def test_override_rights_bytes_are_bound_to_summary(tmp_path, monkeypatch):
    custom = tmp_path / "custom.json"
    custom.write_text(
        json.dumps(
            {
                "schema_version": "cr-source-rights/1",
                "sources": {"custom": {"provider": "test", "rights_evidence": "test-only"}},
                "default_audit_model_ids": ["model"],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(audit, "load_data_manifest", lambda: {})
    monkeypatch.setattr(audit, "load_registry", lambda: {})
    monkeypatch.setattr(audit, "get_model_entry", lambda *_: {"asset_id": "asset"})
    monkeypatch.setattr(audit, "get_asset_entry", lambda *_: {})

    def fake_audit(_root, _out, _model, _asset, rights):
        assert rights["custom"][3] == "test-only"
        return {"model_id": "model", "kinetic_process_count": 0, "openadas_direct_counts": {}}

    monkeypatch.setattr(audit, "audit_model", fake_audit)
    out = tmp_path / "out"
    monkeypatch.setattr(
        sys,
        "argv",
        ["audit", "--asset-root", str(tmp_path), "--out", str(out), "--source-rights", str(custom)],
    )
    audit.main()
    hashes = json.loads((out / "summary.json").read_bytes())["evidence_file_sha256"]
    assert hashes["source_rights_config"] == hashlib.sha256(custom.read_bytes()).hexdigest()
    assert (
        hashes["source_rights_config"]
        != hashlib.sha256(audit.DEFAULT_SOURCE_RIGHTS_PATH.read_bytes()).hexdigest()
    )
