package NRTSOperating {
    port def Terminal;
    port def DirectSource :> Terminal;
    port def DirectLoad :> Terminal;
    connection def SeriesPath { end port firstEnd : Terminal; end port secondEnd : Terminal; }

    attribute steadyElectricalInputPower : ISQ::PowerValue;
    attribute shaftOutputPower : ISQ::PowerValue;
    attribute steadyLoadVoltage : ISQ::ElectricPotentialDifferenceValue;
    attribute steadyCurrentLimit : ISQ::ElectricCurrentValue;
    attribute startupCurrent : ISQ::ElectricCurrentValue;
    attribute startupDuration : ISQ::DurationValue;
    attribute startupCurrentLimit : ISQ::ElectricCurrentValue;
    attribute startupDurationLimit : ISQ::DurationValue;
    attribute stallCurrent : ISQ::ElectricCurrentValue;
    attribute stallDuration : ISQ::DurationValue;
    attribute stallCurrentLimit : ISQ::ElectricCurrentValue;
    attribute stallDurationLimit : ISQ::DurationValue;

    attribute shaftDiameter : ISQ::LengthValue;
    attribute requiredBore : ISQ::LengthValue;
    attribute beamDiameter : ISQ::LengthValue;
    attribute specifiedBeamDiameter : ISQ::LengthValue;
    attribute voltageDelivered : ISQ::ElectricPotentialDifferenceValue;
    attribute voltageLimit : ISQ::ElectricPotentialDifferenceValue;
    attribute pressureDelivered : ISQ::PressureValue;
    attribute pressureLimit : ISQ::PressureValue;
    attribute dataBits : ScalarValues::Integer;
    attribute acceptedBits : ScalarValues::Integer;
    attribute temperature : ISQ::ThermodynamicTemperatureValue;
    attribute minimumTemperature : ISQ::ThermodynamicTemperatureValue;
}
