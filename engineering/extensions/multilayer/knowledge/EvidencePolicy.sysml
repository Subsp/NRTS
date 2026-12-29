package EvidencePolicy {
    private import ScalarValues::*;
    // 验收阻断级别、量纲转换和原生诊断。量纲未映射的标量保留单位文本。
    part checkPolicy[1] {
        attribute nativeComparatorBlocks : Boolean = false;
        attribute allowTopologyStudy : Boolean = true;
        attribute requireAgreement : Boolean = true;
        attribute requireAllTargets : Boolean = true;
        attribute allowUnmeasuredBoard : Boolean = false;
    }
    part measure0[1] {
        attribute reportedSymbol : String = "V";
        attribute lawName : String = "WithinVoltage";
        attribute canonicalUnit : String = "V";
        attribute multiplier : Real = 1;
    }
    part measure1[1] {
        attribute reportedSymbol : String = "mV";
        attribute lawName : String = "WithinVoltage";
        attribute canonicalUnit : String = "V";
        attribute multiplier : Real = 0.001;
    }
    part measure2[1] {
        attribute reportedSymbol : String = "ns";
        attribute lawName : String = "WithinTime";
        attribute canonicalUnit : String = "s";
        attribute multiplier : Real = 0.000000001;
    }
    part measure3[1] {
        attribute reportedSymbol : String = "mA";
        attribute lawName : String = "WithinCurrent";
        attribute canonicalUnit : String = "A";
        attribute multiplier : Real = 0.001;
    }
    part measure4[1] {
        attribute reportedSymbol : String = "Hz";
        attribute lawName : String = "WithinFrequency";
        attribute canonicalUnit : String = "Hz";
        attribute multiplier : Real = 1;
    }
    part measure5[1] {
        attribute reportedSymbol : String = "次/秒";
        attribute lawName : String = "WithinFrequency";
        attribute canonicalUnit : String = "Hz";
        attribute multiplier : Real = 1;
    }
    part measure6[1] {
        attribute reportedSymbol : String = "mW";
        attribute lawName : String = "WithinPower";
        attribute canonicalUnit : String = "W";
        attribute multiplier : Real = 0.001;
    }
    part scalarBinding[1] {
        attribute lawName : String = "WithinReal";
        attribute canonicalUnit : String = "Real";
        attribute multiplier : Integer = 1;
    }
    part nativeRule0[1] {
        attribute summaryKey : String = "board";
        attribute labelText : String = "原生板图违规";
        attribute blocks : Boolean = true;
    }
    part nativeRule1[1] {
        attribute summaryKey : String = "schematic";
        attribute labelText : String = "原生原理图报告";
        attribute blocks : Boolean = true;
    }
    part nativeRule2[1] {
        attribute summaryKey : String = "unconnected";
        attribute labelText : String = "原生未布通";
        attribute blocks : Boolean = true;
    }
    part nativeRule3[1] {
        attribute summaryKey : String = "unverified";
        attribute labelText : String = "原生未完成检查";
        attribute blocks : Boolean = true;
    }
    part nativeRule4[1] {
        attribute summaryKey : String = "mismatches";
        attribute labelText : String = "三方逐脚差异";
        attribute blocks : Boolean = true;
    }
    part nativeRule5[1] {
        attribute summaryKey : String = "importDifferences";
        attribute labelText : String = "导入前后几何差异";
        attribute blocks : Boolean = true;
    }
    part nativeRule6[1] {
        attribute summaryKey : String = "importGeometry";
        attribute labelText : String = "回读几何违规";
        attribute blocks : Boolean = true;
    }
    constraint def PreflightAllowed {
        in failedChecks : Integer;
        in notEvaluated : Integer;
        in agreement : Boolean;
        in hasMeasurements : Boolean;
        in topologyStudy : Boolean;
        in allowTopology : Boolean;
        in agreementRequired : Boolean;
        in completeRequired : Boolean;
        in allowEmpty : Boolean;
        failedChecks == 0 and (not agreementRequired or agreement) and (not completeRequired or notEvaluated == 0) and (hasMeasurements or (topologyStudy and allowTopology) or allowEmpty)
    }
    constraint def CandidateAllowed {
        in blockingCount : Integer;
        in preflightAccepted : Boolean;
        in hasBoard : Boolean;
        in geometryOk : Boolean;
        in nativeAccepted : Boolean;
        preflightAccepted and blockingCount == 0 and hasBoard and geometryOk and nativeAccepted
    }
}
