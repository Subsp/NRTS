"""Read the approved archive by pinned content. Do not load its previous placement or routes."""
from pathlib import Path
from hashlib import sha256
from collections import defaultdict
import io,zipfile,json
from .input import validate,check
from .parts import BASE,FP,networks
from .archive import uid

from ..electronics.evidence import CASE
RAIN=CASE/'工程资料/Rainlily R1.2 四工位台架/Rainlily_R1_2.epro2'
def records(data):
    check(sha256(data).hexdigest()==BASE['source'],'basis','该入口只读取已核对版本的本地样本。')
    with zipfile.ZipFile(io.BytesIO(data))as z:
        entries=[n for n in z.namelist()if n.endswith('.epru')]
        stream=z.read(entries[0]).decode('utf8')
    docs=defaultdict(dict)
    for row in stream.splitlines():
        if not row.strip():continue
        s,t=row.removesuffix('|').split('||',1)
        h=json.loads(s);tag=h['type']
        if tag=='DOCHEAD':
            v=json.loads(t);doc=defaultdict(dict);typ=v['docType'];docs[typ][v['uuid']]=doc
        elif tag in ('META','ATTR','PIN','PAD_NET','PAD'):
            doc[tag][h['id']]=json.loads(t)
    return docs
def props(doc):
    by=defaultdict(dict)
    for a in doc['ATTR'].values():by[a['parentId']][a['key']]=a['value']
    return by
def read_original(path=RAIN):
    data=Path(path).read_bytes()
    docs=records(data)
    sheet={}
    for page in docs['SCH_PAGE'].values():
        for key,a in props(page).items():
            if 'Designator' in a:sheet[a['Designator']]=a
    pcb,=docs['PCB'].values()
    groups=props(pcb)
    nets=defaultdict(dict)
    for key,a in pcb['PAD_NET'].items():
        _,parent,num,pad=json.loads(key)
        check(pad=='pad'+num and num not in nets[parent],'basis','原图焊盘标识不一致。')
        nets[parent][num]=a['padNet']
    items=[]
    for owner,attrs in groups.items():
        if 'Designator'not in attrs:continue
        ref=attrs['Designator'];a=sheet[ref]
        check(attrs['Device']==a['Device'],'basis',ref+' 的原始设备标识不一致。')
        m=docs['DEVICE'][a['Device']]['META']['META']['attributes']
        fp=docs['FOOTPRINT'][attrs['Footprint']]['META']['META']['title']
        check(attrs['Footprint']==m['Footprint'] and fp in FP,'basis','原始封装映射冲突。')
        sym=docs['SYMBOL'][m['Symbol']];fields=props(sym)
        labels={v['Pin Number']:v['Pin Name'] for v in fields.values() if 'Pin Number'in v}
        count=len(FP[fp]['pads'])
        check(set(labels)==set(nets[owner])==set(map(str,range(1,count+1))),'basis',ref+' 原始脚号不全。')
        labels=[labels[str(i)]for i in range(1,count+1)]
        pins=[nets[owner][str(i)] for i in range(1,count+1)]
        style=dict(R='resistor',C='capacitor',D='diode',Q='mos',J='connector').get(ref[0],'box')
        if count>5 and ref.startswith('J'):style='box'
        edge={'J1':'left','J2':'top','J3':'top','J4':'top','J5':'right','J6':'right','J7':'bottom','J8':'bottom','J9':'left'}.get(ref,'free')
        title={'U1':'主控','U2':'桥式采集','U3':'降压模块','U4':'步进驱动','U5':'串口转换','U6':'电平转换',
               'J1':'供电入口','J2':'调试接口','J3':'主机接口','J4':'原点传感器','J5':'步进电机','J6':'泵接口','J7':'称重桥','J8':'土壤探头','J9':'电脑接口',
               'F1':'保险丝','FB1':'磁珠','Q1':'泵开关','JP1':'主机选择','JP2':'启动选择'}.get(ref,ref+' · '+a['Value'])
        items.append(dict(ref=ref,kind='ORIG_'+ref,name=title,value=a['Value'],edge=edge,pins=pins,
             occurrence=a['Unique ID'],source=dict(footprint=fp,labels=labels,symbol=style)))
    check(len(items)==len(sheet)==58 and sum(map(len,networks(items).values()))==193,'basis','原板覆盖不足。')
    return validate(dict(title='四工位台架 · 双层重排',purpose='保留原器件与逐脚网络，独立测试空板重新放置和双层可布通性。',
         width=84,height=60,trace=.18,gap=.17,identity=uid(BASE['source']),origin=BASE['source'],
         keepouts=[dict(x=x,y=y,width=4.4,height=4.4)for x in (1.3,78.3) for y in (1.3,54.3)],
         notes=['仅测试拓扑重建和几何可布通性。原四层板的叠层、铺铜、电流、差分信号与机械约束没有转移到试验板。',
                '四角留矩形禁区，未制定位孔。接口靠边为软偏好，未认证插拔朝向。'],
         parts=items),original=True)
