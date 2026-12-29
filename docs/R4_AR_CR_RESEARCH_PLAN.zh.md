# R4.0 氩 CR 理论光谱复算方案

研究问题为非理想仪器条件下低温氩等离子体发射光谱的可辨识性与诊断极限。阶段 A 获批合并后，从最新 `main` 固定起点和证据目录。

| 模型 | 研究角色 | 冻结数据 SHA-256 |
| --- | --- | --- |
| `crv12_306state` | 默认参考 | `9666e6d2de63515e00a23f889b7272249f52afe8916d794775ea1bf2885e72dd` |
| `crv13_m10_explicit_560` | 560 态对照 | `f3ce3e036531896ae3d34df8ce6161ec69c2f68d30af91f48e9c60dea8301fac` |
| `crv13_mcelroy45_explicit_560` | McElroy Ar II 来源对照 | `19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477` |

本机四套恢复模型及溯源文件已通过 8 项 SHA-256 复核。McElroy250 仅用于固定 Ar II 密度的内部诊断。R2.2 历史扫描有 27 个物理条件和 54 条虚拟观测，54 个结果文件的哈希和字节数已核对。McElroy45 历史同源截断 2/12 与来源替换 0/12 保持独立。

## 首批配置

固定密度公共网格采用 1、1.5、2 eV 与 1e16、1e17、1e18 m⁻³ 组合，总氩密度 1e18 m⁻³。全谱 200–1100 nm，光程 0.05 m，FWHM 0.2/1.0 nm，4,096 像素。0.2 nm 全谱用于欠采样对照。定量仪器验证从 690–711 nm、0.2 nm FWHM、768/1,536 像素和 0.075 m 光程起步。

```powershell
$assets = (Get-Content reports/r2-2/restored-root.txt -TotalCount 1).Trim()
$out = "reports/r4-ar-cr-$(git rev-parse --short HEAD)"
New-Item -ItemType Directory -Path $out
.venv/Scripts/python.exe -m scripts.r2_2_parameter_scan --asset-root $assets --output "$out/scan"
.venv/Scripts/arspec.exe cr-research --model-id crv13_mcelroy45_explicit_560 --asset-root $assets --mode fixed_ne --te 1 --ne 1e18 --total 1e18 --min-nm 690 --max-nm 711 --los-m 0.075 --instrument-fwhm-nm 0.2 --pixel-count 768 --out "$out/strict-cli.json"
.venv/Scripts/arspec.exe cr-research --model-id crv13_mcelroy45_explicit_560 --asset-root $assets --mode quasineutral --te 1 --total 1e18 --min-nm 690 --max-nm 711 --los-m 0.075 --instrument-fwhm-nm 0.2 --pixel-count 768 --out "$out/quasi-cli.json"
```

先复跑严格工况和固定密度受限工况 1.5 eV、1e17 m⁻³，再扩展公共工况。按模型和模式登记独立批次。成功成员保存原配置、单位、资产哈希、求解与物理验收状态。恢复前验证已生成成员的文件和条件身份，单独记录失败，再补算缺失成员。现有扫描脚本提供固定密度公共网格，准中性格点以共享求解器单独编排。

## 缺口排序与诊断设计

- 复查 R2.2 的 FAC 缺口证据。14 块逐对和批量产物仍空，4 个控制有值。T03 已得到 5 个候选终态跨 8 个温度的试算，终态阈值和 FAC 单位仍待核对，其余 8 态未闭合。7 对等能碰撞已有离线检查。205 新态优先核对 203 候选块态身份，并参考 L024/L044 的已登记影响。按分数、布居、主峰及谱带变化重新排序，分别登记计算缺失、身份不明、来源限制和待审批。
- 复用 `arspectwin.identifiability.local` 的 SVD 和 Fisher 分析、P1 的绝对强度/归一化/线比、ATM-05 的剖面弱方向和 ATM-06/11 的噪声掩码与观测设计。先做固定密度温度节点差分，内部 1.5 eV 用 1.25/1.75 eV，边界 1 eV 单侧并标注步长。电子密度用对数中心差分。准中性电子密度是导出量，温度剖面只枚举合法节点。
- 比较全谱、局部谱带、Ar I/Ar II 关键线与线比的条件数、秩和最弱方向。分别计算同模型合成与异模型失配，并记录缺乏标定和独立实验的范围。仪器比较统一计数预算或明确各自曝光，记录带宽、FWHM、采样与噪声模型。
- 阶段验收依次为真实资产与三模型公共条件、缺口影响表、谱图和参数敏感性、仪器假设下的可辨识性报告。带完整配置、失败状态、资产与观测身份的结果保存在本地，图稿按项目规范生成。
