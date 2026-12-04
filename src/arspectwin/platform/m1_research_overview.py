"""Read-only, sealed-report snapshots; no scientific modules or array loaders."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import re
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import RLock
from typing import Any, Literal, cast
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from arspectwin.platform import m1_research_overview_assets as assets
from arspectwin.platform.m1_sockets import exclusive_bind

Family = Literal["robustness", "diagnostics", "constraint", "center", "precision"]
HASH = r"^sha256:[0-9a-f]{64}$"
KEY = r"^[a-z][a-z0-9-]{0,63}$"
DEFAULT_CONFIG = "configs/platform/ar_i_m1_research_overview_stage143_v0.1.0.yaml"

# Exact schemas/file sets, not arbitrary report-directory browsing.
SPECS: dict[str, dict[str, Any]] = {
    "robustness": dict(
        step=138,
        manifest="robustness-report.manifest.json",
        summary="robustness-summary.json",
        study="six-point-noisy-robustness-stage138",
        science_key="scientific_evaluations",
        figures=["recovery-scatter", "bias-and-dispersion", "model-costs"],
        csv=["replicate-results", "point-model-summary", "paired-costs", "cost-signs"],
        html=True,
        new_fits=96,
    ),
    "diagnostics": dict(
        step=139,
        manifest="source-diagnostics-report.manifest.json",
        summary="diagnostics-summary.json",
        study="six-source-local-diagnostics-stage139",
        science_key="scientific_calls",
        figures=["parameter-coupling", "temperature-information", "line-region-information"],
        csv=[
            "point-summary",
            "singular-values",
            "weak-directions",
            "temperature-projections",
            "region-information",
        ],
        html=False,
        new_fits=0,
    ),
    "constraint": dict(
        step=140,
        manifest="response-constraint-report.manifest.json",
        summary="constraint-summary.json",
        study="response-constraint-stage140",
        science_key="scientific_calls",
        figures=["paired-temperature-errors", "point-temperature-statistics", "response-and-costs"],
        csv=[
            "paired-observations",
            "point-statistics",
            "objective-components",
            "optimizer-attempts",
        ],
        html=False,
        new_fits=48,
    ),
    "center": dict(
        step=141,
        manifest="center-offset-report.manifest.json",
        summary="center-offset-summary.json",
        study="response-center-offset-stage141",
        science_key="scientific_calls",
        figures=[
            "temperature-bias-by-center",
            "temperature-dispersion-and-rmse",
            "paired-parameter-shifts",
        ],
        csv=["all-case-fits", "point-statistics", "paired-shifts", "objective-components"],
        html=False,
        new_fits=96,
    ),
    "precision": dict(
        step=142,
        manifest="precision-report.manifest.json",
        summary="precision-summary.json",
        study="response-precision-stage142",
        science_key="scientific_calls",
        figures=[
            "precision-temperature-shifts",
            "six-case-temperature-statistics",
            "weak-minus-strong-parameters",
        ],
        csv=[
            "all-case-fits",
            "point-statistics",
            "paired-shifts",
            "objective-components",
            "point-precision-changes",
            "center-contrasts",
        ],
        html=False,
        new_fits=96,
    ),
}


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def byte_hash(value: bytes) -> str:
    return "sha256:" + hashlib.sha256(value).hexdigest()


def no_links(path: Path) -> None:
    if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
        raise ValueError("symlink/junction paths unsupported")


def local_file(path: Path, workspace: Path) -> Path:
    no_links(path)
    resolved = path.resolve()
    if not resolved.is_relative_to(workspace) or not resolved.is_file():
        raise ValueError("registered file must exist within this workspace")
    return resolved


class Registration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(pattern=KEY)
    family: Family
    directory: Path
    manifest_sha256: str = Field(pattern=HASH)


class OverviewConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["1.0.0"]
    overview_id: str = Field(pattern=KEY)
    reports: tuple[Registration, ...] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def unique(self) -> OverviewConfig:
        for values in (
            [r.key for r in self.reports],
            [r.family for r in self.reports],
            [r.directory for r in self.reports],
        ):
            if len(set(values)) != len(values):
                raise ValueError("report keys, families and directories must be unique")
        return self


def expected_names(spec: dict[str, Any]) -> set[str]:
    names = {spec["summary"], "results.zh.md", "results.en.md"}
    names.update(n + ext for n in spec["figures"] for ext in (".png", ".svg"))
    names.update(n + ".csv" for n in spec["csv"])
    if spec["html"]:
        names.update(("index.zh.html", "index.en.html"))
    return names


def saved_table(family: str, summary: dict[str, Any]) -> dict[str, Any]:
    """Project saved scalars only. No fits, statistics or physical inference here."""
    if family == "precision":
        columns = [
            "scenario",
            "center",
            "standard_deviation",
            "reused",
            "declared_fits",
            "finite_fits",
            "mean_absolute_T_error_K",
            "mean_signed_T_error_K",
            "status_counts",
        ]
        rows = summary["case_summaries"]
    elif family == "center":
        columns = [
            "scenario",
            "center",
            "declared_pairs",
            "finite_pairs",
            "mean_temperature_shift_K",
            "mean_absolute_T_error_change_K",
            "lower_absolute_T_error",
            "higher_absolute_T_error",
            "tied_absolute_T_error",
        ]
        rows = summary["comparisons"]
    elif family == "diagnostics":
        columns = ["point_index", "status", "numerical_rank", "condition_number"]
        rows = [
            dict(
                point_index=p["point_index"],
                status=p["status"],
                numerical_rank=p["metrics"]["numerical_rank"] if p["metrics"] else None,
                condition_number=p["metrics"]["condition_number"] if p["metrics"] else None,
            )
            for p in summary["points"]
        ]
    elif family == "constraint":
        columns = [
            "declared_pairs",
            "finite_pairs",
            "abs_error_improved_pairs",
            "abs_error_worsened_pairs",
            "abs_error_unchanged_pairs",
            "mean_paired_abs_error_change_K",
            "constrained_status_counts",
        ]
        rows = [summary]
    else:
        columns = [
            "point_index",
            "mode",
            "source_temperature_K",
            "source_velocity_sigma_m_s",
            "status_counts",
            "temperature_error_K",
        ]
        rows = summary["groups"]
    return dict(columns=columns, rows=[[row[column] for column in columns] for row in rows])


class ResearchOverview:
    """Atomic in-memory snapshots of original bytes, invalidated on failed refresh.

    Sources are fully hashed at startup and each /api/catalog request. Artifact
    GETs deliver the validated snapshot, not the possibly edited current disk.
    Links contain the snapshot identity. This is intentionally not a live watcher.
    """

    def __init__(self, config_path: str | Path, *, workspace: Path):
        no_links(workspace.absolute())
        self.workspace = workspace.resolve()
        self.path = local_file(Path(config_path).absolute(), self.workspace)
        self.config_bytes = self.path.read_bytes()
        self.config = OverviewConfig.model_validate(yaml.safe_load(self.config_bytes))
        self.lock = RLock()
        self.snapshot_id: str | None = None
        self.bodies: dict[tuple[str, str], bytes] = {}
        self.refresh()

    def _load(
        self, registration: Registration
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, bytes]]:
        raw = self.path.parent / registration.directory
        no_links(raw.absolute())
        root = raw.resolve()
        if not root.is_relative_to(self.workspace / "reports") or not root.is_dir():
            raise ValueError("report directory must be within workspace/reports")
        spec = SPECS[registration.family]
        files = {p.name: local_file(p, self.workspace).read_bytes() for p in root.iterdir()}
        if set(files) != expected_names(spec) | {spec["manifest"]}:
            raise ValueError("registered report inventory/schema mismatch")
        manifest_bytes = files[spec["manifest"]]
        if byte_hash(manifest_bytes) != registration.manifest_sha256:
            raise ValueError("registered manifest hash changed")
        manifest = json.loads(manifest_bytes)
        seal = byte_hash(canonical({k: v for k, v in manifest.items() if k != "content_sha256"}))
        if manifest["content_sha256"] != seal or manifest["directory"] != str(root):
            raise ValueError("report content seal or directory identity mismatch")
        if manifest["array_decodes"] != 0 or manifest[spec["science_key"]] != 0:
            raise ValueError("not a saved-scalar report")
        if manifest["output_hashes"] != {
            n: byte_hash(b) for n, b in files.items() if n != spec["manifest"]
        }:
            raise ValueError("sealed report bytes changed")
        summary = json.loads(files[spec["summary"]])
        if summary.get("study_id", summary.get("sweep_id")) != spec["study"]:
            raise ValueError("report family/study identity mismatch")
        if summary["confidence_interval_computed"] is not False:
            raise ValueError("unexpected confidence-interval contract")
        if summary.get("model_probability_computed", False) is not False:
            raise ValueError("unexpected probability contract")
        return manifest, summary, files

    def refresh(self) -> dict[str, Any]:
        with self.lock:
            # Failed refresh removes all old links and bytes, never keeps stale success.
            self.snapshot_id = None
            self.bodies = {}
            try:
                return self._refresh()
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise ValueError("source/report verification failed; snapshot invalidated") from exc

    def _refresh(self) -> dict[str, Any]:
        if local_file(self.path, self.workspace).read_bytes() != self.config_bytes:
            raise ValueError("registration changed; restart with an explicit config")
        loaded = [(r, *self._load(r)) for r in self.config.reports]
        sources: dict[Path, str] = {}
        for _, manifest, _, _ in loaded:
            for record in manifest["source_bindings"]:
                path = local_file(Path(record["path"]), self.workspace)
                value = record["sha256"]
                if not re.fullmatch(HASH, value) or path in sources and sources[path] != value:
                    raise ValueError("conflicting/invalid source bindings")
                sources[path] = value
        for path, expected in sources.items():
            # Hash bytes without decoding NPZs, arrays or scientific configurations.
            with path.open("rb") as stream:
                actual = "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()
            if actual != expected:
                raise ValueError("sealed source content changed")
        identity = byte_hash(
            canonical(
                dict(
                    config_sha256=byte_hash(self.config_bytes),
                    manifests={r.key: r.manifest_sha256 for r in self.config.reports},
                )
            )
        ).removeprefix("sha256:")
        bodies = {(r.key, n): b for r, _, _, files in loaded for n, b in files.items()}
        reports = []
        for registration, manifest, summary, files in loaded:
            spec = SPECS[registration.family]
            prefix = f"/saved-research/{identity}/{registration.key}/"
            reports.append(
                dict(
                    key=registration.key,
                    family=registration.family,
                    step=spec["step"],
                    study_id=spec["study"],
                    study_status=summary["status"],
                    creation_status=manifest["status"],
                    manifest_sha256=registration.manifest_sha256,
                    source_bindings=len(manifest["source_bindings"]),
                    file_count=len(files),
                    historical_new_fits=spec["new_fits"],
                    historical_counters=summary.get("new_counters", summary.get("counters")),
                    historical_budget=summary.get("new_budget", summary.get("budget")),
                    table=saved_table(registration.family, summary),
                    figures=[
                        dict(name=n, png=prefix + n + ".png", svg=prefix + n + ".svg")
                        for n in spec["figures"]
                    ],
                    documents={lang: prefix + f"results.{lang}.md" for lang in ("zh", "en")},
                    downloads=[
                        dict(
                            name=n, url=prefix + n, sha256=byte_hash(files[n]), bytes=len(files[n])
                        )
                        for n in sorted(files)
                    ],
                )
            )
        result = dict(
            schema_version="1.0.0",
            overview_id=self.config.overview_id,
            snapshot_id=identity,
            verified_at=datetime.now(UTC).isoformat(),
            unique_source_files=len(sources),
            config_sha256=byte_hash(self.config_bytes),
            reports=reports,
            scientific_calls=0,
            array_decodes=0,
            report_regenerations=0,
            delivery_policy="verified_original_byte_snapshot; manual_catalog_refresh_only",
        )
        self.bodies, self.snapshot_id = bodies, identity
        return result

    def artifact(self, snapshot: str, key: str, name: str) -> bytes:
        with self.lock:
            if self.snapshot_id is None or snapshot != self.snapshot_id:
                raise ValueError("snapshot unavailable or superseded; refresh catalogue")
            if (key, name) not in self.bodies:
                raise KeyError("unregistered artifact")
            return self.bodies[(key, name)]


def create_server(app: ResearchOverview, port: int = 0) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def send_body(self, status: int, body: bytes, kind: str, *, filename: str = "") -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'self'; "
                "style-src 'self'; img-src 'self'; connect-src 'self'; "
                "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*; "
                "base-uri 'none'; form-action 'none'",
            )
            if filename:
                self.send_header("X-ArSpec-Content-SHA256", byte_hash(body))
                if not filename.endswith((".png", ".svg")):
                    self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(body)

        def permitted(self) -> bool:
            origin = f"http://127.0.0.1:{cast(ThreadingHTTPServer, self.server).server_port}"
            return (
                self.headers.get("Host") == origin.removeprefix("http://")
                and self.headers.get("Origin", origin) == origin
                and self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin")
            )

        def do_GET(self) -> None:
            if not self.permitted():
                self.send_body(403, b'{"error":"loopback same-origin only"}', "application/json")
                return
            try:
                parsed = urlsplit(self.path)
                if parsed.query or parsed.fragment or "%" in parsed.path:
                    raise KeyError("unsupported URL")
                route = parsed.path
                if route in ("/", "/index.zh.html", "/index.en.html"):
                    lang = "en" if route == "/index.en.html" else "zh"
                    self.send_body(
                        200, assets.html(lang).encode("utf-8"), "text/html; charset=utf-8"
                    )
                elif route in ("/app.js", "/app.css"):
                    body, kind = (
                        (assets.JS, "text/javascript")
                        if route.endswith("js")
                        else (assets.CSS, "text/css")
                    )
                    self.send_body(200, body.encode("utf-8"), kind + "; charset=utf-8")
                elif route == "/api/catalog":
                    self.send_body(200, canonical(app.refresh()), "application/json; charset=utf-8")
                elif route.startswith("/saved-research/"):
                    parts = route.split("/")
                    if len(parts) != 5:
                        raise KeyError("unsupported artifact URL")
                    _, _, snapshot, key, name = parts
                    artifact_body = app.artifact(snapshot, key, name)
                    kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
                    self.send_body(200, artifact_body, kind, filename=name)
                else:
                    raise KeyError("unregistered URL")
            except KeyError:
                self.send_body(
                    404, b'{"error":"unregistered artifact or route"}', "application/json"
                )
            except (ValueError, OSError, TypeError):
                self.send_body(409, b'{"error":"failed_source_or_snapshot"}', "application/json")

        def do_POST(self) -> None:
            self.send_body(405, b'{"error":"read_only_no_science_endpoint"}', "application/json")

        do_PUT = do_POST
        do_DELETE = do_POST
        do_PATCH = do_POST

        def log_message(self, fmt: str, *args: Any) -> None:
            # Visible boundary evidence; filenames are fixed by the registration.
            print(
                f"research-http {self.command} {self.path} {args[1] if len(args) > 1 else ''}",
                flush=True,
            )

    class OwnedServer(ThreadingHTTPServer):
        allow_reuse_address = False
        allow_reuse_port = False
        server_bind = exclusive_bind

    return OwnedServer(("127.0.0.1", port), Handler)
