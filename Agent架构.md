# NRTS 智能体原生架构

本分支迁移工程控制层，保留原文件存储、证据链、对象独立性、WinForms 美工及「一键建立」名称。源码需要在 Windows 上重新构建后测试；仓库中旧 exe 不是本分支新客户端。

## 运行链路

1. C# 内核导出当前层文献清单、对象/关系、工程元数据修订号。
2. 统一 Agent Runtime 创建任务契约，约束模型配置、工具、文献范围、预算，记录调用及阅读证据；参数提取也经同一入口。
3. 生成候选后独立回读竞争主张。证据充分时推荐一项；未解决的关系仍保留。
4. 独立语义 Agent 逐批回读已选文本主张。只有所有原引文均有新读取记录、证据支持完整语义的项目进入可批量批准的集合。图面与证据不足项需人工判断。
5. 保存不可变候选归档；在归档旁建立 agent-workspace.json，绑定工程修订号和候选哈希，调用 C# 内核真实校验。修正 Agent 最多两轮提出选择补丁，仅接受通过内核且增加有效候选的补丁；任何未采用的主张保留。
6. 主画布显示候选，未选连线用原有风格的淡色虚线区分。可直接从图中切换候选选择；默认收起证据说明。明确文本主张可一次批量批准，未核验或图面主张仍须逐项审批。
7. 正式提交仍走原 C# 事务、证据哈希、原文位置、版本和身份检查；工程元数据变化使草稿失效，需更新草稿。不同维度提交后其他维度需重新更新。Agent 无直接工程写入权限。

## 协议

- NRTS.exe --agent-command <project> <request.json> <response.json>
- request: {"protocolVersion":1,"operation":"snapshot","scope":"","baseRevision":null}
- operation=validate 时需提供 archive 与 keys，返回 revision、valid、issues、diff、fingerprints。未知操作拒绝，不提供 commit。
- python 智能体/agent_workspace.py <待语义复核.json> --serve 启动 MCP stdio 服务器。工具 get_draft、get_candidate、list_conflicts、get_subgraph、get_object、validate_draft、patch_draft。查询支持 offset/limit 分页或稳定标识精确查询。patch_draft 参数 expectedRevision、add、remove；依赖闭包、版本号与内核校验全部由程序执行。外部工具能修改草稿选择，不能修改候选原文或工程；界面点击「勾选 Agent 建议」读取最新版工作区。
- 新增或修改候选主张通过现有取证/重新生成入口；未开放任意图节点合并、删除既有正式关系、自由修改原文或正式工程写入。身份消歧仍以 Mention 与 Entity 独立、显式对应判断为原则，不自动合并对象。
- 参数提取审计记录存于 %LOCALAPPDATA%/NRTS/agent-runs；包含所选原文和模型响应，按项目敏感数据保护，禁止自动上传。

## 验证

先在独立工作树构建发行，再运行验证/run_all.py 和验证/camera_agent_acceptance.py。详见「本地Agent测试任务.md」。本分支未经 Windows 编译与真实模型验证，不直接合并 main。
