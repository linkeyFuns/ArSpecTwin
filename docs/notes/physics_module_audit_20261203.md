# L0–L6 物理模块接口审计（2026-12-03）

审计基线：`b247b3f`（随后仅新增桌面作业历史 `86260d5`，不涉及物理层）。
方法：只读检查生产入口、配置、测试和调用关系；不新增物理计算，不改默认路径。
**结论：目前没有一层可以称为“模块已做好”；代码存在、测试通过、历史结果复现已分开记录。**

## 1. 读数口径（重要）

- `tests/conftest.py` 存在，会在 `reports/`、`data/raw/`、`data/processed/` 为空
  或只有占位文件时自动跳过对应 marker。
- 当前本机 `reports/` 已恢复部分历史产物与 `stage2_*` 新运行，目录非空，因此 marker
  不再跳过；缺失**特定文件**的 L1 测试会以 `FileNotFoundError` 失败。这不是“没有隔离机制”。
- 本机缺少 `reports/m2_radiative_coverage_20261021_v0.1.0/candidate-atomic.yaml`、
  `reports/m2_electron_reference_20261021_v0.1.0/reference-rates.json`、
  `data/raw/lxcat_ngfsrdw_4s_mixing_1s3_20261022.txt` 等 L1 高级链输入。
- 因此当前 `reports/` 只能作为局部验证材料，**不能作为全库科研回归基线**。

## 2. 分层现状

| 层 | 真实生产入口 | 状态 | 已有证据 | 主要缺口 |
|---|---|---|---|---|
| L0 原子/单位 | `atomic/io.py::load_atomic_snapshot`、`atomic/selection.py::match_line_selection`、`schemas.py` | 基本生产 | 合成快照、schema 校验、NIST 导入 | 无 `expected_sha256` 对账；manifest 无代码读取；哈希前缀不统一；选线容差硬编码 |
| L1 速率/布居 | `kinetics/system.py::assemble_rate_matrix/solve_population`、`reduced.py::simulate_reduced_cr`、`temperature_node.py`、`stepwise_4s4p.py`、`mixing_4s.py`、`resonance_4s.py` | 基础 CR 生产；高级温度链被数据阻断 | 合成 `test_kinetics` 通过；M2 replay 可离线 | 固定 `[14,34,6]`/139 断言；缺特定 fixtures 时 4s/mixing/resonance/温度链失败；`electron_average` 无调用方 |
| L2 谱线/谱密度 | `spectra/atomic.py::atomic_m1_spectrum`、`cr.py::atomic_cr_spectrum`、`lines.py`、`photon_energy.py`、`coordinates.py` | 生产 + 新契约 | 谱线、线型、光子能量、坐标守恒测试通过 | 旧入口默认 air 线心当真空能量；`coordinates.py` 未接线；双入口 `simulate/m1.py|m2.py` 为参考实现 |
| L3 传输 | `spectra/transfer.py::propagate_uniform_slab` | **仅测试原型** | 薄/厚极限测试 | 无生产调用；无 τ 生成器；不处理散射/增益 |
| L4 仪器/实验 | `instrument/general.py::simulate_general_spectrometer`、`instrument/config.py`、`experiment/observation.py`、`experiment/preprocess.py` | 阵列链生产；实验链仅预演 | 阵列仪器/实验接口测试通过 | 无扫描/触发/时间箱；`uncertainty_propagation_status="not_implemented"`；无真实单色仪–PMT–SR430 链路 |
| L5 反演/可辨识性 | `infer/wls.py`、`infer/multistart.py`、`identifiability/*`、`infer/experimental*.py`、`m2_continuous_refinement.py` | 局部拟合/有限库检索 | WLS、多起点、Fisher、检索测试通过 | 无实验授权反演、无全局搜索、无区间覆盖；实验目标默认 blocked |
| L6 验证/平台 | `cli.py`、`platform/m1_native_jobs.py`、`platform/m2_*_jobs.py`、`workflows/` | 脚手架生产 | CLI/平台测试通过 | `platform/infer` 至少 17 处硬编码 `reports/` 路径；缺 reports 时 M2 平台不可用 |

## 3. 接口冻结建议

以下是最小稳定 API；未列出的参数保持“待提供”，不得由前端写死。

### L0
```text
load_atomic_snapshot(path, *, expected_sha256: str | None = None)
match_line_selection(snapshot, config, *, tolerance_nm=0.01,
                     medium_policy: Literal["as_tabulated","require_vacuum"]="as_tabulated")
```
- `expected_sha256=None` 只表示“未对账”，结果必须显式标注。
- manifest 需要最小 loader，把来源/哈希从文档变成可执行检查。

### L1
```text
assemble_network(atomic, selection, *, electron_temperature_eV, electron_density_m3,
                 escape_factors: Mapping[str,float] | None = None,
                 coverage_mode: Literal["strict","report_missing"]="strict")
    -> NetworkAssembly(processes, missing_pairs)
average_excitation_rate(process, distribution, *, max_uncovered_probability=1e-6)
rate_from_eedf(...) -> RateProcess
```
- 把 139/14/34/6 从硬断言改为 `coverage_mode + missing_pairs`。
- 温度、密度、逃逸因子是科学输入；仪器/噪声/曝光等留给 L4 后期输入。

### L2
```text
atomic_m1_spectrum(snapshot, transitions, wavelength_m, *,
                   total_upper_column_density_m2,
                   excitation_temperature_eV,
                   gaussian_sigma_m, lorentz_hwhm_m,
                   wavelength_medium=...,
                   photon_energy_convention=LEGACY)
```
- air 网格必须拒绝或显式转换，不能静默按真空处理。
- `coordinates.py` 作为谱密度契约；未接线前不得宣称生产路径已统一。

### L3
```text
propagate_slab(wavelength_m, thin_radiance, tau, *, incident_radiance=0.0)
```
- `tau=None` 表示“未提供吸收”，不得默认伪造；生产接线需单独批准。

### L4
```text
build_spectrometer_model(*, pixel_edges_m, ilsf_fwhm_m, ilsf_lorentz_fraction,
                         response, exposure_s, conversion_counts_m2_sr_per_joule,
                         dark_rate_counts_s, read_noise_std_counts,
                         full_well_counts, adc_bits,
                         acquisition_kind: Literal["array","scan"],
                         wavelength_medium)
```
- 真实型号、狭缝/光栅、PMT 增益/QE、SR430 箱宽/触发数、绝对定标不确定度，均为后期输入。

### L5
```text
fit_wls(observation, standard_deviation, model, initial, bounds)
build_experimental_likelihood_context(prepared, instrument,
                                      *, calibration_covariance_provider=None)
evaluate(log_parameters) -> TrialRecord
```
- 无 covariance provider 时必须返回 `ready_for_weighted_likelihood=False`，不得静默给区间。

### L6
```text
RunSpec(config: Path, output: Path, reports_root: Path, expected_sha256: str | None = None)
```
- `reports_root` 必须显式传入，移除模块内 `reports/` 硬编码。

## 4. 验收测试（每层先做这些）

| 层 | 验收 |
|---|---|
| L0 | 篡改一个字段被 schema 拒绝；`expected_sha256` 不符即拒；manifest 与快照哈希对账 |
| L1 | 用**入库小 fixture** 复算 4s 玻尔兹曼比；正逆速率详细平衡；缺覆盖返回 `missing_pairs`；EEDF 独立重算交叉比对 |
| L2 | 线积分面积解析对照；air 输入被拒/显式转换；τ→0 薄极限；能量/光子坐标往返守恒 |
| L3 | τ→0 恒等、薄/厚极限；transfer→instrument 总计数守恒；分段与单段等价 |
| L4 | YAML nm→m 与像素边一致；暗电流开关一致；无 rng 完全可复现；越界曲线拒绝 |
| L5 | 缺 provider 时 blocked；库排序与暴力评分一致；预算耗尽不返回成功 |
| L6 | 缺 reports 返回 blocked 原因；清单 hash 重建；`arspec --help` 冒烟 |

## 5. 优先顺序

**P0（先做，不接前端）**
1. L0：最小 fixtures、`expected_sha256`、manifest loader。
2. L1：入库 4s/mixing 最小 fixtures，补 `coverage_mode/missing_pairs`。
3. L2：air/真空策略显式化，冻结 `atomic_m1_spectrum` 参数。

**P1**
4. L3：接线或明确标记“未接入原语”。
5. L4：`acquisition_kind` 占位、`uncertainty_propagation_status` 显式。
6. L5：实验似然 provider gate 与不确定度口径。

**P2**
7. L6：`reports_root` 参数化，清理 17 处硬编码路径。

## 6. 非目标（本轮不做）

- 不继续扩展桌面界面；桌面代码冻结，等待物理接口稳定后再接。
- 不修改已验证物理公式、容差或默认约定；需要变更时单独提交批准。
- 不把部分恢复的 `reports/` 当完整科研回归基线。
- 不新增真实实验数据或仪器参数，等后期提供。
