"""Generate a new JLCEDA Pro archive from model data, with no source editor session.
Native coordinates use mil on the board, raw drawing units on the schematic.
"""
from __future__ import annotations
import hashlib
import json
import io
import zipfile
import re
from .parts import BASE, FP, spec, networks, geometry, bounds
from .sheet_layout import plan

def enc(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def mil(mm):return round(mm/.0254,6)
def uid(text):return hashlib.sha256(('nrts:circuit:04:'+text).encode()).hexdigest()[:32]

class Archive:
    def __init__(self,design,board,sch=None):
        self.doc=[];self.ticket=0;self.counter=0
        self.data=design;self.sch=sch or plan(design);self.board=board
        self.key=design.get('identity',uid(design['title']))
        self.bid=uid(self.key+'/board');self.sid=uid(self.key+'/sch')
        self.title=design['title'];self.occ={}
        self.nodes={v['ref']:v for v in self.sch['nodes']}
        self.ids={};self.fpids={}
    def add(self,t,body,key=None):
        self.ticket+=1
        h={'type':t,'ticket':self.ticket}
        if t!='DOCHEAD':
            self.counter+=1
            h['id']=key or f'{self.counter:016x}'
        self.doc.append(enc(h)+'||'+enc(body)+'|')
        return h.get('id')
    def start(self,typ,key,meta):
        self.counter=1
        self.add('DOCHEAD',dict(docType=typ,client='4e52545330343030',uuid=key,
            updateTime=1795737600000,version='1795737600000',editVersion='3.2.149.88089769',
            user=dict(uuid=key,nickname='',username='',avatar='')))
        self.add('META',meta,'META')
    def canvas(self,mode):
        for k in (['CANVAS','LAYER','ACTIVE_LAYER'] if mode=='fp' else
                  ['CANVAS','LAYER','LAYER_PHYS','ACTIVE_LAYER','SILK_OPTS']):
            for name,v in BASE[k]:
                self.add(k,v,name)
    def sattr(self,owner,k,v,x=None,y=None,align='LEFT_BOTTOM',part=None,size=5,**kwargs):
        a=dict(groupId='',locked=False,zIndex=self.counter+1,parentId=owner,key=k,value=str(v),
               keyVisible=False,valueVisible=x is not None,x=x,y=y,rotation=0,color=None,fillColor=None,
               fontFamily=None,fontSize=size,strikeout=None,underline=None,italic=None,fontWeight=None,
               align=align,version='2.0')
        if part:a['partId']=part
        a.update(kwargs)
        return self.add('ATTR',a)
    def battr(self,owner,k,v,x=None,y=None,**kwargs):
        a=dict(partitionId='',parentId=owner,layerId=3,x=None if x is None else mil(x),
               y=None if y is None else mil(y),key=k,value=str(v),keyVisible=False,
               valueVisible=x is not None,fontFamily='default',fontSize=mil(.78),strokeWidth=mil(.135),
               bold=False,italic=False,origin='LEFT_BOTTOM',angle=0,reverse=False,
               expansion=0,mirror=False,locked=False,zIndex=-1,specialColor='',groupId='')
        a.update(kwargs)
        return self.add('ATTR',a)
    def line(self,x1,y1,x2,y2,layer=1,width=.22,net=''):
        return self.add('LINE',dict(partitionId='',groupId='',netName=net,layerId=layer,
            startX=mil(x1),startY=mil(y1),endX=mil(x2),endY=mil(y2),width=mil(width),locked=False,zIndex=-1))
    def library_fp(self,name):
        lib=FP[name];key=uid('footprint/'+name+enc(lib));self.fpids[name]=key
        self.start('FOOTPRINT',key,dict(title=name,description='',tags=[],source=''))
        self.canvas('fp')
        for i,x,y,w,h,dr,shape in lib['pads']:
            hole=lib.get('holes',{}).get(str(i),dict(holeType='ROUND',width=mil(dr),height=mil(dr)) if dr else None)
            self.add('PAD',dict(groupId='',netName='',layerId=12 if dr else 1,num=str(i),
                centerX=mil(x),centerY=mil(y),padAngle=0,hole=hole,
                defaultPad=dict(padType=shape,width=mil(w),height=mil(h),radius=0),specialPad=[],
                padOffsetX=0,padOffsetY=0,relativeAngle=0,plated=True,padType='NORMAL',
                topSolderExpansion=None,bottomSolderExpansion=None,topPasteExpansion=None,
                bottomPasteExpansion=None,locked=False,zIndex=-1,connectMode=None,spokeSpace=None,
                spokeWidth=None,spokeAngle=None,unusedInnerLayers=[],padLen=0,attrsMap={},propagationDelay=0),
                'pad'+str(i))
        for coords in lib['body']:self.line(*coords,48,.1)
        # Polarity marker outside pad 1. Body geometry stays on assembly layer.
        _,x,y,w,h,dr,shape=lib['pads'][0]
        if len(lib['pads'])>1:
            self.line(x-.27,y+h/2+.36,x+.27,y+h/2+.36,3,.135)
        self.battr('','Footprint',name)
    def library_symbol(self,p):
        ref=p['ref'];s=spec(p);node=self.nodes[ref];part=ref+'.1'
        key=uid(self.key+'/symbol/'+ref+enc(s)+str(node['pins'][0]['side']))
        self.start('SYMBOL',key,dict(title=p['kind']+' '+ref,description='',tags=[],docType=2,source=''))
        self.add('CANVAS',dict(originX=0,originY=0),'CANVAS')
        a=node['span']+12;b=node['height']
        self.add('PART',dict(BBOX=[-a,-b,a,b],title=part),part)
        self.sattr('','Symbol',p['kind']+' '+ref,part=part)
        self.sattr('','Designator',s['prefix']+'?',part=part)
        for seq in node['lines']:
            closed=seq[0]==seq[-1]
            self.add('POLY',dict(partId=part,groupId='',locked=False,zIndex=self.counter+1,
                points=[dict(x=x,y=y) for x,y in (seq[:-1] if closed else seq)],closed=closed,
                strokeColor=None,strokeStyle=None,fillColor=None,strokeWidth=1,fillStyle=None,
                startShape=None,endShape=None))
        for pin in node['pins']:
            x=pin['x'];y=pin['y'];side=pin['side']
            owner=self.add('PIN',dict(partId=part,groupId='',locked=False,zIndex=self.counter+1,
                display=True,x=x,y=y,length=10,rotation=180 if side>0 else 0,color=None,pinShape='NONE'),pin['id'])
            self.sattr(owner,'Pin Name',pin['name'],x-16*side,y,'RIGHT_MIDDLE' if side>0 else 'LEFT_MIDDLE',
                    part=part,valueVisible=pin['show'])
            self.sattr(owner,'Pin Number',pin['index'],x-6*side,y-1,'CENTER_BOTTOM',part=part)
            self.sattr(owner,'Pin Type',dict(i='IN',o='OUT',d='OUT').get(pin['role'],'Undefined'),part=part)
        device=uid(key+enc([p['value'],self.fpids[s['footprint']]]))
        self.ids[ref]=device
        self.occ[ref]=p.get('occurrence',uid(self.key+'/occurrence/'+ref))
        self.start('DEVICE',device,dict(title=p['kind']+' '+p['value']+' '+ref,description=p['name'],tags=[],
            source='',images=[],attributes={'Manufacturer Part':p['value'],'Value':p['value'],'Name':'={Value}',
            'Designator':s['prefix']+'?','Symbol':key,'Footprint':self.fpids[s['footprint']],
            'Add into BOM':'yes','Convert to PCB':'yes'}))
    def text(self,x,y,value,size=8):
        self.add('TEXT',dict(x=x,y=y,value=value,fontSize=size,color='#386183',align='LEFT_BOTTOM',
                 fillColor=None,fontFamily=None,rotation=0,fontWeight=None,italic=None,underline=None,
                 strikeout=None,zIndex=self.counter+1,locked=False,groupId=''))
    def sheet(self):
        self.start('BOARD',self.bid,dict(title=self.title,zIndex=1))
        self.start('SCH',self.sid,dict(title=self.title,source='',board=self.bid,zIndex=1))
        self.start('SCH_PAGE',uid(self.key+'/sheet'),dict(title='电路连接',schematic=self.sid,source='',zIndex=1))
        self.add('CANVAS',dict(originX=0,originY=0),'CANVAS')
        self.text(26,35,self.title,15)
        for p in self.data['parts']:
            ref=p['ref'];node=self.nodes[ref];x=node['x'];y=node['y'];h=node['height']
            owner=self.add('COMPONENT',dict(locked=False,zIndex=self.counter+1,partId=ref+'.1',
                groupId='',x=x,y=y,rotation=0,isMirror=False,attrs={}))
            self.sattr(owner,'Device',self.ids[ref])
            self.sattr(owner,'Unique ID',self.occ[ref])
            self.sattr(owner,'Designator',ref,x,y-h-15,'CENTER_BOTTOM',size=7)
            self.sattr(owner,'Value',p['value'],x,y-h-5,'CENTER_BOTTOM',size=6)

            self.text(x-min(len(p['name'])*3,64),y+h+17,p['name'],6)
            for pin in node['pins']:
                if not p['pins'][pin['index']-1]:
                    self.add('ATTR',dict(parentId=owner+'-'+pin['id'],key='NO_CONNECT',x=x+pin['x'],y=y+pin['y'],
                                         value='yes',zIndex=self.counter+1))
        for w in self.sch['wires']:
            wire=self.add('WIRE',dict(zIndex=self.counter+1,locked=False,groupId=''))
            for (x,y),(a,b) in (seg for path in w['segments'] for seg in zip(path,path[1:])):
                self.add('LINE',dict(fillColor=None,fillStyle=None,strokeColor=None,strokeStyle=None,
                    strokeWidth=None,startX=x,startY=y,endX=a,endY=b,lineGroup=wire))
            self.sattr(wire,'NET',w['net'],*w['label'],'LEFT_BOTTOM' if w['side']>0 else 'RIGHT_BOTTOM',size=5)
    def pcb(self):
        d=self.data;b=self.board
        self.start('PCB',uid(self.key+'/layout'),dict(title=self.title,parent='',source='',board=self.bid,zIndex=1))
        self.canvas('pcb')
        for net in ['',*networks(d['parts'])]:
            self.add('NET',dict(netType=None,specialColor=None,retLine=True,differentialName=None,
                     isPositiveNet=False,equalLengthGroupName=None),enc(['NET',net]))
        w,h=mil(d['width']),mil(d['height'])
        self.add('POLY',dict(partitionId='',groupId='',netName='',layerId=11,width=mil(.15),
            path=[0,0,'L',w,0,w,h,0,h,0,0],locked=False,zIndex=0,polyType='BOARD_OUTLINE'))
        for j,q in enumerate(d.get('keepouts',[])):
            a,c,e,f=map(mil,[q['x'],q['y'],q['x']+q['width'],q['y']+q['height']])
            for layer in (1,2):
                self.add('REGION',dict(partitionId='',groupId='',layerId=layer,width=.2,prohibitType=['COPPER'],
                    regionType='PROHIBIT',name='Keepout'+str(j+1),path=[[a,c,'L',e,c,e,f,a,f,a,c]],
                    locked=True,zIndex=-1))
        for number,p in enumerate(d['parts'],1):
            ref=p['ref'];x,y,r=b['placed'][ref]
            comp=self.add('COMPONENT',dict(partitionId='',groupId='',layerId=1,x=mil(x),y=mil(y),angle=r,
                       attrs={'Unique ID':self.occ[ref],'Reuse Block':'','Group ID':'','Channel ID':'$1I'+str(number),
                              'DeviceName':enc(dict(name=p['kind']+' '+p['value']+' '+ref,source='',uuid=self.ids[ref]))},
                       locked=any(q['ref']==ref for q in d.get('locks',[])),zIndex=-1,footprintPrimitives=True))
            self.battr(comp,'Footprint',self.fpids[spec(p)['footprint']])
            self.battr(comp,'Device',self.ids[ref])
            pos=b.get('labels',{}).get(ref,[None,None])
            self.battr(comp,'Designator',ref,*pos)
            for i,net in enumerate(p['pins'],1):
                self.add('PAD_NET',dict(partitionId='',padNet=net,padLen=0,attrsMap={},propagationDelay=0),
                         enc(['PAD_NET',comp,str(i),'pad'+str(i)]))
        for t in b['tracks']:
            self.line(t['x1'],t['y1'],t['x2'],t['y2'],t['layer'],t['width'],t['net'])
        for v in b['vias']:
            self.add('VIA',dict(partitionId='',groupId='',netName=v['net'],ruleName='',centerX=mil(v['x']),
                    centerY=mil(v['y']),holeDiameter=mil(v['drill']),viaDiameter=mil(v['diameter']),
                    viaType='NORMAL',topSolderExpansion=None,bottomSolderExpansion=None,locked=False,
                    unusedInnerLayers=[],propagationDelay=0,zIndex=-1))
    def build(self):
        for name in sorted(set(spec(p)['footprint'] for p in self.data['parts'])):self.library_fp(name)
        for p in self.data['parts']:self.library_symbol(p)
        self.sheet();self.pcb()
        self.start('CONFIG','CONFIG',dict(defaultSheet=''))
        meta=dict(title='NR_'+self.key[:12],cbb_project=0,editorVersion='3.2.149.88089769',
            introduction='',description=self.title)
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED)as z:
            for name,payload in [('project2.json',enc(meta)),(meta['title']+'.epru','\n'.join(self.doc)+'\n')]:
                z.writestr(zipfile.ZipInfo(name,(2026,12,1,0,0,0)),payload.encode(),zipfile.ZIP_DEFLATED)
        return buf.getvalue()
