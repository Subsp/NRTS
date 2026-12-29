package PhysicalPolicy {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;
    // 毫米制几何、布局优先和布线策略。搜索偏好独立于硬性验收值。
    part routing[1] {
        attribute gridPitch : LengthValue = 0.1 [mm];
        attribute viaDiameter : LengthValue = 0.65 [mm];
        attribute viaDrill : LengthValue = 0.3 [mm];
        attribute routingInset : LengthValue = 0.55 [mm];
        attribute trackMargin : LengthValue = 0.012 [mm];
        attribute viaMargin : LengthValue = 0.013 [mm];
        attribute keepViaPad : LengthValue = 0.2 [mm];
        attribute slowRadius : LengthValue = 0.14 [mm];
        attribute slowPenalty : Integer = 5;
        attribute largeBusPads : Integer = 7;
        attribute largeBusDelay : Integer = 0;
        attribute fanoutBias : Real = -1.0;
        attribute spanBias : Real = 0.23;
        attribute tightPad : LengthValue = 0.45 [mm];
        attribute narrowPad : LengthValue = 0.72 [mm];
        attribute tinyFirst : Integer = 19;
        attribute narrowFirst : Integer = 6;
        attribute widthPriority : Integer = 4;
        attribute highFanout : Integer = 9;
        attribute fanViaPrice : Real = 3.1;
        attribute retryViaPrice : Real = 3.4;
        attribute normalViaPrice : Real = 5.2;
        attribute turnPrice : Real = 0.3;
        attribute sharpMultiplier : Integer = 4;
        attribute viaPrice : Integer = 5;
        attribute segmentPrice : Real = 0.18;
        attribute failedPriority : Integer = 44;
        attribute hardFailurePrice : Integer = 100000;
        attribute jitterStart : Integer = 10;
        attribute jitterIncrement : Integer = 3;
        attribute heuristicBias : Integer = 24;
        attribute diagonalAllowed : Boolean = true;
        attribute viaAllowed : Boolean = true;
        attribute attemptsSmall : Integer = 6;
        attribute attemptsLarge : Integer = 10;
        attribute roundsSmall : Integer = 8;
        attribute roundsLarge : Integer = 12;
        attribute largeAt : Integer = 30;
        attribute manyConnections : Integer = 150;
        attribute attemptsDense : Integer = 3;
        attribute roundsDense : Integer = 3;
        attribute smallSearchUntil : Integer = 2;
        attribute routeMicros : Real = 0.01;
        attribute engineSeed : Integer = 55017;
    }
    // 密集通孔板使用独立搜索参数。单层试探额度为零时直接全层搜索。
    part throughArray[1] {
        attribute minimumThroughFraction : Real = 0.9;
        attribute minimumTerminals : Integer = 120;
        attribute heuristicBias : Integer = 5;
        attribute fanoutBias : Real = -10.0;
        attribute normalViaPrice : Real = 10.0;
        attribute planarAllowance : LengthValue = 0 [mm];
        attribute planarStretch : Real = 0.08;
    }
    constraint def ThroughArraySearch {
        in terminalCount : Integer;
        in drilledCount : Integer;
        in minimumCount : Integer;
        in minimumFraction : Real;
        terminalCount >= minimumCount and drilledCount >= minimumFraction * terminalCount
    }
    constraint def DenseSearch {
        in pinCount : Integer;
        in boundary : Integer;
        pinCount >= boundary
    }
    part localPower[1] {
        // 多转换器试验板的设计约束。每个受检供电脚独享一只合格的旁路电容。
        attribute minConverters : Integer = 2;
        attribute maximumPath : LengthValue = 4 [mm];
        attribute scopeText : String = "同一电源域的多转换器板。只计器件面供电脚到电容的可追溯中心线，不走过孔。回流、电感与电源纹波另行验证。";
    }
    constraint def PowerScope {
        in peerCount : Integer;
        in minimumPeers : Integer;
        peerCount >= minimumPeers
    }
    constraint def BypassPath {
        in farads : Real;
        in lowCapacitance : Real;
        in highCapacitance : Real;
        in pathMm : Real;
        in allowedMm : Real;
        farads >= lowCapacitance and farads <= highCapacitance and pathMm <= allowedMm
    }
    part mechanical[1] {
        attribute courtyard : LengthValue = 0.2 [mm];
        attribute bodyToEdge : LengthValue = 0.45 [mm];
        attribute copperToEdge : LengthValue = 0.5 [mm];
        attribute viaToPad : LengthValue = 0.15 [mm];
        attribute viaSpacing : LengthValue = 0.16 [mm];
        attribute minimumDrill : LengthValue = 0.25 [mm];
        attribute minimumRing : LengthValue = 0.13 [mm];
        attribute mountingRim : LengthValue = 0.25 [mm];
        attribute shortestSegment : LengthValue = 0.049 [mm];
    }
    constraint def MountEnvelope {
        in marginMm : Real;
        in diameterMm : Real;
        in reserveMm : Real;
        marginMm >= diameterMm / 2 + reserveMm
    }
    part placement[1] {
        attribute limitAdjacency : Integer = 16;
        attribute powerWeight : Real = 0.22;
        attribute signalWeight : Integer = 1;
        attribute fanoutExponent : Real = 1.35;
        attribute decouplingWeight : Real = 2.9;
        attribute centerPenalty : Real = 0.09;
        attribute sidePenalty : Real = 4.7;
        attribute shiftPenalty : Real = 0.12;
        attribute depthPenalty : Integer = 3;
        attribute innerReserve : LengthValue = 2.5 [mm];
        attribute innerWeight : Real = 0.6;
        attribute marginEarly : LengthValue = 1.05 [mm];
        attribute marginLate : LengthValue = 0.76 [mm];
        attribute pitch : LengthValue = 0.1 [mm];
        attribute extraCourt : LengthValue = 0.2 [mm];
        attribute earlyCourt : LengthValue = 1.05 [mm];
        attribute largeCourt : LengthValue = 0.86 [mm];
        attribute middleCourt : LengthValue = 0.74 [mm];
        attribute lateCourt : LengthValue = 0.54 [mm];
        attribute smallCount : Integer = 22;
        attribute reduceTrialsAt : Integer = 26;
        attribute numSmall : Integer = 3;
        attribute numLarge : Integer = 2;
        attribute edgeProbability : Real = 0.8;
        part supply0[1] {
            attribute netName : String = "GND";
        }
        part supply1[1] {
            attribute netName : String = "VDD";
        }
        part supply2[1] {
            attribute netName : String = "VCC";
        }
        part supply3[1] {
            attribute netName : String = "3V3";
        }
        part supply4[1] {
            attribute netName : String = "5V";
        }
    }
    part quality[1] {
        attribute viaCost : Real = 5.5;
        attribute segmentCost : Real = 0.23;
        attribute missingLabelCost : Integer = 7;
    }
    calc def PlacementScore {
        in copperLength : Real;
        in viaCount : Real;
        in lineCount : Real;
        in hiddenLabels : Real;
        in viaCost : Real;
        in lineCost : Real;
        in hiddenCost : Real;
        return : Real;
        copperLength + viaCount * viaCost + lineCount * lineCost + hiddenLabels * hiddenCost
    }
    constraint def AnnularRing {
        in outerMm : Real;
        in drillMm : Real;
        in minDrillMm : Real;
        in minRingMm : Real;
        drillMm >= minDrillMm and (outerMm - drillMm) / 2 >= minRingMm
    }
    constraint def ClearanceAllowed {
        in observedMm : Real;
        in requiredMm : Real;
        observedMm >= requiredMm
    }
    constraint def NetIntact {
        in connectedParts : Integer;
        in allPins : Boolean;
        connectedParts == 1 and allPins
    }
    constraint def ShaftCenter {
        in instances : Integer;
        in lockedAlready : Boolean;
        instances == 1 and not lockedAlready
    }
}
