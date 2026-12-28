"""Stdio-only adapter. Started with isolated Python, no engineering imports or project paths."""
import json
import os
import socket

import anyio
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool, ToolAnnotations


def connect(address,req):
    port,token=address.split(".",1)
    with socket.create_connection(("127.0.0.1",int(port)),timeout=3) as sock:
        sock.settimeout(280)
        sock.sendall(json.dumps(dict(req,key=token),ensure_ascii=False,separators=(",",":")).encode()+b"\n")
        with sock.makefile("rb") as stream:
            raw=stream.readline(192000)
        if not raw.endswith(b"\n"):
            raise OSError("closed")
        return json.loads(raw)


async def main():
    address=os.environ.pop("NRTS_TURN_LINK")
    app=Server("nrts")
    # The ledger is serial. Queue bursts here instead of racing to fill the
    # socket backlog. Never retry a call that may already own a receipt.
    requests=anyio.CapacityLimiter(2)

    @app.list_tools()
    async def discover():
        specs=await anyio.to_thread.run_sync(connect,address,dict(discover=True),limiter=requests)
        return [Tool(**spec,annotations=ToolAnnotations(
            readOnlyHint=True,destructiveHint=False,openWorldHint=False,idempotentHint=False))
                for spec in specs]

    @app.call_tool(validate_input=False)
    async def call(name,arguments):
        try:
            result=await anyio.to_thread.run_sync(connect,address,dict(name=name,arguments=arguments),limiter=requests)
        except (OSError,ValueError):
            result=dict(ok=False,error="agent.channel_closed")
        return [TextContent(type="text",text=json.dumps(result,ensure_ascii=False,separators=(",",":")))]

    async with stdio_server() as (reader,writer):
        await app.run(reader,writer,app.create_initialization_options())


if __name__=="__main__":
    anyio.run(main)
