package TestProfiles {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;
    // 仿真模型与验收工况。测试目标、模型化简和实物规格各有独立来源。
    part serial[1] {
        attribute topologyKey : String = "busRelease";
        attribute initialVoltage : ElectricPotentialValue = 0 [V];
        attribute provenance : String = "https://www.ti.com/lit/an/slva689/slva689.pdf";
        attribute scopeNote : String = "串行上拉网络瞬态测试，外部负载用每线等效电容表示。";
        attribute lowerFraction : Real = 0.3;
        attribute upperFraction : Real = 0.7;
        attribute chargeFactor : Real = 0.8472978603872037;
        attribute lowVoltage : ElectricPotentialValue = 0.4 [V];
        attribute sinkBound : ElectricCurrentValue = 0.003 [A];
        attribute absoluteError : TimeValue = 0.00000000012 [s];
        attribute durationFactor : Integer = 6;
        attribute samplingIntervals : Integer = 1400;
        attribute resistanceTolerance : Real = 0.05;
        attribute minimumExponent : Integer = 1;
        attribute maximumExponent : Integer = 4;
        attribute seriesName : String = "E24";
        part choice1[1] {
            attribute baseOhms : ResistanceValue = 10 [ohm];
        }
        part choice2[1] {
            attribute baseOhms : ResistanceValue = 11 [ohm];
        }
        part choice3[1] {
            attribute baseOhms : ResistanceValue = 12 [ohm];
        }
        part choice4[1] {
            attribute baseOhms : ResistanceValue = 13 [ohm];
        }
        part choice5[1] {
            attribute baseOhms : ResistanceValue = 15 [ohm];
        }
        part choice6[1] {
            attribute baseOhms : ResistanceValue = 16 [ohm];
        }
        part choice7[1] {
            attribute baseOhms : ResistanceValue = 18 [ohm];
        }
        part choice8[1] {
            attribute baseOhms : ResistanceValue = 20 [ohm];
        }
        part choice9[1] {
            attribute baseOhms : ResistanceValue = 22 [ohm];
        }
        part choice10[1] {
            attribute baseOhms : ResistanceValue = 24 [ohm];
        }
        part choice11[1] {
            attribute baseOhms : ResistanceValue = 27 [ohm];
        }
        part choice12[1] {
            attribute baseOhms : ResistanceValue = 30 [ohm];
        }
        part choice13[1] {
            attribute baseOhms : ResistanceValue = 33 [ohm];
        }
        part choice14[1] {
            attribute baseOhms : ResistanceValue = 36 [ohm];
        }
        part choice15[1] {
            attribute baseOhms : ResistanceValue = 39 [ohm];
        }
        part choice16[1] {
            attribute baseOhms : ResistanceValue = 43 [ohm];
        }
        part choice17[1] {
            attribute baseOhms : ResistanceValue = 47 [ohm];
        }
        part choice18[1] {
            attribute baseOhms : ResistanceValue = 51 [ohm];
        }
        part choice19[1] {
            attribute baseOhms : ResistanceValue = 56 [ohm];
        }
        part choice20[1] {
            attribute baseOhms : ResistanceValue = 62 [ohm];
        }
        part choice21[1] {
            attribute baseOhms : ResistanceValue = 68 [ohm];
        }
        part choice22[1] {
            attribute baseOhms : ResistanceValue = 75 [ohm];
        }
        part choice23[1] {
            attribute baseOhms : ResistanceValue = 82 [ohm];
        }
        part choice24[1] {
            attribute baseOhms : ResistanceValue = 91 [ohm];
        }
    }
    part standardMode[1] {
        attribute clockRate : FrequencyValue = 100000 [Hz];
        attribute riseLimit : TimeValue = 0.000001 [s];
    }
    part fastMode[1] {
        attribute clockRate : FrequencyValue = 400000 [Hz];
        attribute riseLimit : TimeValue = 0.0000003 [s];
    }
    part fourInput[1] {
        attribute sourceTopology : String = "inputProbe";
        attribute directTopology : String = "inputProbeDirect";
        attribute inactiveVoltage : ElectricPotentialValue = 0 [V];
        attribute codeSignBits : Integer = 1;
        attribute checkMonotonic : Boolean = true;
        attribute minPointCount : Integer = 2;
        attribute manufacturerReference : String = "https://www.ti.com/lit/ds/symlink/ads1015.pdf";
        attribute policyOrigin : String = "项目试验目标。每路最低速度、模拟偏差、软件时间为验证假设，按项目复核。";
        attribute converterBits : Integer = 12;
        attribute storageBits : Integer = 16;
        attribute positiveRange : ElectricPotentialValue = 4.096 [V];
        attribute topVoltage : ElectricPotentialValue = 3 [V];
        attribute railFraction : Real = 0.92;
        attribute pointCount : Integer = 25;
        part source1[1] {
            attribute resistanceOhms : ResistanceValue = 0 [ohm];
        }
        part source2[1] {
            attribute resistanceOhms : ResistanceValue = 100 [ohm];
        }
        attribute lossLimitPercent : Real = 0.25;
        attribute quantizationLimit : ElectricPotentialValue = 0.00100001 [V];
        attribute inactiveCeiling : ElectricPotentialValue = 0.0001 [V];
        attribute throughput : FrequencyValue = 3300 [Hz];
        attribute conversionMargin : Real = 0.9;
        attribute guardTime : TimeValue = 0.000025 [s];
        attribute busClocks : Integer = 81;
        attribute softwareTime : TimeValue = 0.00003 [s];
        attribute minimumRate : FrequencyValue = 350 [Hz];
        // 对同一对数据和时钟线，顺序运行全部转换器。共享下限为本实验验收目标。
        attribute sharedMinimum : FrequencyValue = 200 [Hz];
        attribute scheduleScope : String = "单次转换、顺序访问，包含逐通道转换等待、读写时钟与软件开销。不重叠转换，不含其他外设的占用。";
        attribute powerPathCheck : Boolean = true;
        attribute expectedChannels : Integer = 4;
        attribute scopeNote : String = "按 ±4.096 伏档、外部源阻抗 0 / 100 欧、片内输入高阻建模。理想码宽与轮询预算不包含芯片噪声、偏移、增益误差、实际固件或抗混叠保证。";
    }
    part positionWord[1] {
        attribute allowedMismatches : Integer = 0;
        attribute angleBits : Integer = 12;
        attribute wordBits : Integer = 8;
        attribute turnDegrees : Integer = 360;
        attribute forwardName : String = "顺时针递增";
        attribute reverseName : String = "逆时针递增";
        attribute scopeNote : String = "角度测试仅复核寄存器编码，未模拟磁场、装配偏心、磁体气隙、角度误差或实物应答。";
    }
    part singlePole[1] {
        attribute topologyKey : String = "linearStage";
        attribute bufferGain : Real = 1;
        attribute dcGain : Integer = 100000;
        attribute poleRate : FrequencyValue = 10 [Hz];
        attribute equivalentResistance : ResistanceValue = 1000 [ohm];
        attribute scopeNote : String = "单主极点模型。未覆盖输入失调、削顶、噪声和相位裕量。";
    }
    part openSwitch[1] {
        attribute topologyKey : String = "switchCompare";
        attribute onResistance : ResistanceValue = 18 [ohm];
        attribute offResistance : ResistanceValue = 10000000000 [ohm];
        attribute tripVoltage : ElectricPotentialValue = 0 [V];
        attribute hysteresis : ElectricPotentialValue = 0.00001 [V];
        attribute scopeNote : String = "比较器采用理想开关，直流慢扫没有覆盖传播延时与输入失调。";
    }
    part linear[1] {
        attribute cutoffCrossings : Integer = 1;
        attribute minimumResponse : Real = 0.000000001;
        attribute acAmplitude : ElectricPotentialValue = 1 [V];
        attribute sweepMin : FrequencyValue = 0.1 [Hz];
        attribute sweepMax : FrequencyValue = 10000000 [Hz];
        attribute frequencyCap : FrequencyValue = 100000000 [Hz];
        attribute pointsPerDecade : Integer = 64;
        attribute levelStep : ElectricPotentialValue = 0.0005 [V];
        attribute levelTopFraction : Real = 0.55;
        attribute flipLevel : Real = 0.5;
        attribute cutoffScale : Real = 0.7071067811865475;
        attribute expectedFlips : Integer = 1;
        attribute drivePeak : ElectricPotentialValue = 0.02 [V];
        attribute driveFrequency : FrequencyValue = 1000 [Hz];
        attribute sourceResistance : ResistanceValue = 50 [ohm];
        attribute loadResistance : ResistanceValue = 1000000 [ohm];
        attribute transientStep : TimeValue = 0.000002 [s];
        attribute duration : TimeValue = 0.008 [s];
        attribute skipTime : TimeValue = 0.005 [s];
    }
    part logic[1] {
        attribute minInputs : Integer = 1;
        attribute minOutputs : Integer = 1;
        attribute supplyDomains : Integer = 1;
        attribute allowedMismatches : Integer = 0;
        attribute maxInputs : Integer = 8;
        attribute allowedDifference : ElectricPotentialValue = 0.01 [V];
        attribute scopeNote : String = "只检查单电压域组合逻辑稳态，未覆盖传播延迟、模拟迟滞、负载或毛刺。";
    }
    part negatedAnd[1] {
        attribute lowLow : Integer = 1;
        attribute lowHigh : Integer = 1;
        attribute highLow : Integer = 1;
        attribute highHigh : Integer = 0;
    }
    part conjunction[1] {
        attribute lowLow : Integer = 0;
        attribute lowHigh : Integer = 0;
        attribute highLow : Integer = 0;
        attribute highHigh : Integer = 1;
    }
    part disjunction[1] {
        attribute lowLow : Integer = 0;
        attribute lowHigh : Integer = 1;
        attribute highLow : Integer = 1;
        attribute highHigh : Integer = 1;
    }
    constraint def MonotonicCode {
        in enabledTest : Boolean;
        in currentCode : Integer;
        in previousCode : Integer;
        not enabledTest or currentCode >= previousCode
    }
    constraint def LogicScope {
        in stimuliCount : Integer;
        in requiredInputs : Integer;
        in inputBudget : Integer;
        in readoutCount : Integer;
        in requiredReadouts : Integer;
        in domainsCount : Integer;
        in allowedDomains : Integer;
        stimuliCount >= requiredInputs and stimuliCount <= inputBudget and readoutCount >= requiredReadouts and domainsCount == allowedDomains
    }
    constraint def HasCutoff {
        in referenceGain : Real;
        in gainFloor : Real;
        in stopGain : Real;
        in cutoffScale : Real;
        referenceGain > gainFloor and stopGain <= referenceGain * cutoffScale
    }
    calc def TotalRiseDuration {
        in ohms : Real;
        in farads : Real;
        in intervalFactor : Real;
        return : Real;
        ohms * farads * intervalFactor
    }
    calc def RateUpperBound {
        in sampleFrequency : Real;
        in channelsUsed : Integer;
        return : Real;
        sampleFrequency / channelsUsed
    }
    calc def RiseSeconds {
        in resistanceOhms : Real;
        in loadFarads : Real;
        in chargeFactor : Real;
        return : Real;
        chargeFactor * resistanceOhms * loadFarads
    }
    calc def SinkAmperes {
        in railVoltage : Real;
        in lowVoltage : Real;
        in resistanceOhms : Real;
        return : Real;
        (railVoltage - lowVoltage) / resistanceOhms
    }
    calc def MinimumResistance {
        in railVoltage : Real;
        in lowVoltage : Real;
        in sinkAmps : Real;
        in tolerance : Real;
        return : Real;
        (railVoltage - lowVoltage) / (sinkAmps * (1 - tolerance))
    }
    calc def MaximumResistance {
        in limitSeconds : Real;
        in loadFarads : Real;
        in chargeFactor : Real;
        in tolerance : Real;
        return : Real;
        limitSeconds / (chargeFactor * loadFarads * (1 + tolerance))
    }
    calc def MaximumLoad {
        in limitSeconds : Real;
        in resistanceOhms : Real;
        in chargeFactor : Real;
        return : Real;
        limitSeconds / (resistanceOhms * chargeFactor)
    }
    constraint def PullupFeasible {
        in riseSeconds : Real;
        in maxSeconds : Real;
        in sinkAmps : Real;
        in maxAmps : Real;
        riseSeconds <= maxSeconds and sinkAmps <= maxAmps
    }
    constraint def TimingSuitable {
        in observedSeconds : Real;
        in limitSeconds : Real;
        observedSeconds >= 0 and observedSeconds <= limitSeconds
    }
    calc def ConversionSeconds {
        in rateHz : Real;
        in marginRatio : Real;
        in guardSeconds : Real;
        return : Real;
        1 / (rateHz * marginRatio) + guardSeconds
    }
    calc def SharedSamplingRate {
        in groupScanSeconds : Real;
        return : Real;
        1 / groupScanSeconds
    }
    calc def ScanSeconds {
        in standaloneRate : Real;
        return : Real;
        1 / standaloneRate
    }
    constraint def SharedSchedule {
        in deviceCount : Integer;
        deviceCount > 1
    }
    calc def SamplingRate {
        in conversionSeconds : Real;
        in softwareSeconds : Real;
        in clockRate : Real;
        in clocks : Real;
        in channelCount : Real;
        return : Real;
        1 / ((conversionSeconds + clocks / clockRate + softwareSeconds) * channelCount)
    }
    calc def DividerErrorPercent {
        in errorVolts : Real;
        in spanVolts : Real;
        return : Real;
        100 * errorVolts / spanVolts
    }
    calc def CodeWidthVolts {
        in positiveVolts : Real;
        in positiveCodes : Real;
        return : Real;
        positiveVolts / positiveCodes
    }
    calc def PoleCapacitance {
        in poleHz : Real;
        in ohms : Real;
        in tauConstant : Real;
        return : Real;
        1 / (tauConstant * poleHz * ohms)
    }
    calc def PowerMilliwatts {
        in loadMilliamps : Real;
        in supplyVolts : Real;
        return : Real;
        loadMilliamps * supplyVolts
    }
    calc def FullTurn {
        in sampleCode : Real;
        in turnDegrees : Real;
        in levels : Real;
        return : Real;
        sampleCode * turnDegrees / levels
    }
    calc def NoiseMargin {
        in peakVolts : Real;
        in supplyVolts : Real;
        return : Real;
        supplyVolts - peakVolts
    }
    calc def DecodeGate {
        in lowLow : Real;
        in lowHigh : Real;
        in highLow : Real;
        in highHigh : Real;
        in bitA : Real;
        in bitB : Real;
        return : Real;
        lowLow * (1 - bitA) * (1 - bitB) + lowHigh * (1 - bitA) * bitB + highLow * bitA * (1 - bitB) + highHigh * bitA * bitB
    }
}
