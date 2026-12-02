"""Group-isolated, read-only navigation of an existing analysis queue."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_analysis_browser as saved
from arspectwin.datasets import m1_browser as browser
from arspectwin.identifiability import m1_analysis_queue as queue
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical

BrowserError = browser.BrowserError
TEMPLATES = Path(__file__).parent / "templates"
ASSET_STEM = "m1_dataset_browser.batch"
METHOD = "read_only_group_isolated_analysis_queue_browser"
DOWNLOADS = {
    queue.STATE,
    queue.MANIFEST,
    "analysis-queue.plan.json",
    "coverage.csv",
    "analysis-queue.zh.md",
    "analysis-queue.en.md",
}


class GroupView(StrictModel):
    alias: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")
    analysis_browser_config: Path


class AnalysisQueueBrowserConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(ge=1024, le=65535)
    queue_directory: Path
    group_views: list[GroupView]


class AnalysisQueueBrowser(saved.AnalysisBrowser):
    """Reuse golden viewer pin/check primitives, never its scientific entrypoints."""

    def __init__(self, config_path: str | Path) -> None:
        self.config_path = Path(config_path).resolve()
        self.queue_config = AnalysisQueueBrowserConfig.model_validate(
            yaml.safe_load(self.config_path.read_bytes())
        )
        directory = (self.config_path.parent / self.queue_config.queue_directory).absolute()
        if any(p.is_symlink() for p in (directory, *directory.parents)):
            raise ValueError("symlinked queues are not accepted")
        self.root = directory.resolve()
        self.state = queue.verify_analysis_queue(self.root)
        self.bindings: dict[str, str] = {}
        self.children: dict[str, saved.AnalysisBrowser] = {}
        self.groups: list[dict[str, Any]] = []
        checkout = Path(__file__).resolve().parents[3]
        for path in (
            self.config_path,
            Path(__file__),
            Path(queue.__file__),
            checkout / "workflows/serve_analysis_queue_browser.py",
            checkout / "tests/test_m1_analysis_queue_browser.py",
            checkout / "tests/test_m1_analysis_queue_browser_frontend.cjs",
            *(TEMPLATES / f"{ASSET_STEM}.{ext}" for ext in ("html", "css", "js")),
        ):
            self._pin(path, file_sha256(path))
        manifest = json.loads((self.root / queue.MANIFEST).read_bytes())
        self.download_hashes = {
            queue.STATE: file_sha256(self.root / queue.STATE),
            queue.MANIFEST: file_sha256(self.root / queue.MANIFEST),
            **manifest["output_hashes"],
        }
        for name, digest in self.download_hashes.items():
            self._pin(browser._safe_file(self.root, name), digest)
        for record in manifest["source_bindings"]:
            self._pin(Path(record["path"]), record["sha256"])
        views = {view.alias: view for view in self.queue_config.group_views}
        aliases = [group["alias"] for group in self.state["groups"]]
        if len(views) != len(self.queue_config.group_views) or set(views) - set(aliases):
            raise ValueError("duplicate or unknown group registration")
        if len(set(aliases)) != len(aliases) or any(
            not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", alias) for alias in aliases
        ):
            raise ValueError("invalid queue aliases")
        for group in self.state["groups"]:
            alias = group["alias"]
            item = {
                key: group.get(key)
                for key in (
                    "alias",
                    "mode",
                    "source_physical_group",
                    "source_split",
                    "status",
                    "error",
                    "source_errors",
                )
            }
            item.update(availability="group_not_ready", paths=[], support_steps=[])
            if group["status"] in {"completed", "reused"}:
                if alias not in views:
                    item["availability"] = "analysis_not_registered"
                else:
                    child = saved.AnalysisBrowser(
                        (self.config_path.parent / views[alias].analysis_browser_config).resolve()
                    )
                    meta = child.metadata()
                    expected = Path(group["source_directory"])
                    if group["mode"] != "saved_paths":
                        expected /= "finite_paths"
                    if (
                        child.root != expected.resolve()
                        or meta["source_physical_group"] != group["source_physical_group"]
                        or meta["source_split"] != group["source_split"]
                    ):
                        raise ValueError("queue/analysis group identity mismatch")
                    slots = {
                        (s["profile_id"], s["arm"]): s
                        for s in self.state["slots"]
                        if s["group_alias"] == alias
                    }
                    if set(slots) != set(child.records):
                        raise ValueError("queue/analysis slot identity mismatch")
                    for key, record in child.records.items():
                        slot = slots[key]
                        sensitivity = record["source_sensitivity_record"]
                        if (
                            slot["path_status"] != record["status"]
                            or slot["point_count"] != len(record["points"])
                            or slot["fit_status"] != sensitivity["source_fit_record"]["status"]
                            or slot["sensitivity_status"] != sensitivity["status"]
                        ):
                            raise ValueError("queue/analysis saved status mismatch")
                        if "point_records" in slot and slot["point_records"] != [
                            {k: point.get(k) for k in ("support_step", "status", "error")}
                            for point in record["points"]
                        ]:
                            raise ValueError("queue/analysis point identity mismatch")
                    for name, digest in child.bindings.items():
                        self._pin(Path(name), digest)
                    self.children[alias] = child
                    item.update(
                        availability="ready",
                        paths=meta["paths"],
                        support_steps=meta["support_steps"],
                        browser_identity=meta["browser_identity"],
                        fit_status_counts=meta["upstream_fit_status_counts"],
                        point_status_counts=meta["point_status_counts"],
                    )
            self.groups.append(item)
        self.identity = "sha256:" + hashlib.sha256(_canonical(self.bindings)).hexdigest()
        self._check()

    def metadata(self) -> dict[str, Any]:
        self._check()
        return dict(
            schema_version="1.0.0",
            method=METHOD,
            read_only=True,
            browser_identity=self.identity,
            binding_count=len(self.bindings),
            queue_manifest_sha256=self.download_hashes[queue.MANIFEST],
            queue_id=self.state["queue_id"],
            queue_status=self.state["status"],
            groups=self.groups,
            ready_group_count=len(self.children),
            coverage=self.state["coverage"],
            historical_queue_counts=self.state["counts"],
            budget=self.state["budget"],
            reservation=self.state["reservation"],
            downloads=sorted(set(self.download_hashes) & DOWNLOADS),
            new_forward_evaluation_count=0,
            new_cpu_propagation_count=0,
            new_optimizer_execution_count=0,
            new_noise_draw_count=0,
        )

    def response(self, route: str) -> tuple[bytes, str, str | None]:
        self._check()
        if any(c in route for c in ("?", "#", "\\", "\x00")) or ".." in route.split("/"):
            raise BrowserError(404, "unknown route")
        if route in {"/", "/index.zh.html", "/index.en.html"}:
            lang = "en" if route.endswith("en.html") else "zh"
            html = (TEMPLATES / f"{ASSET_STEM}.html").read_text("utf-8")
            return html.replace("{{LANG}}", lang).encode(), "text/html", None
        if route in {"/assets/batch.js", "/assets/batch.css"}:
            ext = route.rsplit(".", 1)[1]
            return (
                (TEMPLATES / f"{ASSET_STEM}.{ext}").read_bytes(),
                "text/javascript" if ext == "js" else "text/css",
                None,
            )
        if route == "/api/meta":
            return _canonical(self.metadata()), "application/json", None
        if route == "/api/health":
            return (
                _canonical(dict(browser_identity=self.identity, status="sources_unchanged")),
                "application/json",
                None,
            )
        parts = route.strip("/").split("/")
        if len(parts) == 2 and parts[0] == "downloads" and parts[1] in DOWNLOADS:
            name = parts[1]
            if name not in self.download_hashes:
                raise BrowserError(404, "unavailable registered download")
            body = browser._safe_file(self.root, name).read_bytes()
            if "sha256:" + hashlib.sha256(body).hexdigest() != self.download_hashes[name]:
                raise BrowserError(409, "download changed during read")
            return body, "application/octet-stream", name
        if len(parts) >= 3 and parts[0] == "groups":
            alias = parts[1]
            if alias not in {g["alias"] for g in self.groups}:
                raise BrowserError(404, "unknown group")
            if alias not in self.children:
                raise BrowserError(424, "group analysis unavailable; processing status retained")
            subroute = "/" + "/".join(parts[2:])
            body, mime, filename = self.children[alias].response(subroute)
            prefix = f"/groups/{alias}"
            if mime == "text/html":
                body = (
                    body.decode()
                    .replace('="/', f'="{prefix}/')
                    .replace('id="language"', 'id="language" hidden')
                    .encode()
                )
            elif subroute == "/assets/analysis.js":
                script = body.decode()
                for start in ("/api/", "/exports/", "/downloads/", "/index."):
                    for quote in ('"', "`", "'"):
                        script = script.replace(quote + start, quote + prefix + start)
                script += "\n" + _child_bridge(alias)
                body = script.encode()
            elif subroute == "/api/meta":
                meta = json.loads(body)
                meta["observation_workbench_url"] = None
                body = _canonical(meta)
            if filename:
                filename = alias + "-" + filename
            return body, mime, filename
        raise BrowserError(404, "unknown route")


def _child_bridge(alias: str) -> str:
    return f"""
const batchOriginalLinkState = linkState;
const batchOriginalError = error;
error = function(err) {{
  batchOriginalError(err);
  parent.postMessage({{type:'arspectwin-analysis-error',group:{json.dumps(alias)},error:String(err)}},location.origin);
}};
linkState = function() {{
  batchOriginalLinkState();
  parent.postMessage({{type:'arspectwin-analysis-selection',group:{json.dumps(alias)},fragment:location.hash}},location.origin);
}};
new ResizeObserver(() => parent.postMessage({{
  type:'arspectwin-analysis-height',group:{json.dumps(alias)},
  height:Math.ceil(document.querySelector('main').getBoundingClientRect().height)+24
}},location.origin)).observe(document.querySelector('main'));
"""


class _Handler(saved._Handler):
    def _send(
        self, status: int, body: bytes, mime: str = "application/json", filename: str | None = None
    ) -> None:
        self.send_response(status)
        for name, value in (
            ("Content-Type", mime + ("; charset=utf-8" if mime.startswith("text/") else "")),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
            ("Referrer-Policy", "no-referrer"),
        ):
            self.send_header(name, value)
        scoped = self.path.startswith("/groups/")
        csp = browser.CSP.replace(
            "frame-ancestors 'none'",
            "frame-ancestors 'self'" if scoped else "frame-ancestors 'none'",
        )
        self.send_header("Content-Security-Policy", csp + "; frame-src 'self'")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)


def create_analysis_queue_browser_server(
    app: AnalysisQueueBrowser, *, port: int | None = None
) -> saved.AnalysisBrowserHTTPServer:
    server = saved.AnalysisBrowserHTTPServer(
        ("127.0.0.1", app.queue_config.port if port is None else port), _Handler
    )
    server.app = app
    return server


def audit_analysis_queue_browser(app: AnalysisQueueBrowser) -> dict[str, Any]:
    """Byte equality of routing/exports, not a rerun of scientific validation."""
    meta = app.metadata()
    counts: Counter[str] = Counter()
    for alias, original in app.children.items():
        routes: list[tuple[str, str]] = []
        for (profile, arm), record in original.records.items():
            for index in range(len(record["points"])):
                routes.extend(
                    [
                        (f"/api/profiles/{profile}/arms/{arm}/points/{index}", "point_views"),
                        (f"/exports/{profile}/{arm}/points/{index}.csv", "native_csv_exports"),
                    ]
                )
        routes += [("/exports/parameters.csv", "parameter_exports")]
        routes += [
            ("/downloads/" + name, "original_downloads") for name in original.download_hashes
        ]
        for route, kind in routes:
            body = app.response(f"/groups/{alias}" + route)[0]
            if body != original.response(route)[0]:
                raise ValueError("scoped response changed original bytes")
            counts[kind] += 1
            if kind in {"native_csv_exports", "parameter_exports"}:
                counts["native_csv_rows" if kind == "native_csv_exports" else "parameter_rows"] += (
                    body.count(b"\n") - 1
                )
    for name in meta["downloads"]:
        if app.response("/downloads/" + name)[0] != (app.root / name).read_bytes():
            raise ValueError("queue download differs from original")
        counts["queue_downloads"] += 1
    return dict(
        method="read_only_scoped_byte_equality_audit",
        checked_at_utc=datetime.now(UTC).isoformat(),
        metadata=meta,
        checked_counts=dict(counts),
        all_original_bytes_equal=True,
    )
