"""Bind model inputs to local bus and metrology operations. SI units internally."""
from .parts import TEST,BUS_MODES,ENV,behavior,spec,descriptors
from .input import check,amount

class Serial:
    def __init__(self,d,p):
        s=TEST.serial;self.policy=s;self.device=behavior(p)
        pins=p['pins'];roles=spec(p)['roles']
        self.lines=[n for n,r in zip(pins,roles) if r==ENV.roleBus]
        self.power=pins[roles.index(ENV.rolePower)]
        self.volts=next(t['volts']for t in d['rails']if t['net']==self.power)
        fixture=next(t for t in d['buses']if t['ref']==p['ref'])
        self.hz=fixture['hertz'];self.pf=fixture['loadPf']
        self.mode=BUS_MODES[self.hz]
        self.limit=self.mode.riseLimit
        self.load=self.pf*1.e-12
        self.tolerance=s.resistanceTolerance
        check(0<=self.tolerance<1 and self.limit>0 and self.load>0 and
            0<s.lowerFraction<s.upperFraction<1 and s.sinkBound>0 and s.chargeFactor>0,
            'policy','串行试验参数不完整。')
        self.resistors={n:[q for q in d['parts'] if descriptors(q).isPullup and
            set(q['pins'])=={self.power,n}]for n in self.lines}
    def ohms(self,net):
        vals=[amount(q['value'],spec(q)['symbol'])for q in self.resistors[net]]
        check(vals,'pullup',net+' 未找到上拉器件。')
        return vals
    def rise(self,r):
        return TEST.RiseSeconds(resistanceOhms=r,loadFarads=self.load,chargeFactor=self.policy.chargeFactor)
    def current(self,r):
        return TEST.SinkAmperes(railVoltage=self.volts,lowVoltage=self.policy.lowVoltage,resistanceOhms=r)
    def max_load(self,r):
        return TEST.MaximumLoad(limitSeconds=self.limit,resistanceOhms=r,chargeFactor=self.policy.chargeFactor)
    def feasible(self,r):
        return TEST.PullupFeasible(riseSeconds=self.rise(r),maxSeconds=self.limit,
                         sinkAmps=self.current(r),maxAmps=self.policy.sinkBound)
    def bounds(self):
        s=self.policy
        return (TEST.MinimumResistance(railVoltage=self.volts,lowVoltage=s.lowVoltage,sinkAmps=s.sinkBound,tolerance=self.tolerance),
                TEST.MaximumResistance(limitSeconds=self.limit,loadFarads=self.load,chargeFactor=s.chargeFactor,tolerance=self.tolerance))
