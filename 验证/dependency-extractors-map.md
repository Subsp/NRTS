# 依赖提取器与资格入口

| 类型 | 记录字段与版本适配 | 当前资格来源 |
| --- | --- | --- |
| EvidenceV2 / EvidenceReadEvent | `sourceRef`、`locator`、`capture.readEventRef` | `source.current` 复用项目文献定位和源散列，单次读取共享结果 |
| EvidenceVerification | `evidenceId`、`basisRefs`、`policyVersion`。原生包依据与对应 Evidence 定位中的包指纹核对 | 保留历史 `result`，另判断精确来源当前性 |
| ClaimRevision / ClaimAssessment | `evidenceLinks`、`premiseClaimRevisionRefs`、`findings[].verificationRefs`、`findings[].premiseRefs` | `ClaimHead`、`ReviewInputs`、`AssessmentCurrent`。兼容旧前提数组，旧版资格标记 `legacy_unresolved` |
| ReviewAssignment / ReviewGrant | `claimRevisionId`、项目版本、授权源、评审配置和实际 Prompt／工具散列 | `ReviewCurrent`。散列记录没有保存版本名时保留未知值 |
| AgentRunAttestation / AgentReviewOpinion | 精确任务、`readEventRefs`、`toolInvocationRefs`、`modelInvocationRef`，通过同一任务和运行核对授权。意见固定 `runAttestationRef` | B2.1 独立评审汇总使用注册策略、精确主张修订及证据集合。只有与当前集合匹配的争议被登记 |
| Issue / IssueEvent | `trigger.sourceRef`、`resolutionRefs`、`hypothesisRefs`、`supersedesIssueId` | `DurableHistory` 中精确解决事件的依据。历史解决事件可保留，派生解决资格随依据变化 |
| HypothesisRevision / HypothesisEvaluation | v3 至 v5 的前驱、证据链接和精确前提，既有评价的 `inputManifest` | `CollectHypothesisEvaluation` 与已保存的输入指纹。环境变化不会改写原裁决 |
| Candidate / 旧决策 | 已有 `baseProjectRevision`、`claimRevisionRefs`、`evidenceRefs`、审批目标 | 旧绑定继续由 `CandidateView` 和 `ValidateCandidate` 执行。新闭包对缺少映射的候选显示 `legacy_unresolved`。旧审批保留原历史语义 |

索引只从已发布日志生成，包含类型命名空间、方向、字段、规则、动态选择器与反向路径。重建写派生投影。预览不发布事务。可信刷新仅登记可验证问题；若发布前关键源或工程版本已变化，现有事务拒绝发布。
