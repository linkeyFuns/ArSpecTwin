"""Bilingual presentation of saved rankings, raw SSE and ideal fixed-beta control."""

import html
from typing import Any

from arspectwin.platform.m2_saved_inversion import number

CARD = (
    "<section><h2>M2 · 温度排序与参数诊断 / Ranking and parameter diagnostics</h2>"
    "<p>保存的局部精修与可辨识性结果 / Saved local refinement and identifiability</p>"
    '<a href="/inversion/index.zh.html">中文诊断</a> · '
    '<a href="/inversion/index.en.html">English diagnostics</a></section>'
)


def e(value: object) -> str:
    return html.escape(str(value), quote=True)


def table(headings: list[str], rows: list[list[object]]) -> str:
    return (
        '<div class="table"><table><thead><tr>'
        + "".join('<th scope="col">' + e(h) + "</th>" for h in headings)
        + "</tr></thead><tbody>"
        + "".join("<tr>" + "".join("<td>" + e(v) + "</td>" for v in row) + "</tr>" for row in rows)
        + "</tbody></table></div>"
    )


def render(meta: dict[str, Any], lang: str) -> str:
    zh = lang == "zh"

    def text(cn: str, en: str) -> str:
        return cn if zh else en

    def label(value: str) -> str:
        return {
            "mean_control": text("期望对照", "Mean control"),
            "noisy": text("含噪", "Noisy"),
            "joint_short_long": text("短长双曝光", "Short+long"),
            "single_equal_time": text("等积分时间单曝光", "Equal-time single"),
        }.get(value, value)

    def figures(key: str, alt: str) -> str:
        return "".join(
            '<img loading="lazy" src="/inversion/download/'
            + e(name)
            + '" alt="'
            + e(alt + " · " + name)
            + '">'
            for name in meta["figures"][key]
        )

    title = text("M2 · 温度排序与参数可辨识性", "M2 · Temperature ranking and identifiability")
    ranks = [
        [
            label(r["input_kind"]),
            label(r["strategy"]),
            r["n"],
            r["grid_matches"],
            r["refined_matches"],
        ]
        for r in meta["ranking"]
    ]
    controls = [
        [
            r["query_id"],
            label(r["input_kind"]),
            label(r["strategy"]),
            r["selected_Te_eV"],
            r["true_Te_eV"],
            format(number(r["free_sse_span"]), ".7g"),
            format(number(r["fixed_sse_span"]), ".7g"),
        ]
        for r in meta["controls"]
    ]
    links = " · ".join(
        '<a href="/inversion/download/' + e(n) + '">' + e(n) + "</a>" for n in meta["artifacts"]
    )
    rank_note = text(
        "仅描述保存的合成案例，不是实验准确率。Te仍限定1/2/3/4/5 eV。"
        "有限初值局部优化不保证全局最优，低SSE不保证ne/β唯一。",
        "Saved synthetic cases only, not experimental accuracy. Te remains on1/2/3/4/5 eV. "
        "Finite-start local optimization does not guarantee a global optimum or unique ne/beta.",
    )
    profile_note = text(
        "固定每组上次由观测选出的Te，而非真实Te；逐节点重拟合另两个参数，亮度自由。"
        "纵轴为原始加权SSE，不是概率、置信度或误判率。有限局部起点不提供全局剖面或置信区间。"
        "补偿图中ne坐标减去16以便同图显示，曲线只连接实际计算节点。",
        "Fix the previously observation-selected Te, not truth; refit other parameters with free "
        "brightness. Raw weighted SSE is not probability, confidence or error rate. Finite local "
        "starts do not establish a global profile or confidence interval. Compensation plots "
        "subtract16 from the density coordinate; lines connect evaluated nodes only.",
    )
    control_note = text(
        "固定β使用合成真值，只作理想已知参数对照，不混入盲反演表现。"
        "每条ΔSSE减去本曲线自己的采样最低值，左右列尺度不同，不能凭视觉宽窄比较。"
        "表中保留原始SSE跨度；heldout-10含噪单曝光仍在错选5 eV（真实1 eV）下诊断。"
        "同一模型和单次噪声不代表实验精度，不设新的置信阈值。",
        "Fixing betas uses synthetic truth as an ideal known-parameter control, "
        "not blind retrieval. "
        "Each delta-SSE subtracts its own sampled minimum; axes differ across columns. Compare "
        "numbers, not visual widths. The table retains raw SSE spans. Noisy single-exposure "
        "heldout-10 retains selected5 eV versus true1 eV. One model/noise realization does not "
        "establish experimental precision; no new confidence threshold is introduced.",
    )
    return (
        '<!doctype html><html lang="' + lang + '"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>'
        + title
        + "</title><style>body{font:16px/1.65 system-ui,sans-serif;background:#f3f6fa;"
        "color:#223344;margin:0}main{max-width:1180px;margin:auto;padding:28px}"
        "header{display:flex;justify-content:space-between}a{color:#235e82}"
        "section{background:white;padding:22px;margin:24px 0;border:1px solid #d8e0e8;"
        "border-radius:6px}img{width:100%;height:auto;display:block;margin:20px 0}"
        ".table{overflow:auto}table{border-collapse:collapse;width:100%}"
        "td,th{text-align:left;padding:9px;border-bottom:1px solid #d8e0e8}"
        ".note{border-left:4px solid #4a6f88;background:#eaf0f5;padding:12px}"
        "code{overflow-wrap:anywhere}a:focus-visible{outline:3px solid #bd7200}"
        '</style><main><header><a href="/">ArSpecTwin</a><a href="/inversion/index.'
        + ("en" if zh else "zh")
        + '.html">'
        + text("English", "中文")
        + "</a></header><h1>"
        + title
        + "</h1>"
        "<p>"
        + text(
            "只读展示已核验结果；浏览与下载不运行计算。",
            "Read-only verified results; browsing/downloads perform no computation.",
        )
        + "</p>"
        '<nav><a href="#ranking">' + text("温度排序", "Ranking") + "</a> · "
        '<a href="#profiles">' + text("参数剖面", "Profiles") + "</a> · "
        '<a href="#control">' + text("已知β对照", "Known-beta control") + "</a></nav>"
        '<section id="ranking"><h2>'
        + text("温度排序：网格与连续精修", "Grid and refined Te rankings")
        + "</h2><p>"
        + text("保存观测组数：", "Saved observation groups: ")
        + e(meta["case_count"])
        + "</p>"
        + table(
            [
                text("输入", "Input"),
                text("曝光策略", "Exposure"),
                text("组数", "Groups"),
                text("网格Te首位匹配", "Grid top-Te matches"),
                text("精修Te首位匹配", "Refined top-Te matches"),
            ],
            ranks,
        )
        + '<p class="note">'
        + rank_note
        + "</p><p>"
        + text("含噪保存解中参数贴边：", "Noisy saved selections on parameter bounds: ")
        + e(meta["noisy_boundary"])
        + " / "
        + e(meta["noisy_count"])
        + "</p>"
        + figures("ranking", text("温度精修图", "Temperature refinement"))
        + "</section>"
        '<section id="profiles"><h2>'
        + text("局部剖面与参数补偿", "Local profiles and compensation")
        + "</h2><p>"
        + text("代表观测组数：", "Representative groups: ")
        + e(meta["profile_cases"])
        + '</p><p class="note">'
        + profile_note
        + "</p>"
        + figures("profiles", text("原始SSE与参数补偿", "Raw SSE and compensation"))
        + "</section>"
        '<section id="control"><h2>'
        + text("β已知／自由的密度条件对照", "Density control with known/free betas")
        + '</h2><p class="note">'
        + control_note
        + "</p>"
        + table(
            [
                text("查询", "Query"),
                text("输入", "Input"),
                text("曝光", "Exposure"),
                text("所选Te/eV", "Selected Te/eV"),
                text("真值Te/eV", "True Te/eV"),
                text("自由β SSE跨度", "Free-beta SSE span"),
                text("固定β SSE跨度", "Fixed-beta SSE span"),
            ],
            controls,
        )
        + figures("control", text("线性ΔSSE密度对照", "Linear delta-SSE density control"))
        + "</section>"
        "<section><h2>"
        + text("原始记录与来源", "Raw records and provenance")
        + "</h2><p>"
        + links
        + "</p>"
        + "".join(
            "<p><code>" + e(key) + ": " + e(value) + "</code></p>"
            for key, value in meta["identities"].items()
        )
        + "</section></main></html>"
    )
