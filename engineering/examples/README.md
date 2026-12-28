# 七个可复跑的工程

先按 [安装说明](../README.md) 打开演练库，点击“从样本建立副本”。每次创建都会建立新的工程和初始版本。使用界面中的样本入口，可以一并导入配套判据。手工选择模型文件时请自行配置相同条件。

| 示例工程 | 输入 | 建议操作 | 可以核对的结果 |
| --- | --- | --- | --- |
| [供电分配 · 余量核算](budget/PowerBudget.sysml) | 1 个模型 | 处理器耗电从 60 瓦变为 85 瓦，再把电源容量从 120 瓦改为 140 瓦 | 余量从 20 变成 −5，再变成 15 瓦。第二版低于 10 瓦门槛 |
| [并行设计 · 八路相机](lanes/Camera.sysml) | 1 个模型，另有 [4 个变体](../v2/nrts/engineering/samples/) | 从同一起点开两条方案，分别裁减至四路、八路成对换线。回到四路方案预演合稿 | 4 路涉及已删除端口。逐条核对整组连接，采用可用的四路改动 |
| [采集链 · 助手核验](rig/Acquisition.sysml) | 1 个模型 | 把源端采样位宽从 12 改到 16，再把转换端同步到 16。查看助手能读取的依据 | 只改源端时两侧位宽不同。两端同步后可继续检查记录器容量。未授权在线调用时可以离线查看本机工具依据 |
| [控制回路 · 启停要求](motion/) | 驱动器模型和需求 | 按顺序回放 `StartSignal` 和 `StopSignal`，再把电压从 24 伏改为 25 伏 | 首次回到空闲。电压超过守卫限值时无法按同样的顺序启动 |
| [阀门控制 · 压力联锁](valve/) | 阀门模型和安全停止需求 | 选择 `Valve::controller`。回放开阀和关阀，比较只开启、正常关闭和压力为 5 的情况 | 绑定开阀事件数和最终关闭状态。没有成功开阀时，应检查需求前提是否满足 |
| [驱动联调架 · 登记表建模](register/) | 4 张登记表 | 生成模型后查看“工程表格”和“补充复算”，定位到原表行 | 检查供给电压和发送位宽两处直接越限。补充复算还有独立的缺项和判据 |
| [Apollo 11 · 登月舱](apollo/) | Airbus 公开工程的 33 份模型文件 | 将下降级 `powerLoad` 从 1000 瓦改为 1900 瓦，追踪到登月舱总负载 | 名义供电余量由 800 瓦变为 −100 瓦。保存受阻方案，确认主线未改变 |

## Apollo 11 复核步骤

1. 打开副本，建立独立方案。这个多文件工程第一次解析需要等待。
2. 在“模型与参数”定位 `TechnicalComponentsPackage::LunarModuleDescentStage::powerLoad`。同名的上升级参数保留 1200 瓦。
3. 修改下降级负载，预览 `TechnicalComponentsPackage::ApolloLunarModule::powerLoad` 的引用影响。直接修改的文件应只有 [TechnicalComponentsPackage.sysml](apollo/Technical/TechnicalComponentsPackage.sysml)。
4. 工作台为演练配置“两级名义功率余量大于零”。两级名义供电各为 1500 瓦，总负载从 2200 瓦升到 3100 瓦。该判据仅用于演示模型改动传递，不代表实际任务的飞行审查标准。
5. 可将大工程的预演转到后台，再从顶栏取回。保存试改后打开合稿预览，检查受阻原因和版本历史。

## 文件与来源

- Apollo 11 使用 [Airbus 公开仓库固定版本 e430b21](https://github.com/airbus/apollo-11-sysml-v2/tree/e430b21eb271c7421911f585fb3be33f441df7db) 的全部 33 份 SysML v2（Systems Modeling Language Version 2，系统建模语言第二版）源模型，保留目录、[项目元数据](apollo/.project.json)、[上游许可](apollo/LICENSE.md)、[引用信息](apollo/CITATION.cff) 和 [依赖说明](apollo/dependencies.md)。上游站点、插图与自动化脚本请在原仓库查看。
- 其余六组是构造演练。供电分配、阀门、控制回路与相机模型中的数值仅用于测试。登记表采用 CSV（Comma-Separated Values，逗号分隔值）格式，以首行列名和原始行号定位。
- 同名清单记录每份模型或登记表的内容摘要。界面建立副本时读取已登记文件。供电、采集链和登月舱的附加条件见 [workflows.py](../v2/nrts/engineering/workflows.py)。八路和采集链入口还保留内置模型，测试会逐个字节比较内置内容与这里的副本。
- 在新工程或独立方案里修改。直接编辑示例源文件会影响重现。只有核对后才能更新清单。完整流程测试见 [test_public_checkout.py](../tests/test_public_checkout.py) 和 [browser_smoke.py](../tools/browser_smoke.py)。

