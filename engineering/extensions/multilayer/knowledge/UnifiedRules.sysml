// NRTS study rules. Only asserted usages are results. Unbound definitions are templates.
package UnifiedRules {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;

    // Values below are the limit sources for the three virtual benches.
    part envelope[1] {
        // DRV8825 SLVSA73F, 7.6. Conservative wait covers the full wake-up interval.
        attribute stepHighMin : TimeValue = 0.0000019 [s];
        attribute stepLowMin : TimeValue = 0.0000019 [s];
        attribute stepPeriodMin : TimeValue = 0.000004 [s];
        attribute commandSetupMin : TimeValue = 0.00000065 [s];
        attribute commandHoldMin : TimeValue = 0.00000065 [s];
        attribute enableSetupMin : TimeValue = 0.00000065 [s];
        attribute wakeGuard : TimeValue = 0.0017 [s];
        // Study targets, not manufacturer limits. The second value bounds Rseries*C.
        attribute lossLimit : Real = 0.0015;
        attribute rcLimit : TimeValue = 0.000015 [s];
        // HX711 V2.0, electrical characteristics, Table 3 and Figure 2.
        attribute clockHighMin : TimeValue = 0.0000002 [s];
        attribute clockHighMax : TimeValue = 0.00005 [s];
        attribute clockLowMin : TimeValue = 0.0000002 [s];
        attribute dataReadySetup : TimeValue = 0.0000001 [s];
        attribute dataSampleGuard : TimeValue = 0.0000001 [s];
        attribute minimumClocks : Integer = 25;
        attribute maximumClocks : Integer = 27;
        attribute selectA128 : Integer = 25;
        attribute commonLow : ElectricPotentialValue = 1.2 [V];
        attribute commonHeadroom : ElectricPotentialValue = 1.3 [V];
        attribute conversionBits : Integer = 24;
    }

    // Raw distances with no proven conversion stay in the native coordinate space.
    constraint def NativeDistance {
        in observed : Real;
        in minimum : Real;
        observed >= minimum
    }
    constraint def Clearance {
        in observed : LengthValue;
        in minimum : LengthValue;
        observed >= minimum
    }
    constraint def NoFinding {
        in reported : Integer;
        reported == 0
    }
    constraint def ExactCount {
        in observed : Integer;
        in expected : Integer;
        observed == expected
    }
    constraint def MinimumCount {
        in observed : Integer;
        in minimum : Integer;
        observed >= minimum
    }
    constraint def MaximumCount {
        in observed : Integer;
        in maximum : Integer;
        observed <= maximum
    }
    constraint def MinimumTime {
        in observed : TimeValue;
        in minimum : TimeValue;
        observed >= minimum
    }
    constraint def MaximumTime {
        in observed : TimeValue;
        in maximum : TimeValue;
        observed <= maximum
    }
    constraint def MaximumLoss {
        in seriesHigh : ResistanceValue;
        in shuntLow : ResistanceValue;
        in allowed : Real;
        seriesHigh <= allowed * (seriesHigh + shuntLow)
    }
    constraint def TimeConstantBound {
        in seriesHigh : ResistanceValue;
        in capacitorHigh : CapacitanceValue;
        in maximum : TimeValue;
        seriesHigh * capacitorHigh <= maximum
    }
    constraint def CommonModeLow {
        in commonMode : ElectricPotentialValue;
        in minimum : ElectricPotentialValue;
        commonMode >= minimum
    }
    constraint def CommonModeHigh {
        in commonMode : ElectricPotentialValue;
        in supply : ElectricPotentialValue;
        in reserve : ElectricPotentialValue;
        commonMode <= supply - reserve
    }
    constraint def DifferentialRange {
        in magnitude : ElectricPotentialValue;
        in gain : Integer;
        in supply : ElectricPotentialValue;
        magnitude * gain <= 0.5 * supply
    }

    constraint def WithinReal {
        in measured : Real;
        in lowerBound : Real;
        in upperBound : Real;
        measured >= lowerBound and measured <= upperBound
    }
    constraint def WithinVoltage {
        in measured : ElectricPotentialValue;
        in lowerBound : ElectricPotentialValue;
        in upperBound : ElectricPotentialValue;
        measured >= lowerBound and measured <= upperBound
    }
    constraint def WithinTime {
        in measured : TimeValue;
        in lowerBound : TimeValue;
        in upperBound : TimeValue;
        measured >= lowerBound and measured <= upperBound
    }
    constraint def WithinCurrent {
        in measured : ElectricCurrentValue;
        in lowerBound : ElectricCurrentValue;
        in upperBound : ElectricCurrentValue;
        measured >= lowerBound and measured <= upperBound
    }
    constraint def WithinFrequency {
        in measured : FrequencyValue;
        in lowerBound : FrequencyValue;
        in upperBound : FrequencyValue;
        measured >= lowerBound and measured <= upperBound
    }
    constraint def WithinPower {
        in measured : PowerValue;
        in lowerBound : PowerValue;
        in upperBound : PowerValue;
        measured >= lowerBound and measured <= upperBound
    }
}
