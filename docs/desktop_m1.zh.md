# 桌面 M1 参数化预览（MVP）

桌面窗口使用 PySide6，计算层复用现有 `build_m1_simulation_preview` /
`write_m1_simulation_preview`，不复制物理或仪器算法。

## 启动

```powershell
python -m pip install -e ".[dev,desktop]"
arspec-desktop
# 或：python -m arspectwin.desktop.app
```

离屏冒烟（无显示器/CI）：

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m arspectwin.desktop.app --smoke-test
```

## 参数接口

| 字段 | 说明 |
|---|---|
| 预览模板、原子快照、谱线选择、仪器配置 | 文件路径；默认指向仓库内已有输入 |
| 作业目录 | 每次运行创建独立子目录，不覆盖 |
| 激发温度 / eV | 必填；初始为“未配置” |
| 上能级柱密度 / m^-2 | 必填；初始为“未配置” |
| 本征 Gaussian σ / m | 必填；初始为“未配置” |
| 本征 Lorentz HWHM / m | 可选；留空沿用模板值 |

“从模板载入默认值”只把模板中的数值填入表单，仍可修改；没有把物理参数写死在界面代码里。
参数未齐时不会创建作业目录，也不会开始计算。

## 输出

`reports/desktop_jobs/<时间>_<作业名>_<随机标识>/` 保存：

- `request.json`：表单参数与解析后的输入路径
- `job.state.json`：running / completed / failed，失败保留错误类型与信息
- `preview-config.yaml`：本次实际使用的参数快照
- `output/`：NPZ、PNG 与清单，复用既有 M1 预览格式

## 作业历史

“作业历史”标签页扫描“作业目录”，按开始时间倒序列出有效作业；选择一行可查看参数、状态、
错误或结果目录，并显示结果图。“打开作业目录”调用系统文件管理器。损坏或非作业目录会被跳过。

## 验证与边界

- 核心运行器测试覆盖：缺参数拒绝、缺文件拒绝、真实 M1 预览完成与状态记录。
- UI 测试在离屏 Qt 下验证模板载入与表单到请求的映射；窗口截图人工检查布局。
- 只代表明确假设下的模拟预览，不是实验验证、仪器标定或参数唯一性结论。
- 尚未实现：打包安装包、M2/通用模型参数、真实仪器数据与标定。
- PySide6 使用 LGPL；若发布安装包，需附带相应许可证与第三方通知。
