package Components {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;
    // 器件类型、端子顺序、接线策略和行为模型引用。供电范围是当前实验支持区间。
    part device_R0805[1] {
        attribute deviceKey : String = "R0805";
        attribute designator : String = "R";
        attribute landPattern : String = "0805";
        attribute symbolKind : String = "resistor";
        attribute useNote : String = "电阻，值为欧姆";
        attribute behavior : String = "linearElement";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "p";
        }
    }
    part device_C0805[1] {
        attribute deviceKey : String = "C0805";
        attribute designator : String = "C";
        attribute landPattern : String = "0805";
        attribute symbolKind : String = "capacitor";
        attribute useNote : String = "无极性电容，值为法拉";
        attribute behavior : String = "linearElement";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "p";
        }
    }
    part device_L0805[1] {
        attribute deviceKey : String = "L0805";
        attribute designator : String = "L";
        attribute landPattern : String = "0805";
        attribute symbolKind : String = "inductor";
        attribute useNote : String = "电感，值为亨利";
        attribute behavior : String = "linearElement";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "p";
        }
    }
    part device_LED0805[1] {
        attribute deviceKey : String = "LED0805";
        attribute designator : String = "D";
        attribute landPattern : String = "0805";
        attribute symbolKind : String = "led";
        attribute useNote : String = "指示灯，1 阴极 2 阳极";
        attribute behavior : String = "structural";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "K";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "A";
            attribute roleCode : String = "p";
        }
    }
    part device_R0603[1] {
        attribute deviceKey : String = "R0603";
        attribute designator : String = "R";
        attribute landPattern : String = "0603";
        attribute symbolKind : String = "resistor";
        attribute useNote : String = "电阻，值为欧姆";
        attribute behavior : String = "linearElement";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "p";
        }
    }
    part device_C0603[1] {
        attribute deviceKey : String = "C0603";
        attribute designator : String = "C";
        attribute landPattern : String = "0603";
        attribute symbolKind : String = "capacitor";
        attribute useNote : String = "无极性电容，值为法拉";
        attribute behavior : String = "linearElement";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "p";
        }
    }
    part device_L0603[1] {
        attribute deviceKey : String = "L0603";
        attribute designator : String = "L";
        attribute landPattern : String = "0603";
        attribute symbolKind : String = "inductor";
        attribute useNote : String = "电感，值为亨利";
        attribute behavior : String = "linearElement";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "p";
        }
    }
    part device_LED0603[1] {
        attribute deviceKey : String = "LED0603";
        attribute designator : String = "D";
        attribute landPattern : String = "0603";
        attribute symbolKind : String = "led";
        attribute useNote : String = "指示灯，1 阴极 2 阳极";
        attribute behavior : String = "structural";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "K";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "A";
            attribute roleCode : String = "p";
        }
    }
    part device_R1206[1] {
        attribute deviceKey : String = "R1206";
        attribute designator : String = "R";
        attribute landPattern : String = "1206";
        attribute symbolKind : String = "resistor";
        attribute useNote : String = "电阻，值为欧姆";
        attribute behavior : String = "linearElement";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "p";
        }
    }
    part device_C1206[1] {
        attribute deviceKey : String = "C1206";
        attribute designator : String = "C";
        attribute landPattern : String = "1206";
        attribute symbolKind : String = "capacitor";
        attribute useNote : String = "无极性电容，值为法拉";
        attribute behavior : String = "linearElement";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "p";
        }
    }
    part device_L1206[1] {
        attribute deviceKey : String = "L1206";
        attribute designator : String = "L";
        attribute landPattern : String = "1206";
        attribute symbolKind : String = "inductor";
        attribute useNote : String = "电感，值为亨利";
        attribute behavior : String = "linearElement";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "p";
        }
    }
    part device_LED1206[1] {
        attribute deviceKey : String = "LED1206";
        attribute designator : String = "D";
        attribute landPattern : String = "1206";
        attribute symbolKind : String = "led";
        attribute useNote : String = "指示灯，1 阴极 2 阳极";
        attribute behavior : String = "structural";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "K";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "A";
            attribute roleCode : String = "p";
        }
    }
    part device_J1[1] {
        attribute deviceKey : String = "J1";
        attribute designator : String = "J";
        attribute landPattern : String = "HDR2.54_1";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "单排接口，2.54 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
    }
    part device_J2[1] {
        attribute deviceKey : String = "J2";
        attribute designator : String = "J";
        attribute landPattern : String = "HDR2.54_2";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "单排接口，2.54 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "t";
        }
    }
    part device_J3[1] {
        attribute deviceKey : String = "J3";
        attribute designator : String = "J";
        attribute landPattern : String = "HDR2.54_3";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "单排接口，2.54 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "t";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "3";
            attribute roleCode : String = "t";
        }
    }
    part device_J4[1] {
        attribute deviceKey : String = "J4";
        attribute designator : String = "J";
        attribute landPattern : String = "HDR2.54_4";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "单排接口，2.54 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "t";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "3";
            attribute roleCode : String = "t";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "4";
            attribute roleCode : String = "t";
        }
    }
    part device_J5[1] {
        attribute deviceKey : String = "J5";
        attribute designator : String = "J";
        attribute landPattern : String = "HDR2.54_5";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "单排接口，2.54 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "t";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "3";
            attribute roleCode : String = "t";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "4";
            attribute roleCode : String = "t";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "5";
            attribute roleCode : String = "t";
        }
    }
    part device_J6[1] {
        attribute deviceKey : String = "J6";
        attribute designator : String = "J";
        attribute landPattern : String = "HDR2.54_6";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "单排接口，2.54 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "t";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "3";
            attribute roleCode : String = "t";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "4";
            attribute roleCode : String = "t";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "5";
            attribute roleCode : String = "t";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "6";
            attribute roleCode : String = "t";
        }
    }
    part device_J7[1] {
        attribute deviceKey : String = "J7";
        attribute designator : String = "J";
        attribute landPattern : String = "HDR2.54_7";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "单排接口，2.54 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "t";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "3";
            attribute roleCode : String = "t";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "4";
            attribute roleCode : String = "t";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "5";
            attribute roleCode : String = "t";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "6";
            attribute roleCode : String = "t";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "7";
            attribute roleCode : String = "t";
        }
    }
    part device_J8[1] {
        attribute deviceKey : String = "J8";
        attribute designator : String = "J";
        attribute landPattern : String = "HDR2.54_8";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "单排接口，2.54 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "t";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "3";
            attribute roleCode : String = "t";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "4";
            attribute roleCode : String = "t";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "5";
            attribute roleCode : String = "t";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "6";
            attribute roleCode : String = "t";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "7";
            attribute roleCode : String = "t";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "8";
            attribute roleCode : String = "t";
        }
    }
    part device_J9[1] {
        attribute deviceKey : String = "J9";
        attribute designator : String = "J";
        attribute landPattern : String = "HDR2.54_9";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "单排接口，2.54 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "t";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "3";
            attribute roleCode : String = "t";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "4";
            attribute roleCode : String = "t";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "5";
            attribute roleCode : String = "t";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "6";
            attribute roleCode : String = "t";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "7";
            attribute roleCode : String = "t";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "8";
            attribute roleCode : String = "t";
        }
        part contact9[1] {
            attribute pinNumber : Integer = 9;
            attribute pinLabel : String = "9";
            attribute roleCode : String = "t";
        }
    }
    part device_J10[1] {
        attribute deviceKey : String = "J10";
        attribute designator : String = "J";
        attribute landPattern : String = "HDR2.54_10";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "单排接口，2.54 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "t";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "3";
            attribute roleCode : String = "t";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "4";
            attribute roleCode : String = "t";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "5";
            attribute roleCode : String = "t";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "6";
            attribute roleCode : String = "t";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "7";
            attribute roleCode : String = "t";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "8";
            attribute roleCode : String = "t";
        }
        part contact9[1] {
            attribute pinNumber : Integer = 9;
            attribute pinLabel : String = "9";
            attribute roleCode : String = "t";
        }
        part contact10[1] {
            attribute pinNumber : Integer = 10;
            attribute pinLabel : String = "10";
            attribute roleCode : String = "t";
        }
    }
    part device_J12[1] {
        attribute deviceKey : String = "J12";
        attribute designator : String = "J";
        attribute landPattern : String = "HDR2.54_12";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "单排接口，2.54 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "t";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "3";
            attribute roleCode : String = "t";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "4";
            attribute roleCode : String = "t";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "5";
            attribute roleCode : String = "t";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "6";
            attribute roleCode : String = "t";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "7";
            attribute roleCode : String = "t";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "8";
            attribute roleCode : String = "t";
        }
        part contact9[1] {
            attribute pinNumber : Integer = 9;
            attribute pinLabel : String = "9";
            attribute roleCode : String = "t";
        }
        part contact10[1] {
            attribute pinNumber : Integer = 10;
            attribute pinLabel : String = "10";
            attribute roleCode : String = "t";
        }
        part contact11[1] {
            attribute pinNumber : Integer = 11;
            attribute pinLabel : String = "11";
            attribute roleCode : String = "t";
        }
        part contact12[1] {
            attribute pinNumber : Integer = 12;
            attribute pinLabel : String = "12";
            attribute roleCode : String = "t";
        }
    }
    part device_J16[1] {
        attribute deviceKey : String = "J16";
        attribute designator : String = "J";
        attribute landPattern : String = "HDR2.54_16";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "单排接口，2.54 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "t";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "3";
            attribute roleCode : String = "t";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "4";
            attribute roleCode : String = "t";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "5";
            attribute roleCode : String = "t";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "6";
            attribute roleCode : String = "t";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "7";
            attribute roleCode : String = "t";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "8";
            attribute roleCode : String = "t";
        }
        part contact9[1] {
            attribute pinNumber : Integer = 9;
            attribute pinLabel : String = "9";
            attribute roleCode : String = "t";
        }
        part contact10[1] {
            attribute pinNumber : Integer = 10;
            attribute pinLabel : String = "10";
            attribute roleCode : String = "t";
        }
        part contact11[1] {
            attribute pinNumber : Integer = 11;
            attribute pinLabel : String = "11";
            attribute roleCode : String = "t";
        }
        part contact12[1] {
            attribute pinNumber : Integer = 12;
            attribute pinLabel : String = "12";
            attribute roleCode : String = "t";
        }
        part contact13[1] {
            attribute pinNumber : Integer = 13;
            attribute pinLabel : String = "13";
            attribute roleCode : String = "t";
        }
        part contact14[1] {
            attribute pinNumber : Integer = 14;
            attribute pinLabel : String = "14";
            attribute roleCode : String = "t";
        }
        part contact15[1] {
            attribute pinNumber : Integer = 15;
            attribute pinLabel : String = "15";
            attribute roleCode : String = "t";
        }
        part contact16[1] {
            attribute pinNumber : Integer = 16;
            attribute pinLabel : String = "16";
            attribute roleCode : String = "t";
        }
    }
    part device_TERM2[1] {
        attribute deviceKey : String = "TERM2";
        attribute designator : String = "J";
        attribute landPattern : String = "TERM5.08_2";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "接线端子，5.08 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "t";
        }
    }
    part device_TERM4[1] {
        attribute deviceKey : String = "TERM4";
        attribute designator : String = "J";
        attribute landPattern : String = "TERM5.08_4";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "接线端子，5.08 毫米";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "2";
            attribute roleCode : String = "t";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "3";
            attribute roleCode : String = "t";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "4";
            attribute roleCode : String = "t";
        }
    }
    part device_TP[1] {
        attribute deviceKey : String = "TP";
        attribute designator : String = "TP";
        attribute landPattern : String = "HDR2.54_1";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "单针测试点";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1";
            attribute roleCode : String = "t";
        }
    }
    part device_D0805[1] {
        attribute deviceKey : String = "D0805";
        attribute designator : String = "D";
        attribute landPattern : String = "0805";
        attribute symbolKind : String = "diode";
        attribute useNote : String = "二极管，须匹配焊盘";
        attribute behavior : String = "structural";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "K";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "A";
            attribute roleCode : String = "p";
        }
    }
    part device_SMB[1] {
        attribute deviceKey : String = "SMB";
        attribute designator : String = "D";
        attribute landPattern : String = "SMB";
        attribute symbolKind : String = "diode";
        attribute useNote : String = "二极管";
        attribute behavior : String = "structural";
        attribute checkIdentity : Boolean = false;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "K";
            attribute roleCode : String = "p";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "A";
            attribute roleCode : String = "p";
        }
    }
    part device_AO3400A[1] {
        attribute deviceKey : String = "AO3400A";
        attribute designator : String = "Q";
        attribute landPattern : String = "SOT23";
        attribute symbolKind : String = "mos";
        attribute useNote : String = "N 沟道开关";
        attribute behavior : String = "structural";
        attribute checkIdentity : Boolean = true;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "G";
            attribute roleCode : String = "i";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "S";
            attribute roleCode : String = "p";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "D";
            attribute roleCode : String = "p";
        }
    }
    part device_SN74HC00[1] {
        attribute deviceKey : String = "SN74HC00";
        attribute designator : String = "U";
        attribute landPattern : String = "SOIC14";
        attribute symbolKind : String = "box";
        attribute useNote : String = "四组二输入与非门";
        attribute lowSupply : ElectricPotentialValue = 2 [V];
        attribute highSupply : ElectricPotentialValue = 6 [V];
        attribute behavior : String = "booleanGate";
        attribute profileKey : String = "negatedAnd";
        attribute referenceLink : String = "https://www.ti.com/lit/ds/symlink/sn74hc00.pdf";
        part gate1[1] {
            attribute firstPin : Integer = 1;
            attribute secondPin : Integer = 2;
            attribute outputPin : Integer = 3;
        }
        part gate2[1] {
            attribute firstPin : Integer = 4;
            attribute secondPin : Integer = 5;
            attribute outputPin : Integer = 6;
        }
        part gate3[1] {
            attribute firstPin : Integer = 9;
            attribute secondPin : Integer = 10;
            attribute outputPin : Integer = 8;
        }
        part gate4[1] {
            attribute firstPin : Integer = 12;
            attribute secondPin : Integer = 13;
            attribute outputPin : Integer = 11;
        }
        attribute checkIdentity : Boolean = true;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1A";
            attribute roleCode : String = "i";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "1B";
            attribute roleCode : String = "i";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "1Y";
            attribute roleCode : String = "o";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "2A";
            attribute roleCode : String = "i";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "2B";
            attribute roleCode : String = "i";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "2Y";
            attribute roleCode : String = "o";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "GND";
            attribute roleCode : String = "g";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "3Y";
            attribute roleCode : String = "o";
        }
        part contact9[1] {
            attribute pinNumber : Integer = 9;
            attribute pinLabel : String = "3A";
            attribute roleCode : String = "i";
        }
        part contact10[1] {
            attribute pinNumber : Integer = 10;
            attribute pinLabel : String = "3B";
            attribute roleCode : String = "i";
        }
        part contact11[1] {
            attribute pinNumber : Integer = 11;
            attribute pinLabel : String = "4Y";
            attribute roleCode : String = "o";
        }
        part contact12[1] {
            attribute pinNumber : Integer = 12;
            attribute pinLabel : String = "4A";
            attribute roleCode : String = "i";
        }
        part contact13[1] {
            attribute pinNumber : Integer = 13;
            attribute pinLabel : String = "4B";
            attribute roleCode : String = "i";
        }
        part contact14[1] {
            attribute pinNumber : Integer = 14;
            attribute pinLabel : String = "VCC";
            attribute roleCode : String = "v";
        }
    }
    part device_SN74HC14[1] {
        attribute deviceKey : String = "SN74HC14";
        attribute designator : String = "U";
        attribute landPattern : String = "SOIC14";
        attribute symbolKind : String = "box";
        attribute useNote : String = "六路施密特反相器";
        attribute lowSupply : ElectricPotentialValue = 2 [V];
        attribute highSupply : ElectricPotentialValue = 6 [V];
        attribute behavior : String = "booleanGate";
        attribute profileKey : String = "negatedAnd";
        attribute referenceLink : String = "https://www.ti.com/lit/ds/symlink/sn74hc14.pdf";
        part gate1[1] {
            attribute firstPin : Integer = 1;
            attribute secondPin : Integer = 1;
            attribute outputPin : Integer = 2;
        }
        part gate2[1] {
            attribute firstPin : Integer = 3;
            attribute secondPin : Integer = 3;
            attribute outputPin : Integer = 4;
        }
        part gate3[1] {
            attribute firstPin : Integer = 5;
            attribute secondPin : Integer = 5;
            attribute outputPin : Integer = 6;
        }
        part gate4[1] {
            attribute firstPin : Integer = 9;
            attribute secondPin : Integer = 9;
            attribute outputPin : Integer = 8;
        }
        part gate5[1] {
            attribute firstPin : Integer = 11;
            attribute secondPin : Integer = 11;
            attribute outputPin : Integer = 10;
        }
        part gate6[1] {
            attribute firstPin : Integer = 13;
            attribute secondPin : Integer = 13;
            attribute outputPin : Integer = 12;
        }
        attribute checkIdentity : Boolean = true;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1A";
            attribute roleCode : String = "i";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "1Y";
            attribute roleCode : String = "o";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "2A";
            attribute roleCode : String = "i";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "2Y";
            attribute roleCode : String = "o";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "3A";
            attribute roleCode : String = "i";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "3Y";
            attribute roleCode : String = "o";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "GND";
            attribute roleCode : String = "g";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "4Y";
            attribute roleCode : String = "o";
        }
        part contact9[1] {
            attribute pinNumber : Integer = 9;
            attribute pinLabel : String = "4A";
            attribute roleCode : String = "i";
        }
        part contact10[1] {
            attribute pinNumber : Integer = 10;
            attribute pinLabel : String = "5Y";
            attribute roleCode : String = "o";
        }
        part contact11[1] {
            attribute pinNumber : Integer = 11;
            attribute pinLabel : String = "5A";
            attribute roleCode : String = "i";
        }
        part contact12[1] {
            attribute pinNumber : Integer = 12;
            attribute pinLabel : String = "6Y";
            attribute roleCode : String = "o";
        }
        part contact13[1] {
            attribute pinNumber : Integer = 13;
            attribute pinLabel : String = "6A";
            attribute roleCode : String = "i";
        }
        part contact14[1] {
            attribute pinNumber : Integer = 14;
            attribute pinLabel : String = "VCC";
            attribute roleCode : String = "v";
        }
    }
    part device_TLV9002[1] {
        attribute deviceKey : String = "TLV9002";
        attribute designator : String = "U";
        attribute landPattern : String = "SOIC8";
        attribute symbolKind : String = "box";
        attribute useNote : String = "双运算放大器";
        attribute lowSupply : ElectricPotentialValue = 1.8 [V];
        attribute highSupply : ElectricPotentialValue = 5.5 [V];
        attribute behavior : String = "linearStage";
        attribute profileKey : String = "singlePole";
        part stage1[1] {
            attribute outputPin : Integer = 1;
            attribute minusPin : Integer = 2;
            attribute plusPin : Integer = 3;
        }
        part stage2[1] {
            attribute outputPin : Integer = 7;
            attribute minusPin : Integer = 6;
            attribute plusPin : Integer = 5;
        }
        attribute checkIdentity : Boolean = true;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "OUTA";
            attribute roleCode : String = "o";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "INA-";
            attribute roleCode : String = "i";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "INA+";
            attribute roleCode : String = "i";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "V-";
            attribute roleCode : String = "g";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "INB+";
            attribute roleCode : String = "i";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "INB-";
            attribute roleCode : String = "i";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "OUTB";
            attribute roleCode : String = "o";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "V+";
            attribute roleCode : String = "v";
        }
    }
    part device_LM393B[1] {
        attribute deviceKey : String = "LM393B";
        attribute designator : String = "U";
        attribute landPattern : String = "SOIC8";
        attribute symbolKind : String = "box";
        attribute useNote : String = "双比较器，集电极开路";
        attribute lowSupply : ElectricPotentialValue = 2 [V];
        attribute highSupply : ElectricPotentialValue = 36 [V];
        attribute behavior : String = "switchCompare";
        attribute profileKey : String = "openSwitch";
        part stage1[1] {
            attribute outputPin : Integer = 1;
            attribute minusPin : Integer = 2;
            attribute plusPin : Integer = 3;
        }
        part stage2[1] {
            attribute outputPin : Integer = 7;
            attribute minusPin : Integer = 6;
            attribute plusPin : Integer = 5;
        }
        attribute checkIdentity : Boolean = true;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "OUTA";
            attribute roleCode : String = "d";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "INA-";
            attribute roleCode : String = "i";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "INA+";
            attribute roleCode : String = "i";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "GND";
            attribute roleCode : String = "g";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "INB+";
            attribute roleCode : String = "i";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "INB-";
            attribute roleCode : String = "i";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "OUTB";
            attribute roleCode : String = "d";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "VCC";
            attribute roleCode : String = "v";
        }
    }
    part device_LMV358[1] {
        attribute deviceKey : String = "LMV358";
        attribute designator : String = "U";
        attribute landPattern : String = "SOIC8";
        attribute symbolKind : String = "box";
        attribute useNote : String = "双运算放大器，适合低压信号调理，注意输入共模和输出摆幅";
        attribute lowSupply : ElectricPotentialValue = 2.7 [V];
        attribute highSupply : ElectricPotentialValue = 5.5 [V];
        attribute behavior : String = "linearStage";
        attribute profileKey : String = "singlePole";
        part stage1[1] {
            attribute outputPin : Integer = 1;
            attribute minusPin : Integer = 2;
            attribute plusPin : Integer = 3;
        }
        part stage2[1] {
            attribute outputPin : Integer = 7;
            attribute minusPin : Integer = 6;
            attribute plusPin : Integer = 5;
        }
        attribute checkIdentity : Boolean = true;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "OUTA";
            attribute roleCode : String = "o";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "INA-";
            attribute roleCode : String = "i";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "INA+";
            attribute roleCode : String = "i";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "GND";
            attribute roleCode : String = "g";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "INB+";
            attribute roleCode : String = "i";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "INB-";
            attribute roleCode : String = "i";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "OUTB";
            attribute roleCode : String = "o";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "VCC";
            attribute roleCode : String = "v";
        }
    }
    part device_AS5600[1] {
        attribute deviceKey : String = "AS5600";
        attribute designator : String = "U";
        attribute landPattern : String = "SOIC8";
        attribute symbolKind : String = "box";
        attribute useNote : String = "磁式角度传感器。仅支持 3.3 伏读角模式，两个供电脚都接 3.3 伏，PGO 内置上拉可悬空，SDA 和 SCL 分别外接上拉，DIR 电平固定，传感器中心对准轴心。";
        attribute lowSupply : ElectricPotentialValue = 3 [V];
        attribute highSupply : ElectricPotentialValue = 3.6 [V];
        attribute behavior : String = "angleWord";
        attribute profileKey : String = "positionWord";
        attribute protocolKey : String = "standardMode";
        attribute defaultLoad : CapacitanceValue = 0.0000000002 [F];
        attribute fixedAddress : Integer = 54;
        attribute orientationPin : Integer = 8;
        attribute tieSupplyPins : Boolean = true;
        attribute centerOnShaft : Boolean = true;
        attribute checkIdentity : Boolean = true;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "VDD5V";
            attribute roleCode : String = "v";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "VDD3V3";
            attribute roleCode : String = "v";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "OUT";
            attribute roleCode : String = "o";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "GND";
            attribute roleCode : String = "g";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "PGO";
            attribute roleCode : String = "u";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "SDA";
            attribute roleCode : String = "b";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "SCL";
            attribute roleCode : String = "b";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "DIR";
            attribute roleCode : String = "i";
        }
    }
    part device_ADS1015[1] {
        attribute deviceKey : String = "ADS1015";
        attribute designator : String = "U";
        attribute landPattern : String = "DGS10";
        attribute symbolKind : String = "box";
        attribute useNote : String = "四路模拟采集，ADDR 指定地址，ALERT_RDY 闲置可空，SDA 和 SCL 各自需要上拉。外部控制器配置工作范围和采样率。";
        attribute lowSupply : ElectricPotentialValue = 2 [V];
        attribute highSupply : ElectricPotentialValue = 5.5 [V];
        attribute behavior : String = "sampleBank";
        attribute profileKey : String = "fourInput";
        attribute referenceLink : String = "https://www.ti.com/lit/ds/symlink/ads1015.pdf";
        attribute protocolKey : String = "fastMode";
        attribute defaultLoad : CapacitanceValue = 0.00000000007 [F];
        attribute addressPin : Integer = 1;
        part choice1[1] {
            attribute strapPin : Integer = 3;
            attribute sevenBitAddress : Integer = 72;
        }
        part choice2[1] {
            attribute strapPin : Integer = 8;
            attribute sevenBitAddress : Integer = 73;
        }
        part choice3[1] {
            attribute strapPin : Integer = 9;
            attribute sevenBitAddress : Integer = 74;
        }
        part choice4[1] {
            attribute strapPin : Integer = 10;
            attribute sevenBitAddress : Integer = 75;
        }
        part channel1[1] {
            attribute inputPin : Integer = 4;
        }
        part channel2[1] {
            attribute inputPin : Integer = 5;
        }
        part channel3[1] {
            attribute inputPin : Integer = 6;
        }
        part channel4[1] {
            attribute inputPin : Integer = 7;
        }
        attribute checkIdentity : Boolean = true;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "ADDR";
            attribute roleCode : String = "i";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "ALERT_RDY";
            attribute roleCode : String = "d";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "GND";
            attribute roleCode : String = "g";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "AIN0";
            attribute roleCode : String = "i";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "AIN1";
            attribute roleCode : String = "i";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "AIN2";
            attribute roleCode : String = "i";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "AIN3";
            attribute roleCode : String = "i";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "VDD";
            attribute roleCode : String = "v";
        }
        part contact9[1] {
            attribute pinNumber : Integer = 9;
            attribute pinLabel : String = "SDA";
            attribute roleCode : String = "b";
        }
        part contact10[1] {
            attribute pinNumber : Integer = 10;
            attribute pinLabel : String = "SCL";
            attribute roleCode : String = "b";
        }
    }
    part device_SN74HC08[1] {
        attribute deviceKey : String = "SN74HC08";
        attribute designator : String = "U";
        attribute landPattern : String = "SOIC14";
        attribute symbolKind : String = "box";
        attribute useNote : String = "四组二输入与门，稳态逻辑试验";
        attribute lowSupply : ElectricPotentialValue = 2 [V];
        attribute highSupply : ElectricPotentialValue = 6 [V];
        attribute behavior : String = "booleanGate";
        attribute profileKey : String = "conjunction";
        attribute referenceLink : String = "https://www.ti.com/lit/ds/symlink/sn74hc08.pdf";
        part gate1[1] {
            attribute firstPin : Integer = 1;
            attribute secondPin : Integer = 2;
            attribute outputPin : Integer = 3;
        }
        part gate2[1] {
            attribute firstPin : Integer = 4;
            attribute secondPin : Integer = 5;
            attribute outputPin : Integer = 6;
        }
        part gate3[1] {
            attribute firstPin : Integer = 9;
            attribute secondPin : Integer = 10;
            attribute outputPin : Integer = 8;
        }
        part gate4[1] {
            attribute firstPin : Integer = 12;
            attribute secondPin : Integer = 13;
            attribute outputPin : Integer = 11;
        }
        attribute checkIdentity : Boolean = true;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1A";
            attribute roleCode : String = "i";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "1B";
            attribute roleCode : String = "i";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "1Y";
            attribute roleCode : String = "o";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "2A";
            attribute roleCode : String = "i";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "2B";
            attribute roleCode : String = "i";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "2Y";
            attribute roleCode : String = "o";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "GND";
            attribute roleCode : String = "g";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "3Y";
            attribute roleCode : String = "o";
        }
        part contact9[1] {
            attribute pinNumber : Integer = 9;
            attribute pinLabel : String = "3A";
            attribute roleCode : String = "i";
        }
        part contact10[1] {
            attribute pinNumber : Integer = 10;
            attribute pinLabel : String = "3B";
            attribute roleCode : String = "i";
        }
        part contact11[1] {
            attribute pinNumber : Integer = 11;
            attribute pinLabel : String = "4Y";
            attribute roleCode : String = "o";
        }
        part contact12[1] {
            attribute pinNumber : Integer = 12;
            attribute pinLabel : String = "4A";
            attribute roleCode : String = "i";
        }
        part contact13[1] {
            attribute pinNumber : Integer = 13;
            attribute pinLabel : String = "4B";
            attribute roleCode : String = "i";
        }
        part contact14[1] {
            attribute pinNumber : Integer = 14;
            attribute pinLabel : String = "VCC";
            attribute roleCode : String = "v";
        }
    }
    part device_SN74HC32[1] {
        attribute deviceKey : String = "SN74HC32";
        attribute designator : String = "U";
        attribute landPattern : String = "SOIC14";
        attribute symbolKind : String = "box";
        attribute useNote : String = "四组二输入或门，稳态逻辑试验";
        attribute lowSupply : ElectricPotentialValue = 2 [V];
        attribute highSupply : ElectricPotentialValue = 6 [V];
        attribute behavior : String = "booleanGate";
        attribute profileKey : String = "disjunction";
        attribute referenceLink : String = "https://www.ti.com/lit/ds/symlink/sn74hc32.pdf";
        part gate1[1] {
            attribute firstPin : Integer = 1;
            attribute secondPin : Integer = 2;
            attribute outputPin : Integer = 3;
        }
        part gate2[1] {
            attribute firstPin : Integer = 4;
            attribute secondPin : Integer = 5;
            attribute outputPin : Integer = 6;
        }
        part gate3[1] {
            attribute firstPin : Integer = 9;
            attribute secondPin : Integer = 10;
            attribute outputPin : Integer = 8;
        }
        part gate4[1] {
            attribute firstPin : Integer = 12;
            attribute secondPin : Integer = 13;
            attribute outputPin : Integer = 11;
        }
        attribute checkIdentity : Boolean = true;
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "1A";
            attribute roleCode : String = "i";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "1B";
            attribute roleCode : String = "i";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "1Y";
            attribute roleCode : String = "o";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "2A";
            attribute roleCode : String = "i";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "2B";
            attribute roleCode : String = "i";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "2Y";
            attribute roleCode : String = "o";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "GND";
            attribute roleCode : String = "g";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "3Y";
            attribute roleCode : String = "o";
        }
        part contact9[1] {
            attribute pinNumber : Integer = 9;
            attribute pinLabel : String = "3A";
            attribute roleCode : String = "i";
        }
        part contact10[1] {
            attribute pinNumber : Integer = 10;
            attribute pinLabel : String = "3B";
            attribute roleCode : String = "i";
        }
        part contact11[1] {
            attribute pinNumber : Integer = 11;
            attribute pinLabel : String = "4Y";
            attribute roleCode : String = "o";
        }
        part contact12[1] {
            attribute pinNumber : Integer = 12;
            attribute pinLabel : String = "4A";
            attribute roleCode : String = "i";
        }
        part contact13[1] {
            attribute pinNumber : Integer = 13;
            attribute pinLabel : String = "4B";
            attribute roleCode : String = "i";
        }
        part contact14[1] {
            attribute pinNumber : Integer = 14;
            attribute pinLabel : String = "VCC";
            attribute roleCode : String = "v";
        }
    }
    // 试验用球栅阵列接点。焊盘直径与间距参考 NXP AN5126 第 5 页。此处仅定义被动接点，不模拟芯片功能。
    part device_GRID100[1] {
        attribute deviceKey : String = "GRID100";
        attribute designator : String = "X";
        attribute landPattern : String = "COUPON_100_P127";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "球栅引出试片，10 × 10，仅为无源接点阵列";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        attribute matrixSide : Integer = 10;
        attribute landPitch : LengthValue = 1.27 [mm];
        attribute landDiameter : LengthValue = 0.635 [mm];
        attribute sourceNote : String = "NXP AN5126 Table 1, nominal pad and pitch reference";
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "A1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "A2";
            attribute roleCode : String = "t";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "A3";
            attribute roleCode : String = "t";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "A4";
            attribute roleCode : String = "t";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "A5";
            attribute roleCode : String = "t";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "A6";
            attribute roleCode : String = "t";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "A7";
            attribute roleCode : String = "t";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "A8";
            attribute roleCode : String = "t";
        }
        part contact9[1] {
            attribute pinNumber : Integer = 9;
            attribute pinLabel : String = "A9";
            attribute roleCode : String = "t";
        }
        part contact10[1] {
            attribute pinNumber : Integer = 10;
            attribute pinLabel : String = "A10";
            attribute roleCode : String = "t";
        }
        part contact11[1] {
            attribute pinNumber : Integer = 11;
            attribute pinLabel : String = "B1";
            attribute roleCode : String = "t";
        }
        part contact12[1] {
            attribute pinNumber : Integer = 12;
            attribute pinLabel : String = "B2";
            attribute roleCode : String = "t";
        }
        part contact13[1] {
            attribute pinNumber : Integer = 13;
            attribute pinLabel : String = "B3";
            attribute roleCode : String = "t";
        }
        part contact14[1] {
            attribute pinNumber : Integer = 14;
            attribute pinLabel : String = "B4";
            attribute roleCode : String = "t";
        }
        part contact15[1] {
            attribute pinNumber : Integer = 15;
            attribute pinLabel : String = "B5";
            attribute roleCode : String = "t";
        }
        part contact16[1] {
            attribute pinNumber : Integer = 16;
            attribute pinLabel : String = "B6";
            attribute roleCode : String = "t";
        }
        part contact17[1] {
            attribute pinNumber : Integer = 17;
            attribute pinLabel : String = "B7";
            attribute roleCode : String = "t";
        }
        part contact18[1] {
            attribute pinNumber : Integer = 18;
            attribute pinLabel : String = "B8";
            attribute roleCode : String = "t";
        }
        part contact19[1] {
            attribute pinNumber : Integer = 19;
            attribute pinLabel : String = "B9";
            attribute roleCode : String = "t";
        }
        part contact20[1] {
            attribute pinNumber : Integer = 20;
            attribute pinLabel : String = "B10";
            attribute roleCode : String = "t";
        }
        part contact21[1] {
            attribute pinNumber : Integer = 21;
            attribute pinLabel : String = "C1";
            attribute roleCode : String = "t";
        }
        part contact22[1] {
            attribute pinNumber : Integer = 22;
            attribute pinLabel : String = "C2";
            attribute roleCode : String = "t";
        }
        part contact23[1] {
            attribute pinNumber : Integer = 23;
            attribute pinLabel : String = "C3";
            attribute roleCode : String = "t";
        }
        part contact24[1] {
            attribute pinNumber : Integer = 24;
            attribute pinLabel : String = "C4";
            attribute roleCode : String = "t";
        }
        part contact25[1] {
            attribute pinNumber : Integer = 25;
            attribute pinLabel : String = "C5";
            attribute roleCode : String = "t";
        }
        part contact26[1] {
            attribute pinNumber : Integer = 26;
            attribute pinLabel : String = "C6";
            attribute roleCode : String = "t";
        }
        part contact27[1] {
            attribute pinNumber : Integer = 27;
            attribute pinLabel : String = "C7";
            attribute roleCode : String = "t";
        }
        part contact28[1] {
            attribute pinNumber : Integer = 28;
            attribute pinLabel : String = "C8";
            attribute roleCode : String = "t";
        }
        part contact29[1] {
            attribute pinNumber : Integer = 29;
            attribute pinLabel : String = "C9";
            attribute roleCode : String = "t";
        }
        part contact30[1] {
            attribute pinNumber : Integer = 30;
            attribute pinLabel : String = "C10";
            attribute roleCode : String = "t";
        }
        part contact31[1] {
            attribute pinNumber : Integer = 31;
            attribute pinLabel : String = "D1";
            attribute roleCode : String = "t";
        }
        part contact32[1] {
            attribute pinNumber : Integer = 32;
            attribute pinLabel : String = "D2";
            attribute roleCode : String = "t";
        }
        part contact33[1] {
            attribute pinNumber : Integer = 33;
            attribute pinLabel : String = "D3";
            attribute roleCode : String = "t";
        }
        part contact34[1] {
            attribute pinNumber : Integer = 34;
            attribute pinLabel : String = "D4";
            attribute roleCode : String = "t";
        }
        part contact35[1] {
            attribute pinNumber : Integer = 35;
            attribute pinLabel : String = "D5";
            attribute roleCode : String = "t";
        }
        part contact36[1] {
            attribute pinNumber : Integer = 36;
            attribute pinLabel : String = "D6";
            attribute roleCode : String = "t";
        }
        part contact37[1] {
            attribute pinNumber : Integer = 37;
            attribute pinLabel : String = "D7";
            attribute roleCode : String = "t";
        }
        part contact38[1] {
            attribute pinNumber : Integer = 38;
            attribute pinLabel : String = "D8";
            attribute roleCode : String = "t";
        }
        part contact39[1] {
            attribute pinNumber : Integer = 39;
            attribute pinLabel : String = "D9";
            attribute roleCode : String = "t";
        }
        part contact40[1] {
            attribute pinNumber : Integer = 40;
            attribute pinLabel : String = "D10";
            attribute roleCode : String = "t";
        }
        part contact41[1] {
            attribute pinNumber : Integer = 41;
            attribute pinLabel : String = "E1";
            attribute roleCode : String = "t";
        }
        part contact42[1] {
            attribute pinNumber : Integer = 42;
            attribute pinLabel : String = "E2";
            attribute roleCode : String = "t";
        }
        part contact43[1] {
            attribute pinNumber : Integer = 43;
            attribute pinLabel : String = "E3";
            attribute roleCode : String = "t";
        }
        part contact44[1] {
            attribute pinNumber : Integer = 44;
            attribute pinLabel : String = "E4";
            attribute roleCode : String = "t";
        }
        part contact45[1] {
            attribute pinNumber : Integer = 45;
            attribute pinLabel : String = "E5";
            attribute roleCode : String = "t";
        }
        part contact46[1] {
            attribute pinNumber : Integer = 46;
            attribute pinLabel : String = "E6";
            attribute roleCode : String = "t";
        }
        part contact47[1] {
            attribute pinNumber : Integer = 47;
            attribute pinLabel : String = "E7";
            attribute roleCode : String = "t";
        }
        part contact48[1] {
            attribute pinNumber : Integer = 48;
            attribute pinLabel : String = "E8";
            attribute roleCode : String = "t";
        }
        part contact49[1] {
            attribute pinNumber : Integer = 49;
            attribute pinLabel : String = "E9";
            attribute roleCode : String = "t";
        }
        part contact50[1] {
            attribute pinNumber : Integer = 50;
            attribute pinLabel : String = "E10";
            attribute roleCode : String = "t";
        }
        part contact51[1] {
            attribute pinNumber : Integer = 51;
            attribute pinLabel : String = "F1";
            attribute roleCode : String = "t";
        }
        part contact52[1] {
            attribute pinNumber : Integer = 52;
            attribute pinLabel : String = "F2";
            attribute roleCode : String = "t";
        }
        part contact53[1] {
            attribute pinNumber : Integer = 53;
            attribute pinLabel : String = "F3";
            attribute roleCode : String = "t";
        }
        part contact54[1] {
            attribute pinNumber : Integer = 54;
            attribute pinLabel : String = "F4";
            attribute roleCode : String = "t";
        }
        part contact55[1] {
            attribute pinNumber : Integer = 55;
            attribute pinLabel : String = "F5";
            attribute roleCode : String = "t";
        }
        part contact56[1] {
            attribute pinNumber : Integer = 56;
            attribute pinLabel : String = "F6";
            attribute roleCode : String = "t";
        }
        part contact57[1] {
            attribute pinNumber : Integer = 57;
            attribute pinLabel : String = "F7";
            attribute roleCode : String = "t";
        }
        part contact58[1] {
            attribute pinNumber : Integer = 58;
            attribute pinLabel : String = "F8";
            attribute roleCode : String = "t";
        }
        part contact59[1] {
            attribute pinNumber : Integer = 59;
            attribute pinLabel : String = "F9";
            attribute roleCode : String = "t";
        }
        part contact60[1] {
            attribute pinNumber : Integer = 60;
            attribute pinLabel : String = "F10";
            attribute roleCode : String = "t";
        }
        part contact61[1] {
            attribute pinNumber : Integer = 61;
            attribute pinLabel : String = "G1";
            attribute roleCode : String = "t";
        }
        part contact62[1] {
            attribute pinNumber : Integer = 62;
            attribute pinLabel : String = "G2";
            attribute roleCode : String = "t";
        }
        part contact63[1] {
            attribute pinNumber : Integer = 63;
            attribute pinLabel : String = "G3";
            attribute roleCode : String = "t";
        }
        part contact64[1] {
            attribute pinNumber : Integer = 64;
            attribute pinLabel : String = "G4";
            attribute roleCode : String = "t";
        }
        part contact65[1] {
            attribute pinNumber : Integer = 65;
            attribute pinLabel : String = "G5";
            attribute roleCode : String = "t";
        }
        part contact66[1] {
            attribute pinNumber : Integer = 66;
            attribute pinLabel : String = "G6";
            attribute roleCode : String = "t";
        }
        part contact67[1] {
            attribute pinNumber : Integer = 67;
            attribute pinLabel : String = "G7";
            attribute roleCode : String = "t";
        }
        part contact68[1] {
            attribute pinNumber : Integer = 68;
            attribute pinLabel : String = "G8";
            attribute roleCode : String = "t";
        }
        part contact69[1] {
            attribute pinNumber : Integer = 69;
            attribute pinLabel : String = "G9";
            attribute roleCode : String = "t";
        }
        part contact70[1] {
            attribute pinNumber : Integer = 70;
            attribute pinLabel : String = "G10";
            attribute roleCode : String = "t";
        }
        part contact71[1] {
            attribute pinNumber : Integer = 71;
            attribute pinLabel : String = "H1";
            attribute roleCode : String = "t";
        }
        part contact72[1] {
            attribute pinNumber : Integer = 72;
            attribute pinLabel : String = "H2";
            attribute roleCode : String = "t";
        }
        part contact73[1] {
            attribute pinNumber : Integer = 73;
            attribute pinLabel : String = "H3";
            attribute roleCode : String = "t";
        }
        part contact74[1] {
            attribute pinNumber : Integer = 74;
            attribute pinLabel : String = "H4";
            attribute roleCode : String = "t";
        }
        part contact75[1] {
            attribute pinNumber : Integer = 75;
            attribute pinLabel : String = "H5";
            attribute roleCode : String = "t";
        }
        part contact76[1] {
            attribute pinNumber : Integer = 76;
            attribute pinLabel : String = "H6";
            attribute roleCode : String = "t";
        }
        part contact77[1] {
            attribute pinNumber : Integer = 77;
            attribute pinLabel : String = "H7";
            attribute roleCode : String = "t";
        }
        part contact78[1] {
            attribute pinNumber : Integer = 78;
            attribute pinLabel : String = "H8";
            attribute roleCode : String = "t";
        }
        part contact79[1] {
            attribute pinNumber : Integer = 79;
            attribute pinLabel : String = "H9";
            attribute roleCode : String = "t";
        }
        part contact80[1] {
            attribute pinNumber : Integer = 80;
            attribute pinLabel : String = "H10";
            attribute roleCode : String = "t";
        }
        part contact81[1] {
            attribute pinNumber : Integer = 81;
            attribute pinLabel : String = "J1";
            attribute roleCode : String = "t";
        }
        part contact82[1] {
            attribute pinNumber : Integer = 82;
            attribute pinLabel : String = "J2";
            attribute roleCode : String = "t";
        }
        part contact83[1] {
            attribute pinNumber : Integer = 83;
            attribute pinLabel : String = "J3";
            attribute roleCode : String = "t";
        }
        part contact84[1] {
            attribute pinNumber : Integer = 84;
            attribute pinLabel : String = "J4";
            attribute roleCode : String = "t";
        }
        part contact85[1] {
            attribute pinNumber : Integer = 85;
            attribute pinLabel : String = "J5";
            attribute roleCode : String = "t";
        }
        part contact86[1] {
            attribute pinNumber : Integer = 86;
            attribute pinLabel : String = "J6";
            attribute roleCode : String = "t";
        }
        part contact87[1] {
            attribute pinNumber : Integer = 87;
            attribute pinLabel : String = "J7";
            attribute roleCode : String = "t";
        }
        part contact88[1] {
            attribute pinNumber : Integer = 88;
            attribute pinLabel : String = "J8";
            attribute roleCode : String = "t";
        }
        part contact89[1] {
            attribute pinNumber : Integer = 89;
            attribute pinLabel : String = "J9";
            attribute roleCode : String = "t";
        }
        part contact90[1] {
            attribute pinNumber : Integer = 90;
            attribute pinLabel : String = "J10";
            attribute roleCode : String = "t";
        }
        part contact91[1] {
            attribute pinNumber : Integer = 91;
            attribute pinLabel : String = "K1";
            attribute roleCode : String = "t";
        }
        part contact92[1] {
            attribute pinNumber : Integer = 92;
            attribute pinLabel : String = "K2";
            attribute roleCode : String = "t";
        }
        part contact93[1] {
            attribute pinNumber : Integer = 93;
            attribute pinLabel : String = "K3";
            attribute roleCode : String = "t";
        }
        part contact94[1] {
            attribute pinNumber : Integer = 94;
            attribute pinLabel : String = "K4";
            attribute roleCode : String = "t";
        }
        part contact95[1] {
            attribute pinNumber : Integer = 95;
            attribute pinLabel : String = "K5";
            attribute roleCode : String = "t";
        }
        part contact96[1] {
            attribute pinNumber : Integer = 96;
            attribute pinLabel : String = "K6";
            attribute roleCode : String = "t";
        }
        part contact97[1] {
            attribute pinNumber : Integer = 97;
            attribute pinLabel : String = "K7";
            attribute roleCode : String = "t";
        }
        part contact98[1] {
            attribute pinNumber : Integer = 98;
            attribute pinLabel : String = "K8";
            attribute roleCode : String = "t";
        }
        part contact99[1] {
            attribute pinNumber : Integer = 99;
            attribute pinLabel : String = "K9";
            attribute roleCode : String = "t";
        }
        part contact100[1] {
            attribute pinNumber : Integer = 100;
            attribute pinLabel : String = "K10";
            attribute roleCode : String = "t";
        }
    }
    part device_GRID144[1] {
        attribute deviceKey : String = "GRID144";
        attribute designator : String = "X";
        attribute landPattern : String = "COUPON_144_P127";
        attribute symbolKind : String = "connector";
        attribute useNote : String = "球栅引出试片，12 × 12，仅为无源接点阵列";
        attribute behavior : String = "terminal";
        attribute checkIdentity : Boolean = false;
        attribute matrixSide : Integer = 12;
        attribute landPitch : LengthValue = 1.27 [mm];
        attribute landDiameter : LengthValue = 0.635 [mm];
        attribute sourceNote : String = "NXP AN5126 Table 1, nominal pad and pitch reference";
        part contact1[1] {
            attribute pinNumber : Integer = 1;
            attribute pinLabel : String = "A1";
            attribute roleCode : String = "t";
        }
        part contact2[1] {
            attribute pinNumber : Integer = 2;
            attribute pinLabel : String = "A2";
            attribute roleCode : String = "t";
        }
        part contact3[1] {
            attribute pinNumber : Integer = 3;
            attribute pinLabel : String = "A3";
            attribute roleCode : String = "t";
        }
        part contact4[1] {
            attribute pinNumber : Integer = 4;
            attribute pinLabel : String = "A4";
            attribute roleCode : String = "t";
        }
        part contact5[1] {
            attribute pinNumber : Integer = 5;
            attribute pinLabel : String = "A5";
            attribute roleCode : String = "t";
        }
        part contact6[1] {
            attribute pinNumber : Integer = 6;
            attribute pinLabel : String = "A6";
            attribute roleCode : String = "t";
        }
        part contact7[1] {
            attribute pinNumber : Integer = 7;
            attribute pinLabel : String = "A7";
            attribute roleCode : String = "t";
        }
        part contact8[1] {
            attribute pinNumber : Integer = 8;
            attribute pinLabel : String = "A8";
            attribute roleCode : String = "t";
        }
        part contact9[1] {
            attribute pinNumber : Integer = 9;
            attribute pinLabel : String = "A9";
            attribute roleCode : String = "t";
        }
        part contact10[1] {
            attribute pinNumber : Integer = 10;
            attribute pinLabel : String = "A10";
            attribute roleCode : String = "t";
        }
        part contact11[1] {
            attribute pinNumber : Integer = 11;
            attribute pinLabel : String = "A11";
            attribute roleCode : String = "t";
        }
        part contact12[1] {
            attribute pinNumber : Integer = 12;
            attribute pinLabel : String = "A12";
            attribute roleCode : String = "t";
        }
        part contact13[1] {
            attribute pinNumber : Integer = 13;
            attribute pinLabel : String = "B1";
            attribute roleCode : String = "t";
        }
        part contact14[1] {
            attribute pinNumber : Integer = 14;
            attribute pinLabel : String = "B2";
            attribute roleCode : String = "t";
        }
        part contact15[1] {
            attribute pinNumber : Integer = 15;
            attribute pinLabel : String = "B3";
            attribute roleCode : String = "t";
        }
        part contact16[1] {
            attribute pinNumber : Integer = 16;
            attribute pinLabel : String = "B4";
            attribute roleCode : String = "t";
        }
        part contact17[1] {
            attribute pinNumber : Integer = 17;
            attribute pinLabel : String = "B5";
            attribute roleCode : String = "t";
        }
        part contact18[1] {
            attribute pinNumber : Integer = 18;
            attribute pinLabel : String = "B6";
            attribute roleCode : String = "t";
        }
        part contact19[1] {
            attribute pinNumber : Integer = 19;
            attribute pinLabel : String = "B7";
            attribute roleCode : String = "t";
        }
        part contact20[1] {
            attribute pinNumber : Integer = 20;
            attribute pinLabel : String = "B8";
            attribute roleCode : String = "t";
        }
        part contact21[1] {
            attribute pinNumber : Integer = 21;
            attribute pinLabel : String = "B9";
            attribute roleCode : String = "t";
        }
        part contact22[1] {
            attribute pinNumber : Integer = 22;
            attribute pinLabel : String = "B10";
            attribute roleCode : String = "t";
        }
        part contact23[1] {
            attribute pinNumber : Integer = 23;
            attribute pinLabel : String = "B11";
            attribute roleCode : String = "t";
        }
        part contact24[1] {
            attribute pinNumber : Integer = 24;
            attribute pinLabel : String = "B12";
            attribute roleCode : String = "t";
        }
        part contact25[1] {
            attribute pinNumber : Integer = 25;
            attribute pinLabel : String = "C1";
            attribute roleCode : String = "t";
        }
        part contact26[1] {
            attribute pinNumber : Integer = 26;
            attribute pinLabel : String = "C2";
            attribute roleCode : String = "t";
        }
        part contact27[1] {
            attribute pinNumber : Integer = 27;
            attribute pinLabel : String = "C3";
            attribute roleCode : String = "t";
        }
        part contact28[1] {
            attribute pinNumber : Integer = 28;
            attribute pinLabel : String = "C4";
            attribute roleCode : String = "t";
        }
        part contact29[1] {
            attribute pinNumber : Integer = 29;
            attribute pinLabel : String = "C5";
            attribute roleCode : String = "t";
        }
        part contact30[1] {
            attribute pinNumber : Integer = 30;
            attribute pinLabel : String = "C6";
            attribute roleCode : String = "t";
        }
        part contact31[1] {
            attribute pinNumber : Integer = 31;
            attribute pinLabel : String = "C7";
            attribute roleCode : String = "t";
        }
        part contact32[1] {
            attribute pinNumber : Integer = 32;
            attribute pinLabel : String = "C8";
            attribute roleCode : String = "t";
        }
        part contact33[1] {
            attribute pinNumber : Integer = 33;
            attribute pinLabel : String = "C9";
            attribute roleCode : String = "t";
        }
        part contact34[1] {
            attribute pinNumber : Integer = 34;
            attribute pinLabel : String = "C10";
            attribute roleCode : String = "t";
        }
        part contact35[1] {
            attribute pinNumber : Integer = 35;
            attribute pinLabel : String = "C11";
            attribute roleCode : String = "t";
        }
        part contact36[1] {
            attribute pinNumber : Integer = 36;
            attribute pinLabel : String = "C12";
            attribute roleCode : String = "t";
        }
        part contact37[1] {
            attribute pinNumber : Integer = 37;
            attribute pinLabel : String = "D1";
            attribute roleCode : String = "t";
        }
        part contact38[1] {
            attribute pinNumber : Integer = 38;
            attribute pinLabel : String = "D2";
            attribute roleCode : String = "t";
        }
        part contact39[1] {
            attribute pinNumber : Integer = 39;
            attribute pinLabel : String = "D3";
            attribute roleCode : String = "t";
        }
        part contact40[1] {
            attribute pinNumber : Integer = 40;
            attribute pinLabel : String = "D4";
            attribute roleCode : String = "t";
        }
        part contact41[1] {
            attribute pinNumber : Integer = 41;
            attribute pinLabel : String = "D5";
            attribute roleCode : String = "t";
        }
        part contact42[1] {
            attribute pinNumber : Integer = 42;
            attribute pinLabel : String = "D6";
            attribute roleCode : String = "t";
        }
        part contact43[1] {
            attribute pinNumber : Integer = 43;
            attribute pinLabel : String = "D7";
            attribute roleCode : String = "t";
        }
        part contact44[1] {
            attribute pinNumber : Integer = 44;
            attribute pinLabel : String = "D8";
            attribute roleCode : String = "t";
        }
        part contact45[1] {
            attribute pinNumber : Integer = 45;
            attribute pinLabel : String = "D9";
            attribute roleCode : String = "t";
        }
        part contact46[1] {
            attribute pinNumber : Integer = 46;
            attribute pinLabel : String = "D10";
            attribute roleCode : String = "t";
        }
        part contact47[1] {
            attribute pinNumber : Integer = 47;
            attribute pinLabel : String = "D11";
            attribute roleCode : String = "t";
        }
        part contact48[1] {
            attribute pinNumber : Integer = 48;
            attribute pinLabel : String = "D12";
            attribute roleCode : String = "t";
        }
        part contact49[1] {
            attribute pinNumber : Integer = 49;
            attribute pinLabel : String = "E1";
            attribute roleCode : String = "t";
        }
        part contact50[1] {
            attribute pinNumber : Integer = 50;
            attribute pinLabel : String = "E2";
            attribute roleCode : String = "t";
        }
        part contact51[1] {
            attribute pinNumber : Integer = 51;
            attribute pinLabel : String = "E3";
            attribute roleCode : String = "t";
        }
        part contact52[1] {
            attribute pinNumber : Integer = 52;
            attribute pinLabel : String = "E4";
            attribute roleCode : String = "t";
        }
        part contact53[1] {
            attribute pinNumber : Integer = 53;
            attribute pinLabel : String = "E5";
            attribute roleCode : String = "t";
        }
        part contact54[1] {
            attribute pinNumber : Integer = 54;
            attribute pinLabel : String = "E6";
            attribute roleCode : String = "t";
        }
        part contact55[1] {
            attribute pinNumber : Integer = 55;
            attribute pinLabel : String = "E7";
            attribute roleCode : String = "t";
        }
        part contact56[1] {
            attribute pinNumber : Integer = 56;
            attribute pinLabel : String = "E8";
            attribute roleCode : String = "t";
        }
        part contact57[1] {
            attribute pinNumber : Integer = 57;
            attribute pinLabel : String = "E9";
            attribute roleCode : String = "t";
        }
        part contact58[1] {
            attribute pinNumber : Integer = 58;
            attribute pinLabel : String = "E10";
            attribute roleCode : String = "t";
        }
        part contact59[1] {
            attribute pinNumber : Integer = 59;
            attribute pinLabel : String = "E11";
            attribute roleCode : String = "t";
        }
        part contact60[1] {
            attribute pinNumber : Integer = 60;
            attribute pinLabel : String = "E12";
            attribute roleCode : String = "t";
        }
        part contact61[1] {
            attribute pinNumber : Integer = 61;
            attribute pinLabel : String = "F1";
            attribute roleCode : String = "t";
        }
        part contact62[1] {
            attribute pinNumber : Integer = 62;
            attribute pinLabel : String = "F2";
            attribute roleCode : String = "t";
        }
        part contact63[1] {
            attribute pinNumber : Integer = 63;
            attribute pinLabel : String = "F3";
            attribute roleCode : String = "t";
        }
        part contact64[1] {
            attribute pinNumber : Integer = 64;
            attribute pinLabel : String = "F4";
            attribute roleCode : String = "t";
        }
        part contact65[1] {
            attribute pinNumber : Integer = 65;
            attribute pinLabel : String = "F5";
            attribute roleCode : String = "t";
        }
        part contact66[1] {
            attribute pinNumber : Integer = 66;
            attribute pinLabel : String = "F6";
            attribute roleCode : String = "t";
        }
        part contact67[1] {
            attribute pinNumber : Integer = 67;
            attribute pinLabel : String = "F7";
            attribute roleCode : String = "t";
        }
        part contact68[1] {
            attribute pinNumber : Integer = 68;
            attribute pinLabel : String = "F8";
            attribute roleCode : String = "t";
        }
        part contact69[1] {
            attribute pinNumber : Integer = 69;
            attribute pinLabel : String = "F9";
            attribute roleCode : String = "t";
        }
        part contact70[1] {
            attribute pinNumber : Integer = 70;
            attribute pinLabel : String = "F10";
            attribute roleCode : String = "t";
        }
        part contact71[1] {
            attribute pinNumber : Integer = 71;
            attribute pinLabel : String = "F11";
            attribute roleCode : String = "t";
        }
        part contact72[1] {
            attribute pinNumber : Integer = 72;
            attribute pinLabel : String = "F12";
            attribute roleCode : String = "t";
        }
        part contact73[1] {
            attribute pinNumber : Integer = 73;
            attribute pinLabel : String = "G1";
            attribute roleCode : String = "t";
        }
        part contact74[1] {
            attribute pinNumber : Integer = 74;
            attribute pinLabel : String = "G2";
            attribute roleCode : String = "t";
        }
        part contact75[1] {
            attribute pinNumber : Integer = 75;
            attribute pinLabel : String = "G3";
            attribute roleCode : String = "t";
        }
        part contact76[1] {
            attribute pinNumber : Integer = 76;
            attribute pinLabel : String = "G4";
            attribute roleCode : String = "t";
        }
        part contact77[1] {
            attribute pinNumber : Integer = 77;
            attribute pinLabel : String = "G5";
            attribute roleCode : String = "t";
        }
        part contact78[1] {
            attribute pinNumber : Integer = 78;
            attribute pinLabel : String = "G6";
            attribute roleCode : String = "t";
        }
        part contact79[1] {
            attribute pinNumber : Integer = 79;
            attribute pinLabel : String = "G7";
            attribute roleCode : String = "t";
        }
        part contact80[1] {
            attribute pinNumber : Integer = 80;
            attribute pinLabel : String = "G8";
            attribute roleCode : String = "t";
        }
        part contact81[1] {
            attribute pinNumber : Integer = 81;
            attribute pinLabel : String = "G9";
            attribute roleCode : String = "t";
        }
        part contact82[1] {
            attribute pinNumber : Integer = 82;
            attribute pinLabel : String = "G10";
            attribute roleCode : String = "t";
        }
        part contact83[1] {
            attribute pinNumber : Integer = 83;
            attribute pinLabel : String = "G11";
            attribute roleCode : String = "t";
        }
        part contact84[1] {
            attribute pinNumber : Integer = 84;
            attribute pinLabel : String = "G12";
            attribute roleCode : String = "t";
        }
        part contact85[1] {
            attribute pinNumber : Integer = 85;
            attribute pinLabel : String = "H1";
            attribute roleCode : String = "t";
        }
        part contact86[1] {
            attribute pinNumber : Integer = 86;
            attribute pinLabel : String = "H2";
            attribute roleCode : String = "t";
        }
        part contact87[1] {
            attribute pinNumber : Integer = 87;
            attribute pinLabel : String = "H3";
            attribute roleCode : String = "t";
        }
        part contact88[1] {
            attribute pinNumber : Integer = 88;
            attribute pinLabel : String = "H4";
            attribute roleCode : String = "t";
        }
        part contact89[1] {
            attribute pinNumber : Integer = 89;
            attribute pinLabel : String = "H5";
            attribute roleCode : String = "t";
        }
        part contact90[1] {
            attribute pinNumber : Integer = 90;
            attribute pinLabel : String = "H6";
            attribute roleCode : String = "t";
        }
        part contact91[1] {
            attribute pinNumber : Integer = 91;
            attribute pinLabel : String = "H7";
            attribute roleCode : String = "t";
        }
        part contact92[1] {
            attribute pinNumber : Integer = 92;
            attribute pinLabel : String = "H8";
            attribute roleCode : String = "t";
        }
        part contact93[1] {
            attribute pinNumber : Integer = 93;
            attribute pinLabel : String = "H9";
            attribute roleCode : String = "t";
        }
        part contact94[1] {
            attribute pinNumber : Integer = 94;
            attribute pinLabel : String = "H10";
            attribute roleCode : String = "t";
        }
        part contact95[1] {
            attribute pinNumber : Integer = 95;
            attribute pinLabel : String = "H11";
            attribute roleCode : String = "t";
        }
        part contact96[1] {
            attribute pinNumber : Integer = 96;
            attribute pinLabel : String = "H12";
            attribute roleCode : String = "t";
        }
        part contact97[1] {
            attribute pinNumber : Integer = 97;
            attribute pinLabel : String = "J1";
            attribute roleCode : String = "t";
        }
        part contact98[1] {
            attribute pinNumber : Integer = 98;
            attribute pinLabel : String = "J2";
            attribute roleCode : String = "t";
        }
        part contact99[1] {
            attribute pinNumber : Integer = 99;
            attribute pinLabel : String = "J3";
            attribute roleCode : String = "t";
        }
        part contact100[1] {
            attribute pinNumber : Integer = 100;
            attribute pinLabel : String = "J4";
            attribute roleCode : String = "t";
        }
        part contact101[1] {
            attribute pinNumber : Integer = 101;
            attribute pinLabel : String = "J5";
            attribute roleCode : String = "t";
        }
        part contact102[1] {
            attribute pinNumber : Integer = 102;
            attribute pinLabel : String = "J6";
            attribute roleCode : String = "t";
        }
        part contact103[1] {
            attribute pinNumber : Integer = 103;
            attribute pinLabel : String = "J7";
            attribute roleCode : String = "t";
        }
        part contact104[1] {
            attribute pinNumber : Integer = 104;
            attribute pinLabel : String = "J8";
            attribute roleCode : String = "t";
        }
        part contact105[1] {
            attribute pinNumber : Integer = 105;
            attribute pinLabel : String = "J9";
            attribute roleCode : String = "t";
        }
        part contact106[1] {
            attribute pinNumber : Integer = 106;
            attribute pinLabel : String = "J10";
            attribute roleCode : String = "t";
        }
        part contact107[1] {
            attribute pinNumber : Integer = 107;
            attribute pinLabel : String = "J11";
            attribute roleCode : String = "t";
        }
        part contact108[1] {
            attribute pinNumber : Integer = 108;
            attribute pinLabel : String = "J12";
            attribute roleCode : String = "t";
        }
        part contact109[1] {
            attribute pinNumber : Integer = 109;
            attribute pinLabel : String = "K1";
            attribute roleCode : String = "t";
        }
        part contact110[1] {
            attribute pinNumber : Integer = 110;
            attribute pinLabel : String = "K2";
            attribute roleCode : String = "t";
        }
        part contact111[1] {
            attribute pinNumber : Integer = 111;
            attribute pinLabel : String = "K3";
            attribute roleCode : String = "t";
        }
        part contact112[1] {
            attribute pinNumber : Integer = 112;
            attribute pinLabel : String = "K4";
            attribute roleCode : String = "t";
        }
        part contact113[1] {
            attribute pinNumber : Integer = 113;
            attribute pinLabel : String = "K5";
            attribute roleCode : String = "t";
        }
        part contact114[1] {
            attribute pinNumber : Integer = 114;
            attribute pinLabel : String = "K6";
            attribute roleCode : String = "t";
        }
        part contact115[1] {
            attribute pinNumber : Integer = 115;
            attribute pinLabel : String = "K7";
            attribute roleCode : String = "t";
        }
        part contact116[1] {
            attribute pinNumber : Integer = 116;
            attribute pinLabel : String = "K8";
            attribute roleCode : String = "t";
        }
        part contact117[1] {
            attribute pinNumber : Integer = 117;
            attribute pinLabel : String = "K9";
            attribute roleCode : String = "t";
        }
        part contact118[1] {
            attribute pinNumber : Integer = 118;
            attribute pinLabel : String = "K10";
            attribute roleCode : String = "t";
        }
        part contact119[1] {
            attribute pinNumber : Integer = 119;
            attribute pinLabel : String = "K11";
            attribute roleCode : String = "t";
        }
        part contact120[1] {
            attribute pinNumber : Integer = 120;
            attribute pinLabel : String = "K12";
            attribute roleCode : String = "t";
        }
        part contact121[1] {
            attribute pinNumber : Integer = 121;
            attribute pinLabel : String = "L1";
            attribute roleCode : String = "t";
        }
        part contact122[1] {
            attribute pinNumber : Integer = 122;
            attribute pinLabel : String = "L2";
            attribute roleCode : String = "t";
        }
        part contact123[1] {
            attribute pinNumber : Integer = 123;
            attribute pinLabel : String = "L3";
            attribute roleCode : String = "t";
        }
        part contact124[1] {
            attribute pinNumber : Integer = 124;
            attribute pinLabel : String = "L4";
            attribute roleCode : String = "t";
        }
        part contact125[1] {
            attribute pinNumber : Integer = 125;
            attribute pinLabel : String = "L5";
            attribute roleCode : String = "t";
        }
        part contact126[1] {
            attribute pinNumber : Integer = 126;
            attribute pinLabel : String = "L6";
            attribute roleCode : String = "t";
        }
        part contact127[1] {
            attribute pinNumber : Integer = 127;
            attribute pinLabel : String = "L7";
            attribute roleCode : String = "t";
        }
        part contact128[1] {
            attribute pinNumber : Integer = 128;
            attribute pinLabel : String = "L8";
            attribute roleCode : String = "t";
        }
        part contact129[1] {
            attribute pinNumber : Integer = 129;
            attribute pinLabel : String = "L9";
            attribute roleCode : String = "t";
        }
        part contact130[1] {
            attribute pinNumber : Integer = 130;
            attribute pinLabel : String = "L10";
            attribute roleCode : String = "t";
        }
        part contact131[1] {
            attribute pinNumber : Integer = 131;
            attribute pinLabel : String = "L11";
            attribute roleCode : String = "t";
        }
        part contact132[1] {
            attribute pinNumber : Integer = 132;
            attribute pinLabel : String = "L12";
            attribute roleCode : String = "t";
        }
        part contact133[1] {
            attribute pinNumber : Integer = 133;
            attribute pinLabel : String = "M1";
            attribute roleCode : String = "t";
        }
        part contact134[1] {
            attribute pinNumber : Integer = 134;
            attribute pinLabel : String = "M2";
            attribute roleCode : String = "t";
        }
        part contact135[1] {
            attribute pinNumber : Integer = 135;
            attribute pinLabel : String = "M3";
            attribute roleCode : String = "t";
        }
        part contact136[1] {
            attribute pinNumber : Integer = 136;
            attribute pinLabel : String = "M4";
            attribute roleCode : String = "t";
        }
        part contact137[1] {
            attribute pinNumber : Integer = 137;
            attribute pinLabel : String = "M5";
            attribute roleCode : String = "t";
        }
        part contact138[1] {
            attribute pinNumber : Integer = 138;
            attribute pinLabel : String = "M6";
            attribute roleCode : String = "t";
        }
        part contact139[1] {
            attribute pinNumber : Integer = 139;
            attribute pinLabel : String = "M7";
            attribute roleCode : String = "t";
        }
        part contact140[1] {
            attribute pinNumber : Integer = 140;
            attribute pinLabel : String = "M8";
            attribute roleCode : String = "t";
        }
        part contact141[1] {
            attribute pinNumber : Integer = 141;
            attribute pinLabel : String = "M9";
            attribute roleCode : String = "t";
        }
        part contact142[1] {
            attribute pinNumber : Integer = 142;
            attribute pinLabel : String = "M10";
            attribute roleCode : String = "t";
        }
        part contact143[1] {
            attribute pinNumber : Integer = 143;
            attribute pinLabel : String = "M11";
            attribute roleCode : String = "t";
        }
        part contact144[1] {
            attribute pinNumber : Integer = 144;
            attribute pinLabel : String = "M12";
            attribute roleCode : String = "t";
        }
    }
}
