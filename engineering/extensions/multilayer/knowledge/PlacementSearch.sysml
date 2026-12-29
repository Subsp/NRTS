package PlacementSearch {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;
    // 布置搜索偏好和丝印占位。尺寸以毫米表达，几何算法独立校验。
    part legend[1] {
        attribute priorityPrefixes : String = "J U Q";
        attribute advance : LengthValue = 0.85 [mm];
        attribute padding : LengthValue = 0.32 [mm];
        attribute heightMm : LengthValue = 1.02 [mm];
        attribute edgePadding : LengthValue = 0.32 [mm];
        attribute elementGap : LengthValue = 0.22 [mm];
        attribute offsetX : LengthValue = 0.12 [mm];
        attribute offsetY : LengthValue = 0.1 [mm];
        attribute font : LengthValue = 0.78 [mm];
        attribute stroke : LengthValue = 0.135 [mm];
        attribute outerLine : LengthValue = 0.15 [mm];
        attribute outlineWidth : LengthValue = 0.1 [mm];
        part step0[1] {
            attribute distanceMm : LengthValue = 0.46 [mm];
        }
        part step1[1] {
            attribute distanceMm : LengthValue = 0.85 [mm];
        }
        part step2[1] {
            attribute distanceMm : LengthValue = 1.3 [mm];
        }
        part step3[1] {
            attribute distanceMm : LengthValue = 1.9 [mm];
        }
        part step4[1] {
            attribute distanceMm : LengthValue = 2.55 [mm];
        }
        part step5[1] {
            attribute distanceMm : LengthValue = 3.25 [mm];
        }
        part step6[1] {
            attribute distanceMm : LengthValue = 4 [mm];
        }
        part step7[1] {
            attribute distanceMm : LengthValue = 5.2 [mm];
        }
        part drift0[1] {
            attribute distanceMm : LengthValue = 0.8 [mm];
        }
        part drift1[1] {
            attribute distanceMm : LengthValue = 1.6 [mm];
        }
        part drift2[1] {
            attribute distanceMm : LengthValue = 2.4 [mm];
        }
        part drift3[1] {
            attribute distanceMm : LengthValue = 3.2 [mm];
        }
    }
    part anneal[1] {
        attribute firstSeed : Integer = 7117;
        attribute seedJump : Integer = 1049;
        attribute trialJump : Integer = 391;
        attribute sideRank : Integer = 15;
        attribute neighborBias : Integer = 4;
        attribute randomRank : Integer = 2;
        attribute smallDraws : Integer = 275;
        attribute largeDraws : Integer = 330;
        attribute switchCount : Integer = 25;
        attribute baselineSteps : Integer = 4000;
        attribute stepsPerPart : Integer = 600;
        attribute replaceProbability : Real = 0.18;
        attribute rotateCumulative : Real = 0.35;
        attribute keepAngleAt : Real = 0.44;
        attribute minimumSpan : LengthValue = 0.22 [mm];
        attribute spanFraction : Real = 0.25;
        attribute finalTemperature : Real = 0.01;
        attribute initialHeat : Real = 3.5;
    }
}
