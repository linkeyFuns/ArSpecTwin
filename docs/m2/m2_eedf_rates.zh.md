# M2 电子能量分布速率诊断

在离线工作台进入「合成与分析 → M2 CR 公开库模拟」，用「填入合成示例」载入 0–40 eV 三角分布，点击「计算前向速率」。页面显示 14 个基态激发、34 个逐级激发和 6 个 4s 混合通道的速率、阈值、积分区间与未覆盖概率。「分布与数据来源」列出分布和本地来源的 SHA-256。

逐级候选共 40 对 4s→4p 状态跃迁；当前诊断仅包含 34 对有名义阈值区间数据支持的通道。另 5 个来源表的首采样点高于名义阈值 0.001–0.021 eV，其中 `1s2→2p10` 相差 0.021 eV，其余 4 对各相差 0.001 eV；`1s3→2p9` 在当前导出中缺少过程块。这 6 对均不外推、不补零。

## API 与数据契约

在项目根目录用 `./Start-ArSpecTwin-Fullstack.ps1` 启动。下面的示例在 PowerShell 中向本机提交一次合成分布。

```powershell
$request = @{
    energy_eV = @(0, 20, 40)
    probability_per_eV = @(0, 0.05, 0)
    omitted_probability = 0
    description = 'Synthetic triangular EEDF (0 to 40 eV)'
} | ConvertTo-Json -Compress
Invoke-RestMethod -Method Post `
    -Uri 'http://127.0.0.1:8000/api/m2/simulator/eedf-rates' `
    -ContentType 'application/json; charset=utf-8' -Body $request
```

- `energy_eV` 与 `probability_per_eV` 各含 2–20,001 个对应值。能量网格从 0 eV 严格递增，概率密度为有限非负的每 eV 概率（eV⁻¹）。表内梯形积分加声明的网格外概率应在既有 `1e-6` 归一化容差内等于 1。网格外概率由调用者提供。
- 通道速率系数单位为 m³/s。积分复用 `rate_from_eedf` 的分段线性截面和能量密度约定，逐级和混合通道按 `zero_onset` 将截面在阈值处置零。未覆盖概率包括声明的网格外概率和截面能量上限以上的表内概率，沿用 `1e-6` 门槛。`tail_rate_error_bounded=false` 表示该门槛无法约束遗漏速率的大小。一个有效分布完全低于某通道阈值时，该通道可返回零。
- `distribution.sha256` 对能量网格、概率密度和声明的网格外概率做哈希，采用键排序、紧凑 UTF-8 JSON 与解析后的浮点数。自由文本说明单独返回。响应提供原子快照 ID 和本机来源的相对路径与哈希。Puech 与 NGFSRDW 截面均核对清单。接口只读，调用者可自行保存请求与响应以复查。
- 缺少来源、哈希漂移或通道不全返回 HTTP 409。分布结构、归一化或覆盖检查失败返回 HTTP 422。整次诊断任一通道失败时返回错误，便于区分数据缺失和物理上的零激发。

## 逆过程与模型边界

响应为条件模拟，`reverse_rate_status=not_computed`。核对本机 M2 入口所用的 Puech/NGFSRDW 映射及温度节点装配后，当前的 54 条记录可供前向诊断。完整温度节点的逆系数由 `maxwellian_deexcitation_coefficient` 从对应前向系数和给定温度生成，经配对校验再装配。广义分布的后续求解需要既可追溯又与正向通道、能量阈值及统计权重相容的逆数据或经审阅的逆截面推导，以及能显式接受正逆系数的网络装配与回归验收。当前诊断仍使用现有原子/截面来源，实验状态不受诊断输入改变。
