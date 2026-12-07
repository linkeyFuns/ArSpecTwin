# 历史阶段启动脚本归档（`scripts/legacy/`）

本目录收纳 ArSpecTwin 早期阶段遗留的 18 个 PowerShell 独立入口脚本（原位于仓库根目录）。

- **日常开发请使用根目录主线入口**：
  - `.\Start-ArSpecTwin-Fullstack.ps1`（离线全栈工作台，已通过 `backend/portal_manager.py` 统一托管全部遗留门户）
  - `.\Verify-ArSpecTwin-Fullstack.cmd` / `.ps1`（全栈一键验证）
  - `.\Start-ArSpecTwin.ps1`（CLI 包装）
- **历史脚本仍可直接运行**：本目录脚本已同步修正仓库根目录定位（`..\..`），可在仓库根目录以 `.\scripts\legacy\Start-ArSpecTwin-<名称>.ps1` 执行（如支持 `-CheckOnly` 建议先预检）。
- 完整脚本清单、目标模块与前置环境见 [docs/launch_scripts.zh.md](../../docs/launch_scripts.zh.md)。
