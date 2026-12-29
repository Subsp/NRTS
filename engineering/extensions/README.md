# 电子设计的本机组件

主程序包含电路资料的导入、板级关联、版本绑定、独立复核和本机试验接口。工程管理主程序的公开样例只含系统模型和登记表。初次运行时，电子设计入口会说明本机尚缺少的归档。公开供电预算可用于系统级的判据复算。

## 公开多层电路试验

[独立扩展 0.6.0](multilayer/README.md) 包含布线求解器、模型库、六个合成算例和[验收说明](multilayer/ACCEPTANCE.md)。使用 Python 3.12 即可生成原理图与网络表，编译布线器后可以查看逐层图纸。预览不具备原生签收权限。

## 源码位置

| 部分 | 入口 | 作用 |
| --- | --- | --- |
| 工作台 | [板级工程](../v2/nrts/engineering/board.py) · [端子复核](../v2/nrts/engineering/terminal_worker.py) | 隔离读入原件，核对当前版与归档身份 |
| 宿主接口 | [器件设计](../v2/nrts/engineering/design.py) · [电路试验](../v2/nrts/engineering/bench.py) · [运行入口](../v2/nrts/engineering/lab_runner.py) | 从受控目录读材料，启动独立进程，核对候选与回执 |
| 设计内核 | [电路模块](../lab/src/v2/nrts/circuit_design/) · [布线求解器源码](../lab/src/v2/nrts/circuit_design/router.cpp) | 模型、器件约束、几何核验、布线与仿真调用 |
| 规则检查 | [规则与交换模型](../lab/src/v2/nrts/unified_drc/) · [规则面板](rules/src/panel/) | DRC（Design Rule Check，设计规则检查）以及离线归档的生成和查看 |
| 原生接口 | [编辑器与归档适配](../lab/src/v2/nrts/electronics/) · [复验接口](../lab/src/v2/nrts/circuit_design/integration.py) | 本机编辑器隔离副本、原件读取与独立复验 |

## 已有配套安装时

只在有权使用本机资料的机器上配置。下列变量应在启动工作台前设置为本机绝对路径。

- `NRTS_STUDIO_HOME` 指向与 1.2.0 相符的组件根目录，其中包含 `lab/manifest.json`、`design/manifest.json` 及本机 `examples`。启动器校验固定清单。设计和试验还依赖相应封装库、布线程序、ngspice 47 和匹配的嘉立创专业版。单独复制工程文件不会启用这些功能。
- `NRTS_DRC_HOME` 指向相匹配的只读规则归档根目录，包含 `SHA256SUMS.json` 和 `统一规则工作台.html`。归档内容、导出权限和当前版绑定分别检查。
- `NRTS_STUDIO_SCRATCH` 可指定本机短路径临时目录。正式试验只打开独立副本。超时后先检查当前任务和原生编辑器状态，再以新目录串行重试。没有取得完整回执时，系统不会采用候选。

公开源码树 `lab/src` 可供端子读取器使用。它与完整试验组件使用不同清单，不能替代完整试验包。归档中的设计数据、项目专用 `layers.json`、原生图纸、交付压缩包、仿真输出、编辑器和预编译布线程序均未在本目录分发。勿把这些本机资料放入版本控制。

[扩展测试](tests/) 和 [扩展依赖](requirements.lock) 面向具有对应本机组件的开发环境，独立于主程序的 `recheck.cmd`。面板构建需要完整的本机研究数据和规则试验结果。扩展的 `nrts` 包与主管理程序同名，分别在不同进程和解释器搜索路径中使用。

