"""Server-rendered bilingual saved-result page; no forms or compute controls."""

import html
from typing import Any

CARD = (
    "<section><h2>Te＝1–5 eV · 保存光谱对比 / Saved spectrum comparison</h2>"
    "<p>固定密度与逃逸因子，复用已核验结果 / Fixed density and escape factors</p>"
    '<a href="/comparison/index.zh.html">中文对比</a> · '
    '<a href="/comparison/index.en.html">English comparison</a></section>'
)


def render(meta: dict[str, Any], lang: str) -> str:
    zh = lang == "zh"
    title = "固定条件下的五温度光谱对比" if zh else "Five-temperature spectra at fixed conditions"
    note = (
        "保存结果，只读查看与下载；打开页面不进行计算。"
        if zh
        else "Saved results, read-only viewing and downloads; opening this page does not compute."
    )
    condition, instrument = meta["conditions"], meta["instrument"]
    fixed = (
        f"ne = {condition['electron_density_m3']:.3g} m⁻³ · "
        f"β(1s4) = {condition['beta_1s4']:g} · β(1s2) = {condition['beta_1s2']:g} · "
        f"{condition['onset_policy']} · {meta['rows'][0]['exposure_s']:g} s · "
        f"{instrument['wavelength_min_nm']:g}–{instrument['wavelength_max_nm']:g} nm · "
        f"{instrument['pixel_count']} pixels"
    )
    headings = (
        "Te / eV",
        "曝光 / s" if zh else "Exposure / s",
        "总线辐射 / W m⁻² sr⁻¹" if zh else "Total line radiance / W m⁻² sr⁻¹",
        "像素期望峰值 / counts" if zh else "Mean pixel peak / counts",
    )
    keys = ("temperature_eV", "exposure_s", "line_radiance_sum_W_m2_sr", "expected_peak_counts")
    table = "".join(
        "<tr>" + "".join(f"<td>{row[k]:.7g}</td>" for k in keys) + "</tr>" for row in meta["rows"]
    )
    explanation = (
        "左上为绝对本征谱，右上为单位面积本征谱；左下为仪器像素期望计数，"
        "右下为减去暗计数后的单位和像素信号。绝对谱保留亮度变化，归一化谱用于比较相对谱形。"
        "本征谱在640–1200 nm归一化，像素信号仅覆盖650–1100 nm；两者分母不同。"
        if zh
        else "Top: absolute source spectrum and unit-area source spectrum. Bottom: mean pixel "
        "counts and unit-sum pixel signal after dark subtraction. "
        "Absolute spectra retain brightness; "
        "normalized spectra compare relative shape."
        " Source normalization covers 640–1200 nm; pixel signal covers 650–1100 nm. "
        "Their normalization denominators differ."
    )
    heat = (
        "29条支线占总线辐射的比例；横向为等间距谱线类别，标签才是真实波长。"
        if zh
        else "Fractions of total radiance for 29 branches; columns are equally spaced line "
        "categories, and labels give actual wavelengths."
    )
    limit = (
        "图为期望谱，不是含噪单帧ADC。1 eV峰值约0.127 counts，低于模型3 counts读噪。"
        "固定ne与β的条件对照不能证明温度唯一可反演。通用仪器为假设配置；全部数值沿用已保存的约化氩模型。"
        if zh
        else "These are mean spectra, not noisy single-frame ADC. The 1 eV peak is about "
        "0.127 counts, below the assumed 3-count read noise. "
        "Fixed-ne/beta comparisons do not prove unique temperature inference. "
        "The generic instrument is assumed; saved reduced-argon-model "
        "results are reused."
    )
    links = " · ".join(
        '<a href="/comparison/download/'
        + html.escape(name, quote=True)
        + '">'
        + html.escape(name)
        + "</a>"
        for name in meta["artifacts"]
    )
    other = "en" if zh else "zh"
    return (
        '<!doctype html><html lang="' + lang + '"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>" + title + "</title><style>"
        "body{font:16px/1.65 system-ui,sans-serif;background:#f3f6fa;color:#223344;margin:0}"
        "main{max-width:1180px;margin:auto;padding:28px}header{display:flex;justify-content:space-between}"
        "a{color:#235e82}section{background:white;padding:22px;margin:24px 0;"
        "border:1px solid #d8e0e8;"
        "border-radius:6px}img{display:block;width:100%;height:auto}table{border-collapse:collapse;"
        "width:100%}td,th{padding:10px;text-align:left;border-bottom:1px solid #d8e0e8}"
        ".table{overflow:auto}.note{border-left:4px solid #4a6f88;padding:12px;background:#eaf0f5}"
        "code{overflow-wrap:anywhere}a:focus-visible{outline:3px solid #bd7200;outline-offset:3px}"
        '</style><main><header><a href="/">ArSpecTwin</a><a href="/comparison/index.'
        + other
        + '.html">'
        + ("English" if zh else "中文")
        + "</a></header><h1>"
        + title
        + "</h1><p>"
        + note
        + "</p>"
        '<p class="note">'
        + html.escape(fixed)
        + "</p><section><h2>"
        + ("绝对谱与归一化谱" if zh else "Absolute and normalized spectra")
        + "</h2><p>"
        + explanation
        + "</p>"
        '<img src="/comparison/download/temperature-spectra.png" alt="' + title + '"></section>'
        "<section><h2>"
        + ("谱线占比" if zh else "Line radiance fractions")
        + "</h2><p>"
        + heat
        + "</p>"
        '<img loading="lazy" src="/comparison/download/line-fractions.png" alt="'
        + ("29线占比热图" if zh else "Fractions of 29 lines")
        + '"></section><section><h2>'
        + ("保存数值" if zh else "Saved numerical summary")
        + '</h2><div class="table"><table><thead><tr>'
        + "".join('<th scope="col">' + h + "</th>" for h in headings)
        + "</tr></thead><tbody>"
        + table
        + '</tbody></table></div><p class="note">'
        + limit
        + "</p></section><section><h2>"
        + ("下载与来源" if zh else "Downloads and provenance")
        + "</h2><p>"
        + links
        + "</p><code>"
        + html.escape(str(meta["comparison_content_sha256"]))
        + "</code></section></main></html>"
    )
