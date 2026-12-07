# 固定 700–900 nm 波段的像素采样对照

采用同一个 4% 假想激发态壁面返回算例，固定原子数据、光学响应、700–900 nm 空气波长、0.1 s 曝光以及每像素暗计数和读出噪声设定。复用 2048 像素基准，在 1024 和 4096 像素网格上分别生成两种截面阈值处理的期望计数、同窗响应基底和候选库。评分保留原十线定义在该波段内覆盖的九条线、每条线 ±0.5 nm 窗口、最近谱线像素归属和整体亮度拟合。 [基准工作流](m2_window_forward_retrieval_20261128.zh.md) · [English](m2_window_sampling_20261128.en.md)

| 像素数 | 像素间距（nm） | 每种政策的评分像素 | 零起始分差 | 截断表分差 |
|---:|---:|---:|---:|---:|
| 1024 | 0.1953125 | 48 | −6.1198 | −4.8914 |
| 2048 | 0.09765625 | 90 | −5.9146 | −4.7286 |
| 4096 | 0.048828125 | 183 | −5.5405 | −4.4224 |

分差为 3 eV 的最小加权 SSE 减去 2 eV 的最小加权 SSE。三档采样中两种处理方式均为 3 eV 首位、2 eV 第二，两者各自的最优候选身份相同。由 2048 增至 4096 像素后，3 eV 的领先分差约缩小 6.3% 和 6.5%。截断表处理下的 1 eV 和 4 eV 互换第三、第四位。零起始的完整排序在三个采样网格上一致。

去除每像素暗计数后，合并相邻两细像素的计数可重建粗网格。独立核对对查询信号和全部候选源计数率分别执行，两次跨网格重建的最大相对 L2 误差为 2.08 × 10⁻¹⁶。加权分数仍随每像素信号、统计权重和评分像素集合变化。本轮改变的是检测器采样间距，仪器线型和响应曲线固定，使用确定性的期望计数。

## 复现与验证

在仓库根目录执行。命令使用尚不存在的 `_NEW` 目录，并复用保存的 2048 像素排序。

```powershell
$python = '.\.venv-engineering-20261023\Scripts\python.exe'
$case = 'reports/m2_return_self_describing_4pct_20261119_v0.1.0'
$rankings = @('reports/m2_instrument_window_retrieval_4pct_700_900_20261128_v0.1.0')
foreach ($pixels in 1024, 4096) {
    $tag = '700_900_p{0}_NEW' -f $pixels
    $window = "reports/m2_instrument_window_4pct_$tag"
    $basis = "reports/m2_holdout_window_$tag"
    $library = "reports/m2_window_library_$tag"
    $rank = "reports/m2_instrument_window_retrieval_4pct_$tag"
    & $python -B -X utf8 -m workflows.simulate_m2_instrument_window $case $window --min-nm 700 --max-nm 900 --pixels $pixels
    if ($LASTEXITCODE -ne 0) { throw 'Window forward failed' }
    & $python -B -X utf8 -m workflows.compare_m2_window_holdout $window $basis
    if ($LASTEXITCODE -ne 0) { throw 'Window basis failed' }
    & $python -B -X utf8 -m workflows.build_m2_window_library $basis $library
    if ($LASTEXITCODE -ne 0) { throw 'Window library failed' }
    & $python -B -X utf8 -m workflows.retrieve_m2_instrument_window $window $library $rank --aperture covered-lines
    if ($LASTEXITCODE -ne 0) { throw 'Ranking failed' }
    $rankings += $rank
}
& $python -B -X utf8 -m workflows.compare_m2_window_sampling reports/m2_window_sampling_700_900_NEW @rankings
```

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m2_instrument_window.py tests/test_m2_window_library.py tests/test_line_response_library.py tests/test_multiexposure_library.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
```

两档新网格共执行 4 次窗口光谱传播、58 次单线响应计算和 2,160 个候选拟合，复用保存的布居和速率。独立核验了 31 个输出文件哈希、全部新分数与汇总。不同波段的输入在创建对比产物前被拒绝。10 项定向测试、Ruff 和格式检查通过。 [采样汇总 CSV](../../reports/m2_window_sampling_700_900_20261128_v0.1.0/sampling-summary.csv) · [来源清单](../../reports/m2_window_sampling_700_900_20261128_v0.1.0/manifest.json)
