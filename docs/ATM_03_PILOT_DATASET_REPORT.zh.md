# ATM-03 理论光谱试点数据集报告（首批 72 工况）

日期：2026-12-22。分支：`codex/atm03-pilot-dataset`（基线 `main@580c15b`）。本批数据为 E3 理论/合成试点，全部来自对齐 23 态参数化模型与公开 Ar I 15 态 EEDF 截面；不宣称 E4–E6、真实 EEDF 或生产模型批准，冻结 `contract_v2.py` 与既有科学门禁未变。

## 1. 配置与生成

- 配置文件：`configs/datasets/atm03_aligned_theory_pilot_v0.1.0.yaml`（`config_sha256=d8010f7754aed8c5af9acaae5d77214f36812ceb4848beb5ca64aa02c93e0e9a`）。
- 生成脚本：`scripts/run_atm03_pilot_dataset.py`。
- 实际运行命令：

```powershell
.venv/Scripts/python.exe scripts/run_atm03_pilot_dataset.py
```

- 运行身份：`run_id=a47d899e3c0d`；输出目录（本地、不入库）：`outputs/atm03-aligned-theory-pilot-v0.1.0/runs/a47d899e3c0d/`；72 工况耗时约 `75.9 s`，产物约 `36 MB`。
- 生成前 EEDF 层覆盖检查发现参考温度 2.5 eV 的 bi-Maxwellian 尾部未覆盖概率为 `3.38e-6`（超出 `1e-6` 阈值），因此将该层参考温度范围收敛至公开数据适用域 `[1.5, 2.0] eV`，未放宽任何覆盖阈值。

## 2. 样本组成（72 工况）

| 层 | 工况数 | 参数 | 模型 |
| --- | --- | --- | --- |
| `core_aligned_23state` | 24 | Te 6 点（1–4 eV）× ne 4 点（1e17–1e20 m^-3） | 对齐 23 态 Maxwellian 参数化模型 |
| `charge_rate_sensitivity_independent_tbr` | 24 | Te 3 点 × ne 2 点 × `ionization_scale` 2 点 × 独立 `tbr_scale` 2 点 | 对齐 23 态，显式 `tbr_mode=independent_scale` |
| `eedf_shape_public_ar1` | 24 | 3 种 EEDF 形状 × 参考 Te 2 点（1.5/2.0 eV）× ne 2 点 × 能隙口径 2 点 | 公开 Ar I 15 态 EEDF（仅 Ar I） |

- 确定性 60/20/20 随机哈希划分：`train=42`、`validation=19`、`blind=11`，彼此不交叠且覆盖全部 72 个唯一 `sample_id`。
- 全部样本包含统一仪器配置：128 像素、300–950 nm、ILSF FWHM 0.15 nm、曝光 1 s；合成 Poisson 噪声种子 101 与 102；aligned 层使用自适应源谱网格，EEDF 层使用 M2 自适应源谱网格。

## 3. 数值可信度与统计

`verification.json` 实测：

- 状态记录 1464 行：可信 `1157`、不可判定 `307`；谱线记录 2472 行：可信 `1974`、不可判定 `498`；全部不可判定行保留并标记 `label_mask=false`。
- 各层可信谱线：core `780`、charge sensitivity `788`、EEDF `406`；低布居 Ar II 4p 与弱线按既定可信下限自动掩码，不进入监督目标。
- 最大稳态相对残差 `4.53e-18`，最大守恒相对误差 `6.40e-16`；可信标签与掩码一致性检查通过；72 个 `sample_id` 唯一。
- 对齐 23 态数据集身份 `sha256:f688f76a195ba25e717cb1af068e251f5ca8a9b41de218e25c0038affc9cf3c3`（仅首个 aligned 样本/基线假设记录；电荷敏感性层倍率会改变完整模型身份，见 P1 基线审计报告）；EEDF 层记录 12 个公开 Ar I 源绑定。
- 证据边界：`evidence_level=E3`、`experimental_validation=false`、`production_model_release=not_released`、冻结 `contract_v2.py` blob 保持 `7a450905fba892d1a7f920458a69256384c46160`。

## 4. 产物结构

`sample_index.csv`（样本参数/划分/可信计数/残差）· `populations.csv`（逐样本逐状态规范值、参考值、误差、可信上限与掩码）· `line_radiances.csv`（逐样本逐谱线积分辐亮度、参考值、误差与掩码）· `credibility_mask.csv`（状态/谱线掩码表）· `spectra.npz`（aligned 48×34229 混合/Ar I/Ar II 光谱与 EEDF 24×33338 光谱）· `instrument_observations.npz`（期望与两组固定种子观测计数）· `config.snapshot.json` · `verification.json` · `summary.json`。

## 5. 下一步

在 pilot 通过的基础上扩展 ATM-03 批量数据集：增加样本规模与参数覆盖，保留相同可信过滤/划分规则；随后开展同模型参数恢复、参数/噪声扰动、异模型失配（Maxwellian EEDF 形状、15 态 vs 23 态）与盲测反演。EEDF 层继续限定公开 Ar I 覆盖范围，不将 Ar II Maxwellian 速率外推为任意 EEDF。
