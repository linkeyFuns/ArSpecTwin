from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from test_reduced_cr import _atomic_snapshot, _rates, _synthetic_forward_instrument, _topology
from typer.testing import CliRunner

from arspectwin.atomic import file_sha256
from arspectwin.cli import app
from arspectwin.simulate import (
    run_m2_forward_stress_from_files,
    validate_m2_forward_stress_artifact,
)


def _write_yaml(path: Path, value: object) -> Path:
    path.write_text(yaml.safe_dump(value, sort_keys=False), encoding="utf-8")
    return path


def _file_inputs(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    atomic_path = _write_yaml(tmp_path / "atomic.yaml", _atomic_snapshot().model_dump(mode="json"))
    topology = _topology().model_copy(
        update={"atomic_snapshot_sha256": file_sha256(atomic_path).split(":", 1)[1]}
    )
    topology_path = _write_yaml(tmp_path / "topology.yaml", topology.model_dump(mode="json"))
    rate_path = _write_yaml(tmp_path / "rates.yaml", _rates().model_dump(mode="json"))
    instrument = _synthetic_forward_instrument()
    instrument_path = _write_yaml(tmp_path / "instrument.yaml", {
        "schema_version": "1.0.0",
        "model_id": instrument.model_id,
        "simulation_assumption_only": True,
        "wavelength_medium": instrument.wavelength_medium.value,
        "wavelength_min_nm": float(instrument.pixel_edges_m[0] * 1e9),
        "wavelength_max_nm": float(instrument.pixel_edges_m[-1] * 1e9),
        "pixel_count": 16,
        "ilsf_wavelength_nm": [float(x * 1e9) for x in instrument.ilsf_wavelength_m],
        "ilsf_fwhm_nm": [float(x * 1e9) for x in instrument.ilsf_fwhm_m],
        "ilsf_lorentz_fraction": instrument.ilsf_lorentz_fraction.tolist(),
        "response_wavelength_nm": [float(x * 1e9) for x in instrument.response_wavelength_m],
        "relative_response": instrument.response.tolist(),
        "exposure_s": instrument.exposure_s,
        "conversion_counts_m2_sr_per_joule": instrument.conversion_counts_m2_sr_per_joule,
        "dark_rate_counts_s": instrument.dark_rate_counts_s,
        "read_noise_std_counts": instrument.read_noise_std_counts,
        "full_well_counts": instrument.full_well_counts,
        "adc_bits": instrument.adc_bits,
        "nonlinearity_curvature": instrument.nonlinearity_curvature,
        "curve_out_of_bounds_policy": instrument.curve_out_of_bounds_policy,
    })
    return atomic_path, topology_path, rate_path, instrument_path


def _config_paths() -> tuple[Path, Path]:
    root = Path(__file__).parents[1]
    return (
        root / "configs/simulate/synthetic_m2_forward_replay_v0.1.0.yaml",
        root / "configs/simulate/synthetic_m2_solver_stress_v0.1.0.yaml",
    )


def test_file_replay_matches_54_condition_in_memory_audit(tmp_path: Path) -> None:
    replay_path, grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    audit = run_m2_forward_stress_from_files(
        replay_path, grid_path, atomic_path, topology_path, rate_path, instrument_path
    )
    assert audit.status == "passed"
    assert len(audit.records) == 54
    assert all(record.pixel_count == 16 for record in audit.records)
    assert audit.replay_config_file_sha256 == file_sha256(replay_path)
    assert audit.atomic_snapshot_file_sha256 == file_sha256(atomic_path)
    assert audit.topology_file_sha256 == file_sha256(topology_path)
    assert audit.rate_snapshot_file_sha256 == file_sha256(rate_path)
    assert audit.rate_topology_binding_status == "unbound_legacy"
    assert audit.instrument_file_sha256 == file_sha256(instrument_path)
    assert audit.records[0].expected_linear_counts is not None
    assert np.isclose(
        audit.records[0].expected_signal_counts_sum,
        sum(audit.records[0].expected_linear_counts),
        rtol=1e-12,
    )


def test_file_replay_rejects_atomic_hash_drift_before_run(tmp_path: Path) -> None:
    replay_path, grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    atomic_path.write_text(atomic_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="atomic snapshot hash"):
        run_m2_forward_stress_from_files(
            replay_path, grid_path, atomic_path, topology_path, rate_path, instrument_path
        )


def test_file_replay_rejects_rate_snapshot_bound_to_other_topology(tmp_path: Path) -> None:
    replay_path, grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    rates = _rates().model_copy(update={"topology_file_sha256": "9" * 64})
    _write_yaml(rate_path, rates.model_dump(mode="json"))
    with pytest.raises(ValueError, match="rate snapshot topology hash"):
        run_m2_forward_stress_from_files(
            replay_path, grid_path, atomic_path, topology_path, rate_path, instrument_path
        )


def test_file_replay_rejects_request_bound_rate_without_topology_hash(tmp_path: Path) -> None:
    replay_path, grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    rates = _rates().model_copy(update={"run_request_content_sha256": "8" * 64})
    _write_yaml(rate_path, rates.model_dump(mode="json"))
    with pytest.raises(ValueError, match="request-bound rate snapshot lacks topology hash"):
        run_m2_forward_stress_from_files(
            replay_path, grid_path, atomic_path, topology_path, rate_path, instrument_path
        )


def test_file_replay_records_matching_rate_topology_binding(tmp_path: Path) -> None:
    replay_path, grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    rates = _rates().model_copy(
        update={"topology_file_sha256": file_sha256(topology_path).removeprefix("sha256:")}
    )
    _write_yaml(rate_path, rates.model_dump(mode="json"))
    audit = run_m2_forward_stress_from_files(
        replay_path, grid_path, atomic_path, topology_path, rate_path, instrument_path
    )
    assert audit.rate_topology_binding_status == "matched"


def test_file_replay_cli_writes_nonoverwriting_report(tmp_path: Path) -> None:
    replay_path, grid_path = _config_paths()
    atomic_path, topology_path, rate_path, instrument_path = _file_inputs(tmp_path)
    output_path = tmp_path / "replay.json"
    args = [
        "simulate", "audit-m2-forward", str(replay_path), str(grid_path), str(atomic_path),
        str(topology_path), str(rate_path), str(instrument_path), str(output_path),
    ]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    payload = json.loads(output_path.read_text(encoding="utf-8"))
    assert payload["status_counts"] == {"success": 54, "qc_failed": 0, "model_failed": 0}
    assert payload["rate_snapshot_file_sha256"] == file_sha256(rate_path)
    assert payload["rate_topology_binding_status"] == "unbound_legacy"
    assert validate_m2_forward_stress_artifact(output_path).record_count == 54
    blocked = CliRunner().invoke(app, args)
    assert blocked.exit_code == 1
    assert "refusing to overwrite" in blocked.output
