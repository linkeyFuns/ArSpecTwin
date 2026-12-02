"""Bilingual saved-score comparison section for the existing direct-node pages."""

from html import escape
from typing import Any

from arspectwin.platform.m2_mechanism_assets import table
from arspectwin.platform.m2_saved_mixing import POLICIES
from arspectwin.platform.m2_saved_node_comparison import DOMAINS, EXPORTS, MODES


def render(view: dict[str, Any], lang: str) -> str:
    if lang not in ("zh", "en") or view["policy"] not in POLICIES:
        raise ValueError("registered comparison language/policy required")

    def t(zh: str, en: str) -> str:
        return zh if lang == "zh" else en

    title = t(
        "2.5 eV留出查询：亮度与温度排序", "2.5 eV holdout: brightness and temperature ranking"
    )
    introduction = t(
        "下方比较始终以保存的Te=2.5 eV谱为查询，与上方正在浏览的温度无关。"
        "候选为1、2、2.25、2.75、3、4、5 eV，不含查询自身。ne、β、仪器及阈值政策一致。",
        "The query below is always the saved Te=2.5 eV spectrum, independently of the node above. "
        "Candidates are1,2,2.25,2.75,3,4,5 eV; the query itself is excluded. Density, beta, "
        "instrument and onset policy match.",
    )
    method = t(
        "固定亮度令a=1；允许亮度补偿时，a取保存的非负最小二乘投影系数。"
        "像素比较先扣除共同暗计数0.02，再缩放信号，暗计数不随a变化。"
        "原始SSE为等权残差平方和，ΔSSE减同域同方式最低值；相对L2为残差范数/查询信号范数。"
        "线辐亮度域与像素域的SSE单位不同，分别比较。页面只读取已保存分数并做减法/百分比显示。",
        "Fixed brightness uses a=1. Free brightness uses the saved nonnegative least-squares "
        "projection. Pixel comparisons remove the common 0.02 dark counts before scaling "
        "the signal; "
        "dark counts are not scaled. Raw SSE is an unweighted residual sum of squares; delta SSE "
        "subtracts the within-domain/mode minimum. Relative L2 is residual norm/query-signal norm. "
        "Line-radiance and pixel SSE have different units and are compared separately. Only saved "
        "scores, subtraction and percentage display are used.",
    )
    content = (
        f'<section id="holdout"><h2>{title}</h2><p>{introduction}</p>'
        f"<p>{method}</p><p>{escape(view['policy'])}</p>"
    )
    winners = []
    for domain in DOMAINS:
        domain_name = (
            t("29线辐亮度", "29 line radiances")
            if domain == "line_radiance"
            else t("8192像素", "8192 detector pixels")
        )
        unit = "(W m⁻² sr⁻¹)²" if domain == "line_radiance" else "counts²"
        content += f'<h3>{domain_name} · SSE / {unit}</h3><div class="policy-grid">'
        for mode in MODES:
            group = next(g for g in view["groups"] if (g["domain"], g["mode"]) == (domain, mode))
            caption = (
                t("固定亮度", "Fixed brightness")
                if mode == "fixed"
                else t("允许亮度补偿", "Free brightness")
            )
            best = group["rows"][0]
            winners.append(
                [
                    domain_name,
                    caption,
                    best["temperature_eV"],
                    format(best["brightness_scale"], ".9g"),
                    format(100 * best["relative_l2"], ".6g"),
                ]
            )
            content += (
                "<article>"
                + table(
                    caption,
                    (
                        t("名次", "Rank"),
                        "Te / eV",
                        "a",
                        "SSE",
                        "ΔSSE",
                        t("相对L2 / %", "Relative L2 / %"),
                    ),
                    [
                        [
                            int(r["rank"]),
                            r["temperature_eV"],
                            format(r["brightness_scale"], ".9g"),
                            format(r["raw_sse"], ".17g"),
                            format(r["delta_sse"], ".17g"),
                            format(100 * r["relative_l2"], ".6g"),
                        ]
                        for r in group["rows"]
                    ],
                )
                + "</article>"
            )
        content += "</div>"
    summary = table(
        t("两种亮度假设的首位候选", "Best saved candidate under each brightness assumption"),
        (t("观测域", "Domain"), t("方式", "Mode"), "Te / eV", "a", "L2 / %"),
        winners,
    )
    caveat = t(
        "补偿a吸收了整体幅度差，剩余谱形因此可以偏好另一个节点。较低SSE不等于恢复了查询真值。"
        "这是看到原比较后设计的定向合成对照，不是独立盲测准确率、置信区间或实测精度。",
        "The scale a absorbs overall amplitude differences, allowing the remaining shape to favor "
        "another node. Lower SSE does not establish recovery of the query truth. "
        "This is a targeted "
        "synthetic comparison designed after the earlier result, not independent blind accuracy, "
        "a confidence interval or experimental precision.",
    )
    downloads = " · ".join(
        f'<a href="/node-comparison/download/{name}">{name}</a>' for name in EXPORTS
    )
    return (
        content.replace("<h3>", summary + "<h3>", 1)
        + f"<p>{caveat}</p>"
        + "<details><summary>"
        + t("保存比较图与原始比较数据", "Saved comparison plot and data")
        + '</summary><img style="max-width:100%" '
        'src="/node-comparison/download/local-holdout.png" '
        f'alt="{title}"><p>{downloads}</p></details></section>'
    )
