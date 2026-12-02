"""Bilingual saved perturbation pages using the existing mechanism visual style."""

from html import escape
from typing import Any
from urllib.parse import quote

from arspectwin.platform.m2_mechanism_assets import CSS as BASE_CSS
from arspectwin.platform.m2_mechanism_assets import table
from arspectwin.platform.m2_saved_mixing import POLICIES

CSS = BASE_CSS + "\ncode{overflow-wrap:anywhere}.section-nav{display:flex;flex-wrap:wrap;gap:1rem}"
CARD = (
    "<section><h2>4s混合受控响应 / Controlled4s mixing</h2>"
    "<p>保存扰动光谱、积分响应与温度排序 / Saved spectra,responses and temperature ordering</p>"
    '<a href="/mixing/index.zh.html">中文结果</a> · '
    '<a href="/mixing/index.en.html">English results</a></section>'
)


def render(view: dict[str, Any], meta: dict[str, Any], lang: str) -> str:
    if lang not in ("zh", "en") or view["policy"] not in POLICIES:
        raise ValueError("registered language/policy required")

    def t(zh: str, en: str) -> str:
        return zh if lang == "zh" else en

    def scope(value: str) -> str:
        return {
            "all_six_pairs": t("全部六对", "All six pairs"),
            "donor_incident_three_pairs": t("主供体三对", "Three donor pairs"),
            "baseline": t("原基线", "Saved baseline"),
        }.get(value, value)

    policy = view["policy"]
    other = "en" if lang == "zh" else "zh"
    title = t("4s混合受控响应", "Controlled4s-mixing responses")
    tabs = "".join(
        f'<a href="/mixing/{p}/index.{lang}.html"'
        + (' aria-current="page"' if p == policy else "")
        + f">{escape(p)}</a>"
        for p in POLICIES
    )
    content = (
        '<section id="response"><h2>'
        + t("Te=2.5 eV谱线积分响应", "Line-integral response at Te=2.5 eV")
        + "</h2>"
    )
    content += (
        "<p>"
        + t(
            "相对同政策α=1保存基线；倍率同时作用于成对正反速率，其他过程保持。",
            "Relative to the same-policy alpha=1 baseline;both transfer directions scale together,"
            "other processes stay fixed.",
        )
        + "</p>"
    )
    content += table(
        t("三主导谱线：相对变化", "Three dominant lines:relative changes"),
        (t("范围", "Scope"), "α", "λ / nm", t("积分变化 / %", "Integral change / %")),
        [
            [
                scope(r["scope"]),
                r["factor"],
                f"{r['wavelength_nm']:.4f}",
                100 * r["fractional_change"],
            ]
            for r in sorted(
                view["responses"], key=lambda r: (r["scope"], r["factor"], r["wavelength_nm"])
            )
        ],
    )
    content += table(
        t("有限对数斜率", "Finite log secants"),
        (t("范围", "Scope"), "λ / nm", t("有限斜率", "Finite secant")),
        [
            [scope(r["scope"]), f"{r['wavelength_nm']:.4f}", r["finite_log_secant"]]
            for r in view["secants"]
        ],
    )
    content += (
        '<p class="muted">'
        + t(
            "斜率来自α=0.8/1.25两个端点，不是α=1的精确导数或截面误差范围。",
            "Secants use alpha=0.8/1.25 endpoints;they are not exact alpha=1 derivatives "
            "or cross-section uncertainty ranges.",
        )
        + "</p></section>"
    )
    content += (
        '<section id="ordering"><h2>'
        + t("同α模型内的温度排序", "Within-model same-alpha temperature ordering")
        + "</h2>"
    )
    content += (
        "<p>"
        + t(
            "查询与候选使用相同α。ΔSSE=SSE(2.25)−SSE(2.75)，正值偏向2.75；"
            "两个候选都偏离2.5 eV真值，偏好不是准确率。",
            "Query and candidates share alpha.DeltaSSE=SSE(2.25)-SSE(2.75);positive favors2.75."
            "Both candidates differ from the2.5 eV truth;preference is not accuracy.",
        )
        + "</p>"
    )
    content += (
        '<p class="muted">'
        + t(
            "未加权原始SSE；线域与像素域单位不同，不能跨域相加。亮度只缩放信号，暗计数固定。",
            "Raw unweighted SSE;line/pixel units differ and cannot be added."
            "Brightness scales signal only;dark counts stay fixed.",
        )
        + "</p>"
    )
    for domain in ("line_radiance", "pixel_counts"):
        content += table(
            t("线积分域", "Line-integral domain")
            if domain == "line_radiance"
            else t("像素期望计数域", "Expected-pixel domain"),
            (
                t("范围", "Scope"),
                "α",
                t("亮度", "Brightness"),
                "SSE 2.25",
                "SSE 2.75",
                "ΔSSE",
                t("偏好 / eV", "Preference / eV"),
            ),
            [
                [
                    scope(r["scope"]),
                    r["factor"],
                    t("固定", "Fixed") if r["mode"] == "fixed" else t("补偿", "Profiled"),
                    r["sse_2p25"],
                    r["sse_2p75"],
                    r["delta_sse"],
                    r["preferred_temperature_eV"],
                ]
                for r in view["ordering"]
                if r["domain"] == domain
            ],
        )
    content += (
        '</section><section id="figures"><h2>'
        + t("保存光谱与排序图", "Saved spectra and ordering")
        + "</h2>"
    )
    captions = [
        t(
            "两政策×两范围的650–1100 nm红/近红外期望谱；保持绝对幅度，含暗计数，无随机噪声。",
            "Two policies/two scopes:650–1100nm red/NIR expected spectra,absolute amplitudes,"
            "including dark,no random noise.",
        ),
        t(
            "只展示亮度补偿结果；零线以上偏向2.75 eV。蓝/橙范围嵌套，不能相加为独立贡献。",
            "Profiled brightness only;above zero favors2.75eV."
            "Blue/orange scopes overlap and are not additive contributions.",
        ),
        t(
            "原始固定/补偿总览：固定亮度尺度较大，补偿曲线被压近零线。",
            "Original fixed/profiled overview:large fixed-brightness values "
            "compress profiled curves near zero.",
        ),
    ]
    for i, (token, caption) in enumerate(zip(meta["figures"], captions, strict=True)):
        url = "/mixing/download/" + quote(token, safe="")
        if i == 2:
            content += (
                "<details><summary>"
                + t("原始排序总览", "Original ordering overview")
                + "</summary>"
            )
        content += (
            f'<figure><a href="{url}"><img loading="lazy" src="{url}" '
            f'alt="{escape(caption, quote=True)}"></a>'
            f"<figcaption>{caption}</figcaption></figure>"
        )
        if i == 2:
            content += "</details>"
    content += (
        '</section><details id="files"><summary>'
        + t("版本、汇总表与核验文件", "Versions,summary tables and verification")
        + "</summary><ul>"
    )
    for key, identity in meta["identities"].items():
        content += f"<li>{escape(key)}: <code>{escape(identity)}</code></li>"
    content += "</ul><ul>"
    for token in meta["artifacts"]:
        content += (
            f'<li><a href="/mixing/download/{quote(token, safe="")}">{escape(token)}</a></li>'
        )
    content += "</ul></details>"
    intro = t(
        "读取保存结果，不启动计算。24组CR/正演已完成，复用六基线；32组扰动排序相对基线无翻转。",
        "Saved-only view;no computation starts.24CR/forward cases completed,six baselines reused;"
        "no reversals among32intervention orderings.",
    )
    conditions = t(
        "固定ne=10¹⁶ m⁻³，β1s4=0.01，β1s2=0.1；查询Te=2.5 eV，候选2.25/2.75 eV。",
        "Fixed ne=10¹⁶ m⁻³,beta1s4=0.01,beta1s2=0.1;queryTe=2.5 eV,candidates2.25/2.75 eV.",
    )
    note = t(
        "有限模型干预；原始来源仍为unreviewed，覆盖和闭合限制保留。"
        "不代表实测精度、显著性或真实截面纠错。",
        "Finite restricted-model interventions.Sources remain unreviewed;"
        "coverage/closure limits remain.No experimental accuracy,significance "
        "or real cross-section correction is established.",
    )
    return f'''<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ArSpecTwin · {title}</title>
<link rel="stylesheet" href="/mixing/app.css"></head><body>
<a class="skip" href="#response">{t("跳到结果", "Skip to results")}</a><main><header>
<nav><a href="/">{t("平台首页", "Platform home")}</a> ·
<a href="/mechanisms/index.{lang}.html">{t("机制诊断", "Mechanism diagnostics")}</a></nav>
<a href="/mixing/{policy}/index.{other}.html" lang="{other}">{t("English", "中文")}</a></header>
<h1>{title}</h1><p>{intro}</p><p>{conditions}</p><p class="note">{note}</p>
<nav class="line-tabs" aria-label="{t("选择政策", "Select policy")}">{tabs}</nav>
<nav class="section-nav"><a href="#response">{t("积分响应", "Integral responses")}</a>
<a href="#ordering">{t("温度排序", "Temperature ordering")}</a>
<a href="#figures">{t("图表", "Figures")}</a><a href="#files">{t("文件", "Files")}</a></nav>
{content}</main></body></html>'''
