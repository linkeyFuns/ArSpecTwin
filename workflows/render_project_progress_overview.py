"""Render the evidence-based ArSpecTwin project progress overview for group slides."""

from __future__ import annotations

from pathlib import Path

from matplotlib import rcParams
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.patches import FancyArrowPatch, Rectangle

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "reports" / "project_progress_overview_20260920"

FONT_REGULAR = FontProperties(fname=r"C:\Windows\Fonts\msyh.ttc")
FONT_BOLD = FontProperties(fname=r"C:\Windows\Fonts\msyhbd.ttc")

NAVY = "#17324D"
TEXT = "#243444"
MUTED = "#5F6F7F"
LINE = "#C8D1DA"
BACKGROUND = "#F7F9FB"
WHITE = "#FFFFFF"
GREEN = "#137A6F"
GREEN_SOFT = "#E6F3F0"
AMBER = "#B97312"
AMBER_SOFT = "#FFF1D7"
GRAY = "#73808C"
GRAY_SOFT = "#EDF1F4"
RED = "#9A3B3B"
RED_SOFT = "#FAEAEA"
BLUE_SOFT = "#E8F0F7"


def text(
    axis: Axes,
    x: float,
    y: float,
    value: str,
    *,
    size: float,
    color: str = TEXT,
    bold: bool = False,
    ha: str = "left",
    va: str = "center",
) -> None:
    axis.text(
        x,
        y,
        value,
        fontsize=size,
        color=color,
        fontproperties=FONT_BOLD if bold else FONT_REGULAR,
        ha=ha,
        va=va,
        linespacing=1.35,
    )


def evidence_box(
    axis: Axes,
    x: float,
    width: float,
    value: str,
    label: str,
) -> None:
    axis.add_patch(Rectangle((x, 0.817), width, 0.09, facecolor=WHITE, edgecolor=LINE, lw=0.8))
    text(axis, x + 0.014, 0.868, value, size=13.0, color=NAVY, bold=True)
    text(axis, x + 0.014, 0.836, label, size=7.8, color=MUTED)


def phase_box(
    axis: Axes,
    x: float,
    width: float,
    milestone: str,
    title: str,
    details: str,
    status: str,
    color: str,
    fill: str,
) -> None:
    y = 0.535
    height = 0.225
    axis.add_patch(Rectangle((x, y), width, height, facecolor=WHITE, edgecolor=LINE, lw=0.9))
    axis.add_patch(Rectangle(
        (x, y + height - 0.032), width, 0.032, facecolor=color, edgecolor="none"
    ))
    text(axis, x + 0.012, y + height - 0.057, milestone, size=8.1, color=color, bold=True)
    text(axis, x + 0.012, y + height - 0.091, title, size=10.0, color=NAVY, bold=True)
    text(axis, x + 0.012, y + 0.086, details, size=7.5, color=MUTED, va="center")
    axis.add_patch(Rectangle((x + 0.012, y + 0.019), width - 0.024, 0.041,
                             facecolor=fill, edgecolor="none"))
    text(axis, x + width / 2, y + 0.0395, status, size=7.4, color=color,
         bold=True, ha="center")


def gate_row(
    axis: Axes,
    y: float,
    gate: str,
    meaning: str,
    status: str,
    status_color: str,
    status_fill: str,
) -> None:
    axis.plot([0.046, 0.658], [y - 0.027, y - 0.027], color=LINE, lw=0.6)
    text(axis, 0.05, y, gate, size=8.4, color=NAVY, bold=True)
    text(axis, 0.142, y, meaning, size=7.4, color=TEXT)
    axis.add_patch(Rectangle((0.552, y - 0.017), 0.096, 0.034,
                             facecolor=status_fill, edgecolor="none"))
    text(axis, 0.60, y, status, size=7.0, color=status_color, bold=True, ha="center")


def render() -> tuple[Path, Path]:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    rcParams.update({"svg.fonttype": "none", "axes.unicode_minus": False})
    figure = Figure(figsize=(40 / 3, 7.5), dpi=192, facecolor=BACKGROUND)
    FigureCanvasAgg(figure)
    axis = figure.add_axes((0, 0, 1, 1))
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1)
    axis.axis("off")

    text(axis, 0.045, 0.958, "ArSpecTwin 项目整体进展", size=21, color=NAVY, bold=True)
    text(
        axis,
        0.045,
        0.923,
        "低温等离子体 OES 模拟与智能反演｜实验前代码准备版",
        size=9.2,
        color=MUTED,
    )
    axis.add_patch(Rectangle((0.84, 0.935), 0.115, 0.034, facecolor=BLUE_SOFT, edgecolor="none"))
    text(axis, 0.8975, 0.952, "仓库快照 2026-09-20", size=7.5, color=NAVY,
         bold=True, ha="center")

    evidence_box(axis, 0.045, 0.205, "340", "自动化测试通过；Ruff + strict mypy")
    evidence_box(axis, 0.258, 0.205, "12 线 · 90,001 → 2,048", "M1 源网格 → 通用仪器像素")
    evidence_box(axis, 0.471, 0.205, "54 条件 · 27 对", "M2 求解器 / 全链消融软件压力测试")
    evidence_box(axis, 0.684, 0.271, "128 样本 · 独立 holdout", "MAP、掩膜回放与可辨识性合成证据")

    text(axis, 0.045, 0.792, "月度路线与当前工作面", size=10.2, color=NAVY, bold=True)
    starts = [0.045, 0.201, 0.357, 0.513, 0.669, 0.825]
    width = 0.13
    phases = (
        (
            "M1", "数据契约与追溯", "Schema / SHA-256\n失败样本与来源记录",
            "工程完成", GREEN, GREEN_SOFT,
        ),
        (
            "M2–M3", "M0/M1 + 仪器孪生", "谱线、ILSF、像素积分\n逐线 / 曝光 / 多曝光",
            "合成闭环", GREEN, GREEN_SOFT,
        ),
        (
            "M4–M6", "M2 reduced-CR 正演", "15 态拓扑；过程开关\n消融、速率与像素敏感性",
            "软件完成 · 物理待审", AMBER, AMBER_SOFT,
        ),
        (
            "M7–M9", "反演与可辨识性", "多初值 MAP / holdout\nFisher、偏差、覆盖边界",
            "合成证据 · 实验未评估", AMBER, AMBER_SOFT,
        ),
        (
            "M10", "实验接入与冻结", "采集模板与读取接口就绪\n真实标定 / 原始谱未提供",
            "接口就绪 · 输入阻塞", AMBER, AMBER_SOFT,
        ),
        (
            "M11–M12", "盲测与论文复现", "一次性盲测、最终消融\n论文图表与发布包",
            "待启动", GRAY, GRAY_SOFT,
        ),
    )
    for index, (x, phase) in enumerate(zip(starts, phases, strict=True)):
        phase_box(axis, x, width, *phase)
        if index < len(starts) - 1:
            axis.add_patch(FancyArrowPatch(
                (x + width + 0.005, 0.647), (starts[index + 1] - 0.005, 0.647),
                arrowstyle="-|>", mutation_scale=9, color=GRAY, lw=0.9,
            ))

    boundary_x = 0.656
    axis.plot([boundary_x, boundary_x], [0.505, 0.78], color=AMBER, lw=1.2, ls=(0, (4, 3)))
    axis.add_patch(Rectangle((boundary_x - 0.083, 0.775), 0.166, 0.035,
                             facecolor=AMBER_SOFT, edgecolor="none"))
    text(axis, boundary_x, 0.7925, "当前：实验前代码已准备", size=7.3,
         color=AMBER, bold=True, ha="center")

    text(axis, 0.045, 0.475, "阶段门状态", size=10.2, color=NAVY, bold=True)
    axis.add_patch(Rectangle((0.045, 0.185), 0.613, 0.265, facecolor=WHITE, edgecolor=LINE, lw=0.8))
    gate_row(axis, 0.405, "G1 数据与 M1", "软件证据齐备；人工选线与实测标定待完成",
             "条件未闭合", AMBER, AMBER_SOFT)
    gate_row(axis, 0.347, "G2 M2 正演", "就绪审计 1/10 满足、9/10 阻塞；not_evaluated",
             "阻塞", RED, RED_SOFT)
    gate_row(axis, 0.289, "G3 反演可信度", "合成 holdout 已完成；实验 coverage 尚未评估",
             "未评估", AMBER, AMBER_SOFT)
    gate_row(axis, 0.231, "G4–G5 盲测/发布", "需先冻结数据、代码、指标并完成一次性盲测",
             "待启动", GRAY, GRAY_SOFT)

    text(axis, 0.69, 0.475, "下一关键路径｜依赖外部研究输入", size=10.2, color=NAVY, bold=True)
    axis.add_patch(Rectangle((0.685, 0.185), 0.27, 0.265, facecolor=WHITE, edgecolor=LINE, lw=0.8))
    dependencies = (
        ("01", "人工评审", "12 线选择 + M2 拓扑 / 过程映射"),
        ("02", "物理数据", "电子–Ar 截面 / 速率 + 4s 有效弛豫"),
        ("03", "仪器标定", "波长、ILSF、响应、暗场与电子学"),
        ("04", "实验数据", "原始谱 + EXP-AR 清单 + 操作工况"),
        ("05", "冻结盲测", "加权反演 → 覆盖评估 → 一次性盲测"),
    )
    for index, (number, title, detail) in enumerate(dependencies):
        y = 0.414 - index * 0.046
        axis.add_patch(Rectangle(
            (0.7, y - 0.014), 0.026, 0.028, facecolor=BLUE_SOFT, edgecolor="none"
        ))
        text(axis, 0.713, y, number, size=6.9, color=NAVY, bold=True, ha="center")
        text(axis, 0.738, y + 0.008, title, size=7.4, color=TEXT, bold=True)
        text(axis, 0.738, y - 0.011, detail, size=6.6, color=MUTED)

    axis.add_patch(Rectangle((0.045, 0.105), 0.91, 0.055, facecolor=RED_SOFT, edgecolor="none"))
    text(axis, 0.06, 0.1325, "科学边界", size=8.2, color=RED, bold=True)
    text(
        axis,
        0.143,
        0.1325,
        "软件完成 ≠ 物理模型获批 ≠ 实验验证；激发温度 T_exc ≠ 电子温度 T_e；"
        "通用仪器模型 ≠ 实测标定",
        size=7.6,
        color=RED,
    )
    text(
        axis,
        0.045,
        0.067,
        "证据来源：docs/progress.md、十二个月实施路线与已提交仓库记录；"
        "总行覆盖率最近一次测得为 87%，本检查点未重新计算。",
        size=6.8,
        color=MUTED,
    )
    text(axis, 0.955, 0.067, "ArSpecTwin｜组会进展图 v0.1", size=6.8,
         color=MUTED, ha="right")

    png_path = OUTPUT / "arspectwin-project-progress-20260920.png"
    svg_path = OUTPUT / "arspectwin-project-progress-20260920.svg"
    figure.savefig(png_path, dpi=192, facecolor=BACKGROUND)
    figure.savefig(svg_path, facecolor=BACKGROUND)
    svg_lines = svg_path.read_text(encoding="utf-8").splitlines()
    svg_path.write_text(
        "\n".join(line.rstrip() for line in svg_lines) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return png_path, svg_path


if __name__ == "__main__":
    render()
