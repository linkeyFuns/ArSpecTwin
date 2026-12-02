"""Golden CPU agreement over all saved M1 joint perturbation corners."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from test_m1_joint_shape_linearity import _artifacts
from typer.testing import CliRunner

from arspectwin.cli import app
from arspectwin.infer.m1_joint_backend_audit import (
    _signal_agreement,
    audit_m1_joint_backend,
    validate_m1_joint_backend_audit,
    write_m1_joint_backend_audit,
)
from arspectwin.instrument import GaussianLineInstrumentOperator


def test_signal_agreement_uses_peak_supported_pixels() -> None:
    cpu = np.array([0.0, 2.0, 100.0])
    fast = np.array([1e-5, 2.01, 100.1])
    l2, active = _signal_agreement(cpu, fast)
    assert l2 == pytest.approx(np.linalg.norm(fast - cpu) / np.linalg.norm(cpu))
    assert active == pytest.approx(0.005)
    with pytest.raises(ValueError, match="signal arrays"):
        _signal_agreement(np.zeros(2), np.ones(2))


def test_joint_backend_audit_retains_all_rows_and_hashes(tmp_path: Path) -> None:
    _, joint_dir, _ = _artifacts(tmp_path)
    result = audit_m1_joint_backend(joint_dir)
    assert len(result.rows) == 9
    assert all(row.status == "within_tolerance" for row in result.rows)
    assert result.fast_expected_counts.shape == result.cpu_expected_counts.shape
    written = write_m1_joint_backend_audit(result, tmp_path / "backend-audit")
    assert validate_m1_joint_backend_audit(written.directory).within_tolerance_count == 9
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_m1_joint_backend_audit(result, written.directory)
    written.arrays_path.write_bytes(written.arrays_path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="arrays hash"):
        validate_m1_joint_backend_audit(written.directory)


def test_joint_backend_cli(tmp_path: Path) -> None:
    _, joint_dir, _ = _artifacts(tmp_path)
    output = tmp_path / "cli-audit"
    run = CliRunner().invoke(
        app,
        [
            "simulate",
            "audit-m1-joint-backend",
            str(joint_dir),
            str(output),
        ],
    )
    assert run.exit_code == 0, run.output
    assert "simulation assumptions only" in run.output
    manifest = json.loads((output / "m1-joint-backend.manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["rows"]) == 9


def test_unsupported_backend_preserves_every_cpu_scenario(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, joint_dir, _ = _artifacts(tmp_path)

    def reject_backend(*_args: object, **_kwargs: object) -> None:
        raise ValueError("test-only unsupported instrument")

    monkeypatch.setattr(GaussianLineInstrumentOperator, "from_model", reject_backend)
    result = audit_m1_joint_backend(joint_dir)
    assert len(result.rows) == 9
    assert all(row.status == "backend_unsupported" for row in result.rows)
    assert np.isnan(result.fast_expected_counts).all()
