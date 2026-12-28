"""Offline round trip for the built-in stdio adapter.

Host calls run(gate, server_port, actor, session, p, b, r). server_port must
come from the bound Host, never a request. Gateway.tool should permit only
overview / parameters for purpose='check' and recheck the live grant at exit.
"""
import asyncio
from datetime import timedelta
import os
from pathlib import Path
import secrets
import sys
import time

import nrts.engineering as engineering
from nrts.engineering.vault import audit, branch, demand, digest, revision

EXPECTED = frozenset(('overview', 'locate', 'topology', 'parameters', 'impact', 'preview'))
MESSAGES = {
    'startup': '本机工具进程未能启动，请检查运行依赖和本机服务。',
    'discover': '外接工具清单与此版本不一致，请检查本机运行组件。',
    'read': '工程概况回读未通过，授权或版本可能已变化。',
    'parameter': '参数回读与本版模型不一致，请检查当前版本和授权。',
    'revoke': '未能确认本次自检授权已经失效，未判为通过。',
    'exit': '本机工具进程未正常结束，请稍后重试。',
}


async def _probe(state, port, token, b, r, saved, sample, retire):
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    path = Path(engineering.__file__).resolve().with_name('assistant.py')
    params = StdioServerParameters(
        command=sys.executable, args=['-I', '-B', '-X', 'utf8', str(path)],
        env={'NRTS_DESK_PORT': str(port), 'NRTS_DESK_GRANT': token})
    deadline = timedelta(seconds=9)
    with open(os.devnull, 'w', encoding='utf8') as sink, anyio.fail_after(35):
        async with stdio_client(params, errlog=sink) as (reader, writer):
            async with ClientSession(reader, writer) as client:
                await client.initialize()
                state['phase'] = 'discover'
                tools = [t.name for t in (await client.list_tools()).tools]
                demand(len(tools) == len(EXPECTED) and set(tools) == EXPECTED, 'tool list')
                state['phase'] = 'read'
                reply = await client.call_tool('overview', {}, read_timeout_seconds=deadline)
                data = reply.structuredContent or {}
                demand(not reply.isError and data.get('branch') == b and data.get('revision') == r and
                       data.get('number') == saved['number'] and
                       data.get('summary', {}).get('modelDigest') == saved['summary']['modelDigest'], 'read')
                if sample is not None:
                    state['phase'] = 'parameter'
                    reply = await client.call_tool('parameters', {'query': sample['key']},
                                                   read_timeout_seconds=deadline)
                    data = reply.structuredContent or {}
                    rows = data.get('result', []) if isinstance(data, dict) else data
                    demand(not reply.isError and any(
                        all(record.get(k) == sample.get(k) for k in ('key', 'file', 'line', 'value', 'type', 'unit'))
                        for record in rows), 'parameter')
                state['phase'] = 'revoke'
                demand(retire(), 'check superseded')
                # A transport failure alone is not evidence of a denied grant.
                denied = await client.call_tool('overview', {}, read_timeout_seconds=deadline)
                demand(denied.isError and not denied.structuredContent and any(
                    '授权' in getattr(item, 'text', '') and
                    any(term in item.text for term in ('撤销', '失效', '过期'))
                    for item in denied.content), 'revocation')
                state['phase'] = 'exit'


def run(gate, port, actor, session, p, b, r):
    """No provider, no user-supplied command/path/URL, and no client secret in output."""
    d = gate.d
    demand(type(port) is int and 1024 <= port <= 65535, '本机工具端口不可用。')
    live = d.access.lookup(session)
    if not live or live != actor:
        raise PermissionError('请重新登录工程库。')
    d.require(live, 'export', p)
    with d.v.db() as db:
        demand(branch(db, p, b)['head'] == r, '请选择方案的最新版本。')
        record = revision(db, p, r)
    index = d.v.index(record)
    # Query only one exact, bounded name supported by the existing local adapter.
    # Avoid long ambiguous names which may exceed its query and result limits.
    sample = next((row for row in index['parameters'] if row.get('editable') and
                   len(row['key']) <= 140 and not row.get('ambiguous')), None)
    started = time.monotonic()
    token = secrets.token_urlsafe(34)
    key = digest(token.encode())
    # Independent, short-lived entry. Do not call grant(), which rotates professional clients.
    cap = dict(p=p, b=b, r=r, user=live['user'], session=session,
               purpose='check', until=started+45)
    with gate.lock:
        busy = [g for g in gate.grants.values() if g.get('purpose') == 'check' and g['until'] > started]
        demand(len(busy) < 3 and not any(g['user'] == live['user'] for g in busy), '自检正在运行，请稍后重试。')
        gate.grants[key] = cap

    def retire():
        with gate.lock:
            if gate.grants.get(key) is not cap:
                return False
            gate.grants.pop(key)
            return time.monotonic() < cap['until']

    state = dict(phase='startup')
    passed = False
    try:
        asyncio.run(_probe(state, port, token, b, r, record, sample, retire))
        passed = True
    except Exception:
        # The SDK may wrap errors with its command and environment. Do not
        # emit a traceback, provider response, raw token, or model data here.
        pass
    finally:
        retire()
    elapsed = round(time.monotonic() - started, 2)
    with d.v.db(True) as db:
        d.require(live, 'export', p)
        demand(branch(db, p, b)['head'] == r, '方案已换版，请重新自检。')
        audit(db, p, live['user'], 'toolCheck', dict(valid=passed, phase=state['phase'],
              elapsed=elapsed, parameter=sample is not None, network='loopback'), bid=b, rid=r)
    if not passed:
        raise ValueError(MESSAGES[state['phase']])
    return dict(ok=True, number=record['number'], tools=sorted(EXPECTED), readback=True,
                parameterChecked=sample is not None, revoked=True, elapsed=elapsed,
                externalModel=False)

