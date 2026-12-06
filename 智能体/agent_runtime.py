"""Bounded model execution with an explicit, durable task contract.

This module owns invocation policy, not topology semantics. A model response is
an untrusted proposal until the caller's domain validator checks it.
"""
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from diagnostics import DiagnosticError
from project_output import output_path
from runtime_audit import append as audit_append, digest as audit_digest, runtime_stream, tool_invocation

VERSION = 1
MODEL = "gpt-6.2-sol"
TOOLS = ("inspect_document", "find_in_document", "read_text", "view_page")
TOOL_REGISTRY_VERSION = "literature/1"


def utc():
    return datetime.now(timezone.utc).isoformat()


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def write_json(path, value):
    path = output_path(path)
    temp = output_path(path.with_name(path.name + ".tmp"))
    temp.write_bytes(json_bytes(value))
    temp.replace(path)


def event(folder, stream, kind, **fields):
    record = {"utc": utc(), "event": kind, **fields}
    with output_path(folder / stream).open("a", encoding="utf-8") as out:
        out.write(json.dumps(record, ensure_ascii=False) + "\n")


def task_type(schema):
    fields = schema["properties"]
    for field, kind in (("evidenceRepairs", "repair_evidence"), ("visualReviews", "review_visual"),
                        ("candidateRepairs", "repair_candidate"), ("issueFindings", "investigate_issue")):
        if field in fields:
            return kind
    if "patches" in fields:
        return "repair_draft"
    if "semanticReviews" in fields:
        return "review_semantics"
    if "conflictReviews" in fields:
        return "resolve_conflicts"
    if "assessments" in fields:
        return "read_documents"
    if "gaps" in fields:
        return "collect_evidence"
    if "rows" in fields and "missing" in fields:
        return "extract_parameters"
    return "synthesize_topology"


def make_contract(folder, prompt, schema, cli, literature=True):
    kind = task_type(schema)
    manifest = folder / "来源清单.json"
    catalog_bytes = manifest.read_bytes() if literature else b""
    catalog = json.loads(catalog_bytes.decode("utf-8-sig")) if literature else {}
    limited = kind in ("resolve_conflicts", "review_semantics", "review_visual", "repair_draft",
                       "repair_candidate", "repair_evidence", "investigate_issue")
    timeout = 300 if limited else 900
    if kind == "extract_parameters":
        timeout = 165
    schemas = []
    if literature:
        from reader import TOOLS as schemas
    run_id = uuid4().hex
    return {
        "protocolVersion": VERSION, "taskId": run_id, "runId": run_id,
        "taskType": kind, "createdUtc": utc(),
        "scope": catalog.get("scope"), "projectId": catalog.get("projectId"),
        "input": {"promptSha256": fingerprint(prompt.encode("utf-8")),
                  "schemaSha256": fingerprint(json_bytes(schema)),
                  "catalogSha256": fingerprint(catalog_bytes) if literature else None},
        "backend": {"executable": str(cli), "requestedModel": MODEL,
                    "runtimeSha256": fingerprint(Path(__file__).read_bytes()),
                    "readerSha256": fingerprint(Path(__file__).with_name("reader.py").read_bytes()) if literature and Path(__file__).with_name("reader.py").exists() else None,
                    "reasoningEffort": "medium", "sandbox": "read-only",
                    "webSearch": False, "ephemeral": True},
        "permissions": {"tools": list(TOOLS) if literature else [],
                        "documents": [d["id"] for d in catalog.get("documents", [])],
                        "projectWrite": False, "commit": False},
        "budget": {"timeoutSeconds": timeout,
                   "maxToolCalls": 32 if kind in ("repair_evidence", "repair_candidate", "investigate_issue") else 96 if limited else 4096},
        "completion": {"output": "proposal.json", "requiresDomainValidation": True},
        "toolRegistryVersion": TOOL_REGISTRY_VERSION, "toolSchemaHash": audit_digest(schemas)
    }


def invoke(cli, folder, prompt, schema, literature=True):
    if not cli:
        raise DiagnosticError("model.not_found", "未找到模型程序，请配置 Codex。")
    folder = output_path(folder, directory=True)
    contract_path = folder / "agent-task.json"
    if contract_path.exists():
        raise DiagnosticError("agent.task_exists", "不能覆盖已有任务记录，请新建任务目录。")
    contract = make_contract(folder, prompt, schema, cli, literature)
    write_json(folder / "schema.json", schema)
    output_path(folder / "prompt.txt").write_bytes(prompt.encode("utf-8"))
    write_json(contract_path, contract)
    # A previous proposal must never be mistaken for the current response.
    output = output_path(folder / "proposal.json")
    if output.exists():
        output.unlink()
    toml = lambda value: json.dumps(value, ensure_ascii=False)
    opts = [str(cli), "exec", "--ephemeral", "--skip-git-repo-check",
            "--ignore-user-config", "-s", "read-only", "-m", MODEL,
            "-c", "model_reasoning_effort=medium", "-c", "web_search=disabled",
            "--disable", "shell_tool", "--disable", "unified_exec",
            "--disable", "apps", "--disable", "plugins"]
    if literature:
        opts += ["-c", "mcp_servers.literature.command=" + toml(sys.executable),
                 "-c", "mcp_servers.literature.args=" + toml(
                     [str(Path(__file__).with_name("reader.py")), str(folder / "来源清单.json")]),
                 "-c", "mcp_servers.literature.required=true"]
    opts += ["--output-schema", "schema.json", "-o", "proposal.json", "-"]
    started = time.monotonic()
    task_id = contract["taskId"]
    provider = "openai/codex"
    details = {}
    run_path = folder / "agent-run.json"
    run_record = {"runId": task_id, "taskType": contract["taskType"], "role": contract["taskType"],
                  "projectId": contract["projectId"], "scope": contract["scope"], "inputSnapshot": contract["input"],
                  "modelProvider": provider, "requestedModel": MODEL, "actualModel": None,
                  "promptId": contract["taskType"], "promptVersion": str(VERSION),
                  "promptHash": contract["input"]["promptSha256"], "toolRegistryVersion": contract["toolRegistryVersion"],
                  "toolSchemaHash": contract["toolSchemaHash"], "permissions": contract["permissions"],
                  "budget": contract["budget"], "status": "running", "startTime": utc(), "endTime": None, "resultRefs": []}
    write_json(run_path, run_record)
    event(folder, "agent-events.jsonl", "started", taskId=task_id, argv=opts)
    state = "failed"
    error = None
    try:
        with runtime_stream(folder / "cli.log", details) as log:
            with subprocess.Popen(opts, stdin=subprocess.PIPE, cwd=folder,
                                  stdout=log, stderr=subprocess.STDOUT) as proc:
                try:
                    proc.communicate(prompt.encode("utf-8"),
                                     timeout=contract["budget"]["timeoutSeconds"])
                except subprocess.TimeoutExpired:
                    state = "timeout"
                    if os.name == "nt" and proc.poll() is None:
                        subprocess.run(["taskkill.exe", "/PID", str(proc.pid), "/T", "/F"],
                                       stdout=log, stderr=log)
                    if proc.poll() is None:
                        proc.kill()
                    proc.communicate()
                    raise
                if proc.returncode:
                    raise RuntimeError("模型调用失败（%s），见 %s" % (proc.returncode, folder / "cli.log"))
        if details.get("model") and details["model"] != MODEL:
            raise DiagnosticError("model.changed", "模型服务报告的实际模型与任务合同不同。")
        if not output.is_file():
            raise DiagnosticError("model.output_missing", "模型未生成 proposal.json")
        state = "proposal_received"
    except Exception as exc:
        error = getattr(exc, "code", type(exc).__name__)
        event(folder, "agent-events.jsonl", "error", taskId=task_id,
              code=error, message=str(exc))
        raise
    finally:
        elapsed = round(time.monotonic() - started, 3)
        response_hash = fingerprint(output.read_bytes()) if output.is_file() else None
        event(folder, "agent-events.jsonl", "finished", taskId=task_id, state=state,
              elapsedSeconds=elapsed, outputSha256=response_hash)
        run_record.update(status=state, actualModel=details.get("model"), endTime=utc(),
                          resultRefs=[{"file":"proposal.json","sha256":response_hash}] if state=="proposal_received" else [])
        write_json(run_path, run_record)
        audit_append(folder / "model-invocations.jsonl",
                     {"runId":task_id,"provider":details.get("provider",provider),"actualModel":details.get("model"),
                      "requestHash":audit_digest({"configuration":contract["backend"],"inputs":contract["input"],
                                                  "tools":contract["toolSchemaHash"]}),"responseHash":response_hash,
                      "latency":elapsed,"usage":{"reportedTotalTokens":details["tokens"]} if "tokens" in details else None,
                      "retry":details.get("retry",0),"finishReason":state,"error":error})


class ToolGate:
    """Enforce the contract at the MCP reader boundary, including failed calls."""
    def __init__(self, folder, catalog_path):
        self.folder = Path(folder)
        self.calls = 0
        path = self.folder / "agent-task.json"
        self.contract = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        if self.contract:
            if self.contract["protocolVersion"] != VERSION:
                raise ValueError("未知 Agent 任务协议版本")
            if fingerprint(Path(catalog_path).read_bytes()) != self.contract["input"]["catalogSha256"]:
                raise ValueError("任务来源清单已改变")
            reader_digest = self.contract.get("backend", {}).get("readerSha256")
            if reader_digest and fingerprint(Path(__file__).with_name("reader.py").read_bytes()) != reader_digest:
                raise DiagnosticError("tool.contract_changed", "任务启动后的文献工具实现已变更。")

    def call(self, reader, name, args):
        if not self.contract:
            return reader.call(name, args)
        self.calls += 1
        task_id = self.contract["taskId"]
        permissions = self.contract["permissions"]
        from reader import TOOLS as schemas
        started = time.monotonic()
        result = None
        error = None
        call_id = task_id+"-"+str(self.calls)
        event(self.folder, "agent-tool-events.jsonl", "tool_started",
              taskId=task_id, sequence=self.calls, tool=name, arguments=args)
        try:
            if self.contract.get("toolSchemaHash", audit_digest(schemas)) != audit_digest(schemas):
                raise DiagnosticError("tool.contract_changed", "任务启动后的工具架构已变更。")
            if self.calls > self.contract["budget"]["maxToolCalls"]:
                raise ValueError("超出任务工具调用预算")
            if name not in permissions["tools"] or args.get("doc") not in permissions["documents"]:
                raise ValueError("工具或文献超出本任务授权范围")
            result = reader.call(name, args)
            # Actual returned evidence is persisted by Reader in 阅读记录.jsonl.
            first = json.loads(result[0]["text"])
            event(self.folder, "agent-tool-events.jsonl", "tool_finished",
                  taskId=task_id, sequence=self.calls, ok=True, readId=first.get("read_id"),
                  resultSha256=fingerprint(json_bytes(result)))
            return result
        except Exception as exc:
            error = getattr(exc, "code", type(exc).__name__)
            event(self.folder, "agent-tool-events.jsonl", "tool_finished",
                  taskId=task_id, sequence=self.calls, ok=False, error=str(exc))
            raise
        finally:
            tool_invocation(self.folder, task_id, name, self.contract.get("toolRegistryVersion",TOOL_REGISTRY_VERSION),
                            args, started, result, error, call_id)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parameters", action="store_true", required=True)
    parser.add_argument("--cli", required=True)
    parser.add_argument("--folder", type=Path, required=True)
    args = parser.parse_args()
    schema = json.loads((args.folder / "schema-input.json").read_text(encoding="utf-8-sig"))
    invoke(args.cli, args.folder, sys.stdin.buffer.read().decode("utf-8"), schema, literature=False)
