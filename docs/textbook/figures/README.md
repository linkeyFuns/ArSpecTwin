# 教材可复现规范图集（`docs/textbook/figures/`）

本目录存放《ArSpecTwin 跨学科教材》的全部 12 幅核心物理曲线、数值分析图与工程架构图。所有图稿均严格遵循项目 [科研图稿规范 v2](../../scientific_figure_style_20261030.zh.md) 与 [profile.json](../../assets/academic_figure_style_20261030/profile.json) 排版约束：

- **成品版式**：默认宽 `150 mm`（IOP 大图尺度基线），按最终尺寸直接排版，不做强行缩小；
- **字体与排印语义**：正文标签 `9 pt`、次级说明 `8 pt`、数学符号采用 STIX / Times 体系（量符号与运行索引斜体，单位与描述性下标正体，上下标自然缩小）；
- **色彩编码**：白底近黑文字（`#202020`），蓝（`#275D7F`）为主过程/基线，橙（`#A75425`，常配虚线）为对照/次级过程，灰（`#686868`）为坐标与辅助结构；
- **交付产物**：每幅图同步导出可编辑文字矢量 `svg/`、`pdf/`（`svg.fonttype = 'none'`、`pdf.fonttype = 42`）与 `300 dpi` 文档嵌入预览 `png/`；
- **科学边界**：所有数值曲线均直接调用 `src/arspectwin` 真实物理内核计算，无手填数据，均属于受控模拟假设（`simulation_assumption_only`）。

## 重建命令

```powershell
.venv\Scripts\python.exe docs/textbook/figures/generate_textbook_figures.py
```

## 图目清单

| 图号 | 文件前缀 | 对应章节 | 图型与唯一主要信息 |
|---|---|---|---|
| 图 1.1 | `tb01_triple_coupling_pipeline` | 第 1 章 | 低温氩 OES 三重耦合（等离子体 × 传输 × 仪器）与正演–反演闭环 |
| 图 2.1 | `tb02_air_vacuum_dispersion_jacobian` | 第 2 章 | Peck–Reeder 标准空气色散偏移 $\lambda_{\mathrm{vac}}-\lambda_{\mathrm{air}}$ 与谱密度 Jacobian |
| 图 3.1 | `tb03_eedf_and_quadrature` | 第 3 章 | Maxwellian EEDF 与 $u=\sqrt{E}$ 代换下 4 点 Gauss–Legendre 精度对比 |
| 图 4.1 | `tb04_ar_4s4p_cr_topology` | 第 4 章 | Ar I 15 态（基态 + 4 个 $4s$ + 10 个 $4p$ ）139 过程约化 CR 能级拓扑 |
| 图 5.1 | `tb05_rate_matrix_equilibration` | 第 5 章 | 奇异速率矩阵未缩放 vs. QR+行平衡缩放的条件数与残差及 15 态稳态布居 |
| 图 6.1 | `tb06_broadening_regimes` | 第 6 章 | Ar I 811.5 nm 在 DCMS 与 HiPIMS 工况下的五大物理展宽分解与 Voigt 线型 |
| 图 7.1 | `tb07_self_absorption_continuum` | 第 7 章 | 均匀平板传输因子、4s 自吸收线芯饱和与电子–离子连续谱 |
| 图 8.1 | `tb08_adaptive_vs_uniform_grid` | 第 8 章 | 宽波段自适应非均匀源网格与均匀网格的采样密度及积分误差对比 |
| 图 9.1 | `tb09_instrument_noise_regimes` | 第 9 章 | 阵列光谱仪伪 Voigt ILSF、像素分箱与读噪/散粒/饱和三区信噪比 |
| 图 12.1 | `tb10_fisher_identifiability` | 第 12 章 | 六参数计数域反演的奇异值谱、Fisher 相关矩阵与参数补偿置信椭圆 |
| 图 14.1 / 16.1 | `tb11_architecture_and_ci_pipeline` | 第 14、16 章 | 小计算核 + 全栈薄适配架构与 GitHub Actions CI 三并行作业门禁 |
| 图 17.1 / 18.1 | `tb12_multi_agent_review_loop` | 第 17、18 章 | 基于 `AGENTS.md` 的人机分工与实现者–独立只读审查者–人类签署闭环 |
