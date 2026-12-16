"""Local, receipt-bound exports from the unified virtual instrument workbench."""

from __future__ import annotations

import contextlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from platform import python_version

import numpy as np
from numpy.typing import NDArray

from arspectwin.atomic.io import file_sha256
from arspectwin.atomic_io import replace_with_retry
from arspectwin.common.filesystem import reject_linked_path
from arspectwin.run import RunBlockedError, RunSpec, _digest, _inventory, _write_json
from backend.code_identity import CODE_IDENTITY as _CODE_IDENTITY
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.runs import RUN_ID_PATTERN, sanitize_paths

_RUN_SCHEMA = "virtual-lab/1"
_TRANSIENT_SPECTRA = "transient-spectra.npz"
_DOWNLOADS = ("result.json", "manifest.json", "receipt.json", "request.json", _TRANSIENT_SPECTRA)


class VirtualLabRunStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _run_dir(self, run_id: str) -> Path:
        if not RUN_ID_PATTERN.fullmatch(run_id):
            raise SimulatorInvalidRequestError("运行 ID 必须为系统签发的 12 位十六进制")
        path = self.root / run_id
        try:
            for candidate in (self.root.parent, self.root, path, path / "output"):
                reject_linked_path(candidate)
            if not path.resolve().is_relative_to(self.root.resolve()):
                raise ValueError("运行路径超出受管根目录")
        except (OSError, ValueError) as error:
            raise SimulatorInvalidRequestError(sanitize_paths(str(error))) from error
        return path

    def write(
        self, *, submitted: dict[str, object], result: dict[str, object],
        manifest: dict[str, object], transient_spectra: dict[str, NDArray[np.float64]] | None,
    ) -> tuple[str, dict[str, str]]:
        run_id = uuid.uuid4().hex[:12]
        path = self._run_dir(run_id)
        run = RunSpec(config=path / "request.json", output=path / "output", reports_root=self.root)
        started = datetime.now(UTC).isoformat()
        created = False
        try:
            run.output.mkdir(parents=True)
            created = True
            _write_json(run.config, submitted)
            _write_json(run.output / "result.json", {**result, "run_id": run_id})
            if transient_spectra is not None:
                with (run.output / _TRANSIENT_SPECTRA).open("xb") as stream:
                    np.savez_compressed(
                        stream, time_s=transient_spectra["time_s"],
                        wavelength_m=transient_spectra["wavelength_m"],
                        intrinsic_and_emergent_density_W_m2_sr_m=(
                            transient_spectra["intrinsic_and_emergent_density_W_m2_sr_m"]
                        ),
                    )
            manifest_path = run.output / "manifest.json"
            _write_json(manifest_path, {
                **manifest, "schema_version": _RUN_SCHEMA, "run_spec_version": run.schema_version,
                "run_id": run_id, "request_sha256": file_sha256(run.config),
                "artifacts": _inventory(run.output), "code": _CODE_IDENTITY,
                "python": python_version(), "numpy": np.__version__,
                "scientific_validation_performed": False,
            })
            receipt = {
                "run_id": run_id, "status": "completed", "started_at": started,
                "completed_at": datetime.now(UTC).isoformat(),
                "manifest_sha256": file_sha256(manifest_path),
            }
            self._write_receipt(run.output, receipt)
        except (RunBlockedError, ValueError, OSError) as error:
            reason = sanitize_paths(str(error))
            if created:
                with contextlib.suppress(OSError):
                    self._write_receipt(run.output, {
                        "run_id": run_id, "status": "blocked", "started_at": started,
                        "failed_at": datetime.now(UTC).isoformat(), "reason": reason,
                    })
            raise SimulatorUnavailableError(f"无法归档虚拟观测（{run_id}）：{reason}") from error
        return run_id, {
            name: f"/api/scene-lab/virtual/runs/{run_id}/artifacts/{name}" for name in _DOWNLOADS
            if name != _TRANSIENT_SPECTRA or transient_spectra is not None
        }

    @staticmethod
    def _write_receipt(output: Path, receipt: dict[str, str]) -> None:
        temporary = output / ".receipt.tmp"
        try:
            _write_json(temporary, {**receipt, "content_sha256": _digest(receipt)})
            replace_with_retry(temporary, output / "receipt.json")
        finally:
            temporary.unlink(missing_ok=True)

    def artifact(self, run_id: str, name: str) -> Path:
        if name not in _DOWNLOADS:
            raise SimulatorNotFoundError("此文件不在虚拟观测导出清单中")
        directory = self._run_dir(run_id)
        output = directory / "output"
        receipt_path, manifest_path = output / "receipt.json", output / "manifest.json"
        request_path = directory / "request.json"
        target = request_path if name == "request.json" else output / name
        try:
            for path in (receipt_path, manifest_path, request_path, target):
                reject_linked_path(path)
            receipt = json.loads(receipt_path.read_bytes())
            content_sha = receipt.pop("content_sha256", None)
            if (
                receipt.get("status") != "completed" or receipt.get("run_id") != run_id
                or content_sha != _digest(receipt)
                or receipt.get("manifest_sha256") != file_sha256(manifest_path)
            ):
                raise SimulatorUnavailableError("虚拟观测凭据或清单摘要不符")
            manifest = json.loads(manifest_path.read_bytes())
            if manifest.get("schema_version") != _RUN_SCHEMA or manifest.get("run_id") != run_id:
                raise SimulatorUnavailableError("虚拟观测来源清单版本或运行身份不符")
            if manifest.get("request_sha256") != file_sha256(request_path):
                raise SimulatorUnavailableError("虚拟观测请求快照摘要不符")
            if name in ("result.json", _TRANSIENT_SPECTRA):
                digest = file_sha256(target)
                if not any(item.get("path") == name and item.get("sha256") == digest
                           for item in manifest["artifacts"]):
                    raise SimulatorUnavailableError("虚拟观测产物摘要不符")
        except FileNotFoundError as error:
            raise SimulatorNotFoundError("未找到虚拟观测运行或文件") from error
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            raise SimulatorUnavailableError("无法读取虚拟观测运行记录") from error
        return target
