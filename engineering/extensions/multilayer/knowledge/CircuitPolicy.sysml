package CircuitPolicy {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;
    // 项目工作域与电气规则。范围是低压试验策略，不能外推为通用器件极限。
    part envelope[1] {
        attribute minParts : Integer = 2;
        attribute maxParts : Integer = 96;
        attribute minimumEndpoints : Integer = 2;
        attribute maxContacts : Integer = 440;
        attribute maxNets : Integer = 220;
        attribute maxKeepouts : Integer = 12;
        attribute maxTests : Integer = 20;
        attribute maxRails : Integer = 25;
        attribute lowRail : ElectricPotentialValue = 0 [V];
        attribute highRail : ElectricPotentialValue = 24 [V];
        attribute maxNetName : Integer = 23;
        attribute minimumNets : Integer = 1;
        attribute exclusiveJunctionSize : Integer = 2;
        attribute testValueLimit : Real = 1000000000;
        attribute terminalFloor : ElectricPotentialValue = 0 [V];
        attribute minSpan : LengthValue = 10 [mm];
        attribute maxSpan : LengthValue = 150 [mm];
        attribute minTrace : LengthValue = 0.16 [mm];
        attribute maxTrace : LengthValue = 0.8 [mm];
        attribute minClearance : LengthValue = 0.16 [mm];
        attribute maxClearance : LengthValue = 0.65 [mm];
        attribute smallestZone : LengthValue = 0.1 [mm];
        attribute pinAccessExtra : LengthValue = 0.012 [mm];
        attribute referenceNet : String = "GND";
        attribute minDecoupling : CapacitanceValue = 0.00000001 [F];
        attribute maxDecoupling : CapacitanceValue = 0.00002 [F];
        attribute maxPushPull : Integer = 1;
        attribute maxLoadPf : Integer = 1000;
        attribute minLoadPf : Integer = 1;
        attribute connectorLabelMax : Integer = 5;
        attribute originRole : String = "x";
        attribute rolePower : String = "v";
        attribute roleReturn : String = "g";
        attribute roleBus : String = "b";
        attribute roleTerminal : String = "t";
        attribute roleInput : String = "i";
        attribute rolePushPull : String = "o";
        attribute roleOpen : String = "d";
    }
    part defaults[1] {
        attribute initialWidth : LengthValue = 42 [mm];
        attribute initialHeight : LengthValue = 28 [mm];
        attribute initialTrace : LengthValue = 0.22 [mm];
        attribute initialGap : LengthValue = 0.2 [mm];
        attribute designVoltage : ElectricPotentialValue = 3.3 [V];
        attribute typicalBypass : CapacitanceValue = 0.0000001 [F];
    }
    part symbol_resistor[1] {
        attribute symbolName : String = "resistor";
        attribute distinctEnds : Boolean = true;
        attribute distinctPins : Boolean = false;
        attribute requiresSeries : Boolean = false;
        attribute conductsDC : Boolean = true;
        attribute supplyAnalysis : Boolean = true;
        attribute isPullup : Boolean = true;
        attribute isDecoupling : Boolean = false;
        attribute externalAccess : Boolean = false;
        attribute spiceKey : String = "R";
        attribute quantityKey : String = "ResistanceValue";
        attribute physicalField : String = "resistanceNominal";
        attribute minimum : ResistanceValue = 0.001 [ohm];
        attribute maximum : ResistanceValue = 1000000000 [ohm];
    }
    part symbol_capacitor[1] {
        attribute symbolName : String = "capacitor";
        attribute distinctEnds : Boolean = true;
        attribute distinctPins : Boolean = false;
        attribute requiresSeries : Boolean = false;
        attribute conductsDC : Boolean = false;
        attribute supplyAnalysis : Boolean = true;
        attribute isPullup : Boolean = false;
        attribute isDecoupling : Boolean = true;
        attribute externalAccess : Boolean = false;
        attribute spiceKey : String = "C";
        attribute quantityKey : String = "CapacitanceValue";
        attribute physicalField : String = "capacitanceNominal";
        attribute minimum : CapacitanceValue = 0.000000000001 [F];
        attribute maximum : CapacitanceValue = 0.1 [F];
    }
    part symbol_inductor[1] {
        attribute symbolName : String = "inductor";
        attribute distinctEnds : Boolean = true;
        attribute distinctPins : Boolean = false;
        attribute requiresSeries : Boolean = false;
        attribute conductsDC : Boolean = true;
        attribute supplyAnalysis : Boolean = false;
        attribute isPullup : Boolean = false;
        attribute isDecoupling : Boolean = false;
        attribute externalAccess : Boolean = false;
        attribute spiceKey : String = "L";
        attribute quantityKey : String = "InductanceValue";
        attribute physicalField : String = "inductanceNominal";
        attribute minimum : InductanceValue = 0.000000001 [H];
        attribute maximum : InductanceValue = 5 [H];
    }
    part symbol_led[1] {
        attribute symbolName : String = "led";
        attribute distinctEnds : Boolean = true;
        attribute distinctPins : Boolean = false;
        attribute requiresSeries : Boolean = true;
        attribute conductsDC : Boolean = false;
        attribute supplyAnalysis : Boolean = false;
        attribute isPullup : Boolean = false;
        attribute isDecoupling : Boolean = false;
        attribute externalAccess : Boolean = false;
    }
    part symbol_diode[1] {
        attribute symbolName : String = "diode";
        attribute distinctEnds : Boolean = true;
        attribute distinctPins : Boolean = false;
        attribute requiresSeries : Boolean = false;
        attribute conductsDC : Boolean = false;
        attribute supplyAnalysis : Boolean = false;
        attribute isPullup : Boolean = false;
        attribute isDecoupling : Boolean = false;
        attribute externalAccess : Boolean = false;
    }
    part symbol_mos[1] {
        attribute symbolName : String = "mos";
        attribute distinctEnds : Boolean = false;
        attribute distinctPins : Boolean = true;
        attribute requiresSeries : Boolean = false;
        attribute conductsDC : Boolean = false;
        attribute supplyAnalysis : Boolean = false;
        attribute isPullup : Boolean = false;
        attribute isDecoupling : Boolean = false;
        attribute externalAccess : Boolean = false;
    }
    part symbol_connector[1] {
        attribute symbolName : String = "connector";
        attribute distinctEnds : Boolean = false;
        attribute distinctPins : Boolean = false;
        attribute requiresSeries : Boolean = false;
        attribute conductsDC : Boolean = false;
        attribute supplyAnalysis : Boolean = true;
        attribute isPullup : Boolean = false;
        attribute isDecoupling : Boolean = false;
        attribute externalAccess : Boolean = true;
    }
    part symbol_box[1] {
        attribute symbolName : String = "box";
        attribute distinctEnds : Boolean = false;
        attribute distinctPins : Boolean = false;
        attribute requiresSeries : Boolean = false;
        attribute conductsDC : Boolean = false;
        attribute supplyAnalysis : Boolean = false;
        attribute isPullup : Boolean = false;
        attribute isDecoupling : Boolean = false;
        attribute externalAccess : Boolean = false;
    }
    part measurement_dc[1] {
        attribute testKey : String = "dc";
        attribute stimulusName : String = "激励（伏）";
        attribute stimulusClass : String = "voltage";
        attribute displayName : String = "直流电压";
        attribute unitSymbol : String = "V";
        attribute passiveOnly : Boolean = false;
        attribute disjointNodes : Boolean = true;
    }
    part measurement_ac[1] {
        attribute testKey : String = "ac";
        attribute stimulusName : String = "频率（赫兹）";
        attribute stimulusClass : String = "frequency";
        attribute displayName : String = "交流幅值比";
        attribute unitSymbol : String = "倍";
        attribute passiveOnly : Boolean = false;
        attribute disjointNodes : Boolean = true;
    }
    part measurement_logic[1] {
        attribute testKey : String = "logic";
        attribute stimulusName : String = "输入组合";
        attribute stimulusClass : String = "binary";
        attribute displayName : String = "逻辑输出";
        attribute unitSymbol : String = "位";
        attribute passiveOnly : Boolean = false;
        attribute disjointNodes : Boolean = false;
    }
    part measurement_threshold[1] {
        attribute testKey : String = "threshold";
        attribute stimulusName : String = "起始值（伏）";
        attribute stimulusClass : String = "threshold";
        attribute displayName : String = "翻转电压";
        attribute unitSymbol : String = "V";
        attribute passiveOnly : Boolean = false;
        attribute disjointNodes : Boolean = true;
    }
    part measurement_power[1] {
        attribute testKey : String = "power";
        attribute stimulusName : String = "供电（伏）";
        attribute stimulusClass : String = "supply";
        attribute displayName : String = "空载功耗";
        attribute unitSymbol : String = "mW";
        attribute passiveOnly : Boolean = true;
        attribute disjointNodes : Boolean = false;
    }
    part measurement_current[1] {
        attribute testKey : String = "current";
        attribute stimulusName : String = "供电（伏）";
        attribute stimulusClass : String = "supply";
        attribute displayName : String = "供电电流";
        attribute unitSymbol : String = "mA";
        attribute passiveOnly : Boolean = true;
        attribute disjointNodes : Boolean = false;
    }
    part measurement_lowpass[1] {
        attribute testKey : String = "lowpass";
        attribute stimulusName : String = "频率（赫兹）";
        attribute stimulusClass : String = "frequency";
        attribute displayName : String = "低通截止频率";
        attribute unitSymbol : String = "Hz";
        attribute passiveOnly : Boolean = false;
        attribute disjointNodes : Boolean = true;
    }
    part measurement_highpass[1] {
        attribute testKey : String = "highpass";
        attribute stimulusName : String = "频率（赫兹）";
        attribute stimulusClass : String = "frequency";
        attribute displayName : String = "高通截止频率";
        attribute unitSymbol : String = "Hz";
        attribute passiveOnly : Boolean = false;
        attribute disjointNodes : Boolean = true;
    }
    constraint def InRange {
        in observed : Real;
        in lowerBound : Real;
        in upperBound : Real;
        observed >= lowerBound and observed <= upperBound
    }
    constraint def IntentContactCount {
        in contactCount : Integer;
        in minimumCount : Integer;
        contactCount >= minimumCount
    }
    constraint def BoardWidthAllowed {
        in widthValue : Real;
        in lowerWidth : Real;
        widthValue >= lowerWidth
    }
    constraint def BoardGapAllowed {
        in currentGap : Real;
        in requiredGap : Real;
        currentGap >= requiredGap
    }
    constraint def DriversCompatible {
        in pushPullCount : Integer;
        in permitted : Integer;
        in tiedToRail : Boolean;
        in sharesOpenDrain : Boolean;
        pushPullCount <= permitted and (pushPullCount == 0 or (not tiedToRail and not sharesOpenDrain))
    }
    constraint def RequireBias {
        in hasInput : Boolean;
        in reachable : Boolean;
        not hasInput or reachable
    }
    constraint def OpenDrainPullup {
        in hasOpen : Boolean;
        in pulled : Boolean;
        not hasOpen or pulled
    }
    constraint def CheckBypass {
        in hasSupply : Boolean;
        in hasDecoupling : Boolean;
        not hasSupply or hasDecoupling
    }
    constraint def SeriesLimiter {
        in requiredLimit : Boolean;
        in hasSeries : Boolean;
        not requiredLimit or hasSeries
    }
    constraint def ExternalPort {
        in wired : Boolean;
        in presence : Boolean;
        not wired or presence
    }
    constraint def BusWiring {
        in signalCount : Integer;
        in busDistinct : Integer;
        in separated : Integer;
        signalCount == busDistinct and separated == busDistinct + 2
    }
    constraint def BusBias {
        in externalResistance : Boolean;
        in connectorPresent : Boolean;
        externalResistance and connectorPresent
    }
    constraint def DistinctNets {
        in actual : Integer;
        in requiredCount : Integer;
        actual == requiredCount
    }
    constraint def BoardSpan {
        in widthMm : Real;
        in conductorMm : Real;
        in gapMm : Real;
        widthMm > conductorMm + gapMm
    }
    calc def MaximumEscapeWidth {
        in freeMm : Real;
        in clearanceMm : Real;
        in allowanceMm : Real;
        return : Real;
        2 * (freeMm - clearanceMm - allowanceMm)
    }
}
