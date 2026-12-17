"""Unified versioned read-only reader for historical research archives under ``reports/``.

Separates historical research data from legacy web workbenches (V09.1-E / Decision D-02):
- Preserves read-only access to all local ``reports/`` archives (M1/M2/broadband/readiness/v05);
- Returns strictly repo-relative paths, explicit availability status, and bounded JSON previews;
- Never fabricates missing metadata fields (absent fields remain ``None``);
- Rejects path traversal and symlinks before reading or downloading any file.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import ConfigDict

from arspectwin.atomic.io import file_sha256
from arspectwin.common.filesystem import reject_linked_path
from arspectwin.schemas import StrictModel
from backend.errors import (
    SimulatorInvalidRequestError,
    SimulatorNotFoundError,
    SimulatorUnavailableError,
)
from backend.runs import PROJECT_ROOT, display_path

DEFAULT_REPORTS_ROOT = PROJECT_ROOT / "reports"
_SAFE_ARCHIVE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_MAX_PREVIEW_BYTES = 256 * 1024
_PREVIEW_EXTENSIONS = frozenset({".json", ".yaml", ".yml", ".md", ".txt"})
_DOWNLOAD_EXTENSIONS = frozenset({
    ".json", ".yaml", ".yml", ".csv", ".tsv", ".md", ".txt", ".npz", ".png", ".svg", ".pdf",
})

ArchiveCategory = Literal[
    "m1_historical",
    "m2_historical",
    "broadband_historical",
    "experiment_readiness",
    "architecture_audit",
    "other_report",
]


class HistoricalArchiveFileEntry(StrictModel):
    """One read-only file inside a local historical archive directory."""

    model_config = ConfigDict(extra="forbid")

    relative_name: str
    size_bytes: int
    extension: str
    download_url: str


class HistoricalArchiveSummary(StrictModel):
    """Catalog row for one historical archive directory under ``reports/``."""

    model_config = ConfigDict(extra="forbid")

    archive_id: str
    category: ArchiveCategory
    relative_path: str
    schema_version: str | None = None
    model_version: str | None = None
    data_source: str | None = None
    manifest_file: str | None = None
    file_count: int
    evidence_note: str


class HistoricalArchiveCatalogResponse(StrictModel):
    """Top-level read-only status & listing for local historical archives."""

    model_config = ConfigDict(extra="forbid")

    available: bool
    reason: str | None = None
    root_relative_path: str
    total_archives: int
    archives: tuple[HistoricalArchiveSummary, ...] = ()
    reader_version: Literal["v091_readonly_v1"] = "v091_readonly_v1"
    read_only: Literal[True] = True


class HistoricalArchiveDetailResponse(StrictModel):
    """Detailed read-only inspection of one historical archive directory."""

    model_config = ConfigDict(extra="forbid")

    summary: HistoricalArchiveSummary
    files: tuple[HistoricalArchiveFileEntry, ...] = ()
    manifest_preview: dict[str, Any] | None = None
    manifest_sha256: str | None = None
    preview_truncated: bool = False
    reader_version: Literal["v091_readonly_v1"] = "v091_readonly_v1"
    read_only: Literal[True] = True


def _classify_archive(name: str) -> tuple[ArchiveCategory, str]:
    lower = name.lower()
    if lower.startswith(("m6_", "m7_", "m8_", "stage2_m1")):
        return "m1_historical", "历史 M1 合成反演/可辨识性研究归档（只读）"
    if lower.startswith(("m2_", "m9_", "m10_", "m11_")):
        return "m2_historical", "历史 M2 动力学/速率/辐射覆盖研究归档（只读）"
    if lower.startswith(("ar-discharge", "ar-full-spectrum", "ar-ii-", "v05")):
        return "broadband_historical", "历史宽波段/真空光谱核验归档（只读）"
    if lower.startswith(("m12_", "sr430-", "v03-sr430")):
        return "experiment_readiness", "实验标定与硬件就绪度历史审计归档（只读）"
    if lower.startswith(("v09-", "project_progress")):
        return "architecture_audit", "架构合规与阶段进度报告归档（只读）"
    return "other_report", "本地科研历史归档（只读）"


def _find_manifest_candidate(archive_dir: Path) -> Path | None:
    candidates = [
        "manifest.json",
        "summary.json",
        "report.json",
        "index.json",
    ]
    for name in candidates:
        candidate = archive_dir / name
        if candidate.is_file() and not candidate.is_symlink():
            return candidate
    for path in sorted(archive_dir.glob("*manifest*.json")):
        if path.is_file() and not path.is_symlink():
            return path
    for path in sorted(archive_dir.glob("*.json")):
        if path.is_file() and not path.is_symlink():
            return path
    return None


def _extract_versioned_metadata(
    manifest_path: Path | None,
) -> tuple[str | None, str | None, str | None, dict[str, Any] | None, str | None, bool]:
    if manifest_path is None:
        return None, None, None, None, None, False
    try:
        size = manifest_path.stat().st_size
        sha = file_sha256(manifest_path)
        if size > _MAX_PREVIEW_BYTES:
            return None, None, None, None, sha, True
        parsed = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None, None, None, None, False
    if not isinstance(parsed, dict):
        return None, None, None, None, sha, False
    schema_v = parsed.get("schema_version")
    model_v = parsed.get("model_version") or parsed.get("arspectwin_version")
    source_v = parsed.get("source_id") or parsed.get("data_source") or parsed.get("dataset_id")
    return (
        str(schema_v) if isinstance(schema_v, str) else None,
        str(model_v) if isinstance(model_v, str) else None,
        str(source_v) if isinstance(source_v, str) else None,
        parsed,
        sha,
        False,
    )


class HistoricalArchiveReaderService:
    """Versioned read-only reader over local ``reports/`` research archives."""

    def __init__(self, reports_root: Path = DEFAULT_REPORTS_ROOT) -> None:
        self._root = Path(reports_root)

    def _safe_archive_dir(self, archive_id: str) -> Path:
        if not _SAFE_ARCHIVE_ID_RE.fullmatch(archive_id) or ".." in archive_id:
            raise SimulatorInvalidRequestError("历史归档 ID 非法")
        if not self._root.is_dir():
            raise SimulatorUnavailableError("本地历史归档目录 reports/ 不存在")
        try:
            reject_linked_path(self._root)
        except ValueError as err:
            raise SimulatorUnavailableError("历史归档根目录不可使用符号链接") from err
        target = self._root / archive_id
        if not target.exists():
            raise SimulatorNotFoundError(f"未找到历史归档 {archive_id}")
        if not target.is_dir():
            raise SimulatorInvalidRequestError(f"历史归档 {archive_id} 不是目录")
        try:
            reject_linked_path(target)
            if not target.resolve().is_relative_to(self._root.resolve()):
                raise ValueError("archive path escapes reports root")
        except (OSError, ValueError) as err:
            raise SimulatorInvalidRequestError("历史归档路径不可访问") from err
        return target

    def list_archives(
        self, *, category: ArchiveCategory | None = None
    ) -> HistoricalArchiveCatalogResponse:
        root_rel = display_path(self._root)
        if not self._root.is_dir():
            return HistoricalArchiveCatalogResponse(
                available=False,
                reason="本地历史归档目录 reports/ 缺失（只读空态）",
                root_relative_path=root_rel,
                total_archives=0,
                archives=(),
            )
        try:
            reject_linked_path(self._root)
        except ValueError:
            return HistoricalArchiveCatalogResponse(
                available=False,
                reason="历史归档根目录为符号链接，已拒绝访问",
                root_relative_path=root_rel,
                total_archives=0,
                archives=(),
            )

        items: list[HistoricalArchiveSummary] = []
        for entry in sorted(self._root.iterdir(), key=lambda p: p.name):
            if not entry.is_dir() or entry.is_symlink():
                continue
            if not _SAFE_ARCHIVE_ID_RE.fullmatch(entry.name):
                continue
            cat, note = _classify_archive(entry.name)
            if category is not None and cat != category:
                continue
            files = [p for p in entry.rglob("*") if p.is_file() and not p.is_symlink()]
            manifest_path = _find_manifest_candidate(entry)
            schema_v, model_v, source_v, _, _, _ = _extract_versioned_metadata(manifest_path)
            items.append(
                HistoricalArchiveSummary(
                    archive_id=entry.name,
                    category=cat,
                    relative_path=display_path(entry),
                    schema_version=schema_v,
                    model_version=model_v,
                    data_source=source_v,
                    manifest_file=(
                        manifest_path.relative_to(entry).as_posix()
                        if manifest_path is not None
                        else None
                    ),
                    file_count=len(files),
                    evidence_note=note,
                )
            )
        return HistoricalArchiveCatalogResponse(
            available=True,
            reason=None,
            root_relative_path=root_rel,
            total_archives=len(items),
            archives=tuple(items),
        )

    def inspect_archive(self, archive_id: str) -> HistoricalArchiveDetailResponse:
        archive_dir = self._safe_archive_dir(archive_id)
        cat, note = _classify_archive(archive_id)
        file_entries: list[HistoricalArchiveFileEntry] = []
        for path in sorted(archive_dir.rglob("*")):
            if not path.is_file() or path.is_symlink():
                continue
            rel = path.relative_to(archive_dir).as_posix()
            ext = path.suffix.lower()
            file_entries.append(
                HistoricalArchiveFileEntry(
                    relative_name=rel,
                    size_bytes=path.stat().st_size,
                    extension=ext,
                    download_url=f"/api/history/archives/{archive_id}/files/{rel}",
                )
            )
        manifest_path = _find_manifest_candidate(archive_dir)
        schema_v, model_v, source_v, preview, sha, truncated = _extract_versioned_metadata(
            manifest_path
        )
        summary = HistoricalArchiveSummary(
            archive_id=archive_id,
            category=cat,
            relative_path=display_path(archive_dir),
            schema_version=schema_v,
            model_version=model_v,
            data_source=source_v,
            manifest_file=(
                manifest_path.relative_to(archive_dir).as_posix()
                if manifest_path is not None
                else None
            ),
            file_count=len(file_entries),
            evidence_note=note,
        )
        return HistoricalArchiveDetailResponse(
            summary=summary,
            files=tuple(file_entries),
            manifest_preview=preview,
            manifest_sha256=sha,
            preview_truncated=truncated,
        )

    def resolve_file(self, archive_id: str, relative_name: str) -> Path:
        archive_dir = self._safe_archive_dir(archive_id)
        if not relative_name or relative_name.startswith("/") or "\\" in relative_name:
            raise SimulatorInvalidRequestError("归档文件路径非法")
        parts = Path(relative_name).parts
        if any(part in ("", ".", "..") for part in parts):
            raise SimulatorInvalidRequestError("归档文件路径禁止包含相对跳转")
        target = archive_dir.joinpath(*parts)
        try:
            current = archive_dir
            for part in parts:
                current = current / part
                reject_linked_path(current)
            if not target.resolve().is_relative_to(archive_dir.resolve()):
                raise ValueError("file escapes archive root")
        except (OSError, ValueError) as err:
            raise SimulatorInvalidRequestError("归档文件路径不可访问") from err
        if not target.is_file():
            raise SimulatorNotFoundError(f"历史归档文件不存在：{archive_id}/{relative_name}")
        if target.suffix.lower() not in _DOWNLOAD_EXTENSIONS:
            raise SimulatorInvalidRequestError(f"不支持下载该文件类型：{target.suffix}")
        return target


history_reader_service = HistoricalArchiveReaderService()
