package PlaneProcess {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;
    part editorProfile[1] {
        attribute planePathPitch : LengthValue = 0.254 [mm];
        attribute imageStroke : LengthValue = 0.2032 [mm];
        attribute imageApertureTolerance : LengthValue = 0.0001 [mm];
        attribute imagePositionTolerance : LengthValue = 0.0001 [mm];
        attribute regionAreaTolerance : Real = 0.00025;
        attribute imageChordTolerance : LengthValue = 0.00508 [mm];
        attribute angularTolerance : Real = 0.1;
        attribute flattenTolerance : LengthValue = 0.001 [mm];
        attribute zoneThickness : LengthValue = 0 [mm];
        attribute requiredRegions : Integer = 1;
        attribute probeRepeatsThrough : Integer = 2;
        attribute probeRepeatsSurface : Integer = 1;
        attribute minimumTerminations : Integer = 1;
    }
    constraint def RegionEnvelope {
        in areaError : Real;
        in loopLength : Real;
        in allowedSag : Real;
        in strokeRadius : Real;
        allowedSag < strokeRadius and loopLength > 0 and areaError <= loopLength * allowedSag
    }
    constraint def ImageMatch {
        in absoluteError : Real;
        in tolerance : Real;
        absoluteError >= 0 and absoluteError <= tolerance
    }
    constraint def CopperVerified {
        in rebuildCount : Integer;
        in expectedCount : Integer;
        in physicalCount : Integer;
        in issuesFound : Integer;
        rebuildCount == expectedCount and physicalCount == expectedCount and issuesFound == 0
    }
}
