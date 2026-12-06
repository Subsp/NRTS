# NRTS 模型提供者接口 v2

| 提供者 | 统一事件与工具映射 | 运行边界 |
| --- | --- | --- |
| OpenAI Responses | 合并流式文本、提案、结构化结果。可报告实际模型与用量。v2 传输元数据带请求标识与版本化服务等级。 | 注入离线传输。请求标识用于关联，无远端幂等承诺，超时或掉线时不自动重发。 |
| Anthropic Messages | 解析消息和内容分块，组合按索引的工具参数片段。可选统一的 JSON（JavaScript Object Notation，JavaScript 对象表示法）本地验证回退。 | 模拟传输，原生结构化模式及推理档位未启用。用量只在响应字段齐全时计算。 |
| OpenAI-compatible | 解析单条响应及流式函数参数。可选请求流末用量。 | 必须绑定管理员登记的端点标识和精确模型。HTTPS（Hypertext Transfer Protocol Secure，安全超文本传输协议）远程端点或显式数字回环端点。凭据只有系统引用。 |
| Local Model | 注册回环端点、模型及可用的量化、上下文和后端配置。 | 当前提供能力资料和路由测试。无模型进程或推理传输。 |
| Codex | App Server 只读目录和离线事件解析。 | 智能体框架模式。未执行模型轮次，实际模型和精确单轮用量未知。 |

统一任务契约、ToolGate、内核与审计仍由 NRTS Runtime 负责。所有传输只能返回工具提案，端点、认证引用、版本化配置和已批准模型均由可信宿主选择。离线适配器没有内建联网函数。未来接入真实传输时，管理员登记地址还需要传输层的解析地址验证与出站许可。

结构化事件按厂商语义独立投影。文本回退保留同样的本地架构校验。空用量和空身份保留未知。取消、超时、格式错误及传输错误统一映射，请求的实际服务状态仍由可信回执决定。模型轮次和智能体框架结果分别成榜。

[OpenAI Responses 官方流式接口](https://developers.openai.com/api/docs/guides/streaming-responses) · [Anthropic 官方流式接口](https://platform.claude.com/docs/en/build-with-claude/streaming) · [OpenAI Chat Completions 官方接口](https://developers.openai.com/api/reference/resources/chat)
