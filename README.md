# NRTS · NeRd's Terminal System

**面向人类与智能体协作的工程工作台（Agent-native Engineering Environment）**

## 工程管理 1.2.0

从 [工程管理源码与安装说明](engineering/README.md) 进入新版工作台。首次在 Windows 上运行 `engineering\setup.cmd`，随后双击 `engineering\open-workbench.cmd`。新版使用独立的本机工程库，仓库根目录保留原 Windows 客户端。

[七个公开示例](engineering/examples/README.md) 覆盖拓扑、参数联动、条件回放、登记表建模和并行合稿。首次试用可打开 [供电分配](engineering/examples/budget)，也可加载 Airbus 的 [Apollo 11 登月舱模型](engineering/examples/apollo)。两个示例都可以在独立方案里修改负载并检查系统余量。

独立的[多层电路设计扩展 0.6.0](engineering/extensions/multilayer/README.md) 提供六个公开算例，可从模型生成原理图和网表、比较 2 至 12 层的布线，并在新进程中复核几何。基础试验无需商业编辑器。

## 既有工作台与知识内核

NRTS 用工程目录、独立对象、端口和拓扑关系组织工程。它不仅管理文件，还记录工程判断的来源、依据、适用范围、不确定性与修订历史，使人和 Agent 能在同一个工程环境中调查问题、提出修正并审查变更。

> **当前开发状态（B5-F）**：工程知识内核、受限提交链路和确定性 Agent 任务已通过离线验收。新工作台的拓扑联动尚待实际操作验收，真实模型推理尚未验证。本文图均为功能逻辑示意，不是软件截图。

## 版本与入口

- `main` 根目录保留旧版 Windows 工作台及使用说明。下文记录知识内核开发阶段的验收范围，工程管理 1.2.0 的操作与验证见 [工程目录](engineering/README.md)。
- [B5-F 公开开发源码](https://github.com/Subsp/NRTS/tree/1034af8d731ab5e5ae7b7311ba3de8e7730e9f91)：公开快照 `1034af8`，对应本地冻结版本 `0e0de92` 的源码与合成验证材料；工程特定的历史资料不公开。
- [旧版使用说明](使用说明.md) · [Agent 架构](https://github.com/Subsp/NRTS/tree/1034af8d731ab5e5ae7b7311ba3de8e7730e9f91/Agent架构.md) · [原生事实包](https://github.com/Subsp/NRTS/tree/1034af8d731ab5e5ae7b7311ba3de8e7730e9f91/原生事实包.md) · [知识核心](https://github.com/Subsp/NRTS/tree/1034af8d731ab5e5ae7b7311ba3de8e7730e9f91/知识核心.md)。

后文所述新版能力以开发阶段报告为准。旧架构文档可能仍保留其撰写时的边界，不能据此认为所有新版功能都已接入桌面。

## 1. 整体架构

![NRTS 系统架构](docs/figures/01-system-architecture.svg)

核心分为原生工程解析、知识内核、任务运行时和受控工程变更。工作台面向人类交互；模型提供者是可替换的计算后端，不能替代工具权限或工程内核。

## 2. 解析原始工程资料

![原生工程事实](docs/figures/02-native-facts.svg)

通过确定性的 Python 与 C# 解析器读取 EasyEDA（嘉立创 EDA）设计归档，建立带来源快照、精确原生标识和定位的事实包。可区分版图成员、器件、逻辑引脚、焊盘与网络，并派生同板同网等设计层关系。

工程资料还可以通过文档阅读器建立精确页、行或区域的证据记录。原生事实不能自动证明实物装配，也不能凭同名位号或网名推断正式工程端口的映射。

## 3. 管理工程知识，而不只是文件

![证据与工程主张](docs/figures/03-evidence-claim.svg)

Evidence（证据）与 EvidenceVerification（证据核验）记录来源和定位；ClaimRevision（主张修订）表达精确工程断言。确定性评价与独立智能体评审分开保存，支持冲突与历史回查。不可变记录、追加事件和可重建索引保存在工程知识侧车 `.nrts/knowledge/v1/` 中。

## 4. 保留问题、假设和不确定性

![工程问题与竞争性假设](docs/figures/04-issue-hypothesis.svg)

Issue（问题）、Hypothesis（假设）、EvidenceObligation（证据义务）与 HypothesisEvaluation（假设评价）各有职责。一个问题可以同时拥有多个解释；内核按精确证据和规则给出暂时支持、反驳、证据不足或争议，不由模型直接指定裁决。假设生命周期与认识结论分离。

图中为概念示例，不含真实工程源文件、原生标识或私有数据。

## 5. 追踪工程资料变化的影响

![依赖与失效传播](docs/figures/05-dependency-invalidation.svg)

类型化知识依赖图支持正反向查询、闭包指纹和受影响路径追踪。来源变化后，通过检查和可信刷新将相关评价与候选标记为需复核、过期或受阻，同时保留不受影响的独立知识与历史记录。实时监控与工作台自动联动尚未验收。

## 6. 安全地提出和应用工程变更

![受控工程变更](docs/figures/06-controlled-commit.svg)

CandidateRevision → CandidateValidation / ChangePlan → DecisionRequest → 签名 Decision → ProjectCommit。

批准绑定精确候选修订、证据依赖和实际变更计划；提交与授权消费通过协调事务及知识事件记录，支持发布前回滚、发布后恢复和未知外部修改隔离。

B4 已通过合成工程的最小垂直切片验收，当前仅支持**已纳管工程中一个已存在关系文件的同板无向设计同网关系操作**。未纳管工程只读；任意对象、端口及多文件写入尚未开放。真实用户密钥部署、实际断电恢复与跨 Windows 登录会话等边界尚未验证；不保证非合作外部程序观察到物理原子切换。

## 7. Agent 工程调查闭环

![Agent 影子任务闭环](docs/figures/07-shadow-task.svg)

统一 Runtime 固定任务契约、预算与工具权限，由 ToolGate 和 C# Core 执行真实知识操作。确定性测试提供者完成了从工程调查到候选预览的流程：61 次替身请求、59 次工具尝试（50 次成功、9 次拒绝）、3 项假设评价及 1 条有效候选预览，未发生正式工程提交。

B5-F 中 OpenAI Responses、Anthropic Messages 和 OpenAI-compatible 适配器通过离线传输替身验证；Local Model 仅通过配置和回环端点测试。Codex 已验证本机托管认证与协议握手，仍属于独立 Agent Harness 类型，不等同于单轮模型 API。**真实模型调用为 0**；不据此声明任何模型的任务成功率或排名。

## 8. 面向人类的拓扑工作台

![拓扑原生工作台目标](docs/figures/08-workbench-target.svg)

下一阶段将现有工程树、拓扑画布与新版知识内核、调查任务和变更预览联动，使用户能从对象、端口或关系直接查看依据、发起调查、提出草案和审核差异。已有旧版桌面界面；上图虚线区域属于产品目标，不是已经通过桌面验收的功能。

采用**源码审查、固定用户操作与真实 Core 回执**作为验收依据，不以截图推断功能正确性。

## 当前开发状态

| 模块 | 状态 |
| --- | --- |
| 原生工程事实解析（3A） | 离线验收通过 |
| 工程知识存储、证据、主张与独立评审（B1–B2.1） | 离线验收通过；真实独立模型评审未验证 |
| 持久问题、假设、评价与依赖维护（B3） | 离线验收通过 |
| 候选、签名授权、协调提交（B4） | 有限合成场景通过 |
| Agent 任务、工具权限与 Shadow-mode（B5-D） | 确定性闭环通过 |
| 统一 Provider 接口及多后端适配（B5-E/F） | 离线通过 |
| 真实模型自主调查 | 未运行 |
| 新知识内核与拓扑工作台联动（3C–3D） | 待实施与操作验收 |
| 跨领域工程验证（3E） | 尚未完成 |

## 运行与开发

旧版桌面入口为 `NRTS.exe` 或 `层图工作台.exe`。在 64 位 Windows 10 / 11 与 .NET Framework 4.8 环境下使用完整发行目录，不要单独复制可执行文件。建议先用工程副本体验，不要直接对原件进行未经核验的写入操作。

新版开发源码请从上述 B5-F 公开分支取得，在独立目录构建。该分支包含较新的内核和离线验证源码；不能把仓库中旧版 exe 当作新版软件。

```powershell
# 在所选版本的源码根目录执行；目标目录需尚不存在
.\构建发行.ps1 -Destination "D:\NRTS-release"
```

具体依赖、命令、运行参数及验证方法参见相应分支的使用说明和验证目录。

## 图示资料

所有功能图独立保存为可编辑 SVG（Scalable Vector Graphics，可缩放矢量图形）文件，见 [docs/figures/](docs/figures/)。它们使用抽象工程示例，区分已验收的功能、现有限制和未来目标，不包含真实工程资料或运行截图。
