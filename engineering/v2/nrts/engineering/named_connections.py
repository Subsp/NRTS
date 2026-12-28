"""Replay complete named binary connection statements across a divergent model.

OpenSysML supplies the identities and both end paths. The text matcher is only
an edit locator for a narrow, reversible source representation. It is never
used to infer an edge. Other changes remain in the ordinary three-way path.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from dataclasses import dataclass
import re
from .vault import demand

_WORD=r'[^\W\d]\w*'
_PATH=rf'{_WORD}(?:\.{_WORD})*'
_STATEMENT=re.compile(rf'[ \t]*connection[ \t]+({_WORD})[ \t]+connect[ \t]+({_PATH})[ \t]+to[ \t]+({_PATH})[ \t]*;[ \t]*(?:\r?\n)?')


@dataclass(frozen=True)
class _Wire:
    key: str
    owner: str
    line: int
    content: bytes
    ends: tuple[tuple[str,...],tuple[str,...]]


def _paths(item):
    return (tuple(item.get('sourcePath') or ()),tuple(item.get('targetPath') or ()))


def _known(index):
    return {x['key']:x for x in index['objects'] if not x.get('ambiguous')}


def _located(data, index, name):
    """Accept a whole line only if both textual paths match both indexed paths."""
    lines=data.splitlines(keepends=True)
    seen=Counter(x['key'] for x in index['links'])
    rows={}
    for item in index['links']:
        key=item['key']
        if (item['file']!=name or item.get('metaclass')!='ConnectionUsage'
                or item.get('ambiguous') or seen[key]!=1):
            continue
        n=item['line']-1
        if not 0<=n<len(lines):continue
        m=_STATEMENT.fullmatch(lines[n].decode('utf8'))
        owner=item.get('owner')
        if not m or not owner or key!=owner+'::'+m[1]:continue
        paths=_paths(item)
        def resolved(text):
            names=text.split('.')
            return tuple(owner+'::'+'::'.join(names[:j]) for j in range(1,len(names)+1))
        if paths!=(resolved(m[2]),resolved(m[3])):continue
        rows[key]=_Wire(key,owner,n,lines[n],paths)
    return rows


def _endpoints(wire):
    return wire.ends if wire else None


def _render(wire):
    if not wire:return '不存在'
    return ' ↔ '.join(side[-1] for side in wire.ends)


def _rewrite(data,current,source,apply):
    """Use intact source lines. Add only next to a surviving sibling in the same scope."""
    lines=data.splitlines(keepends=True)
    replace={}
    insert=defaultdict(list)
    additions=defaultdict(list)
    for key in sorted(apply):
        before=current.get(key)
        after=source.get(key)
        if before:
            if _endpoints(before)!=_endpoints(after):
                replace[before.line]=after.content if after else b''
        elif after:
            additions[after.owner].append(after)
    if additions:
        siblings=defaultdict(list)
        for key,row in source.items():
            if row.owner in additions and key in current:siblings[row.owner].append(row)
        for owner,extra in additions.items():
            anchors=sorted(siblings[owner],key=lambda x:x.line)
            if not anchors:return None
            i=0
            for row in sorted(extra,key=lambda x:x.line):
                while i<len(anchors) and anchors[i].line<row.line:i+=1
                pos=(current[anchors[i-1].key].line+1 if i else current[anchors[0].key].line)
                insert[pos].append(row.content)
    out=[]
    for i,line in enumerate(lines):
        out.extend(insert.get(i,()))
        out.append(replace.get(i,line))
    out.extend(insert.get(len(lines),()))
    return b''.join(out)


def _operations(changed,base,source):
    """Endpoint transfers are atomic, including swaps and longer permutations."""
    donors=defaultdict(list)
    recipients=defaultdict(list)
    for key in sorted(changed):
        left=set(_endpoints(base.get(key)) or ())
        right=set(_endpoints(source.get(key)) or ())
        for end in left-right:donors[end].append(key)
        for end in right-left:recipients[end].append(key)
    related=defaultdict(set)
    for end in donors.keys()&recipients.keys():
        members=donors[end]+recipients[end]
        for other in members[1:]:
            related[members[0]].add(other)
            related[other].add(members[0])
    seen=set()
    for first in sorted(changed):
        if first in seen:continue
        pending=[first];members=[]
        while pending:
            key=pending.pop()
            if key in seen:continue
            seen.add(key);members.append(key)
            pending.extend(related[key])
        yield sorted(members)


def _types(index):
    result=defaultdict(set)
    for d in index.get('dependencies',[]):
        if d['basis']=='typing':result[d['target']].add(d['source'])
    return result


def _blocking(key,new,now,objects,source_objects,current_types,source_types):
    if key in objects and not now:
        return '目标中已有同名声明，无法唯一定位整条连接。'
    if not new:return ''
    required=[new.owner]+[k for side in new.ends for k in side]
    for entity in required:
        if entity not in objects or entity not in source_objects:
            return '目标已删除或无法定位 '+entity+'，不能只保留另一端。'
        a,b=objects[entity],source_objects[entity]
        if (a['metaclass']!=b['metaclass'] or a['file']!=b['file']
                or current_types[entity]!=source_types[entity]):
            return entity+' 在目标中已移动或改型，需先核对两端。'
    return ''


def proof(name,base,incoming,bi,ii):
    """Prove the complete remaining delta after any verified literal edits."""
    before=_located(base,bi,name)
    after=_located(incoming,ii,name)
    changed={k for k in before.keys()|after.keys()
             if _endpoints(before.get(k))!=_endpoints(after.get(k))}
    if not changed or _rewrite(base,before,after,changed)!=incoming:return None
    old_keys=_known(bi)
    if any(k in old_keys and k not in before for k in changed):return None
    return before,after,changed


def compose(name,current,ci,ii,changes,choices):
    """Merge complete statements only for a previously proven source delta."""
    before,after,changed=changes
    target=_located(current,ci,name)
    known=_known(ci);source=_known(ii)
    current_types,source_types=_types(ci),_types(ii)
    # Shared endpoints can be intentional. An *independent new* use of a
    # previously unused end in both proposals deserves an explicit decision.
    claims=defaultdict(set)
    for key,row in target.items():
        for end in set(row.ends)-set(_endpoints(before.get(key)) or ()):
            claims[end].add(key)
    conflicts=[];resolved=[];apply=set();skipped=set()
    for group in _operations(changed,before,after):
        issues={}
        blocked=False
        for key in group:
            old,new,now=before.get(key),after.get(key),target.get(key)
            problem=_blocking(key,new,now,known,source,current_types,source_types)
            if problem:
                issues[key]=problem
                blocked=True
            elif _endpoints(now) not in (_endpoints(old),_endpoints(new)):
                issues[key]='目标和来源分别修改了这条连接，需选定一套完整接线。'
            elif new and _endpoints(now)!=_endpoints(new):
                for end in new.ends:
                    if end in (_endpoints(old) or ()):continue
                    overlap=claims[end]-set(group)
                    if overlap:
                        issues[key]='两个方案分别新增了对 '+end[-1]+' 的连接。请核对与 '+sorted(overlap)[0]+' 共用端点的设计意图。'
                        break
        votes=set()
        for key,reason in sorted(issues.items()):
            entry=dict(kind='connection',key='wire:'+key,connection=key,file=name,group=group,
                       before=_render(before.get(key)),current=_render(target.get(key)),
                       incoming=_render(after.get(key)),reason=reason,blockedIncoming=blocked)
            if entry['key'] not in choices:
                conflicts.append(entry)
                continue
            vote=choices[entry['key']]
            demand(not (vote=='incoming' and blocked),'来源缺少可核对的端点或同名连接不唯一，请保留目标或重建整组接线。')
            votes.add(vote)
            resolved.append(dict(entry,choice=vote))
        demand(len(votes)<=1,'一次端点交换不能拆开选择，请为整组连接选择同一方案。')
        if 'current' in votes:skipped.update(group)
        else:apply.update(group)
    if conflicts:return dict(conflicts=conflicts,resolved=resolved)
    result=_rewrite(current,target,after,apply)
    demand(result is not None,'目标中没有可以对照的同级连接，请在目标中重新建立完整连接。')
    touched={k for k in apply if _endpoints(target.get(k))!=_endpoints(after.get(k))}
    expected={k:_endpoints(after.get(k) if k in apply else target.get(k))
              for k in changed|target.keys()}
    return dict(files=result,conflicts=[],resolved=resolved,expected=expected,
                summary=dict(file=name,applied=sorted(touched),skipped=sorted(skipped)))


def verify(index,name,expected):
    """Check both endpoints in the recompiled candidate, including unaffected lines."""
    resolved=defaultdict(list)
    for row in index['links']:
        if row['file']==name:resolved[row['key']].append(_paths(row))
    declared={x['key'] for x in index['objects'] if x['file']==name}
    for key,ends in expected.items():
        if ends is None:
            demand(key not in declared,'候选重新解析后仍然包含应删除的连接 '+key+'。')
        else:
            demand(resolved[key]==[ends],'候选连接未能唯一回读两端，已停止合成。请检查 '+key+'。')
