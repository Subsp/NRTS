"""Read-time explanation of proof scope. A previous review never becomes a new attestation."""
from __future__ import annotations
import json
from .vault import revision,one,rows,demand

def field_evidence(vault,db,pid,rid):
    """Walk only first parents. A merged review is the checkpoint on that path."""
    active=revision(db,pid,rid)
    index=vault.index(active)
    items={}
    for x in index['parameters']:
        items[x['key']]=dict(key=x['key'],file=x['file'],line=x['line'],value=x['value'],unit=x['unit'],
            ambiguous=x.get('ambiguous',False),state='origin',versions=[],basis=None,alerts=[],changes=0)
    active_rules=active['summary']['rules']
    for item in items.values():
        item['rules']=[r for r in active_rules if item['key'] in (r['key'],r.get('other',''))]
    cursor=rid
    seen=set()
    while cursor:
        demand(cursor not in seen,'版本链不完整，请核对工程历史。')
        seen.add(cursor)
        current=one(db,'SELECT prev,number,action,actor,stamp,delta,meta,comment FROM revisions WHERE project=? AND id=?',pid,cursor)
        demand(current,'版本链中缺少一个父版本。')
        diff,meta=json.loads(current['delta']),json.loads(current['meta'])
        changes={x['key']:x for x in diff.get('parameters',[])}
        evidence={x['subject']:x for x in rows(db,'SELECT subject,source,author,stamp,note FROM evidence WHERE project=? AND rev=?',pid,cursor)}
        implications={x['key'] for x in meta.get('impact',{}).get('items',[]) if x['status']=='candidate'}
        unstable=(current['action'] in ('source','attach') or meta.get('impact',{}).get('limited') or
                  any(diff.get(k) for k in ('added','removed','connectionsAdded','connectionsRemoved')) or
                  any(x.get('role')!='model' for x in diff.get('files',[])) or
                  any(x.get('role')=='model' for x in diff.get('files',[])) and not changes)
        for key,item in items.items():
            proof=evidence.get(key)
            direct=changes.get(key)
            if direct:
                item['changes']+=1
                if len(item['versions'])<80:
                    item['versions'].append(dict(rev=cursor,before=direct.get('before'),after=direct.get('after'),
                        author=current['actor'],comment=current['comment'],action=current['action'],
                        review=meta.get('review',''),approved=bool(proof)))
            if item['basis']:continue
            if proof:
                item['basis']=dict(proof,rev=cursor,review=meta.get('review',''),seal=meta.get('seal',''))
                if not item['alerts']:item['state']='reviewed' if cursor==rid else 'historical'
                continue
            reasons=[]
            if direct:reasons.append('本字段已换版')
            linked=[r['label'] for r in item['rules'] if any(t in changes and t!=key for t in (r['key'],r.get('other','')))]
            if linked:reasons.append('相关判据输入变化 · '+'、'.join(linked))
            if key in implications:reasons.append('模型关系命中复核范围')
            if unstable:reasons.append('涉及原文、结构、原件或不完整的影响范围')
            if reasons:
                if len(item['alerts'])<12:item['alerts'].append(dict(rev=cursor,reason='。'.join(reasons)))
                item['state']='stale'
        cursor=current['prev']
    for x in items.values():
        if x['ambiguous']:x['state']='ambiguous'
    return dict(items=list(items.values()),ancestors=len(seen),initial=active['prev']=='',revision=rid,
                modelDigest=active['summary']['modelDigest'])

