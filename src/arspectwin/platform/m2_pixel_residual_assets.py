"""Absolute signed residuals with consistent candidate colors and symmetric axes."""

from typing import Any

from arspectwin.platform.m2_mechanism_assets import table
from arspectwin.platform.m2_saved_mixing import POLICIES

COLORS = {2.25: "#24557a", 2.75: "#b85c28"}


def render(view: dict[str, Any], lang: str) -> str:
    if lang not in ("zh", "en") or view["policy"] not in POLICIES:
        raise ValueError("registered residual language/policy required")

    def t(zh: str, en: str) -> str:
        return zh if lang == "zh" else en

    residuals = view["pixel_residuals"]
    title = t("逐像素有符号残差", "Signed per-pixel residuals")
    explanation = t(
        "查询固定为2.5 eV；r=a(c−d)−(q−d)，正值表示候选偏高，负值表示偏低。"
        "d=0.02 counts不随a缩放；a直接复用保存值。蓝色2.25 eV，橙色2.75 eV。"
        "同一亮度方式在两政策、全谱与局部图间保持相同的对称纵轴；两种亮度方式的纵轴范围不同。"
        "图使用绝对counts/pixel，未归一化；局部图不改变全谱SSE。",
        "The query remains 2.5 eV. r=a(c−d)−(q−d): positive means candidate high, "
        "negative means low. "
        "Known dark d=0.02 counts is not scaled; a is read from saved scores. Blue:2.25eV; "
        "orange:2.75eV. Each mode shares a symmetric vertical range across policies, "
        "full and zoom views. "
        "Different modes have different ranges. Absolute counts/pixel, no normalization; "
        "zoom does not change full-spectrum SSE.",
    )
    page = f'<section id="pixel-residuals"><h2>{title}</h2><p>{explanation}</p>'
    for lower, upper in ((650.0, 1100.0), (745.0, 825.0)):
        page += f'<h3>{lower:g}–{upper:g} nm</h3><div class="policy-grid">'
        for mode in ("fixed", "profiled"):
            mode_name = (
                t("固定亮度", "Fixed brightness")
                if mode == "fixed"
                else t("允许亮度补偿", "Free brightness")
            )
            limit = residuals["symmetric_limits_counts"][mode] or 1.0
            caption = f"{mode_name} · {view['policy']} · ±{limit:.6g} counts/pixel"
            identifier = f"residual-{mode}-{lower:g}"
            svg = (
                f'<svg viewBox="0 0 1000 370" role="img" aria-labelledby="{identifier}">'
                f'<title id="{identifier}">{caption}</title>'
                '<path d="M75 45V305H975M75 175H975" fill="none" stroke="#788895"/>'
                f'<text x="4" y="50">+{limit:.5g}</text><text x="35" y="180">0</text>'
                f'<text x="4" y="305">−{limit:.5g}</text>'
                f'<text x="75" y="330">{lower:g}</text><text x="920" y="330">{upper:g}</text>'
                '<text x="430" y="360">λ_air / nm</text>'
            )
            for case in residuals["cases"]:
                if case["mode"] != mode:
                    continue
                color = COLORS[case["temperature_eV"]]
                points = " ".join(
                    f"{75 + 900 * (w - lower) / (upper - lower):.3f},{175 - 130 * r / limit:.3f}"
                    for w, r in zip(residuals["wavelength_nm"], case["residual"], strict=True)
                    if lower <= w <= upper
                )
                svg += (
                    f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1"/>'
                )
            svg += "</svg>"
            page += f"<figure>{svg}<figcaption>{caption}</figcaption></figure>"
        page += "</div>"
    page += table(
        t(
            "全谱数值核对与最大绝对偏差像素",
            "Full-spectrum checks and largest absolute residual pixel",
        ),
        (
            "Te / eV",
            t("方式", "Mode"),
            "a",
            "Saved SSE / counts²",
            "Reconstructed SSE / counts²",
            "Δcheck / counts²",
            "Peak λ / nm",
            "Signed counts",
        ),
        [
            [
                c["temperature_eV"],
                c["mode"],
                format(c["brightness_scale"], ".9g"),
                format(c["raw_sse"], ".17g"),
                format(c["reconstructed_sse"], ".17g"),
                format(c["sse_difference"], ".17g"),
                format(c["peak_wavelength_nm"], ".7g"),
                format(c["peak_signed_counts"], "+.8g"),
            ]
            for c in residuals["cases"]
        ],
    )
    return page + "</section>"
