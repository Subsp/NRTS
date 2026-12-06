"""Operational telemetry only. This stream never retains model reasoning text."""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from project_output import output_path
from threading import Thread
import hashlib
import json
import os
import re
import time


def utc():
    return datetime.now(timezone.utc).isoformat()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def append(path, record):
    with output_path(path).open("ab") as stream:
        stream.write(canonical(record) + b"\n")


def tool_invocation(folder, run_id, name, version, args, started, result=None, error=None, invocation_id=None):
    append(Path(folder) / "tool-invocations.jsonl",
           {"runId":run_id,"toolInvocationId":invocation_id,"toolName":name,"toolVersion":version,
            "argumentsHash":digest(args),"resultHash":digest(result) if error is None else None,
            "status":"completed" if error is None else "failed",
            "duration":round(time.monotonic()-started,3),"errorCode":error,"recordedAt":utc()})


META = re.compile(r"^(model|provider|reasoning effort): ([A-Za-z0-9._/-]{1,128})$")
RETRY = re.compile(r"(?i)reconnecting[^\d]*(\d+)/(\d+)")
LITERATURE = re.compile(r"^(mcp: literature/|tool literature\.)(inspect_document|find_in_document|read_text|view_page)\b")


def telemetry(reader, output, details):
    expect_tokens = False
    for raw in iter(reader.readline, b""):
        line = raw.decode("utf-8", errors="replace").strip()
        match = META.fullmatch(line)
        event = None
        if match:
            name, value = match.groups()
            details.setdefault(name, value)
            event = line
        elif line == "tokens used":
            expect_tokens = True
            continue
        elif expect_tokens and re.fullmatch(r"[0-9,]+", line):
            details["tokens"] = int(line.replace(",",""))
            event = "tokens used " + str(details["tokens"])
        elif line.startswith("ERROR: Reconnecting") or "WARN codex_core::responses_retry:" in line:
            retry = RETRY.search(line)
            details["retry"] = max(details.get("retry",0), int(retry.group(1)) if retry else 1)
            event = "ERROR: Reconnecting"
        elif line.startswith("ERROR:"):
            event = "ERROR: backend"
            if "401" in line or "unauthorized" in line.lower():
                event += " 401 unauthorized"
            elif "429" in line or "rate limit" in line.lower():
                event += " 429 rate limit"
            elif "workspace routing discovery failed" in line.lower():
                event += " workspace routing discovery failed"
            elif "stream disconnected" in line.lower():
                event += " stream disconnected"
        else:
            call = LITERATURE.match(line)
            if call:
                event = "".join(call.groups())
        expect_tokens = False
        if event:
            output.write((event + "\n").encode("utf-8"))
            output.flush()


@contextmanager
def runtime_stream(log_path, details):
    read_fd, write_fd = os.pipe()
    with os.fdopen(read_fd, "rb") as reader, os.fdopen(write_fd, "wb") as writer, output_path(log_path).open("wb") as output:
        worker = Thread(target=telemetry, args=(reader,output,details), daemon=True)
        worker.start()
        try:
            yield writer
        finally:
            writer.close()
            worker.join(timeout=10)
