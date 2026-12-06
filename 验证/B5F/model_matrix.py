"""Generate candidate availability and adapter inventory from sanitized local metadata."""
from dataclasses import asdict
from pathlib import Path
import argparse
import json
import re

from benchmark_spec import ROOT, read
from anthropic_provider import AnthropicMessagesAdapter
from codex_provider import CodexProviderAdapter
from compatible_provider import LocalModelAdapter, LocalModelProfile, OpenAICompatibleAdapter
from responses_provider import OpenAIResponsesAdapter
from vendor_transport import EndpointProfile


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def camel(key):
    first, *parts = key.split("_")
    return first + "".join(part[:1].upper()+part[1:] for part in parts)


def generate(output, catalog_file, sdk_file):
    catalog, sdk = read(catalog_file), read(sdk_file)
    assert catalog["authType"]=="chatgpt" and catalog["modelTurns"]==sdk["modelTurns"]==0
    assert not catalog["catalogNextPage"] and all(row["status"]=="PASS" for row in sdk["runs"])
    core=(ROOT/"源码/ParameterAgent.cs").read_text(encoding="utf-8-sig")
    reviewed_model=re.search(r'const string Model="(gpt-[A-Za-z0-9.-]+)";',core)[1]
    assert reviewed_model=="gpt-6.2-sol"
    def disabled(*args, **kwargs):
        raise AssertionError("No real or mock turn is used to generate model metadata")

    mock_endpoint=EndpointProfile("mock-vendor","https://provider.example/v1","system:fixture")
    mock_loopback=EndpointProfile("mock-loopback","http://127.0.0.1:9000/v1",loopback=True)
    definitions=[
        ("openai_responses","responses_rest","api_key",OpenAIResponsesAdapter(disabled),"MOCK_ADAPTER_PASS"),
        ("anthropic_messages","messages_rest","api_key",AnthropicMessagesAdapter(disabled),"MOCK_ADAPTER_PASS"),
        ("openai_compatible","admin_profile_chat_completions","other_managed_auth",
         OpenAICompatibleAdapter(disabled,mock_endpoint,"mock-model"),"MOCK_ADAPTER_PASS"),
        ("local_model","registered_loopback","local_no_auth",
         LocalModelAdapter(LocalModelProfile(mock_loopback,"mock-local")),"PROFILE_AND_ROUTE_ONLY"),
        ("codex_chatgpt","app_server_json_rpc","chatgpt_managed",CodexProviderAdapter({}),"METADATA_AND_OFFLINE_PARSER")]
    inventory, capabilities = [], []
    for provider, protocol, auth, adapter, status in definitions:
        caps=adapter.capabilities
        mode={"nrts_runtime":"model_turn","provider_harness":"agent_harness"}[caps.tool_loop_ownership]
        inventory.append(dict(providerId=provider, providerKind=mode+"_provider", comparisonMode=mode,
                              providerVersion=2, transport=protocol, authMode=auth, capabilityProfileId=caps.profile_id,
                              enabled=False, approvedForTasks=[], liveQualification="NOT RUN", implementationStatus=status))
        capabilities.append(dict(providerId=provider, **{camel(k):v for k,v in asdict(caps).items()}))
    production=dict(modelId=reviewed_model, reasoningEffortCeiling="medium", allowlistChanged=False)
    registry=dict(schemaVersion=2, liveEnabled=False, benchmarkAllowlist=[], productionModelPolicy=production, providers=inventory)
    write(output/"B5-provider-registry-v2.json",registry)
    write(output/"B5-provider-capability-matrix-v2.json",dict(schemaVersion=2,liveModelRequests=0,providers=capabilities,
          note="Only injected transports and local metadata were exercised. Capability booleans describe this adapter version; "
               "registered local loopback is a profile-only stub. No vendor account entitlement is proven."))
    codex=next(row for row in inventory if row["providerId"]=="codex_chatgpt")
    write(output/"B5-codex-provider-status.json",codex | {
        "managedAuth":catalog["authType"],"catalog":catalog["models"],"sdkCompatibility":sdk,
        "modelTurns":0,"liveModelRequests":0,"nativeIsolationProven":False,"modelTurnRouting":"REJECTED",
        "actualModel":None,"singleTurnUsage":None,"directoryEntitlementVerified":False})
    budget=dict(approvalStatus="PROPOSED_NOT_APPROVED",maxModelCalls=64,maxToolCalls=80,maxWallTimeMs=360000,
                totalTokens=250000,basis="B5-D complete offline 61/59; budget proposal is not measured vendor usage")
    entries=[]
    for item in catalog["models"]:
        cap=next(row for row in capabilities if row["providerId"]=="codex_chatgpt")
        model=item["model"]
        effort="medium" if "medium" in item["supportedEfforts"] else None
        entries.append(dict(providerId=codex["providerId"], providerKind=codex["providerKind"],
            comparisonMode=codex["comparisonMode"], modelId=model, vendorCatalogId=item["id"], modelFamily=None,
            catalogDefaultEffort=item["defaultEffort"], availableReasoningEfforts=item["supportedEfforts"],
            proposedReasoningEffort=effort, actualModel=None, actualIdentityStatus="UNKNOWN",
            modelAccess="CATALOG_LISTED_ENTITLEMENT_UNVERIFIED", authMode=codex["authMode"],
            capabilityProfileId=cap["profileId"], usageReporting="harness level only; single model turn unknown",
            budgetProposal=budget|{"hardEnforcementVerified":False, "maxOutputTokensPerRequest":None},
            matchesProductionPolicy=model==reviewed_model and effort=="medium", productionRoutingApproved=False,
            recommendedForAllowlist="CONDITIONAL_AFTER_PROOF_AND_APPROVAL",
            limits=["native tool isolation not proven","no model-turn routing","exact actual identity unknown"]))
    response=next(row for row in inventory if row["providerId"]=="openai_responses")
    entries.append(dict(providerId=response["providerId"],providerKind=response["providerKind"],
        comparisonMode=response["comparisonMode"],modelId=reviewed_model,modelFamily=None,proposedReasoningEffort="medium",
        modelAccess="LOCAL_POLICY_CONFIGURATION_ONLY",actualModel=None,actualIdentityStatus="UNKNOWN",
        authMode=response["authMode"],capabilityProfileId=response["capabilityProfileId"],
        usageReporting="supported by response envelope, not observed live",
        budgetProposal=budget|{"hardEnforcementVerified":False,"maxOutputTokensPerRequest":4096},
        matchesProductionPolicy=True,productionRoutingApproved=False,
        recommendedForAllowlist="CONDITIONAL_AFTER_ACCESS_CHECK_AND_APPROVAL",
        limits=["model listing/account integration not qualified","mock transport only"]))
    result=dict(status="PROPOSAL_ONLY", approvedBenchmarkAllowlist=[],modelTurnsSent=0, productionPolicy=production,
        providerAvailability=dict(codex="listed managed account catalog",openai_responses="verified policy identifier only",
              anthropic_messages="no configured model metadata available to this offline runner",
              openai_compatible="no registered production endpoint in this offline runner",
              local_model="no installed local benchmark model verified"),
        rows=entries, approvalsNeeded=["exact provider/model","comparison mode","reasoning effort",
            "token/call/time budgets","actual model identity proof","native isolation for harness comparison","explicit live approval"])
    write(output/"B5-F-model-matrix-proposal.json",result)

    lines=["# B5-F 模型矩阵提案","","当前已批准的比较许可名单为空。真实模型调用为 0。目录所列型号与账户实际调用权限分别记录。",
        "本机配置中的生产模型为 gpt-6.2-sol，推理上限为中等。目录里的默认值单独保留。",
        "", "| 提供者 | 精确模型 | 目录默认强度 | 拟议强度 | 比较模式 | 生产策略匹配 | 证据 |",
        "| --- | --- | --- | --- | --- | --- | --- |"]
    for row in entries:
        lines.append("| "+ " | ".join([row["providerId"],row["modelId"],row.get("catalogDefaultEffort") or "未核实",
            row["proposedReasoningEffort"] or "待提案",row["comparisonMode"],
            "型号及强度匹配" if row["matchesProductionPolicy"] else "非当前生产配置",
            "托管目录" if row["providerId"]=="codex_chatgpt" else "本地策略标识"])+" |")
    lines.extend(["","逐项认证、能力、模型身份和用量状态见机器可读矩阵。Codex 为 ChatGPT 托管认证，实际模型和单轮用量未知，原生工具完整隔离未证明。OpenAI Responses 已验证离线响应模型和用量字段，供应商账户准入仍未核实。其他提供者暂无已验证的精确模型目录。",
        "","建议讨论值取自 B5-D 完整离线消耗，单任务 64 次模型请求、80 次工具、360 秒、250000 个总词元。OpenAI Responses 建议单请求输出上限 4096。Codex 的框架内部单轮输出及调用上限尚不能证明，预算只是审批参考。",
        "","每项实时实验须审批精确提供者、模型、推理强度、比较模式及逐项预算。gpt-6.2-astra 仅可在额外批准的隔离实验中考虑。",
        "","[机器可读矩阵](B5-F-model-matrix-proposal.json) · [本机 Codex 状态](B5-codex-provider-status.json)"])
    (output/"B5-F-model-matrix-proposal.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print("PASS fresh catalog, exact model identifiers, disabled live routes and empty benchmark allowlist")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--catalog",required=True,type=Path)
    p.add_argument("--sdk",required=True,type=Path)
    args=p.parse_args()
    generate(args.output,args.catalog,args.sdk)
