package ViaStudy {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;
    // 合成试片的可选试验目标。中心距不是工厂加工规范，也不代表实测回流覆盖。
    part scope[1] {
        attribute slidePitch : LengthValue = 0.1 [mm];
        attribute maxSlide : LengthValue = 1.2 [mm];
        attribute proposedPitch : LengthValue = 1.35 [mm];
        attribute copperLengthAllowance : LengthValue = 0.0001 [mm];
        attribute expectedMovingHoles : Integer = 1;
        attribute maxPairs : Integer = 4;
    }
    constraint def SlideAllowed {
        in movement : LengthValue;
        in minimumStep : LengthValue;
        in slideLimit : LengthValue;
        in holePitch : LengthValue;
        in minimumPitch : LengthValue;
        in addedLength : LengthValue;
        in maxIncrease : LengthValue;
        in geometryFailures : Integer;
        in movedCount : Integer;
        in allowedCount : Integer;
        movement >= minimumStep and movement <= slideLimit and holePitch >= minimumPitch and addedLength <= maxIncrease and geometryFailures == 0 and movedCount == allowedCount
    }
}
