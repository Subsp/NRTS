"""Single-task client for native port investigations. No editor or project-wide model access."""
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from .kernel import Problem, require

TOOLS = {"investigation_claim", "investigation_ports", "investigation_inspect",
         "investigation_status", "investigation_answer"}


@asynccontextmanager
async def reviewer(workspace, actor):
    config = StdioServerParameters(
        command=sys.executable,
        args=["-B", str(Path(__file__).resolve().parents[1] / "host.py"), str(workspace),
              "--actor", actor, "--native", "--investigate"],
        env={k: v for k, v in os.environ.items() if k in
             {"NRTS_SYSML", "NRTS_LIB", "SYSMLV2_CACHE_DIR", "TEMP", "TMP", "PYTHONUTF8",
              "PYTHONDONTWRITEBYTECODE"}})
    async with stdio_client(config) as (r, s), ClientSession(r, s) as session:
        await session.initialize()
        names = {t.name for t in (await session.list_tools()).tools}
        require(TOOLS <= names and not names.intersection({"native_patch", "source_quote"}),
                "investigation.host", "read-only host required")

        async def call(name, /, **kw):
            require(name in TOOLS, "investigation.scope", name)
            reply = await session.call_tool(name, kw)
            require(not reply.isError, "investigation.host", name)
            data = json.loads(reply.content[0].text)
            if "error" in data:
                raise Problem(data["error"], name)
            return data

        yield call


async def review(call, task, name, decide):
    """Inspect a bounded complete set. Only the supplied decision function chooses the peer."""
    require(isinstance(task, str) and task, "investigation.unavailable", "exact task required")
    job = await call("investigation_claim", task=task)
    require(job.get("task") == task and task, "investigation.unavailable", "no matching task")
    auth = dict(task=task, lease=job["lease"])
    target = job["target"]["id"]
    try:
        require(job["target"]["type"] == "PortUsage" and not job.get("previous"),
                "review.unsupported", "new port selection required")
        await call("investigation_inspect", id=target, **auth)
        page = await call("investigation_ports", name=name, limit=8, **auth)
        require(page["selected"]["id"] == target and page["revision"] == job["revision"],
                "review.stale", "selection changed")
        require(page["next"] is None and len(page["ports"]) == page["total"] <= 7,
                "review.limit", "manual investigation required")
        refs = [target]
        for port in page["ports"]:
            trace = await call("investigation_inspect", id=port["id"], **auth)
            require(trace["element"]["path"] == port["path"] and trace["revision"] == job["revision"],
                    "review.stale", "selection changed")
            refs.append(port["id"])

        def public(p):
            return {k: v for k, v in p.items() if k in ("path", "direction", "declaredType", "blocker")}

        context = dict(question=job["question"], name=name, selected=public(page["selected"]),
                       options=[public(p) for p in page["ports"]], verification=page["verification"],
                       physicalApplicability=page["physicalApplicability"])
        await call("investigation_status", **auth)
        result = await decide(context)
        require(isinstance(result, dict) and set(result) == {"peer", "text"} and
                isinstance(result["peer"], str) and isinstance(result["text"], str)
                and 0 < len(result["text"].strip()) <= 1200 and "\0" not in result["text"],
                "review.invalid", "expected path or empty string and a short explanation")
        proposal = None
        if result["peer"]:
            matches = [p for p in page["ports"] if p["path"] == result["peer"]]
            require(len(matches) == 1 and matches[0]["blocker"] is None, "review.invalid", "ineligible peer")
            proposal = dict(left=target, right=matches[0]["id"], name=name)
        await call("investigation_status", **auth)
        return await call("investigation_answer", **auth, text=result["text"], references=refs,
                          outcome="suggestion" if proposal else "unknown", connection=proposal)
    except Exception as exc:
        # No provider text, exception detail or guessed connection on failure. A closed lease still wins.
        code = exc.code if isinstance(exc, Problem) else "review.provider"
        await call("investigation_answer", **auth, outcome="unknown", references=[],
                   text="本次调查未完成，未产生工程判断。错误码 " + code)
        raise
