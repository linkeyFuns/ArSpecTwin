"""Desktop-first M1 preview jobs built on the existing preview API."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import yaml
from pydantic import Field, field_validator

from arspectwin.schemas import StrictModel
from arspectwin.simulate.preview import build_m1_simulation_preview, write_m1_simulation_preview

REPO_ROOT = Path(__file__).resolve().parents[3]

_TEMPLATE_CONFIG = "configs/simulate/ar_i_m1_pre_experiment_preview_grid_checked_v0.1.1.yaml"
_ATOMIC_SNAPSHOT = "data/processed/ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml"
_LINE_SELECTION = "configs/models/ar_i_m0_line_selection_v0.1.0.yaml"
_INSTRUMENT = "configs/instruments/generic_silicon_oes_v1.yaml"


class IncompleteM1RequestError(ValueError):
    """Raised before any compute when required parameters are still placeholders."""


class M1DesktopRequest(StrictModel):
    """Editable parameter surface; numeric fields stay unset until the user supplies them."""

    job_name: str = Field(default="m1-preview", min_length=1, max_length=48, pattern=r"^[\w.-]+$")
    template_preview_config: str = _TEMPLATE_CONFIG
    atomic_snapshot_path: str = _ATOMIC_SNAPSHOT
    line_selection_path: str = _LINE_SELECTION
    instrument_config_path: str = _INSTRUMENT
    output_root: str = "reports/desktop_jobs"
    excitation_temperature_eV: float | None = Field(default=None, gt=0.0)
    total_upper_column_density_m2: float | None = Field(default=None, gt=0.0)
    intrinsic_gaussian_sigma_m: float | None = Field(default=None, gt=0.0)
    intrinsic_lorentz_hwhm_m: float | None = Field(default=None, ge=0.0)

    @field_validator(
        "excitation_temperature_eV",
        "total_upper_column_density_m2",
        "intrinsic_gaussian_sigma_m",
        "intrinsic_lorentz_hwhm_m",
    )
    @classmethod
    def finite_optional(cls, value: float | None) -> float | None:
        if value is not None and not math.isfinite(value):
            raise ValueError("parameter must be finite")
        return value

    def missing_fields(self) -> list[str]:
        """Return the parameter labels that are still placeholders."""
        labels = {
            "excitation_temperature_eV": "激发温度 / eV",
            "total_upper_column_density_m2": "上能级柱密度 / m^-2",
            "intrinsic_gaussian_sigma_m": "本征 Gaussian σ / m",
        }
        return [label for name, label in labels.items() if getattr(self, name) is None]

    def require_complete(self) -> None:
        missing = self.missing_fields()
        if missing:
            raise IncompleteM1RequestError("未配置参数：" + "、".join(missing))


@dataclass(frozen=True)
class M1DesktopJobResult:
    job_directory: Path
    output_directory: Path
    manifest_path: Path
    figure_path: Path


def resolve_repo_path(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = REPO_ROOT / path
    return path.resolve()


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _job_directory(request: M1DesktopRequest) -> Path:
    root = resolve_repo_path(request.output_root)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    directory = root / f"{stamp}_{request.job_name}_{uuid4().hex[:8]}"
    directory.mkdir(parents=True, exist_ok=False)
    return directory


def _preview_config(request: M1DesktopRequest, job_directory: Path) -> Path:
    template = resolve_repo_path(request.template_preview_config)
    payload = yaml.safe_load(template.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("preview template must be a YAML mapping")
    payload["preview_id"] = f"desktop-m1-{job_directory.name}"
    payload["excitation_temperature_eV"] = request.excitation_temperature_eV
    payload["total_upper_column_density_m2"] = request.total_upper_column_density_m2
    payload["intrinsic_gaussian_sigma_m"] = request.intrinsic_gaussian_sigma_m
    if request.intrinsic_lorentz_hwhm_m is not None:
        payload["intrinsic_lorentz_hwhm_m"] = request.intrinsic_lorentz_hwhm_m
    path = job_directory / "preview-config.yaml"
    path.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def run_m1_desktop_job(request: M1DesktopRequest) -> M1DesktopJobResult:
    """Create a new job directory, run the existing M1 preview chain, and record state."""
    request.require_complete()
    inputs = {
        "template_preview_config": resolve_repo_path(request.template_preview_config),
        "atomic_snapshot_path": resolve_repo_path(request.atomic_snapshot_path),
        "line_selection_path": resolve_repo_path(request.line_selection_path),
        "instrument_config_path": resolve_repo_path(request.instrument_config_path),
    }
    labels = {
        "template_preview_config": "预览模板",
        "atomic_snapshot_path": "原子快照",
        "line_selection_path": "谱线选择",
        "instrument_config_path": "仪器配置",
    }
    for name, path in inputs.items():
        if not path.is_file():
            raise FileNotFoundError(f"输入文件不存在：{labels[name]} -> {path}")

    job_directory = _job_directory(request)
    state_path = job_directory / "job.state.json"
    _write_json(
        job_directory / "request.json",
        request.model_dump(mode="json")
        | {"resolved_inputs": {k: str(v) for k, v in inputs.items()}},
    )
    _write_json(
        state_path,
        {
            "status": "running",
            "started_at": datetime.now(UTC).isoformat(),
            "job_directory": str(job_directory),
        },
    )
    try:
        config_path = _preview_config(request, job_directory)
        preview = build_m1_simulation_preview(
            config_path,
            inputs["atomic_snapshot_path"],
            inputs["line_selection_path"],
            inputs["instrument_config_path"],
        )
        written = write_m1_simulation_preview(preview, job_directory / "output")
        result = M1DesktopJobResult(
            job_directory=job_directory,
            output_directory=written.output_directory,
            manifest_path=written.manifest_path,
            figure_path=written.figure_path,
        )
    except Exception as error:
        _write_json(
            state_path,
            {
                "status": "failed",
                "finished_at": datetime.now(UTC).isoformat(),
                "error_type": type(error).__name__,
                "error": str(error),
                "job_directory": str(job_directory),
            },
        )
        raise
    _write_json(
        state_path,
        {
            "status": "completed",
            "finished_at": datetime.now(UTC).isoformat(),
            "job_directory": str(job_directory),
            "output_directory": str(result.output_directory),
            "manifest_path": str(result.manifest_path),
            "figure_path": str(result.figure_path),
            "arrays_file_sha256": written.arrays_file_hash,
            "figure_file_sha256": written.figure_file_hash,
        },
    )
    return result
