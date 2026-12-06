"""Trusted endpoint metadata and bounded protocol helpers for offline adapters."""
from dataclasses import dataclass
from ipaddress import ip_address
from urllib.parse import urlsplit
import re
from time import monotonic

from model_provider import IDENTIFIER, MAX_EVENTS, MAX_OUTPUT_BYTES, ProviderError, strict_json

FAILURES = {400: "schema_error", 401: "auth_required", 403: "model_not_allowed", 404: "model_unavailable",
            408: "timeout", 422: "schema_error", 429: "rate_limited", 503: "transport_error"}


@dataclass(frozen=True)
class EndpointProfile:
    profile_id: str
    base_url: str
    credential_ref: str | None = None
    loopback: bool = False
    version: int = 1

    def __post_init__(self):
        try:
            url = urlsplit(self.base_url)
            host = url.hostname
            port = url.port
            if (self.version != 1 or not IDENTIFIER.fullmatch(self.profile_id) or "/" in self.profile_id
                    or not host or not re.fullmatch(r"[A-Za-z0-9.:-]+", host)
                    or url.username is not None or url.password is not None or url.query or url.fragment
                    or not re.fullmatch(r"(?:/[a-zA-Z0-9_-]+)*/?", url.path)):
                raise ValueError
            try:
                address = ip_address(host)
            except ValueError:
                address = None
            if self.loopback:
                if address is None or not address.is_loopback or url.scheme not in {"http", "https"} or not port:
                    raise ValueError
            elif (url.scheme != "https" or "." not in host or host.endswith((".localhost", ".local", ".internal"))
                  or address is not None or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label)
                                                   for label in host.split("."))):
                raise ValueError
            if self.credential_ref is not None and not re.fullmatch(r"system:[A-Za-z0-9_.-]{1,80}", self.credential_ref):
                raise ValueError
        except (ValueError, TypeError):
            raise ProviderError("model_not_allowed") from None


def send_once(send, timeout_ms, cancel, *args):
    """No resend on a disconnect, timeout, or ambiguous dispatch."""
    deadline = monotonic() + timeout_ms / 1000
    try:
        response = send(*args)
    except OSError as error:
        code = FAILURES.get(getattr(error, "code", None))
        if code:
            raise ProviderError(code) from None
        raise
    frames = iter((response,)) if type(response) is dict else iter(response)
    try:
        for idx, frame in enumerate(frames, 1):
            if cancel.is_set():
                raise ProviderError("cancelled")
            if monotonic() >= deadline:
                raise ProviderError("timeout")
            if idx > MAX_EVENTS:
                raise ProviderError("output_limit")
            yield frame
    finally:
        close = getattr(frames, "close", None)
        if close:
            close()


def aliases(request):
    return {f"nrts_tool_{index}": schema for index, schema in enumerate(request.tool_schemas)}


def proposal(names, name, request_id, arguments):
    if name not in names:
        raise ProviderError("schema_error")
    return {"toolId": names[name]["toolId"], "requestId": request_id,
            "arguments": strict_json(arguments) if isinstance(arguments, str) else arguments}


class ToolFragments:
    def __init__(self):
        self.size = 0
        self.parts = {}

    def append(self, index, *, name="", identifier="", arguments=""):
        if (type(index) is not int or not 0 <= index < 64 or not all(
                isinstance(value, str) for value in (name, identifier, arguments))):
            raise ProviderError("schema_error")
        self.size += sum(len(value.encode("utf-8")) for value in (name, identifier, arguments))
        if self.size > MAX_OUTPUT_BYTES:
            raise ProviderError("output_limit")
        entry = self.parts.setdefault(index, [[], [], []])
        for group, fragment in zip(entry, (name, identifier, arguments)):
            group.append(fragment)

    def pop(self, index, names):
        name, key, args = map("".join, self.parts.pop(index))
        return proposal(names, name, key, args)
