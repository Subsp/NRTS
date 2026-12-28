package Valve {
    item def OpenSignal;
    item def CloseSignal;
    attribute pressure : ScalarValues::Integer = 4;
    attribute permitted : ScalarValues::Boolean = pressure <= 4;
    state def Modes {
        entry; then shut;
        state shut;
        transition opening first shut accept OpenSignal if permitted then flowing;
        state flowing;
        transition closing first flowing accept CloseSignal then shut;
        state jammed;
    }
    state controller : Modes;
}
