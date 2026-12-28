"""Bindings from the real design and the original system model; no unbound example netlists."""
import re
from pathlib import Path
from ..kernel import require,digest
from ..electronics.evidence import Basis,fingerprint
from ..electronics.study import qualify
from .model import Model,read,write
PATHS={
  'Digital':{'STEP':'U1.13 U4.7','DIR':'U1.12 U4.8','nEN':'R3.2 U1.15 U4.1','WAKE':'R4.1 U1.17 U4.5 U4.6'},
  'Analog':{'SOIL_AO':'J8.3 R10.1','SOIL_ADC':'C13.1 R10.2 R11.1 U1.7','GND':'J8.1 R11.2 C13.2','3V3':'J8.2'},
  'Mixed':{'SIG_P':'J7.2 R9.1','SIG_N':'J7.3 R8.1','AINP':'C12.2 R9.2 U2.8','AINN':'C12.1 R8.2 U2.7',
       'HX_SCK':'U1.11 U2.11','HX_DOUT':'U1.8 U2.12','AV3':'FB1.2 J7.1 U2.1 U2.3 U2.15 U2.16',
       'GND':'J7.4 U2.4 U2.5 U2.9 U2.10 U2.14'}
}
VALUES={'U1':'STM32G030F6P6','U4':'Pololu 2133 DRV8825','U2':'HX711','R9':'100R 1%','R8':'100R 1%','C12':'10n C0G',
    'R10':'1k 1%','R11':'1M 1%','C13':'10n X7R'}
def read_parts(s):
    parts={r['ref']:r['actual'] for r in s['tableParts']if r['matches']}
    require(all(parts.get(k)==s['parts'][k]['value']==v for k,v in VALUES.items()),
        'bench.design','unexpected installed device or value')
    def numeric(k):
        value,unit=re.fullmatch(r'(\d+)([RkMn]) .*',parts[k]).groups()
        return int(value)*{'R':1,'k':1000,'M':1000000,'n':1e-9}[unit]
    return {k:numeric(k)for k in VALUES if k.startswith(('R','C'))}

def source(basis,out):
    s=basis.investigate()
    qualify(basis,s)
    values=read_parts(s)
    fw=basis.data['target.c.txt'].decode('utf-8-sig')
    require('delay_us(2500)'in fw and 'delay_us(2)'in fw and 'delay_us(3)'in fw and
       'if(i<24)'in fw and 'for(int i=0;i<25;i++)'in fw and '0x800000u'in fw,'bench.firmware','intent mismatch')
    record,refs=project_design(s,values,out)
    basis.recheck()
    require(record['hashes']==basis.hashes,'bench.files','source drift')
    write(out/'data/circuit/binding.json',record)
    return record,refs

def project_design(s,values,out):
    refs=[]
    links=[dict(name=q['name'],element=q['element'],model=q['file'],line=q['modelLine'],terminals=q['actual'],
                ordered=q['ordered'])for q in s['links']if q['matches']and q['board']]
    key=fingerprint(s['files'])
    listed={}
    for kind,path in PATHS.items():
        model=Model(kind+'Binding',key,'source')
        model.part('revisionInfo',dict(sourceFile=s['design'],archiveDigest=s['summary']['sha256'],modelDigest=s['modelSummary']['hash'],
                    softwareDigest=s['files']['target.c.txt']))
        selected=set()
        view={}
        for idx,(net,terms)in enumerate(path.items()):
            names=terms.split()
            observed=[pin for pin in names if pin in s['networks'][net]]
            require(observed==names and (net in ('3V3','GND','AV3') or set(names)==set(s['networks'][net])),
                    'bench.net',net)
            selected.update(k.split('.')[0]for k in names)
            view[net]=names
            k='wiring'+str(idx+1)
            model.part(k,dict(nativeName=net,expectedPins=len(names),matchedPins=len(observed),
                        **{'terminal'+str(i+1):v for i,v in enumerate(observed)}))
            model.check('match'+str(idx+1),'ExactCount',dict(observed=k+'.matchedPins',expected=k+'.expectedPins'),True,
                        domain='binding',net=net)
        for ref in sorted(selected):
            p=s['parts'][ref]
            fields=dict(designator=ref,nominal=p['value'],documentId=p['pageId'],placementId=p['primitive'],occurrenceId=p['occurrence'])
            if ref in values:fields['componentValue']=(values[ref],'ohm' if ref[0]=='R'else 'F')
            model.part('device'+ref,fields)
        matches=[q for q in links if all('.'.join(x)in {k for t in view.values()for k in t}for x in q['terminals'])]
        for idx,q in enumerate(matches):
            model.part('link'+str(idx+1),dict(relationshipName=q['name'],elementId=q['element'],modelFile=q['model'],sourceLine=q['line']))
        require(matches,'bench.system',kind)
        listed[kind]=dict(nets=view,links=matches,parts={ref:s['parts'][ref]['value']for ref in sorted(selected)})
        refs.append(model.freeze(out,sub='circuit'))
    record=dict(origin=key,model=s['modelSummary'],archive=s['summary']['sha256'],hashes=s['files'],views=listed,values=values)
    return record,refs
