"""Reference archives and read-only re-registration; never resume scientific work."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

import yaml
from pydantic import Field

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import digest, merge_sources, pin, read_json
from arspectwin.platform.m1_native_jobs import atomic_json, now
from arspectwin.schemas import StrictModel

MANIFEST = "session-archive.manifest.json"
SESSION_PREFIXES = (
    "m1_native_platform_session_",
    "m1_recovery_platform_session_",
    "m1_archive_platform_session_",
)


class ArchiveConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    archive_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    job_roots: list[Path] = Field(default_factory=list, max_length=16)
    session_roots: list[Path] = Field(default_factory=list, max_length=32)
    session_search_root: Path | None = None
    learning_directories: list[Path] = Field(default_factory=list, max_length=32)
    recovery_directories: list[Path] = Field(default_factory=list, max_length=32)
    max_entries: int = Field(default=128, ge=1, le=256)


@dataclass(frozen=True)
class Candidate:
    kind: str
    directory: Path
    session: Path | None = None


def safe_path(path: Path) -> Path:
    absolute = path.absolute()
    if any(p.is_symlink() or p.is_junction() for p in (absolute, *absolute.parents)):
        raise ValueError("archive paths cannot use symlinks or junctions")
    return absolute.resolve()


def file_under(root: Path, relative: str) -> Path:
    value = Path(relative)
    if value.is_absolute() or ".." in value.parts:
        raise ValueError("archive artifact path escape")
    result = safe_path(root / value)
    if not result.is_relative_to(safe_path(root)) or not result.is_file():
        raise ValueError("registered archive artifact required")
    return result


def discover(config: ArchiveConfig, excluded: set[Path]) -> list[Candidate]:
    candidates: dict[tuple[str, str], Candidate] = {}

    def add(kind: str, path: Path, session: Path | None = None) -> None:
        path = Path(os.path.abspath(path))
        if path.resolve() in excluded:
            return
        candidates[kind, str(path)] = Candidate(kind, path, session)

    for parent in config.job_roots:
        if not parent.is_dir() or parent.is_symlink() or parent.is_junction():
            add("simulation", parent)
            continue
        children = list(parent.iterdir())
        if len(children) > 1024:
            raise ValueError("job directory scan limit exceeded")
        for child in children:
            if child.name != "requests" and (child.is_dir() or child.is_symlink()):
                add("simulation", child)
    sessions = set(config.session_roots)
    if config.session_search_root is not None:
        parent = safe_path(config.session_search_root)
        if parent.is_dir():
            children = list(parent.iterdir())
            if len(children) > 4096:
                raise ValueError("session directory scan limit exceeded")
            sessions.update(p for p in children if p.name.startswith(SESSION_PREFIXES))
    for session in sorted(sessions):
        if session.resolve() in excluded:
            continue
        add("session", session)
        try:
            safe_path(session)
            state = read_json(session / "platform.state.json")
        except (OSError, ValueError):
            continue  # Session record above remains visible, including its error.
        if state.get("status") not in {"stopped", "failed_startup", "failed"}:
            continue  # Active/incomplete session is not a resumable source.
        for kind, subdir in (
            ("learning_run", "native-predictions"),
            ("recovery_run", "native-recovery"),
        ):
            runs = session / subdir / "runs"
            if not runs.exists():
                continue
            safe_path(runs)
            children = list(runs.iterdir())
            if len(children) > config.max_entries:
                raise ValueError("run directory scan limit exceeded")
            for child in children:
                if child.is_dir() or child.is_symlink():
                    add(kind, child, session)
    for path in config.learning_directories:
        add("learning", path)
    for path in config.recovery_directories:
        add("recovery", path)
    result = sorted(candidates.values(), key=lambda c: (c.kind, str(c.directory)))
    if len(result) > config.max_entries:
        raise ValueError("archive entry limit exceeded; no silent truncation")
    return result


def read_candidate(candidate: Candidate) -> dict[str, Any]:
    from arspectwin.platform.m1_archive_readers import read_saved_candidate

    return read_saved_candidate(candidate)


def _fallback(candidate: Candidate, error: BaseException) -> dict[str, Any]:
    state, sources = {}, []
    try:
        root = safe_path(candidate.directory)
        marker = (
            "platform.state.json"
            if candidate.kind == "session"
            else (
                "run.state.json"
                if candidate.kind.endswith("_run")
                else ("bridge.state.json" if candidate.kind == "learning" else "job.state.json")
            )
        )
        if (root / marker).is_file():
            sources.append(pin(root / marker))
            state = read_json(root / marker)
    except (ValueError, OSError):
        pass
    return dict(
        state=state,
        source_jobs=[],
        observations=[],
        parameters=[],
        curves=[],
        downloads={},
        source_bindings=sources,
        registration_error=dict(type=type(error).__name__, message=str(error)),
    )


def build_archive(
    config_path: str | Path, output: str | Path, *, exclude_sessions: set[Path] | None = None
) -> dict[str, Any]:
    path = safe_path(Path(config_path))
    cfg = ArchiveConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
    cfg = cfg.model_copy(
        update={
            **{
                name: [Path(os.path.abspath(path.parent / p)) for p in getattr(cfg, name)]
                for name in (
                    "job_roots",
                    "session_roots",
                    "learning_directories",
                    "recovery_directories",
                )
            },
            "session_search_root": None
            if cfg.session_search_root is None
            else Path(os.path.abspath(path.parent / cfg.session_search_root)),
        }
    )
    root = safe_path(Path(output))
    workspace = Path(__file__).resolve().parents[3]
    protected = [
        *cfg.job_roots,
        *cfg.session_roots,
        *cfg.learning_directories,
        *cfg.recovery_directories,
        *(workspace / n for n in ("src", "tests", "configs", "workflows", "data", "docs")),
    ]
    if any(root.is_relative_to(p.resolve()) or p.resolve().is_relative_to(root) for p in protected):
        raise ValueError("new independent archive output required")
    root.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = dict(status="building", created_utc=now(), automatic_resume=False)
    atomic_json(root / "archive.state.json", state)
    try:
        candidates = discover(cfg, {p.resolve() for p in (exclude_sessions or set())})
        if any(
            root.is_relative_to(c.directory.resolve()) or c.directory.resolve().is_relative_to(root)
            for c in candidates
        ):
            raise ValueError("archive output overlaps a discovered source")
        (root / "snapshots").mkdir()
        entries = []
        for candidate in candidates:
            try:
                value = read_candidate(candidate)
                for name, relative in value["downloads"].items():
                    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,96}", name) or name in {".", ".."}:
                        raise ValueError("flat whitelisted archive download name required")
                    file_under(candidate.directory, relative)
                check_sources(value["source_bindings"])
            except (ValueError, OSError, KeyError, TypeError) as error:
                value = _fallback(candidate, error)
            key = "archive-" + digest([candidate.kind, str(candidate.directory)])[7:31]
            relative = "snapshots/" + key + ".json"
            registration_error = value.pop("registration_error", None)
            atomic_json(root / relative, dict(value, readonly=True))
            entries.append(
                dict(
                    entry_key=key,
                    kind=candidate.kind,
                    directory=str(candidate.directory),
                    session_directory=None if candidate.session is None else str(candidate.session),
                    saved_status=value["state"].get("status", "unavailable"),
                    registration_status="blocked"
                    if registration_error
                    else "verified_at_registration",
                    error=registration_error,
                    source_jobs=value["source_jobs"],
                    readonly=True,
                    snapshot_relative_path=relative,
                    snapshot_sha256=pin(root / relative)["sha256"],
                    source_bindings=value["source_bindings"],
                )
            )
        sources = [
            pin(path),
            pin(Path(__file__)),
            pin(Path(__file__).with_name("m1_archive_readers.py")),
        ]
        manifest = dict(
            schema_version="1.0.0",
            method="saved_session_reference_archive",
            archive_id=cfg.archive_id,
            config_path=str(path),
            created_utc=now(),
            source_bindings=sources,
            entries=entries,
            automatic_resume=False,
            new_scientific_execution_requested=False,
            source_files_copied_or_moved=False,
        )
        manifest["content_sha256"] = digest(manifest)
        atomic_json(root / MANIFEST, manifest)
        state.update(
            status="completed_with_blocked_entries"
            if any(e["error"] for e in entries)
            else "completed",
            entry_count=len(entries),
            manifest_sha256=pin(root / MANIFEST)["sha256"],
            finished_utc=now(),
        )
        atomic_json(root / "archive.state.json", state)
        return manifest
    except BaseException as error:
        state.update(
            status="failed_build",
            error=dict(type=type(error).__name__, message=str(error)),
            finished_utc=now(),
        )
        atomic_json(root / "archive.state.json", state)
        raise


class ArchiveBrowser:
    def __init__(self, directory: str | Path):
        self.root = safe_path(Path(directory))
        self.manifest = read_json(self.root / MANIFEST)
        value = {k: v for k, v in self.manifest.items() if k != "content_sha256"}
        if (
            self.manifest.get("content_sha256") != digest(value)
            or value.get("method") != "saved_session_reference_archive"
        ):
            raise ValueError("archive manifest identity/hash mismatch")
        self.sources = merge_sources(
            [*self.manifest["source_bindings"], pin(self.root / MANIFEST), pin(Path(__file__))]
        )
        self.entries = {e["entry_key"]: e for e in self.manifest["entries"]}
        if len(self.entries) != len(self.manifest["entries"]):
            raise ValueError("duplicate archived entry keys")
        self.check()
        config_path = safe_path(Path(self.manifest["config_path"]))
        if not any(s["path"] == str(config_path) for s in self.manifest["source_bindings"]):
            raise ValueError("archive configuration source binding required")
        cfg = ArchiveConfig.model_validate(yaml.safe_load(config_path.read_text("utf-8")))
        base = config_path.parent
        configured_sessions = {(base / p).resolve() for p in cfg.session_roots}

        def session_allowed(session: Path) -> bool:
            return session in configured_sessions or (
                cfg.session_search_root is not None
                and session.parent == (base / cfg.session_search_root).resolve()
                and session.name.startswith(SESSION_PREFIXES)
            )

        for key, entry in self.entries.items():
            directory = Path(entry["directory"]).absolute()
            kind = entry["kind"]
            expected = "archive-" + digest([kind, str(directory)])[7:31]
            allowed = False
            if kind == "simulation":
                allowed = any(
                    directory == (base / p).resolve() or directory.parent == (base / p).resolve()
                    for p in cfg.job_roots
                )
            elif kind in {"learning", "recovery"}:
                paths = cfg.learning_directories if kind == "learning" else cfg.recovery_directories
                allowed = directory in {(base / p).resolve() for p in paths}
            elif kind == "session":
                allowed = session_allowed(directory)
            elif kind in {"learning_run", "recovery_run"}:
                session = Path(entry["session_directory"]).absolute()
                subdir = "native-predictions" if kind == "learning_run" else "native-recovery"
                allowed = session_allowed(session) and directory.parent == session / subdir / "runs"
            if key != expected or not allowed:
                raise ValueError("archived directory/key outside bound configuration")

    def check(self) -> None:
        check_sources(self.sources)

    def catalog(self) -> dict[str, Any]:
        self.check()
        rows = [
            {
                k: v
                for k, v in e.items()
                if k not in {"source_bindings", "snapshot_relative_path", "snapshot_sha256"}
            }
            for e in self.entries.values()
        ]
        jobs = {e["directory"]: e["entry_key"] for e in rows if e["kind"] == "simulation"}
        relations = [
            dict(entry_key=e["entry_key"], source_job_directory=p, simulation_entry_key=jobs.get(p))
            for e in rows
            if e["kind"] != "simulation"
            for p in e["source_jobs"]
        ]
        return dict(
            archive_id=self.manifest["archive_id"],
            created_utc=self.manifest["created_utc"],
            entries=rows,
            relations=relations,
            readonly=True,
            source_validation="on_selection_not_catalog",
            automatic_resume=False,
            scientific_execution_count=0,
        )

    def detail(self, key: str) -> dict[str, Any]:
        self.check()
        if key not in self.entries:
            raise ValueError("registered archived entry required")
        entry = self.entries[key]
        relative = "snapshots/" + key + ".json"
        if entry["snapshot_relative_path"] != relative:
            raise ValueError("archive snapshot path mismatch")
        snapshot = file_under(self.root, relative)
        if pin(snapshot)["sha256"] != entry["snapshot_sha256"]:
            raise ValueError("archive snapshot hash mismatch")
        check_sources(entry["source_bindings"])
        value = read_json(snapshot)
        value["entry"] = {
            k: v
            for k, v in entry.items()
            if k not in {"source_bindings", "snapshot_relative_path", "snapshot_sha256"}
        }
        value["verified_outputs"] = entry["registration_status"] == "verified_at_registration"
        return value

    def curve(self, key: str, observation_id: str) -> dict[str, Any]:
        value = self.detail(key)
        curves = [c for c in value["curves"] if c["observation_id"] == observation_id]
        if not value["verified_outputs"] or len(curves) != 1:
            raise ValueError("registered saved native curve required")
        return cast(dict[str, Any], curves[0])

    def artifact(self, key: str, name: str) -> Path:
        value = self.detail(key)
        if not value["verified_outputs"] or name not in value["downloads"]:
            raise ValueError("whitelisted verified archived artifact required")
        return file_under(Path(value["entry"]["directory"]), value["downloads"][name])
