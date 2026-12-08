> [← 上一章：第 1 章 OES 与数字孪生导论](./ch01_oes_and_digital_twin.md) · [返回总目录](./README.md) · [下一章：第 3 章 EEDF 与碰撞速率积分 →](./ch03_eedf_and_rate_integration.md)

# 第 2 章 原子光谱数据、SI 单位制与光谱坐标变换

> **本章学科坐标**：原子与发射光谱学（核心） · 科学计算（核心） · 软件工程（核心） · 等离子体物理（支撑）

### 学习目标

学完本章后，读者应当能够：

1. 读懂中性氩原子（ $\mathrm{Ar\ I}$ ）与一价氩离子（ $\mathrm{Ar\ II}$ ）的电子组态、Racah / $jK$ 耦合记号与 Paschen 记号（`1s2`–`1s5`、`2p1`–`2p10`），从角动量与宇称选择定则解释亚稳态与共振态的物理成因；
2. 理解 NIST ASD TSV 与 LXCat 截面文件的工程格式特点，掌握 `src/arspectwin/atomic/nist.py` 的分段表头解析、本地权威过滤、`species` 参数扩展与数据许可状态管理；
3. 掌握 ArSpecTwin 的国际单位制（SI）硬契约（磁盘 YAML 使用 $\mathrm{nm}$ / $\mathrm{eV}$ 便于人读，计算内核一律使用 $\mathrm{m}$ / $\mathrm{J}$ ）与 Pydantic `StrictModel` 静态防御设计；
4. 熟练推导真空光谱坐标（ $\lambda_{\mathrm{vac}}, \nu, \omega, \tilde{\sigma}$ ）及 Peck–Reeder（1972）标准空气色散关系 $n(\lambda_{\mathrm{vac}})$ 下的谱密度 Jacobian 变换，严格证明“为何像素分箱积分不可重复乘密度 Jacobian”；
5. 透彻理解双光子能量约定（`TABULATED_WAVELENGTH` vs. `LEVEL_ENERGY_DIFFERENCE`）的 $+2.7\times 10^{-4}$ 差异来源、冻结产物兼容性权衡，并复盘 L2 审查中捕获的 `cr.py` 跨层耦合经典缺陷；
6. 掌握单次字节读取 + SHA-256 绑定、`verified`/`unchecked` 完整性语义以及 `.gitattributes` 首行 `* -text` 保护跨平台内容哈希的底层机制。

---

## 2.1 氩原子（Ar I）与一价氩离子（Ar II）能级结构与光谱记号

构建氩等离子体发射光谱正演模型的第一步，不是急着写代码，而是精确读懂每一条原子跃迁记录背后的量子力学含义。一旦混淆了角动量耦合方案、简并度 $g = 2J + 1$ 或亚稳态选择定则，后续的碰撞–辐射矩阵与自吸收光学厚度将全盘皆错。

### 2.1.1 闭壳层基态与 $3p^5 nl$ 激发组态

中性氩原子（核电荷数 $Z = 18$ ，光谱记号 $\mathrm{Ar\ I}$ ）的基态电子组态为全满闭壳层：

$$
1s^2\,2s^2\,2p^6\,3s^2\,3p^6 \quad (^1S_0,\; J = 0,\; g_0 = 2J+1 = 1,\; E_0 = 0\,\mathrm{eV},\; \text{偶宇称})
$$

由于 $3p^6$ 闭壳层极为稳定，中性氩的第一电离能高达 $E_{\mathrm{ion}}(\mathrm{Ar\ I}) = 15.75961\,\mathrm{eV}$ ，最低激发态能量也高达 $11.548\,\mathrm{eV}$ 。当一个 $3p$ 电子被激发到外壳层 $nl$ （如 $4s$ 或 $4p$ ）时，剩余的原子实（ion core）为 $3s^2 3p^5$ 构型（等价于一个 $3p$ 空穴），其基态为自旋–轨道劈裂形成的双态（doublet）：

- **下原子实态**： $3p^5\,^2P^\circ_{3/2}$ （总角动量 $j_c = 3/2$ ，简并度 $g = 4$ ，相对能量 $0\,\mathrm{eV}$ ）；
- **上原子实态**： $3p^5\,^2P^\circ_{1/2}$ （总角动量 $j_c = 1/2$ ，简并度 $g = 2$ ，相对能量 $0.177493\,\mathrm{eV}$ ）。

> **物理关联**：这两个原子实态恰恰就是**一价氩离子（ $\mathrm{Ar\ II}$ ）的基态双重态**！在 ArSpecTwin 层次 2 的 Ar II 截断配分函数模块中（见 `docs/PHYSICS_MODELS.md` 与 `backend/broadband_ar_i.py`），基态双重态正是显式取 $3p^5\,^2P^\circ_{3/2}\,(g=4, E=0\,\mathrm{eV})$ 与 $3p^5\,^2P^\circ_{1/2}\,(g=2, E=0.177493\,\mathrm{eV})$ 。这 $0.1775\,\mathrm{eV}$ 的自旋–轨道劈裂贯穿了整个中性氩的 $3p^5 4s$ 与 $3p^5 4p$ 激发能级流形，将它们天然分裂为隶属于 $j_c = 3/2$ 与 $j_c = 1/2$ 两个电离限的子族。

### 2.1.2 从 $LS$ 耦合到 Racah（ $jK$ ）耦合与 Paschen 记号

在轻原子（如 $\mathrm{He}, \mathrm{C}, \mathrm{O}$ ）中，电子间静电排斥远强于自旋–轨道相互作用，适用 Russell–Saunders 耦合（ $LS$ 耦合）。但在较重的稀有气体（ $\mathrm{Ne}, \mathrm{Ar}, \mathrm{Kr}, \mathrm{Xe}$ ）的 $p^5 nl$ 激发态中，内层 $3p^5$ 原子实的自旋–轨道耦合强于激发电子 $nl$ 与原子实之间的残余静电耦合，而激发电子自身的自旋–轨道相互作用最弱。此时必须采用 **Racah 耦合**（又称 **$jK$ 耦合**或 $j_1 l$ 耦合）：

1. 原子实的轨道角动量与自旋先耦合为原子实总角动量 $\mathbf{j} _ c$ （取值 $3/2$ 或 $1/2$ ）；
2. $\mathbf{j} _ c$ 再与激发电子的轨道角动量 $\mathbf{l}$ 耦合，生成中间量子数 $\mathbf{K} = \mathbf{j} _ c + \mathbf{l}$ ；
3. 最后 $\mathbf{K}$ 与激发电子的自旋 $\mathbf{s}$ （ $s=1/2$ ）耦合，得到原子总角动量 $\mathbf{J} = \mathbf{K} + \mathbf{s}$ ，故每个 $K$ 通常劈裂成一对紧密的能级（ $J = K \pm 1/2$ ）。

在 NIST ASD 标准写法中，Racah 耦合项记作 $(^2P^\circ_{j_c})\,nl\;^2[K]^\circ_J$ （其中上标 `2` 代表 $2s+1=2$ ，上标 `°` 或文本中的 `*` 表示奇宇称，无上标表示偶宇称）。由于 Racah 记号较长，低温等离子体光谱学界在文献与日常交流中普遍沿用历史悠久的 **Paschen 记号**：将 $3p^5 4s$ 的 4 个能级按能量**从高到低**编为 `1s2`、`1s3`、`1s4`、`1s5`（注意数字越大能量越低！），将 $3p^5 4p$ 的 10 个能级按能量从高到低编为 `2p1` 至 `2p10`。

### 2.1.3 $\mathrm{Ar\ I}$ $4s$ 与 $4p$ 完整能级台账与亚稳态选择定则

表 2.1 汇总了 ArSpecTwin 本地权威快照 `data/processed/ar_i_4p4s_650_950_nist_asd_5.12_20260911.yaml` 中的全部 14 个激发能级（NIST ASD v5.12 实测数据），并列出其 Paschen 记号、Racah 组态、能量、统计权重 $g = 2J + 1$ 、物理角色及代表强线：

| Paschen | NIST 组态与 Racah 项（含 $J$ ） | 能量 $E_i$ ( $\mathrm{eV}$ ) | $g_i$ | 物理角色 / 特征说明 | 典型关联跃迁（空气波长, $\mathrm{nm}$ ） |
|---|---|---:|---:|---|---|
| `1s5` | $3p^5(^2P^\circ_{3/2})4s\;^2[3/2]^\circ,\; J=2$ | `11.54835442` | 5 | **亚稳态（Metastable）**： $\Delta J=2$ 禁戒电偶极（E1）回基态 | 811.5311, 763.5106, 696.5431, 912.2967 下态 |
| `1s4` | $3p^5(^2P^\circ_{3/2})4s\;^2[3/2]^\circ,\; J=1$ | `11.62359272` | 3 | **共振态（Resonant）**：E1 允许回基态（106.67 nm VUV） | 751.4652, 810.3693, 738.3980 下态 |
| `1s3` | $3p^5(^2P^\circ_{1/2})4s\;^2[1/2]^\circ,\; J=0$ | `11.72316039` | 1 | **亚稳态（Metastable）**： $J=0\to 0$ 严格单光子禁戒 | 794.8176 下态 |
| `1s2` | $3p^5(^2P^\circ_{1/2})4s\;^2[1/2]^\circ,\; J=1$ | `11.82807116` | 3 | **共振态（Resonant）**：E1 允许回基态（104.82 nm VUV） | 750.3869, 826.4522 下态 |
| `2p10` | $3p^5(^2P^\circ_{3/2})4p\;^2[1/2],\; J=1$ | `12.90701530` | 3 | $4p$ 最低能级，近红外强线 | 912.2967 (`→1s5`) |
| `2p9` | $3p^5(^2P^\circ_{3/2})4p\;^2[5/2],\; J=3$ | `13.07571571` | 7 | **唯一单分支 $4p$ 态**：仅能向 `1s5`（ $J=2$ ）做 E1 跃迁 | 811.5311 (`→1s5`，极强、易自吸收) |
| `2p8` | $3p^5(^2P^\circ_{3/2})4p\;^2[5/2],\; J=2$ | `13.09487256` | 5 | 中强分支态 | 801.4786 (`→1s5`) |
| `2p7` | $3p^5(^2P^\circ_{3/2})4p\;^2[3/2],\; J=1$ | `13.15314387` | 3 | 共振/亚稳混合分支 | 810.3693 (`→1s4`) |
| `2p6` | $3p^5(^2P^\circ_{3/2})4p\;^2[3/2],\; J=2$ | `13.17177770` | 5 | 亚稳态强耦合上态 | 763.5106 (`→1s5`) |
| `2p5` | $3p^5(^2P^\circ_{3/2})4p\;^2[1/2],\; J=0$ | `13.27303810` | 1 | $J=0$ 上态，仅可向 $J=1$ 共振态跃迁 | 751.4652 (`→1s4`) |
| `2p4` | $3p^5(^2P^\circ_{1/2})4p\;^2[3/2],\; J=1$ | `13.28263902` | 3 | $j_c=1/2$ 核亚稳态耦合上态 | 794.8176 (`→1s3`) |
| `2p3` | $3p^5(^2P^\circ_{1/2})4p\;^2[3/2],\; J=2$ | `13.30222747` | 5 | **分支比校准上态 A** | 706.7218 (`→1s5`) 与 738.3980 (`→1s4`) |
| `2p2` | $3p^5(^2P^\circ_{1/2})4p\;^2[1/2],\; J=1$ | `13.32785705` | 3 | **分支比校准上态 B** | 696.5431 (`→1s5`) 与 826.4522 (`→1s2`) |
| `2p1` | $3p^5(^2P^\circ_{1/2})4p\;^2[1/2],\; J=0$ | `13.47988682` | 1 | $4p$ 最高能级，基态直接激发主导的经典诊断线 | 750.3869 (`→1s2`), 667.7282 (`→1s4`) |

> **物理洞察——选择定则决定等离子体动力学**：电偶极辐射（E1）必须同时满足宇称反转（奇 $\leftrightarrow$ 偶）以及 $\Delta J = 0, \pm 1$ （且 $J=0 \not\to J=0$ ）。据此立刻可以解释表 2.1 中三个至关重要的物理事实：
> 1. 四个 $4s$ 能级全为奇宇称，而基态 $3p^6\,^1S_0$ 为偶宇称且 $J=0$ ：因此只有 $J=1$ 的 `1s4` 与 `1s2` 可以通过真空紫外（VUV）共振跃迁直接退激回基态；而 $J=2$ 的 `1s5`（ $\Delta J=2$ ）与 $J=0$ 的 `1s3`（ $0 \not\to 0$ ）无法通过电偶极辐射回基态，辐射寿命高达数十秒，成为巨大的激发能量蓄水池——**亚稳态**；
> 2. 十个 $4p$ 能级全为偶宇称，因此它们**不能**直接电偶极辐射回偶宇称的基态，必须先辐射退激到奇宇称的 $4s$ 流形，这就是为何 650–950 nm 的 $4p \to 4s$ 谱线如此耀眼；
> 3. `2p9` 的总角动量 $J=3$ ，在四个 $4s$ 能级中只有 `1s5` 满足 $J=2$ （ $|\Delta J|=1$ ），故 811.5311 nm 成为 `2p9` 唯一的辐射出口（分支比 100%），这使得 811.53 nm 既是最亮的 Ar I 谱线，也对 `1s5` 亚稳态的阶跃激发与自吸收高度敏感。

---

## 2.2 公开权威原子数据库与工程解析

严谨的等离子体模拟严禁“手敲文献表格数字进源码”。ArSpecTwin 的所有原子与碰撞数据均锚定于两类国际公开权威数据库，并配有严格防御畸形输入与隐式改写的本地解析器。

### 2.2.1 NIST ASD 与 LXCat 的分工与格式陷阱

1. **NIST Atomic Spectra Database (ASD v5.12)**：提供经过临界评估的原子/离子能级能量 $E_i, E_k$ （ $\mathrm{eV}$ ）、统计权重 $g_i, g_k$ 、观测波长与 Ritz 波长（ $\mathrm{nm}$ ）、爱因斯坦自发辐射系数 $A_{ki}$ （ $\mathrm{s^{-1}}$ ）及精度等级代码（`Acc`，如 `B+` 表示 $\le 7\%$ 、`B` 表示 $\le 10\%$ ）。
   - **真实工程陷阱**：通过 NIST Web 表单导出制表符分隔（TSV）文件时，远程服务往往会返回比请求更宽的波段，且在 200 nm 真空/空气切换边界附近或分页处**重复插入表头行**（如先出现 `obs_wl_vac(nm)`，200 nm 以上切换为 `obs_wl_air(nm)`）；数值字段中还常夹带等号、方括号或相对强度注记（如 `1000*`、`[11.548]`、`150bl`）。
2. **LXCat（Plasma Data Exchange Project）**：提供按块（block）组织的电子–原子碰撞截面表（`ELASTIC`、`EFFECTIVE`、`EXCITATION`、`IONIZATION`、`ATTACHMENT`），头部用 `DATABASE:` 声明贡献数据库（如 Puech 或 NGFSRDW），数据表由至少 5 个短横线 `-----` 包裹，列单位显式声明为 `Energy (eV) | Cross section (m2)`（解析实现见 `src/arspectwin/atomic/lxcat.py::parse_lxcat_cross_sections`）。

### 2.2.2 解剖 `src/arspectwin/atomic/nist.py`：分段表头解析与 `species` 扩展

打开 `src/arspectwin/atomic/nist.py::snapshot_from_nist_asd_tsv`，可以看到五个针对科研数据完整性的关键工程设计：

1. **单次字节读取与哈希绑定**：调用 `read_verified_bytes(file_path, expected_sha256)` 一次性把原始 TSV 读入内存字节串 `content`，对**同一份字节**计算 `source_hash` 并解码解析，杜绝“先校验磁盘文件 A，再重新打开读到已被修改的文件 B”的 TOCTOU（Time-of-Check to Time-of-Use）漏洞；
2. **动态分段表头切换与介质锁定**：循环逐行扫描时，每当遇到首列以 `obs_wl` 开头的表头行，即调用 `_header_medium(new_header)` 严格校验：
   - 首列只能是 `obs_wl_air(nm)`（锁定 `WavelengthMedium.AIR`）或 `obs_wl_vac(nm)`（锁定 `WavelengthMedium.VACUUM`），任何未知单位立即抛错；
   - 同时断言 `ritz_wl_*`、`Ei(eV)`、`Ek(eV)`、`Aki(s^-1)` 存在且唯一，防止静默误读 $\mathrm{cm^{-1}}$ 或 $\text{\AA}$ 单位列；
3. **观测波长（Observed）vs. Ritz 波长（Ritz）**：
   - **观测波长**：实验室光谱仪直接测得的谱线中心波长；
   - **Ritz 波长**：依据组合原理从上下能级能量差精确反算的理论波长 $\lambda_{\mathrm{Ritz,vac}} = hc / (E_u - E_l)$ （再经标准空气色散折算为空气 Ritz 波长）。
   - 解析器通过 `require_observed_wavelength` 开关控制：对 M1 650–950 nm 基准快照设为 `True`（只保留有实测波长的跃迁）；对 200–1100 nm 宽波段快照设为 `False`，优先取 `observed`，缺省时回退至 `ritz`，并在每条 `Transition` 上用 `wavelength_kind`（`OBSERVED` / `RITZ`）如实留痕，同时保存两个原始值；
4. **精确简并度与确定性内容寻址 ID**：`_degeneracy` 用 `Decimal` 解析原始文本 token，防止浮点舍入掩盖非法的小数统计权重；能级 ID 与跃迁 ID 并非随机 UUID，而是对规范化身份串（`configuration|term|j_value|energy_eV`）取 SHA-256 前 12 位生成确定性主键（如 `ar-i-level-6d4b0125ffa8`）。2026-12-07 层次 2 引入 `species: str = "Ar I"` 参数后，自动生成物种前缀 `species_slug`（如 `ar-ii-level-...`、`ar-ii-transition-...`），无缝支持 `data/manifests/ar_ii_broadband_200_1100_v0.1.0.yaml` 中 1934 行原始数据里过滤出的 **296 条完整 Ar II 跃迁线**；
5. **数据权利与许可状态显式隔离（`LicenseStatus`）**：在 `src/arspectwin/schemas.py` 中，`SourceRecord.license_status` 仅允许三个枚举值：`REVIEWED`、`RESTRICTED`、`UNKNOWN`。`snapshot_from_nist_asd_tsv` 故意将机器解析产物的 `license_status` 默认标记为 `LicenseStatus.UNKNOWN`——**解析成功绝不等于获得再分发或商用许可**。例如 LXCat 贡献数据明确禁止再分发和商用，故仓库只提交来源清单 YAML（`data/manifests/`），从不把原始 TSV/TXT 混入版本库。

---

## 2.3 国际单位制（SI）硬契约与单位边界

火星气候探测者号（Mars Climate Orbiter, 1999）因英制与公制单位混用而坠毁，而在等离子体光谱代码中，最常见、最隐蔽的同类事故是把 $\mathrm{nm}$ 当成 $\mathrm{m}$ 、把 $\mathrm{cm^{-3}}$ 当成 $\mathrm{m^{-3}}$ 、把 $\mathrm{eV}$ 当成 $\mathrm{K}$ 或把半高全宽（FWHM）当成高斯标准差 $\sigma$ 。

ArSpecTwin 在全库推行一条不可妥协的**双层单位边界契约**：

- **外层配置与原子台账层（YAML / Pydantic）**：为了与 NIST ASD 及光谱仪工程习惯保持零心算误差，允许在磁盘配置和 `AtomicLevel` / `Transition` / `GeneralSpectrometerConfig` 中使用显式带单位后缀的工程单位，如 `wavelength_nm`、`energy_eV`、`ilsf_fwhm_nm`；
- **内层纯数值计算核（`spectra/`、`kinetics/`、`instrument/general.py`）**：**一切长度与波长参数强制使用国际单位制米（ $\mathrm{m}$ ）**，能量使用焦耳（ $\mathrm{J}$ ），体密度使用 $\mathrm{m^{-3}}$ ，柱密度使用 $\mathrm{m^{-2}}$ ，时间使用秒（ $\mathrm{s}$ ），立体角使用球面度（ $\mathrm{sr}$ ）。凡例外（如温度以 $\mathrm{eV}$ 表示时），函数参数名必须显式带有 `_eV` 后缀（如 `excitation_temperature_eV`、`electron_temperature_eV`），并借助 `scipy.constants` 中的 CODATA 精确常量（ $e = 1.602176634\times 10^{-19}\,\mathrm{C}$ ， $h = 6.62607015\times 10^{-34}\,\mathrm{J\,s}$ ， $c = 299792458\,\mathrm{m\,s^{-1}}$ ）完成转换：

  ```math
  \Delta E_{\mathrm{J}} = e \cdot \Delta E_{\mathrm{eV}}, \qquad \lambda_{\mathrm{m}} = 10^{-9}\,\lambda_{\mathrm{nm}}
  ```

### 2.3.1 唯一转换关口与 `StrictModel` 静态防线

单位换算绝不允许散落在各个计算函数内部，而是收束在明确的转换边界上。以仪器配置 `src/arspectwin/instrument/config.py::GeneralSpectrometerConfig` 为例：

- 继承自 `StrictModel`（`ConfigDict(extra="forbid", frozen=True)`）：任何拼写错误的字段名（例如误把 `wavelength_min_nm` 写成 `wavelength_min_m`）都会在加载阶段立刻抛出 `ValidationError`，绝不静默忽略；`frozen=True` 保证已校验的物理配置对象在内存中不可被下游代码偷偷篡改；
- `AtomicLevel` 与 `Transition` 进一步叠加 `allow_inf_nan=False`，并在 `AtomicSnapshot.validate_references` 中执行跨字段物理不变量检查：禁止重复 ID、禁止悬空 `source_id`/`level_id`、禁止跨物种跃迁（`upper.species != lower.species`）、强制 `upper.energy_eV > lower.energy_eV`；
- 当调用 `config.to_model()` 时，一次性将 `wavelength_min_nm`、`ilsf_wavelength_nm`、`ilsf_fwhm_nm`、`response_wavelength_nm` 乘以 `1e-9` 转为全米制的 `GeneralSpectrometerModel`，此后整个仪器数值管线不再出现任何 `1e-9` 魔法数字。

---

## 2.4 光谱坐标变换与标准空气色散

光谱实验与理论计算常常工作在不同的横坐标上：可见/近红外光栅光谱仪习惯用**标准空气波长** $\lambda_{\mathrm{air}}$ （ $\mathrm{nm}$ ），真空紫外与原子物理公式使用**真空波长** $\lambda_{\mathrm{vac}}$ （ $\mathrm{m}$ ），射频/激光干涉与辐射传输理论使用**频率** $\nu$ （ $\mathrm{Hz}$ ）或**角频率** $\omega$ （ $\mathrm{rad\,s^{-1}}$ ），而红外与能级表习惯用**真空波数** $\tilde{\sigma}$ （ $\mathrm{m^{-1}}$ 或 $\mathrm{cm^{-1}}$ ）。

### 2.4.1 真空基本光谱坐标关系

在真空中，光速 $c$ 为无色散常数，五个基本光谱坐标严格满足一一对应的单调变换（单位均为 SI，除非特别注明）：

$$
\nu = \frac{c}{\lambda_{\mathrm{vac}}},\qquad
\omega = 2\pi \nu = \frac{2\pi c}{\lambda_{\mathrm{vac}}},\qquad
\tilde{\sigma}_{\mathrm{m^{-1}}} = \frac{1}{\lambda_{\mathrm{vac}}},\qquad
\tilde{\sigma}_{\mathrm{cm^{-1}}} = \frac{10^{-2}}{\lambda_{\mathrm{vac}}}
$$

- **来源与适用条件**：真空电磁波色散关系（NIST Atomic Spectroscopy Compendium）；严格适用于**真空坐标**。切记：**标准空气波长 $\lambda_{\mathrm{air}}$ 不满足 $\nu = c / \lambda_{\mathrm{air}}$**，因为在空气介质中光速为 $c / n(\lambda_{\mathrm{vac}})$ ，正确关系为 $\nu = c / (n\lambda_{\mathrm{air}}) = c / \lambda_{\mathrm{vac}}$ 。

### 2.4.2 Peck–Reeder（1972）标准空气折射率公式与禁止外推原则

在可见与近红外波段（ $\lambda_{\mathrm{vac}} > 200\,\mathrm{nm}$ ），NIST ASD 采用 **Peck & Reeder (1972)** 的干燥标准空气（温度 $15\,^\circ\mathrm{C}$ 、大气压 $101\,325\,\mathrm{Pa}$ 、含 $0.033\%$ $\mathrm{CO_2}$ 、无水蒸气）折射率色散公式来定义标准空气波长与真空波长之间的换算：

$$
\lambda_{\mathrm{air}} = \frac{\lambda_{\mathrm{vac}}}{n(\lambda_{\mathrm{vac}})}
$$

令真空波数平方（以 $\mathrm{\mu m^{-1}}$ 为单位）为 $s^2 = (10^{-6}\,\mathrm{m} / \lambda_{\mathrm{vac}})^2$ ，Peck–Reeder 色散公式给出折射率超额量（refractivity）为：

$$
\big(n(\lambda_{\mathrm{vac}}) - 1\big)\times 10^{8} = 8060.51 + \frac{2\,480\,990}{132.274 - s^2} + \frac{17\,455.7}{39.32957 - s^2}
$$

- **公式来源**：E. R. Peck and K. Reeder, *J. Opt. Soc. Am.* **62**, 958–962 (1972)，亦为 NIST ASD 官方空气/真空换算公式；
- **适用边界（硬性约束）**： $\lambda_{\mathrm{vac}} \in [185\,\mathrm{nm},\; 1700\,\mathrm{nm}]$ 。在 `src/arspectwin/spectra/photon_energy.py::standard_air_refractive_index` 中，常量 `PECK_REEDER_VALID_VACUUM_WAVELENGTH_M = (185e-9, 1700e-9)` 对越界输入直接抛出 `ValueError`，**严禁向 VUV（ $<185\,\mathrm{nm}$ ，接近氧气 Schumann–Runge 吸收带，色散极点将导致公式发散）或中红外静默外推**。

为了精确求得空气波长到真空波长的逆变换（即解隐式方程 $\lambda_{\mathrm{vac}} = n(\lambda_{\mathrm{vac}})\,\lambda_{\mathrm{air}}$ ），`air_to_vacuum_wavelength` 并非简单套用一次近似 $n(\lambda_{\mathrm{air}})\,\lambda_{\mathrm{air}}$ ，而是采用**不动点迭代（fixed-point iteration）**：

$$
\lambda_{\mathrm{vac}}^{(k+1)} = n\!\left(\lambda_{\mathrm{vac}}^{(k)}\right)\lambda_{\mathrm{air}}
$$

由于空气折射率对波长的导数极小，压缩映射因子 $|\lambda_{\mathrm{air}} n'| \sim 10^{-5} \ll 1$ ，通常仅需 3–4 步迭代即可收敛至机器精度 `relative_tolerance = 1e-15`（若超过 50 步未收敛则显式报错，绝不返回近似值）。

让我们代入一条 Ar I 经典谱线感受量级：对 $\lambda_{\mathrm{air}} = 811.5311\,\mathrm{nm}$ ，有 $s^2 \approx (1/0.81175)^2 \approx 1.5176\,\mathrm{\mu m^{-2}}$ ，代入公式得 $n - 1 \approx 2.7496\times 10^{-4}$ ，于是真空波长 $\lambda_{\mathrm{vac}} \approx 811.7542\,\mathrm{nm}$ ，**空气与真空波长相差高达 $\Delta\lambda \approx 0.223\,\mathrm{nm}$**！对于一台分辨本领 $0.05\text{–}0.10\,\mathrm{nm}$ 的中/高分辨光栅光谱仪，这个偏移已经超过 2–4 个仪器线宽（FWHM），绝不可忽略。

---

## 2.5 谱密度 Jacobian 守恒的完整推导

在光谱物理与科学计算中，比“线中心偏移 $0.22\,\mathrm{nm}$ ”更常被写错的，是**谱密度（spectral density）在不同坐标之间的变换**。许多初学者以为把横轴从 $\lambda$ 换成 $\nu = c/\lambda$ 后，纵轴 $I_{\lambda}$ 保持不动就能画图，结果画出的光谱峰值位置甚至连能量守恒面积都彻底错误（例如著名的维恩位移定律在 $\lambda$ 空间与 $\nu$ 空间的峰值并不对应同一光子能量）。

### 2.5.1 真空坐标变换的能量守恒与 Jacobian 因子

谱密度 $I_x(x)$ 的物理本质是**单位光谱坐标区间内的辐射通量（或辐亮度）**。在任意微元区间内，物理能量（或光子数）必须与所选坐标系无关，即满足微分守恒：

$$
I_y(y)\,|\mathrm{d}y| = I_x(x)\,|\mathrm{d}x| \quad\Longrightarrow\quad I_y(y) = I_x(x)\,\left|\frac{\mathrm{d}x}{\mathrm{d}y}\right|
$$

- **适用条件**： $y = y(x)$ 在定义域内连续可微且严格单调（局部可逆）。由于 $\nu = c/\lambda$ 是递减映射（ $\mathrm{d}\nu/\mathrm{d}\lambda < 0$ ），积分变换时**必须取绝对导数**，并在对新坐标做数值积分时**按升序重排坐标轴**，否则梯形积分将得出负能量！

以真空波长 $\lambda$ （ $\mathrm{m}$ ）的谱辐亮度 $I_{\lambda}$ （ $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ）为基准，逐一求导得到全部六种单位的精确 Jacobian $|\mathrm{d}\lambda / \mathrm{d}y|$ （对照 `src/arspectwin/spectra/coordinates.py::_jacobian`）：

| 目标谱密度单位（`SpectralDensityUnit`） | 目标坐标 $y(\lambda)$ | Jacobian $J_y = \left\lvert\dfrac{\mathrm{d}\lambda}{\mathrm{d}y}\right\rvert$ | 谱密度变换式 $I_y = I_{\lambda} \cdot J_y$ |
|---|---|---|---|
| `PER_METRE` ( $\mathrm{m^{-1}}$ ) | $\lambda$ | $1$ | $I_{\lambda}$ |
| `PER_NANOMETRE` ( $\mathrm{nm^{-1}}$ ) | $10^9\lambda$ | $10^{-9}$ | $10^{-9} I_{\lambda}$ |
| `PER_HERTZ` ( $\mathrm{Hz^{-1}}$ ) | $c / \lambda$ | $\lambda^2 / c$ | $I_{\nu} = I_{\lambda}\,\dfrac{\lambda^2}{c}$ |
| `PER_RADIAN_PER_SECOND` ( $(\mathrm{rad\,s^{-1}})^{-1}$ ) | $2\pi c / \lambda$ | $\lambda^2 / (2\pi c)$ | $I_{\omega} = \dfrac{I_{\nu}}{2\pi} = I_{\lambda}\,\dfrac{\lambda^2}{2\pi c}$ |
| `PER_METRE_WAVENUMBER` ( $(\mathrm{m^{-1}})^{-1}$ ) | $1 / \lambda$ | $\lambda^2$ | $I_{\tilde{\sigma},\mathrm{m}} = I_{\lambda}\,\lambda^2$ |
| `PER_CENTIMETRE_WAVENUMBER` ( $(\mathrm{cm^{-1}})^{-1}$ ) | $10^{-2}/\lambda$ | $100\,\lambda^2$ | $I_{\tilde{\sigma},\mathrm{cm}} = 100\,I_{\lambda}\,\lambda^2$ |

在任意两个真空单位 $u \to v$ 之间变换时，代码利用链式法则写成极其干净的比值形式：

$$
I_v = I_u \cdot \frac{|\mathrm{d}\lambda / \mathrm{d}v|}{|\mathrm{d}\lambda / \mathrm{d}u|} = I_u \cdot \frac{J_v(\lambda)}{J_u(\lambda)}
$$

这正是 `src/arspectwin/spectra/coordinates.py::convert_spectral_density` 第 151 行的精确实现，并且该函数特意在文档字符串中警告：**仅接受真空谱密度；若原始数据处于空气波长坐标，必须先进行空气–真空色散变换**。

### 2.5.2 空气–真空介质变换的色散导数 Jacobian

将谱密度从空气波长 $\lambda_{\mathrm{air}}$ 换算到真空波长 $\lambda_{\mathrm{vac}}$ （或反之）时，很多教材和代码粗略地把折射率 $n$ 当成常数，写下近似 $I_{\lambda,\mathrm{vac}} \approx I_{\lambda,\mathrm{air}} / n$ 。在高精度全谱与守恒审计中，这种做法遗漏了空气折射率的色散导数 $n'(\lambda_{\mathrm{vac}}) = \mathrm{d}n / \mathrm{d}\lambda_{\mathrm{vac}}$ ！

对 $\lambda_{\mathrm{air}} = \lambda_{\mathrm{vac}} / n(\lambda_{\mathrm{vac}})$ 严格应用商的求导法则：

$$
\frac{\mathrm{d}\lambda_{\mathrm{air}}}{\mathrm{d}\lambda_{\mathrm{vac}}} = \frac{1}{n(\lambda_{\mathrm{vac}})} - \frac{\lambda_{\mathrm{vac}}\,n'(\lambda_{\mathrm{vac}})}{n(\lambda_{\mathrm{vac}})^2}
$$

其中，由 Peck–Reeder 公式对 $\lambda_{\mathrm{vac}}$ 求链式导数（注意 $\frac{\mathrm{d}(s^2)}{\mathrm{d}\lambda_{\mathrm{vac}}} = -\frac{2 s^2}{\lambda_{\mathrm{vac}}}$ ），解析得出：

$$
n'(\lambda_{\mathrm{vac}}) = -2\times 10^{-8}\,\frac{s^2}{\lambda_{\mathrm{vac}}}
\left[
\frac{2\,480\,990}{(132.274 - s^2)^2} + \frac{17\,455.7}{(39.32957 - s^2)^2}
\right] < 0
$$

- **物理直觉与数值量级**：在正常色散区（可见光至紫外），折射率随波长减小而单调增大，故 $n'(\lambda_{\mathrm{vac}}) < 0$ ，因此第二项 $-\lambda_{\mathrm{vac}} n' / n^2 > 0$ ，使得 $\frac{\mathrm{d}\lambda_{\mathrm{air}}}{\mathrm{d}\lambda_{\mathrm{vac}}} > \frac{1}{n}$ 。在近红外 800 nm 处，色散导数项约为 $4.92\times 10^{-6}$ ；但到了深紫外 200 nm 处，色散迅速变陡，色散导数项跃升至 $1.50\times 10^{-4}$ ，与 $n - 1 \approx 3.24\times 10^{-4}$ 处于同一量级！若忽略 $n'$ 项，在紫外波段做空气–真空谱密度转换将直接破坏 $10^{-4}$ 量级的总辐射能量守恒。
- **源码锚定**：上述导数公式精确实现于 `src/arspectwin/spectra/photon_energy.py::standard_air_refractive_index_derivative`，并由 `src/arspectwin/spectra/coordinates.py::wavelength_medium_jacobian` 组装为：
  - 从 `air` 转到 `vacuum`： $I_{\lambda,\mathrm{vac}} = I_{\lambda,\mathrm{air}} \cdot \left|\frac{\mathrm{d}\lambda_{\mathrm{air}}}{\mathrm{d}\lambda_{\mathrm{vac}}}\right|$ ；
  - 从 `vacuum` 转到 `air`： $I_{\lambda,\mathrm{air}} = I_{\lambda,\mathrm{vac}} \cdot \left|\frac{\mathrm{d}\lambda_{\mathrm{vac}}}{\mathrm{d}\lambda_{\mathrm{air}}}\right| = I_{\lambda,\mathrm{vac}} / \left|\frac{\mathrm{d}\lambda_{\mathrm{air}}}{\mathrm{d}\lambda_{\mathrm{vac}}}\right|$ 。

![图 2.1 Peck–Reeder 标准空气色散偏移与谱密度变换 Jacobian](./figures/png/tb02_air_vacuum_dispersion_jacobian.png)

### 2.5.3 能量辐亮度 vs. 光子辐亮度，以及“像素分箱不可重复乘 Jacobian”铁律

1. **能量辐亮度与光子辐亮度的换算**：单个真空波长为 $\lambda_{\mathrm{vac}}$ 的光子携带能量 $E_{\mathrm{ph}} = hc / \lambda_{\mathrm{vac}}$ （ $\mathrm{J}$ ）。因此，能量辐亮度 $I_{\mathrm{E}}$ （单位 $\mathrm{W\,m^{-2}\,sr^{-1}}$ 或谱密度 $\mathrm{W\,m^{-2}\,sr^{-1}\,m^{-1}}$ ）与光子辐亮度 $I_{\mathrm{ph}}$ （单位 $\mathrm{photons\,s^{-1}\,m^{-2}\,sr^{-1}}$ 或谱密度 $\mathrm{photons\,s^{-1}\,m^{-2}\,sr^{-1}\,m^{-1}}$ ）严格满足（见 `coordinates.py::energy_radiance_to_photon_radiance`）：

   ```math
   I_{\mathrm{ph}} = \frac{I_{\mathrm{E}}}{hc / \lambda_{\mathrm{vac}}} = I_{\mathrm{E}}\,\frac{\lambda_{\mathrm{vac}}}{hc}, \qquad
   I_{\mathrm{E}} = I_{\mathrm{ph}}\,\frac{hc}{\lambda_{\mathrm{vac}}}
   ```

   同一上能级 $u$ 的两条分支跃迁，**能量分支比**为 $A_1 \nu_1 / (A_2 \nu_2)$ ，而**光子分支比**为 $A_1 / A_2$ ；二者在宽波段（如 696.54 nm vs. 826.45 nm）相差约 $18.6\%$ ，在光电计数探测器（CCD/CMOS/PMT，响应直接正比于光子数而非能量）与能量辐射度计标定之间切换时务必分清。

2. **为何像素分箱积分（binned integral）绝对不能再乘一次密度 Jacobian？**
   假设某像素覆盖真空波长区间 $[\lambda_1, \lambda_2]$ ，其对应的频率区间为 $[\nu_2, \nu_1] = [c/\lambda_2, c/\lambda_1]$ 。该像素收集到的积分辐亮度为：

   ```math
   E_{\mathrm{bin}} = \int_{\lambda_1}^{\lambda_2} I_{\lambda}(\lambda)\,\mathrm{d}\lambda = \int_{\nu_2}^{\nu_1} I_{\nu}(\nu)\,\mathrm{d}\nu
   ```

   其物理量纲已经是 $\mathrm{W\,m^{-2}\,sr^{-1}}$ （积分量，不再带有“每单位波长”或“每单位频率”的分母！）。如果一个程序先调用 `integrate_pixels` 对像素完成了分箱积分，接着又把像素积分数组当成谱密度送进 `convert_spectral_density` 乘上 $\lambda^2/c$ ，就会造成**重复乘 Jacobian**的灾难性量纲错误。正因如此，ArSpecTwin 在 `docs/PHYSICS_MODELS.md` 与 `src/arspectwin/spectra/contract_v2.py` 中明确把带分母的谱密度数组（`spectral_density_W_m2_sr_m`）与不带分母的积分量数组（`integrated_line_radiance_W_m2_sr`、像素积分数组）在类型和字段命名上彻底隔离，并通过 `SpectralConservationAudit` 对每一次坐标系变换自动检验前后总积分相对误差与往返误差。

---

## 2.6 光子能量双约定的真实工程权衡与 L2 经典 Bug 复盘

本节取材于 ArSpecTwin 2026-12-02 至 2026-12-03 的真实代码审查与重构记录（见 `docs/notes/photon_energy_convention_20261202.zh.md` 与 `src/arspectwin/spectra/photon_energy.py`），它堪称科研软件工程中最具教学价值的案例之一。

### 2.6.1 两种光子能量约定为何相差 $+2.75\times 10^{-4}$ ？

计算光学薄谱线的积分能量辐亮度时，标准物理公式为：

$$
I_{ul} = \frac{N_u A_{ul} \Delta E_{ul}}{4\pi} \quad (\mathrm{W\,m^{-2}\,sr^{-1}})
$$

- **适用条件**：各向同性自发辐射、光学薄极限、 $N_u = \int n_u\,\mathrm{d}s$ 为上能级柱密度（ $\mathrm{m^{-2}}$ ）， $A_{ul}$ 为爱因斯坦自发辐射系数（ $\mathrm{s^{-1}}$ ）， $\Delta E_{ul}$ 为单光子能量（ $\mathrm{J}$ ）。

问题出在如何求 $\Delta E_{ul}$ ：
- **旧约定（`PhotonEnergyConvention.TABULATED_WAVELENGTH`）**：早期 M1（`spectra/atomic.py`）和约化 CR（`spectra/cr.py`）为了接口简洁，直接用原子表中的谱线波长计算 $\Delta E_{\mathrm{legacy}} = hc / \lambda_{\mathrm{tab}}$ 。然而，NIST 650–950 nm 快照中表列的是**标准空气波长** $\lambda_{\mathrm{air}}$ ！由于 $\lambda_{\mathrm{air}} = \lambda_{\mathrm{vac}} / n < \lambda_{\mathrm{vac}}$ ，由此算出的光子能量系统性偏高一个空气折射率超额量：

  ```math
  \frac{\Delta E_{\mathrm{legacy}}}{\Delta E_{\mathrm{gap}}} - 1 = \frac{hc / \lambda_{\mathrm{air}}}{(E_u - E_l)\,e} - 1 \approx n(\lambda_{\mathrm{vac}}) - 1 \approx +2.75\times 10^{-4}
  ```

- **新约定（`PhotonEnergyConvention.LEVEL_ENERGY_DIFFERENCE`）**：直接由原子快照中已校验的上、下能级能量差计算 $\Delta E_{\mathrm{gap}} = (E_u - E_l)\,e$ ，天然不依赖空气/真空波长介质。

### 2.6.2 只读审计数据与“为何故意不切换默认值”

2026-12-02 审计工具 `audit_photon_energy_conventions`（CLI 入口：`arspec data photon-energy-audit`）对本地 NIST ASD 5.12 650–950 nm 的 24 条 $4p \to 4s$ 谱线及 12 线选集执行了只读量化，实测结果如下：

| 审计指标 | 24 条完整 $4p\to 4s$ 线 | 12 线基准选集 |
|---|---|---|
| 旧约定相对偏高 $(hc/\lambda_{\mathrm{air}})/(\Delta E\cdot e) - 1$ | $+2.74158\times 10^{-4}$ 至 $+2.75971\times 10^{-4}$ | $+2.74422\times 10^{-4}$ 至 $+2.75680\times 10^{-4}$ |
| 经 Peck–Reeder 换算真空后残差 $\lvert(hc/\lambda_{\mathrm{vac}})/(\Delta E\cdot e) - 1\rvert_{\max}$ | $2.16\times 10^{-7}$ | $1.40\times 10^{-7}$ |
| 同上能级分支辐亮度比相对变化最大值 | $1.02\times 10^{-6}$ （14 对分支） | $8.6\times 10^{-7}$ （2 对分支） |

这组数字揭示了两个极具洞察力的事实：
1. **换算真空后残差骤降 3 个数量级（降至 $10^{-7}$ ）**：严格证实了 $+2.75\times 10^{-4}$ 的偏差几乎完全来自空气折射率，而非 NIST 快照能级与波长记录自相矛盾；
2. **分支比几乎完全不受影响（ $\le 1.02\times 10^{-6}$ ）**：因为 $n(\lambda)$ 在 650–950 nm 极为平坦，该偏差表现为接近常数的全局比例因子，几乎不影响依赖相对线比的 $T_{\mathrm{exc}}$ 估计，仅使绝对辐亮度或绝对柱密度偏移约 $0.0275\%$ 。

那么，既然发现了偏差，**为什么不直接把默认参数改为 `LEVEL_ENERGY_DIFFERENCE`？**
答案是科研软件的**可复现性契约**（见 `docs/ARCHITECTURE.md` §7 第 5 条）：仓库中已存在大量冻结的历史产物、金样本（golden outputs）和跨机哈希对照基线，它们全部绑定在旧约定上。如果悄悄修改默认行为，就会在不升级模型版本号的前提下让所有历史回放静默失效。因此，ArSpecTwin 做出了教科书级别的工程决策：**将两种约定同时显式枚举化并记录在返回结果对象中，保留旧约定为旧入口默认以确保逐位可复现，同时在新的 v2 谱契约（`spectra/contract_v2.py`）中要求调用者显式声明，绝不允许隐式猜测**。

### 2.6.3 经典 Bug 复盘：L2 审查中捕获的 `cr.py` 跨概念污染（commit `9bd5476b`）

2026-12-03，在为 L2 本征谱新增 `wavelength_medium` 关键字参数（commit `6feba51d`）时，发生了一个非常隐蔽、极其经典的科学计算 Bug：

- **设计契约**：`wavelength_medium`（控制输出网格与谱线中心的坐标介质）与 `photon_energy_convention`（控制如何计算每条跃迁的光子能量）必须是**两个完全正交的独立选项**。
- **M1 入口的正确写法（`src/arspectwin/spectra/atomic.py`）**：`atomic_m1_spectrum` 先调用 `atomic_m1_line_radiance`（其内部使用 `transition.wavelength_nm * 1e-9` 计算旧约定光子能量），然后再调用 `line_centers_for_medium(transitions, wavelength_medium)` 把线中心转换到目标网格。两者互不干扰。
- **CR 入口引入的缺陷（`src/arspectwin/spectra/cr.py`）**：在 `atomic_cr_spectrum` 中，原本只有一行 `centers = np.array([transition.wavelength_nm * 1e-9 ...])`，重构时为了支持介质转换，作者把这行直接改成了：
  ```python
  centers, grid_medium = line_centers_for_medium(transitions, wavelength_medium)
  ```
  却忘了紧随其后的旧约定分支依然把 `centers` 传给了 `line_radiance(..., centers)`！结果，当调用方传入 `wavelength_medium="vacuum"` 且保持 `photon_energy_convention=TABULATED_WAVELENGTH` 时，`atomic_cr_spectrum` 竟然偷偷用**转换后的真空波长**去算旧约定的光子能量，而 `atomic_m1_spectrum` 用的仍是表列空气波长——同一个 `TABULATED_WAVELENGTH` 枚举在 M1 与 CR 两个入口算出了相差 $2.75\times 10^{-4}$ 的不同辐亮度！
- **独立审查捕获与修复（commit `9bd5476b`）**：审查者通过对比 M1/CR 在相同参数下的正交性测试瞬间揪出了这个 Bug，修复极其精炼——在 `src/arspectwin/spectra/cr.py` 中显式分离 `tabulated_centers`（专供 `TABULATED_WAVELENGTH` 计算光子能量）与 `centers`（经 `line_centers_for_medium` 转换，专供 `intrinsic_spectrum` 放置线型中心）。

> **工程启示**：在科学计算代码中，**绝不要把具有不同物理语义的量（“表列原始波长”与“目标网格上的线中心坐标”）复用到同一个局部变量 `centers` 上**。一旦后续需求给该变量加上坐标变换，下游依赖其原始物理语义的代码就会无声中毒。

---

## 2.7 来源清单、单次字节校验与防篡改机制

原子数据的可信链条不能止步于“能解析”。如果明天有人无意中编辑了本地 `data/raw/` 里的某个数字，或者在 Windows 上检出文件时 Git 悄悄把 `LF` 换成了 `CRLF`，哈希与溯源体系如何第一时间拦截？

### 2.7.1 `atomic/io.py` 与 `atomic/manifest.py` 的四层防线

综合 `src/arspectwin/atomic/io.py` 与 `src/arspectwin/atomic/manifest.py`，ArSpecTwin 对原子与截面来源文件构筑了四层防线：

1. **防 TOCTOU 单次字节绑定**：`read_verified_bytes(path, expected_sha256)` 仅执行一次 `path.read_bytes()`，在同一内存字节流上计算 SHA-256 并交由 `parse_yaml_mapping` 或解析器消费；
2. **严格区分 `verified` 与 `unchecked`**：`LoadedAtomicSnapshot.integrity_status` 和 `SourceManifest.integrity_status` 只有两种取值：仅当调用者显式提供了合法 64 位十六进制 `expected_sha256` 且校验通过时才返回 `"verified"`；未提供期望值时必须诚实返回 `"unchecked"`，绝不伪装成已验证；
3. **防御性 YAML 解析与路径沙箱**：
   - `parse_yaml_mapping` 先用 `yaml.compose` 遍历 AST，显式**拒绝重复键（duplicate keys）与 YAML merge key**，防止攻击者或误操作用后置键静默覆盖 `redistribution_allowed: false` 等权限声明；
   - `_relative_path` 与 `resolve_source_artifact` 强制清单中的文件路径只能是位于 `data_root` 内部的相对 POSIX 路径，拒绝绝对路径、Windows 盘符、`..` 目录穿越、反斜杠、NTFS 冒号流以及符号链接逃逸（symlink escape）；
4. **原始–加工–清单三角互锁与发布门禁**：`validate_source_manifest` 不仅核对清单内声明的 `size_bytes` 与 `sha256`，还在 `_bound_atomic_snapshot` 中核实加工后快照内部的 `source.source_hash` 必须命中清单里的某个 `raw` artifact 哈希，且物种、数据库版本、访问日期、能级与跃迁数量全部一致。只有同时满足 `redistribution_allowed is True`、`human_review_granted is True` 与 `license_status is LicenseStatus.REVIEWED` 时，`for_release=True` 模式才会放行。

### 2.7.2 为什么 `.gitattributes` 首行必须写 `* -text`？

这是一个无数跨平台科研团队踩过的大坑：Windows 默认行尾为 `CRLF`（`\r\n`，2 字节），而 Linux/macOS 为 `LF`（`\n`，1 字节）。当 Git 配置 `core.autocrlf = true` 时，同一份纯文本清单在 Linux 上是 1000 字节，检出到 Windows 后会悄悄膨胀为 1030 字节——肉眼看内容一模一样，但 **SHA-256 哈希会彻底改变**，导致所有内容寻址校验（来源清单、报告身份、配置快照）在跨机协作与云端 Linux CI 中全线崩溃！

因此，ArSpecTwin 在仓库根目录的 `.gitattributes` 顶部写入了全局规则（并要求本仓 `core.autocrlf = false`）：

```gitattributes
* -text
```

其含义是：**关闭 Git 对全部文件的默认行尾转换，让仓库对象库字节与工作区磁盘字节在 Windows、Linux 和 macOS 上逐比特完全一致**。正如 `AGENTS.md` §5 强调的，严禁以“统一代码风格”为名批量改写行尾或执行 `git add --renormalize`，否则将直接击穿整套可追溯哈希链。

---

## 2.8 动手实验：谱坐标变换、空气色散与双约定定量验证

本节对应配套实验脚本：[lab02_coordinates_and_jacobian.py](./labs/lab02_coordinates_and_jacobian.py)。该脚本完全离线运行，直接调用 `src/arspectwin/spectra/photon_energy.py` 与 `src/arspectwin/spectra/coordinates.py`，亲手验证本章的全部核心公式与守恒定律。

### 运行命令

```powershell
.venv/Scripts/python.exe docs/textbook/labs/lab02_coordinates_and_jacobian.py
```

### 实验内容与观察要点

1. **Peck–Reeder 色散曲线与边界拦截测试**：在 $[185\,\mathrm{nm}, 1700\,\mathrm{nm}]$ 区间采样计算 $n(\lambda_{\mathrm{vac}})$ 、 $\Delta\lambda = \lambda_{\mathrm{vac}} - \lambda_{\mathrm{air}}$ 以及色散导数贡献 $-\lambda_{\mathrm{vac}} n'/n^2$ ；随后故意传入 $150\,\mathrm{nm}$ （VUV 越界）验证函数是否按契约抛出 `ValueError` 而不是外推；
2. **空气–真空往返精度与色散导数验证**：对典型 Ar I 谱线（如 696.5431 nm、750.3869 nm、811.5311 nm）及 Ar II 蓝绿线（434.8064 nm、487.9863 nm）执行 `air → vacuum → air` 往返转换，检验相对误差是否低于 $10^{-14}$ ；同时用中心有限差分验证 `standard_air_refractive_index_derivative` 的解析导数正确性；
3. **六种真空谱密度坐标变换的能量守恒审计**：在真空网格上生成一条高分辨率 Voigt 谱线，依次调用 `convert_spectral_density` 将其变换到 `PER_NANOMETRE`、`PER_HERTZ`、`PER_RADIAN_PER_SECOND`、`PER_METRE_WAVENUMBER` 与 `PER_CENTIMETRE_WAVENUMBER`，用 `integrate_spectral_density`（自动处理降序坐标）校验全部坐标下的总积分相对误差；
4. **空气–真空谱密度转换与“遗漏 $n'$ 项”对照实验**：在 200 nm 附近对比“完整 Jacobian $|1/n - \lambda n'/n^2|$ ”与“常折射率近似 $1/n$ ”对积分能量守恒的破坏程度；
5. **光子能量双约定与 `wavelength_medium` 正交性验证**：复现 `audit_photon_energy_conventions` 对 $+2.75\times 10^{-4}$ 空气折射率超额与 $10^{-7}$ 真空残差的量化，并验证 `atomic_m1_spectrum` 与 `atomic_cr_spectrum` 在修复 commit `9bd5476b` 之后，对 `wavelength_medium="vacuum"` 与 `photon_energy_convention="hc_over_tabulated_wavelength"` 给出逐位一致的积分辐亮度。

---

## 2.9 习题与思考题

1. **（原子结构与选择定则）** 查阅表 2.1 的 14 个 $\mathrm{Ar\ I}$ 激发能级：
   - (a) 分别计算 $3p^5 4s$ 流形中 `1s5` 到 `1s3`、以及 `1s4` 到 `1s2` 的能量间隔，并与 $\mathrm{Ar\ II}$ 基态双重态劈裂 $0.177493\,\mathrm{eV}$ 比较，解释为何二者非常接近却不完全相等；
   - (b) 利用电偶极跃迁选择定则（ $\Delta J = 0, \pm 1$ ， $0 \not\to 0$ ，宇称反转），写出 `2p5`（ $J=0$ ）与 `2p9`（ $J=3$ ）各自所有允许跃迁到的 $4s$ 下能级。

2. **（Peck–Reeder 色散与逆迭代）**
   - (a) 手工或编程代入 Peck–Reeder（1972）公式，计算 $\lambda_{\mathrm{vac}} = 200\,\mathrm{nm}$ 与 $\lambda_{\mathrm{vac}} = 1000\,\mathrm{nm}$ 处的标准空气折射率 $n(\lambda_{\mathrm{vac}})$ 、空气–真空波长差 $\lambda_{\mathrm{vac}} - \lambda_{\mathrm{air}}$ （单位 $\mathrm{nm}$ ），以及色散导数项 $-\lambda_{\mathrm{vac}} n'(\lambda_{\mathrm{vac}})/n^2$ 占总 Jacobian 的相对比例；
   - (b) 证明不动点迭代 $\lambda_{\mathrm{vac}}^{(k+1)} = n(\lambda_{\mathrm{vac}}^{(k)})\,\lambda_{\mathrm{air}}$ 在 $[185\,\mathrm{nm}, 1700\,\mathrm{nm}]$ 区间是压缩映射，并估算每迭代一步误差缩小的数量级。

3. **（谱密度 Jacobian 与峰值偏移）** 假设某单峰谱线在真空波长坐标下服从高斯分布 $I_{\lambda}(\lambda) = I_0 \exp[-(\lambda - \lambda_0)^2 / (2\sigma^2)]$ （设 $\sigma \ll \lambda_0$ ）：
   - (a) 写出该谱线转换到频率坐标 $\nu$ 下的谱密度表达式 $I_{\nu}(\nu)$ ；
   - (b) 对 $\mathrm{d}I_{\nu}/\mathrm{d}\nu = 0$ 求极值，证明 $I_{\nu}(\nu)$ 的峰值并不严格位于 $\nu_0 = c/\lambda_0$ ，并求出一阶峰值偏移量 $\Delta\lambda_{\mathrm{peak}} / \lambda_0$ 与 $(\sigma/\lambda_0)^2$ 的关系。在热多普勒线宽（ $\sigma/\lambda_0 \sim 10^{-6}$ ）与宽带连续谱（ $\sigma/\lambda_0 \sim 0.3$ ）两种情形下，该峰值偏移分别有多大影响？

4. **（能量分支比 vs. 光子分支比）** 已知 $\mathrm{Ar\ I}$ 上能级 `2p2` 向 `1s5`（ $\lambda_1 = 696.5431\,\mathrm{nm}$ ， $A_1 = 6.40\times 10^6\,\mathrm{s^{-1}}$ ）与 `1s2`（ $\lambda_2 = 826.4522\,\mathrm{nm}$ ， $A_2 = 1.53\times 10^7\,\mathrm{s^{-1}}$ ）存在两条光学薄分支跃迁：
   - (a) 分别计算它们的**光子辐亮度分支比**与**能量辐亮度分支比**；
   - (b) 如果一台理想平坦量子效率的光子计数探测器（响应正比于光子数）测得两条线的积分计数比，实验员却误用能量分支比去反推相对响应曲线，将会引入多大百分比的标定误差？

5. **（双约定与软件工程权衡）** 阅读 `src/arspectwin/spectra/photon_energy.py` 与 `src/arspectwin/spectra/cr.py`：
   - (a) 为什么 `audit_photon_energy_conventions` 输出的 24 条谱线真空一致性残差 `vacuum_consistency_residual` 在 $10^{-7}$ 量级且全部略偏负？列出至少两种可能来源（如 NIST 表列有效数字截断、Peck–Reeder 与实验室实际空气参数微差、物理常数 CODATA 版本更新）；
   - (b) 假设你要设计一个新的光谱正演模块，你会采用什么接口策略，既能保证历史金样本不失效，又能防止新用户误用空气波长直接计算 $hc/\lambda$ ？

6. **（哈希完整性与安全边界编程）** 在 [lab02_coordinates_and_jacobian.py](./labs/lab02_coordinates_and_jacobian.py) 基础上编写一段测试脚本：
   - (a) 创建一个临时 YAML 原子快照文件（以 `LF` 换行保存），用 `load_atomic_snapshot(path, expected_sha256=...)` 验证其 `integrity_status == "verified"`；
   - (b) 将该文件的换行符替换为 `CRLF`（不改动任何可见字符），再次使用同一个 `expected_sha256` 调用加载函数，观察并记录异常信息，结合 `.gitattributes` 首行 `* -text` 阐明科研仓库行尾冻结的工程意义。

---

## 2.10 参考文献

1. Kramida, A., Ralchenko, Yu., Reader, J., & NIST ASD Team (2024). *NIST Atomic Spectra Database (ver. 5.12)* [Online]. National Institute of Standards and Technology, Gaithersburg, MD. https://physics.nist.gov/asd .
2. Martin, W. C., & Wiese, W. L. (2006). *Atomic Spectroscopy: A Compendium of Basic Ideas, Notation, Data, and Formulas*. NIST. https://www.nist.gov/pml/atomic-spectroscopy-compendium-basic-ideas-notation-data-and-formulas/atomic-spectroscopy-0 .（权威阐释 Racah / $jK$ 耦合、光谱坐标、谱密度 Jacobian 与爱因斯坦分支比公式。）
3. Peck, E. R., & Reeder, K. (1972). Dispersion of air. *Journal of the Optical Society of America*, 62(8), 958–962.（NIST ASD 官方采用的标准空气折射率色散方程原论文。）
4. Pitchford, L. C., Alves, L. L., Bartschat, K., et al. (2017). LXCat: An open-access, web-based platform for data needed for modeling low temperature plasmas. *Plasma Processes and Polymers*, 14(1–2), 1600098.（LXCat 碰撞截面数据库架构、文件格式与数据归属规范。）
5. Minnhagen, L. (1973). Spectrum and the energy levels of neutral argon, Ar I. *Journal of the Optical Society of America*, 63(10), 1185–1198.（中性氩 Ar I 能级与 Paschen/Racah 标识的经典光谱学文献。）
6. Norlén, G. (1973). Wavelengths and energy levels of Ar I and Ar II based on new interferometric measurements in the region 3400–9800 Å. *Physica Scripta*, 8(6), 249–268.（Ar I 与 Ar II 精密干涉波长与基态双重态劈裂基准测量。）
7. ArSpecTwin 仓库核心源码与技术备忘：`src/arspectwin/schemas.py`、`src/arspectwin/atomic/nist.py`、`src/arspectwin/atomic/io.py`、`src/arspectwin/atomic/manifest.py`、`src/arspectwin/spectra/coordinates.py`、`src/arspectwin/spectra/photon_energy.py`、`docs/notes/photon_energy_convention_20261202.zh.md`、`docs/notes/l0_contract_20261203.md`。

---

> [← 上一章：第 1 章 OES 与数字孪生导论](./ch01_oes_and_digital_twin.md) · [返回总目录](./README.md) · [下一章：第 3 章 EEDF 与碰撞速率积分 →](./ch03_eedf_and_rate_integration.md)
