"""Read-only presentation of saved holdout rankings and aperture contributions."""

import csv
from collections import defaultdict
from hashlib import sha256
from html import escape
from pathlib import Path

from arspectwin.learn.m1_frozen_predictor import pin, read_json
from arspectwin.platform.m1_exposure_browser import no_links
from workflows.build_m2_te2p5_holdout import checked_parent

RANKINGS = "temperature-rankings.csv"
GAPS = "temperature-pair-summary.csv"
CONTRIBUTIONS = "aperture-contributions.csv"
MIMES = {
    RANKINGS: "text/csv; charset=utf-8",
    GAPS: "text/csv; charset=utf-8",
    CONTRIBUTIONS: "text/csv; charset=utf-8",
    "holdouts.manifest.json": "application/json",
    "gap.manifest.json": "application/json",
}
POLICIES = {"zero_onset": ("零起始", "Zero onset"), "clipped_table": ("截断表", "Clipped table")}
MASKS = {
    "two_line": ("原两线", "Original two lines"),
    "plus_810": ("加 810.3693 nm", "Add 810.3693 nm"),
    "plus_842": ("加 842.4648 nm", "Add 842.4648 nm"),
    "plus_both": ("同时加两线", "Add both lines"),
    "nine_line": ("九线参考", "Nine-line reference"),
}


def _table(headings: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    head = "".join(f'<th scope="col">{escape(value)}</th>' for value in headings)
    cells = (
        "<tr>" + "".join(f"<td>{escape(value)}</td>" for value in row) + "</tr>" for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(cells)}</tbody></table>"


def _keys(row: dict[str, str]) -> tuple[float, str, str]:
    return float(row["query_temperature_eV"]), row["onset_policy"], row["aperture_set"]


class SavedHoldoutView:
    def __init__(self, holdouts: Path, gaps: Path) -> None:
        self.directories = (holdouts.resolve(), gaps.resolve())
        manifest, records = checked_parent(gaps, "manifest.json")
        if manifest.get("method") != "saved_free_scope_weighted_sse_aperture_accounting":
            raise ValueError("completed aperture attribution required")
        registered = {Path(record["path"]): record["sha256"] for record in records}

        def require(path: Path) -> None:
            no_links(path.absolute())
            if registered.get(path.resolve()) != pin(path)["sha256"]:
                raise ValueError(f"unbound holdout result: {path.name}")

        self.files = {
            RANKINGS: holdouts / RANKINGS,
            GAPS: gaps / GAPS,
            CONTRIBUTIONS: gaps / CONTRIBUTIONS,
            "holdouts.manifest.json": holdouts / "manifest.json",
            "gap.manifest.json": gaps / "manifest.json",
        }
        for path in self.files.values():
            require(path)
        parent = read_json(self.files["holdouts.manifest.json"])
        if parent.get("method") != "saved_local_node_window_aperture_holdouts":
            raise ValueError("completed local holdout rankings required")
        for name, source in ((RANKINGS, parent), (GAPS, manifest), (CONTRIBUTIONS, manifest)):
            if source["output_hashes"].get(name) != registered[self.files[name].resolve()]:
                raise ValueError(f"result not declared in source manifest: {name}")
        requests = [
            Path(row["path"]).with_name("request.snapshot.json")
            for row in parent["source_bindings"]
            if Path(row["path"]).name == "window-comparison.npz"
        ]
        if len(requests) != 1:
            raise ValueError("one source window instrument required")
        require(requests[0])
        self.instrument = read_json(requests[0])["instrument"]
        self.hashes = {name: registered[path.resolve()] for name, path in self.files.items()}
        review = parent["source_review_status"]
        self.review = {"unreviewed": ("待审", "Unreviewed")}.get(review, (review, review))
        self.temperatures = tuple(parent["query_temperatures_eV"])

    def download(self, name: str) -> bytes:
        path = self.files[name]
        no_links(path.absolute())
        content = path.read_bytes()
        if f"sha256:{sha256(content).hexdigest()}" != self.hashes[name]:
            raise ValueError(f"registered holdout result changed: {name}")
        return content

    def _rows(self, name: str) -> list[dict[str, str]]:
        return list(csv.DictReader(self.download(name).decode("utf-8").splitlines()))

    def render(self, lang: str, prefix: str) -> bytes:
        zh = lang == "zh"
        idx = 0 if zh else 1
        other = "en" if zh else "zh"
        rankings: dict[tuple[float, str, str], list[tuple[int, float]]] = defaultdict(list)
        for row in self._rows(RANKINGS):
            if row["candidate_group"] == "free_ne_beta":
                rankings[_keys(row)].append(
                    (int(row["temperature_rank"]), float(row["temperature_eV"]))
                )
        gaps = {_keys(row): float(row["sse_3_minus_2"]) for row in self._rows(GAPS)}
        contributions: dict[tuple[float, str, str], list[tuple[str, ...]]] = defaultdict(list)
        for row in self._rows(CONTRIBUTIONS):
            contributions[_keys(row)].append(
                (f"{float(row['center_nm']):.4f}", f"{float(row['sse_3_minus_2']):+.6g}")
            )
        sections = []
        headers = (
            ("谱线组合", "排名（eV）", "分差") if zh else ("Apertures", "Rank (eV)", "Score gap")
        )
        line_headers = ("中心波长（nm）", "分差") if zh else ("Center (nm)", "Score gap")
        for te in self.temperatures:
            for policy, description in POLICIES.items():
                scores, apertures = [], []
                for mask, labels in MASKS.items():
                    key = (te, policy, mask)
                    order = " · ".join(f"{t:g}" for _, t in sorted(rankings[key]))
                    if not order or not contributions[key]:
                        raise ValueError("incomplete saved rankings or aperture decomposition")
                    scores.append((labels[idx], order, f"{gaps[key]:+.6g}"))
                    apertures.append(
                        f"<details><summary>{labels[idx]}</summary>"
                        f"{_table(line_headers, contributions[key])}</details>"
                    )
                sections.append(
                    f"<section><h2>{te:g} eV · {description[idx]}</h2>"
                    f"{_table(headers, scores)}{''.join(apertures)}</section>"
                )
        title = "留出温度检索" if zh else "Holdout temperature retrieval"
        note = (
            "独立无噪声合成算例，与窗口谱图使用同一仪器设置。这里显示密度和两个逃逸因子均可变化的分组。"
            "分差为 3 eV 减 2 eV 的加权残差平方和。正值表示 2 eV 的分数更低。"
            if zh
            else "This separate noise-free synthetic case uses the same instrument settings. "
            "The tables show the group with electron density and both escape factors free. "
            "The score gap is the weighted residual sum of squares at 3 eV minus that at 2 eV. "
            "Positive values favor 2 eV in that pair."
        )
        texts = (
            ("温度排序 CSV", "温度对 CSV", "逐窗贡献 CSV", "检索清单", "归因清单")
            if zh
            else (
                "Ranking CSV",
                "Temperature pair CSV",
                "Aperture CSV",
                "Ranking manifest",
                "Attribution manifest",
            )
        )
        links = " · ".join(
            f'<a href="{prefix}/holdout-files/{name}" download>{caption}</a>'
            for name, caption in zip(MIMES, texts, strict=True)
        )
        source = (
            f"数据来源审查 · {escape(self.review[idx])}"
            if zh
            else f"Data source review · {escape(self.review[idx])}"
        )
        back = "返回窗口" if zh else "Back to window"
        return (
            f'<!doctype html><html lang="{lang}"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><link rel="stylesheet" href="/m2/app.css">'
            "<style>table{width:100%;border-collapse:collapse}"
            "td,th{border-bottom:1px solid #cbd5e1;text-align:left;padding:.35rem .5rem}"
            "details{margin:.35rem 0}</style><main>"
            f'<p><a href="{prefix}/index.{lang}.html">{back}</a> · '
            f'<a href="{prefix}/holdouts.{other}.html">{"English" if zh else "中文"}</a></p>'
            f"<h1>{title}</h1><p>{note}</p><p>{source}</p><p>{links}</p>"
            f"{''.join(sections)}</main></html>"
        ).encode()
