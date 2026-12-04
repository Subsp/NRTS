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

VERSION = 1
MODEL = "gpt-6.2-sol"
TOOLS = ("inspect_document", "find_in_document", "read_text", "view_page")


def utc():
    return datetime.now(timezone.utc).isoformat()


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def write_json(path, value):
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(json_bytes(value))
    temp.replace(path)


def event(folder, stream, kind, **fields):
    record = {"utc": utc(), "event": kind, **fields}
    with (folder / stream).open("a", encoding="utf-8") as out:
        out.write(json.dumps(record, ensure_ascii=False) + "\n")


def task_type(schema):
    fields = schema["properties"]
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
    timeout = 300 if kind in ("resolve_conflicts", "review_semantics", "repair_draft") else 900
    if kind == "extract_parameters":
        timeout = 165
    return {
        "protocolVersion": VERSION, "taskId": uuid4().hex,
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
                   "maxToolCalls": 96 if kind in ("resolve_conflicts", "review_semantics", "repair_draft") else 4096},
        "completion": {"output": "proposal.json", "requiresDomainValidation": True}
    }


def invoke(cli, folder, prompt, schema, literature=True):
    if not cli:
        raise DiagnosticError("model.not_found", "未找到模型程序，请配置 Codex。")
    folder = Path(folder).resolve()
    contract_path = folder / "agent-task.json"
    if contract_path.exists():
        raise DiagnosticError("agent.task_exists", "不能覆盖已有任务记录，请新建任务目录。")
    contract = make_contract(folder, prompt, schema, cli, literature)
    write_json(folder / "schema.json", schema)
    (folder / "prompt.txt").write_text(prompt, encoding="utf-8")
    write_json(contract_path, contract)
    # A previous proposal must never be mistaken for the current response.
    output = folder / "proposal.json"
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
    event(folder, "agent-events.jsonl", "started", taskId=task_id, argv=opts)
    state = "failed"
    try:
        with (folder / "cli.log").open("wb") as log:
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
        if not output.is_file():
            raise DiagnosticError("model.output_missing", "模型未生成 proposal.json")
        state = "proposal_received"
    except Exception as exc:
        event(folder, "agent-events.jsonl", "error", taskId=task_id,
              code=getattr(exc, "code", type(exc).__name__), message=str(exc))
        raise
    finally:
        event(folder, "agent-events.jsonl", "finished", taskId=task_id, state=state,
              elapsedSeconds=round(time.monotonic() - started, 3),
              outputSha256=fingerprint(output.read_bytes()) if output.is_file() else None)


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

    def call(self, reader, name, args):
        if not self.contract:
            return reader.call(name, args)
        self.calls += 1
        task_id = self.contract["taskId"]
        permissions = self.contract["permissions"]
        event(self.folder, "agent-tool-events.jsonl", "tool_started",
              taskId=task_id, sequence=self.calls, tool=name, arguments=args)
        try:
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
            event(self.folder, "agent-tool-events.jsonl", "tool_finished",
                  taskId=task_id, sequence=self.calls, ok=False, error=str(exc))
            raise


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parameters", action="store_true", required=True)
    parser.add_argument("--cli", required=True)
    parser.add_argument("--folder", type=Path, required=True)
    args = parser.parse_args()
    schema = json.loads((args.folder / "schema-input.json").read_text(encoding="utf-8-sig"))
    invoke(args.cli, args.folder, sys.stdin.buffer.read().decode("utf-8"), schema, literature=False)
