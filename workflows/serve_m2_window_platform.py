"""Extend the M2-only server with registered saved windows and their case conditions."""

import argparse
import math
import mimetypes
import signal
from collections import Counter
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from arspectwin.infer.m1_observation_inputs import check_sources
from arspectwin.learn.m1_frozen_predictor import canonical, pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from arspectwin.simulate.m1_planned_exposure_job import safe_output
from workflows import serve_m2_platform
from workflows.build_m2_te2p5_holdout import checked_parent
from workflows.export_m2_described_pixels import PRODUCER as WALL_RETURN_PRODUCER
from workflows.m2_window_holdout_view import MIMES, SavedHoldoutView
from workflows.plot_m2_instrument_window import KERNEL, STYLE

ROOT = Path(__file__).resolve().parents[1]
WINDOW_PRODUCER = ROOT / "workflows/simulate_m2_instrument_window.py"
FILES = tuple(f"spectrum.{lang}.{ext}" for lang in ("zh", "en") for ext in ("png", "pdf", "svg"))


@dataclass(frozen=True)
class CaseConditions:
    name: str
    temperature_eV: float
    electron_density_m3: float
    beta_1s4: float
    beta_1s2: float
    excited_fraction: float
    total_nuclei_density_m3: float


def _bound_outputs(
    manifest_path: Path, manifest: dict[str, Any], bindings: dict[Path, str], *names: str
) -> bool:
    outputs = manifest.get("output_hashes", {})
    return all(
        name in outputs and bindings.get(manifest_path.with_name(name)) == outputs[name]
        for name in names
    )


def saved_case_conditions(window_manifest: dict[str, Any]) -> CaseConditions | None:
    """Read conditions only when the checked lineage identifies one supported case."""
    bindings = {Path(row["path"]): row["sha256"] for row in window_manifest["source_bindings"]}
    producer = window_manifest.get("direct_producer")
    if not isinstance(producer, dict) or producer.get("path") != str(WINDOW_PRODUCER):
        return None
    wall_cases = []
    for path in bindings:
        if path.name != "manifest.json":
            continue
        manifest = read_json(path)
        producer = manifest.get("direct_producer")
        if (
            manifest.get("status") == "completed"
            and isinstance(producer, dict)
            and producer.get("path") == str(WALL_RETURN_PRODUCER)
            and bindings.get(WALL_RETURN_PRODUCER) == producer.get("sha256")
            and _bound_outputs(
                path, manifest, bindings, "request.json", "zero_onset.npz", "clipped_table.npz"
            )
        ):
            wall_cases.append((path, manifest))
    if len(wall_cases) != 1:
        return None
    wall, wall_manifest = wall_cases[0]
    wall_bindings = {Path(row["path"]): row["sha256"] for row in wall_manifest["source_bindings"]}
    kinetic_reports = [
        path
        for path, sha256 in wall_bindings.items()
        if path.name == "neutral-ion.manifest.json" and bindings.get(path) == sha256
    ]
    if len(kinetic_reports) != 1:
        return None
    kinetic = kinetic_reports[0]
    kinetic_manifest = read_json(kinetic)
    if not _bound_outputs(
        kinetic, kinetic_manifest, bindings, "summary.json"
    ) or not _bound_outputs(
        kinetic, kinetic_manifest, wall_bindings, "summary.json", "processes.csv"
    ):
        return None

    request = read_json(wall.with_name("request.json"))
    summary = read_json(kinetic.with_name("summary.json"))
    keys = ("temperature_eV", "electron_density_m3", "beta_1s4", "beta_1s2")
    cases = summary.get("cases", [])
    if (
        summary.get("electron_density_prescribed") is not True
        or len(cases) != 2
        or {case.get("onset_policy") for case in cases} != {"zero_onset", "clipped_table"}
    ):
        return None
    conditions = tuple(cases[0].get(key) for key in keys)
    if conditions != tuple(cases[1].get(key) for key in keys):
        return None
    values = (*conditions, request.get("excited_fraction"), request.get("total_nuclei_density_m3"))
    if not all(type(value) in (int, float) and math.isfinite(value) for value in values):
        return None
    return CaseConditions(wall.parent.name, *values)


class SavedWindow:
    def __init__(self, directory: Path) -> None:
        no_links(directory.absolute())
        self.directory = directory.resolve()
        manifest_path = self.directory / "manifest.json"
        no_links(manifest_path)
        manifest = read_json(manifest_path)
        if manifest.get("status") != "completed" or set(manifest.get("output_hashes", {})) != set(
            FILES
        ):
            raise ValueError("completed figure manifest with six registered outputs required")
        source = Path(manifest["source_manifest"]["path"])
        if (
            source.name != "manifest.json"
            or pin(source)["sha256"] != manifest["source_manifest"]["sha256"]
        ):
            raise ValueError("window source manifest mismatch")
        window_manifest, parent_sources = checked_parent(source.parent, source.name)
        self.source_directory = source.parent.resolve()
        expected_inputs = {
            str(path.resolve())
            for path in (STYLE, KERNEL, ROOT / "workflows/plot_m2_instrument_window.py")
        }
        if set(manifest["render_inputs"]) != expected_inputs:
            raise ValueError("unexpected figure rendering inputs")
        self.sources = [*parent_sources, pin(manifest_path), pin(Path(__file__))]
        for path, expected in manifest["render_inputs"].items():
            row = pin(Path(path))
            if row["sha256"] != expected:
                raise ValueError("figure rendering input changed")
            self.sources.append(row)
        for name in FILES:
            path = self.directory / name
            no_links(path)
            row = pin(path)
            if row["sha256"] != manifest["output_hashes"][name]:
                raise ValueError("figure output changed")
            self.sources.append(row)
        if "instrument.json" not in window_manifest["output_hashes"]:
            raise ValueError("window instrument must be a registered output")
        instrument = read_json(source.parent / "instrument.json")
        self.instrument = instrument
        self.low = instrument["wavelength_min_nm"]
        self.high = instrument["wavelength_max_nm"]
        self.pixels = instrument["pixel_count"]
        self.medium = instrument.get("wavelength_medium")
        self.exposure = instrument.get("exposure_s")
        self.conditions = saved_case_conditions(window_manifest)
        self.check()

    def check(self) -> None:
        check_sources(self.sources)

    def render_conditions(self, zh: bool) -> str:
        heading = "算例与仪器条件" if zh else "Case and instrument conditions"
        medium = {"air": "空气" if zh else "Air", "vacuum": "真空" if zh else "Vacuum"}
        unavailable = "未记录" if zh else "Unavailable"
        rows = [
            ("波长介质" if zh else "Wavelength medium", medium.get(self.medium, unavailable)),
            (
                "曝光时间" if zh else "Exposure",
                unavailable if self.exposure is None else f"{self.exposure:g} s",
            ),
        ]
        case = self.conditions
        if case is None:
            rows.append(
                (
                    "布居算例" if zh else "Population case",
                    "条件未记录或来源不明确" if zh else "Conditions unavailable",
                )
            )
        else:
            rows.extend(
                [
                    ("布居算例" if zh else "Population case", escape(case.name)),
                    ("电子温度" if zh else "Electron temperature", f"{case.temperature_eV:g} eV"),
                    (
                        "外给电子密度" if zh else "Prescribed electron density",
                        f"{case.electron_density_m3:g} m⁻³",
                    ),
                    (
                        "<i>β</i><sub>1s4</sub> / <i>β</i><sub>1s2</sub>",
                        f"{case.beta_1s4:g} / {case.beta_1s2:g}",
                    ),
                    (
                        "总核密度" if zh else "Total nuclei density",
                        f"{case.total_nuclei_density_m3:g} m⁻³",
                    ),
                    (
                        "假想激发态壁面返回比例"
                        if zh
                        else "Hypothetical excited-state wall return",
                        f"{case.excited_fraction * 100:.6g}%",
                    ),
                ]
            )
        entries = "".join(f"<dt>{label}</dt><dd>{value}</dd>" for label, value in rows)
        return f"<details><summary>{heading}</summary><dl>{entries}</dl></details>"

    def render(
        self,
        lang: str,
        prefix: str = "/window",
        navigation: str = "",
        *,
        has_holdouts: bool = False,
    ) -> bytes:
        zh = lang == "zh"
        title = "已保存的仪器窗口光谱" if zh else "Saved instrument-window spectrum"
        note = (
            "这是保存的合成期望计数（含暗计数），浏览不运行模拟。图稿审计限制见项目说明。"
            if zh
            else "Saved synthetic expected counts include dark counts; viewing runs no simulation. "
            "See project notes for figure audit limitations."
        )
        other = "en" if zh else "zh"
        download_label = "下载图稿" if zh else "Download figures"
        links = " · ".join(
            f'<a href="{prefix}/files/{name}" download>{name.rsplit(".", 1)[-1].upper()}</a>'
            for name in FILES
            if f".{lang}." in name
        )
        results = ""
        if has_holdouts:
            label = "留出温度检索" if zh else "Holdout temperature retrieval"
            results = f'<p><a href="{prefix}/holdouts.{lang}.html">{label}</a></p>'
        html = (
            f'<!doctype html><html lang="{lang}"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><link rel="stylesheet" href="/m2/app.css"><main>'
            f'<p><a href="/m2/index.{lang}.html">M2</a> · '
            f'<a href="{prefix}/index.{other}.html">{"English" if zh else "中文"}</a></p>'
            f"<h1>{title}</h1><p>{escape(note)}</p>"
            f"{navigation}"
            f"<p>{self.low:g}–{self.high:g} nm · {self.pixels} pixels</p>"
            f"{self.render_conditions(zh)}"
            f"{results}"
            f'<img src="{prefix}/files/spectrum.{lang}.png" alt="{title}">'
            f"<p>{download_label} · {links}</p></main></html>"
        )
        return html.encode("utf-8")


def window_handler(
    parent: Any,
    window: SavedWindow,
    extra: tuple[SavedWindow, ...] = (),
    holdouts: SavedHoldoutView | None = None,
) -> Any:
    windows = (window, *extra)
    bands = tuple(f"{entry.low:g}–{entry.high:g} nm / {entry.pixels} px" for entry in windows)
    band_counts = Counter(bands)

    class Handler(parent):  # type: ignore[misc]
        def m2_reply(
            self, status: int, body: bytes, mime: str, download: str | None = None
        ) -> None:
            path = urlsplit(self.path).path
            if (
                status == 200
                and mime.startswith("text/html")
                and path in {"/", "/m2/index.zh.html", "/m2/index.en.html"}
            ):
                lang = "en" if path.endswith("en.html") else "zh"
                card = (
                    f'<section><a href="/window/index.{lang}.html">'
                    f"{'Saved windows' if lang == 'en' else '已保存窗口'}</a></section>"
                )
                body = body.replace(b"</main>", card.encode() + b"</main>")
            super().m2_reply(status, body, mime, download)

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if not path.startswith("/window/"):
                super().do_GET()
                return
            if not self.m2_allowed():
                return
            try:
                selected = 0
                parts = path.split("/")
                if len(parts) > 3 and parts[2].isdigit():
                    selected = int(parts[2])
                    path = "/window/" + "/".join(parts[3:])
                if selected >= len(windows):
                    self.m2_reply(404, b"not found", "text/plain")
                    return
                current = windows[selected]
                current.check()
                results = (
                    holdouts if holdouts and current.instrument == holdouts.instrument else None
                )
                prefix = "/window" if selected == 0 else f"/window/{selected}"
                if path in {"/window/index.zh.html", "/window/index.en.html"}:
                    lang = "zh" if path.endswith("zh.html") else "en"
                    nav = ""
                    if extra:
                        label = "已保存窗口" if lang == "zh" else "Saved windows"
                        links = []
                        for i, (entry, band) in enumerate(zip(windows, bands, strict=True)):
                            entry_prefix = "/window" if i == 0 else f"/window/{i}"
                            active = ' aria-current="page"' if i == selected else ""
                            caption = band
                            if band_counts[band] > 1:
                                caption += f" · {escape(entry.source_directory.name)}"
                            links.append(
                                f'<a href="{entry_prefix}/index.{lang}.html"{active}>{caption}</a>'
                            )
                        nav = f'<nav aria-label="{label}">{" · ".join(links)}</nav>'
                    self.m2_reply(
                        200,
                        current.render(lang, prefix, nav, has_holdouts=results is not None),
                        "text/html; charset=utf-8",
                    )
                elif results and path in {"/window/holdouts.zh.html", "/window/holdouts.en.html"}:
                    lang = "zh" if path.endswith("zh.html") else "en"
                    self.m2_reply(200, results.render(lang, prefix), "text/html; charset=utf-8")
                elif results and path.startswith("/window/holdout-files/"):
                    name = path.removeprefix("/window/holdout-files/")
                    if name in MIMES:
                        self.m2_reply(200, results.download(name), MIMES[name], name)
                    else:
                        self.m2_reply(404, b"not found", "text/plain")
                elif path.removeprefix("/window/files/") in FILES and path.startswith(
                    "/window/files/"
                ):
                    name = path.removeprefix("/window/files/")
                    mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
                    self.m2_reply(
                        200,
                        (current.directory / name).read_bytes(),
                        mime,
                        None if name.endswith(".png") else name,
                    )
                else:
                    self.m2_reply(404, b"not found", "text/plain")
            except (ValueError, OSError, KeyError) as error:
                self.m2_reply(409, canonical({"error": str(error)}), "application/json")

        def do_POST(self) -> None:
            if urlsplit(self.path).path.startswith("/window/"):
                if self.m2_allowed():
                    self.m2_reply(405, b"read only", "text/plain")
            else:
                super().do_POST()

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("figure_directory", type=Path)
    parser.add_argument("session", type=Path)
    parser.add_argument("--port", type=int, default=8780)
    parser.add_argument("--extra-window", type=Path, action="append", default=[])
    parser.add_argument(
        "--holdout-results",
        type=Path,
        nargs=2,
        metavar=("RANKINGS", "ATTRIBUTION"),
        help="Register the paired ranking and attribution directories on matching windows",
    )
    args = parser.parse_args()
    window = SavedWindow(args.figure_directory)
    extra = tuple(SavedWindow(path) for path in args.extra_window)
    protected = [path for w in (window, *extra) for path in (w.directory, w.source_directory)]
    holdouts = None
    if args.holdout_results:
        holdouts = SavedHoldoutView(*args.holdout_results)
        if not any(w.instrument == holdouts.instrument for w in (window, *extra)):
            parser.error("--holdout-results requires a registered window with matching instrument")
        protected.extend(holdouts.directories)
    safe_output(args.session.resolve(), protected)
    original = serve_m2_platform.m2_handler
    serve_m2_platform.m2_handler = lambda base, app, runtime: window_handler(
        original(base, app, runtime), window, extra, holdouts
    )
    serve_m2_platform.serve_m2_only(args.session, args.port)


if __name__ == "__main__":
    # PowerShell can deliver Ctrl+Break to a child process on Windows.
    ctrl_break = getattr(signal, "SIGBREAK", None)
    if ctrl_break is not None:
        signal.signal(ctrl_break, signal.default_int_handler)
    main()
