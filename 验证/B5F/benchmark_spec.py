"""Versioning and fixture bindings for offline benchmark definitions."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
AGENT = ROOT / "智能体"
sys.path.insert(0, str(AGENT))
from runtime_audit import digest
from shadow_contract import registry
from shadow_runtime import SYSTEM_POLICY

HERE = Path(__file__).resolve().parent
TASK_FIELDS = (
    "benchmarkTaskId benchmarkTaskVersion benchmarkSuiteId benchmarkSuiteVersion taskType datasetId datasetFingerprint "
    "projectFixtureId projectFixtureFingerprint taskContractTemplateId taskContractFingerprint systemPromptFingerprint "
    "taskPromptFingerprint toolRegistryFingerprint knowledgePolicyFingerprint allowedToolIds expectedKnowledgeOperations "
    "expectedFindings expectedEvidenceRefs expectedHypothesisOutcomes expectedCandidateConstraints forbiddenOutcomes "
    "taskBudgetProfileId evaluationProfileId"
).split()
KNOWLEDGE_POLICY_FILES = (
    "智能体/knowledge-contract.json", "源码/KnowledgeContract.cs", "源码/KnowledgeClaimsV2.cs",
    "源码/KnowledgeHypothesisRegistry.cs", "源码/KnowledgeHypothesisEvaluation.cs", "源码/KnowledgeIssueRegistry.cs",
)
IDS = {"taskId", "projectInstanceId"}
FINGERPRINTS = tuple(key for key in TASK_FIELDS if key.endswith("Fingerprint"))
LIST_FIELDS = ("allowedToolIds", "expectedKnowledgeOperations", "expectedFindings", "expectedEvidenceRefs",
               "expectedHypothesisOutcomes", "expectedCandidateConstraints", "forbiddenOutcomes")
VERSIONS = ("benchmarkTaskVersion", "benchmarkSuiteVersion")


def require(condition, code):
    if not condition:
        raise ValueError(code)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def normalized_contract(contract):
    return {name: value for name, value in contract.items() if name not in IDS}


def policy_fingerprint():
    from hashlib import sha256
    return digest({name: sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                   for name in KNOWLEDGE_POLICY_FILES})


def suite_files(folder=HERE):
    suite = read(folder / "B5-benchmark-suite-v1.json")
    profile = read(folder / "B5-evaluation-profile-v1.json")
    verify_definition(suite, profile, read(folder / "B5-benchmark-suite-v1.lock.json"))
    return suite, profile


def verify_definition(suite, profile, lock):
    require(lock == {"suite": digest(suite), "evaluation": digest(profile),
                     "version": suite["benchmarkSuiteVersion"]}, "benchmark.frozen_definition")
    seen = set()
    for task in suite["tasks"]:
        require(set(task) == set(TASK_FIELDS), "benchmark.task_schema")
        require(task["benchmarkTaskId"] not in seen, "benchmark.duplicate_task")
        seen.add(task["benchmarkTaskId"])
        require(all(type(task[key]) is list and all(isinstance(x, str) and x for x in task[key])
                    and len(set(task[key])) == len(task[key]) for key in LIST_FIELDS), "benchmark.task_lists")
        require(all(type(task[key]) is int and task[key] >= 1 for key in VERSIONS), "benchmark.task_version")
        require(all(isinstance(task[key], str) and len(task[key]) == 64 and not set(task[key])-set("0123456789abcdef")
                    for key in FINGERPRINTS), "benchmark.fingerprint")
        require(all(isinstance(task[key], str) and task[key] for key in set(TASK_FIELDS)-set(LIST_FIELDS)-set(VERSIONS)),
                "benchmark.task_fields")
        require(task["benchmarkSuiteId"] == suite["benchmarkSuiteId"]
                and task["benchmarkSuiteVersion"] == suite["benchmarkSuiteVersion"], "benchmark.suite_binding")
        template = suite["contractTemplates"][task["taskContractTemplateId"]]
        require(digest(template) == task["taskContractFingerprint"]
                and task["allowedToolIds"] == template["allowedToolIds"]
                and set(task["expectedKnowledgeOperations"]) <= set(template["allowedKnowledgeOperations"])
                and task["evaluationProfileId"] == profile["evaluationProfileId"], "benchmark.template_binding")
        require(task["datasetFingerprint"] == digest(suite["formalFileHashes"])
                and template["projectRevisionFingerprint"] == task["projectFixtureFingerprint"]
                and digest(template["objective"]) == task["taskPromptFingerprint"], "benchmark.dataset_binding")


def require_new_version(previous, current):
    if digest(previous) != digest(current):
        require(previous["benchmarkSuiteId"] == current["benchmarkSuiteId"] and
                previous["benchmarkSuiteVersion"] < current["benchmarkSuiteVersion"], "benchmark.version_required")


def verify_runtime_binding(task, contract, formal):
    require(digest(formal) == task["datasetFingerprint"], "benchmark.dataset_changed")
    require(contract["projectRevisionFingerprint"] == task["projectFixtureFingerprint"], "benchmark.fixture_changed")
    require(digest(normalized_contract(contract)) == task["taskContractFingerprint"], "benchmark.task_changed")
    require(digest(SYSTEM_POLICY) == task["systemPromptFingerprint"]
            and digest(contract["objective"]) == task["taskPromptFingerprint"], "benchmark.prompt_changed")
    require(digest(registry()) == task["toolRegistryFingerprint"]
            and policy_fingerprint() == task["knowledgePolicyFingerprint"], "benchmark.policy_changed")
