"""Core tests for the desktop M1 request and job runner."""

import json
from pathlib import Path

import pytest

from arspectwin.desktop.m1_job import (
    IncompleteM1RequestError,
    M1DesktopRequest,
    run_m1_desktop_job,
)


def _complete(tmp_path: Path, **overrides: object) -> M1DesktopRequest:
    values: dict[str, object] = dict(
        output_root=str(tmp_path),
        excitation_temperature_eV=1.6,
        total_upper_column_density_m2=2.0e10,
        intrinsic_gaussian_sigma_m=2.1e-11,
    )
    values.update(overrides)
    return M1DesktopRequest(**values)


def test_missing_parameters_block_before_any_job_directory(tmp_path: Path) -> None:
    request = M1DesktopRequest(output_root=str(tmp_path))
    assert request.missing_fields() == [
        "激发温度 / eV",
        "上能级柱密度 / m^-2",
        "本征 Gaussian σ / m",
    ]
    with pytest.raises(IncompleteM1RequestError, match="激发温度"):
        run_m1_desktop_job(request)
    assert not list(tmp_path.iterdir())


def test_missing_input_file_is_rejected_before_job_creation(tmp_path: Path) -> None:
    request = _complete(tmp_path, atomic_snapshot_path="data/processed/does-not-exist.yaml")
    with pytest.raises(FileNotFoundError, match="原子快照"):
        run_m1_desktop_job(request)
    assert not list(tmp_path.iterdir())


@pytest.mark.local_processed_data
def test_job_runs_existing_preview_chain_and_records_state(tmp_path: Path) -> None:
    result = run_m1_desktop_job(_complete(tmp_path))
    assert result.job_directory.is_dir()
    assert result.manifest_path.is_file()
    assert result.figure_path.is_file()
    state = json.loads((result.job_directory / "job.state.json").read_text(encoding="utf-8"))
    assert state["status"] == "completed"
    assert state["output_directory"] == str(result.output_directory)
    request = json.loads((result.job_directory / "request.json").read_text(encoding="utf-8"))
    assert request["excitation_temperature_eV"] == 1.6
    assert request["resolved_inputs"]["atomic_snapshot_path"].endswith(
        "ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml"
    )
