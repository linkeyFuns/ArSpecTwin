"""Source-bound, read-only M1 navigation and saved diagnostics."""

from __future__ import annotations

import hmac
import html
import json
import mimetypes
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal, cast
from urllib.parse import urlsplit

import yaml
from pydantic import Field, model_validator

from arspectwin.datasets.m1_learning import TARGET_NAMES, TARGET_UNITS
from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import (
    TRAINING_METHOD,
    canonical,
    digest,
    merge_sources,
    pin,
    read_json,
)
from arspectwin.platform.m1_http import discard_request_body, read_request_body
from arspectwin.platform.m1_portal_assets import CSS, HTML, JS
from arspectwin.platform.m1_sockets import exclusive_bind
from arspectwin.schemas import StrictModel

DIAGNOSTIC_METHOD = "exact_saved_learning_physical_observation_parameter_diagnostics"
ARTIFACTS = (
    "matched-target-errors.png",
    "paired-parameters.csv",
    "observation-matches.csv",
    "learning-coverage.csv",
    "joint-diagnostics.zh.md",
    "joint-diagnostics.en.md",
)


class PlatformConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    platform_id: str = Field(min_length=1)
    simulation_config: Path
    prediction_config: Path
    training_directory: Path
    diagnostics_directory: Path
    hub_port: int = Field(ge=0, le=65535)
    simulation_port: int = Field(ge=0, le=65535)
    prediction_port: int = Field(ge=0, le=65535)
    expected_observation_count: int = Field(ge=1)
    expected_model_count: int = Field(ge=1)

    @model_validator(mode="after")
    def distinct_ports(self) -> PlatformConfig:
        ports = [p for p in (self.hub_port, self.simulation_port, self.prediction_port) if p]
        if len(set(ports)) != len(ports):
            raise ValueError("nonzero service ports must be distinct")
        return self


def inventory(root: Path, payload: dict[str, Any]) -> list[dict[str, str]]:
    records = []
    for name, expected in payload["output_hashes"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise ValueError("inventory artifact outside its saved directory")
        record = pin(path)
        if record["sha256"] != expected:
            raise ValueError(f"inventory hash mismatch: {name}")
        records.append(record)
    return records


class PlatformRegistry:
    """Admit saved inventories by hashes, without opening NPZ or recomputing scores."""

    def __init__(self, config_path: str | Path):
        self.path = Path(config_path).resolve()
        cfg = PlatformConfig.model_validate(yaml.safe_load(self.path.read_text("utf-8")))
        cfg = cfg.model_copy(
            update={
                key: (self.path.parent / getattr(cfg, key)).resolve()
                for key in (
                    "simulation_config",
                    "prediction_config",
                    "training_directory",
                    "diagnostics_directory",
                )
            }
        )
        self.config = cfg
        t, d = cfg.training_directory, cfg.diagnostics_directory
        tm, ts = t / "feature-comparison.manifest.json", t / "feature-comparison.state.json"
        dm, ds = d / "joint-diagnostics.manifest.json", d / "joint-diagnostics.state.json"
        self.training, self.diagnostics = read_json(tm), read_json(dm)
        state = read_json(ts)
        content = {k: v for k, v in state.items() if k != "content_sha256"}
        if (
            state.get("status") != "completed"
            or state.get("method") != TRAINING_METHOD
            or state.get("directory") != str(t)
            or state.get("manifest_sha256") != pin(tm)["sha256"]
            or state.get("content_sha256") != digest(content)
            or self.training.get("method") != TRAINING_METHOD
        ):
            raise ValueError("training completion/state hash contract mismatch")
        if (
            read_json(ds).get("status") != "completed"
            or self.diagnostics.get("status") != "completed"
            or self.diagnostics.get("method") != DIAGNOSTIC_METHOD
        ):
            raise ValueError("diagnostic completion/method contract mismatch")
        cohort = self.training["cohort"]
        if (
            tuple(cohort["target_names"]) != TARGET_NAMES
            or tuple(cohort["target_units"]) != TARGET_UNITS
            or cohort["sample_count"] != cfg.expected_observation_count
            or len(self.training["arm_ids"]) != cfg.expected_model_count
            or len(set(self.training["arm_ids"])) != cfg.expected_model_count
        ):
            raise ValueError("learning target/observation/model contract mismatch")
        sources: list[dict[str, Any]] = [
            pin(p)
            for p in (self.path, cfg.simulation_config, cfg.prediction_config, tm, ts, dm, ds)
        ]
        for root, payload in ((t, self.training), (d, self.diagnostics)):
            sources.extend(payload["source_bindings"])
            sources.extend(inventory(root, payload))
        self.models = []
        for arm in self.training["arm_ids"]:
            selected = self.training["selected_models"].get(arm)
            if selected is None:
                self.models.append(
                    dict(
                        model_id=arm,
                        status="unavailable",
                        alpha=None,
                        feature_count=None,
                        sha256=None,
                    )
                )
                continue
            path = (t / selected["path"]).resolve()
            if (
                not path.is_relative_to(t)
                or self.training["output_hashes"].get(selected["path"]) != selected["sha256"]
            ):
                raise ValueError("selected model artifact/hash contract mismatch")
            self.models.append(
                dict(
                    model_id=arm,
                    status="frozen",
                    alpha=selected["alpha"],
                    feature_count=selected["feature_count"],
                    sha256=selected["sha256"],
                )
            )
        if any(name not in self.diagnostics["output_hashes"] for name in ARTIFACTS):
            raise ValueError("missing registered diagnostic artifact")
        self.sources = merge_sources(sources)
        self.check()
        self.manifest_hashes = dict(training=pin(tm)["sha256"], diagnostics=pin(dm)["sha256"])

    def check(self) -> None:
        check_sources(self.sources)

    def metadata(self) -> dict[str, Any]:
        self.check()
        cohort = self.training["cohort"]
        return dict(
            platform_id=self.config.platform_id,
            schema_version=self.config.schema_version,
            scientific_execution_requested=False,
            source_binding_count=len(self.sources),
            learning=dict(
                model_family="stage107_grouped_feature_ridge",
                run_id=self.training["run_id"],
                directory=str(self.config.training_directory),
                manifest_sha256=self.manifest_hashes["training"],
                observation_count=cohort["sample_count"],
                eligible_observation_count=cohort["eligible_row_count"],
                physical_group_count=cohort["physical_group_count"],
                models=self.models,
                target_names=cohort["target_names"],
                target_units=cohort["target_units"],
            ),
            simulation=dict(
                config=str(self.config.simulation_config),
                config_sha256=pin(self.config.simulation_config)["sha256"],
                prediction_model_family="legacy_job_models_not_stage107",
            ),
            diagnostics=dict(
                directory=str(self.config.diagnostics_directory),
                manifest_sha256=self.manifest_hashes["diagnostics"],
                comparison_split="matched_validation_subset",
                summary=self.diagnostics["summary"],
                saved_metrics=self.diagnostics["metrics"],
                artifacts=list(ARTIFACTS),
            ),
        )

    def artifact(self, name: str) -> Path:
        if name not in ARTIFACTS:
            raise ValueError("unregistered diagnostic artifact")
        self.check()
        return self.config.diagnostics_directory / name


def render_diagnostics(registry: PlatformRegistry, lang: str) -> str:
    """Format already-saved scores only. No error arithmetic or scientific replay."""
    zh = lang == "zh"
    meta = registry.metadata()["diagnostics"]
    title = "同观测联合诊断（保存结果）" if zh else "Same-observation diagnostics (saved results)"
    note = (
        "匹配的 validation 子集，不是盲测，也不是相同先验下的算法排名。"
        "固定形状臂的两个形状参数不是估计值，六参数总分不评分。激发温度不是电子温度。"
        if zh
        else "A matched validation subset, not a blind test or an equal-prior algorithm ranking. "
        "Fixed shape parameters are assumptions, not estimates; no six-target score is assigned "
        "to that arm. Excitation temperature is not electron temperature."
    )
    labels = (
        ("方法", "前四目标平均 NRMSE", "六目标平均 NRMSE")
        if zh
        else ("Method", "First-four mean NRMSE", "Six-target mean NRMSE")
    )
    rows = []
    for name, values in meta["saved_metrics"].items():
        scores = [values["headline_four_target_score"], values["six_target_score"]]
        cells = [("不评分" if zh else "not scored") if v is None else f"{v:.6f}" for v in scores]
        rows.append(
            "<tr><td>"
            + html.escape(name)
            + "</td>"
            + "".join(f"<td>{c}</td>" for c in cells)
            + "</tr>"
        )
    summary = meta["summary"]
    counts = (
        f"{summary['complete_common_observation_count']} {'条观测' if zh else 'observations'} · "
        f"{summary['complete_common_group_count']} {'个工况' if zh else 'groups'} · "
        f"{summary['physical_fit_count']} {'次拟合' if zh else 'fits'} · "
        f"{summary['paired_parameter_record_count']} {'条参数对照' if zh else 'parameter records'}"
    )
    downloads = " ".join(
        f'<a href="/diagnostics/{name}" download>{name}</a>'
        for name in ARTIFACTS
        if not name.endswith(".png")
    )
    return f'<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><link rel="stylesheet" href="/app.css"><main><a href="/index.{lang}.html">← ArSpecTwin</a><h1>{title}</h1><p class="notice">{note}</p><p>{counts}</p><p>Fit status: {html.escape(json.dumps(summary["physical_fit_status_counts"]))}</p><section><h2>{"保存的误差图" if zh else "Saved error map"}</h2><img class="diagnostic" src="/diagnostics/matched-target-errors.png" alt="Saved normalized target errors"></section><section><h2>{"保存的指标（越低越好）" if zh else "Saved scores (lower is better)"}</h2><div class="scroll"><table><thead><tr>{"".join(f"<th>{label}</th>" for label in labels)}</tr></thead><tbody>{"".join(rows)}</tbody></table></div></section><section><h2>{"明细下载" if zh else "Downloads"}</h2><p class="downloads">{downloads}</p><p class="small">Manifest: {html.escape(meta["manifest_sha256"])}</p></section></main></html>'  # noqa: E501


class HubServer(ThreadingHTTPServer):
    daemon_threads = True
    server_bind = exclusive_bind
    runtime_metadata: Callable[[], dict[str, Any]] = staticmethod(
        lambda: dict(status="not_started")
    )


def create_hub_server(
    registry: PlatformRegistry,
    *,
    port: int | None = None,
    stop_callback: Callable[[], Any],
    stop_token: str,
) -> HubServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def reply(self, status: int, data: bytes, content_type: str) -> None:
            if status >= 400:
                discard_request_body(self)
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self'; "
                "frame-ancestors 'self' http://localhost:* http://127.0.0.1:*; "
                "base-uri 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

        def allowed(self, mutation: bool = False) -> bool:
            host = f"127.0.0.1:{cast(HubServer, self.server).server_port}"
            origin = "http://" + host
            allowed = (
                self.headers.get("Host") == host
                and self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin")
                and self.headers.get("Origin", origin) == origin
            )
            if mutation:
                allowed = (
                    allowed
                    and self.headers.get("Origin") == origin
                    and hmac.compare_digest(self.headers.get("X-ArSpec-Stop", ""), stop_token)
                )
            if not allowed:
                self.reply(
                    403,
                    canonical(dict(error="local origin/capability required")),
                    "application/json",
                )
            return allowed

        def do_GET(self) -> None:
            if not self.allowed():
                return
            path = urlsplit(self.path).path
            try:
                if path == "/api/meta":
                    data = dict(
                        registry=registry.metadata(),
                        runtime=cast(HubServer, self.server).runtime_metadata(),
                        stop_token=stop_token,
                    )
                    self.reply(200, canonical(data), "application/json")
                elif path in ("/", "/index.html", "/index.zh.html", "/index.en.html"):
                    registry.check()
                    self.reply(200, HTML.encode(), "text/html; charset=utf-8")
                elif path in ("/app.css", "/app.js"):
                    registry.check()
                    self.reply(
                        200,
                        (CSS if path.endswith("css") else JS).encode(),
                        "text/css; charset=utf-8"
                        if path.endswith("css")
                        else "text/javascript; charset=utf-8",
                    )
                elif path in ("/diagnostics/index.zh.html", "/diagnostics/index.en.html"):
                    self.reply(
                        200,
                        render_diagnostics(
                            registry, "zh" if path.endswith("zh.html") else "en"
                        ).encode(),
                        "text/html; charset=utf-8",
                    )
                elif path.startswith("/diagnostics/"):
                    artifact = registry.artifact(path.removeprefix("/diagnostics/"))
                    self.reply(
                        200,
                        artifact.read_bytes(),
                        mimetypes.guess_type(artifact.name)[0] or "application/octet-stream",
                    )
                else:
                    self.reply(
                        404, canonical(dict(error="unknown navigation route")), "application/json"
                    )
            except (ValueError, OSError, KeyError) as error:
                self.reply(
                    409,
                    canonical(dict(status="failed_source_or_artifact", error=str(error))),
                    "application/json",
                )

        def do_POST(self) -> None:
            if not self.allowed(mutation=True):
                return
            if self.path != "/api/session/stop":
                self.reply(
                    404, canonical(dict(error="unknown owned-session route")), "application/json"
                )
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if self.headers.get("Content-Type") != "application/json" or not 0 < length <= 256:
                    raise ValueError("stop body must be bounded JSON")
                if json.loads(read_request_body(self, length)) != {}:
                    raise ValueError("stop body must be an empty object")
                stop_callback()
                self.reply(200, canonical(dict(status="stop_requested")), "application/json")
            except (ValueError, OSError) as error:
                self.reply(
                    409,
                    canonical(dict(status="stop_rejected", error=str(error))),
                    "application/json",
                )

    return HubServer(("127.0.0.1", registry.config.hub_port if port is None else port), Handler)
