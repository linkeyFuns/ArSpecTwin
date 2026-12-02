"""Bilingual server-rendered mechanism diagnostics, with escaped saved values."""

from html import escape
from typing import Any
from urllib.parse import quote

from arspectwin.platform.m2_simulation_assets import CSS as BASE_CSS

CARD = (
    "<section><h2>谱线机制诊断 / Spectral mechanism diagnostics</h2>"
    "<p>保存谱线 → 上能级 → 4s供体 / Saved lines to upper states and4s donor</p>"
    '<a href="/mechanisms/index.zh.html">中文诊断</a> · '
    '<a href="/mechanisms/index.en.html">English diagnostics</a></section>'
)
CSS = (
    BASE_CSS
    + """
main{max-width:1200px}.line-tabs{display:flex;flex-wrap:wrap;gap:.65rem;margin:1.3rem 0}
.line-tabs a{padding:.7rem 1rem;border:1px solid #9eb5c9;border-radius:6px;text-decoration:none}
.line-tabs a[aria-current=page]{background:#173b59;color:white;border-color:#173b59}
.summary{display:flex;gap:1rem;flex-wrap:wrap;color:#28465d}.summary p{margin:.3rem 0}
.policy-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1.2rem}
.policy-grid article{min-width:0;padding:1rem;border:1px solid #d3dfe8;border-radius:6px}
.table-scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
caption{text-align:left;margin:.6rem 0;font-weight:600}
th,td{padding:.55rem;text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left}figure{margin:1.5rem 0}
figure img{max-width:100%;height:auto}
figcaption,.muted{color:#526678;font-size:.93rem}details{margin:1rem 0}
summary{cursor:pointer;font-weight:600}
.skip{position:absolute;left:-9999px}.skip:focus{left:1rem;top:1rem;background:white;padding:1rem}
@media(max-width:850px){.policy-grid{grid-template-columns:1fr}main{padding:1rem}}
"""
)
TEXT: dict[str, dict[str, Any]] = {
    "zh": dict(
        title="谱线机制诊断",
        home="平台首页",
        history="保存历史",
        other="en",
        language="English",
        intro="沿保存结果查看：谱形残差 → 4p上能级补给 → 已研究的4s供体。",
        conditions="固定条件：ne = 10¹⁶ m⁻³，β1s4 = 0.01，β1s2 = 0.1；查询 Te = 2.5 eV。",
        note="合成数据与既定模型下的解释。贡献不是参数灵敏度或因果效应；原始来源仍为unreviewed，缺失过程与闭合限制保留。",
        saved="读取已保存结果，不启动计算",
        nav="选择谱线",
        upper="上能级",
        residual="积分谱线残差",
        population="上能级补给与谱形",
        donor="主要4s供体",
        unstudied="本谱线的供体尚未单独研究；不套用811.5311 nm账本。",
        res_headers=("Te / eV", "残差 / W m⁻² sr⁻¹", "平方残差", "占29线SSE / %"),
        upper_headers=(
            "Te / eV",
            "布居分数",
            "基态补给 / %",
            "逐级补给 / %",
            "辐射流出 / %",
            "补偿后比例",
        ),
        donor_headers=("Te / eV", "供体布居", "流入 / s⁻¹", "流出 / s⁻¹", "相对不平衡"),
        changes="主逐级流量变化",
        change_headers=("对照", "布居项", "过程率项", "净变化"),
        ratios="比例使用原线域亮度系数；2.5 eV处的1是构造参考，不是温度恢复。物理通量不乘亮度。",
        downloads="版本与原始文件",
        source="已核对的保存版本",
        figures="保存图表",
        skip="跳到诊断内容",
        residual_fig="主导谱线及探测器波段的平方残差贡献；各候选以自身SSE归一化。",
        signed_fig="两相邻候选的有符号像素残差，正值表示查询高于缩放候选。",
        upper_fig="三条主导线在两政策、三个温度下的上能级补给结构。",
        donor_fig="已研究4s供体的流入与流出占比；混合表示能级间转移。",
        change_fig="主通道流量的对称乘积分解；黑点为布居项与过程率项之和。",
        unit="变化项单位：每总Ar的s⁻¹。分量为代数账本，不是独立干预。",
    ),
    "en": dict(
        title="Spectral mechanism diagnostics",
        home="Platform home",
        history="Saved history",
        other="zh",
        language="中文",
        intro=(
            "Follow saved results: spectral residuals → 4p upper-state feeding "
            "→ the studied 4s donor."
        ),
        conditions="Fixed ne = 10¹⁶ m⁻³, β1s4 = 0.01, β1s2 = 0.1; query Te = 2.5 eV.",
        note=(
            "Synthetic fixed-model explanation. Contributions are not sensitivities or causal "
            "effects. Sources remain unreviewed; missing processes and closure limits remain."
        ),
        saved="Saved results; no calculation started",
        nav="Select a spectral line",
        upper="Upper state",
        residual="Integrated-line residuals",
        population="Upper-state feeding and shape",
        donor="Dominant4s donor",
        unstudied=(
            "This line's donor has not been studied separately; "
            "the 811.5311 nm account is not reused."
        ),
        res_headers=(
            "Te / eV",
            "Residual / W m⁻² sr⁻¹",
            "Squared residual",
            "Share of29-line SSE / %",
        ),
        upper_headers=(
            "Te / eV",
            "Population fraction",
            "Ground feeding / %",
            "Stepwise feeding / %",
            "Radiative outflow / %",
            "Profiled ratio",
        ),
        donor_headers=(
            "Te / eV",
            "Donor fraction",
            "Inflow / s⁻¹",
            "Outflow / s⁻¹",
            "Relative imbalance",
        ),
        changes="Main stepwise flux changes",
        change_headers=("Comparison", "Population term", "Rate term", "Net change"),
        ratios=(
            "Ratios reuse saved line-domain brightness. The 2.5 eV value 1 is a constructed "
            "reference, not recovery. Physical fluxes are not brightness-scaled."
        ),
        downloads="Versions and raw files",
        source="Verified saved versions",
        figures="Saved figures",
        skip="Skip to diagnostics",
        residual_fig=(
            "Squared-residual contributions by line/band, normalized to each candidate's own SSE."
        ),
        signed_fig=(
            "Signed pixel residuals of adjacent candidates; "
            "positive means query exceeds scaled candidate."
        ),
        upper_fig=(
            "Feeding of three dominant upper states under two policies and three temperatures."
        ),
        donor_fig=(
            "Directional flow shares of the studied 4s donor; mixing transfers between states."
        ),
        change_fig=(
            "Symmetric product accounting of main-link changes; black points sum both components."
        ),
        unit="Change units: s⁻¹ per totalAr. Components are algebraic accounts, not interventions.",
    ),
}


def table(caption: str, headers: tuple[str, ...], rows: list[list[Any]]) -> str:
    def cell(value: Any) -> str:
        return escape(f"{value:.6g}" if isinstance(value, (float, int)) else str(value))

    head = "".join(f'<th scope="col">{escape(h)}</th>' for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell(v)}</td>" for v in row) + "</tr>" for row in rows)
    return (
        f'<div class="table-scroll"><table><caption>{escape(caption)}</caption>'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
    )


def render(detail: dict[str, Any], meta: dict[str, Any], lang: str) -> str:
    if lang not in TEXT:
        raise ValueError("registered page language required")
    t = TEXT[lang]
    nm = detail["wavelength_nm"]
    other = f"/mechanisms/{nm:.4f}/index.{t['other']}.html"
    tabs = "".join(
        f'<a href="/mechanisms/{v:.4f}/index.{lang}.html"'
        + (' aria-current="page"' if v == nm else "")
        + f">{v:.4f} nm</a>"
        for v in meta["wavelengths_nm"]
    )
    content = (
        f"<h2>{nm:.4f} nm · {t['upper']}</h2><p>{escape(detail['upper_level']['display_name'])}</p>"
    )
    content += f'<p class="muted">{t["ratios"]}</p><div class="policy-grid">'
    for policy in ("zero_onset", "clipped_table"):
        r = sorted(
            [x for x in detail["residual"] if x["onset_policy"] == policy],
            key=lambda x: x["temperature_eV"],
        )
        u = sorted(
            [x for x in detail["upper"] if x["onset_policy"] == policy],
            key=lambda x: x["temperature_eV"],
        )
        content += f"<article><h3>{policy}</h3>"
        content += table(
            t["residual"],
            t["res_headers"],
            [
                [x["temperature_eV"], x["residual"], x["squared_residual"], 100 * x["sse_fraction"]]
                for x in r
            ],
        )
        content += table(
            t["population"],
            t["upper_headers"],
            [
                [
                    x["temperature_eV"],
                    x["population_fraction"],
                    100 * x["ground_incoming_fraction"],
                    100 * x["stepwise_incoming_fraction"],
                    100 * x["radiative_outgoing_fraction"],
                    x["profiled_population_ratio"],
                ]
                for x in u
            ],
        )
        if detail["donor_available"]:
            d = sorted(
                [x for x in detail["donor"] if x["onset_policy"] == policy],
                key=lambda x: x["temperature_eV"],
            )
            content += table(
                t["donor"],
                t["donor_headers"],
                [
                    [
                        x["temperature_eV"],
                        x["population_fraction"],
                        x["incoming_s"],
                        x["outgoing_s"],
                        x["relative_imbalance"],
                    ]
                    for x in d
                ],
            )
        content += "</article>"
    content += "</div>"
    if detail["donor_available"]:
        content += f"<h2>{t['changes']}</h2><p>{t['unit']}</p>"
        content += table(
            t["changes"],
            t["change_headers"],
            [
                [x["label"], x["population_component"], x["rate_component"], x["delta_flux"]]
                for x in detail["link_changes"]
            ],
        )
    else:
        content += (
            f'<section id="donor-not-studied" role="note"><h2>{t["donor"]}</h2>'
            f"<p>{t['unstudied']}</p></section>"
        )
    content += f"<h2>{t['figures']}</h2>"
    captions = {
        "residual--contributions.png": "residual_fig",
        "residual--signed-residuals.png": "signed_fig",
        "upper--feeding.png": "upper_fig",
        "donor--donor-flows.png": "donor_fig",
        "donor--link-changes.png": "change_fig",
    }
    for group, names in meta["figures"].items():
        if group == "donor" and not detail["donor_available"]:
            continue
        for name in names:
            url = "/mechanisms/download/" + quote(name, safe="")
            caption = t[captions[name]]
            content += (
                f'<figure><a href="{url}"><img loading="lazy" src="{url}" '
                f'alt="{escape(caption, quote=True)}"></a>'
                f"<figcaption>{caption}</figcaption></figure>"
            )
    content += f"<details><summary>{t['downloads']}</summary><p>{t['source']}</p><ul>"
    for key, identity in meta["identities"].items():
        content += f"<li>{escape(key)}: <code>{escape(identity)}</code></li>"
    content += "</ul><ul>"
    for name in meta["artifacts"]:
        content += (
            f'<li><a href="/mechanisms/download/{quote(name, safe="")}">{escape(name)}</a></li>'
        )
    content += "</ul></details>"
    return f'''<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ArSpecTwin · {t["title"]}</title>
<link rel="stylesheet" href="/mechanisms/app.css"></head><body>
<a class="skip" href="#diagnostics">{t["skip"]}</a><main><header><nav>
<a href="/">{t["home"]}</a> · <a href="/history/index.{lang}.html">{t["history"]}</a></nav>
<a href="{other}" lang="{t["other"]}">{t["language"]}</a></header><h1>{t["title"]}</h1>
<p>{t["intro"]}</p><p>{t["conditions"]}</p><p class="note">{t["note"]}</p>
<p class="muted">{t["saved"]}</p><nav class="line-tabs" aria-label="{t["nav"]}">{tabs}</nav>
<section id="diagnostics">{content}</section></main></body></html>'''
