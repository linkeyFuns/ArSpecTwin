# 条件 Bohm 速度及旧壁面算例的密度比换算

[English](m2_bohm_reference_20261116.en.md) · [边缘参数对照](m2_edge_boundary_comparison_20261116.zh.md)

`cold_ion_bohm_speed(temperature_eV, ion_mass_kg)` 是独立可选参考计算，采用简单单价正离子、冷离子、静电正离子鞘层近似： $u_B=\sqrt{eT_e/m_i}$ ，其中 $T_e$ 以eV给出、 $e=1.602176634\times10^{-19}$ J/eV。温度和离子质量均显式输入，不自动修改壁面速度。它不处理有限离子温度、多离子、磁场、碰撞鞘层或自洽放电；Bohm条件是特定假设下的鞘边条件，实际使用需检验适用性。[全局模型综述](https://doi.org/10.1002/ppap.201600138)；[碰撞鞘层的Bohm准则讨论](https://arxiv.org/abs/1603.00515)。

已有氩全局模型的圆柱表达式采用径向和轴向的**边缘/中心**密度比，体积平均模型则可能使用**边缘/体平均**密度比，必须按各文献的定义核对；若 $h_{ec}=n_s/n_0$ 且 $g=\bar n/n_0$ ，则 $h_{ev}=h_{ec}/g$ ，不能在未知 $g$ 时直接替换。[氩全局模型](https://onlinelibrary.wiley.com/doi/10.1155/2012/740869)。不同表面、面积与等效速度也不一定相同。

以旧合成圆柱案例作条件换算：取 $T_e=2.5$ eV，使用39.948 u作为示例氩离子质量近似，1 u取1.66053906660×10⁻²⁷ kg，得到 $m_i=6.63352146325368\times10^{-26}$ kg、 $u_B=2457.271433$ m/s。旧算例分别有 $\Gamma/\bar n_i=200$ 和100 m/s；如果**假设**全部面积采用这个Bohm速度，则 $h_{ev}=(\Gamma/\bar n_i)/u_B$ 分别为0.0813911和0.0406955。这是针对旧输入的反推，并不是测得或文献推荐的密度比；旧输入本身也不是实验标定。它与上一片的比值0.4、速度500/250 m/s产生相同的乘积，但不能从这点得出两组物理边界等价。

本步在项目根目录使用 `.venv-engineering-20261023/Scripts/python.exe -B -X utf8` 执行 `-m pytest tests/test_bohm_reference.py tests/test_wall_edge_flux.py tests/test_wall_edge_processes.py -q --tb=short --basetemp .pytest-bohm-20261116 -o cache_dir=.pytest-demo-cache-20261024`：28项通过、2.09秒。两个新文件Ruff/format与实现模块mypy通过。数值为单次条件换算；没有新CR求解、光谱或实验，未运行全库/CI，未改变旧配置或默认模型。
