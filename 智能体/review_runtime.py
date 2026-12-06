"""Private, tool-free provider worker for the C# independent review runtime."""
import hashlib
import json
import os
import sys
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_RESPONSE_BYTES = 1_048_576


def text_hash(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def object_schema(properties):
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


STRING = {"type": "string"}


def choices(*values):
    return {"type": "string", "enum": list(values)}


RESULT_SCHEMA = object_schema({
    "verdict": choices("supported", "contradicted", "inconclusive"),
    "rationale": STRING,
    "evidenceRefs": {"type": "array", "items": STRING},
    "findings": {"type": "array", "items": object_schema({
        "evidenceId": STRING,
        "relation": choices("supports", "contradicts", "context", "qualifies"),
        "obligation": STRING,
        "coverage": choices("direct", "partial"),
        "quote": STRING,
        "explanation": STRING,
    })},
})


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def provider_request(payload, timeout):
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ValueError("The installed provider has no configured credential.")
    req = Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    with build_opener(NoRedirect()).open(req, timeout=timeout) as response:
        body = response.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise ValueError("Provider response exceeds the transport budget.")
    return json.loads(body)


def execute(job, send=provider_request):
    if job["schemaVersion"] != 1 or job["provider"] != "openai/responses":
        raise ValueError("Unsupported installed provider.")
    if text_hash(job["prompt"]) != job["promptSha256"]:
        raise ValueError("Prompt differs from the assignment.")
    context = job["context"]
    if set(context) != {"scope", "sources", "statement"}:
        raise ValueError("Unexpected provider context.")
    if any(text_hash(s["content"]) != s["contentHash"] for s in context["sources"]):
        raise ValueError("Source differs from the Core read event.")
    payload = {
        "model": job["requestedModel"],
        "instructions": job["prompt"],
        "input": json.dumps(context, ensure_ascii=False, separators=(",", ":")),
        "max_output_tokens": min(4096, max(256, job["maxOutputBytes"] // 3)),
        "reasoning": {"effort": "medium"},
        "store": False,
        "tools": [],
        "text": {"format": {"type": "json_schema", "name": "independent_review", "strict": True, "schema": RESULT_SCHEMA}},
    }
    response = send(payload, job["timeoutSeconds"])
    if response.get("status") != "completed":
        raise ValueError("The review response did not complete.")
    messages = []
    for item in response["output"]:
        if item["type"] == "reasoning":
            continue
        if item["type"] != "message" or item.get("role") != "assistant":
            raise ValueError("Unexpected provider tool or output.")
        for part in item["content"]:
            if part["type"] != "output_text":
                raise ValueError("No structured opinion was delivered.")
            messages.append(part["text"])
    if len(messages) != 1 or len(messages[0].encode("utf-8")) > job["maxOutputBytes"]:
        raise ValueError("Invalid provider output budget.")
    result = json.loads(messages[0])
    return {
        **{k: job[k] for k in ("provider", "requestedModel", "promptSha256", "toolRegistrySha256",
                               "inputFingerprint", "executionInputFingerprint")},
        "actualModel": response.get("model"),
        "finishReason": "completed",
        "output": result,
    }


if __name__ == "__main__":
    try:
        job = sys.stdin.buffer.read(MAX_RESPONSE_BYTES + 1)
        if len(job) > MAX_RESPONSE_BYTES:
            raise ValueError("Run input exceeds the transport budget.")
        output = json.dumps(execute(json.loads(job)), ensure_ascii=True, separators=(",", ":"))
        sys.stdout.buffer.write(output.encode("ascii"))
    except Exception:
        # Never copy provider errors, source text, or provider credentials to diagnostics.
        sys.exit("Independent review worker failed.")
