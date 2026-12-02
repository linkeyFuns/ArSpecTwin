"""Loopback, read-only native-instrument dataset browser; never simulate or train."""

from __future__ import annotations

import hashlib
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from typing import Any, Literal
from urllib.parse import unquote, urlsplit

import numpy as np
import yaml
from pydantic import Field, model_validator

from arspectwin.atomic import file_sha256
from arspectwin.datasets import m1_instrument as data
from arspectwin.schemas import StrictModel
from arspectwin.simulate.m1_simulation_job import _canonical

TEMPLATES = Path(__file__).parent / "templates"
METHOD = "read_only_registered_native_instrument_dataset_browser"
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
)


class RegisteredInstrumentDataset(StrictModel):
    alias: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
    directory: Path


class InstrumentBrowserConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(ge=1024, le=65535)
    workbench_port: int | None = Field(default=None, ge=1024, le=65535)
    datasets: tuple[RegisteredInstrumentDataset, ...] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def unique_aliases(self) -> InstrumentBrowserConfig:
        if len({r.alias for r in self.datasets}) != len(self.datasets):
            raise ValueError("dataset aliases must be unique")
        return self


class BrowserError(ValueError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _nullable(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return _nullable(value.tolist())
    if isinstance(value, list):
        return [_nullable(v) for v in value]
    if isinstance(value, dict):
        return {k: _nullable(v) for k, v in value.items()}
    return None if isinstance(value, float) and not np.isfinite(value) else value


def _safe_file(root: Path, relative: str) -> Path:
    parts = PurePosixPath(relative)
    if (
        not relative
        or parts.is_absolute()
        or ".." in parts.parts
        or "\\" in relative
        or parts.as_posix() != relative
    ):
        raise BrowserError(404, "unknown artifact")
    path = root / relative
    if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file():
        raise BrowserError(404, "unknown artifact")
    return path


class InstrumentDatasetBrowser:
    def __init__(self, config_path: str | Path) -> None:
        self.config_path = Path(config_path).resolve()
        self.config = InstrumentBrowserConfig.model_validate(
            yaml.safe_load(self.config_path.read_bytes())
        )
        self.roots = {
            r.alias: (self.config_path.parent / r.directory).resolve() for r in self.config.datasets
        }
        roots = list(self.roots.values())
        if any(
            left.is_relative_to(right) or right.is_relative_to(left)
            for i, left in enumerate(roots)
            for right in roots[i + 1 :]
        ):
            raise ValueError("registered dataset directories must not overlap")
        self.datasets: dict[str, data.InstrumentDataset] = {}
        self.download_hashes: dict[str, dict[str, str]] = {}
        self.bindings: dict[str, str] = {}
        for path in (
            self.config_path,
            Path(__file__).resolve(),
            *(TEMPLATES / f"m1_dataset_browser.{ext}" for ext in ("html", "css", "js")),
        ):
            self._pin(path, file_sha256(path))
        for alias, root in self.roots.items():
            dataset = data.load_instrument_dataset(root)  # Exact saved projection, no evaluator.
            self.datasets[alias] = dataset
            hashes = dict(dataset.payload["output_hashes"])
            hashes.update({name: file_sha256(root / name) for name in (data.MANIFEST, data.STATE)})
            self.download_hashes[alias] = hashes
            for relative, digest in hashes.items():
                self._pin(_safe_file(root, relative), digest)
            for record in dataset.payload["source_bindings"]:
                self._pin(Path(record["path"]), record["sha256"])
        self.identity = "sha256:" + hashlib.sha256(_canonical(self.bindings)).hexdigest()
        self._check()

    def _pin(self, path: Path, digest: str) -> None:
        key = str(path.resolve())
        if key in self.bindings and self.bindings[key] != digest:
            raise ValueError("conflicting registered source hashes")
        self.bindings[key] = digest

    def _check(self) -> None:
        for name, digest in self.bindings.items():
            try:
                if file_sha256(name) != digest:
                    raise BrowserError(409, "registered file changed: " + Path(name).name)
            except OSError as error:
                raise BrowserError(
                    409, "registered file unavailable: " + Path(name).name
                ) from error

    def _dataset(self, alias: str) -> data.InstrumentDataset:
        if alias not in self.datasets:
            raise BrowserError(404, "unknown registered dataset")
        return self.datasets[alias]

    def metadata(self) -> dict[str, Any]:
        return dict(
            schema_version="1.0.0",
            method=METHOD,
            read_only=True,
            browser_identity=self.identity,
            binding_count=len(self.bindings),
            workbench_base_url=(
                f"http://127.0.0.1:{self.config.workbench_port}"
                if self.config.workbench_port is not None
                else None
            ),
            datasets=[
                dict(alias=alias, dataset_id=d.payload["settings"]["dataset_id"])
                for alias, d in self.datasets.items()
            ],
        )

    def dataset_metadata(self, alias: str) -> dict[str, Any]:
        p = self._dataset(alias).payload
        keys = (
            "dataset_tier",
            "evaluation_ready",
            "source_binding",
            "settings",
            "domains",
            "sample_count",
            "case_count",
            "physical_group_count",
            "eligible_row_count",
            "duplicate_row_count",
            "target_names",
            "target_units",
            "constant_target_names",
            "group_policy",
            "sample_records",
            "jobs",
        )
        return dict(
            alias=alias,
            **{key: p[key] for key in keys},
            downloads=sorted(self.download_hashes[alias]),
        )

    def sample(self, alias: str, profile: str, index: str) -> dict[str, Any]:
        dataset = self._dataset(alias)
        if profile not in dataset.domains or not re.fullmatch(r"0|[1-9][0-9]{0,8}", index):
            raise BrowserError(404, "unknown sample/profile")
        a = dataset.domains[profile]
        matches = np.flatnonzero(a["sample_indices"] == int(index))
        if len(matches) != 1:
            raise BrowserError(404, "sample does not belong to this instrument profile")
        row = int(matches[0])
        record = dataset.payload["sample_records"][int(index)]
        result = dict(
            record=record,
            case=dataset.payload["case_records"][record["case_index"]],
            target_names=dataset.payload["target_names"],
            target_units=dataset.payload["target_units"],
            pixel_centers_m=a["pixel_centers_m"],
            pixel_edges_m=a["pixel_edges_m"],
            bad_pixel_mask=a["bad_pixel_mask"],
        )
        for key in (
            "spectra_counts",
            "cpu_expected_counts",
            "sigma_counts",
            "usable_mask",
            "feature_mask",
            "saturated_mask",
            "targets_SI",
            "exposure_s",
        ):
            result[key] = a[key][row].item() if a[key][row].ndim == 0 else a[key][row]
        return result

    def response(self, route: str) -> tuple[bytes, str, str | None]:
        self._check()  # Also guards cached arrays; no silent stale-data display.
        if route in {"/", "/index.zh.html", "/index.en.html"}:
            language = "en" if route.endswith("en.html") else "zh"
            text = (TEMPLATES / "m1_dataset_browser.html").read_text("utf-8")
            return text.replace("{{LANG}}", language).encode("utf-8"), "text/html", None
        if route in {"/assets/dataset-browser.js", "/assets/dataset-browser.css"}:
            extension = route.rsplit(".", 1)[1]
            mime = "text/javascript" if extension == "js" else "text/css"
            return (TEMPLATES / f"m1_dataset_browser.{extension}").read_bytes(), mime, None
        if route == "/api/meta":
            return _canonical(self.metadata()), "application/json", None
        parts = route.strip("/").split("/")
        if len(parts) == 3 and parts[:2] == ["api", "datasets"]:
            return _canonical(_nullable(self.dataset_metadata(parts[2]))), "application/json", None
        if (
            len(parts) == 7
            and parts[:2] == ["api", "datasets"]
            and parts[3] == "profiles"
            and parts[5] == "samples"
        ):
            return (
                _canonical(_nullable(self.sample(parts[2], parts[4], parts[6]))),
                "application/json",
                None,
            )
        if len(parts) >= 3 and parts[0] == "downloads":
            alias, relative = parts[1], "/".join(parts[2:])
            self._dataset(alias)
            if relative not in self.download_hashes[alias]:
                raise BrowserError(404, "unknown registered artifact")
            path = _safe_file(self.roots[alias], relative)
            body = path.read_bytes()
            if (
                "sha256:" + hashlib.sha256(body).hexdigest()
                != self.download_hashes[alias][relative]
            ):
                raise BrowserError(409, "download changed during read")
            return body, "application/octet-stream", path.name
        raise BrowserError(404, "unknown route")


class InstrumentBrowserHTTPServer(ThreadingHTTPServer):
    app: InstrumentDatasetBrowser
    daemon_threads = True


class _Handler(BaseHTTPRequestHandler):
    server: InstrumentBrowserHTTPServer

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(10.0)

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send(
        self, status: int, body: bytes, mime: str = "application/json", filename: str | None = None
    ) -> None:
        self.send_response(status)
        self.send_header(
            "Content-Type", mime + ("; charset=utf-8" if mime.startswith("text/") else "")
        )
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        if filename is not None:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def _route(self) -> str:
        authority = f"127.0.0.1:{self.server.server_address[1]}"
        origins = self.headers.get_all("Origin")
        if (
            self.headers.get_all("Host") != [authority]
            or self.headers.get("Sec-Fetch-Site", "none") not in {"none", "same-origin"}
            or (origins is not None and origins != [f"http://{authority}"])
        ):
            raise BrowserError(403, "same-origin loopback reads required")
        url = urlsplit(self.path)
        if url.query or url.fragment or url.scheme or url.netloc:
            raise BrowserError(404, "unknown route")
        route = unquote(url.path, errors="strict")
        if "\\" in route or ".." in route.split("/") or "\x00" in route:
            raise BrowserError(404, "unknown route")
        return route

    def do_GET(self) -> None:
        try:
            body, mime, name = self.server.app.response(self._route())
            self._send(200, body, mime, name)
        except (OSError, ValueError, KeyError) as error:
            self._send(getattr(error, "status", 422), _canonical(dict(error=str(error))))

    def do_POST(self) -> None:
        self.close_connection = True
        self._send(405, _canonical(dict(error="read-only browser; write methods disabled")))

    do_PUT = do_POST
    do_PATCH = do_POST
    do_DELETE = do_POST


def create_dataset_browser_server(
    app: InstrumentDatasetBrowser, *, port: int | None = None
) -> InstrumentBrowserHTTPServer:
    server = InstrumentBrowserHTTPServer(
        ("127.0.0.1", app.config.port if port is None else port), _Handler
    )
    server.app = app
    return server


def serve_instrument_dataset_browser(config_path: str | Path) -> None:
    app = InstrumentDatasetBrowser(config_path)
    server = create_dataset_browser_server(app)
    print(
        f"Read-only native dataset browser: http://127.0.0.1:{app.config.port}/index.zh.html",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
