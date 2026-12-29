"""Bind actual geometry, electrical measurements and native editor reports to SysML usages."""
from __future__ import annotations
from pathlib import Path
import json,hashlib
from .input import check
from nrts.unified_drc.model import Model, evaluate, MEASURES
from .knowledge import UNITS

# The preview runs in a separate interpreter. Extend the host's unit vocabulary
# from the model interpreter, without modifying the installed host on disk.
MEASURES.update({unit: name for name, unit in UNITS.items()})
from nrts.electronics.runtime import Runtime
from nrts.kernel import digest

from .knowledge import K,Formula
from .parts import networks
from .input import electrical
from decimal import Decimal
POL=K.EvidencePolicy
REVIEW=POL.checkPolicy
MECH=K.PhysicalPolicy.mechanical
CONVERSIONS={m.reportedSymbol:m for m in POL.rows('measure')}
def library():
    return K.files['UnifiedRules.sysml']
def wiring_evidence(d,src,rt):
    """Independently bind graph observations to actual SysML definition inputs."""
    rows=[];summary=[];files={}
    if not d.get('origin'):electrical(d,networks(d['parts']),rows)
    for start in range(0,len(rows),280):
        chunk=rows[start:start+280];name='Contacts'+str(start//280+1)
        plan=Model(name,digest(src.encode()),'contacts')
        required={}
        for i,row in enumerate(chunk,1):
            key='observations'+str(i);rule=row['rule']
            plan.part(key,dict(**row['inputs'],checkedObject=row['subject']))
            plan.check('witness'+str(i),rule,{k:key+'.'+k for k in row['inputs']},row['holds'],**row)
            required[rule]=K.WiringChecks.get(rule) or K.CircuitPolicy[rule]
        # Reuse the model expressions verbatim, as a standalone view of only active predicates.
        text=plan.emit();contract=bound_package(required)
        result=evaluate(rt,name,text,plan.expected,contract)
        check(result['agreed']==result['passed']==len(chunk),'electrical','接点约束在内核间存在差异。')
        files['checks/'+name+'/'+name+'.sysml']=text
        files['checks/'+name+'/UnifiedRules.sysml']=contract
        for row,q in zip(chunk,result['verdicts'],strict=True):
            row.update(verification=q['key'],toolkit=q['toolkit'],receiver=q['receiver'],evidenceModel=name)
        summary.append(dict(file=name,total=len(chunk),digest=digest(text.encode()),library=digest(contract.encode())))
    return rows,summary,files


def bound_package(definitions):
    lines=['package UnifiedRules {','    private import ScalarValues::*;']
    if any(t in UNITS for f in definitions.values() for t in f.params.values()):
        lines.append('    private import ISQ::*;')
    for title,p in definitions.items():
        lines.append('    constraint def '+title+' {')
        lines.extend('        in '+k+' : '+ty+';' for k,ty in p.params.items())
        lines+=['        '+p.expr,'    }']
    return '\n'.join(lines+['}',''])

def decision_model(name,formula,inputs,src,rt):
    """Rebuild a single bound usage, with native decisions checked independently."""
    expected=formula(**inputs)
    plan=Model(name,digest(src.encode()),'decision')
    plan.part('observation',dict(**inputs,modelRevision=K.id))
    plan.check('permission',formula.name,{k:'observation.'+k for k in formula.params},expected)
    text=plan.emit();law=bound_package({formula.name:formula})
    result=evaluate(rt,name,text,plan.expected,law)
    row,=result['verdicts']
    check(row['agreed'] and row['ok']==expected,'decision','布板或交付许可的内核判断不一致。')
    files={'checks/'+name+'/'+name+'.sysml':text,'checks/'+name+'/UnifiedRules.sysml':law}
    proof=dict(file=name,source=formula.loc,rule=formula.name,toolkit=row['toolkit'],receiver=row['receiver'],
               holds=expected,digest=digest(text.encode()),library=digest(law.encode()))
    return proof,files

def preflight(d,sim,src,rt,*,artifacts=None):
    """Routing is allowed only after dual evaluation of the exact electrical observations and permission."""
    if sim['checks'] or sim['goals']:
        result,text,law=rulebook(d,None,None,sim,None,src,rt)
        facts=dict(failedChecks=result['blockingFailed'],agreement=result['checked']==result['agreed'])
    else:
        result=None;text=None;facts=dict(failedChecks=0,agreement=True)
    facts.update(notEvaluated=sim['goals']-sim['evaluatedGoals'],hasMeasurements=bool(sim['checks']),
        topologyStudy=bool(d.get('origin')),allowTopology=REVIEW.allowTopologyStudy,agreementRequired=REVIEW.requireAgreement,
        completeRequired=REVIEW.requireAllTargets,allowEmpty=REVIEW.allowUnmeasuredBoard)
    proof,files=decision_model('RouteDecision',POL.PreflightAllowed,facts,src,rt)
    if artifacts is not None:artifacts.update(files)
    gate=dict(knowledgeId=K.id,rule=POL.PreflightAllowed.name,inputs=facts,routingAllowed=proof['holds'],decision=proof,
        electricalStatements=len(result['verdicts'])if result else 0,evidenceHash=digest(text.encode())if text else None)
    return gate,result,text

def candidate_decision(gate,rules,b,geometry,native,src,rt,*,artifacts=None):
    inputs=dict(preflightAccepted=gate['routingAllowed'],blockingCount=rules['blockingFailed'],hasBoard=b is not None,
                geometryOk=bool(geometry and geometry['ok']),nativeAccepted=bool(native and native['passed']))
    proof,files=decision_model('ReviewDecision',POL.CandidateAllowed,inputs,src,rt)
    if artifacts is not None:artifacts.update(files)
    return dict(knowledgeId=K.id,inputs=inputs,decision=proof,eligible=proof['holds'])

def rulebook(d,b,geometry,simulation,native,src,rt=None):
    """Gather observations only. SysML selects the recorded facts, limits, laws and blocking levels."""
    rt=rt or Runtime()
    plan=Model('CircuitEvidence',digest(src.encode()),'circuit-design')
    program=K.ReviewPlan
    observations={'model.parts':len(d['parts']),'model.wired':sum(bool(n)for p in d['parts']for n in p['pins']),
                  'model.contacts':sum(len(p['pins'])for p in d['parts']),
                  'test.measured':len(simulation['checks'])if simulation else 0,
                  'policy.requiredMeasurements':program.evidence.requiredMeasurements}
    def no(label,name,value,kind,gate,law='NoFinding',origin=None):
        value=int(value)
        plan.part(name+'Readout',{'findingCount':value})
        ok=K.UnifiedRules[law](reported=value)
        plan.check(name,law,{'reported':name+'Readout.findingCount'},ok,
          label=label,stage=kind,measured=value,unit='条',limit=K.UnifiedRules[law].expr.replace('reported ','').replace('==','='),
          blocking=gate,binding=origin)
    def apply(group):
        for row in program.rows('rule'):
            if row.recordGroup!=group:continue
            key=row.usageName;label=row.labelText;stage=row.stageName;kind=row.lawName
            law=K.UnifiedRules[kind]
            if kind=='Clearance':
                item=geometry['minimum'][row.observationKey]
                if item is None:continue
                v=item['mm'];mn=observations[row.boundKey]
                block=row.observationKey+'Value'
                plan.part(block,{'actualLength':(v,'mm'),'requiredLength':(mn,'mm')})
                plan.check(key,kind,dict(observed=block+'.actualLength',minimum=block+'.requiredLength'),
                    law(observed=v,minimum=mn),label=label,stage=stage,measured=v,unit='mm',limit='≥ '+str(mn),
                    blocking=row.blocks,binding=row.path,detail=' / '.join(filter(None,[item['a'],item['b']])))
                continue
            if group=='comparator'and row.observationKey not in observations:continue
            v=observations[row.observationKey]
            if kind=='NoFinding':
                gate=REVIEW.nativeComparatorBlocks if group=='comparator'else row.blocks
                no(label,key,v,stage,gate,kind,row.path);continue
            term,rel={'ExactCount':('expected','= '),'MinimumCount':('minimum','≥ '),'MaximumCount':('maximum','≤ ')}[kind]
            want=observations[row.boundKey];block=key+'Readout'
            plan.part(block,{'actualCount':int(v),'requiredCount':int(want)})
            plan.check(key,kind,{'observed':block+'.actualCount',term:block+'.requiredCount'},
                law(**{'observed':v,term:want}),label=label,stage=stage,measured=v,unit='项',limit=rel+str(want),
                blocking=row.blocks,binding=row.path)
    if geometry:
        observations.update({'geometry.'+k:geometry[k]for k in ('errors','components','connected','totalNets','ends')})
        observations.update({'router.remaining':len(b['routing']['failed']),'mechanical.copperToEdge':MECH.copperToEdge,
            'mechanical.viaToPad':MECH.viaToPad,'design.gap':d['gap'],'design.minTrace':min([d['trace']]+[q['mm'] for q in d['widths']])})
        from .stackup import summary as stack_info
        stack=stack_info(d)
        observations.update({'stack.count':stack['count'],'stack.dielectrics':stack['count']-1,'stack.planes':stack['planes'],
          'model.mounts':len(d.get('mounts',[])),'geometry.barrels':sum(len(v)>=2 for v in geometry['viaContacts'].values()),
          'geometry.vias':geometry['vias'],'geometry.tracks':geometry['tracks'],'geometry.layerCount':len(geometry['layers']),
          'geometry.trespass':geometry['counts'].get('planeTrespass',0),'geometry.vertical':geometry['counts'].get('verticalPath',0)})
        apply('board')
        matrix=geometry['matrixEscape']
        if matrix['expected']:
            observations.update({'matrix.expected':matrix['expected'],'geometry.escapes':matrix['verified']})
            apply('array')
        power=geometry['localPower']
        if power['expected']:
            observations.update({'power.expected':power['expected'],'geometry.localPower':power['verified']})
            apply('localPower')
    if simulation:
        for i,q in enumerate(simulation['checks'],1):
            key='reading'+str(i)
            unit=q['unit'];values=[q['measured'],q['low'],q['high']]
            binding=CONVERSIONS.get(unit,POL.scalarBinding)
            kind,ty,factor=binding.lawName,binding.canonicalUnit,binding.multiplier
            fields=['measured','lowerBound','upperBound']
            props={n:(Decimal(str(y))*Decimal(str(factor)),ty)for n,y in zip(fields,values)}
            ok=K.UnifiedRules[kind](**{k:float(z[0])for k,z in props.items()})
            check(ok==q['ok'],'calculation','数值试验与模型单位换算后的判定不一致。')
            props.update(testName=q['label'],reportedUnit=unit,originatingModel=q.get('profile',''))
            plan.part(key,props)
            plan.check('observed'+str(i),kind,{s:key+'.'+s for s in fields},ok,label=q['label'],stage='electrical',
                measured=q['measured'],unit=unit,limit=str(q['low'])+' ～ '+str(q['high']),blocking=True,binding=binding.path,
                detail=q.get('detail',''))
        if simulation['goals']:
            observations.update({'test.evaluatedGoals':simulation['evaluatedGoals'],'test.goals':simulation['goals']})
            apply('targets')
    if native:
        for r in POL.rows('nativeRule'):
            k=r.summaryKey
            no(r.labelText,'native'+k.title(),native['summary'][k],'native',r.blocks,origin=r.path)
        observations.update({'editor.pins':native['pins'],'editor.schematicAssignments':native['grouped']['sch']['assignments'],
                             'editor.boardAssignments':native['grouped']['pcb']['assignments']})
        if native['comparisonRows']is not None:observations['editor.comparisonRows']=native['comparisonRows']
        else:observations['editor.comparisonMissing']=1
        imported=native['importAudit'];image=native['artwork'];table=imported['stack'];planes=imported['geometry']['planes']
        records=imported['records']
        observations.update({'editor.recordDelta':records['differences'],'editor.records':records['observed'],
          'model.records':records['expected'],'editor.enabled':len(table['enabled']),'editor.substrate':table['dielectricRecords'],
          'editor.mounts':imported['mounts'],'editor.stackErrors':len(table['errors']),
          'editor.rebuilt':b.get('planeBuild',{}).get('rebuilt',0),'editor.planeCount':planes['count'],
          'editor.planeIssues':len(planes['issues']),'image.layers':image['layerCount'],'image.tracks':image['segments'],
          'image.planes':len(image['referencePlanes']),'image.vias':image['drills']['vias'],'image.unplated':image['drills']['unplated'],
          'image.unique':image['probe']['uniquePins'],'image.issues':image['differences'],
          'editor.reportedGroups':len(native['nativeBoard'].get('groups',[])),
          'policy.requiredGroups':len(K.PlaneProcess.editorProfile.rows('category'))})
        apply('readback')
        if 'matrix.expected'in observations:
            observations['editor.escapes']=imported['geometry']['matrixEscape']['verified']
            apply('arrayReadback')
        if 'power.expected'in observations:
            observations['editor.localPower']=imported['geometry']['localPower']['verified']
            apply('localReadback')
        apply('comparator')
    if not plan.expected:apply('fallback')
    check(plan.expected,'rules','缺少可执行的判定。')
    law=library();body=plan.emit()
    result=evaluate(rt,plan.name,body,plan.expected,law)
    for row in result['verdicts']:row.update(plan.expected[row['key']])
    result['blockingFailed']=sum(1 for row in result['verdicts'] if row['blocking'] and not row['ok'])
    result['diagnosticFailed']=sum(1 for row in result['verdicts'] if not row['blocking'] and not row['ok'])
    result.update(knowledgeId=K.id,library=digest(law.encode()),design=plan.source,evidence=digest(body.encode()))
    return result,body,law
