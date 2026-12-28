"""OpenSysML 0.14.1 is the only producer of element changes and sync decisions.

The adapter consumes its pinned text protocol. No source text is used to guess
element identities, and a failed run cannot fall back to a text-only verdict.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from .engine_io import documents, staged, clean_message

KINDS = ('create', 'update', 'delete', 'conflict')
SUMMARY = re.compile(r'(\d+) create\(s\), (\d+) update\(s\), (\d+) delete\(s\), (\d+) conflict\(s\)')
EMPTY = 'nothing to change: the model and the repository agree'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def decode_result(proc, *, confirmed=False):
    """An exit of zero can still be a refused delete. Reject partial output."""
    lines = proc.stdout.decode('utf8').rstrip('\r\n').split('\n')
    err = proc.stderr.decode('utf8','replace')
    if (len(lines) < 2 or not lines[0].startswith('sync diff against ')
            or proc.returncode not in (0,1)):
        raise ValueError('OpenSysML 未完成差异计算。' + clean_message(err, Path.cwd()))
    match = SUMMARY.fullmatch(lines[-1])
    if lines[-1] != EMPTY and not match:
        raise ValueError('OpenSysML 没有返回完整的变更统计，已停止。')
    counts = dict(zip(KINDS,map(int,match.groups() if match else (0,0,0,0))))
    entries = []
    skipped = []
    for line in lines[1:-1]:
        if line.startswith('not carried by the repository, so not compared: '):
            skipped.append(line.split(': ',1)[1][:200])
        elif line.startswith('         ') and entries:
            key = line.strip().split(': ',1)[0]
            entries[-1]['properties'].append(key[:150])
        else:
            parts = line.split(maxsplit=2)
            if len(parts)<2 or parts[0] not in KINDS:
                raise ValueError('OpenSysML 差异条目无法核对。')
            entries.append(dict(kind=parts[0],element=parts[1],label=parts[2][:400] if len(parts)>2 else '',properties=[]))
    actual = Counter(v['kind'] for v in entries)
    refused = 'applying would be refused:' in err
    if (any(actual[k]!=counts[k] for k in KINDS)
            or proc.returncode != int(bool(counts['conflict']))
            or refused != bool(counts['conflict'] or counts['delete'] and not confirmed)):
        raise ValueError('OpenSysML 统计、退出码与拒绝原因不一致，已停止。')
    entries.sort(key=lambda e: (KINDS.index(e['kind']), e['element']), reverse=True)
    # All elements participate in the seal. Retain the full list requiring a decision.
    ids=[e['element'] for e in entries if e['kind']=='delete']
    keys=sorted((e['kind'],e['element']) for e in entries)
    decision_rows=max(100,counts['conflict']+counts['delete'])
    return dict(**counts,refused=refused,scope=lines[0].removeprefix('sync diff against '),
                uncarried=skipped,seal=sha(proc.stdout),deleted=ids,
                keySeal=sha(json.dumps(keys).encode()),entries=entries[:decision_rows],total=len(entries))


def diff(engine, local, target, base=None, *, confirmed=False):
    """One complete, independently exported graph per revision, including multi-file projects."""
    with staged(engine.exe,engine.scratch,{}) as run:
        args = ['-no-record-cache','-sync-diff','repository.ttl','-sync-base','base.ttl']
        if confirmed:
            args.append('-sync-confirm-deletes')
        for name,data in [('local',local),('repository',target),('base',target if base is None else base)]:
            (run.folder/(name+'.ttl')).write_bytes(data)
        return decode_result(run.execute([*args,'local.ttl']),confirmed=confirmed)


def annotate(engine, files, name, project):
    """Only the selected original is annotated; the caller rechecks the full project."""
    docs,_=documents(files)
    if name not in docs or not name.lower().endswith('.sysml'):
        raise ValueError('请选择一个可独立解析的系统模型文件。')
    doc=docs[name]
    index=engine.inspect(files)
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,72}',project):
        raise ValueError('工程标识无效。')
    # Never hardcode a branch in notation: the same version may be forked.
    refs=b''
    if b'IdentityMetadata::ProjectRef' not in doc.utf8:
        roots=[v['key'] for v in index['objects'] if v['file']==name and v['kind']=='package' and not v['owner']]
        if not roots:
            raise ValueError('未找到可绑定的顶层包。')
        refs=('\n'+''.join('metadata : IdentityMetadata::ProjectRef about '+key+
              ' { org = "sysmlv2"; projectId = "'+project+'"; }\n' for key in roots)).encode()
    with staged(engine.exe,engine.scratch,{name:doc}) as run:
        if refs:
            (run.folder/name).write_bytes(doc.utf8+refs)
        (run.folder/'empty.ttl').write_bytes(b'')
        out=run.folder/'identity-output.txt'
        proc=run.execute(['-no-record-cache','-sync-diff','empty.ttl','-sync-mint-ids',
                          '-sync-annotate',out.name,'./'+name])
        if proc.returncode or not out.exists():
            raise ValueError('OpenSysML 无法为此文件补充标识。可能已全部标注或需要其他文件。'+
                             clean_message(proc.stderr.decode('utf8','replace'),run.folder))
        summary=decode_result(proc)
        data=out.read_bytes()
        if not data.startswith(doc.utf8) or summary['refused']:
            raise ValueError('上游未返回保留原文的标识副本。')
        return doc.encode(data),dict(file=name,unnamed=proc.stderr.count(b'has no name to write'),
            annotated=data[len(doc.utf8):].count(b'IdentityMetadata::ElementId'))


def merge_text(engine, before, current, incoming):
    """Git may propose a candidate; it cannot approve an OpenSysML conflict."""
    if any(b'\0' in data for data in (before,current,incoming)):
        return None
    with staged(engine.exe,engine.scratch,{}) as run:
        for path,data in [('base',before),('current',current),('incoming',incoming)]:
            (run.folder/path).write_bytes(data)
        try:
            result=subprocess.run(['git','merge-file','-p','--diff3','current','base','incoming'],
                cwd=run.folder,env=dict(run.env,GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL='NUL'),
                capture_output=True,stdin=subprocess.DEVNULL,timeout=40,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except (OSError,subprocess.TimeoutExpired):
            return None
        return result.stdout if result.returncode==0 and not result.stderr else None


def pin(run,stack,p,b,head):
    if not all(re.fullmatch(r'[a-zA-Z0-9_-]{1,72}',v) for v in (p,b,head)):
        raise ValueError('仓库版本标识无效。')
    run.env.update(FLEXO_LAYER1_URL=stack.url('layer'),FLEXO_SYSMLV2_URL=stack.url('api'),
                   FLEXO_SYSMLV2_ORG='sysmlv2',FLEXO_INTEROP_TOKEN=stack.token(),FLEXO_TIMEOUT='240s')
    state=run.folder/'pinned.json'
    state.write_text(json.dumps(dict(org='sysmlv2',projectId=p,branch=b,lastSeenCommit=head)),encoding='utf8')
    return state


def scope_graph(graph,p,b):
    # ProjectRef provenance on a real element, not a synthetic extra element.
    # The upstream GraphScope rejects mixed scopes. State.Check pins the exact destination.
    if re.search(rb'(?m)^\s+sysx:(projectId|org|branch)\s',graph):
        return graph
    node=re.search(rb'(?m)^((?:elmt:\S+|<[^>\r\n]+>))\s+a sysml:(?:Package|Namespace)\b',graph)
    if not node:
        node=re.search(rb'(?m)^((?:elmt:\S+|<[^>\r\n]+>))\s+a sysml:',graph)
    if not node:
        raise ValueError('没有可绑定本机共享工程的模型元素。')
    return graph+b'\n'+node[1]+f' sysx:projectId "{p}" ; sysx:branch "{b}" ; sysx:org "sysmlv2" .\n'.encode()


def sync_elements(engine,stack,p,b,expected,graph,read_head,*,approved=()):
    """Apply to a dedicated Flexo branch. Never apply to the archival graph."""
    with staged(engine.exe,engine.scratch,{}) as run:
        state=pin(run,stack,p,b,expected)
        (run.folder/'complete.ttl').write_bytes(scope_graph(graph,p,b))
        def call(flag,confirmed=False):
            args=['-no-record-cache','-sync-state',state.name,flag,stack.url('api')]
            if confirmed:
                args.append('-sync-confirm-deletes')
            result=run.execute([*args,'complete.ttl'],timeout=315)
            if result.returncode and flag=='-sync-apply':
                raise ValueError('OpenSysML 原生提交未确认，保留原基准，需回读核对。'+
                                 clean_message(result.stderr.decode('utf8','replace').replace(run.env['FLEXO_INTEROP_TOKEN'],'[private]'),run.folder))
            return result
        preview=decode_result(call('-sync-diff'))
        if preview['conflict']:
            raise ValueError(f"OpenSysML 报告 {preview['conflict']} 项仓库冲突，已停止同步。")
        if set(preview['deleted'])-set(approved):
            raise ValueError('OpenSysML 报告了未经此版本确认的删除对象，已停止。')
        now=read_head()
        if now!=expected and preview['total']:
            raise ValueError('原生分支已更新，拒绝写入。')
        if now==expected:
            call('-sync-apply',bool(preview['delete']))
            updated=json.loads(state.read_text(encoding='utf8'))
            if updated.get('projectId')!=p or updated.get('branch')!=b or updated.get('org')!='sysmlv2':
                raise ValueError('OpenSysML 同步状态超出当前工程或分支。')
            new=updated['lastSeenCommit']
        else:
            # An interrupted previous apply can be recovered only with zero difference.
            new=now
            pin(run,stack,p,b,new)
        if new!=read_head() or decode_result(call('-sync-diff'))['total'] or new!=read_head():
            raise ValueError('OpenSysML 提交后回读仍有差异，暂停后续任务。')
        return dict(branch=b,previous=expected,head=new,recovered=now!=expected,
                    counts={k:preview[k] for k in KINDS},uncarried=preview['uncarried'],
                    preview=preview['seal'],verified=True)


def push_archive(engine,stack,p,b,prior,payload):
    with staged(engine.exe,engine.scratch,{}) as run:
        state=pin(run,stack,p,b,prior)
        (run.folder/'complete.ttl').write_bytes(payload)
        result=run.execute(['-no-record-cache','-sync-state',state.name,'-convert','ttl','-o',
                            f'flexo://{p}/{b}','complete.ttl'],timeout=340)
        # Flexo 0.3 can acknowledge the conditional write without a commit in the response.
        # Replicator always verifies the branch AND immutable commit, including the manifest.
        if result.returncode:
            if b'the response named no commit' in result.stderr:
                return None
            raise ValueError('OpenSysML 归档未确认，需检查分支状态。'+clean_message(
                result.stderr.decode('utf8','replace').replace(run.env['FLEXO_INTEROP_TOKEN'],'[private]'),run.folder))
        return json.loads(state.read_text(encoding='utf8'))['lastSeenCommit']
