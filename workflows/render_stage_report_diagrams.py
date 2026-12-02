"""Render bilingual explanatory diagrams from existing artifact inventories, not physics."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.patches import FancyArrowPatch, Rectangle

from arspectwin.atomic import file_sha256

ROOT = Path(__file__).resolve().parents[1]
LEARNING = ROOT / "reports/pre_experiment_ar_i_m1_learning_dataset_v0.1.0"
MANIFEST = LEARNING / "m1-learning-dataset.manifest.json"
OUTPUT = ROOT / "reports/project_stage_report_diagrams_20261001_v1.1.1"
NAVY, INK, MUTED = "#17324d", "#243444", "#5f6f7f"
TEAL, AMBER, LINE = "#137a6f", "#b97312", "#c8d1da"
SOFT = "#f3f6f9"
FONTS = {
    "zh": FontProperties(fname="C:/Windows/Fonts/msyh.ttc"),
    "en": FontProperties(family="DejaVu Sans"),
}


def label(
    ax: Axes,
    x: float,
    y: float,
    value: str,
    language: str,
    *,
    size: float = 13,
    color: str = INK,
    ha: str = "left",
) -> None:
    ax.text(
        x,
        y,
        value,
        fontsize=size,
        color=color,
        ha=ha,
        va="center",
        fontproperties=FONTS[language],
        linespacing=1.5,
    )


def box(
    ax: Axes,
    x: float,
    y: float,
    width: float,
    height: float,
    title: str,
    body: str,
    language: str,
    *,
    accent: str = TEAL,
) -> None:
    ax.add_patch(Rectangle((x, y), width, height, facecolor=SOFT, edgecolor=LINE, lw=1))
    ax.add_patch(
        Rectangle((x, y + height - 0.007), width, 0.007, facecolor=accent, edgecolor="none")
    )
    label(ax, x + 0.014, y + height - 0.040, title, language, size=16, color=NAVY)
    label(ax, x + 0.014, y + height * 0.40, body, language)


def arrow(
    ax: Axes, start: tuple[float, float], end: tuple[float, float], *, future: bool = False
) -> None:
    ax.add_patch(
        FancyArrowPatch(
            start,
            end,
            arrowstyle="-|>",
            mutation_scale=15,
            lw=1.5,
            color=AMBER if future else MUTED,
            linestyle="--" if future else "-",
        )
    )


def canvas(title: str, subtitle: str, language: str) -> tuple[Figure, Axes]:
    fig = Figure(figsize=(15, 9), dpi=160)
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0.02, 0.03, 0.96, 0.94))
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.set_axis_off()
    label(ax, 0.02, 0.955, title, language, size=23, color=NAVY)
    label(ax, 0.02, 0.901, subtitle, language, size=12, color=MUTED)
    return fig, ax


def forward_map(language: str, p: dict) -> Figure:
    zh = language == "zh"
    fig, ax = canvas(
        "从物理参数到观测，再到可解释反演"
        if zh
        else "From physical parameters to interpretable inversion",
        "软件结构示意：非能级比例图；不提供新的物理结果"
        if zh
        else "Software schematic, not an energy-level scale or a new physical result",
        language,
    )
    entries = (
        [
            (
                "01  输入与布居",
                "原子快照、候选跃迁\nM1：激发温度与柱密度\n同上能级共用布居\nM2：条件性独立支线",
            ),
            (
                "02  本征辐射",
                "整线辐亮度：W m^-2 sr^-1\n谱密度：W m^-2 sr^-1 m^-1\n"
                "归一化线形 + 源背景\n尚未经过仪器",
            ),
            (
                "03  仪器正演",
                "响应 → ILSF → 像素积分\n曝光、换算、暗计数\n完整 CPU 参考\n输出线性期望计数",
            ),
            (
                "06  学习数据接口",
                "模拟真值为标签\n计数、掩码和曝光为输入\n按物理组隔离分区\n未训练学习模型",
            ),
            (
                "05  数值反演",
                "同一观测的无/弱先验\n三组预设初值\n保留失败、边界与尝试\n收敛不等于正确",
            ),
            (
                "04  观测与质量",
                "噪声、ADC、饱和状态\n完整记录与有效掩码\n理想参考独立保存\n不静默删除坏样本",
            ),
        ]
        if zh
        else [
            (
                "01  Inputs / populations",
                "Atomic snapshot and lines\nM1 excitation scale / column\n"
                "Shared upper-level populations\nM2: separate conditional branch",
            ),
            (
                "02  Intrinsic radiation",
                "Radiance: W m^-2 sr^-1\nDensity: W m^-2 sr^-1 m^-1\n"
                "Normalized profiles + continuum\nNo instrument applied yet",
            ),
            (
                "03  Instrument forward",
                "Response → ILSF → integration\nExposure, conversion and dark\n"
                "Full CPU reference\nLinear expected counts",
            ),
            (
                "06  Learning interface",
                "Configured truth is the label\nCounts, mask and exposure\n"
                "Physical-group split isolation\nNo learned model trained",
            ),
            (
                "05  Numerical inverse",
                "Same data: no / weak prior\nThree predefined starts\n"
                "Failures, bounds and attempts\nConvergence is not accuracy",
            ),
            (
                "04  Observations / QC",
                "Noise, ADC and saturation\nAll records and valid masks\n"
                "Separate ideal references\nNo silent failed-row deletion",
            ),
        ]
    )
    xs, ys, w, h = (0.02, 0.36, 0.70), (0.55, 0.18), 0.28, 0.27
    for index, (title, body) in enumerate(entries):
        box(ax, xs[index % 3], ys[index // 3], w, h, title, body, language)
    for y in (0.685,):
        arrow(ax, (0.305, y), (0.355, y))
        arrow(ax, (0.645, y), (0.695, y))
    arrow(ax, (0.84, 0.545), (0.84, 0.455))
    arrow(ax, (0.695, 0.315), (0.645, 0.315))
    arrow(ax, (0.355, 0.315), (0.305, 0.315))
    # A separate path makes clear that inverse estimates are never the labels.
    arrow(ax, (0.73, 0.175), (0.29, 0.175))
    label(
        ax,
        0.51,
        0.131,
        "观测直接供数据接口；标签不来自数值拟合"
        if zh
        else "Observations feed the interface directly; fits are not labels",
        language,
        size=12,
        ha="center",
        color=TEAL,
    )
    n = p["sample_count"]
    label(
        ax,
        0.02,
        0.05,
        f"当前数据：{n} 条记录；{p['feature_pixel_count']} 个候选特征像素；M1 条件模拟域"
        if zh
        else (
            f"Current bundle: {n} records; {p['feature_pixel_count']} candidate pixels; "
            "conditional M1 domain"
        ),
        language,
        size=12,
        color=MUTED,
    )
    return fig


def split_map(language: str, p: dict) -> Figure:
    zh = language == "zh"
    fig, ax = canvas(
        "数据独立性：先按物理组隔离，再处理噪声重复"
        if zh
        else "Data independence: isolate physical groups before noise repetitions",
        "依据已有学习清单绘制；不是训练完成率或泛化精度图"
        if zh
        else "From the learning manifest; not training progress or generalization accuracy",
        language,
    )
    box(
        ax,
        0.18,
        0.64,
        0.64,
        0.18,
        "全部原始记录保留" if zh else "Retain all original records",
        f"{p['sample_count']} rows × {p['feature_pixel_count']} candidate pixels\n"
        + (
            "相同六参数真值的曝光变体和噪声重复一起分组"
            if zh
            else "Identical six-parameter truth: exposure / noise aliases stay together"
        ),
        language,
    )
    for x, split, title in zip(
        (0.02, 0.36, 0.70),
        ("train", "validation", "test"),
        ("训练 / Train", "验证 / Validation", "测试 / Test"),
        strict=True,
    ):
        row = p["split_summary"][split]
        body = (
            f"{row['case_count']} 工况 / {row['physical_group_count']} 物理组\n"
            f"{row['stored_row_count']} 条保存记录\n{row['eligible_row_count']} 条模型可用含噪谱"
            if zh
            else f"{row['case_count']} cases / {row['physical_group_count']} physical groups\n"
            f"{row['stored_row_count']} stored records\n"
            f"{row['eligible_row_count']} eligible noisy records"
        )
        box(ax, x, 0.32, 0.28, 0.24, title if zh else split.title(), body, language)
        arrow(ax, (0.50, 0.635), (x + 0.14, 0.565))
    constants = len(p["training_constant_target_names"])
    label(
        ax,
        0.02,
        0.215,
        "10 条理想参考仍保存，默认不进入模型视图；所有失败也保留状态"
        if zh
        else "Ten ideal references remain stored, excluded by default; failures retain status",
        language,
        size=13,
    )
    label(
        ax,
        0.02,
        0.145,
        f"训练分区有 {constants} 列恒定目标：不能据此学习六参数变化"
        if zh
        else f"Training: {constants} constant target columns; not six-parameter learning coverage",
        language,
        size=13,
        color=AMBER,
    )
    label(
        ax,
        0.02,
        0.075,
        "后续归一化仅用训练分区；验证调参；测试保持冻结"
        if zh
        else "Future scalers: train only; validation for selection; test stays frozen",
        language,
        size=13,
        color=TEAL,
    )
    return fig


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    options = parser.parse_args()
    root = options.output.resolve()
    if root.exists():
        raise ValueError("diagram output directory exists; choose a new directory")
    source_hash = file_sha256(MANIFEST)
    payload = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if payload["sample_count"] != len(payload["sample_records"]):
        raise ValueError("source inventory mismatch")
    root.mkdir(parents=True)
    for language in ("zh", "en"):
        for name, builder in (("forward-map", forward_map), ("split-map", split_map)):
            fig = builder(language, payload)
            for extension in ("png", "svg"):
                fig.savefig(root / f"{name}.{language}.{extension}", facecolor="white")
    if file_sha256(MANIFEST) != source_hash:
        raise ValueError("source manifest changed during diagram rendering")
    metadata = dict(
        method="documentation_schematic_from_existing_inventory_no_new_physics",
        source_manifest=str(MANIFEST),
        source_sha256=source_hash,
        renderer_sha256=file_sha256(Path(__file__)),
        new_noise_draw_count=0,
        new_optimizer_attempt_count=0,
        output_hashes={path.name: file_sha256(path) for path in sorted(root.iterdir())},
    )
    (root / "diagram-manifest.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(root)


if __name__ == "__main__":
    main()
