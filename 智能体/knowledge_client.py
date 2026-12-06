"""Workspace-only client for the native Knowledge Command Service."""
import json
from pathlib import Path
import subprocess
import tempfile
import time
from uuid import uuid4

from agent_runtime import write_json
from project_output import output_path, scratch_directory
from runtime_audit import canonical, digest, tool_invocation, utc

HERE = Path(__file__).resolve().parent
VERSION = "knowledge/1"
CONTRACT = json.loads((HERE / "knowledge-contract.json").read_text(encoding="utf-8"))
CONTRACT_HASH = digest(CONTRACT)


class KnowledgeError(ValueError):
    def __init__(self, code, message, details=None):
        super().__init__(message)
        self.code = code
        self.details = details or {}


class KnowledgeClient:
    def __init__(self, project, audit_folder, binary=HERE.parent / "NRTS.exe"):
        self.project = Path(project).resolve(strict=True)
        self.audit_folder = output_path(audit_folder, directory=True)
        if self.audit_folder.is_relative_to(self.project):
            raise ValueError("Knowledge command audit folder must be outside the project tree.")
        self.audit_folder.mkdir(parents=True, exist_ok=True)
        self.binary = Path(binary).resolve(strict=True)
        self.run_path = self.audit_folder / "agent-run.json"
        self.owns_run = not self.run_path.exists()
        if self.owns_run:
            self.run = {"runId":uuid4().hex,"taskType":"knowledge_workspace","role":"workspace",
                        "projectId":None,"scope":None,"inputSnapshot":None,"modelProvider":None,
                        "requestedModel":None,"actualModel":None,"promptId":None,"promptVersion":None,"promptHash":None,
                        "toolRegistryVersion":VERSION,"toolSchemaHash":CONTRACT_HASH,
                        "permissions":{"projectWrite":False,"commit":False,"knowledge":"workspace"},
                        "budget":{"commandTimeoutSeconds":120},"status":"running","startTime":utc(),
                        "endTime":None,"resultRefs":[]}
            write_json(self.run_path, self.run)
        else:
            self.run = json.loads(self.run_path.read_text(encoding="utf-8"))

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        if self.owns_run:
            self.run.update(status="failed" if exc_type else "completed", endTime=utc())
            write_json(self.run_path, self.run)

    def call(self, operation, arguments=None, *, base=None, idempotency_key=None):
        args = arguments if arguments is not None else {}
        invocation_id = uuid4().hex
        tick = time.monotonic()
        reply = None
        error = None
        try:
            spec = CONTRACT["x-operations"].get(operation)
            if spec is None:
                raise KnowledgeError("knowledge.operation_unknown", "Operation is not a registered workspace capability.")
            context = {"runId":self.run["runId"],"toolInvocationId":invocation_id,"toolVersion":VERSION,
                       "toolRegistryVersion":VERSION,"toolSchemaHash":CONTRACT_HASH}
            packet = {"protocolVersion":1,"operation":operation,"arguments":args,"audit":context}
            if spec["permission"] != "read":
                if not base or not idempotency_key:
                    raise KnowledgeError("knowledge.version_required", "Supply the current base and an idempotency key.")
                packet.update(expectedKnowledgeRevision=base["knowledgeRevision"],
                              expectedProjectRevision=base["projectRevision"],idempotencyKey=idempotency_key)
            with tempfile.TemporaryDirectory(prefix="nrts-knowledge-",dir=scratch_directory()) as temp:
                request, output = (Path(temp) / n for n in ("command.json","receipt.json"))
                request.write_bytes(canonical(packet))
                proc = subprocess.run([str(self.binary),"--knowledge-command",str(self.project),str(request),str(output)],
                                      timeout=120, capture_output=True)
                if not output.is_file():
                    raise KnowledgeError("knowledge.unavailable", "Native command produced no receipt.")
                reply = json.loads(output.read_text(encoding="utf-8"))
            if proc.returncode or not reply.get("ok"):
                raise KnowledgeError(reply.get("code","knowledge.unavailable"), reply.get("message","Native command failed."), reply.get("details"))
            if self.owns_run and operation=="project.snapshot":
                snapshot = reply["result"]["value"]
                self.run.update(projectId=snapshot["projectId"],scope=snapshot["scope"],
                                inputSnapshot={"knowledgeRevision":reply["result"]["knowledgeRevision"],
                                               "projectRevision":reply["result"]["projectRevision"]})
                write_json(self.run_path,self.run)
            return reply["result"]
        except Exception as exc:
            error = getattr(exc, "code", type(exc).__name__)
            raise
        finally:
            tool_invocation(self.audit_folder,self.run["runId"],operation,VERSION,args,tick,reply,error,invocation_id)
