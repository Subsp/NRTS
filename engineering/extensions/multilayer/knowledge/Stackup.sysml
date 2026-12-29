package Stackup {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;
    // 本机布线验证层叠。层号按物理顺序映射到原生铜层。所有数值均为试验输入。
    // 公开算例使用独立的对称试验叠层。所有介质厚度均可在此检查。
    // 厂商压合规格、阻抗和载流量均需另行确认。
    part policy[1] {
        attribute defaultKey : String = "S2";
        attribute coverMm : LengthValue = 0.01 [mm];
        attribute copperOutside : LengthValue = 0.035 [mm];
        attribute copperInside : LengthValue = 0.0175 [mm];
        attribute laminate : String = "FR4";
        attribute relativePermittivity : Real = 4.5;
        attribute targetThickness : LengthValue = 1.6 [mm];
        attribute thicknessTolerance : LengthValue = 0.005 [mm];
        attribute copperSetback : LengthValue = 0.65 [mm];
        attribute planeMargin : LengthValue = 0.03 [mm];
        attribute zoneOutline : LengthValue = 0.00508 [mm];
        attribute minimumRatio : Real = 0.55;
        attribute returnPathName : String = "GND";
        attribute fillMode : String = "SOLID";
        attribute thermalMode : String = "DIRECT";
        attribute maximumDrillAspect : Real = 8;
        attribute viaKind : String = "NORMAL";
        attribute topIndex : Integer = 1;
        attribute bottomIndex : Integer = 2;
        attribute firstInternal : Integer = 15;
        attribute firstCore : Integer = 361;
        attribute driveIntoPlane : Integer = 185;
        attribute transverseCost : Integer = 14;
        attribute obliqueCost : Integer = 3;
        attribute outsidePenalty : Integer = 0;
        attribute internalPenalty : Integer = 1;
        attribute balanceAllowance : Integer = 6;
        attribute verifyTolerance : LengthValue = 0.0001 [mm];
    }
    part build2[1] {
        attribute copperCount : Integer = 2;
        part sheet1[1] {
            attribute thicknessMm : LengthValue = 1.51 [mm];
        }
    }
    part build4[1] {
        attribute copperCount : Integer = 4;
        part sheet1[1] {
            attribute thicknessMm : LengthValue = 0.175 [mm];
        }
        part sheet2[1] {
            attribute thicknessMm : LengthValue = 1.125 [mm];
        }
        part sheet3[1] {
            attribute thicknessMm : LengthValue = 0.175 [mm];
        }
    }
    part build6[1] {
        attribute copperCount : Integer = 6;
        part sheet1[1] {
            attribute thicknessMm : LengthValue = 0.16 [mm];
        }
        part sheet2[1] {
            attribute thicknessMm : LengthValue = 0.24 [mm];
        }
        part sheet3[1] {
            attribute thicknessMm : LengthValue = 0.64 [mm];
        }
        part sheet4[1] {
            attribute thicknessMm : LengthValue = 0.24 [mm];
        }
        part sheet5[1] {
            attribute thicknessMm : LengthValue = 0.16 [mm];
        }
    }
    part build8[1] {
        attribute copperCount : Integer = 8;
        part sheet1[1] {
            attribute thicknessMm : LengthValue = 0.125 [mm];
        }
        part sheet2[1] {
            attribute thicknessMm : LengthValue = 0.19 [mm];
        }
        part sheet3[1] {
            attribute thicknessMm : LengthValue = 0.2 [mm];
        }
        part sheet4[1] {
            attribute thicknessMm : LengthValue = 0.375 [mm];
        }
        part sheet5[1] {
            attribute thicknessMm : LengthValue = 0.2 [mm];
        }
        part sheet6[1] {
            attribute thicknessMm : LengthValue = 0.19 [mm];
        }
        part sheet7[1] {
            attribute thicknessMm : LengthValue = 0.125 [mm];
        }
    }
    part profileS2[1] {
        attribute profileCode : String = "S2";
        attribute stackName : String = "2 层 · 信号布线";
        attribute roleDescription : String = "全部为可布信号层";
        attribute buildKey : String = "build2";
        attribute planeCount : Integer = 0;
        part foil1[1] {
            attribute slotNumber : Integer = 1;
            attribute editorId : Integer = 1;
            attribute preferredAxis : String = "any";
            attribute continuousFill : Boolean = false;
        }
        part foil2[1] {
            attribute slotNumber : Integer = 2;
            attribute editorId : Integer = 2;
            attribute preferredAxis : String = "any";
            attribute continuousFill : Boolean = false;
        }
    }
    part profileS4[1] {
        attribute profileCode : String = "S4";
        attribute stackName : String = "4 层 · 信号布线";
        attribute roleDescription : String = "全部为可布信号层";
        attribute buildKey : String = "build4";
        attribute planeCount : Integer = 0;
        part foil1[1] {
            attribute slotNumber : Integer = 1;
            attribute editorId : Integer = 1;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil2[1] {
            attribute slotNumber : Integer = 2;
            attribute editorId : Integer = 15;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil3[1] {
            attribute slotNumber : Integer = 3;
            attribute editorId : Integer = 16;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil4[1] {
            attribute slotNumber : Integer = 4;
            attribute editorId : Integer = 2;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
    }
    part profileS6[1] {
        attribute profileCode : String = "S6";
        attribute stackName : String = "6 层 · 信号布线";
        attribute roleDescription : String = "全部为可布信号层";
        attribute buildKey : String = "build6";
        attribute planeCount : Integer = 0;
        part foil1[1] {
            attribute slotNumber : Integer = 1;
            attribute editorId : Integer = 1;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil2[1] {
            attribute slotNumber : Integer = 2;
            attribute editorId : Integer = 15;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil3[1] {
            attribute slotNumber : Integer = 3;
            attribute editorId : Integer = 16;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil4[1] {
            attribute slotNumber : Integer = 4;
            attribute editorId : Integer = 17;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil5[1] {
            attribute slotNumber : Integer = 5;
            attribute editorId : Integer = 18;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil6[1] {
            attribute slotNumber : Integer = 6;
            attribute editorId : Integer = 2;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
    }
    part profileS8[1] {
        attribute profileCode : String = "S8";
        attribute stackName : String = "8 层 · 信号布线";
        attribute roleDescription : String = "全部为可布信号层";
        attribute buildKey : String = "build8";
        attribute planeCount : Integer = 0;
        part foil1[1] {
            attribute slotNumber : Integer = 1;
            attribute editorId : Integer = 1;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil2[1] {
            attribute slotNumber : Integer = 2;
            attribute editorId : Integer = 15;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil3[1] {
            attribute slotNumber : Integer = 3;
            attribute editorId : Integer = 16;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil4[1] {
            attribute slotNumber : Integer = 4;
            attribute editorId : Integer = 17;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil5[1] {
            attribute slotNumber : Integer = 5;
            attribute editorId : Integer = 18;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil6[1] {
            attribute slotNumber : Integer = 6;
            attribute editorId : Integer = 19;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil7[1] {
            attribute slotNumber : Integer = 7;
            attribute editorId : Integer = 20;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil8[1] {
            attribute slotNumber : Integer = 8;
            attribute editorId : Integer = 2;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
    }
    part profileG4[1] {
        attribute profileCode : String = "G4";
        attribute stackName : String = "4 层 · 带地平面";
        attribute roleDescription : String = "第 2 铜层用于地网和整面铺铜";
        attribute buildKey : String = "build4";
        attribute planeCount : Integer = 1;
        part foil1[1] {
            attribute slotNumber : Integer = 1;
            attribute editorId : Integer = 1;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil2[1] {
            attribute slotNumber : Integer = 2;
            attribute editorId : Integer = 15;
            attribute preferredAxis : String = "any";
            attribute continuousFill : Boolean = true;
        }
        part foil3[1] {
            attribute slotNumber : Integer = 3;
            attribute editorId : Integer = 16;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil4[1] {
            attribute slotNumber : Integer = 4;
            attribute editorId : Integer = 2;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
    }
    part profileG6[1] {
        attribute profileCode : String = "G6";
        attribute stackName : String = "6 层 · 带地平面";
        attribute roleDescription : String = "第 2、5 铜层用于地网和整面铺铜";
        attribute buildKey : String = "build6";
        attribute planeCount : Integer = 2;
        part foil1[1] {
            attribute slotNumber : Integer = 1;
            attribute editorId : Integer = 1;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil2[1] {
            attribute slotNumber : Integer = 2;
            attribute editorId : Integer = 15;
            attribute preferredAxis : String = "any";
            attribute continuousFill : Boolean = true;
        }
        part foil3[1] {
            attribute slotNumber : Integer = 3;
            attribute editorId : Integer = 16;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil4[1] {
            attribute slotNumber : Integer = 4;
            attribute editorId : Integer = 17;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil5[1] {
            attribute slotNumber : Integer = 5;
            attribute editorId : Integer = 18;
            attribute preferredAxis : String = "any";
            attribute continuousFill : Boolean = true;
        }
        part foil6[1] {
            attribute slotNumber : Integer = 6;
            attribute editorId : Integer = 2;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
    }
    part profileG8[1] {
        attribute profileCode : String = "G8";
        attribute stackName : String = "8 层 · 带地平面";
        attribute roleDescription : String = "第 2、7 铜层用于地网和整面铺铜";
        attribute buildKey : String = "build8";
        attribute planeCount : Integer = 2;
        part foil1[1] {
            attribute slotNumber : Integer = 1;
            attribute editorId : Integer = 1;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil2[1] {
            attribute slotNumber : Integer = 2;
            attribute editorId : Integer = 15;
            attribute preferredAxis : String = "any";
            attribute continuousFill : Boolean = true;
        }
        part foil3[1] {
            attribute slotNumber : Integer = 3;
            attribute editorId : Integer = 16;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil4[1] {
            attribute slotNumber : Integer = 4;
            attribute editorId : Integer = 17;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil5[1] {
            attribute slotNumber : Integer = 5;
            attribute editorId : Integer = 18;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil6[1] {
            attribute slotNumber : Integer = 6;
            attribute editorId : Integer = 19;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil7[1] {
            attribute slotNumber : Integer = 7;
            attribute editorId : Integer = 20;
            attribute preferredAxis : String = "any";
            attribute continuousFill : Boolean = true;
        }
        part foil8[1] {
            attribute slotNumber : Integer = 8;
            attribute editorId : Integer = 2;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
    }
    // 对称实验介质，十层和十二层均为求解试验输入。两层外铜、各内铜和双面覆盖均计入标称厚度。
    part build10[1] {
        attribute copperCount : Integer = 10;
        part sheet1[1] {
            attribute thicknessMm : LengthValue = 0.11 [mm];
        }
        part sheet2[1] {
            attribute thicknessMm : LengthValue = 0.18 [mm];
        }
        part sheet3[1] {
            attribute thicknessMm : LengthValue = 0.12 [mm];
        }
        part sheet4[1] {
            attribute thicknessMm : LengthValue = 0.17 [mm];
        }
        part sheet5[1] {
            attribute thicknessMm : LengthValue = 0.21 [mm];
        }
        part sheet6[1] {
            attribute thicknessMm : LengthValue = 0.17 [mm];
        }
        part sheet7[1] {
            attribute thicknessMm : LengthValue = 0.12 [mm];
        }
        part sheet8[1] {
            attribute thicknessMm : LengthValue = 0.18 [mm];
        }
        part sheet9[1] {
            attribute thicknessMm : LengthValue = 0.11 [mm];
        }
    }
    part build12[1] {
        attribute copperCount : Integer = 12;
        part sheet1[1] {
            attribute thicknessMm : LengthValue = 0.095 [mm];
        }
        part sheet2[1] {
            attribute thicknessMm : LengthValue = 0.13 [mm];
        }
        part sheet3[1] {
            attribute thicknessMm : LengthValue = 0.105 [mm];
        }
        part sheet4[1] {
            attribute thicknessMm : LengthValue = 0.145 [mm];
        }
        part sheet5[1] {
            attribute thicknessMm : LengthValue = 0.11 [mm];
        }
        part sheet6[1] {
            attribute thicknessMm : LengthValue = 0.165 [mm];
        }
        part sheet7[1] {
            attribute thicknessMm : LengthValue = 0.11 [mm];
        }
        part sheet8[1] {
            attribute thicknessMm : LengthValue = 0.145 [mm];
        }
        part sheet9[1] {
            attribute thicknessMm : LengthValue = 0.105 [mm];
        }
        part sheet10[1] {
            attribute thicknessMm : LengthValue = 0.13 [mm];
        }
        part sheet11[1] {
            attribute thicknessMm : LengthValue = 0.095 [mm];
        }
    }
    part profileS10[1] {
        attribute profileCode : String = "S10";
        attribute stackName : String = "10 层 · 信号布线";
        attribute roleDescription : String = "全部为可布信号层";
        attribute buildKey : String = "build10";
        attribute planeCount : Integer = 0;
        part foil1[1] {
            attribute slotNumber : Integer = 1;
            attribute editorId : Integer = 1;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil2[1] {
            attribute slotNumber : Integer = 2;
            attribute editorId : Integer = 15;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil3[1] {
            attribute slotNumber : Integer = 3;
            attribute editorId : Integer = 16;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil4[1] {
            attribute slotNumber : Integer = 4;
            attribute editorId : Integer = 17;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil5[1] {
            attribute slotNumber : Integer = 5;
            attribute editorId : Integer = 18;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil6[1] {
            attribute slotNumber : Integer = 6;
            attribute editorId : Integer = 19;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil7[1] {
            attribute slotNumber : Integer = 7;
            attribute editorId : Integer = 20;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil8[1] {
            attribute slotNumber : Integer = 8;
            attribute editorId : Integer = 21;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil9[1] {
            attribute slotNumber : Integer = 9;
            attribute editorId : Integer = 22;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil10[1] {
            attribute slotNumber : Integer = 10;
            attribute editorId : Integer = 2;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
    }
    part profileS12[1] {
        attribute profileCode : String = "S12";
        attribute stackName : String = "12 层 · 信号布线";
        attribute roleDescription : String = "全部为可布信号层";
        attribute buildKey : String = "build12";
        attribute planeCount : Integer = 0;
        part foil1[1] {
            attribute slotNumber : Integer = 1;
            attribute editorId : Integer = 1;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil2[1] {
            attribute slotNumber : Integer = 2;
            attribute editorId : Integer = 15;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil3[1] {
            attribute slotNumber : Integer = 3;
            attribute editorId : Integer = 16;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil4[1] {
            attribute slotNumber : Integer = 4;
            attribute editorId : Integer = 17;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil5[1] {
            attribute slotNumber : Integer = 5;
            attribute editorId : Integer = 18;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil6[1] {
            attribute slotNumber : Integer = 6;
            attribute editorId : Integer = 19;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil7[1] {
            attribute slotNumber : Integer = 7;
            attribute editorId : Integer = 20;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil8[1] {
            attribute slotNumber : Integer = 8;
            attribute editorId : Integer = 21;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil9[1] {
            attribute slotNumber : Integer = 9;
            attribute editorId : Integer = 22;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil10[1] {
            attribute slotNumber : Integer = 10;
            attribute editorId : Integer = 23;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil11[1] {
            attribute slotNumber : Integer = 11;
            attribute editorId : Integer = 24;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil12[1] {
            attribute slotNumber : Integer = 12;
            attribute editorId : Integer = 2;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
    }
    part profileG10[1] {
        attribute profileCode : String = "G10";
        attribute stackName : String = "10 层 · 带地平面";
        attribute roleDescription : String = "第 2、9 铜层用于地网和整面铺铜";
        attribute buildKey : String = "build10";
        attribute planeCount : Integer = 2;
        part foil1[1] {
            attribute slotNumber : Integer = 1;
            attribute editorId : Integer = 1;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil2[1] {
            attribute slotNumber : Integer = 2;
            attribute editorId : Integer = 15;
            attribute preferredAxis : String = "any";
            attribute continuousFill : Boolean = true;
        }
        part foil3[1] {
            attribute slotNumber : Integer = 3;
            attribute editorId : Integer = 16;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil4[1] {
            attribute slotNumber : Integer = 4;
            attribute editorId : Integer = 17;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil5[1] {
            attribute slotNumber : Integer = 5;
            attribute editorId : Integer = 18;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil6[1] {
            attribute slotNumber : Integer = 6;
            attribute editorId : Integer = 19;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil7[1] {
            attribute slotNumber : Integer = 7;
            attribute editorId : Integer = 20;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil8[1] {
            attribute slotNumber : Integer = 8;
            attribute editorId : Integer = 21;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil9[1] {
            attribute slotNumber : Integer = 9;
            attribute editorId : Integer = 22;
            attribute preferredAxis : String = "any";
            attribute continuousFill : Boolean = true;
        }
        part foil10[1] {
            attribute slotNumber : Integer = 10;
            attribute editorId : Integer = 2;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
    }
    part profileG12[1] {
        attribute profileCode : String = "G12";
        attribute stackName : String = "12 层 · 带地平面";
        attribute roleDescription : String = "第 2、5、8、11 铜层用于地网和整面铺铜";
        attribute buildKey : String = "build12";
        attribute planeCount : Integer = 4;
        part foil1[1] {
            attribute slotNumber : Integer = 1;
            attribute editorId : Integer = 1;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil2[1] {
            attribute slotNumber : Integer = 2;
            attribute editorId : Integer = 15;
            attribute preferredAxis : String = "any";
            attribute continuousFill : Boolean = true;
        }
        part foil3[1] {
            attribute slotNumber : Integer = 3;
            attribute editorId : Integer = 16;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil4[1] {
            attribute slotNumber : Integer = 4;
            attribute editorId : Integer = 17;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil5[1] {
            attribute slotNumber : Integer = 5;
            attribute editorId : Integer = 18;
            attribute preferredAxis : String = "any";
            attribute continuousFill : Boolean = true;
        }
        part foil6[1] {
            attribute slotNumber : Integer = 6;
            attribute editorId : Integer = 19;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil7[1] {
            attribute slotNumber : Integer = 7;
            attribute editorId : Integer = 20;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil8[1] {
            attribute slotNumber : Integer = 8;
            attribute editorId : Integer = 21;
            attribute preferredAxis : String = "any";
            attribute continuousFill : Boolean = true;
        }
        part foil9[1] {
            attribute slotNumber : Integer = 9;
            attribute editorId : Integer = 22;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
        part foil10[1] {
            attribute slotNumber : Integer = 10;
            attribute editorId : Integer = 23;
            attribute preferredAxis : String = "horizontal";
            attribute continuousFill : Boolean = false;
        }
        part foil11[1] {
            attribute slotNumber : Integer = 11;
            attribute editorId : Integer = 24;
            attribute preferredAxis : String = "any";
            attribute continuousFill : Boolean = true;
        }
        part foil12[1] {
            attribute slotNumber : Integer = 12;
            attribute editorId : Integer = 2;
            attribute preferredAxis : String = "vertical";
            attribute continuousFill : Boolean = false;
        }
    }
    constraint def HeightRange {
        in observedMm : Real;
        in specifiedMm : Real;
        in toleranceMm : Real;
        observedMm >= specifiedMm - toleranceMm and observedMm <= specifiedMm + toleranceMm
    }
    constraint def DrillLimit {
        in boardThickness : Real;
        in holeDiameter : Real;
        in maxRatio : Real;
        holeDiameter > 0 and boardThickness <= holeDiameter * maxRatio
    }
    constraint def StackMatches {
        in requested : Integer;
        in realized : Integer;
        in missingOrExtraLayers : Integer;
        in wrongMaterialCount : Integer;
        requested == realized and missingOrExtraLayers == 0 and wrongMaterialCount == 0
    }
    constraint def ValidPath {
        in missingLayers : Integer;
        in restrictedSignals : Integer;
        in badBarrels : Integer;
        missingLayers == 0 and restrictedSignals == 0 and badBarrels == 0
    }
    constraint def SolidPlane {
        in measuredRatio : Real;
        in lowerRatio : Real;
        in wrongConductors : Integer;
        in knownConnections : Integer;
        in missedConnections : Integer;
        measuredRatio >= lowerRatio and measuredRatio <= 1 and wrongConductors == 0 and knownConnections > 0 and missedConnections == 0
    }
    calc def ThicknessBudget {
        in maskPair : Real;
        in outerPair : Real;
        in interiorFoil : Real;
        in middleCount : Integer;
        in coreSum : Real;
        return : Real;
        maskPair + outerPair + interiorFoil * middleCount + coreSum
    }
}
