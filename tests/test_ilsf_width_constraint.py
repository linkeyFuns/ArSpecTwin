"""An unconstrained Gaussian two-width fit must not pass the calibration gate."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pytest
import yaml
from pydantic import ValidationError

from arspectwin.atomic import file_sha256
from arspectwin.infer.ilsf_width_constraint import (
    IlsfWidthCalibrationSnapshot,
    IlsfWidthNotIdentifiableError,
    require_independent_ilsf_width_constraint,
)
from arspectwin.instrument import load_general_spectrometer_config


def _model():  # type: ignore[no-untyped-def]
    root = Path(__file__).resolve().parents[1]
    return load_general_spectrometer_config(
        root / "configs/instruments/generic_silicon_oes_ilsf_0p10nm_8192px_v0.1.0.yaml"
    ).model


def _payload(model_id: str, source_hash: str) -> dict[str, object]:
    # Contract-only fixture: these are synthetic test literals, not calibration data.
    return {
        "schema_version": "1.0.0",
        "snapshot_id": "synthetic-contract-fixture",
        "source_name": "synthetic unit-test bytes; not an external calibration",
        "source_version": "test-only",
        "access_date": date(2026, 9, 28).isoformat(),
        "source_sha256": source_hash.removeprefix("sha256:"),
        "license_status": "unknown",
        "review_status": "pending",
        "instrument_model_id": model_id,
        "wavelength_medium": "air",
        "wavelength_min_m": 650e-9,
        "wavelength_max_m": 950e-9,
        "ilsf_fwhm_m": 0.10e-9,
        "standard_uncertainty_m": 0.01e-9,
        "measurement_method": "synthetic contract fixture",
        "independent_of_oes_fit": True,
        "applicability_statement": "Test-only coverage check",
    }


def test_missing_or_pending_constraint_never_authorizes_joint_width(tmp_path: Path) -> None:
    model = _model()
    centers = np.asarray([750e-9], dtype=np.float64)
    with pytest.raises(IlsfWidthNotIdentifiableError, match="independent ILSF"):
        require_independent_ilsf_width_constraint(None, None, model, centers)
    source_path = tmp_path / "source.txt"
    source_path.write_text("synthetic unit-test bytes only\n", encoding="utf-8")
    payload = _payload(model.model_id, file_sha256(source_path))
    snapshot_path = tmp_path / "pending.yaml"
    snapshot_path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    with pytest.raises(IlsfWidthNotIdentifiableError, match="approved"):
        require_independent_ilsf_width_constraint(snapshot_path, source_path, model, centers)


def test_provenance_and_scope_are_checked_before_use(tmp_path: Path) -> None:
    model = _model()
    source_path = tmp_path / "source.txt"
    source_path.write_text("synthetic unit-test bytes only\n", encoding="utf-8")
    payload = _payload(model.model_id, file_sha256(source_path))
    payload.update(
        review_status="approved",
        license_status="reviewed",
        reviewer="unit-test-only",
        reviewed_at=datetime(2026, 9, 28, tzinfo=UTC).isoformat(),
    )
    snapshot_path = tmp_path / "approved-test-fixture.yaml"
    snapshot_path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    loaded = require_independent_ilsf_width_constraint(
        snapshot_path, source_path, model, np.asarray([750e-9])
    )
    assert loaded.snapshot.standard_uncertainty_m > 0.0
    assert loaded.source_file_sha256 == file_sha256(source_path)
    with pytest.raises(IlsfWidthNotIdentifiableError, match="coverage"):
        require_independent_ilsf_width_constraint(
            snapshot_path, source_path, model, np.asarray([500e-9])
        )
    source_path.write_text("changed unit-test bytes\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        require_independent_ilsf_width_constraint(
            snapshot_path, source_path, model, np.asarray([750e-9])
        )


def test_snapshot_cannot_claim_approval_without_reviewed_rights() -> None:
    payload = _payload("synthetic-model", "sha256:" + "0" * 64)
    payload.update(
        review_status="approved",
        reviewer="unit-test-only",
        reviewed_at=datetime(2026, 9, 28, tzinfo=UTC).isoformat(),
    )
    with pytest.raises(ValidationError, match="reviewed source rights"):
        IlsfWidthCalibrationSnapshot.model_validate(payload)
