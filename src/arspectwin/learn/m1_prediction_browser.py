"""Loopback-only latest frozen-model browser; independent durable prediction receipts."""

from __future__ import annotations

from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import numpy as np
import yaml
from pydantic import Field

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn import m1_prediction_browser_assets as assets
from arspectwin.learn.m1_frozen_predictor import (
    FrozenFeaturePredictors,
    canonical,
    merge_sources,
    pin,
    read_json,
)
from arspectwin.schemas import StrictModel


class BrowserConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    training_directory: Path
    expected_observation_count: int = Field(gt=0)
    expected_model_count: int = Field(gt=0)
    port: int = Field(default=8768, ge=0, le=65535)


class PredictRequest(StrictModel):
    row_index: int = Field(ge=0, strict=True)
    model_id: str = Field(min_length=1, max_length=120)


def nullable(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return nullable(value.tolist())
    if isinstance(value, list):
        return [nullable(v) for v in value]
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


class PredictionBrowser:
    def __init__(self, config_path: str | Path) -> None:
        path = Path(config_path).resolve()
        self.config = BrowserConfig.model_validate(yaml.safe_load(path.read_text("utf-8")))
        self.predictors = FrozenFeaturePredictors(path.parent / self.config.training_directory)
        if (
            len(self.predictors.rows) != self.config.expected_observation_count
            or len(self.predictors.arm_ids) != self.config.expected_model_count
        ):
            raise ValueError("declared browser inventory mismatch")
        self.sources = [
            *self.predictors.sources,
            pin(path),
            pin(Path(__file__)),
            pin(Path(assets.__file__)),
        ]
        self.native: list[tuple[Path, dict[str, Any]]] = []
        self.cache: dict[tuple[int, str], dict[str, Any]] = {}
        plan = read_json(self.predictors.intake_root / "intake.plan.json")
        roots = [Path(p) for p in plan["existing_common_directories"]] + [
            Path(e["directory"]) for e in plan["new_common_exports"]
        ]
        for common_root in roots:
            common = read_json(common_root / "common-bands.manifest.json")
            native_root = Path(common["config"]["source_plan_directory"]) / "dataset"
            native = read_json(native_root / "instrument-dataset.manifest.json")
            if native["source_context_id"] != self.predictors.cohort["source_context_id"]:
                raise ValueError("native source context mismatch")
            self.native.append((native_root, native))
            paths = [
                common_root / "common-bands.manifest.json",
                native_root / "instrument-dataset.manifest.json",
            ]
            paths += [native_root / d["array_file"] for d in native["domains"]]
            # Native dependencies must already be admitted by the frozen training lineage.
            bound = {s["path"]: s["sha256"] for s in self.predictors.sources}
            for source in paths:
                record = pin(source)
                if bound.get(record["path"]) != record["sha256"]:
                    raise ValueError("native browser dependency outside frozen lineage")
                self.sources.append(record)
        project = Path(__file__).resolve().parents[3]
        self.sources += [pin(project / "workflows/serve_frozen_predictions.py")]
        self.sources = merge_sources(self.sources)
        check_sources(self.sources)
        self.output: Path | None = None

    def check(self) -> None:
        check_sources(self.sources)

    def reserve(self, directory: str | Path) -> Path:
        root = Path(directory).resolve()
        project = Path(__file__).resolve().parents[3]
        protected = [
            self.predictors.root,
            self.predictors.intake_root,
            *(p for p, _ in self.native),
            *(project / name for name in ("src", "tests", "configs", "workflows", "data", "docs")),
        ]
        if self.output is not None:
            raise ValueError("browser session already reserved")
        if any(root.is_relative_to(p) or p.is_relative_to(root) for p in protected):
            raise ValueError("browser output overlaps immutable inputs or project source")
        self.check()
        root.mkdir(parents=True, exist_ok=False)
        self.output = root
        (root / "requests").mkdir()
        unique = {record["path"]: record for record in self.sources}
        (root / "browser.inputs.json").write_bytes(
            canonical(
                dict(
                    method="latest_frozen_feature_prediction_browser",
                    source_bindings=list(unique.values()),
                    observation_count=len(self.predictors.rows),
                    model_count=len(self.predictors.arm_ids),
                    label_reads_permitted=False,
                    host="127.0.0.1",
                    new_model_training_count=0,
                    feature_contracts=self.predictors.contracts,
                )
            )
            + b"\n"
        )
        for name, value in (
            ("index.html", assets.HTML),
            ("app.js", assets.JS),
            ("app.css", assets.CSS),
        ):
            (root / name).write_text(value, encoding="utf-8")
        return root

    def catalog(self) -> dict[str, Any]:
        self.check()
        p = self.predictors
        return dict(
            observations=p.rows,
            partitions=["train", "validation", "test"],
            profiles=list(p.cohort["nominal_profiles"]),
            models=[
                dict(model_id=arm, available=m is not None, alpha=m.model.alpha if m else None)
                for arm, m in p.models.items()
            ],
            labels_used=False,
            target_names=p.cohort["target_names"],
            target_units=p.cohort["target_units"],
        )

    def spectrum(self, index: int) -> dict[str, Any]:
        row = self.predictors.row(index)
        si, profile = row["source_dataset_index"], row["profile_id"]
        root, payload = self.native[si]
        original = payload["sample_records"][row["source_sample_index"]]
        if any(
            original[k] != row[k]
            for k in (
                "profile_id",
                "source_physical_group",
                "realization_id",
                "domain_row_index",
                "exposure_s",
            )
        ):
            raise ValueError("native spectrum source row identity mismatch")
        domain = next(d for d in payload["domains"] if d["profile_id"] == profile)
        key = si, profile
        if key not in self.cache:
            with np.load(root / domain["array_file"], allow_pickle=False) as raw:
                self.cache[key] = {
                    k: raw[k].copy()
                    for k in (
                        "pixel_centers_m",
                        "spectra_counts",
                        "sigma_counts",
                        "feature_mask",
                        "exposure_s",
                        "sample_indices",
                    )
                }
        a = self.cache[key]
        i = row["domain_row_index"]
        if (
            a["sample_indices"][i] != row["source_sample_index"]
            or a["exposure_s"][i] != row["exposure_s"]
        ):
            raise ValueError("native spectrum array index/exposure mismatch")
        return dict(
            pixel_centers_m=nullable(a["pixel_centers_m"]),
            observed_counts=nullable(a["spectra_counts"][i]),
            sigma_counts=nullable(a["sigma_counts"][i]),
            usable_mask=nullable(a["feature_mask"][i]),
            exposure_s=float(a["exposure_s"][i]),
            wavelength_medium=domain["instrument"]["wavelength_medium"],
            count_unit="counts",
            axis_unit="m",
            projection_performed=False,
        )

    def view(self, index: int, model_id: str) -> dict[str, Any]:
        self.check()
        p = self.predictors
        result = dict(
            observation=p.row(index),
            saved_result=p.saved(index, model_id),
            spectrum=self.spectrum(index),
            contract=p.contracts[model_id],
            model_available=p.models[model_id] is not None,
        )
        self.check()
        return result

    def predict(self, request: PredictRequest) -> dict[str, Any]:
        if self.output is None:
            raise ValueError("independent output directory must be reserved")
        receipt_id = uuid4().hex
        receipt: dict[str, Any] = dict(
            receipt_id=receipt_id,
            created_at_utc=datetime.now(UTC).isoformat(),
            request=request.model_dump(),
            status="failed",
            result=None,
            error=None,
            browser_input_sha256=pin(self.output / "browser.inputs.json")["sha256"],
        )
        try:
            self.check()
            receipt["result"] = self.predictors.predict(request.row_index, request.model_id)
            self.check()
            receipt["status"] = "completed"
        except Exception as error:
            receipt["error"] = dict(type=type(error).__name__, message=str(error))
            raise
        finally:
            # Every accepted prediction request gets a separate non-overwriting receipt.
            with (self.output / "requests" / f"{receipt_id}.json").open("xb") as stream:
                stream.write(canonical(receipt) + b"\n")
        return dict(
            receipt["result"], receipt_id=receipt_id, result_kind="single_frozen_prediction"
        )


class PredictionHTTPServer(ThreadingHTTPServer):
    app: PredictionBrowser


class Handler(BaseHTTPRequestHandler):
    server: PredictionHTTPServer

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def allowed_origin(self) -> bool:
        host = f"127.0.0.1:{self.server.server_port}"
        origin = self.headers.get("Origin")
        return self.headers.get("Host") == host and origin in (None, "http://" + host)

    def reply(self, value: Any, status: int = 200, mime: str = "application/json") -> None:
        body = canonical(value) if mime == "application/json" else str(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; frame-ancestors 'self' http://localhost:* http://127.0.0.1:*",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if not self.allowed_origin():
            self.reply(dict(error="loopback host/origin required"), 403)
            return
        try:
            url = urlsplit(self.path)
            app = self.server.app
            if url.path in {"/", "/index.html", "/app.js", "/app.css"}:
                value, mime = {
                    "/": (assets.HTML, "text/html"),
                    "/index.html": (assets.HTML, "text/html"),
                    "/app.js": (assets.JS, "text/javascript"),
                    "/app.css": (assets.CSS, "text/css"),
                }[url.path]
                self.reply(value, mime=mime)
            elif url.path == "/api/catalog":
                self.reply(app.catalog())
            elif url.path == "/api/observation":
                query = parse_qs(url.query, strict_parsing=True)
                if set(query) != {"index", "model"} or any(len(v) != 1 for v in query.values()):
                    raise ValueError("exact observation index/model query required")
                self.reply(app.view(int(query["index"][0]), query["model"][0]))
            else:
                self.reply(dict(error="unknown route"), 404)
        except (ValueError, KeyError, OSError, IndexError) as error:
            self.reply(dict(error=str(error)), 409)

    def do_POST(self) -> None:
        if not self.allowed_origin():
            self.reply(dict(error="loopback host/origin required"), 403)
            return
        if self.path != "/api/predict":
            self.reply(dict(error="unknown route"), 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192 or self.headers.get("Content-Type") != "application/json":
                raise ValueError("bounded JSON prediction request required")
            request = PredictRequest.model_validate_json(self.rfile.read(length))
        except ValueError as error:
            self.reply(dict(error=str(error)), 400)
            return
        try:
            self.reply(self.server.app.predict(request))
        except (ValueError, KeyError, OSError, IndexError) as error:
            self.reply(dict(error=str(error)), 409)


def create_server(app: PredictionBrowser, port: int | None = None) -> PredictionHTTPServer:
    if app.output is None:
        raise ValueError("reserved session output required before serving")
    server = PredictionHTTPServer(("127.0.0.1", app.config.port if port is None else port), Handler)
    server.app = app
    return server
