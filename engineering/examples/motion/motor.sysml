package Bench {
    item def StartSignal;
    item def StopSignal;
    attribute voltage : ISQ::ElectricPotentialDifferenceValue = 24 [SI::V];
    attribute permitted : ScalarValues::Boolean = voltage <= 24 [SI::V];
    state def DriveModes {
        entry; then idle;
        state idle;
        transition start first idle accept StartSignal if permitted then running;
        state running;
        transition stop first running accept StopSignal then idle;
    }
    state controller : DriveModes;
}
