# ArSpecTwin R2 最终交付与架构冻结

整改起点为 [PR #75](https://github.com/linkeyFuns/ArSpecTwin/pull/75) 的 `0c23b8d`，已合并至 `main` 的 `24e4c37`。本轮冻结该范围内的共享科研入口和数据契约。验收以交付 PR 的最终提交为准，可用 `git rev-parse HEAD` 取提交身份。

| 模型与用途 | 数据集 SHA-256 | 溯源 SHA-256 |
| --- | --- | --- |
| `crv13_mcelroy45_explicit_560`，主科研候选 | `19ad000b716b056a3e6a378cee3394cb5bcbd249d7995cb9134c5a578a3bf477` | `2efc43df4c278dc400069b99dd5f69c1e1dbd5ee32a0a3d5e737351c1ef3d9ac` |
| `crv13_mcelroy250_internal_ar2`，固定 Ar II 密度的内部对照 | `79663419585fe603288ca23ca4b231e3478c4110dc78f974b7dcb13b6a4c4179` | `290f6d21699010b49f5029b682ab583486140c2f3fc3846b71bfccaf0f458cd8` |

**温度与物理适用域。** 共用速率求值器采用 `mcelroy-tabulated-nodes/1`，只接受 1–4.5 eV 内以 0.25 eV 为步长的 15 个表节点，沿用节点原值。1.75 eV 是真实表节点，历史摘要将它归入离网格审计组。1.3 eV 的独立正逆插值曾产生约 0.574 的详细平衡残差；本轮以 1.3 和 1.7 eV 验证拒绝路径。McElroy 碰撞率使用源能隙与简并度，560 态发射能级仍以原有光谱数据为准。默认参考模型为 `crv12_306state`。

**数值验收。** 560 态在 12 个冻结工况均通过求解器验收。总氩密度为 `1e18 m^-3` 时，仅 1 eV 的固定电子密度 `1e18 m^-3` 和准中性两点通过同源截断（2/12）。其余 10 点是受限计算。其他可求解节点属于域外探索，缺少该工况的截断对照。来源变更相对 M10 为 0/12，单独披露。结果附失败判据、观测截断差异和已扫描工况的净通量绝对差。差异为模型对照的经验估计。 [冻结验收](./R2_MCELROY_ACCEPTANCE_SUMMARY.json) · [重算净通量](./R2_FINAL_NET_FLUX_EVIDENCE.json)

**数据缺口。** 250 态只支持 `fixed_ne`，输入总密度代表 Ar II 密度。205 态缺跨价态电离和复合证据，7 对非零等能碰撞未入矩阵。560 态仍有 9 态依赖非零 legacy 电离数据、14 个缺失 FAC 分支使用已披露的零占位。科研计算为理论结果，实验验证和生产准入状态见模型目录。 [数据缺口与来源](./R2_ARCHITECTURE_CLOSURE_REPORT.zh.md)

**恢复和运行。** 从获准本地 bundle 恢复，校验规范路径、数据和溯源。以下命令在安装 `.[dev,web]` 后从仓库执行，`arspec` 可从已激活的虚拟环境调用。

```powershell
$model = 'crv13_mcelroy45_explicit_560'
arspec cr-restore --model-id $model --bundle-dir outputs/r2_mcelroy_release/bundles --asset-root D:/ArSpecTwin-assets
arspec cr-research --model-id $model --asset-root D:/ArSpecTwin-assets --mode fixed_ne --te 1 --ne 1e18 --total 1e18 --out result.json
npm --prefix frontend run build
python -m scripts.verify_r2_integration --browser-e2e
```

独立验收须在同一临时资产根运行 CLI、API 与 Chromium，完整科学输出逐字段一致，排除运行计时。日志和结果保留在本地 `reports/r2-final-freeze`。回滚使用 `git revert` 撤回整改提交，原模型与溯源字节和 #75 的历史证据继续可核验。
