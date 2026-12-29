"""Compile the chosen declarative stack into geometry, solver slots and physical layer order.
Solver indices are zero based. A project uses native editor IDs. Masks use physical order only.
"""
from .knowledge import K,ensure
M=K.Stackup
P=M.policy
DEFAULT=P.defaultKey
PROFILES={r.profileCode:r for r in M.rows('profile')}
def key_of(d):return d.get('stack',DEFAULT)
def option(d):return PROFILES[key_of(d)]
def slots(d):return option(d).rows('foil')
def ids(d):return [f.editorId for f in slots(d)]
def reserved(d):return {f.editorId:P.returnPathName for f in slots(d)if f.continuousFill}
def thickness(d):
    profile=option(d);core=M[profile.buildKey]
    return round(M.ThicknessBudget(maskPair=2*P.coverMm,outerPair=2*P.copperOutside,interiorFoil=P.copperInside,
        middleCount=core.copperCount-2,coreSum=sum(t.thicknessMm for t in core.rows('sheet'))),7)

def summary(d):
    r=option(d);layers=slots(d);sheets=M[r.buildKey].rows('sheet')
    copper=[dict(position=f.slotNumber,layer=f.editorId,axis=f.preferredAxis,plane=P.returnPathName if f.continuousFill else '',
                copperMm=P.copperOutside if i in (0,len(layers)-1) else P.copperInside,
                dielectricBelowMm=sheets[i].thicknessMm if i<len(sheets) else 0) for i,f in enumerate(layers)]
    return dict(key=r.profileCode,title=r.stackName,description=r.roleDescription,order=ids(d),count=len(layers),
                copper=copper,planes=r.planeCount,through=P.viaKind,nominalMm=thickness(d),
                coverMm=P.coverMm,material=P.laminate,relativePermittivity=P.relativePermittivity)
def choices():return {k:summary(dict(stack=k))for k in PROFILES}
def check_profile(key):
    d=dict(stack=key);a=option(d);layers=slots(d);sequence=ids(d);core=M[a.buildKey];n=core.copperCount
    ensure(2<=n<=12 and n%2==0 and sequence==[P.topIndex,*range(P.firstInternal,P.firstInternal+n-2),P.bottomIndex]and
           [f.slotNumber for f in layers]==list(range(1,n+1)) and len(set(sequence))==n,a.path+' 连续铜层')
    ensure(sequence[0]==1 and sequence[-1]==2,a.path+' 编辑器层号')
    ensure(len(reserved(d))==a.planeCount and set(reserved(d))<=set(sequence[1:-1])
           and all(f.preferredAxis in ('horizontal','vertical','any')for f in layers),a.path+' 用途与方向')
    ensure(len(core.rows('sheet'))==n-1 and all(x.thicknessMm>0 for x in core.rows('sheet')),a.path+' 介质')
    ensure(M.HeightRange(observedMm=thickness(d),specifiedMm=P.targetThickness,toleranceMm=P.thicknessTolerance),
           a.path+' 叠层总厚度')
    ensure(M.DrillLimit(boardThickness=thickness(d),holeDiameter=K.PhysicalPolicy.routing.viaDrill,maxRatio=P.maximumDrillAspect),
           a.path+' 钻孔深径比')
ensure(DEFAULT in PROFILES and len(PROFILES)==len(M.rows('profile')),'叠层选项重复或缺失')
ensure(P.viaKind=='NORMAL' and P.fillMode=='SOLID' and P.thermalMode=='DIRECT' and 0<P.minimumRatio<=1 and
        P.copperSetback>=K.PhysicalPolicy.mechanical.copperToEdge and P.planeMargin>=0 and
        min(P.copperOutside,P.copperInside,P.coverMm,P.relativePermittivity,P.verifyTolerance)>0,'当前执行器支持实铜直连和贯穿孔')
for _key in PROFILES:check_profile(_key)
def names(d):
    """Display labels are kept separate from electrical IDs."""
    return {f.editorId:'L'+str(f.slotNumber)+' · '+('顶层' if f.slotNumber==1 else '底层' if f.slotNumber==len(slots(d))
            else P.returnPathName+' 地平面' if f.continuousFill else '内层 '+str(f.slotNumber-1)) for f in slots(d)}
