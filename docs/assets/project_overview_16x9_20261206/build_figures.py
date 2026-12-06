"""Generate timeless, high-contrast 16:9 bilingual overview figures (ArSpecTwin style v2)."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
PROFILE = json.loads((HERE / "profile_16x9.json").read_text(encoding="utf-8"))
OUT = HERE / "figures"
NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)

W = float(PROFILE["layout"]["viewbox_width_pt"])
H = float(PROFILE["layout"]["viewbox_height_pt"])
PNG_W = int(PROFILE["layout"]["png_width_px"])
PNG_H = int(PROFILE["layout"]["png_height_px"])

Frag = tuple[str, str, float]


def el(parent: ET.Element, tag: str, role: str | None = None, **attrs: object) -> ET.Element:
    clean = {k.replace("_", "-"): str(v) for k, v in attrs.items()}
    if role:
        clean.update({k: str(v) for k, v in PROFILE["roles"][role].items()})
        clean["data-style-role"] = role
    return ET.SubElement(parent, f"{{{NS}}}{tag}", clean)


def new_canvas() -> ET.Element:
    w_mm = PROFILE["layout"]["width_mm"]
    h_mm = PROFILE["layout"]["height_mm"]
    root = ET.Element(
        f"{{{NS}}}svg",
        {
            "width": f"{w_mm}mm",
            "height": f"{h_mm}mm",
            "viewBox": f"0 0 {W:g} {H:g}",
            "data-style-profile": PROFILE["id"],
        },
    )
    el(root, "rect", "canvas", x=0, y=0, width=W, height=H)
    defs = el(root, "defs")
    for name, role in [("arrow", "arrowhead"), ("secondary-arrow", "secondary-arrowhead")]:
        marker = el(
            defs,
            "marker",
            id=name,
            viewBox="0 0 10 10",
            refX=8.5,
            refY=5,
            markerWidth=6.5,
            markerHeight=6.5,
            orient="auto",
        )
        el(marker, "path", role, d="M 0 1 L 9 5 L 0 9 Z")
    return root


def box(
    root: ET.Element,
    x: float,
    y: float,
    w: float,
    h: float,
    role: str = "node",
    rx: float = 4,
) -> ET.Element:
    return el(root, "rect", role, x=x, y=y, width=w, height=h, rx=rx, ry=rx)


def text(
    root: ET.Element,
    x: float,
    y: float,
    content: str,
    role: str = "body",
    anchor: str = "start",
) -> ET.Element:
    t = el(root, "text", role, x=x, y=y, text_anchor=anchor)
    t.text = content
    return t


def t_body(s: str) -> Frag:
    return (s, "body", 0.0)


def t_bold(s: str) -> Frag:
    return (s, "body-bold", 0.0)


def v(s: str) -> Frag:
    return (s, "math", 0.0)


def r(s: str) -> Frag:
    return (s, "roman", 0.0)


def sub(s: str, variable: bool = False) -> Frag:
    return (s, "math-script" if variable else "roman-script", 3.2)


def sup(s: str, variable: bool = False) -> Frag:
    return (s, "math-script" if variable else "roman-script", -5.0)


def rich(
    root: ET.Element,
    x: float,
    y: float,
    fragments: list[Frag],
    anchor: str = "start",
    base_role: str = "body",
) -> ET.Element:
    t = el(root, "text", base_role, x=x, y=y, text_anchor=anchor)
    prev = 0.0
    for s, role, offset in fragments:
        span = el(t, "tspan", role, dy=round(offset - prev, 3))
        span.text = s.replace(" ", "\u00a0")
        prev = offset
    if prev:
        el(t, "tspan", base_role, dy=round(-prev, 3))
    return t


def line(
    root: ET.Element, x1: float, y1: float, x2: float, y2: float, role: str = "axis"
) -> ET.Element:
    return el(root, "path", role, d=f"M {x1} {y1} L {x2} {y2}")


def arrow(
    root: ET.Element, x1: float, y1: float, x2: float, y2: float, secondary: bool = False
) -> ET.Element:
    return el(
        root,
        "path",
        "secondary-edge" if secondary else "edge",
        d=f"M {x1} {y1} L {x2} {y2}",
        marker_end="url(#secondary-arrow)" if secondary else "url(#arrow)",
    )


def poly_arrow(
    root: ET.Element, points: list[tuple[float, float]], secondary: bool = False
) -> ET.Element:
    cmds = [f"M {points[0][0]} {points[0][1]}"] + [f"L {px} {py}" for px, py in points[1:]]
    return el(
        root,
        "path",
        "secondary-edge" if secondary else "edge",
        d=" ".join(cmds),
        marker_end="url(#secondary-arrow)" if secondary else "url(#arrow)",
    )


def header(root: ET.Element, title_text: str, tag_text: str) -> None:
    text(root, 32, 38, title_text, role="title", anchor="start")
    text(root, 928, 38, tag_text, role="tag-blue", anchor="end")
    line(root, 32, 50, 928, 50, role="axis")


def footer_legend(
    root: ET.Element,
    primary_label: str,
    secondary_label: str,
    boundary_note: str,
) -> None:
    line(root, 32, 492, 928, 492, role="rule")
    arrow(root, 34, 515, 70, 515, secondary=False)
    text(root, 78, 519, primary_label, role="note")
    arrow(root, 276, 515, 312, 515, secondary=True)
    text(root, 320, 519, secondary_label, role="note")
    text(root, 928, 519, boundary_note, role="note", anchor="end")


def build_f1(zh: bool) -> ET.Element:
    """F1: Project positioning and three-domain capability overview."""
    root = new_canvas()
    header(
        root,
        "ArSpecTwin 项目定位与三域能力全景"
        if zh
        else "ArSpecTwin System Positioning & Capability Overview",
        "F1 · 系统全景" if zh else "F1 · System Overview",
    )

    text(root, 32, 74, "1. 可追溯输入" if zh else "1. Traceable Inputs", role="section")
    text(root, 268, 74, "2. 核心物理与诊断引擎" if zh else "2. Core Physics & Diagnostics", role="section")
    text(root, 696, 74, "3. 离线工作台与接口" if zh else "3. Offline Workbench", role="section")

    left_cards = [
        (
            "公开原子光谱库" if zh else "Atomic Database",
            "NIST ASD · 中性 Ar I" if zh else "NIST ASD · Neutral Ar I",
            "4p–4s 与宽波段多谱线" if zh else "4p–4s & broadband lines",
        ),
        (
            "电子碰撞截面库" if zh else "Cross-Sections",
            "LXCat Puech + NGFSRDW" if zh else "LXCat Puech + NGFSRDW",
            "基态 · 逐级 · 4s 混合" if zh else "Ground · Stepwise · Mixing",
        ),
        (
            "仪器与运行配置" if zh else "Instrument Configs",
            "版本化 YAML + 清单" if zh else "Versioned YAML + Manifests",
            "SHA-256 哈希强绑定" if zh else "SHA-256 hash-bound",
        ),
    ]
    for i, (c_title, c_sub, c_desc) in enumerate(left_cards):
        cy = 88 + i * 116
        box(root, 32, cy, 206, 98, "node")
        text(root, 46, cy + 28, c_title, role="body-bold")
        text(root, 46, cy + 54, c_sub, role="body")
        text(root, 46, cy + 78, c_desc, role="note")

    for cy in (137, 253, 369):
        arrow(root, 238, cy, 264, cy, secondary=False)

    box(root, 268, 88, 398, 330, "node-white")
    cards_c = [
        (
            282,
            102,
            "多层次正演模拟" if zh else "Forward Models",
            [
                "M1 窄波段玻尔兹曼" if zh else "M1 narrow-band Boltzmann",
                "宽波段中性 Ar I 全谱" if zh else "Broadband neutral Ar I",
                "M2 约化 CR 动力学" if zh else "M2 reduced CR kinetics",
            ],
        ),
        (
            474,
            102,
            "仪器数字孪生" if zh else "Instrument Twin",
            [
                "相对响应 · ILSF 卷积" if zh else "Response · ILSF conv.",
                "像素分箱 · 曝光缩放" if zh else "Pixel binning · Exposure",
                "散粒/读出噪声 · ADC" if zh else "Shot/read noise · ADC",
            ],
        ),
        (
            282,
            262,
            "反演与可辨识性" if zh else "Inversion & Fisher",
            [
                "计数域有界 WLS / 多起点" if zh else "Bounded WLS / multistart",
                "Fisher 秩 · 条件数 · 下界" if zh else "Fisher rank · cond. · CRLB",
                "残差与补偿方向归账" if zh else "Residual & coupling audit",
            ],
        ),
        (
            474,
            262,
            "证据链与防篡改" if zh else "Provenance & Audit",
            [
                "统一 RunSpec 与备份" if zh else "Unified RunSpec & backup",
                "独立 /validate 篡改拒绝" if zh else "/validate tamper rejection",
                "缺产物显式阻断 · 零伪造" if zh else "Blocked / 409 · Zero fakes",
            ],
        ),
    ]
    for cx, cy, ct, lines in cards_c:
        box(root, cx, cy, 178, 142, "node-blue")
        text(root, cx + 12, cy + 28, ct, role="body-bold")
        line(root, cx + 12, cy + 38, cx + 166, cy + 38, role="rule")
        for idx, ln in enumerate(lines):
            text(root, cx + 12, cy + 62 + idx * 28, ln, role="body")

    arrow(root, 666, 152, 692, 152, secondary=False)
    arrow(root, 666, 268, 692, 268, secondary=False)
    arrow(root, 666, 368, 692, 368, secondary=True)

    box(root, 696, 88, 232, 126, "node-blue")
    text(root, 710, 114, "离线全栈工作台" if zh else "Offline Web Workbench", role="body-bold")
    text(root, 710, 140, "FastAPI + React（无 CDN）" if zh else "FastAPI + React (No CDN)", role="body")
    text(root, 710, 166, "正演 · 反演 · 诊断浏览" if zh else "Forward · Fit · Diagnostics", role="body")
    text(root, 710, 192, "历史门户统一安全托管" if zh else "Unified legacy portals", role="note")

    box(root, 696, 228, 232, 82, "node")
    text(root, 710, 254, "命令行与质量门" if zh else "CLI & Quality Gate", role="body-bold")
    text(root, 710, 282, "arspec CLI · arspec-verify" if zh else "arspec CLI · arspec-verify", role="body")

    box(root, 696, 324, 232, 94, "node-orange")
    text(root, 710, 350, "EXP-AR 实验接口" if zh else "EXP-AR Lab Gate", role="tag-orange")
    text(root, 710, 376, "六类 SI 标定只读契约" if zh else "Six SI calibration tables", role="body")
    text(root, 710, 400, "人机分离 · 模拟/实测隔离" if zh else "Human sign-off · Isolated", role="note")

    box(root, 32, 434, 896, 42, "node-orange")
    text(root, 48, 460, "核心原则：" if zh else "Core Principle:", role="tag-orange")
    text(
        root,
        122 if zh else 156,
        460,
        "物理模型、数据来源、仪器响应与实验验证严格分离——不以模拟结果替代实测标定"
        if zh
        else "Physics, provenance, instrument response & lab validation strictly decoupled—simulations never replace calibration",
        role="body",
    )

    footer_legend(
        root,
        "主模拟与分析链路" if zh else "Primary simulation path",
        "实验隔离与审批边界" if zh else "Experiment isolation gate",
        "离线可复现科研软件架构" if zh else "Offline reproducible scientific architecture",
    )
    return root


def build_f2(zh: bool) -> ET.Element:
    """F2: Software layered architecture and module boundaries."""
    root = new_canvas()
    header(
        root,
        "ArSpecTwin 软件分层架构与模块边界"
        if zh
        else "ArSpecTwin Software Architecture & Module Boundaries",
        "F2 · 软件架构" if zh else "F2 · Software Architecture",
    )

    text(
        root,
        32,
        74,
        "核心计算库 src/arspectwin" if zh else "Core Library src/arspectwin",
        role="section",
    )
    text(
        root,
        604,
        74,
        "全栈薄适配层与质量门禁" if zh else "Full-Stack Thin Adapters & Gates",
        role="section",
    )

    box(root, 32, 88, 542, 386, "node-white")

    # Leaf layers
    box(root, 46, 102, 250, 74, "node-blue")
    text(root, 58, 125, "L0 数据与清单" if zh else "L0 Data & Manifests", role="body-bold")
    text(root, 284, 125, "叶子" if zh else "Leaf", role="tag-blue", anchor="end")
    text(root, 58, 152, "atomic · schemas · SHA-256" if zh else "atomic · schemas · SHA-256", role="body")

    box(root, 310, 102, 250, 74, "node-blue")
    text(root, 322, 125, "L2 / L3 源谱与传输" if zh else "L2 / L3 Spectra & Transfer", role="body-bold")
    text(root, 548, 125, "叶子" if zh else "Leaf", role="tag-blue", anchor="end")
    rich(
        root,
        322,
        152,
        [t_body("spectra · 介质契约 · 显式 " if zh else "spectra · medium · explicit "), v("τ")],
    )

    # Pipelines
    box(root, 46, 190, 514, 200, "node")
    text(
        root,
        58,
        214,
        "L1 / L4 / L5 / L6 科研流水线" if zh else "L1 / L4 / L5 / L6 Scientific Pipelines",
        role="body-bold",
    )
    text(
        root,
        548,
        214,
        "单文件无环" if zh else "Acyclic Files",
        role="tag-blue",
        anchor="end",
    )

    sub_layers = [
        (
            58,
            228,
            "L1 动力学 · kinetics" if zh else "L1 Kinetics · kinetics",
            "CR 拓扑 · 速率平均 · 稳态求解" if zh else "CR topology · Rates · Steady solve",
        ),
        (
            312,
            228,
            "L4 仪器与实验 · instrument" if zh else "L4 Instrument · experiment",
            "通用光谱仪 · 扫描 · EXP-AR" if zh else "Spectrometer · Scan · EXP-AR",
        ),
        (
            58,
            310,
            "L5 反演与诊断 · infer" if zh else "L5 Inversion · identifiability",
            "有界 WLS · Fisher · 受控辅助" if zh else "Bounded WLS · Fisher · ML",
        ),
        (
            312,
            310,
            "L6 编排与平台 · platform" if zh else "L6 Workflows · platform",
            "RunSpec · datasets · CLI" if zh else "RunSpec · datasets · CLI",
        ),
    ]
    for sx, sy, st, sd in sub_layers:
        box(root, sx, sy, 236, 68, "node-white")
        text(root, sx + 12, sy + 27, st, role="body-bold")
        text(root, sx + 12, sy + 52, sd, role="note")

    # Gates & Review
    box(root, 46, 404, 514, 56, "node-orange")
    text(root, 58, 428, "单向门禁与审查 · gates · review" if zh else "One-Way Gates · gates · review", role="tag-orange")
    text(
        root,
        58,
        448,
        "只向下依赖 · 人机分离审批 · 禁止自动晋级" if zh else "Downward deps only · Human sign-off · No auto-promotion",
        role="body",
    )

    arrow(root, 574, 152, 600, 152, secondary=False)
    arrow(root, 574, 286, 600, 286, secondary=False)
    arrow(root, 574, 380, 600, 380, secondary=True)

    # Right column
    box(root, 604, 88, 324, 108, "node-blue")
    text(root, 618, 114, "backend/ · FastAPI 薄适配" if zh else "backend/ · FastAPI Adapter", role="body-bold")
    text(root, 618, 140, "类型化 REST · 路径脱敏 · 同源托管" if zh else "Typed REST · Sanitized paths · Hosting", role="body")
    text(root, 618, 168, "硬约束：委托核心库，不重算科学量" if zh else "Hard rule: delegates to core; zero recompute", role="tag-blue")

    arrow(root, 766, 196, 766, 212, secondary=False)

    box(root, 604, 214, 324, 104, "node-blue")
    text(root, 618, 240, "frontend/ · React + TS + Vite" if zh else "frontend/ · React + TS + Vite", role="body-bold")
    text(root, 618, 266, "离线工作台 · 无 CDN · 分组导航" if zh else "Offline workbench · Zero CDN · Grouped UI", role="body")
    text(root, 618, 294, "硬约束：不对后端数组二次科学聚合" if zh else "Hard rule: no client-side scientific agg.", role="tag-blue")

    box(root, 604, 332, 324, 68, "node-orange")
    text(root, 618, 356, "workflows/ · 遗留门户回退" if zh else "workflows/ · Legacy Portals", role="tag-orange")
    text(root, 618, 382, "白名单无 shell 启动 · loopback iframe" if zh else "Allowlisted launch · loopback CSP iframe", role="body")

    box(root, 604, 412, 324, 62, "node")
    text(root, 618, 436, "质量门禁 · arspec-verify" if zh else "Quality Gate · arspec-verify", role="body-bold")
    text(root, 618, 460, "ruff · mypy strict · pytest · build" if zh else "ruff · mypy strict · pytest · build", role="body")

    footer_legend(
        root,
        "生产委托与同源托管" if zh else "Production delegation & hosting",
        "门禁隔离与遗留回退" if zh else "Gates & legacy fallback",
        "数值核与界面严格解耦" if zh else "Numerics strictly decoupled from UI",
    )
    return root


def build_f3(zh: bool) -> ET.Element:
    """F3: Forward physics chains and general spectrometer digital twin."""
    root = new_canvas()
    header(
        root,
        "ArSpecTwin 物理正演多路径与通用光谱仪数字孪生"
        if zh
        else "ArSpecTwin Forward Physics Chains & Spectrometer Digital Twin",
        "F3 · 物理正演链" if zh else "F3 · Forward Physics",
    )

    text(root, 32, 74, "公开输入" if zh else "Public Inputs", role="section")
    text(root, 248, 74, "布居模型与薄极限源谱（三条并行路径）" if zh else "Population & Thin-Limit Source Spectrum", role="section")
    text(root, 594, 74, "传输与介质" if zh else "Transfer & Medium", role="section-orange")
    text(root, 754, 74, "通用光谱仪数字孪生" if zh else "Spectrometer Twin", role="section")

    # Track 1
    y1, h1 = 88, 114
    box(root, 32, y1, 190, h1, "node")
    text(root, 44, y1 + 26, "① M1 静态快照" if zh else "1. M1 Snapshot", role="body-bold")
    text(root, 44, y1 + 52, "NIST ASD · 4p → 4s" if zh else "NIST ASD · 4p → 4s", role="body")
    rich(root, 44, y1 + 80, [v("T"), sub("exc"), r(", "), v("N"), sub("upper"), r(", "), v("σ"), sub("G"), r(", "), v("γ"), sub("L")])

    arrow(root, 222, y1 + h1 / 2, 244, y1 + h1 / 2)

    box(root, 248, y1, 314, h1, "node-blue")
    text(root, 262, y1 + 26, "M1 玻尔兹曼薄谱（12 线）" if zh else "M1 Boltzmann Thin-Limit (12 Lines)", role="body-bold")
    rich(
        root,
        262,
        y1 + 56,
        [v("N"), sub("u", True), r(" ∝ "), v("g"), sub("u", True), r(" exp(−"), v("E"), sub("u", True), r(" / "), v("k"), sub("B"), v("T"), sub("exc"), r(")")],
    )
    rich(
        root,
        262,
        y1 + 88,
        [v("I"), sub("ul", True), r(" = "), v("N"), sub("u", True), v("A"), sub("ul", True), r("Δ"), v("E"), r(" / (4π)  [W m"), sup("−2"), r(" sr"), sup("−1"), r("]")],
    )

    # Track 2
    y2, h2 = 216, 118
    box(root, 32, y2, 190, h2, "node")
    text(root, 44, y2 + 26, "② 宽波段 Ar I 线表" if zh else "2. Broadband Ar I", role="body-bold")
    text(root, 44, y2 + 52, "200–1100 nm · 332 线" if zh else "200–1100 nm · 332 lines", role="body")
    rich(root, 44, y2 + 80, [v("T"), sub("exc"), r(", "), v("n"), sub("Ar"), r(", "), v("L"), r(", "), v("T"), sub("g"), r(", "), v("γ"), sub("L")])

    arrow(root, 222, y2 + h2 / 2, 244, y2 + h2 / 2)

    box(root, 248, y2, 314, h2, "node-blue")
    text(root, 262, y2 + 26, "截断配分函数 + 热多普勒展宽" if zh else "Truncated Partition & Thermal Doppler", role="body-bold")
    rich(
        root,
        262,
        y2 + 56,
        [v("Z"), sub("trunc"), r("("), v("T"), sub("exc"), r(") = "), v("g"), sub("0"), r(" + Σ "), v("g"), sub("i", True), r(" exp(−"), v("E"), sub("i", True), r(" / "), v("k"), sub("B"), v("T"), sub("exc"), r(")")],
    )
    rich(
        root,
        262,
        y2 + 88,
        [v("σ"), sub("D"), r("("), v("λ"), sub("0"), r(") = "), v("λ"), sub("0"), r(" [ "), v("k"), sub("B"), v("T"), sub("g"), r(" / ("), v("m"), sub("Ar"), v("c"), sup("2"), r(") ]"), sup("1/2")],
    )

    # Track 3
    y3, h3 = 348, 124
    box(root, 32, y3, 190, h3, "node")
    text(root, 44, y3 + 26, "③ M2 截面与原子库" if zh else "3. M2 Cross-Sections", role="body-bold")
    text(root, 44, y3 + 52, "NIST + Puech + NGFSRDW" if zh else "NIST + Puech + NGFSRDW", role="note")
    rich(root, 44, y3 + 78, [v("T"), sub("e"), r(", "), v("n"), sub("e"), r(", "), v("n"), sub("Ar"), r(", "), v("L")])
    rich(root, 44, y3 + 104, [v("β"), sub("1s4"), r(", "), v("β"), sub("1s2")])

    arrow(root, 222, y3 + h3 / 2, 244, y3 + h3 / 2)

    box(root, 248, y3, 314, h3, "node-blue")
    text(root, 262, y3 + 26, "15 态 139 过程约化 CR（29 线）" if zh else "15-State, 139-Process CR (29 Lines)", role="body-bold")
    rich(
        root,
        262,
        y3 + 58,
        [v("k"), sub("ij", True), r("("), v("T"), sub("e"), r(") = ∫ "), v("σ"), sub("ij", True), r("("), v("E"), r(") "), v("v"), r("("), v("E"), r(") "), v("f"), sub("e"), r("("), v("E"), r(") d"), v("E")],
    )
    rich(
        root,
        262,
        y3 + 92,
        [v("M"), r(" "), v("f"), r(" = 0,   Σ "), v("f"), sub("i", True), r(" = 1")],
    )

    # Bus
    bus_x = 578
    line(root, 562, y1 + h1 / 2, bus_x, y1 + h1 / 2, role="edge")
    line(root, 562, y2 + h2 / 2, bus_x, y2 + h2 / 2, role="edge")
    line(root, 562, y3 + h3 / 2, bus_x, y3 + h3 / 2, role="edge")
    line(root, bus_x, y1 + h1 / 2, bus_x, y3 + h3 / 2, role="edge")

    arrow(root, bus_x, 168, 594, 168, secondary=False)
    arrow(root, bus_x, 354, 594, 354, secondary=True)

    # Middle column
    box(root, 594, 88, 134, 166, "node-white")
    text(root, 604, 114, "源谱介质契约" if zh else "Spectrum Contract", role="body-bold")
    rich(root, 604, 144, [v("I"), sub("λ", True), r("("), v("λ"), r(")")])
    text(root, 604, 172, "真空 / 空气介质" if zh else "Vacuum / air medium", role="body")
    text(root, 604, 198, "能量 / 光子约定" if zh else "Energy / photon conv.", role="body")
    rich(root, 604, 226, [t_body("薄极限 " if zh else "Thin "), v("τ"), r(" = 0")])

    box(root, 594, 270, 134, 202, "node-orange")
    text(root, 604, 296, "L3 均匀平板传输" if zh else "L3 Uniform Slab", role="tag-orange")
    text(root, 604, 318, "可选显式原语" if zh else "Explicit primitive", role="note")
    rich(root, 604, 350, [v("I"), sub("out"), r(" = "), v("I"), sub("in"), r(" e"), sup("−τ")])
    rich(root, 604, 376, [r("+ "), v("I"), sub("thin"), r("(1−e"), sup("−τ"), r(")/"), v("τ")])
    rich(root, 604, 412, [t_body("显式 " if zh else "Explicit "), v("τ"), t_body(" 输入" if zh else " input")])
    rich(root, 604, 442, [t_body("逃逸 " if zh else "Escape "), v("β"), r(" ≠ "), v("τ")])

    arrow(root, 728, 168, 750, 168, secondary=False)
    poly_arrow(root, [(728, 354), (739, 354), (739, 198), (750, 198)], secondary=True)

    # Right column
    box(root, 754, 88, 174, 384, "node-white")
    steps = [
        ("1. 相对光谱响应" if zh else "1. Spectral Response", "resp"),
        ("2. 仪器线型卷积" if zh else "2. ILSF Convolution", "Gaussian / Voigt"),
        ("3. 像素分箱积分" if zh else "3. Pixel Binning", "bin"),
        ("4. 曝光与噪声" if zh else "4. Exposure & Noise", "暗计数 · 噪声 · ADC" if zh else "Dark · Noise · ADC"),
    ]
    sy, sh, gap = 102, 66, 18
    for idx, (st_title, st_sub) in enumerate(steps):
        cy = sy + idx * (sh + gap)
        box(root, 766, cy, 150, sh, "node-blue" if idx < 3 else "node")
        text(root, 776, cy + 25, st_title, role="body-bold")
        if st_sub == "resp":
            rich(root, 776, cy + 50, [v("R"), r("("), v("λ"), r(")"), t_body(" 调制" if zh else " scaling")])
        elif st_sub == "bin":
            rich(root, 776, cy + 50, [t_body("期望计数 " if zh else "Expected "), v("μ"), sub("p", True)])
        else:
            text(root, 776, cy + 50, st_sub, role="body")
        if idx < 3:
            arrow(root, 841, cy + sh, 841, cy + sh + gap - 2, secondary=False)

    line(root, 766, 434, 916, 434, role="rule")
    text(root, 841, 456, "CSV · NPZ · SHA-256", role="tag-blue", anchor="middle")

    footer_legend(
        root,
        "薄极限正演主路径" if zh else "Thin-limit forward path",
        "显式传输与边界路径" if zh else "Explicit transfer / boundary",
        "源谱 · 像素积分 · 期望计数 · 含噪样本分层保存"
        if zh
        else "Source radiance, pixel integrals, expected & noisy counts saved separately",
    )
    return root


def build_f4(zh: bool) -> ET.Element:
    """F4: Noisy inversion and Fisher identifiability diagnostic loop."""
    root = new_canvas()
    header(
        root,
        "ArSpecTwin 含噪参数反演与可辨识性诊断闭环"
        if zh
        else "ArSpecTwin Noisy Parameter Inversion & Identifiability Loop",
        "F4 · 反演与可辨识性" if zh else "F4 · Inversion & Identifiability",
    )

    text(
        root,
        32,
        74,
        "计数域有界反演流程" if zh else "Count-Domain Bounded Inversion Pipeline",
        role="section",
    )

    top_steps = [
        (32, "1. 含噪计数谱" if zh else "1. Noisy Counts", "散粒/读出噪声" if zh else "Shot & read noise", "ADC 饱和" if zh else "ADC saturation"),
        (262, "2. 有效拟合掩膜" if zh else "2. Valid Fit Mask", "剔除饱和与无效" if zh else "Mask saturated", "逐像素方差权重" if zh else "Per-pixel weights"),
        (492, "3. 计数前向算子" if zh else "3. Forward Operator", "解析 Gaussian ILSF" if zh else "Analytic Gaussian", "全拟合 / 消融" if zh else "Full fit / ablation"),
        (722, "4. 有界 WLS 优化" if zh else "4. Bounded WLS", "显式边界与预算" if zh else "Bounds & budget", "保留失败尝试" if zh else "Failed attempts log"),
    ]
    for idx, (tx, tt, l1, l2) in enumerate(top_steps):
        box(root, tx, 88, 206, 102, "node-blue" if idx in (2, 3) else "node")
        text(root, tx + 14, 114, tt, role="body-bold")
        text(root, tx + 14, 144, l1, role="body")
        text(root, tx + 14, 170, l2, role="body")
        if idx < 3:
            arrow(root, tx + 206, 139, tx + 226, 139, secondary=False)

    poly_arrow(root, [(825, 190), (825, 216), (248, 216), (248, 238)], secondary=False)
    arrow(root, 825, 190, 825, 238, secondary=False)

    # Wing A
    box(root, 32, 242, 436, 194, "node-white")
    text(root, 48, 268, "诊断翼 A · 拟合残差与物理归账" if zh else "Wing A · Residual & Mechanism Audit", role="section")
    line(root, 48, 280, 452, 280, role="rule")

    box(root, 48, 294, 194, 126, "node")
    text(root, 60, 318, "参数恢复与残差" if zh else "Recovery & Residuals", role="body-bold")
    rich(root, 60, 348, [v("T"), sub("exc"), r(",  "), v("N"), sub("upper"), r(",  "), v("σ"), sub("G")])
    text(root, 60, 376, "观测 vs 拟合曲线" if zh else "Obs. vs. fitted curve", role="body")
    text(root, 60, 402, "有符号像素残差" if zh else "Signed pixel residuals", role="body")

    box(root, 258, 294, 194, 126, "node")
    text(root, 270, 318, "窗口与供体归账" if zh else "Window & Donor Audit", role="body-bold")
    text(root, 270, 348, "750 / 811 nm 窗口" if zh else "750 / 811 nm windows", role="body")
    text(root, 270, 376, "谱线 → 上能级 → 供体" if zh else "Line → Level → Donor", role="body")
    text(root, 270, 402, "固定 vs 自由亮度对照" if zh else "Fixed vs. free scale", role="body")

    # Wing B
    box(root, 492, 242, 436, 194, "node-blue")
    text(root, 508, 268, "诊断翼 B · Fisher 局部可辨识性" if zh else "Wing B · Fisher Identifiability", role="section")
    line(root, 508, 280, 912, 280, role="rule")

    rich(
        root,
        508,
        306,
        [t_bold("Fisher 矩阵：" if zh else "Fisher matrix: "), v("F"), r(" = "), v("J"), sup("T"), r(" "), v("Σ"), sup("−1"), r(" "), v("J")],
    )

    kpis = [
        (508, "秩与条件数" if zh else "Rank & Cond.", [r("rank("), v("F"), r("), "), v("κ"), r("("), v("F"), r(")")], "病态方向诊断" if zh else "Ill-posedness"),
        (646, "温度下界" if zh else "Temp. Bound", [v("σ"), r("[ln "), v("T"), sub("exc"), r("]")], "Cramér–Rao 下界" if zh else "Cramér–Rao"),
        (784, "相关矩阵" if zh else "Correlation", [r("corr("), v("θ"), sub("i", True), r(", "), v("θ"), sub("j", True), r(")")], "参数补偿耦合" if zh else "Coupling"),
    ]
    for kx, kt, kformula, kdesc in kpis:
        box(root, kx, 322, 128, 98, "node-white")
        text(root, kx + 10, 344, kt, role="body-bold")
        rich(root, kx + 10, 376, kformula)
        text(root, kx + 10, 404, kdesc, role="note")

    poly_arrow(root, [(710, 436), (710, 464), (18, 464), (18, 139), (30, 139)], secondary=True)
    box(root, 322, 449, 316, 30, "node-orange")
    text(
        root,
        480,
        469,
        "反馈优化波段、分辨率、线集与曝光" if zh else "Feeds back to band, resolution & exposure",
        role="tag-orange",
        anchor="middle",
    )

    footer_legend(
        root,
        "反演求解与诊断路径" if zh else "Inversion & diagnostics path",
        "实验/仪器设计反馈环" if zh else "Design feedback loop",
        "局部 Fisher 诊断不保证全局唯一性" if zh else "Local Fisher analysis does not prove global uniqueness",
    )
    return root


def build_f5(zh: bool) -> ET.Element:
    """F5: Traceability, data contracts, and experimental gate."""
    root = new_canvas()
    header(
        root,
        "ArSpecTwin 可追溯性、数据契约与实验隔离门禁"
        if zh
        else "ArSpecTwin Provenance, Data Contracts & Experiment Gate",
        "F5 · 可追溯与门禁" if zh else "F5 · Provenance & Gate",
    )

    text(root, 32, 74, "防静默错误三道闸门" if zh else "Three Anti-Silent-Failure Gates", role="section")
    text(root, 594, 74, "真实实验隔离区（EXP-AR）" if zh else "Isolated Lab Interface (EXP-AR)", role="section-orange")

    gates = [
        (
            88,
            "闸门 1 · 原始数据与行尾哈希绑定" if zh else "Gate 1 · Raw Data & Hash Binding",
            "原始文件与清单 SHA-256 强校验 · 冻结行尾（* -text）"
            if zh
            else "Raw files & manifests SHA-256 checked · Frozen line endings",
            "缺失或哈希失配 → 计算启动前拒绝" if zh else "Missing or mismatch → Rejected before compute",
        ),
        (
            218,
            "闸门 2 · 产物复验与路径防护" if zh else "Gate 2 · Artifact Audit & Path Safety",
            "独立 /validate 逐文件重算哈希 · 单字节篡改即拒"
            if zh
            else "Independent /validate hash audit · 1-byte tamper rejected",
            "受限运行目录 · API 仅返回脱敏相对路径" if zh else "Confined runs/ root · Sanitized relative paths only",
        ),
        (
            348,
            "闸门 3 · 缺失即阻断，零伪造契约" if zh else "Gate 3 · Explicit Blocked / Zero Fakes",
            "缺数据明确标为不可用并附相对路径缺失清单（409）"
            if zh
            else "Missing data returns unavailable + missing list (409)",
            "硬红线：绝不返回零数组或空曲线冒充结果" if zh else "Hard rule: never return zero arrays or empty curves",
        ),
    ]
    for idx, (gy, gt, l1, l2) in enumerate(gates):
        box(root, 32, gy, 530, 112, "node-blue" if idx < 2 else "node")
        text(root, 48, gy + 28, gt, role="body-bold")
        text(root, 48, gy + 58, l1, role="body")
        text(root, 48, gy + 86, l2, role="tag-blue" if idx < 2 else "body-bold")
        if idx < 2:
            arrow(root, 297, gy + 112, 297, gy + 126, secondary=False)

    line(root, 578, 88, 578, 466, role="secondary-edge")

    box(root, 594, 88, 334, 372, "node-orange")
    text(root, 610, 114, "EXP-AR 标定与观测契约" if zh else "EXP-AR Calibration Contract", role="tag-orange")

    exp_blocks = [
        (132, "1. 六类 SI 标定表" if zh else "1. Six SI Calibration Tables", "波长 · 响应 · ILSF · 暗场 · 线性度 · 杂散光" if zh else "Wavelength · Response · ILSF · Dark · Lin. · Stray"),
        (212, "2. 只读接收校验" if zh else "2. Read-Only Intake Audit", "限定相对路径干跑核查，不写回源文件" if zh else "Repo-relative dry-run check; never mutates raw"),
        (292, "3. 人机分离审批" if zh else "3. Human–Machine Sign-Off", "机器出核查包 · 人工签署物理批准" if zh else "Machine packet · Human physical sign-off"),
        (372, "4. 模拟 / 实测隔离" if zh else "4. Sim / Lab Isolation", "模拟反演永不自动标为实测验证" if zh else "Simulations never auto-labeled as lab validation"),
    ]
    for ey, et, ed in exp_blocks:
        box(root, 610, ey, 302, 68, "node-white")
        text(root, 622, ey + 26, et, role="body-bold")
        text(root, 622, ey + 52, ed, role="note")

    footer_legend(
        root,
        "确定性哈希校验链" if zh else "Deterministic hash chain",
        "模拟与实测接口隔离" if zh else "Simulation / lab isolation",
        "完整状态码契约见 docs/backend_error_codes.zh.md" if zh else "Status contract: docs/backend_error_codes.zh.md",
    )
    return root


def build_f6(zh: bool) -> ET.Element:
    """F6: Multi-tier physical modeling hierarchy and methodological boundaries."""
    root = new_canvas()
    header(
        root,
        "ArSpecTwin 多层次物理建模体系与方法论边界"
        if zh
        else "ArSpecTwin Multi-Tier Modeling Hierarchy & Methodological Scope",
        "F6 · 建模层次" if zh else "F6 · Modeling Hierarchy",
    )

    text(
        root,
        32,
        74,
        "由简到繁的五层光谱物理与实验闭环体系" if zh else "Five-Tier Spectral Physics & Validation Architecture",
        role="section",
    )

    line(root, 56, 108, 574, 108, role="edge")
    line(root, 574, 108, 904, 108, role="secondary-edge")

    tiers = [
        (
            32,
            True,
            "层次 1 · 窄波段" if zh else "Tier 1 · Reference",
            "M1 玻尔兹曼" if zh else "M1 Boltzmann",
            ["650–950 nm · 12 线" if zh else "650–950 nm · 12 lines", "解析 ILSF 与反演" if zh else "Analytic ILSF & fit", "基准与消融对照" if zh else "Benchmarks & ablation"],
        ),
        (
            214,
            True,
            "层次 2 · 宽波段" if zh else "Tier 2 · Broadband",
            "Ar I 全波段谱" if zh else "Broadband Ar I",
            ["200–1100 nm · 332 线" if zh else "200–1100 nm · 332 lines", "截断配分 · 热多普勒" if zh else "Partition · Doppler", "自适应非均匀网格" if zh else "Adaptive source grid"],
        ),
        (
            396,
            True,
            "层次 3 · 动力学" if zh else "Tier 3 · Reduced CR",
            "15 态约化 CR" if zh else "15-State CR",
            ["截面麦克斯韦平均" if zh else "Maxwell rate average", "详细平衡与稳态解" if zh else "Detailed balance", "供体与机制归账" if zh else "Donor budget audit"],
        ),
        (
            578,
            False,
            "层次 4 · 扩展物理" if zh else "Tier 4 · Extended",
            "多物种与输运" if zh else "Ions & Transfer",
            ["Ar II 离子线与电离" if zh else "Ar II & ionization", "压致 / 斯塔克展宽" if zh else "Pressure / Stark", "连续谱与自吸收 τ" if zh else "Continuum & τ"],
        ),
        (
            760,
            False,
            "层次 5 · 实验闭环" if zh else "Tier 5 · Lab Closure",
            "实测标定对账" if zh else "Calibrated Lab",
            ["真实光谱仪标定" if zh else "Real instrument cal.", "六类 SI 标定表" if zh else "Six SI cal. tables", "独立实测精度评价" if zh else "Independent audit"],
        ),
    ]

    for sx, core_tier, tag, stitle, bullets in tiers:
        cx = sx + 84
        el(root, "circle", "arrowhead" if core_tier else "secondary-arrowhead", cx=cx, cy=108, r=5.5)
        box(root, sx, 124, 168, 152, "node-blue" if core_tier else "node-orange")
        text(root, sx + 12, 146, tag, role="tag-blue" if core_tier else "tag-orange")
        text(root, sx + 12, 168, stitle, role="body-bold")
        line(root, sx + 12, 178, sx + 156, 178, role="rule")
        for bi, bl in enumerate(bullets):
            if "τ" in bl:
                prefix = bl.replace("τ", "")
                rich(root, sx + 12, 202 + bi * 26, [t_body(prefix), v("τ")])
            else:
                text(root, sx + 12, 202 + bi * 26, bl, role="body")

    # Bottom dual panels — concise high-contrast rules
    box(root, 32, 302, 438, 170, "node-white")
    text(root, 48, 328, "跨层统一科研工程原则" if zh else "Cross-Tier Engineering Principles", role="section")
    line(root, 48, 340, 454, 340, role="rule")
    principles = [
        "• 来源可追溯：原子、截面与仪器配置全部哈希绑定" if zh else "• Traceable inputs: atomic, section & instrument files hashed",
        "• 数值不妥协：不放宽容差、不跳过校验、不伪造数据" if zh else "• Numerical rigor: never relax tolerances or fake data",
        "• 公式显式化：每层明示来源、SI 单位与适用条件" if zh else "• Explicit physics: declare source, SI units & scope",
        "• 分层独立评：模型、仪器与反演结果分别验证" if zh else "• Independent audits: separate model, instrument & fit",
    ]
    for fi, pr in enumerate(principles):
        text(root, 48, 366 + fi * 28, pr, role="body")

    box(root, 490, 302, 438, 170, "node-orange")
    text(root, 506, 328, "显式物理假设与适用边界" if zh else "Explicit Physical Scope Boundaries", role="section-orange")
    line(root, 506, 340, 912, 340, role="rule")
    boundaries = [
        "• 玻尔兹曼布居仅为有效激发尺度，不证明 LTE / Saha" if zh else "• Boltzmann weights do not prove LTE or Saha balance",
        "• 约化 CR 限于中性 Ar I，不含完整电离与壁面输运" if zh else "• Reduced CR covers neutral Ar I without wall transport",
        "• 局部 Fisher 揭示参数耦合，不保证全局唯一解" if zh else "• Local Fisher exposes coupling, not global uniqueness",
        "• 候选外部截面须经兼容性人工审查方可接入" if zh else "• Candidate cross-sections require human review first",
    ]
    for bi, bd in enumerate(boundaries):
        text(root, 506, 366 + bi * 28, bd, role="body")

    footer_legend(
        root,
        "核心中性 Ar I 模拟与诊断层次" if zh else "Core neutral Ar I tiers",
        "扩展物理与实验闭环层次" if zh else "Extended physics & lab tiers",
        "各层共享统一数据契约、仪器模型与哈希校验" if zh else "Unified contracts, instrument model & hash audits",
    )
    return root


BUILDERS = {
    "f1": ("f1_system_overview", build_f1),
    "f2": ("f2_software_architecture", build_f2),
    "f3": ("f3_forward_physics_chains", build_f3),
    "f4": ("f4_inversion_identifiability", build_f4),
    "f5": ("f5_provenance_experiment_gate", build_f5),
    "f6": ("f6_modeling_hierarchy", build_f6),
}


def find_inkscape() -> str:
    found = shutil.which("inkscape")
    if found:
        return found
    fallback = Path(
        "C:/Users/15418/AppData/Local/Programs/Inkscape/PFiles64/Inkscape/bin/inkscape.com"
    )
    if fallback.exists():
        return str(fallback)
    raise FileNotFoundError("Inkscape executable not found on PATH or standard install path.")


def export_svg(svg_path: Path, inkscape: str) -> None:
    pdf_path = svg_path.with_suffix(".pdf")
    png_path = svg_path.with_suffix(".png")
    subprocess.run(
        [
            inkscape,
            str(svg_path),
            "--export-type=pdf",
            f"--export-filename={pdf_path}",
        ],
        check=True,
    )
    subprocess.run(
        [
            inkscape,
            str(svg_path),
            "--export-type=png",
            f"--export-width={PNG_W}",
            f"--export-height={PNG_H}",
            f"--export-filename={png_path}",
        ],
        check=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Build 16:9 ArSpecTwin overview figures.")
    parser.add_argument(
        "--only",
        nargs="*",
        default=list(BUILDERS.keys()),
        help="Subset of figure IDs to build (e.g. f3).",
    )
    parser.add_argument(
        "--no-export",
        action="store_true",
        help="Only write SVG files without calling Inkscape.",
    )
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    inkscape = "" if args.no_export else find_inkscape()

    for key in args.only:
        if key not in BUILDERS:
            raise SystemExit(f"Unknown figure id: {key}")
        stem, builder = BUILDERS[key]
        for lang, zh in [("zh", True), ("en", False)]:
            root = builder(zh)
            svg_path = OUT / f"{stem}_{lang}.svg"
            ET.indent(root, space="  ")
            svg_path.write_text(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                + ET.tostring(root, encoding="unicode")
                + "\n",
                encoding="utf-8",
            )
            print(f"Wrote {svg_path.relative_to(HERE)}")
            if not args.no_export:
                export_svg(svg_path, inkscape)
                print(f"Exported PDF & {PNG_W}x{PNG_H} PNG for {stem}_{lang}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
