# 第 8 章｜CLI 与 Python API 自动化指南

> [← 上一章：离线全栈工作台功能参考](./ch07_workbench_reference.md) · [返回总目录](./README.md) · [下一章：可追溯性、防静默错误与实验门禁 →](./ch09_provenance_and_gates.md)

## 8.1 `arspec` 命令行接口（CLI）分组参考

`arspec`（入口 `src/arspectwin/cli.py`）基于 Typer 构建，按科研环节划分为八个子命令组：

| 命令组 | 典型用途 | 示例命令 |
|---|---|---|
| `arspec info` | 查看包版本、环境与子命令概览 | `.venv\Scripts\arspec info` |
| `arspec data` | 原子快照与速率导入、LXCat 映射检查、BOLSIG+ 请求包准备与校验 | `.venv\Scripts\arspec data validate <snapshot.yaml>` |
| `arspec instrument` | 光谱仪配置校验、标定采集请求准备与校验、电子学快照校验 | `.venv\Scripts\arspec instrument validate configs\instruments\generic_silicon_oes_v1.yaml` |
| `arspec model` | CR 拓扑/4s 弛豫校验、M1 选线审计/筛选/鲁棒性与标定偏差分析 | `.venv\Scripts\arspec model validate-cr configs\models\ar_i_4s4p_cr_topology_v0.1.0.yaml <atomic.yaml>` |
| `arspec simulate` | 合成契约校验、M1 预览生成与校验、场景对比 | `.venv\Scripts\arspec simulate validate-config configs\simulate\tiny_synthetic_contract_v0.1.0.yaml` |
| `arspec experiment` | `EXP-AR` 接收校验、观测与预处理只读检查、前向试算校验 | `.venv\Scripts\arspec experiment validate-intake <intake.yaml> <raw_root> --report-path <out.json>` |
| `arspec gate` | M2/G2 阶段门就绪度审计（永不自动提升为“通过”） | `.venv\Scripts\arspec gate audit-m2-g2 configs\gates\ar_i_m2_g2_readiness_v0.1.0.yaml . <out.json>` |
| `arspec review` | 校验物理输入人工复核决定文件与待审包的哈希绑定 | `.venv\Scripts\arspec review validate-physical-input-decision <packet.json> <decision.yaml>` |

所有 CLI 命令均遵守**不覆盖已有输出目录**原则；重复运行时需显式指定新输出目录。

## 8.2 在 Python 中直接调用核心 API

对于批量参数扫描或定制分析脚本，推荐直接使用项目内 `.venv` 解释器调用 `src/arspectwin` 的核心计算接口，避免绕过单位与哈希校验：

### 最小 M1 正演 + 通用光谱仪调用范式

```python
from pathlib import Path
import numpy as np

from arspectwin.atomic.io import load_atomic_snapshot
from arspectwin.atomic.selection import match_line_selection
from arspectwin.instrument.config import load_general_spectrometer_config
from arspectwin.instrument.general import simulate_general_spectrometer
from arspectwin.spectra.atomic import atomic_m1_spectrum

# 1. 加载经校验的原子快照、线表与通用仪器配置（自动换算为 SI 米制）
snapshot = load_atomic_snapshot(Path("data/processed/ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml"))
transitions = match_line_selection(snapshot, Path("configs/models/ar_i_m0_line_selection_v0.1.0.yaml"))
instrument = load_general_spectrometer_config(Path("configs/instruments/generic_silicon_oes_v1.yaml"))

# 2. 构造真空波长网格（SI 单位：m）并计算薄极限 M1 源谱
wavelength_m = np.linspace(650e-9, 950e-9, 30001)
spectrum = atomic_m1_spectrum(
    snapshot=snapshot,
    transitions=transitions,
    wavelength_m=wavelength_m,
    excitation_temperature_eV=1.5,
    total_upper_column_density_m2=1.0e17,
    gaussian_sigma_m=0.02e-9,
    wavelength_medium="vacuum",
)

# 3. 通过通用光谱仪数字孪生获得像素积分与期望计数
observation = simulate_general_spectrometer(
    wavelength_m=spectrum.wavelength_m,
    spectral_radiance=spectrum.spectral_radiance,
    instrument=instrument,
)
```

### 自动化脚本编写守则

1. **显式声明介质与单位**：新脚本应始终传入 `wavelength_medium="vacuum"`（或 `"air"`），并确保源谱与仪器配置处于同一波长介质；
2. **绝不修改原始数据与冻结报告**：自定义分析输出一律写入 `reports/` 或新建独立目录，不入库、不覆盖历史目录；
3. **复用核心验证器**：输出批量结果时，优先复用既有 manifest/SHA-256 写入与验证逻辑，确保每次批量运行可独立复验。

---

> [← 上一章：离线全栈工作台功能参考](./ch07_workbench_reference.md) · [返回总目录](./README.md) · [下一章：可追溯性、防静默错误与实验门禁 →](./ch09_provenance_and_gates.md)
