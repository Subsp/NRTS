package WiringChecks {
    private import ScalarValues::*;
    // 在指定连接范围采集事实，按同名输入将布尔值和数量绑定到约束。
    part rule1[1] {
        attribute appliesTo : String = "supply";
        attribute conditionName : String = "CheckBypass";
        attribute faultKey : String = "bypass";
        attribute descriptionText : String = "供电与地之间缺少符合范围的去耦电容。";
    }
    part rule2[1] {
        attribute appliesTo : String = "supply";
        attribute conditionName : String = "RailsSeparated";
        attribute faultKey : String = "supply";
        attribute descriptionText : String = "正电源与参考地必须分别接入已经声明的电压域。";
    }
    part rule3[1] {
        attribute appliesTo : String = "supply";
        attribute conditionName : String = "RailRange";
        attribute faultKey : String = "range";
        attribute descriptionText : String = "供电电压超出器件模型区间。";
    }
    part rule4[1] {
        attribute appliesTo : String = "bus";
        attribute conditionName : String = "BusWiring";
        attribute faultKey : String = "bus";
        attribute descriptionText : String = "串行信号线与电源线不可重合。";
    }
    part rule5[1] {
        attribute appliesTo : String = "busMode";
        attribute conditionName : String = "CommonDomain";
        attribute faultKey : String = "bus";
        attribute descriptionText : String = "共享总线的电源域、速率或整线负载不一致。";
    }
    part rule6[1] {
        attribute appliesTo : String = "busLine";
        attribute conditionName : String = "UpResistor";
        attribute faultKey : String = "busPullup";
        attribute descriptionText : String = "缺少独立上拉电阻。";
    }
    part rule7[1] {
        attribute appliesTo : String = "busLine";
        attribute conditionName : String = "ExternalPort";
        attribute faultKey : String = "busPort";
        attribute descriptionText : String = "总线缺少对外接口。";
    }
    part rule8[1] {
        attribute appliesTo : String = "address";
        attribute conditionName : String = "ValidStrap";
        attribute faultKey : String = "address";
        attribute descriptionText : String = "地址脚接法不在器件模型内。";
    }
    part rule9[1] {
        attribute appliesTo : String = "address";
        attribute conditionName : String = "UniqueAddress";
        attribute faultKey : String = "address";
        attribute descriptionText : String = "出现重复的总线地址。";
    }
    part rule10[1] {
        attribute appliesTo : String = "channel";
        attribute conditionName : String = "DistinctNets";
        attribute faultKey : String = "channels";
        attribute descriptionText : String = "独立输入不得互相短接。";
    }
    part rule11[1] {
        attribute appliesTo : String = "shaft";
        attribute conditionName : String = "ShaftMode";
        attribute faultKey : String = "encoder";
        attribute descriptionText : String = "双供电脚需并联，方向脚需固定电平。";
    }
    part rule12[1] {
        attribute appliesTo : String = "net";
        attribute conditionName : String = "DriversCompatible";
        attribute faultKey : String = "drivers";
        attribute descriptionText : String = "存在推挽输出冲突或直接连电源。";
    }
    part rule13[1] {
        attribute appliesTo : String = "net";
        attribute conditionName : String = "OpenDrainPullup";
        attribute faultKey : String = "pullup";
        attribute descriptionText : String = "开路输出缺少上拉电阻。";
    }
    part rule14[1] {
        attribute appliesTo : String = "net";
        attribute conditionName : String = "RequireBias";
        attribute faultKey : String = "floating";
        attribute descriptionText : String = "输入缺少直流驱动或偏置。";
    }
    part rule15[1] {
        attribute appliesTo : String = "partBody";
        attribute conditionName : String = "SeriesLimiter";
        attribute faultKey : String = "limit";
        attribute descriptionText : String = "指示支路未找到独立串联电阻。";
    }
    part rule16[1] {
        attribute appliesTo : String = "partBody";
        attribute conditionName : String = "IndependentContacts";
        attribute faultKey : String = "short";
        attribute descriptionText : String = "要求分离的引脚接在同一网络。";
    }
    part rule17[1] {
        attribute appliesTo : String = "rail";
        attribute conditionName : String = "ExternalPort";
        attribute faultKey : String = "terminal";
        attribute descriptionText : String = "缺少外接供电端子。";
    }
    part rule18[1] {
        attribute appliesTo : String = "stimulus";
        attribute conditionName : String = "DrivenPort";
        attribute faultKey : String = "stimulus";
        attribute descriptionText : String = "试验激励须从外接端子输入，不能强驱输出。";
    }
    part rule19[1] {
        attribute appliesTo : String = "stimulus";
        attribute conditionName : String = "SupplyTest";
        attribute faultKey : String = "stimulus";
        attribute descriptionText : String = "功耗分析只接受额定正电源、同网测量和受支持的无源网络。";
    }
    part rule20[1] {
        attribute appliesTo : String = "stimulus";
        attribute conditionName : String = "DistinctMeasurement";
        attribute faultKey : String = "stimulus";
        attribute descriptionText : String = "激励和响应测点须分开。";
    }
    part rule21[1] {
        attribute appliesTo : String = "stimulus";
        attribute conditionName : String = "ConsistentVoltage";
        attribute faultKey : String = "stimulus";
        attribute descriptionText : String = "激励与声明电位不一致。";
    }
    constraint def RailsSeparated {
        in differentRails : Boolean;
        in zeroReturn : Boolean;
        in knownRail : Boolean;
        differentRails and zeroReturn and knownRail
    }
    constraint def RailRange {
        in voltage : Real;
        in lowerVoltage : Real;
        in upperVoltage : Real;
        voltage >= lowerVoltage and voltage <= upperVoltage
    }
    constraint def CommonDomain {
        in samePair : Boolean;
        in sameDomain : Boolean;
        samePair and sameDomain
    }
    constraint def UpResistor {
        in externalResistance : Boolean;
        externalResistance
    }
    constraint def ValidStrap {
        in validAddress : Boolean;
        validAddress
    }
    constraint def UniqueAddress {
        in alreadyOccupied : Boolean;
        not alreadyOccupied
    }
    constraint def ShaftMode {
        in requireParallel : Boolean;
        in supplyTied : Boolean;
        in fixedDirection : Boolean;
        (not requireParallel or supplyTied) and fixedDirection
    }
    constraint def IndependentContacts {
        in mustSeparate : Boolean;
        in actuallyDistinct : Boolean;
        not mustSeparate or actuallyDistinct
    }
    constraint def DrivenPort {
        in fromTerminal : Boolean;
        in logicTest : Boolean;
        in isOutput : Boolean;
        fromTerminal and (logicTest or not isOutput)
    }
    constraint def SupplyTest {
        in passiveOnly : Boolean;
        in supplyStimulus : Boolean;
        in passiveNetwork : Boolean;
        not passiveOnly or (supplyStimulus and passiveNetwork)
    }
    constraint def DistinctMeasurement {
        in disjointNodes : Boolean;
        in distinctNodes : Boolean;
        not disjointNodes or distinctNodes
    }
    constraint def ConsistentVoltage {
        in dcStimulus : Boolean;
        in sameVoltage : Boolean;
        not dcStimulus or sameVoltage
    }
}
