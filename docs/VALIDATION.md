# 验证入口与历史 P0 记录

现行验证命令见 [AGENTS.md](../AGENTS.md) §7。V0.3 修改前结果见 [接管基线](V03_BASELINE.zh.md)，按轮执行结果见 [tasks/todo.md](../tasks/todo.md)。

## 历史 P0 验证

[审查](PHYSICS_AUDIT.md) · [English](VALIDATION.en.md)

测试在项目根目录的 Windows Python 3.13.15 开发环境运行，未生成新的速率或重算历史结果。

| 实际检查 | 结果和范围 |
|---|---|
| 定向物理与实验接口测试 | 110 通过。含新增均匀介质算子 9 个测试实例，及原子加载、Voigt 极限、积分和像素面积、CR/EEDF、仪器、实验似然等回归。 |
| 历史 M1 评估协议 | 4 通过，1 失败。失败位置 `validate_m1_ridge` 的 `learning report mismatch`。保存清单的顺序为 test/train/validation，报告原顺序为 train/validation/test。只读重排内存数据后，两份报告与原文件逐字相同。未发布新的渲染或验证器。 |
| 收集和环境 | pytest 收集 3,143 项，仅用于测试规模记录。pip check 与 `python -m arspectwin.cli --help` 成功。 |
| 保存的 M2 检索 | `checked_parent` 回读 4% 壁面返回的 700–900 nm 检索清单，571 项来源和输出绑定通过。 [检索清单](../reports/m2_instrument_window_retrieval_4pct_700_900_20261128_v0.1.0/manifest.json) |
| 静态检查 | 两个新 Python 文件 Ruff、格式通过，`mypy --strict src/arspectwin/spectra/transfer.py` 通过。 |

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_uniform_slab_transfer.py tests/test_spectra.py tests/test_atomic_io.py tests/test_atomic_cr_spectrum.py tests/test_m2_population_spectrum.py tests/test_m2_population_spectrum_checked.py tests/test_electron_rate_average.py tests/test_kinetics.py tests/test_general_instrument.py tests/test_experimental_likelihood.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest tests/test_m1_evaluation_protocol.py -q --tb=short -o cache_dir=.pytest-demo-cache-20261024
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pytest --collect-only -q -o cache_dir=.pytest-demo-cache-20261024
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m pip check
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m arspectwin.cli --help
& .\.venv-engineering-20261023\Scripts\ruff.exe check src/arspectwin/spectra/transfer.py tests/test_uniform_slab_transfer.py
& .\.venv-engineering-20261023\Scripts\ruff.exe format --check src/arspectwin/spectra/transfer.py tests/test_uniform_slab_transfer.py
& .\.venv-engineering-20261023\Scripts\mypy.exe --strict src/arspectwin/spectra/transfer.py
```

首次合跑为 113 通过、2 失败。新增端到端断言从总计数相减提取接近零的尾部信号，放大了浮点舍入。改用总期望计数作比较，独立的 τ=10⁻¹² 解析极限测试仍严格验证零点连续性。历史 Ridge 失败已单独复现。

## 解析示例

给定同一坐标的薄极限及入射谱辐亮度（任意一致的谱密度单位），输出约为 5、4.999999999996、2.942695040889、0.02。测试另将真实的归一化合成线型通过该算子接到现有仪器，并验证暗计数与信号的正确叠加。

```powershell
@'
import numpy as np
from arspectwin.spectra.transfer import propagate_uniform_slab

depth = np.array([0.0, 1e-12, np.log(2.0), 100.0])
print(propagate_uniform_slab(2.0, depth, incident_spectral_radiance=3.0))
'@ | & .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -
```

全库执行和覆盖率、Python 3.12、远端 CI、所有历史产物重放、测得的光学厚度、绝对仪器标定和实验盲测本轮未验证。跨频率/角频率/波数的转换和具有数据来源的同上能级分支比仍待作为下一片的验收实例。解析测试证明给定模型的数值行为。
