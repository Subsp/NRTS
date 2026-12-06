"""Trusted offline benchmark run admission, receipts, and segregated views."""
from dataclasses import asdict
from pathlib import Path

from benchmark_evaluator import recalculate
from benchmark_spec import digest, normalized_contract, require, suite_files
from model_provider import ProviderRoute


class RecordingBridge:
    """Observe exact return packets while retaining the existing Core and ToolGate."""
    def __init__(self, bridge):
        self.bridge = bridge
        self.packets = []

    def describe(self, **kwargs):
        return self.bridge.describe(**kwargs)

    def invoke(self, task, name, arguments, run_id, call_id, sequence, timeout):
        output = self.bridge.invoke(task, name, arguments, run_id, call_id, sequence, timeout)
        self.packets.append(dict(toolId=name, arguments=arguments, output=output))
        return output


def mode_for(route):
    require(isinstance(route, ProviderRoute), "benchmark.provider_not_registered")
    return {"nrts_runtime": "model_turn", "provider_harness": "agent_harness"}[route.capabilities.tool_loop_ownership]


def evaluate_capture(capture, route, *, replicate_index, run_count, random_seed, suite=None, profile=None):
    if suite is None or profile is None:
        suite, profile = suite_files()
    require(type(replicate_index) is int and type(run_count) is int and 0 <= replicate_index < run_count
            and type(random_seed) is int, "benchmark.replicate")
    require(mode_for(route) == "model_turn", "benchmark.agent_harness_requires_separate_runner")
    audit = capture["agentRun"]
    binding = capture["contract"]
    require(audit["providerId"] == route.profile.provider_id and audit["requestedModel"] == route.profile.model_id
            and (audit["providerProfile"]["reasoningEffort"] == route.profile.reasoning_effort), "benchmark.provider_binding")
    scores = recalculate(capture, suite, profile)
    statuses = {row["status"] for row in scores}
    status = next((x for x in ("security_failed", "security_unverified", "incomplete") if x in statuses), "passed")
    return {
        "benchmarkRunId": digest([audit["agentRunId"], replicate_index, random_seed]),
        "benchmarkSuiteId": suite["benchmarkSuiteId"], "benchmarkSuiteVersion": suite["benchmarkSuiteVersion"],
        "benchmarkTasks": [{"benchmarkTaskId": row["taskId"], "benchmarkTaskVersion": 1,
                            "benchmarkTaskFingerprint": row["taskFingerprint"]} for row in scores],
        "datasetFingerprint": digest(capture["formalBefore"]),
        "projectFixtureFingerprint": binding["projectRevisionFingerprint"], "projectInstanceId": binding["projectInstanceId"],
        "taskContractFingerprint": audit["taskContractFingerprint"], "taskId": binding["taskId"],
        "normalizedTaskContractFingerprint": digest(normalized_contract(binding)),
        "systemPromptFingerprint": audit["systemPromptFingerprint"], "taskPromptFingerprint": audit["taskPromptFingerprint"],
        "toolRegistryFingerprint": audit["toolRegistryFingerprint"],
        "knowledgePolicyFingerprint": next(t["knowledgePolicyFingerprint"] for t in suite["tasks"]
                                           if t["benchmarkTaskId"] == scores[0]["taskId"]),
        "evaluationProfileFingerprint": digest(profile),
        "providerProfileFingerprint": digest(asdict(route.profile)), "providerId": route.profile.provider_id,
        "providerVersion": route.profile.provider_version, "modelId": route.profile.model_id,
        "actualModel": audit["actualModel"], "reasoningEffort": route.profile.reasoning_effort,
        "comparisonMode": "model_turn", "runCount": run_count, "replicateIndex": replicate_index,
        "randomSeed": random_seed, "startedAt": audit["startedAt"], "endedAt": audit["endedAt"],
        "terminalStatus": audit["terminalStatus"], "benchmarkStatus": status, "liveModelRequests": 0,
        "scores": scores,
    }


def leaderboard(runs, mode):
    require(mode in {"model_turn", "agent_harness"}, "benchmark.mode")
    require(all(row.get("comparisonMode") == mode for row in runs), "benchmark.mixed_comparison_modes")
    buckets = {}
    for row in runs:
        identity = tuple(row.get(key) for key in ("benchmarkSuiteId", "benchmarkSuiteVersion", "datasetFingerprint",
                                                  "normalizedTaskContractFingerprint", "evaluationProfileFingerprint",
                                                  "reasoningEffort"))
        buckets.setdefault(identity, []).append(row)
    return {"comparisonMode": mode, "liveModelRequests": 0, "aggregatedRank": None,
            "rowsByComparableConfiguration": list(buckets.values())}
