"""One disposable, restricted Codex process per turn. No local interpretation or fallback."""
from collections import Counter
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

from pydantic import ValidationError

from ...kernel import Problem, packed, require
from .contract import Answer
from .executable import discover
from .gateway import Gateway, ENV_KEY

MODEL="gpt-6.3-sol"
EFFORT="medium"
OFF=("shell_tool","shell_snapshot","multi_agent","unified_exec","apps","plugins",
     "browser_use","computer_use","image_generation")

def command(executable,schema):
    server=Path(__file__).resolve().with_name("bridge.py")
    argv=[str(executable),"exec","--ephemeral","--ignore-user-config","--skip-git-repo-check",
          "--no-subagents","-s","read-only","-m",MODEL,"--json","--output-schema",str(schema)]
    for flag in OFF:
        argv.extend(["--disable",flag])
    # Keep the standard OpenAI authentication and endpoint. Avoid repeated WebSocket
    # timeouts on networks which only allow streamed HTTPS. Process-local settings.
    options={"model_provider":"nrts_openai","model_providers.nrts_openai.name":"NRTS OpenAI",
             "model_providers.nrts_openai.requires_openai_auth":True,
             "model_providers.nrts_openai.supports_websockets":False,
             "model_providers.nrts_openai.wire_api":"responses",
             "model_reasoning_effort":EFFORT,"web_search":"disabled",
             "mcp_servers.nrts.command":Path(sys.executable).as_posix(),
             "mcp_servers.nrts.args":["-I","-B","-X","utf8",server.as_posix()],
             "mcp_servers.nrts.env_vars":[ENV_KEY],
             "mcp_servers.nrts.startup_timeout_sec":55,
             "mcp_servers.nrts.tool_timeout_sec":290,
             "mcp_servers.nrts.required":True}
    for key,value in options.items():
        argv.extend(["-c",key+"="+packed(value)])
    return argv+["-"]


class Stream:
    def __init__(self,stats):
        self.messages=[]
        self.names=[]
        self.stats=stats
        self.failed=False
        self.external=False
        self.invalid_model=False
        self.completed=0

    def consume(self,raw):
        try:
            event=json.loads(raw)
        except (ValueError,TypeError):
            self.failed=True
            return
        if not isinstance(event,dict):
            self.failed=True
            return
        kind=event.get("type")
        if kind in ("thread.started","turn.started","turn.completed"):
            reported=event.get("model")
            if reported is not None:
                if (not isinstance(reported,str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}",reported)
                        or self.stats.get("modelReported",reported)!=reported):
                    self.invalid_model=True
                else:
                    self.stats["modelReported"]=reported
        if kind=="turn.completed":
            self.completed+=1
            usage=event.get("usage") or {}
            if isinstance(usage,dict):
                self.stats["tokens"]={k:v for k,v in usage.items() if isinstance(v,int) and k.endswith("_tokens")}
        if kind=="turn.failed":
            self.failed=True
        if kind=="error" and "reconnecting" in str(event.get("message","")).lower():
            self.stats["reconnects"]=self.stats.get("reconnects",0)+1
        if kind!="item.completed":
            return
        item=event.get("item") or {}
        if not isinstance(item,dict):
            self.failed=True
            return
        t=item.get("type")
        if t=="mcp_tool_call":
            if item.get("server")!="nrts" or not isinstance(item.get("tool"),str):
                self.external=True
                return
            self.failed|=item.get("status")!="completed"
            self.names.append(item.get("tool"))
        elif t=="agent_message":
            self.messages.append(item.get("text",""))
        elif t=="tool_call":
            # This CLI wraps its MCP calls in code-mode exec/wait events. The
            # nested nrts events themselves must still match this turn's ledger.
            if item.get("tool") not in ("exec","wait","functions.exec","functions.wait"):
                self.external=True
        elif t not in ("reasoning","plan","error"):
            self.external=True

    def finish(self,ledger,rc):
        self.stats.update(exitCode=rc,turns=self.completed,toolCalls=len(self.names))
        require(not self.external,"agent.unexpected_tool","unexpected tool")
        require(not self.invalid_model,"agent.model","inconsistent model identity")
        require(rc==0 and self.completed==1 and not self.failed and self.messages,
                "agent.provider","no complete response")
        expected=Counter(row.get("entry",row["tool"]) for row in ledger.events)
        expected.update(getattr(ledger,"over_budget",{}))
        reported=Counter(self.names)
        if reported!=expected:
            self.stats.update(unmatchedProviderCalls=sum((reported-expected).values()),
                              unmatchedHostCalls=sum((expected-reported).values()))
            raise Problem("agent.receipts","model and host calls differ")
        try:
            return Answer.model_validate_json(self.messages[-1])
        except (TypeError,ValueError,ValidationError) as exc:
            raise Problem("agent.response","invalid response") from exc
