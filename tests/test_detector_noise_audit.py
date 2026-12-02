from __future__ import annotations

import json
from pathlib import Path

import pytest

from arspectwin.instrument import (
    run_detector_noise_moment_audit,
    run_detector_noise_moment_audit_config,
)


def test_repository_detector_noise_audit_config_is_reproducible() -> None:
    path = (
        Path(__file__).parents[1]
        / "configs"
        / "instruments"
        / "generic_detector_noise_moment_audit_v0.1.0.yaml"
    )
    configured = run_detector_noise_moment_audit_config(path)
    assert configured.config.validation_status == "synthetic_software_test_only"
    assert configured.config_file_sha256.startswith("sha256:")
    assert configured.audit.status == "passed"
    assert len(configured.audit.records) == 7
    assert max(record.mean_absolute_z_score for record in configured.audit.records) < 1.57
    assert max(record.variance_absolute_z_score for record in configured.audit.records) < 1.93
    manifest = configured.manifest_record()
    assert manifest["config_file_sha256"] == configured.config_file_sha256
    json.dumps(manifest, allow_nan=False)


def test_detector_noise_moments_match_poisson_plus_gaussian_expectations() -> None:
    audit = run_detector_noise_moment_audit(
        audit_id="synthetic-detector-noise-moments-test-only",
        mean_counts_levels=(0.0, 10.0, 1000.0),
        read_noise_std_counts=3.0,
        samples_per_level=50_000,
        seed=20260916,
        z_score_limit=6.0,
    )
    assert audit.status == "passed"
    assert audit.shot_noise_enabled
    assert audit.read_noise_enabled
    assert len(audit.records) == 3
    assert all(record.status == "passed" for record in audit.records)
    for record in audit.records:
        assert record.expected_variance_counts2 == pytest.approx(
            record.mean_counts + 9.0
        )
        assert record.mean_absolute_z_score <= 6.0
        assert record.variance_absolute_z_score <= 6.0
        assert record.reason_codes == ()
    json.dumps(audit.manifest_record(), allow_nan=False)


def test_detector_noise_audit_retains_every_failed_level_and_reason() -> None:
    audit = run_detector_noise_moment_audit(
        audit_id="synthetic-detector-noise-failure-test-only",
        mean_counts_levels=(1.0, 100.0, 10_000.0),
        read_noise_std_counts=2.0,
        samples_per_level=1000,
        seed=7,
        z_score_limit=1e-12,
    )
    assert audit.status == "failed"
    assert len(audit.records) == 3
    assert all(record.status == "failed" for record in audit.records)
    assert all(record.reason_codes for record in audit.records)


def test_detector_noise_audit_records_read_noise_ablation() -> None:
    audit = run_detector_noise_moment_audit(
        audit_id="synthetic-shot-noise-only-test-only",
        mean_counts_levels=(1.0, 100.0),
        read_noise_std_counts=0.0,
        samples_per_level=30_000,
        seed=11,
        z_score_limit=6.0,
    )
    assert audit.status == "passed"
    assert audit.shot_noise_enabled
    assert not audit.read_noise_enabled
    assert all(
        record.expected_variance_counts2 == pytest.approx(record.mean_counts)
        for record in audit.records
    )


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"mean_counts_levels": ()}, "at least one"),
        ({"mean_counts_levels": (-1.0,)}, "non-negative"),
        ({"samples_per_level": 1}, "at least two"),
        ({"read_noise_std_counts": -1.0}, "read noise"),
        ({"z_score_limit": 0.0}, "z-score"),
    ],
)
def test_detector_noise_audit_rejects_invalid_contract(
    kwargs: dict[str, object], message: str
) -> None:
    valid: dict[str, object] = {
        "audit_id": "invalid-contract-test-only",
        "mean_counts_levels": (1.0,),
        "read_noise_std_counts": 0.0,
        "samples_per_level": 10,
        "seed": 1,
        "z_score_limit": 3.0,
    }
    valid.update(kwargs)
    with pytest.raises(ValueError, match=message):
        run_detector_noise_moment_audit(**valid)  # type: ignore[arg-type]
