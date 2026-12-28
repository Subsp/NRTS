"""Deterministic project-specific checks shared by preview, replay and review."""
from __future__ import annotations
import json,sqlite3
from .vault import digest,manifest,fingerprint,demand

def _block(summary,label):
    if label not in summary['blocks']:summary['blocks'].append(label)
    summary['checkable']=False

def _bound(files,desk,pid):
    """The version must match the exact candidate confirmed by this local laboratory."""
    from .bench import _card,MARK,CONFIG
    key=json.loads(files[MARK])
    demand(desk and key['project']==pid,'外部回执需本库重新核对。')
    with desk.v.db() as db:
        first=_card(db,pid,key['job']);second=_card(db,pid,key['verification'])
    rep=first['report'];pro=second['report'];op=key['operation'];m=rep['management']
    demand(first['state']=='candidate' and second['state']=='verified' and second['parent']==key['job'] and
           first['operation']==second['operation']==op and first['branch']==second['branch']==key['branch'] and
           first['rev']==second['rev']==key['rev'] and first['source']==key['source'] and
           fingerprint(rep)==first['seal']==key['jobDigest'] and fingerprint(pro)==second['seal']==key['checkDigest'] and
           key['submission']==m['submission']==pro['management']['submission'] and
           fingerprint(manifest({k:v for k,v in files.items() if k!=MARK}))==key['manifest'],'试验关联已失效。')
    dest='Board.epro2' if op=='adc.verify' else CONFIG[op][1]
    demand(digest(files[dest])==m['candidate']==key['candidate'],'电路摘要不符。')
    for prefix,data in [('Run',rep),('Verify',pro)]:
        demand(json.loads(files['Electrical/'+prefix+'.json'])==data,'复验附件不一致。')
    demand(digest(files['Electrical/Review.zip'])==rep['hashes'][rep['artifacts']['review']] and
           digest(files['Electrical/Verification.json'])==pro['hashes'][pro['artifacts']['verification']],'交接包不同。')
    if op=='adc.verify':
        demand(digest(files['Circuit.sysml'])==m['snapshot'],'模型已改，需复检。')
        for n in ('Board.svg','Schematic.svg','handoff.json','simulation.json','checks.json','proposal.json'):
            demand(digest(files[n])==rep['hashes']['project/'+n],'设计附件已换版。')
    else:
        from .workflows import read_case
        original=read_case('rain')
        demand(all(k==dest or files[k]==v for k,v in original.items()),'台架旁证发生变化。')
    demand(set(files)==set(original if op!='adc.verify' else ['Board.epro2','Circuit.sysml','Board.svg','Schematic.svg','handoff.json','simulation.json','checks.json','proposal.json'])|
           {MARK,'Electrical/Verification.json','Electrical/Run.json','Electrical/Verify.json','Electrical/Review.zip'},'交接后工程文件变化。')
    return rep

def extend_assessment(summary,files,index,*,desk=None,pid=None,previous=None,previous_raw=None):
    from .bench import MARK
    from .registers import INDEX,consistency
    if INDEX in files or INDEX in (previous or {}).get('files',{}):
        try:
            rc=summary['register']=consistency(files,previous,previous_raw)
            from .model import policies, evaluate
            fresh=rc.pop('derivedRules',[])
            if fresh:
                known={(r['key'],r['op'],r.get('other',''),r.get('shift',''),r['label']) for r in summary['rules'] if not r.get('terms')}
                for item in evaluate(policies(fresh,index),index):
                    if (item['key'],item['op'],item['other'],'',item['label']) in known:continue
                    item['fromRegister']=True
                    summary['rules'].append(item)
                    if item['status']!='holds':_block(summary,item['label'])
            if rc['state']!='verified':
                _block(summary,'登记表、模型与来源行不同，请从工程表格重新生成并复核。')
            if set(rc.get('failedLabels',[]))-set(summary['blocks']):
                _block(summary,'工程登记表有未满足的直接接口判据。')
        except (OSError,ValueError,KeyError,TypeError):
            summary['register']=dict(state='stale')
            _block(summary,'工程登记表缺失或无法重建。请核对整套资料。')
    if MARK in files:
        try:
            rep=_bound(files,desk,pid)
            ck=rep['checks'];m=rep['management'];adc=rep['operation']=='adc.verify'
            summary['lab']=dict(state='verified',operation=rep['operation'],parameters={k:v for k,v in rep['parameters'].items() if k!='expectedSource'},
              links=m.get('links'),checks=m.get('checks'),diagnostics=ck.get('diagnosticFailed'),warnings=ck.get('schematicWarnings'),
              comparisonRows=ck.get('comparisonRows'),submission=m['submission'],candidate=m['candidate'],decision='pending-human-review',
              message='仅核对工程副本。候选仍需人员评审，不用于实物签核或自动发布。')
            if ck.get('unconnected')!=0 or ck.get('pinDelta')!=0 or (adc and ck.get('blockingFailed')!=0):
                _block(summary,'电路阻断检查未全部通过')
            if not adc:_block(summary,'台架候选保留原理图警告和跨图差异，版图模型未随布线更新，须专项复核')
        except (OSError,KeyError,ValueError,TypeError,AttributeError,sqlite3.Error):
            summary['lab']=dict(state='stale',message='旧回执与本版原件或本机记录不符，不能用于本版。')
            _block(summary,'电路回执已失效或来自其他工程库，需重新试验')
    elif {'Board.epro2','Circuit.sysml','handoff.json'}<=files.keys():
        try:
            h=json.loads(files['handoff.json'])
            demand(h['candidate']==digest(files['Board.epro2']) and h['snapshot']==digest(files['Circuit.sysml']),'过期')
        except (KeyError,TypeError,ValueError):
            _block(summary,'原理图模型、板级原件与交接记录不同，需联动复检')
    if previous and MARK not in files:
        old=previous.get('files',{})
        if 'Rainlily_R1_2.epro2' in old or {'Board.epro2','Circuit.sysml','handoff.json'}<=old.keys():
            from .workflows import read_case
            sample='rain' if 'Rainlily_R1_2.epro2' in old else 'circuit'
            try:
                baseline=read_case(sample)
                valid=all(files.get(k)==v for k,v in baseline.items())
            except (ValueError,OSError):valid=False
            if not valid:_block(summary,'电路输入已换版，原始复验范围已失效')
    return summary

