# 选择已保存的壁面算例生成结果页

`workflows.build_m2_wall_case_page` 接收一个或多个自描述算例的像素导出目录，读取来源模拟结果配置中的激发态返回比例作为选项标签，生成只读 HTML。它检查导出CSV来源、模拟清单、受支持的直接生产者和配置；相同比例会拒绝，避免重名。页面不运行模拟，当前仅接受自描述格式，不是任意CSV浏览器。不同参数的同名比例不可同时加入；各算例的物理条件应在源清单中查看。

项目根目录在虚拟环境运行（输出目录须不存在）：

```powershell
& .\.venv-engineering-20261023\Scripts\python.exe -B -X utf8 -m workflows.build_m2_wall_case_page reports/m2_selected_wall_page_20261119_v0.1.0 reports/m2_described_pixels_3pct_20261119_v0.1.0 reports/m2_described_pixels_4pct_20261119_v0.1.0
```

[示例页面](../../reports/m2_selected_wall_page_20261119_v0.1.0/index.html)：3%、4%标签与各自保存配置一致；两组各8192行内嵌数据与源CSV一致。相关4项测试（含两个已有元数据测试）通过，6.16秒；Ruff通过。未新增平均/求解/正演。先前浏览器安全策略拒绝本地文件并禁止绕过，本次没有尝试替代路径，页面渲染、切换和下载依旧未实测。
