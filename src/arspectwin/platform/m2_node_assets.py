"""Server-rendered direct-node views in the established platform style."""

from html import escape
from typing import Any

from arspectwin.platform.m2_mechanism_assets import CSS as CSS
from arspectwin.platform.m2_mechanism_assets import table
from arspectwin.platform.m2_saved_mixing import POLICIES
from arspectwin.platform.m2_saved_nodes import TEMPERATURES

CARD = (
    "<section><h2>非整数温度正演 / Direct temperature nodes</h2>"
    '<a href="/nodes/2.5/zero_onset/index.zh.html">中文光谱</a> · '
    '<a href="/nodes/2.5/zero_onset/index.en.html">English spectra</a></section>'
)


def render(view: dict[str, Any], meta: dict[str, Any], lang: str) -> str:
    temperature, policy = str(view["temperature_eV"]), view["policy"]
    if lang not in ("zh", "en") or temperature not in TEMPERATURES or policy not in POLICIES:
        raise ValueError("registered temperature, policy and language required")

    def t(zh: str, en: str) -> str:
        return zh if lang == "zh" else en

    def link(te: str, onset: str, language: str, label: str, current: bool = False) -> str:
        active = ' aria-current="page"' if current else ""
        return f'<a{active} href="/nodes/{te}/{onset}/index.{language}.html">{escape(label)}</a>'

    navigation = " · ".join(
        link(te, policy, lang, te + " eV", te == temperature) for te in TEMPERATURES
    )
    navigation += "<br>" + " · ".join(link(temperature, p, lang, p, p == policy) for p in POLICIES)
    navigation += "<br>" + link(
        temperature, policy, "en" if lang == "zh" else "zh", "English" if lang == "zh" else "中文"
    )
    request = view["request"]
    spectrum = request["spectrum_request"]
    instrument = spectrum["instrument"]
    parameters = [
        ["Te / eV", temperature],
        ["ne / m⁻³", request["electron_density_m3"]],
        [
            "β1s4 / β1s2",
            f"{request['escape_factors']['ar-i-level-f4ac4537279e']} / "
            f"{request['escape_factors']['ar-i-level-47becb4d3762']}",
        ],
        [t("阈值政策", "Onset policy"), policy],
        [
            t("源谱空气波长 / nm", "Source air wavelength / nm"),
            f"{spectrum['source_min_nm']} – {spectrum['source_max_nm']}",
        ],
        [
            t("探测器空气波长 / nm", "Detector air wavelength / nm"),
            f"{instrument['wavelength_min_nm']} – {instrument['wavelength_max_nm']}",
        ],
        [t("像素数", "Pixels"), instrument["pixel_count"]],
        ["Gaussian FWHM / nm", instrument["ilsf_fwhm_nm"][0]],
        [t("曝光 / s", "Exposure / s"), instrument["exposure_s"]],
        [t("峰值期望 / counts", "Peak expectation / counts"), max(view["counts"])],
    ]
    # Every saved detector pixel is drawn; no decimation or peak interpolation.
    x, y = view["wavelength_nm"], view["counts"]
    peak = max(y)
    points = " ".join(
        f"{60 + 900 * (a - x[0]) / (x[-1] - x[0]):.3f},{300 - 250 * b / peak:.3f}"
        for a, b in zip(x, y, strict=True)
    )
    plot_title = t("已保存探测器期望谱：8192像素", "Saved detector expectation: 8192 pixels")
    plot = (
        f'<svg viewBox="0 0 1000 360" role="img" aria-labelledby="spectrum-title">'
        f'<title id="spectrum-title">{plot_title}</title>'
        '<path d="M60 40V300H960" fill="none" stroke="#526678"/>'
        f'<polyline points="{points}" fill="none" stroke="#173b59" stroke-width="1"/>'
        f'<text x="8" y="35">{peak:.5g}</text><text x="35" y="305">0</text>'
        '<text x="60" y="325">650</text><text x="925" y="325">1100</text>'
        '<text x="440" y="350">λ_air / nm</text>'
        '<text x="70" y="25">Expected counts / pixel</text></svg>'
    )
    downloads = (
        "<ul>"
        + "".join(
            f'<li><a href="/nodes/download/{escape(token, quote=True)}">{escape(token)}</a></li>'
            for token in meta["artifacts"]
            if token.startswith(view["report"] + "--")
        )
        + "</ul>"
    )
    title = t("已保存非整数温度正演", "Saved direct temperature forwards")
    figure = "te2p5.png" if view["report"] == "center" else "local-nodes.png"
    warning = t(
        "仅切换六组已完成计算；不插值、不运行求解。固定ne与β，不能据此自由调参。"
        "采用约化氩模型与假设仪器；期望计数未抽取随机噪声，不代表实测精度。",
        "Selects six completed calculations without interpolation or solving. Density and beta "
        "are fixed. Reduced argon model and assumed instrument; expected counts have no sampled "
        "noise and do not establish experimental accuracy.",
    )
    branches = table(
        t("全部29条源谱线", "All 29 source branches"),
        ("Transition ID", "λ_air / nm", "Radiance / W m⁻² sr⁻¹"),
        [
            [r["transition_id"], r["wavelength_nm"], r["line_radiance_W_m2_sr"]]
            for r in view["lines"]
        ],
    )
    provenance = table(
        t("保存产物身份", "Saved report identities"),
        ("Report", "SHA256"),
        [[k, v] for k, v in meta["identities"].items()],
    )
    composite_title = t(
        "原保存综合图（包含多组条件）", "Original composite figure (multiple cases)"
    )
    return (
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>'
        '<link rel="stylesheet" href="/nodes/app.css"></head><body>'
        f"<main><h1>{title}: Te={temperature} eV</h1><nav>{navigation}</nav><p>{warning}</p>"
        + table(t("当前条件", "Selected conditions"), ("Parameter", "Value"), parameters)
        + f"<figure>{plot}<figcaption>{plot_title} · {escape(policy)}</figcaption></figure>"
        + f"<details><summary>{composite_title}"
        f'</summary><img style="max-width:100%" src="/nodes/download/{view["report"]}--{figure}" '
        f'alt="{title}"></details>'
        + branches
        + provenance
        + "<p>source_review_status=unreviewed; scientific_execution_requested=false</p>"
        + f"<h2>{t('注册下载', 'Registered downloads')}</h2>{downloads}"
        + '<p><a href="/">平台首页 / Platform home</a> · '
        '<a href="/mixing/index.zh.html">4s mixing</a></p></main></body></html>'
    )
