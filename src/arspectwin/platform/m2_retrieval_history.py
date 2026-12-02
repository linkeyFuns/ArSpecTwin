"""Explicit read-only registration of completed retrievals; no scientific execution."""

from html import escape
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from arspectwin.learn.m1_frozen_predictor import merge_sources, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.platform.m2_parallel_runtime import parallel_check
from arspectwin.platform.m2_retrieval_jobs import ARTIFACTS, verified_retrieval
from arspectwin.schemas import StrictModel

ROOT = Path(__file__).resolve().parents[3]


class HistoryEntry(StrictModel):
    result_id: str = Field(pattern=r"^[a-z][a-z0-9-]{0,63}$")
    label: str = Field(min_length=1, max_length=200)
    directory: Path
    content_sha256: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")


class HistoryConfig(StrictModel):
    schema_version: Literal["1.0.0"]
    entries: tuple[HistoryEntry, ...] = Field(min_length=1)


class SavedRetrievalHistory:
    def __init__(self, config: Path, *, workspace: Path = ROOT):
        no_links(config.absolute())
        self.config = config.resolve()
        spec = HistoryConfig.model_validate(read_json(self.config))
        self.entries = {e.result_id: e for e in spec.entries}
        if len(self.entries) != len(spec.entries):
            raise ValueError("unique registered history IDs required")
        self.paths: dict[str, Path] = {}
        sources = [pin(self.config), pin(Path(__file__))]
        for entry in spec.entries:
            raw = self.config.parent / entry.directory
            no_links(raw.absolute())
            path = raw.resolve()
            if not path.is_relative_to((workspace / "reports").resolve()):
                raise ValueError("history directory must stay in project reports")
            manifest = verified_retrieval(path)
            if manifest["content_sha256"] != entry.content_sha256:
                raise ValueError("registered history identity mismatch")
            self.paths[entry.result_id] = path
            sources += [*manifest["source_bindings"], *(pin(p) for p in path.iterdir())]
        self.sources = merge_sources(sources)
        parallel_check(self.sources)

    def view(self, result_id: str) -> dict[str, Any]:
        if result_id not in self.entries:
            raise ValueError("unknown registered history ID")
        parallel_check(self.sources)
        entry = self.entries[result_id]
        value = verified_retrieval(self.paths[result_id])
        if value["content_sha256"] != entry.content_sha256:
            raise ValueError("registered history identity changed")
        return dict(
            result_id=result_id,
            label=entry.label,
            content_sha256=entry.content_sha256,
            selected=dict(value["selected"]),
            temperature_ranking=[dict(r) for r in value["temperature_ranking"]],
            usable_measurements=value["usable_measurements"],
            unique_usable_pixels=value["unique_usable_pixels"],
            artifacts=list(ARTIFACTS),
            scientific_execution_requested=False,
        )

    def catalog(self) -> dict[str, Any]:
        parallel_check(self.sources)
        return dict(
            entries=[
                dict(result_id=e.result_id, label=e.label, content_sha256=e.content_sha256)
                for e in self.entries.values()
            ],
            scientific_execution_requested=False,
        )

    def artifact(self, result_id: str, name: str) -> Path:
        if name not in ARTIFACTS:
            raise ValueError("non-allowlisted history artifact")
        self.view(result_id)
        path = self.paths[result_id] / name
        no_links(path)
        return path

    def render(self, lang: str, result_id: str | None = None) -> str:
        zh = lang == "zh"
        title = "保存检索历史" if zh else "Saved retrieval history"
        note = (
            "只读打开已登记结果，不重新拟合。同一观测的不同执行版本不代表独立实验。"
            "SSE不是概率；温度排序不证明密度和β唯一恢复。"
            if zh
            else "Read registered results without fitting. Different executions of the same "
            "observation are not independent experiments. SSE is not probability; "
            "temperature ranking does not establish unique density/beta recovery."
        )
        body = f"<h1>{title}</h1><p class=note>{note}</p>"
        rows = self.catalog()["entries"]
        body += (
            "<ul>"
            + "".join(
                f'<li><a href="/history/{r["result_id"]}/index.{lang}.html">'
                f"{escape(r['label'])} ({r['result_id']})</a></li>"
                for r in rows
            )
            + "</ul>"
        )
        if result_id is not None:
            value = self.view(result_id)
            p = value["selected"]
            body += f"<h2>{escape(value['label'])}</h2><dl>"
            for label, key in (
                ("Te / eV", "temperature_eV"),
                ("ne / m⁻³", "density_m3"),
                ("β1s4", "beta_1s4"),
                ("β1s2", "beta_1s2"),
                ("Brightness", "brightness_scale"),
                ("Weighted SSE", "weighted_sse"),
            ):
                body += f"<dt>{label}</dt><dd>{escape(str(p[key]))}</dd>"
            body += f"</dl><p>{escape(str(value['usable_measurements']))} measurements / "
            body += f"{escape(str(value['unique_usable_pixels']))} unique pixels</p>"
            body += "<table><thead><tr><th>Te / eV</th><th>Weighted SSE</th></tr></thead><tbody>"
            for row in value["temperature_ranking"]:
                body += f"<tr><td>{escape(str(row['temperature_eV']))}</td>"
                body += f"<td>{escape(str(row['weighted_sse']))}</td></tr>"
            prefix = f"/history/download/{result_id}/"
            body += '</tbody></table><figure><img style="max-width:100%;height:auto" '
            body += f'src="{prefix}retrieval.png" alt="Observed spectra and residuals"></figure>'
            body += (
                '<div class="downloads">'
                + " ".join(
                    f'<a href="{prefix}{name}" download="{name}">{name}</a>' for name in ARTIFACTS
                )
                + "</div>"
            )
            body += f"<p>Content SHA: {escape(value['content_sha256'])}</p>"
        tail = "" if result_id is None else result_id + "/"
        other = "en" if zh else "zh"
        return (
            f'<!doctype html><html lang="{lang}"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><link rel="stylesheet" href="/retrieval/app.css">'
            '<main><nav><a href="/">Home / 首页</a> · '
            f'<a href="/retrieval/index.{lang}.html">Retrieval / 检索</a> · '
            f'<a href="/history/{tail}index.{other}.html">中文 / English</a></nav>'
            + body
            + "</main></html>"
        )
