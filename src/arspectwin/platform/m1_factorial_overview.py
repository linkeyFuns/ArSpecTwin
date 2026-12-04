"""Additive six-report, saved-scalar overview; old sealed adapters remain unchanged."""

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
from pydantic import BaseModel, ConfigDict, Field

from arspectwin.platform import m1_factorial_overview_assets as assets
from arspectwin.platform import m1_research_overview as legacy
from arspectwin.platform.m1_sockets import exclusive_bind

DEFAULT_CONFIG = "configs/platform/ar_i_m1_factorial_overview_stage145_v0.1.0.yaml"
FACTORIAL_SPEC: dict[str, Any] = dict(
    manifest="factorial-report.manifest.json",
    summary="factorial-summary.json",
    study="response-factorial-completion-stage144",
    science_key="scientific_calls",
    figures=[
        "aligned-precision-pairs",
        "seven-case-point-statistics",
        "center-precision-interactions",
    ],
    csv=[
        "all-case-fits",
        "point-statistics",
        "case-summary",
        "paired-comparisons",
        "comparison-summary",
        "objective-components",
        "center-precision-interactions",
        "point-interactions",
    ],
    html=False,
)


class FactorialRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(pattern=legacy.KEY)
    family: Literal["factorial"]
    directory: Path
    manifest_sha256: str = Field(pattern=legacy.HASH)


class ExtendedConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["1.0.0"]
    overview_id: str = Field(pattern=legacy.KEY)
    legacy_config: Path
    legacy_config_sha256: str = Field(pattern=legacy.HASH)
    factorial: FactorialRegistration


def project(columns: list[str], rows: list[dict[str, Any]]) -> dict[str, Any]:
    return dict(columns=columns, rows=[[row[c] for c in columns] for row in rows])


def source_file(path: Path, workspace: Path, checked_components: set[Path]) -> Path:
    """Memoize shared path components only within one refresh; hash every source."""
    raw = path.absolute()
    for component in (raw, *raw.parents):
        if component not in checked_components:
            if component.is_symlink() or component.is_junction():
                raise ValueError("symlink/junction source paths unsupported")
            checked_components.add(component)
    resolved = raw.resolve()
    if not resolved.is_relative_to(workspace) or not resolved.is_file():
        raise ValueError("source must exist within workspace")
    return resolved


class SealedLegacyReader(legacy.ResearchOverview):
    """Use the frozen five-family file loader, with one combined source audit later."""

    def __init__(self, config_path: Path, *, workspace: Path):
        self.workspace = workspace
        self.path = legacy.local_file(config_path, workspace)
        self.config_bytes = self.path.read_bytes()
        self.config = legacy.OverviewConfig.model_validate(yaml.safe_load(self.config_bytes))
        self.lock = RLock()
        self.snapshot_id = None
        self.bodies = {}


def factorial_tables(summary: dict[str, Any]) -> dict[str, Any]:
    """Project already saved statistics; never estimate, fit or recompute them."""
    if (summary["observations_reused"], summary["new_fit_slots"], summary["prior_fits_reused"]) != (
        48,
        48,
        288,
    ):
        raise ValueError("unexpected saved cohort")
    sizes = dict(
        cases=7,
        groups=42,
        comparisons=7,
        fits=336,
        pairs=336,
        interactions=96,
        interaction_groups=12,
        points=6,
    )
    if any(len(summary[key]) != n for key, n in sizes.items()):
        raise ValueError("incomplete saved factorial tables")
    cases = summary["cases"]
    grid = {(c["center"], c["standard_deviation"]) for c in cases}
    if grid != {(None, None), *((c, s) for c in (0.02, 0.04, 0.06) for s in (0.01, 0.03))}:
        raise ValueError("incomplete center/precision grid")
    if any(c["reused"] != (c["scenario"] != "weak-aligned-reference") for c in cases):
        raise ValueError("current-step reuse flags inconsistent")
    main = project(
        [
            "scenario",
            "center",
            "standard_deviation",
            "reused",
            "declared_fits",
            "finite_fits",
            "mean_absolute_T_error_K",
            "mean_signed_T_error_K",
            "status_counts",
        ],
        cases,
    )
    point_rows = [
        dict(
            **{
                k: g[k]
                for k in (
                    "point_index",
                    "scenario",
                    "source_temperature_K",
                    "source_velocity_sigma_m_s",
                    "center",
                    "standard_deviation",
                    "declared_fits",
                    "status_counts",
                )
            },
            **{
                k: g["temperature_error_K"][k]
                for k in ("finite_count", "bias", "sample_sd", "rmse")
            },
        )
        for g in summary["groups"]
    ]
    comparison_columns = [
        "scenario",
        "reference",
        "declared_pairs",
        "finite_pairs",
        "mean_T_shift_K",
        "mean_absolute_T_error_change_K",
        "lower_absolute_T_error",
        "higher_absolute_T_error",
        "tied_absolute_T_error",
    ]
    sections = [
        dict(
            key="point-statistics",
            point_filtered=True,
            **project(
                [
                    "point_index",
                    "scenario",
                    "source_temperature_K",
                    "source_velocity_sigma_m_s",
                    "center",
                    "standard_deviation",
                    "declared_fits",
                    "finite_count",
                    "bias",
                    "sample_sd",
                    "rmse",
                    "status_counts",
                ],
                point_rows,
            ),
        )
    ]
    for kind in ("precision", "center"):
        rows = [c for c in summary["comparisons"] if c["comparison_kind"] == kind]
        if len(rows) != (3 if kind == "precision" else 4):
            raise ValueError("saved comparison kinds incomplete")
        sections.append(dict(key=kind, point_filtered=False, **project(comparison_columns, rows)))
    sections.append(
        dict(
            key="interaction",
            point_filtered=True,
            **project(
                [
                    "point_index",
                    "center",
                    "declared_pairs",
                    "finite_pairs",
                    "mean_strong_center_T_shift_K",
                    "mean_weak_center_T_shift_K",
                    "mean_interaction_T_K",
                ],
                summary["interaction_groups"],
            ),
        )
    )
    return dict(
        table=main,
        sections=sections,
        source_points=[
            dict(
                point_index=p["point_index"],
                temperature_K=p["parameters_velocity_SI"][0],
                velocity_sigma_m_s=p["parameters_velocity_SI"][2],
            )
            for p in summary["points"]
        ],
        cohort=dict(
            observations_reused=48, new_fit_slots=48, prior_fits_reused=288, displayed_fits=336
        ),
    )


class ResearchOverview(legacy.ResearchOverview):
    """Reuse the old five-report loader and artifact boundary, not its mutable globals."""

    def __init__(self, config_path: str | Path, *, workspace: Path):
        legacy.no_links(workspace.absolute())
        self.workspace = workspace.resolve()
        self.path = legacy.local_file(Path(config_path).absolute(), self.workspace)
        self.config_bytes = self.path.read_bytes()
        self.expanded_config = ExtendedConfig.model_validate(yaml.safe_load(self.config_bytes))
        old_path = legacy.local_file(
            self.path.parent / self.expanded_config.legacy_config, self.workspace
        )
        if legacy.byte_hash(old_path.read_bytes()) != self.expanded_config.legacy_config_sha256:
            raise ValueError("legacy registration hash changed")
        self.legacy = SealedLegacyReader(old_path, workspace=self.workspace)
        if (
            len(self.legacy.config.reports) != 5
            or {r.family for r in self.legacy.config.reports} != set(legacy.SPECS)
            or self.expanded_config.factorial.key in {r.key for r in self.legacy.config.reports}
        ):
            raise ValueError("exact five old families and one distinct new key required")
        self.config = self.legacy.config
        self.lock = RLock()
        self.snapshot_id = None
        self.bodies = {}
        self.refresh()

    def load_factorial(self) -> tuple[dict[str, Any], dict[str, Any], dict[str, bytes]]:
        registration = self.expanded_config.factorial
        raw = self.path.parent / registration.directory
        legacy.no_links(raw.absolute())
        root = raw.resolve()
        if not root.is_relative_to(self.workspace / "reports") or not root.is_dir():
            raise ValueError("factorial directory must be within workspace/reports")
        spec = FACTORIAL_SPEC
        files = {p.name: legacy.local_file(p, self.workspace).read_bytes() for p in root.iterdir()}
        if set(files) != legacy.expected_names(spec) | {spec["manifest"]}:
            raise ValueError("factorial inventory/schema mismatch")
        manifest = json.loads(files[spec["manifest"]])
        if legacy.byte_hash(files[spec["manifest"]]) != registration.manifest_sha256:
            raise ValueError("factorial manifest hash changed")
        seal = legacy.byte_hash(
            legacy.canonical({k: v for k, v in manifest.items() if k != "content_sha256"})
        )
        if manifest["content_sha256"] != seal or manifest["directory"] != str(root):
            raise ValueError("factorial seal/directory mismatch")
        if manifest["array_decodes"] != 0 or manifest["scientific_calls"] != 0:
            raise ValueError("not a saved-scalar factorial report")
        if manifest["output_hashes"] != {
            n: legacy.byte_hash(b) for n, b in files.items() if n != spec["manifest"]
        }:
            raise ValueError("factorial report bytes changed")
        summary = json.loads(files[spec["summary"]])
        if (
            summary["study_id"] != spec["study"]
            or summary["confidence_interval_computed"] is not False
            or summary["model_probability_computed"] is not False
        ):
            raise ValueError("factorial identity/interpretation mismatch")
        return manifest, summary, files

    def refresh(self) -> dict[str, Any]:
        with self.lock:
            self.snapshot_id, self.bodies = None, {}
            try:
                return self.refresh_expanded()
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise ValueError("source/report verification failed; snapshot invalidated") from exc

    def refresh_expanded(self) -> dict[str, Any]:
        if legacy.local_file(self.path, self.workspace).read_bytes() != self.config_bytes:
            raise ValueError("registration changed; restart explicitly")
        if self.legacy.path.read_bytes() != self.legacy.config_bytes:
            raise ValueError("legacy registration changed; restart explicitly")
        loaded = [(r, *self.legacy._load(r)) for r in self.legacy.config.reports]
        manifest, summary, files = self.load_factorial()
        projected = factorial_tables(summary)
        sources: dict[Path, str] = {}
        manifests = [m for _, m, _, _ in loaded]
        checked_components: set[Path] = set()
        resolved_paths: dict[Path, Path] = {}
        for item in [*manifests, manifest]:
            for record in item["source_bindings"]:
                raw = Path(record["path"])
                if raw not in resolved_paths:
                    resolved_paths[raw] = source_file(raw, self.workspace, checked_components)
                path = resolved_paths[raw]
                expected = record["sha256"]
                if (
                    not re.fullmatch(legacy.HASH, expected)
                    or path in sources
                    and sources[path] != expected
                ):
                    raise ValueError("conflicting/invalid source bindings")
                sources[path] = expected
        for path, expected in sources.items():
            with path.open("rb") as stream:
                actual = "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()
            if actual != expected:
                raise ValueError("sealed source changed")
        legacy_identity = legacy.byte_hash(
            legacy.canonical(
                dict(
                    config_sha256=legacy.byte_hash(self.legacy.config_bytes),
                    manifests={r.key: r.manifest_sha256 for r in self.legacy.config.reports},
                )
            )
        ).removeprefix("sha256:")
        identity = legacy.byte_hash(
            legacy.canonical(
                dict(
                    config_sha256=legacy.byte_hash(self.config_bytes),
                    legacy_snapshot=legacy_identity,
                    factorial_manifest=self.expanded_config.factorial.manifest_sha256,
                )
            )
        ).removeprefix("sha256:")
        reports = []
        for old_registration, old_manifest, old_summary, old_files in loaded:
            spec = legacy.SPECS[old_registration.family]
            reports.append(
                dict(
                    key=old_registration.key,
                    family=old_registration.family,
                    step=spec["step"],
                    study_id=spec["study"],
                    study_status=old_summary["status"],
                    creation_status=old_manifest["status"],
                    manifest_sha256=old_registration.manifest_sha256,
                    source_bindings=len(old_manifest["source_bindings"]),
                    file_count=len(old_files),
                    historical_new_fits=spec["new_fits"],
                    historical_counters=old_summary.get(
                        "new_counters", old_summary.get("counters")
                    ),
                    historical_budget=old_summary.get("new_budget", old_summary.get("budget")),
                    table=legacy.saved_table(old_registration.family, old_summary),
                    figures=[dict(name=n) for n in spec["figures"]],
                    documents={},
                    downloads=[
                        dict(name=n, sha256=legacy.byte_hash(old_files[n]), bytes=len(old_files[n]))
                        for n in sorted(old_files)
                    ],
                )
            )
        registration = self.expanded_config.factorial
        reports.append(
            dict(
                key=registration.key,
                family="factorial",
                step=144,
                study_id=FACTORIAL_SPEC["study"],
                study_status=summary["status"],
                creation_status=manifest["status"],
                manifest_sha256=registration.manifest_sha256,
                source_bindings=len(manifest["source_bindings"]),
                file_count=len(files),
                historical_new_fits=summary["new_fit_slots"],
                historical_counters=summary["new_counters"],
                historical_budget=summary["new_budget"],
                **projected,
                figures=[dict(name=n) for n in FACTORIAL_SPEC["figures"]],
                documents={},
                downloads=[
                    dict(name=n, sha256=legacy.byte_hash(files[n]), bytes=len(files[n]))
                    for n in sorted(files)
                ],
            )
        )
        for report in reports:
            prefix = f"/saved-research/{identity}/{report['key']}/"
            for figure in report["figures"]:
                figure.update(
                    png=prefix + figure["name"] + ".png", svg=prefix + figure["name"] + ".svg"
                )
            report["documents"] = {lang: prefix + f"results.{lang}.md" for lang in ("zh", "en")}
            for download in report["downloads"]:
                download["url"] = prefix + download["name"]
        result = dict(
            schema_version="1.0.0",
            overview_id=self.expanded_config.overview_id,
            snapshot_id=identity,
            verified_at=datetime.now(UTC).isoformat(),
            unique_source_files=len(sources),
            config_sha256=legacy.byte_hash(self.config_bytes),
            legacy_config_sha256=self.expanded_config.legacy_config_sha256,
            reports=reports,
            scientific_calls=0,
            array_decodes=0,
            report_regenerations=0,
            checked_source_components=len(checked_components),
            delivery_policy="verified_original_byte_snapshot; manual_catalog_refresh_only",
        )
        bodies = {(r.key, n): b for r, _, _, old_files in loaded for n, b in old_files.items()}
        bodies.update({(registration.key, n): b for n, b in files.items()})
        self.bodies, self.snapshot_id = bodies, identity
        return result


def create_server(app: ResearchOverview, port: int = 0) -> ThreadingHTTPServer:
    """New per-server handler; preserve the old server/asset implementations."""

    class Handler(BaseHTTPRequestHandler):
        def send_body(self, status: int, body: bytes, kind: str, *, filename: str = "") -> None:
            self.send_response(status)
            for name, value in {
                "Content-Type": kind,
                "Content-Length": str(len(body)),
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'none'; script-src 'self'; "
                "style-src 'self'; "
                "img-src 'self'; connect-src 'self'; "
                "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*; "
                "base-uri 'none'; "
                "form-action 'none'",
            }.items():
                self.send_header(name, value)
            if filename:
                self.send_header("X-ArSpec-Content-SHA256", legacy.byte_hash(body))
                if not filename.endswith((".png", ".svg")):
                    self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            origin = f"http://127.0.0.1:{cast(ThreadingHTTPServer, self.server).server_port}"
            if (
                self.headers.get("Host") != origin.removeprefix("http://")
                or self.headers.get("Origin", origin) != origin
                or self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin")
            ):
                self.send_body(403, b'{"error":"loopback same-origin only"}', "application/json")
                return
            try:
                parsed = urlsplit(self.path)
                if parsed.query or parsed.fragment or "%" in parsed.path:
                    raise KeyError("unsupported URL")
                route = parsed.path
                if route in ("/", "/index.zh.html", "/index.en.html"):
                    language = "en" if route == "/index.en.html" else "zh"
                    self.send_body(200, assets.html(language).encode(), "text/html; charset=utf-8")
                elif route in ("/app.js", "/app.css"):
                    body, kind = (
                        (assets.JS, "text/javascript")
                        if route.endswith("js")
                        else (assets.CSS, "text/css")
                    )
                    self.send_body(200, body.encode(), kind + "; charset=utf-8")
                elif route == "/api/catalog":
                    self.send_body(200, legacy.canonical(app.refresh()), "application/json")
                elif route.startswith("/saved-research/"):
                    parts = route.split("/")
                    if len(parts) != 5:
                        raise KeyError("unsupported artifact URL")
                    _, _, snapshot, key, name = parts
                    artifact_body = app.artifact(snapshot, key, name)
                    self.send_body(
                        200,
                        artifact_body,
                        mimetypes.guess_type(name)[0] or "application/octet-stream",
                        filename=name,
                    )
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

        do_PUT = do_DELETE = do_PATCH = do_POST

        def log_message(self, fmt: str, *args: Any) -> None:
            print(
                f"factorial-http {self.command} {self.path} {args[1] if len(args) > 1 else ''}",
                flush=True,
            )

    class OwnedServer(ThreadingHTTPServer):
        allow_reuse_address = False
        allow_reuse_port = False
        server_bind = exclusive_bind

    return OwnedServer(("127.0.0.1", port), Handler)
