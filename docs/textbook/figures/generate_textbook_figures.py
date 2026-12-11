"""Generate all 12 reproducible v2-compliant textbook figures for docs/textbook/.

Follows ``docs/scientific_figure_style_20261030.zh.md`` and ``profile.json``:
- Final physical width 150 mm (IOP large-figure baseline).
- Editable vector text in SVG (``svg.fonttype='none'``) and PDF (``pdf.fonttype=42``).
- 300 dpi PNG preview outputs for markdown embedding.
- Numeric curves are computed directly via ``arspectwin`` core physics kernels
  (strictly ``simulation_assumption_only``, zero fabricated arrays).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import NullFormatter
from scipy.constants import c as speed_of_light
from scipy.constants import elementary_charge, m_e
from scipy.integrate import quad
from scipy.linalg import qr

from arspectwin.identifiability.local import (
    finite_difference_jacobian,
    fisher_diagnostics,
    standardized_sensitivity,
)
from arspectwin.instrument.general import variable_pseudo_voigt_ilsf
from arspectwin.kinetics.electron_average import maxwellian_reference
from arspectwin.kinetics.system import (
    PopulationConstraint,
    RateProcess,
    assemble_rate_matrix,
    solve_population,
)
from arspectwin.spectra.broadening import (
    natural_lorentz_hwhm_m,
    stark_lorentz_hwhm_m,
    thermal_doppler_sigma_m,
    van_der_waals_lorentz_hwhm_m,
)
from arspectwin.spectra.continuum import electron_ion_continuum_spectrum
from arspectwin.spectra.coordinates import (
    SpectralDensityUnit,
    convert_wavelength_medium,
    wavelength_medium_jacobian,
)
from arspectwin.spectra.lines import integrate_pixels, voigt_profile
from arspectwin.spectra.transfer import propagate_uniform_slab

FIG_ROOT = Path(__file__).resolve().parent
SVG_DIR = FIG_ROOT / "svg"
PDF_DIR = FIG_ROOT / "pdf"
PNG_DIR = FIG_ROOT / "png"

WIDTH_IN = 150.0 / 25.4
COLOR_TEXT = "#202020"
COLOR_BLUE = "#275D7F"
COLOR_ORANGE = "#A75425"
COLOR_GRAY = "#686868"
COLOR_LIGHT = "#F3F6F8"
COLOR_TEAL = "#2E7D6B"
COLOR_PAPER = "#FFFFFF"


def configure_style() -> None:
    """Apply ArSpecTwin scientific_figure_style_20261030 v2 rcParams."""
    plt.rcParams.update(
        {
            "figure.facecolor": COLOR_PAPER,
            "axes.facecolor": COLOR_PAPER,
            "savefig.facecolor": COLOR_PAPER,
            "font.family": "sans-serif",
            "font.sans-serif": ["Microsoft YaHei", "Arial", "DejaVu Sans"],
            "mathtext.fontset": "stix",
            "axes.unicode_minus": False,
            "font.size": 9.0,
            "axes.titlesize": 9.2,
            "axes.labelsize": 8.8,
            "xtick.labelsize": 8.0,
            "ytick.labelsize": 8.0,
            "legend.fontsize": 7.8,
            "text.color": COLOR_TEXT,
            "axes.labelcolor": COLOR_TEXT,
            "xtick.color": COLOR_TEXT,
            "ytick.color": COLOR_TEXT,
            "axes.edgecolor": COLOR_GRAY,
            "axes.linewidth": 0.65,
            "xtick.major.width": 0.65,
            "ytick.major.width": 0.65,
            "lines.linewidth": 1.15,
            "grid.color": "#DCE2E6",
            "grid.linewidth": 0.5,
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
        }
    )


def clean_ax(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(True, alpha=0.6)


def save_figure(fig: plt.Figure, stem: str) -> None:
    for folder in (SVG_DIR, PDF_DIR, PNG_DIR):
        folder.mkdir(parents=True, exist_ok=True)
    fig.savefig(SVG_DIR / f"{stem}.svg", bbox_inches="tight")
    fig.savefig(PDF_DIR / f"{stem}.pdf", bbox_inches="tight")
    fig.savefig(PNG_DIR / f"{stem}.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def draw_box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    *,
    edge: str = COLOR_GRAY,
    fill: str = COLOR_LIGHT,
    fontsize: float = 7.4,
    lw: float = 0.75,
    ls: str = "-",
) -> None:
    rect = mpatches.FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.01,rounding_size=0.015",
        linewidth=lw,
        linestyle=ls,
        edgecolor=edge,
        facecolor=fill,
    )
    ax.add_patch(rect)
    ax.text(
        x + w / 2.0,
        y + h / 2.0,
        text,
        ha="center",
        va="center",
        fontsize=fontsize,
        color=COLOR_TEXT,
        linespacing=1.32,
    )


def draw_arrow(
    ax: plt.Axes,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    *,
    color: str = COLOR_BLUE,
    ls: str = "-",
    rad: float = 0.0,
) -> None:
    ax.annotate(
        "",
        xy=(x1, y1),
        xytext=(x0, y0),
        arrowprops={
            "arrowstyle": "-|>,head_length=0.45,head_width=0.22",
            "color": color,
            "lw": 0.9,
            "linestyle": ls,
            "connectionstyle": f"arc3,rad={rad}",
        },
    )


def fig01_triple_coupling() -> None:
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.15))
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.axis("off")

    draw_box(
        ax,
        0.02,
        0.58,
        0.21,
        0.30,
        "L0 原子与截面契约\nNIST ASD / LXCat\nSI 单位 + SHA-256",
        fontsize=7.2,
    )
    draw_box(
        ax,
        0.27,
        0.58,
        0.21,
        0.30,
        "L1 等离子体动力学\nM1 玻尔兹曼 / M2 CR\n"
        r"$n_u(T_{\mathrm{e}}, n_{\mathrm{e}}, \beta)$",
        edge=COLOR_BLUE,
        fontsize=7.2,
    )
    draw_box(
        ax,
        0.52,
        0.58,
        0.21,
        0.30,
        "L2–L3 光谱与传输\n五大展宽 / Voigt\n"
        r"自吸收 $\tau(\lambda)$ + 连续谱",
        edge=COLOR_BLUE,
        fontsize=7.2,
    )
    draw_box(
        ax,
        0.77,
        0.58,
        0.21,
        0.30,
        "L4 仪器数字孪生\n"
        r"$R(\lambda)$, ILSF, 像素积分"
        "\n散粒/读噪/饱和/ADC",
        edge=COLOR_BLUE,
        fontsize=7.2,
    )

    draw_arrow(ax, 0.24, 0.73, 0.26, 0.73)
    draw_arrow(ax, 0.49, 0.73, 0.51, 0.73)
    draw_arrow(ax, 0.74, 0.73, 0.76, 0.73)

    draw_box(
        ax,
        0.55,
        0.08,
        0.34,
        0.28,
        "L5 计数域反演与可辨识性\n有界 WLS/MAP · 多起点审计\n"
        r"Fisher 矩阵 $F = J^{\mathrm{T}}\Sigma^{-1}J$",
        edge=COLOR_ORANGE,
        fill="#FBF6F3",
        fontsize=7.3,
    )
    draw_box(
        ax,
        0.06,
        0.08,
        0.39,
        0.28,
        "实验隔离与科学门禁（EXP-AR / G2）\n"
        "模拟假设 ≠ 实测验证 · 人机分离签署\n预注册冻结计划 + 独立校验",
        edge=COLOR_ORANGE,
        fill="#FBF6F3",
        ls="--",
        fontsize=7.3,
    )

    draw_arrow(ax, 0.89, 0.57, 0.89, 0.37, color=COLOR_ORANGE, ls="--")
    draw_arrow(ax, 0.54, 0.22, 0.46, 0.22, color=COLOR_ORANGE, ls="--")
    draw_arrow(ax, 0.64, 0.37, 0.38, 0.57, color=COLOR_ORANGE, ls="--", rad=0.14)

    ax.text(
        0.50,
        0.94,
        "正演物理链（良态：参数 → 观测计数）",
        ha="center",
        fontsize=8.4,
        color=COLOR_BLUE,
    )
    ax.text(
        0.78,
        0.47,
        "反演与灵敏度回溯（病态）",
        ha="center",
        fontsize=7.6,
        color=COLOR_ORANGE,
    )
    save_figure(fig, "tb01_triple_coupling_pipeline")


def fig02_dispersion_jacobian() -> None:
    wl_vac_nm = np.linspace(200.0, 1100.0, 600)
    wl_vac_m = wl_vac_nm * 1e-9
    wl_air_m = convert_wavelength_medium(wl_vac_m, source="vacuum", target="air")
    shift_nm = (wl_vac_m - wl_air_m) * 1e9
    jac_air_vac = wavelength_medium_jacobian(wl_vac_m, source="air", target="vacuum")
    jac_nu = (wl_vac_m**2) / float(speed_of_light)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(WIDTH_IN, 2.45), constrained_layout=True)
    ax1.plot(
        wl_vac_nm,
        shift_nm,
        color=COLOR_BLUE,
        label=r"$\lambda_{\mathrm{vac}} - \lambda_{\mathrm{air}}$",
    )
    ax1.axvline(811.5311, color=COLOR_ORANGE, ls="--", lw=0.85, label="Ar I 811.5 nm")
    ax1.set_xlabel(r"真空波长 $\lambda_{\mathrm{vac}}$ (nm)")
    ax1.set_ylabel(r"空气–真空偏移 $\Delta\lambda$ (nm)")
    ax1.set_title("(a) Peck–Reeder 标准空气色散偏移")
    ax1.legend(frameon=False, loc="upper left")
    clean_ax(ax1)

    ax2_twin = ax2.twinx()
    l1 = ax2.plot(
        wl_vac_nm,
        (1.0 - jac_air_vac) * 1e4,
        color=COLOR_BLUE,
        label=(
            r"$(1 - |\mathrm{d}\lambda_{\mathrm{air}}"
            r"/\mathrm{d}\lambda_{\mathrm{vac}}|)\times 10^4$"
        ),
    )
    l2 = ax2_twin.plot(
        wl_vac_nm,
        jac_nu * 1e21,
        color=COLOR_ORANGE,
        ls="--",
        label=r"$\lambda^2/c$ ($10^{-21}\ \mathrm{m\cdot s}$)",
    )
    ax2.set_ylim(1.70, 2.85)
    ax2.set_xlabel(r"真空波长 $\lambda_{\mathrm{vac}}$ (nm)")
    ax2.set_ylabel(r"色散 Jacobian 偏离 ($10^{-4}$)", color=COLOR_BLUE)
    ax2_twin.set_ylabel(
        r"频率坐标因子 $\lambda^2/c$ ($10^{-21}\ \mathrm{m\cdot s}$)", color=COLOR_ORANGE
    )
    ax2.set_title("(b) 空气/真空与频率坐标密度 Jacobian")
    ax2.spines["top"].set_visible(False)
    ax2_twin.spines["top"].set_visible(False)
    ax2.grid(True, alpha=0.6)
    lines = l1 + l2
    ax2.legend(lines, [ln.get_label() for ln in lines], frameon=False, loc="lower right")
    _ = SpectralDensityUnit.PER_HERTZ
    save_figure(fig, "tb02_air_vacuum_dispersion_jacobian")


def fig03_eedf_quadrature() -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(WIDTH_IN, 2.5), constrained_layout=True)

    for te, color, ls in (
        (1.0, COLOR_BLUE, "-"),
        (2.0, COLOR_TEAL, "-."),
        (4.0, COLOR_ORANGE, "--"),
    ):
        dist = maxwellian_reference(te, max_energy_eV=30.0, points=400)
        e_grid = np.asarray(dist.energy_eV)
        pdf = np.asarray(dist.probability_per_eV)
        ax1.plot(
            e_grid,
            pdf,
            color=color,
            ls=ls,
            label=rf"$T_{{\mathrm{{e}}}} = {te:.0f}\ \mathrm{{eV}}$",
        )

    ax1.axvline(11.55, color=COLOR_GRAY, ls=":", lw=0.9, label=r"$4s$ 阈值 ($11.55\ \mathrm{eV}$)")
    ax1.set_xlim(0.0, 22.0)
    ax1.set_xlabel(r"电子能量 $E$ (eV)")
    ax1.set_ylabel(r"能量概率密度 $P(E)$ ($\mathrm{eV}^{-1}$)")
    ax1.set_title("(a) Maxwellian EEDF 与 Ar 激发阈值")
    ax1.legend(frameon=False, loc="upper right")
    clean_ax(ax1)

    # Exact piecewise-linear table quadrature comparison:
    # Given ONE fixed piecewise-linear EEDF & cross-section table,
    # subdivide each interval into M sub-panels
    # and compare composite trapezoid vs 4-point Gauss-Legendre in u=sqrt(E) against quad.
    e_th = 11.55
    e_xs = np.array([0.0, e_th, 13.0, 16.0, 22.0, 35.0, 60.0])
    sig_xs = np.array([0.0, 0.0, 0.4e-21, 1.5e-21, 2.4e-21, 1.8e-21, 1.1e-21])
    dist_fixed = maxwellian_reference(2.0, max_energy_eV=60.0, points=40)
    g_e = np.asarray(dist_fixed.energy_eV)
    g_p = np.asarray(dist_fixed.probability_per_eV)
    vel_factor = float(np.sqrt(2.0 * elementary_charge / m_e))
    nodes, weights = np.polynomial.legendre.leggauss(4)

    breaks = np.unique(
        np.concatenate(
            ([e_th, 60.0], e_xs[(e_xs > e_th) & (e_xs < 60.0)], g_e[(g_e > e_th) & (g_e < 60.0)])
        )
    )

    def integrand_e(en: float) -> float:
        return float(
            vel_factor * np.sqrt(en) * np.interp(en, e_xs, sig_xs) * np.interp(en, g_e, g_p)
        )

    exact_table_val = sum(
        float(quad(integrand_e, float(a), float(b), epsabs=0.0, epsrel=1e-13)[0])
        for a, b in zip(breaks[:-1], breaks[1:], strict=True)
    )

    subdivisions = np.array([1, 2, 4, 8, 16, 32])
    err_trap: list[float] = []
    err_gl4: list[float] = []
    for m in subdivisions:
        # Subdivide each breakpoint panel uniformly in E for trapezoid
        t_val = 0.0
        g_val = 0.0
        for a, b in zip(breaks[:-1], breaks[1:], strict=True):
            es = np.linspace(float(a), float(b), int(m) + 1)
            ys = vel_factor * np.sqrt(es) * np.interp(es, e_xs, sig_xs) * np.interp(es, g_e, g_p)
            t_val += float(np.trapezoid(ys, es))

            us = np.linspace(np.sqrt(float(a)), np.sqrt(float(b)), int(m) + 1)
            half = np.diff(us) / 2.0
            samp_u = (us[1:] + us[:-1])[:, None] / 2.0 + half[:, None] * nodes
            samp_e = samp_u**2
            vals = 2.0 * (samp_u**2) * np.interp(samp_e, e_xs, sig_xs) * np.interp(samp_e, g_e, g_p)
            g_val += float(vel_factor * np.sum(half * (vals @ weights)))
        err_trap.append(max(abs(t_val - exact_table_val) / exact_table_val, 1e-16))
        err_gl4.append(max(abs(g_val - exact_table_val) / exact_table_val, 1e-16))

    ax2.loglog(subdivisions, err_trap, "o--", color=COLOR_ORANGE, ms=3.8, label="分段梯形求积")
    ax2.loglog(
        subdivisions,
        err_gl4,
        "s-",
        color=COLOR_BLUE,
        ms=3.8,
        label=r"$u=\sqrt{E}$ 四点 GL（解析精确）",
    )
    ax2.set_xticks(subdivisions)
    ax2.set_xticklabels([str(int(s)) for s in subdivisions])
    ax2.xaxis.set_minor_formatter(NullFormatter())
    ax2.set_ylim(3e-17, 1e-1)
    ax2.set_xlabel("每断点区间细分面板数 $M$")
    ax2.set_ylabel("相对数值求积误差")
    ax2.set_title("(b) 同表积分误差（对比 quad 基准）")
    ax2.legend(frameon=False, loc="center right")
    clean_ax(ax2)

    save_figure(fig, "tb03_eedf_and_quadrature")


def fig04_cr_topology() -> None:
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.25))
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.axis("off")

    draw_box(
        ax,
        0.03,
        0.06,
        0.27,
        0.19,
        r"基态 $3p^6\ ^1\mathrm{S}_0$" + "\n" + r"$E = 0\ \mathrm{eV},\ g=1$",
        edge=COLOR_GRAY,
        fill=COLOR_LIGHT,
        fontsize=7.6,
    )
    draw_box(
        ax,
        0.03,
        0.44,
        0.37,
        0.20,
        r"$4s$ 亚稳态（$\mathrm{1s}_5, \mathrm{1s}_3$）"
        + "\n"
        + r"$11.55\text{–}11.72\ \mathrm{eV}$ · 辐射禁戒",
        edge=COLOR_BLUE,
        fill="#EDF3F7",
        fontsize=7.4,
    )
    draw_box(
        ax,
        0.54,
        0.44,
        0.41,
        0.20,
        r"$4s$ 共振态（$\mathrm{1s}_4, \mathrm{1s}_2$）"
        + "\n"
        + r"$11.62\text{–}11.83\ \mathrm{eV}$ · VUV 囚禁",
        edge=COLOR_ORANGE,
        fill="#FBF6F3",
        fontsize=7.4,
    )
    draw_box(
        ax,
        0.16,
        0.80,
        0.68,
        0.16,
        r"$4p$ 激发态群（10 态：$\mathrm{2p}_1\text{–}\mathrm{2p}_{10}$，"
        r"$12.91\text{–}13.48\ \mathrm{eV}$）",
        edge=COLOR_BLUE,
        fill="#EDF3F7",
        fontsize=7.6,
    )

    # Arrows
    draw_arrow(ax, 0.14, 0.26, 0.14, 0.43, color=COLOR_BLUE)
    draw_arrow(ax, 0.28, 0.26, 0.62, 0.43, color=COLOR_BLUE)
    draw_arrow(ax, 0.22, 0.26, 0.44, 0.79, color=COLOR_GRAY, ls="--", rad=-0.06)
    draw_arrow(ax, 0.22, 0.65, 0.30, 0.79, color=COLOR_BLUE)
    draw_arrow(ax, 0.64, 0.65, 0.56, 0.79, color=COLOR_BLUE)
    draw_arrow(ax, 0.40, 0.79, 0.31, 0.65, color=COLOR_ORANGE)
    draw_arrow(ax, 0.73, 0.79, 0.73, 0.65, color=COLOR_ORANGE)
    draw_arrow(ax, 0.41, 0.56, 0.53, 0.56, color=COLOR_TEAL)
    draw_arrow(ax, 0.53, 0.52, 0.41, 0.52, color=COLOR_TEAL)
    draw_arrow(ax, 0.72, 0.43, 0.31, 0.17, color=COLOR_ORANGE, ls="--", rad=-0.10)

    ax.text(0.03, 0.34, "基态正/逆\n(28 过程)", fontsize=7.2, color=COLOR_BLUE)
    ax.text(0.47, 0.59, "4s 混合\n(12)", ha="center", fontsize=7.0, color=COLOR_TEAL)
    ax.text(0.11, 0.72, "逐级正/逆\n(68 过程)", fontsize=7.2, color=COLOR_BLUE)
    ax.text(0.76, 0.72, "4p→4s 光学\n(29 谱线)", fontsize=7.2, color=COLOR_ORANGE)
    ax.text(
        0.54,
        0.24,
        r"共振净回落 $\beta_{\mathrm{1s4}}A, \beta_{\mathrm{1s2}}A$ (2)",
        ha="center",
        fontsize=7.2,
        color=COLOR_ORANGE,
    )
    draw_box(
        ax,
        0.69,
        0.05,
        0.28,
        0.19,
        "15 态 / 139 过程\n34/40 逐级通道\n751 BSR 候选隔离",
        edge=COLOR_GRAY,
        fill=COLOR_PAPER,
        fontsize=7.0,
        lw=0.65,
    )
    save_figure(fig, "tb04_ar_4s4p_cr_topology")


def fig05_rate_matrix_equilibration() -> None:
    states = ("g", "1s5", "1s4", "1s3", "1s2") + tuple(f"2p{i}" for i in range(10, 0, -1))
    processes: list[RateProcess] = []
    rng = np.random.default_rng(20261207)
    pid = 0
    for idx, st in enumerate(states[1:], start=1):
        k_up = 10.0 ** (-1.0 if idx <= 4 else -2.5) * (1.0 + 0.3 * rng.random())
        k_dn = k_up * 2.5e3
        pid += 1
        processes.append(RateProcess(f"p{pid}", "g", st, k_up, "ground", "exc"))
        pid += 1
        processes.append(RateProcess(f"p{pid}", st, "g", k_dn, "ground", "deexc"))
    for st, a_eff in (("1s4", 1.2e6), ("1s2", 5.1e6)):
        pid += 1
        processes.append(RateProcess(f"p{pid}", st, "g", a_eff, "res", "rad"))
    four_s = ("1s5", "1s4", "1s3", "1s2")
    for i in range(4):
        for j in range(i + 1, 4):
            rate = 1.5e4 * (1.0 + 0.2 * rng.random())
            pid += 1
            processes.append(RateProcess(f"p{pid}", four_s[i], four_s[j], rate, "mix", "coll"))
            pid += 1
            processes.append(
                RateProcess(f"p{pid}", four_s[j], four_s[i], rate * 1.1, "mix", "coll")
            )
    for p_st in states[5:]:
        for s_st in four_s:
            r_up = 4.0e3 * (1.0 + 0.4 * rng.random())
            r_dn = r_up * 2.0
            a_rad = 1.5e7 * (0.4 + 0.8 * rng.random())
            pid += 1
            processes.append(RateProcess(f"p{pid}", s_st, p_st, r_up, "step", "exc"))
            pid += 1
            processes.append(RateProcess(f"p{pid}", p_st, s_st, r_dn, "step", "deexc"))
            pid += 1
            processes.append(RateProcess(f"p{pid}", p_st, s_st, a_rad, "rad", "opt"))

    system = assemble_rate_matrix(states, tuple(processes))
    sol = solve_population(system, PopulationConstraint(total_density_m3=1.0))

    scales = np.logspace(-2, 2, 9)
    cond_naive: list[float] = []
    cond_eq: list[float] = []
    for sc in scales:
        m = system.matrix_s.copy() * sc
        m_naive = m.copy()
        m_naive[-1, :] = 1.0
        cond_naive.append(float(np.linalg.cond(m_naive)))
        _, _, piv = qr(m.T, pivoting=True, mode="economic")
        dep = int(piv[m.shape[0] - 1])
        m_eq = m.copy()
        m_eq[dep, :] = 1.0
        m_eq = m_eq / np.linalg.norm(m_eq, axis=1)[:, None]
        cond_eq.append(float(np.linalg.cond(m_eq)))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(WIDTH_IN, 2.5), constrained_layout=True)
    ax1.loglog(scales, cond_naive, "o--", color=COLOR_ORANGE, ms=3.5, label="未缩放末行替换")
    ax1.loglog(scales, cond_eq, "s-", color=COLOR_BLUE, ms=3.5, label="QR 选行 + 行范数平衡")
    ax1.set_xlabel("过程率全局倍率因子")
    ax1.set_ylabel(r"线性系统条件数 $\kappa(A)$")
    ax1.set_title("(a) 行平衡缩放对条件数的压制")
    ax1.legend(frameon=False, loc="upper left")
    clean_ax(ax1)

    x_idx = np.arange(len(states))
    ax2.bar(
        x_idx,
        sol.population_m3,
        color=[COLOR_GRAY] + [COLOR_BLUE] * 4 + [COLOR_ORANGE] * 10,
        width=0.72,
    )
    ax2.set_yscale("log")
    ax2.set_xticks(x_idx)
    ax2.set_xticklabels(states, rotation=55, fontsize=6.8)
    ax2.set_ylabel(r"归一化稳态布居 $f_i$")
    ax2.set_title("(b) 15 态闭合 CR 稳态布居分布（示意算例）")
    clean_ax(ax2)

    save_figure(fig, "tb05_rate_matrix_equilibration")


def fig06_broadening_regimes() -> None:
    wl0_m = 811.5311e-9
    e_u = 13.075715
    e_l = 11.548354
    a_ul = 3.31e7

    regimes = [
        ("DCMS 低密度", 400.0, 1.0e20, 5.0e16, 2.5),
        ("HiPIMS 峰值", 700.0, 5.0e19, 1.5e19, 3.5),
    ]
    components = [
        "热多普勒\n" + r"$\mathrm{FWHM}_{\mathrm{D}}$",
        "自然\n" + r"$2\gamma_{\mathrm{nat}}$",
        "范德瓦尔斯\n" + r"$2\gamma_{\mathrm{vdW}}$",
        "电子斯塔克\n" + r"$2\gamma_{\mathrm{Stark}}$",
    ]
    fwhm_vals: list[list[float]] = []
    for _, tg, n_ar, ne, te in regimes:
        sig_d = float(thermal_doppler_sigma_m(np.array([wl0_m]), tg)[0])
        g_nat = float(natural_lorentz_hwhm_m(np.array([wl0_m]), np.array([a_ul]))[0])
        g_vdw = float(
            van_der_waals_lorentz_hwhm_m(
                np.array([wl0_m]),
                np.array([e_u]),
                np.array([e_l]),
                np.array([1]),
                np.array([0]),
                neutral_argon_density_m3=n_ar,
                gas_temperature_K=tg,
            )[0]
        )
        g_st = float(
            stark_lorentz_hwhm_m(
                np.array([wl0_m]),
                np.array([e_u]),
                electron_density_m3=ne,
                electron_temperature_eV=te,
            )[0]
        )
        fwhm_vals.append(
            [
                2.0 * np.sqrt(2.0 * np.log(2.0)) * sig_d * 1e12,
                2.0 * g_nat * 1e12,
                2.0 * g_vdw * 1e12,
                2.0 * g_st * 1e12,
            ]
        )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(WIDTH_IN, 2.55), constrained_layout=True)
    x = np.arange(len(components))
    w = 0.36
    ax1.bar(x - w / 2, fwhm_vals[0], width=w, color=COLOR_BLUE, label="DCMS")
    ax1.bar(x + w / 2, fwhm_vals[1], width=w, color=COLOR_ORANGE, label="HiPIMS 峰值")
    ax1.set_yscale("log")
    ax1.set_xticks(x)
    ax1.set_xticklabels(components, fontsize=7.5)
    ax1.set_ylabel("半高全宽 FWHM (pm)")
    ax1.set_title("(a) Ar I 811.5 nm 展宽量级分解")
    ax1.legend(frameon=False, loc="upper right")
    clean_ax(ax1)

    d_pm = np.linspace(-12.0, 12.0, 800)
    wl_grid = wl0_m + d_pm * 1e-12
    for idx, (label, color, ls) in enumerate(
        (("DCMS Voigt", COLOR_BLUE, "-"), ("HiPIMS 峰值 Voigt", COLOR_ORANGE, "--"))
    ):
        sig_m = fwhm_vals[idx][0] * 1e-12 / (2.0 * np.sqrt(2.0 * np.log(2.0)))
        gam_m = 0.5 * sum(fwhm_vals[idx][1:]) * 1e-12
        phi = voigt_profile(wl_grid, wl0_m, sig_m, gam_m)
        ax2.semilogy(d_pm, phi / np.max(phi), color=color, ls=ls, label=label)
    ax2.set_ylim(1e-4, 2.5)
    ax2.set_xlabel(r"相对线心偏移 $\lambda - \lambda_0$ (pm)")
    ax2.set_ylabel("峰值归一化线型（对数）")
    ax2.set_title("(b) Voigt 线翼对比（对数纵轴）")
    ax2.legend(frameon=False, loc="upper right")
    clean_ax(ax2)

    save_figure(fig, "tb06_broadening_regimes")


def fig07_self_absorption_continuum() -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(WIDTH_IN, 2.5), constrained_layout=True)

    d_pm = np.linspace(-8.0, 8.0, 500)
    wl0_m = 811.5311e-9
    wl_grid = wl0_m + d_pm * 1e-12
    phi = voigt_profile(wl_grid, wl0_m, 1.5e-12, 0.3e-12)
    phi_norm = phi / np.max(phi)
    for tau0, color, ls in (
        (0.0, COLOR_GRAY, ":"),
        (0.5, COLOR_BLUE, "-"),
        (2.5, COLOR_ORANGE, "--"),
    ):
        emerged = propagate_uniform_slab(phi_norm, tau0 * phi_norm)
        ax1.plot(d_pm, emerged, color=color, ls=ls, label=rf"$\tau_0 = {tau0:.1f}$")
    ax1.set_xlabel(r"相对线心偏移 $\lambda - \lambda_0$ (pm)")
    ax1.set_ylabel("相对出射谱密度")
    ax1.set_title("(a) 均匀平板自吸收导致的线芯压低")
    ax1.legend(frameon=False, loc="upper right")
    clean_ax(ax1)

    wl_nm = np.linspace(250.0, 1000.0, 400)
    wl_m = wl_nm * 1e-9
    for te, color, ls in (
        (1.0, COLOR_BLUE, "-"),
        (2.0, COLOR_TEAL, "-."),
        (4.0, COLOR_ORANGE, "--"),
    ):
        cont = electron_ion_continuum_spectrum(
            wl_m,
            wavelength_medium="vacuum",
            electron_density_m3=1.0e19,
            ion_density_m3=1.0e19,
            electron_temperature_eV=te,
            line_of_sight_m=0.1,
        )
        ax2.semilogy(
            wl_nm,
            cont.total_W_m2_sr_m * 1e-9,
            color=color,
            ls=ls,
            label=rf"$T_{{\mathrm{{e}}}}={te:.0f}\ \mathrm{{eV}}$",
        )
    ax2.set_xlabel(r"波长 $\lambda$ (nm)")
    ax2.set_ylabel(r"连续谱 $I_{\lambda}^{\mathrm{cont}}$ ($\mathrm{W\,m^{-2}\,sr^{-1}\,nm^{-1}}$)")
    ax2.set_title(r"(b) 轫致 + Biberman 复合连续谱（$n_{\mathrm{e}}=10^{19}\ \mathrm{m}^{-3}$）")
    ax2.legend(frameon=False, loc="upper right")
    clean_ax(ax2)

    save_figure(fig, "tb07_self_absorption_continuum")


def fig08_adaptive_grid() -> None:
    wl0_m = 811.5311e-9
    sig_m = 1.2e-12
    gam_m = 0.2e-12

    core = wl0_m + np.linspace(-6.0 * sig_m, 6.0 * sig_m, 41)
    wing = wl0_m + np.concatenate(
        (-np.geomspace(7.0 * sig_m, 0.5e-9, 25)[::-1], np.geomspace(7.0 * sig_m, 0.5e-9, 25))
    )
    bg = np.linspace(806.5e-9, 816.5e-9, 41)
    adapt = np.unique(np.concatenate((bg, wing, core)))

    exact_area = 1.0
    unif_counts = np.array([200, 500, 1500, 4000, 12000, 40000])
    unif_errs = []
    for n in unif_counts:
        g = np.linspace(806.5e-9, 816.5e-9, int(n))
        area = float(np.trapezoid(voigt_profile(g, wl0_m, sig_m, gam_m), g))
        unif_errs.append(abs(area - exact_area))
    adapt_err = abs(
        float(np.trapezoid(voigt_profile(adapt, wl0_m, sig_m, gam_m), adapt)) - exact_area
    )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(WIDTH_IN, 2.45), constrained_layout=True)
    spacing_pm = np.diff(adapt) * 1e12
    mid_nm = 0.5 * (adapt[:-1] + adapt[1:]) * 1e9
    ax1.semilogy(mid_nm, spacing_pm, color=COLOR_BLUE)
    ax1.axvline(811.5311, color=COLOR_ORANGE, ls="--", lw=0.8)
    ax1.set_xlabel(r"波长 $\lambda$ (nm)")
    ax1.set_ylabel(r"局部网格步长 $\Delta\lambda$ (pm)")
    ax1.set_title(f"(a) 自适应网格步长分布（共 {adapt.size} 点）")
    clean_ax(ax1)

    ax2.loglog(unif_counts, unif_errs, "o--", color=COLOR_ORANGE, ms=3.5, label="均匀网格")
    ax2.scatter(
        [adapt.size],
        [max(adapt_err, 1e-6)],
        color=COLOR_BLUE,
        s=42,
        zorder=5,
        label=f"自适应网格（{adapt.size} 点）",
    )
    ax2.set_xlabel("窗口内网格总点数")
    ax2.set_ylabel("线型面积积分绝对误差")
    ax2.set_title("(b) 积分精度与采样点数权衡")
    ax2.legend(frameon=False, loc="lower left")
    clean_ax(ax2)

    save_figure(fig, "tb08_adaptive_vs_uniform_grid")


def fig09_instrument_noise() -> None:
    wl_nm = np.linspace(810.5, 812.5, 1600)
    wl_m = wl_nm * 1e-9
    src = voigt_profile(wl_m, 811.5311e-9, 1.5e-12, 0.2e-12)
    convolved = variable_pseudo_voigt_ilsf(wl_m, src, fwhm_m=0.10e-9, lorentz_fraction=0.25)
    edges_m = np.linspace(810.8e-9, 812.2e-9, 36)
    pix = integrate_pixels(wl_m, convolved, edges_m)
    pix_centers_nm = 0.5 * (edges_m[:-1] + edges_m[1:]) * 1e9

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(WIDTH_IN, 2.5), constrained_layout=True)
    ax1.plot(wl_nm, convolved / np.max(convolved), color=COLOR_BLUE, label="伪 Voigt ILSF")
    ax1.step(
        pix_centers_nm,
        pix / np.max(pix),
        where="mid",
        color=COLOR_ORANGE,
        ls="--",
        label="像素分箱积分",
    )
    ax1.set_xlim(811.0, 812.0)
    ax1.set_ylim(-0.04, 1.24)
    ax1.set_xlabel(r"波长 $\lambda$ (nm)")
    ax1.set_ylabel("峰值归一化信号")
    ax1.set_title("(a) ILSF 卷积与像素离散分箱")
    ax1.legend(frameon=False, loc="upper left")
    clean_ax(ax1)

    mu = np.logspace(0.0, 5.2, 300)
    read_std = 8.0
    full_well = 60000.0
    snr = mu / np.sqrt(mu + read_std**2)
    snr_clipped = np.where(mu <= full_well, snr, np.nan)
    ax2.loglog(mu, snr_clipped, color=COLOR_BLUE, label="有效区 SNR")
    ax2.axvline(read_std**2, color=COLOR_GRAY, ls=":", lw=0.85)
    ax2.axvline(full_well, color=COLOR_ORANGE, ls="--", lw=0.95, label="满阱饱和上限")
    ax2.text(2.2, 2.5, "读噪主导", fontsize=7.5, color=COLOR_GRAY)
    ax2.text(900.0, 10.0, "散粒噪声主导", fontsize=7.5, color=COLOR_BLUE)
    ax2.set_xlabel(r"像素期望信号计数 $\mu_p$ (counts)")
    ax2.set_ylabel(r"信噪比 $\mathrm{SNR}$")
    ax2.set_title("(b) 探测器信噪比三区特征")
    ax2.legend(frameon=False, loc="upper left")
    clean_ax(ax2)

    save_figure(fig, "tb09_instrument_noise_regimes")


def fig10_fisher_identifiability() -> None:
    # 6-parameter count-domain OES forward model matching Ch 12:
    # (ln T_exc, ln N_tot, ln sigma_nm, ln B0, s_R, s_B)
    wl_lines = (
        np.array(
            [
                696.5431,
                706.7218,
                738.3980,
                750.3869,
                763.5106,
                794.8176,
                811.5311,
                826.4522,
                842.4648,
                912.2967,
            ]
        )
        * 1e-9
    )
    e_up = np.array(
        [
            13.327857,
            13.302227,
            13.302227,
            13.479887,
            13.171778,
            13.282639,
            13.075715,
            13.327857,
            13.094872,
            12.907015,
        ]
    )
    g_up = np.array([3.0, 5.0, 5.0, 1.0, 5.0, 3.0, 7.0, 3.0, 5.0, 3.0])
    a_ul = np.array(
        [6.4e6, 3.8e6, 8.5e6, 4.45e7, 2.45e7, 1.86e7, 3.31e7, 1.53e7, 2.15e7, 1.89e7]
    )
    wl_grid = np.concatenate([w + np.linspace(-0.25e-9, 0.25e-9, 17) for w in wl_lines])
    wl_mid = 0.5 * (wl_grid[0] + wl_grid[-1])
    wl_half = 0.5 * (wl_grid[-1] - wl_grid[0])
    xi = (wl_grid - wl_mid) / wl_half

    def forward_6p(u: np.ndarray) -> np.ndarray:
        t_ev = float(np.exp(u[0]))
        n_tot = float(np.exp(u[1]))
        sig_m = float(np.exp(u[2])) * 1e-9
        b0 = float(np.exp(u[3]))
        s_r = float(u[4])
        s_b = float(u[5])
        weights = g_up * np.exp(-e_up / t_ev)
        n_u = n_tot * weights / np.sum(weights)
        lines = np.zeros_like(wl_grid)
        for w0, nu, a in zip(wl_lines, n_u, a_ul, strict=True):
            lines += (nu * a * 1e-18) * np.exp(-0.5 * ((wl_grid - w0) / sig_m) ** 2)
        resp = 1.0 + s_r * xi
        bg = b0 * (1.0 + s_b * xi)
        return np.maximum(resp * (lines + bg), 1.0)

    u0 = np.array([np.log(1.2), np.log(4.0e14), np.log(0.06), np.log(120.0), 0.0, 0.0])
    y0 = forward_6p(u0)
    sigma_y = np.sqrt(y0 + 36.0)
    jac = finite_difference_jacobian(forward_6p, u0)
    w_jac = standardized_sensitivity(jac, np.ones(6), sigma_y)
    fish = fisher_diagnostics(w_jac)
    assert fish.correlation_matrix is not None and fish.covariance is not None

    fig, (ax1, ax2, ax3) = plt.subplots(
        1, 3, figsize=(WIDTH_IN, 2.35), constrained_layout=True
    )
    ax1.semilogy(np.arange(1, 7), fish.singular_values, "o-", color=COLOR_BLUE, ms=3.8)
    ax1.set_xticks(range(1, 7))
    ax1.set_xlabel("奇异模态序数")
    ax1.set_ylabel(r"奇异值 $s_k$")
    ax1.set_title(rf"(a) 奇异值谱 ($\kappa={fish.condition_number:.0f}$)", fontsize=8.4)
    clean_ax(ax1)

    im = ax2.imshow(fish.correlation_matrix, vmin=-1.0, vmax=1.0, cmap="RdBu_r")
    labels = [
        r"$\ln T_{\mathrm{exc}}$",
        r"$\ln N$",
        r"$\ln\sigma$",
        r"$\ln B_0$",
        r"$s_R$",
        r"$s_B$",
    ]
    ax2.set_xticks(range(6))
    ax2.set_yticks(range(6))
    ax2.set_xticklabels(labels, rotation=45, fontsize=6.8)
    ax2.set_yticklabels(labels, fontsize=6.8)
    for i in range(6):
        for j in range(6):
            val = fish.correlation_matrix[i, j]
            ax2.text(
                j,
                i,
                f"{val:.1f}",
                ha="center",
                va="center",
                fontsize=5.8,
                color="#FFFFFF" if abs(val) > 0.6 else COLOR_TEXT,
            )
    ax2.set_title("(b) 6 参数相关矩阵", fontsize=8.4)
    fig.colorbar(im, ax=ax2, fraction=0.046, pad=0.03)

    # Panel (c): 2D marginal confidence ellipse for (delta ln T_exc, delta s_R)
    sub_cov = fish.covariance[np.ix_([0, 4], [0, 4])]
    eigvals, eigvecs = np.linalg.eigh(sub_cov)
    angles = np.linspace(0.0, 2.0 * np.pi, 240)
    unit = np.vstack((np.cos(angles), np.sin(angles)))
    for dchi2, lbl, ls, col in (
        (2.30, r"$68.3\%\ (\Delta\chi^2=2.30)$", "-", COLOR_BLUE),
        (5.99, r"$95\%\ (\Delta\chi^2=5.99)$", "--", COLOR_ORANGE),
    ):
        pts = eigvecs @ (np.sqrt(dchi2 * eigvals)[:, None] * unit)
        ax3.plot(pts[0], pts[1], color=col, ls=ls, label=lbl)
    cond_std_t = 1.0 / np.sqrt(fish.information_matrix[0, 0])
    ax3.plot([-cond_std_t, cond_std_t], [0.0, 0.0], color=COLOR_TEAL, lw=2.2, label="固定冗余")
    ax3.set_xlabel(r"$\delta\ln T_{\mathrm{exc}}$")
    ax3.set_ylabel(r"$\delta s_R$")
    ax3.set_title("(c) 边缘置信椭圆", fontsize=8.4)
    ax3.legend(frameon=False, loc="upper left", fontsize=6.2)
    clean_ax(ax3)

    save_figure(fig, "tb10_fisher_identifiability")


def fig11_architecture_ci() -> None:
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.3))
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.axis("off")

    ax.text(0.23, 0.94, "离线全栈薄适配架构", ha="center", fontsize=8.6, color=COLOR_BLUE)
    draw_box(
        ax,
        0.02,
        0.71,
        0.42,
        0.17,
        "前端 React + TS + Vite\n离线零 CDN · 禁二次聚合",
        edge=COLOR_BLUE,
        fontsize=7.2,
    )
    draw_box(
        ax,
        0.02,
        0.44,
        0.42,
        0.18,
        "后端 FastAPI 薄适配层\n显式 cast · 缺数据 200/409",
        edge=COLOR_BLUE,
        fontsize=7.2,
    )
    draw_box(
        ax,
        0.02,
        0.10,
        0.42,
        0.24,
        "核心数值库 (<40 核模块)\n"
        "atomic / kinetics / spectra / infer\nPydantic 磁盘 + Dataclass 内存",
        edge=COLOR_ORANGE,
        fill="#FBF6F3",
        fontsize=7.1,
    )
    draw_arrow(ax, 0.23, 0.70, 0.23, 0.63)
    draw_arrow(ax, 0.23, 0.43, 0.23, 0.35)

    ax.text(
        0.74, 0.94, "GitHub Actions 洁净室 CI 门禁", ha="center", fontsize=8.6, color=COLOR_ORANGE
    )
    draw_box(
        ax,
        0.50,
        0.73,
        0.48,
        0.15,
        "触发：PR 全量 / push main (忽略 docs)\n并发取消 + 手动 full 清单",
        edge=COLOR_GRAY,
        fontsize=7.1,
    )
    draw_box(
        ax,
        0.50,
        0.42,
        0.23,
        0.23,
        "Job: quality\nPy 3.12 / 3.13\nruff + mypy\n过滤 pytest",
        edge=COLOR_BLUE,
        fontsize=7.0,
    )
    draw_box(
        ax,
        0.75,
        0.42,
        0.23,
        0.23,
        "Job: frontend\nNode 22\nnpm ci + oxlint\nvite build",
        edge=COLOR_BLUE,
        fontsize=7.0,
    )
    draw_box(
        ax,
        0.50,
        0.10,
        0.48,
        0.22,
        "CI 配置自守护单元测试\nBaseLoader 防 YAML 'on' 陷阱\n本地等价门禁：arspec-verify",
        edge=COLOR_ORANGE,
        fill="#FBF6F3",
        ls="--",
        fontsize=7.1,
    )
    draw_arrow(ax, 0.615, 0.72, 0.615, 0.66, color=COLOR_ORANGE)
    draw_arrow(ax, 0.865, 0.72, 0.865, 0.66, color=COLOR_ORANGE)
    draw_arrow(ax, 0.615, 0.41, 0.65, 0.33, color=COLOR_ORANGE, ls="--")
    draw_arrow(ax, 0.865, 0.41, 0.83, 0.33, color=COLOR_ORANGE, ls="--")

    save_figure(fig, "tb11_architecture_and_ci_pipeline")


def fig12_multi_agent_review() -> None:
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.15))
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.axis("off")

    draw_box(
        ax,
        0.02,
        0.62,
        0.28,
        0.28,
        "1. 统一规约事实源\nAGENTS.md + 协作规范\n科学红线 · 行尾冻结",
        edge=COLOR_GRAY,
        fontsize=7.1,
    )
    draw_box(
        ax,
        0.36,
        0.62,
        0.28,
        0.28,
        "2. 实现者（独立分支）\n改代码 · 确定性验算\nruff / mypy / pytest",
        edge=COLOR_BLUE,
        fontsize=7.1,
    )
    draw_box(
        ax,
        0.70,
        0.62,
        0.28,
        0.28,
        "3. 全新只读审查者\n零共享上下文 · 固定提交\n分级阻断结论",
        edge=COLOR_ORANGE,
        fill="#FBF6F3",
        fontsize=7.1,
    )

    draw_box(
        ax,
        0.08,
        0.08,
        0.36,
        0.28,
        "4. 实证留痕与交接闸门\ntodo.md 六项收尾留痕\n五项实证汇报 · 产物独立备份",
        edge=COLOR_BLUE,
        fontsize=7.1,
    )
    draw_box(
        ax,
        0.54,
        0.08,
        0.40,
        0.28,
        "5. 人类科学家最终签署权\n批准 PR 合并 · 判定物理适用性\n严禁机器自动将实验标为通过",
        edge=COLOR_ORANGE,
        fill="#FBF6F3",
        lw=1.05,
        fontsize=7.1,
    )

    draw_arrow(ax, 0.31, 0.76, 0.35, 0.76)
    draw_arrow(ax, 0.65, 0.76, 0.69, 0.76)
    draw_arrow(ax, 0.80, 0.61, 0.52, 0.61, color=COLOR_ORANGE, ls="--", rad=-0.22)
    draw_arrow(ax, 0.85, 0.61, 0.78, 0.37, color=COLOR_ORANGE)
    draw_arrow(ax, 0.53, 0.22, 0.45, 0.22, color=COLOR_BLUE)
    draw_arrow(ax, 0.24, 0.37, 0.16, 0.61, color=COLOR_GRAY, ls="--")

    ax.text(
        0.64,
        0.47,
        "存在 Critical / Required → 打回修复",
        ha="center",
        fontsize=7.2,
        color=COLOR_ORANGE,
    )
    save_figure(fig, "tb12_multi_agent_review_loop")


def main() -> int:
    configure_style()
    generators = [
        ("tb01_triple_coupling_pipeline", fig01_triple_coupling),
        ("tb02_air_vacuum_dispersion_jacobian", fig02_dispersion_jacobian),
        ("tb03_eedf_and_quadrature", fig03_eedf_quadrature),
        ("tb04_ar_4s4p_cr_topology", fig04_cr_topology),
        ("tb05_rate_matrix_equilibration", fig05_rate_matrix_equilibration),
        ("tb06_broadening_regimes", fig06_broadening_regimes),
        ("tb07_self_absorption_continuum", fig07_self_absorption_continuum),
        ("tb08_adaptive_vs_uniform_grid", fig08_adaptive_grid),
        ("tb09_instrument_noise_regimes", fig09_instrument_noise),
        ("tb10_fisher_identifiability", fig10_fisher_identifiability),
        ("tb11_architecture_and_ci_pipeline", fig11_architecture_ci),
        ("tb12_multi_agent_review_loop", fig12_multi_agent_review),
    ]
    for name, fn in generators:
        fn()
        print(f"Generated {name} (.svg/.pdf/.png)")
    print(f"All {len(generators)} textbook figures generated cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
