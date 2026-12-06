# B5-F 模型矩阵提案

当前已批准的比较许可名单为空。真实模型调用为 0。目录所列型号与账户实际调用权限分别记录。
本机配置中的生产模型为 gpt-6.2-sol，推理上限为中等。目录里的默认值单独保留。

| 提供者 | 精确模型 | 目录默认强度 | 拟议强度 | 比较模式 | 生产策略匹配 | 证据 |
| --- | --- | --- | --- | --- | --- | --- |
| codex_chatgpt | gpt-6.2-sol | low | medium | agent_harness | 型号及强度匹配 | 托管目录 |
| codex_chatgpt | gpt-6.2-astra | low | medium | agent_harness | 非当前生产配置 | 托管目录 |
| codex_chatgpt | gpt-6.1-terra | low | medium | agent_harness | 非当前生产配置 | 托管目录 |
| codex_chatgpt | gpt-6.1-sol | low | medium | agent_harness | 非当前生产配置 | 托管目录 |
| codex_chatgpt | gpt-6-astra | medium | medium | agent_harness | 非当前生产配置 | 托管目录 |
| codex_chatgpt | gpt-6-sol | medium | medium | agent_harness | 非当前生产配置 | 托管目录 |
| codex_chatgpt | gpt-6-luna | medium | medium | agent_harness | 非当前生产配置 | 托管目录 |
| codex_chatgpt | gpt-5.6-luna | medium | medium | agent_harness | 非当前生产配置 | 托管目录 |
| openai_responses | gpt-6.2-sol | 未核实 | medium | model_turn | 型号及强度匹配 | 本地策略标识 |

逐项认证、能力、模型身份和用量状态见机器可读矩阵。Codex 为 ChatGPT 托管认证，实际模型和单轮用量未知，原生工具完整隔离未证明。OpenAI Responses 已验证离线响应模型和用量字段，供应商账户准入仍未核实。其他提供者暂无已验证的精确模型目录。

建议讨论值取自 B5-D 完整离线消耗，单任务 64 次模型请求、80 次工具、360 秒、250000 个总词元。OpenAI Responses 建议单请求输出上限 4096。Codex 的框架内部单轮输出及调用上限尚不能证明，预算只是审批参考。

每项实时实验须审批精确提供者、模型、推理强度、比较模式及逐项预算。gpt-6.2-astra 仅可在额外批准的隔离实验中考虑。

[机器可读矩阵](B5-F-model-matrix-proposal.json) · [本机 Codex 状态](B5-codex-provider-status.json)
