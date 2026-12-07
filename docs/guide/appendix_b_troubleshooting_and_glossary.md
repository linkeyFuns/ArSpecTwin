# 附录 B｜状态码排错手册与中英术语表

> [← 附录 A：核心物理公式与 SI 单位速查表](./appendix_a_formulas_and_units.md) · [返回总目录](./README.md)

## B.1 后端 HTTP 状态码与常见排错

完整错误码契约见 [docs/backend_error_codes.zh.md](../backend_error_codes.zh.md)。

| 状态码 / 现象 | 常见原因 | 处理方式 |
|---|---|---|
| `GET /status` 返回 `200` 但 `available = false` | 缺少本地 `data/raw`、`data/processed` 或历史 `reports/` 产物 | 按响应中的仓库相对路径 `missing` 清单补齐对应本地数据，勿伪造空文件 |
| 数据/视图/运行/下载端点返回 `409` | 前置数据未就绪、来源 SHA-256 不匹配或目标目录不可用 | 先检查对应 `/status` 原因码并校验本地清单哈希 |
| 运行端点返回 `422` | 非法物理参数（如非正温度/密度、无效波段、非纯 Gaussian ILSF 传入解析反演） | 按错误提示修正参数范围或切换兼容 ILSF 模式 |
| 前端静态页返回 `503` | `frontend/dist` 缺失或为半成品构建 | 执行 `.\Start-ArSpecTwin-Fullstack.ps1` 或在 `frontend/` 运行 `npm run build` |
| 本地回环 HTTP 测试返回 `400 Bad Request` | 宿主机环境变量设置了 `HTTP_PROXY` 且未排除 `127.0.0.1` | 运行测试前清空 `HTTP_PROXY`/`HTTPS_PROXY` 并设 `NO_PROXY="127.0.0.1,localhost"` |
| `pytest` 在 `tmp_path` 阶段报 `WinError 5` | 偏离项目根目录执行导致 `--basetemp=../pytest-tmp-arspectwin` 解析错位或受限 | 确保在仓库根目录运行 `pytest`，不要改回系统损坏的默认临时目录 |
| 历史 `.ps1` 脚本在根目录找不到 | 18 个历史阶段入口已归档至 `scripts/legacy/` | 日常改用根目录 `Start-ArSpecTwin-Fullstack.ps1`，或显式运行 `.\scripts\legacy\Start-ArSpecTwin-<名称>.ps1` |

## B.2 中英核心术语速查表

| 中文术语 | 英文原词 | 简要说明 |
|---|---|---|
| 发射光谱诊断 | Optical Emission Spectroscopy (OES) | 通过采集等离子体自发辐射光谱反推状态参数的非侵入诊断方法 |
| 局域热平衡 | Local Thermodynamic Equilibrium (LTE) | 碰撞过程完全主导且布居服从玻尔兹曼/Saha 平衡的理想状态；低温氩放电通常不满足 |
| 碰撞–辐射模型 | Collisional–Radiative (CR) Model | 联立电子碰撞激发/退激发与自发辐射过程求解各能级稳态布居的动力学模型 |
| 电子能量分布函数 | Electron Energy Distribution Function (EEDF) | 描述自由电子按动能分布的概率密度函数，麦克斯韦分布是其特例 |
| 仪器线型函数 | Instrument Line Shape Function (ILSF) | 光谱仪狭缝与光学系统对理想单色线施加的展宽卷积核 |
| 截断配分函数 | Truncated Partition Function | 仅对选定有限能级集合求和的配分函数近似 |
| 详细平衡 | Detailed Balance | 微观可逆性决定的正向激发与逆向退激发速率系数间的严格热力学关系 |
| 加权最小二乘 | Weighted Least Squares (WLS) | 按观测方差倒数加权的最小二乘参数估计方法 |
| Fisher 信息矩阵 | Fisher Information Matrix (FIM) | 局部敏感度 Jacobian 与观测方差协方差加权矩阵 $J^{\mathrm{T}}\Sigma^{-1}J$ |
| Cramér–Rao 下界 | Cramér–Rao Lower Bound (CRLB) | 任何无偏参数估计量方差的理论下界，由 $F^{-1}$ 对角元给出 |
| 统一运行规格 | Unified Run Specification (RunSpec) | D6 闭环定义的可重放运行配置、产物清单与哈希验证契约 |
| 人机分离审批 | Human–Machine Sign-Off | 机器仅产出只读核查包，物理输入批准与实验验证须人工独立签署的治理机制 |

---

> [← 附录 A：核心物理公式与 SI 单位速查表](./appendix_a_formulas_and_units.md) · [返回总目录](./README.md)
