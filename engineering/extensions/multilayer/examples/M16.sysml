package Circuit {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;
    port def Contact;
    part board[1] {
        attribute projectName : String = "十六路采集与四组总线试片";
        attribute designPurpose : String = "公开合成电路，用于复核模型连接、分层布线与几何检查。";
        attribute designKey : String = "410e876a560f7e378732863ec002ae60";
        attribute boardWidth : LengthValue = 56 [mm];
        attribute boardHeight : LengthValue = 64 [mm];
        attribute trackWidth : LengthValue = 0.18 [mm];
        attribute spacing : LengthValue = 0.17 [mm];
        attribute stackKey : String = "G6";
        attribute copperCount : Integer = 6;
        attribute groundPlanes : Integer = 2;
        attribute nominalHeight : LengthValue = 1.6 [mm];
        attribute platedHoleType : String = "NORMAL";
        attribute foil1EditorId : Integer = 1;
        attribute foil1Reference : String = "";
        attribute foil1Copper : LengthValue = 0.035 [mm];
        attribute foil1DielectricBelow : LengthValue = 0.16 [mm];
        attribute foil2EditorId : Integer = 15;
        attribute foil2Reference : String = "GND";
        attribute foil2Copper : LengthValue = 0.0175 [mm];
        attribute foil2DielectricBelow : LengthValue = 0.24 [mm];
        attribute foil3EditorId : Integer = 16;
        attribute foil3Reference : String = "";
        attribute foil3Copper : LengthValue = 0.0175 [mm];
        attribute foil3DielectricBelow : LengthValue = 0.64 [mm];
        attribute foil4EditorId : Integer = 17;
        attribute foil4Reference : String = "";
        attribute foil4Copper : LengthValue = 0.0175 [mm];
        attribute foil4DielectricBelow : LengthValue = 0.24 [mm];
        attribute foil5EditorId : Integer = 18;
        attribute foil5Reference : String = "GND";
        attribute foil5Copper : LengthValue = 0.0175 [mm];
        attribute foil5DielectricBelow : LengthValue = 0.16 [mm];
        attribute foil6EditorId : Integer = 2;
        attribute foil6Reference : String = "";
        attribute foil6Copper : LengthValue = 0.035 [mm];
        attribute foil6DielectricBelow : LengthValue = 0 [mm];
        attribute knowledgeRevision : String = "2864876a2a3e0b1c1fcb812a652d825a9303f92732c3d2e321abf2e2cad7da86";
        attribute note1 : String = "简化几何只供算法试验。封装、层叠及电气模型均须按实际项目复核。";
    }
    part reserved1[1] {
        attribute itemX : LengthValue = 7 [mm];
        attribute itemY : LengthValue = 1 [mm];
        attribute itemWidth : LengthValue = 4 [mm];
        attribute itemHeight : LengthValue = 4 [mm];
    }
    part reserved2[1] {
        attribute itemX : LengthValue = 7 [mm];
        attribute itemY : LengthValue = 59 [mm];
        attribute itemWidth : LengthValue = 4 [mm];
        attribute itemHeight : LengthValue = 4 [mm];
    }
    part reserved3[1] {
        attribute itemX : LengthValue = 45 [mm];
        attribute itemY : LengthValue = 1 [mm];
        attribute itemWidth : LengthValue = 4 [mm];
        attribute itemHeight : LengthValue = 4 [mm];
    }
    part reserved4[1] {
        attribute itemX : LengthValue = 45 [mm];
        attribute itemY : LengthValue = 59 [mm];
        attribute itemWidth : LengthValue = 4 [mm];
        attribute itemHeight : LengthValue = 4 [mm];
    }
    part mount1[1] {
        attribute centerX : LengthValue = 9 [mm];
        attribute centerY : LengthValue = 3 [mm];
        attribute unplatedDrill : LengthValue = 3.2 [mm];
    }
    part mount2[1] {
        attribute centerX : LengthValue = 9 [mm];
        attribute centerY : LengthValue = 61 [mm];
        attribute unplatedDrill : LengthValue = 3.2 [mm];
    }
    part mount3[1] {
        attribute centerX : LengthValue = 47 [mm];
        attribute centerY : LengthValue = 3 [mm];
        attribute unplatedDrill : LengthValue = 3.2 [mm];
    }
    part mount4[1] {
        attribute centerX : LengthValue = 47 [mm];
        attribute centerY : LengthValue = 61 [mm];
        attribute unplatedDrill : LengthValue = 3.2 [mm];
    }
    part anchor1[1] {
        attribute itemRef : String = "U1";
        attribute itemX : LengthValue = 28 [mm];
        attribute itemY : LengthValue = 55 [mm];
        attribute itemAngle : Integer = 0;
    }
    part anchor2[1] {
        attribute itemRef : String = "J1";
        attribute itemX : LengthValue = 3 [mm];
        attribute itemY : LengthValue = 55 [mm];
        attribute itemAngle : Integer = 90;
    }
    part anchor3[1] {
        attribute itemRef : String = "J2";
        attribute itemX : LengthValue = 53 [mm];
        attribute itemY : LengthValue = 55 [mm];
        attribute itemAngle : Integer = 90;
    }
    part anchor4[1] {
        attribute itemRef : String = "C1";
        attribute itemX : LengthValue = 32.7 [mm];
        attribute itemY : LengthValue = 56 [mm];
        attribute itemAngle : Integer = 90;
    }
    part anchor5[1] {
        attribute itemRef : String = "U2";
        attribute itemX : LengthValue = 28 [mm];
        attribute itemY : LengthValue = 39.7 [mm];
        attribute itemAngle : Integer = 0;
    }
    part anchor6[1] {
        attribute itemRef : String = "J3";
        attribute itemX : LengthValue = 3 [mm];
        attribute itemY : LengthValue = 39.7 [mm];
        attribute itemAngle : Integer = 90;
    }
    part anchor7[1] {
        attribute itemRef : String = "J4";
        attribute itemX : LengthValue = 53 [mm];
        attribute itemY : LengthValue = 39.7 [mm];
        attribute itemAngle : Integer = 90;
    }
    part anchor8[1] {
        attribute itemRef : String = "C6";
        attribute itemX : LengthValue = 32.7 [mm];
        attribute itemY : LengthValue = 40.7 [mm];
        attribute itemAngle : Integer = 90;
    }
    part anchor9[1] {
        attribute itemRef : String = "U3";
        attribute itemX : LengthValue = 28 [mm];
        attribute itemY : LengthValue = 24.3 [mm];
        attribute itemAngle : Integer = 0;
    }
    part anchor10[1] {
        attribute itemRef : String = "J5";
        attribute itemX : LengthValue = 3 [mm];
        attribute itemY : LengthValue = 24.3 [mm];
        attribute itemAngle : Integer = 90;
    }
    part anchor11[1] {
        attribute itemRef : String = "J6";
        attribute itemX : LengthValue = 53 [mm];
        attribute itemY : LengthValue = 24.3 [mm];
        attribute itemAngle : Integer = 90;
    }
    part anchor12[1] {
        attribute itemRef : String = "C11";
        attribute itemX : LengthValue = 32.7 [mm];
        attribute itemY : LengthValue = 25.3 [mm];
        attribute itemAngle : Integer = 90;
    }
    part anchor13[1] {
        attribute itemRef : String = "U4";
        attribute itemX : LengthValue = 28 [mm];
        attribute itemY : LengthValue = 9 [mm];
        attribute itemAngle : Integer = 0;
    }
    part anchor14[1] {
        attribute itemRef : String = "J7";
        attribute itemX : LengthValue = 3 [mm];
        attribute itemY : LengthValue = 9 [mm];
        attribute itemAngle : Integer = 90;
    }
    part anchor15[1] {
        attribute itemRef : String = "J8";
        attribute itemX : LengthValue = 53 [mm];
        attribute itemY : LengthValue = 9 [mm];
        attribute itemAngle : Integer = 90;
    }
    part anchor16[1] {
        attribute itemRef : String = "C16";
        attribute itemX : LengthValue = 32.7 [mm];
        attribute itemY : LengthValue = 10 [mm];
        attribute itemAngle : Integer = 90;
    }
    part supply1[1] {
        attribute itemNet : String = "V3V3";
        attribute itemVolts : ElectricPotentialValue = 3.3 [V];
    }
    part supply2[1] {
        attribute itemNet : String = "GND";
        attribute itemVolts : ElectricPotentialValue = 0 [V];
    }
    part conductor1[1] {
        attribute itemNet : String = "V3V3";
        attribute itemMm : LengthValue = 0.24 [mm];
    }
    part conductor2[1] {
        attribute itemNet : String = "GND";
        attribute itemMm : LengthValue = 0.24 [mm];
    }
    part testBus1[1] {
        attribute itemRef : String = "U1";
        attribute itemHertz : Integer = 400000;
        attribute itemLoadpf : Real = 100;
        attribute lineCapacitance : CapacitanceValue = 0.0000000001 [F];
        attribute busFrequency : FrequencyValue = 400000 [Hz];
        attribute riseCeiling : TimeValue = 0.0000003 [s];
    }
    part testBus2[1] {
        attribute itemRef : String = "U2";
        attribute itemHertz : Integer = 400000;
        attribute itemLoadpf : Real = 100;
        attribute lineCapacitance : CapacitanceValue = 0.0000000001 [F];
        attribute busFrequency : FrequencyValue = 400000 [Hz];
        attribute riseCeiling : TimeValue = 0.0000003 [s];
    }
    part testBus3[1] {
        attribute itemRef : String = "U3";
        attribute itemHertz : Integer = 400000;
        attribute itemLoadpf : Real = 100;
        attribute lineCapacitance : CapacitanceValue = 0.0000000001 [F];
        attribute busFrequency : FrequencyValue = 400000 [Hz];
        attribute riseCeiling : TimeValue = 0.0000003 [s];
    }
    part testBus4[1] {
        attribute itemRef : String = "U4";
        attribute itemHertz : Integer = 400000;
        attribute itemLoadpf : Real = 100;
        attribute lineCapacitance : CapacitanceValue = 0.0000000001 [F];
        attribute busFrequency : FrequencyValue = 400000 [Hz];
        attribute riseCeiling : TimeValue = 0.0000003 [s];
    }
    part nets[1] {
        port n_A_AIN0 : Contact;
        port n_A_AIN1 : Contact;
        port n_A_AIN2 : Contact;
        port n_A_AIN3 : Contact;
        port n_A_IN1 : Contact;
        port n_A_IN2 : Contact;
        port n_A_IN3 : Contact;
        port n_A_IN4 : Contact;
        port n_A_SCL : Contact;
        port n_A_SDA : Contact;
        port n_B_AIN0 : Contact;
        port n_B_AIN1 : Contact;
        port n_B_AIN2 : Contact;
        port n_B_AIN3 : Contact;
        port n_B_IN1 : Contact;
        port n_B_IN2 : Contact;
        port n_B_IN3 : Contact;
        port n_B_IN4 : Contact;
        port n_B_SCL : Contact;
        port n_B_SDA : Contact;
        port n_C_AIN0 : Contact;
        port n_C_AIN1 : Contact;
        port n_C_AIN2 : Contact;
        port n_C_AIN3 : Contact;
        port n_C_IN1 : Contact;
        port n_C_IN2 : Contact;
        port n_C_IN3 : Contact;
        port n_C_IN4 : Contact;
        port n_C_SCL : Contact;
        port n_C_SDA : Contact;
        port n_D_AIN0 : Contact;
        port n_D_AIN1 : Contact;
        port n_D_AIN2 : Contact;
        port n_D_AIN3 : Contact;
        port n_D_IN1 : Contact;
        port n_D_IN2 : Contact;
        port n_D_IN3 : Contact;
        port n_D_IN4 : Contact;
        port n_D_SCL : Contact;
        port n_D_SDA : Contact;
        port n_GND : Contact;
        port n_V3V3 : Contact;
    }
    part U1[1] {
        attribute componentType : String = "ADS1015";
        attribute labelText : String = "A 区 · 四路模数转换器";
        attribute nominal : String = "ADS1015";
        attribute edgePreference : String = "free";
        attribute packageName : String = "DGS10";
        attribute drawingStyle : String = "box";
        attribute stableKey : String = "5f4652863d0ac647a1eb0090afed8920";
        attribute definitionKey : String = "Components.device_ADS1015";
        attribute minimumSupply : ElectricPotentialValue = 2 [V];
        attribute maximumSupply : ElectricPotentialValue = 5.5 [V];
        attribute pinLabel1 : String = "ADDR";
        attribute pinRole1 : String = "input";
        port p1 : Contact;
        attribute pinLabel2 : String = "ALERT_RDY";
        attribute pinRole2 : String = "openDrain";
        port p2 : Contact;
        attribute intentionallyOpen2 : Boolean = true;
        attribute pinLabel3 : String = "GND";
        attribute pinRole3 : String = "return";
        port p3 : Contact;
        attribute pinLabel4 : String = "AIN0";
        attribute pinRole4 : String = "input";
        port p4 : Contact;
        attribute pinLabel5 : String = "AIN1";
        attribute pinRole5 : String = "input";
        port p5 : Contact;
        attribute pinLabel6 : String = "AIN2";
        attribute pinRole6 : String = "input";
        port p6 : Contact;
        attribute pinLabel7 : String = "AIN3";
        attribute pinRole7 : String = "input";
        port p7 : Contact;
        attribute pinLabel8 : String = "VDD";
        attribute pinRole8 : String = "supply";
        port p8 : Contact;
        attribute pinLabel9 : String = "SDA";
        attribute pinRole9 : String = "externalBusPullup";
        port p9 : Contact;
        attribute pinLabel10 : String = "SCL";
        attribute pinRole10 : String = "externalBusPullup";
        port p10 : Contact;
    }
    part J1[1] {
        attribute componentType : String = "J5";
        attribute labelText : String = "A 区 · 模拟输入接口";
        attribute nominal : String = "2.54 mm";
        attribute edgePreference : String = "left";
        attribute packageName : String = "HDR2.54_5";
        attribute drawingStyle : String = "connector";
        attribute stableKey : String = "97def2b408f233eadc6cd0e231661f15";
        attribute definitionKey : String = "Components.device_J5";
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "terminal";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "terminal";
        port p2 : Contact;
        attribute pinLabel3 : String = "3";
        attribute pinRole3 : String = "terminal";
        port p3 : Contact;
        attribute pinLabel4 : String = "4";
        attribute pinRole4 : String = "terminal";
        port p4 : Contact;
        attribute pinLabel5 : String = "5";
        attribute pinRole5 : String = "terminal";
        port p5 : Contact;
    }
    part J2[1] {
        attribute componentType : String = "J4";
        attribute labelText : String = "A 区 · 电源与控制器接口";
        attribute nominal : String = "2.54 mm";
        attribute edgePreference : String = "right";
        attribute packageName : String = "HDR2.54_4";
        attribute drawingStyle : String = "connector";
        attribute stableKey : String = "2bc3ae9dead7c22bc6d69a5b8736b764";
        attribute definitionKey : String = "Components.device_J4";
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "terminal";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "terminal";
        port p2 : Contact;
        attribute pinLabel3 : String = "3";
        attribute pinRole3 : String = "terminal";
        port p3 : Contact;
        attribute pinLabel4 : String = "4";
        attribute pinRole4 : String = "terminal";
        port p4 : Contact;
    }
    part C1[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "A 区 · 转换器电源去耦电容";
        attribute nominal : String = "100nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "7cf15c06ada76c42f447864062db31c6";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000010000000000000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R1[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "A 区 · 串行数据上拉电阻";
        attribute nominal : String = "3k3";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "f0a2fe1a2d698661c205e82d608f2c63";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 3300 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R2[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "A 区 · 串行时钟上拉电阻";
        attribute nominal : String = "3k3";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "c5718baa465a40c30a335f2f168a66fa";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 3300 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R3[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "A 区 · 采集第1组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "e8d587afb6d3d9a4fbdd4ce5de0236a3";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R4[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "A 区 · 采集第1组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "6f32f9b0e00c63a06238e5954adba3db";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C2[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "A 区 · 采集第1组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "fc298876ebe4e7207a7907bba231a0a2";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R5[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "A 区 · 采集第2组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "7b47286fc2591d62313de2404d57403b";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R6[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "A 区 · 采集第2组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "a4bc6705f8ddfdc1c1630a850838d33d";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C3[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "A 区 · 采集第2组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "6b4f31230e2bb133157d398088195c8b";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R7[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "A 区 · 采集第3组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "15a326adc84211339e0eeaca9b96169a";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R8[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "A 区 · 采集第3组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "daa850aee00830931c986dc0193a0151";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C4[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "A 区 · 采集第3组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "7cd431e32faebccc76d240303b17b98b";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R9[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "A 区 · 采集第4组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "439fed34af124f6ddc60ce39d343d578";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R10[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "A 区 · 采集第4组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "cbf0c4a4631eceb1b5340835afa3ebc0";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C5[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "A 区 · 采集第4组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "eb52c27f9337ea5504fdf033aad2cb44";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part U2[1] {
        attribute componentType : String = "ADS1015";
        attribute labelText : String = "B 区 · 四路模数转换器";
        attribute nominal : String = "ADS1015";
        attribute edgePreference : String = "free";
        attribute packageName : String = "DGS10";
        attribute drawingStyle : String = "box";
        attribute stableKey : String = "6427b54bf125bf4b0b4a5cec92931784";
        attribute definitionKey : String = "Components.device_ADS1015";
        attribute minimumSupply : ElectricPotentialValue = 2 [V];
        attribute maximumSupply : ElectricPotentialValue = 5.5 [V];
        attribute pinLabel1 : String = "ADDR";
        attribute pinRole1 : String = "input";
        port p1 : Contact;
        attribute pinLabel2 : String = "ALERT_RDY";
        attribute pinRole2 : String = "openDrain";
        port p2 : Contact;
        attribute intentionallyOpen2 : Boolean = true;
        attribute pinLabel3 : String = "GND";
        attribute pinRole3 : String = "return";
        port p3 : Contact;
        attribute pinLabel4 : String = "AIN0";
        attribute pinRole4 : String = "input";
        port p4 : Contact;
        attribute pinLabel5 : String = "AIN1";
        attribute pinRole5 : String = "input";
        port p5 : Contact;
        attribute pinLabel6 : String = "AIN2";
        attribute pinRole6 : String = "input";
        port p6 : Contact;
        attribute pinLabel7 : String = "AIN3";
        attribute pinRole7 : String = "input";
        port p7 : Contact;
        attribute pinLabel8 : String = "VDD";
        attribute pinRole8 : String = "supply";
        port p8 : Contact;
        attribute pinLabel9 : String = "SDA";
        attribute pinRole9 : String = "externalBusPullup";
        port p9 : Contact;
        attribute pinLabel10 : String = "SCL";
        attribute pinRole10 : String = "externalBusPullup";
        port p10 : Contact;
    }
    part J3[1] {
        attribute componentType : String = "J5";
        attribute labelText : String = "B 区 · 模拟输入接口";
        attribute nominal : String = "2.54 mm";
        attribute edgePreference : String = "left";
        attribute packageName : String = "HDR2.54_5";
        attribute drawingStyle : String = "connector";
        attribute stableKey : String = "507da957519142129a63b7de99e17c58";
        attribute definitionKey : String = "Components.device_J5";
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "terminal";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "terminal";
        port p2 : Contact;
        attribute pinLabel3 : String = "3";
        attribute pinRole3 : String = "terminal";
        port p3 : Contact;
        attribute pinLabel4 : String = "4";
        attribute pinRole4 : String = "terminal";
        port p4 : Contact;
        attribute pinLabel5 : String = "5";
        attribute pinRole5 : String = "terminal";
        port p5 : Contact;
    }
    part J4[1] {
        attribute componentType : String = "J4";
        attribute labelText : String = "B 区 · 电源与控制器接口";
        attribute nominal : String = "2.54 mm";
        attribute edgePreference : String = "right";
        attribute packageName : String = "HDR2.54_4";
        attribute drawingStyle : String = "connector";
        attribute stableKey : String = "af83f6316261ad6b4d50be3d82c92ce1";
        attribute definitionKey : String = "Components.device_J4";
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "terminal";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "terminal";
        port p2 : Contact;
        attribute pinLabel3 : String = "3";
        attribute pinRole3 : String = "terminal";
        port p3 : Contact;
        attribute pinLabel4 : String = "4";
        attribute pinRole4 : String = "terminal";
        port p4 : Contact;
    }
    part C6[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "B 区 · 转换器电源去耦电容";
        attribute nominal : String = "100nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "1a9cc8b175a35d28258e56b3d906e6f2";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000010000000000000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R11[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "B 区 · 串行数据上拉电阻";
        attribute nominal : String = "3k3";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "6421dd365e2397b438cda333c42fdb7f";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 3300 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R12[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "B 区 · 串行时钟上拉电阻";
        attribute nominal : String = "3k3";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "5e75b2235f71d09436f587619a932e04";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 3300 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R13[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "B 区 · 采集第1组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "e20eca9cae016e6f01e27973ae465c25";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R14[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "B 区 · 采集第1组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "80b9c3aa6090738e40dbaeff2d11ed00";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C7[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "B 区 · 采集第1组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "98229e22ce66f76dc3e323ec3cfad3c0";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R15[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "B 区 · 采集第2组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "4b9107bd61fc3c8f949963bf2866d148";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R16[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "B 区 · 采集第2组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "73029b467a7f62e008ee19cb6b0c17a0";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C8[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "B 区 · 采集第2组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "eae25c7be0cb3b6c4afb0faa6968c057";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R17[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "B 区 · 采集第3组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "40181e01f00a20d414b0642f849b5b6b";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R18[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "B 区 · 采集第3组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "4b4a88b85438451de93fe44fbc8f6f04";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C9[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "B 区 · 采集第3组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "689c160526a7930a3489c3b78ea6a18d";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R19[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "B 区 · 采集第4组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "70718cbc46ebf75a2313b33e9956c4a2";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R20[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "B 区 · 采集第4组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "9b50bb5915ec315ff0e40af477031942";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C10[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "B 区 · 采集第4组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "fb907089eb72a448aab9683434e9cea6";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part U3[1] {
        attribute componentType : String = "ADS1015";
        attribute labelText : String = "C 区 · 四路模数转换器";
        attribute nominal : String = "ADS1015";
        attribute edgePreference : String = "free";
        attribute packageName : String = "DGS10";
        attribute drawingStyle : String = "box";
        attribute stableKey : String = "464355b948a124b226a12da7bf236d9b";
        attribute definitionKey : String = "Components.device_ADS1015";
        attribute minimumSupply : ElectricPotentialValue = 2 [V];
        attribute maximumSupply : ElectricPotentialValue = 5.5 [V];
        attribute pinLabel1 : String = "ADDR";
        attribute pinRole1 : String = "input";
        port p1 : Contact;
        attribute pinLabel2 : String = "ALERT_RDY";
        attribute pinRole2 : String = "openDrain";
        port p2 : Contact;
        attribute intentionallyOpen2 : Boolean = true;
        attribute pinLabel3 : String = "GND";
        attribute pinRole3 : String = "return";
        port p3 : Contact;
        attribute pinLabel4 : String = "AIN0";
        attribute pinRole4 : String = "input";
        port p4 : Contact;
        attribute pinLabel5 : String = "AIN1";
        attribute pinRole5 : String = "input";
        port p5 : Contact;
        attribute pinLabel6 : String = "AIN2";
        attribute pinRole6 : String = "input";
        port p6 : Contact;
        attribute pinLabel7 : String = "AIN3";
        attribute pinRole7 : String = "input";
        port p7 : Contact;
        attribute pinLabel8 : String = "VDD";
        attribute pinRole8 : String = "supply";
        port p8 : Contact;
        attribute pinLabel9 : String = "SDA";
        attribute pinRole9 : String = "externalBusPullup";
        port p9 : Contact;
        attribute pinLabel10 : String = "SCL";
        attribute pinRole10 : String = "externalBusPullup";
        port p10 : Contact;
    }
    part J5[1] {
        attribute componentType : String = "J5";
        attribute labelText : String = "C 区 · 模拟输入接口";
        attribute nominal : String = "2.54 mm";
        attribute edgePreference : String = "left";
        attribute packageName : String = "HDR2.54_5";
        attribute drawingStyle : String = "connector";
        attribute stableKey : String = "ffcd11ec46a81c27c705c5911dc45641";
        attribute definitionKey : String = "Components.device_J5";
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "terminal";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "terminal";
        port p2 : Contact;
        attribute pinLabel3 : String = "3";
        attribute pinRole3 : String = "terminal";
        port p3 : Contact;
        attribute pinLabel4 : String = "4";
        attribute pinRole4 : String = "terminal";
        port p4 : Contact;
        attribute pinLabel5 : String = "5";
        attribute pinRole5 : String = "terminal";
        port p5 : Contact;
    }
    part J6[1] {
        attribute componentType : String = "J4";
        attribute labelText : String = "C 区 · 电源与控制器接口";
        attribute nominal : String = "2.54 mm";
        attribute edgePreference : String = "right";
        attribute packageName : String = "HDR2.54_4";
        attribute drawingStyle : String = "connector";
        attribute stableKey : String = "d906a60f736d555581416886aa1393fb";
        attribute definitionKey : String = "Components.device_J4";
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "terminal";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "terminal";
        port p2 : Contact;
        attribute pinLabel3 : String = "3";
        attribute pinRole3 : String = "terminal";
        port p3 : Contact;
        attribute pinLabel4 : String = "4";
        attribute pinRole4 : String = "terminal";
        port p4 : Contact;
    }
    part C11[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "C 区 · 转换器电源去耦电容";
        attribute nominal : String = "100nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "e2106d414a8cfb982ceb952b4d1d18f6";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000010000000000000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R21[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "C 区 · 串行数据上拉电阻";
        attribute nominal : String = "3k3";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "8c544c0e59c12d1cb1a33aa8dc2af03b";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 3300 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R22[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "C 区 · 串行时钟上拉电阻";
        attribute nominal : String = "3k3";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "cd96c2a9e688389b9bbeeb2c1ee89ce6";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 3300 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R23[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "C 区 · 采集第1组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "763db1e61918755409dc4598307b2bd8";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R24[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "C 区 · 采集第1组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "005c6f7e3b0fd86eac16d50404e63175";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C12[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "C 区 · 采集第1组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "3cdc7696b80b2807f0df7277da612320";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R25[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "C 区 · 采集第2组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "ee74da246ba68a27e6cfff1e256e804d";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R26[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "C 区 · 采集第2组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "0cd0a131ce66693d42bcd1e82bf1cc92";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C13[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "C 区 · 采集第2组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "74684b786fd0420b2b8850525e4017bf";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R27[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "C 区 · 采集第3组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "192013b186ab0e4f7ccb8aa2076d76df";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R28[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "C 区 · 采集第3组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "56516ca204dd9c0e0bb2b40664b87dcb";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C14[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "C 区 · 采集第3组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "50d801f42dc60bd985ebb0a04623de86";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R29[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "C 区 · 采集第4组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "eebde4c628614cad5786d87f93f78575";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R30[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "C 区 · 采集第4组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "5ce53f1cc93c27004d935d41d3c07b73";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C15[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "C 区 · 采集第4组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "7ad2c4682527ebbcc8b96b31a246f59f";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part U4[1] {
        attribute componentType : String = "ADS1015";
        attribute labelText : String = "D 区 · 四路模数转换器";
        attribute nominal : String = "ADS1015";
        attribute edgePreference : String = "free";
        attribute packageName : String = "DGS10";
        attribute drawingStyle : String = "box";
        attribute stableKey : String = "9983a54ed852bad4972a79daed3a6ab9";
        attribute definitionKey : String = "Components.device_ADS1015";
        attribute minimumSupply : ElectricPotentialValue = 2 [V];
        attribute maximumSupply : ElectricPotentialValue = 5.5 [V];
        attribute pinLabel1 : String = "ADDR";
        attribute pinRole1 : String = "input";
        port p1 : Contact;
        attribute pinLabel2 : String = "ALERT_RDY";
        attribute pinRole2 : String = "openDrain";
        port p2 : Contact;
        attribute intentionallyOpen2 : Boolean = true;
        attribute pinLabel3 : String = "GND";
        attribute pinRole3 : String = "return";
        port p3 : Contact;
        attribute pinLabel4 : String = "AIN0";
        attribute pinRole4 : String = "input";
        port p4 : Contact;
        attribute pinLabel5 : String = "AIN1";
        attribute pinRole5 : String = "input";
        port p5 : Contact;
        attribute pinLabel6 : String = "AIN2";
        attribute pinRole6 : String = "input";
        port p6 : Contact;
        attribute pinLabel7 : String = "AIN3";
        attribute pinRole7 : String = "input";
        port p7 : Contact;
        attribute pinLabel8 : String = "VDD";
        attribute pinRole8 : String = "supply";
        port p8 : Contact;
        attribute pinLabel9 : String = "SDA";
        attribute pinRole9 : String = "externalBusPullup";
        port p9 : Contact;
        attribute pinLabel10 : String = "SCL";
        attribute pinRole10 : String = "externalBusPullup";
        port p10 : Contact;
    }
    part J7[1] {
        attribute componentType : String = "J5";
        attribute labelText : String = "D 区 · 模拟输入接口";
        attribute nominal : String = "2.54 mm";
        attribute edgePreference : String = "left";
        attribute packageName : String = "HDR2.54_5";
        attribute drawingStyle : String = "connector";
        attribute stableKey : String = "05c3783656837010797658895f0d0718";
        attribute definitionKey : String = "Components.device_J5";
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "terminal";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "terminal";
        port p2 : Contact;
        attribute pinLabel3 : String = "3";
        attribute pinRole3 : String = "terminal";
        port p3 : Contact;
        attribute pinLabel4 : String = "4";
        attribute pinRole4 : String = "terminal";
        port p4 : Contact;
        attribute pinLabel5 : String = "5";
        attribute pinRole5 : String = "terminal";
        port p5 : Contact;
    }
    part J8[1] {
        attribute componentType : String = "J4";
        attribute labelText : String = "D 区 · 电源与控制器接口";
        attribute nominal : String = "2.54 mm";
        attribute edgePreference : String = "right";
        attribute packageName : String = "HDR2.54_4";
        attribute drawingStyle : String = "connector";
        attribute stableKey : String = "2ee4edf978fbbb0d6f896fb5a27304e2";
        attribute definitionKey : String = "Components.device_J4";
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "terminal";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "terminal";
        port p2 : Contact;
        attribute pinLabel3 : String = "3";
        attribute pinRole3 : String = "terminal";
        port p3 : Contact;
        attribute pinLabel4 : String = "4";
        attribute pinRole4 : String = "terminal";
        port p4 : Contact;
    }
    part C16[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "D 区 · 转换器电源去耦电容";
        attribute nominal : String = "100nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "69eede9c30c0c28570275f29d6ac16db";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000010000000000000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R31[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "D 区 · 串行数据上拉电阻";
        attribute nominal : String = "3k3";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "1d398a5a2e31c175b482a088a2c9a415";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 3300 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R32[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "D 区 · 串行时钟上拉电阻";
        attribute nominal : String = "3k3";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "7292f3a918f69dd7f0d5d730cbf0118d";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 3300 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R33[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "D 区 · 采集第1组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "301b12b4a01ed3e765e909df46264cf1";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R34[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "D 区 · 采集第1组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "737a3c7a4c0c05f32922cf138d501c5b";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C17[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "D 区 · 采集第1组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "3b89b858f203a3e85af6ba9bb4ffbe82";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R35[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "D 区 · 采集第2组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "308ff622df9ee415269439879ffb32c6";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R36[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "D 区 · 采集第2组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "5ae855c7d3a32ba4d84a73f50c7d6389";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C18[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "D 区 · 采集第2组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "97d1731b2bb736da4e2846aae03fc541";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R37[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "D 区 · 采集第3组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "4bdfb9a439d70af531929ad722f38f11";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R38[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "D 区 · 采集第3组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "6a2224dbb8ace0b17c83591252540ba7";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C19[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "D 区 · 采集第3组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "e0c7998c34a1701cd9087a8628d97e2c";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R39[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "D 区 · 采集第4组 · 输入串联电阻";
        attribute nominal : String = "100";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "613ceb0051960b63ebb98e73bba5abc0";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part R40[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "D 区 · 采集第4组 · 输入下拉电阻";
        attribute nominal : String = "100k";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "24e52c357269675821f3d6e1c4d074c4";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 100000 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C20[1] {
        attribute componentType : String = "C0805";
        attribute labelText : String = "D 区 · 采集第4组 · 输入滤波电容";
        attribute nominal : String = "10nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "f347f03ef3f9a2c341137194f87d932f";
        attribute definitionKey : String = "Components.device_C0805";
        attribute capacitanceNominal : CapacitanceValue = 0.00000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    connection wire_U1_1 connect U1.p1 to nets.n_GND;
    connection wire_U1_3 connect U1.p3 to nets.n_GND;
    connection wire_U1_4 connect U1.p4 to nets.n_A_AIN0;
    connection wire_U1_5 connect U1.p5 to nets.n_A_AIN1;
    connection wire_U1_6 connect U1.p6 to nets.n_A_AIN2;
    connection wire_U1_7 connect U1.p7 to nets.n_A_AIN3;
    connection wire_U1_8 connect U1.p8 to nets.n_V3V3;
    connection wire_U1_9 connect U1.p9 to nets.n_A_SDA;
    connection wire_U1_10 connect U1.p10 to nets.n_A_SCL;
    connection wire_J1_1 connect J1.p1 to nets.n_A_IN1;
    connection wire_J1_2 connect J1.p2 to nets.n_A_IN2;
    connection wire_J1_3 connect J1.p3 to nets.n_A_IN3;
    connection wire_J1_4 connect J1.p4 to nets.n_A_IN4;
    connection wire_J1_5 connect J1.p5 to nets.n_GND;
    connection wire_J2_1 connect J2.p1 to nets.n_V3V3;
    connection wire_J2_2 connect J2.p2 to nets.n_GND;
    connection wire_J2_3 connect J2.p3 to nets.n_A_SDA;
    connection wire_J2_4 connect J2.p4 to nets.n_A_SCL;
    connection wire_C1_1 connect C1.p1 to nets.n_V3V3;
    connection wire_C1_2 connect C1.p2 to nets.n_GND;
    connection wire_R1_1 connect R1.p1 to nets.n_V3V3;
    connection wire_R1_2 connect R1.p2 to nets.n_A_SDA;
    connection wire_R2_1 connect R2.p1 to nets.n_V3V3;
    connection wire_R2_2 connect R2.p2 to nets.n_A_SCL;
    connection wire_R3_1 connect R3.p1 to nets.n_A_IN1;
    connection wire_R3_2 connect R3.p2 to nets.n_A_AIN0;
    connection wire_R4_1 connect R4.p1 to nets.n_A_AIN0;
    connection wire_R4_2 connect R4.p2 to nets.n_GND;
    connection wire_C2_1 connect C2.p1 to nets.n_A_AIN0;
    connection wire_C2_2 connect C2.p2 to nets.n_GND;
    connection wire_R5_1 connect R5.p1 to nets.n_A_IN2;
    connection wire_R5_2 connect R5.p2 to nets.n_A_AIN1;
    connection wire_R6_1 connect R6.p1 to nets.n_A_AIN1;
    connection wire_R6_2 connect R6.p2 to nets.n_GND;
    connection wire_C3_1 connect C3.p1 to nets.n_A_AIN1;
    connection wire_C3_2 connect C3.p2 to nets.n_GND;
    connection wire_R7_1 connect R7.p1 to nets.n_A_IN3;
    connection wire_R7_2 connect R7.p2 to nets.n_A_AIN2;
    connection wire_R8_1 connect R8.p1 to nets.n_A_AIN2;
    connection wire_R8_2 connect R8.p2 to nets.n_GND;
    connection wire_C4_1 connect C4.p1 to nets.n_A_AIN2;
    connection wire_C4_2 connect C4.p2 to nets.n_GND;
    connection wire_R9_1 connect R9.p1 to nets.n_A_IN4;
    connection wire_R9_2 connect R9.p2 to nets.n_A_AIN3;
    connection wire_R10_1 connect R10.p1 to nets.n_A_AIN3;
    connection wire_R10_2 connect R10.p2 to nets.n_GND;
    connection wire_C5_1 connect C5.p1 to nets.n_A_AIN3;
    connection wire_C5_2 connect C5.p2 to nets.n_GND;
    connection wire_U2_1 connect U2.p1 to nets.n_GND;
    connection wire_U2_3 connect U2.p3 to nets.n_GND;
    connection wire_U2_4 connect U2.p4 to nets.n_B_AIN0;
    connection wire_U2_5 connect U2.p5 to nets.n_B_AIN1;
    connection wire_U2_6 connect U2.p6 to nets.n_B_AIN2;
    connection wire_U2_7 connect U2.p7 to nets.n_B_AIN3;
    connection wire_U2_8 connect U2.p8 to nets.n_V3V3;
    connection wire_U2_9 connect U2.p9 to nets.n_B_SDA;
    connection wire_U2_10 connect U2.p10 to nets.n_B_SCL;
    connection wire_J3_1 connect J3.p1 to nets.n_B_IN1;
    connection wire_J3_2 connect J3.p2 to nets.n_B_IN2;
    connection wire_J3_3 connect J3.p3 to nets.n_B_IN3;
    connection wire_J3_4 connect J3.p4 to nets.n_B_IN4;
    connection wire_J3_5 connect J3.p5 to nets.n_GND;
    connection wire_J4_1 connect J4.p1 to nets.n_V3V3;
    connection wire_J4_2 connect J4.p2 to nets.n_GND;
    connection wire_J4_3 connect J4.p3 to nets.n_B_SDA;
    connection wire_J4_4 connect J4.p4 to nets.n_B_SCL;
    connection wire_C6_1 connect C6.p1 to nets.n_V3V3;
    connection wire_C6_2 connect C6.p2 to nets.n_GND;
    connection wire_R11_1 connect R11.p1 to nets.n_V3V3;
    connection wire_R11_2 connect R11.p2 to nets.n_B_SDA;
    connection wire_R12_1 connect R12.p1 to nets.n_V3V3;
    connection wire_R12_2 connect R12.p2 to nets.n_B_SCL;
    connection wire_R13_1 connect R13.p1 to nets.n_B_IN1;
    connection wire_R13_2 connect R13.p2 to nets.n_B_AIN0;
    connection wire_R14_1 connect R14.p1 to nets.n_B_AIN0;
    connection wire_R14_2 connect R14.p2 to nets.n_GND;
    connection wire_C7_1 connect C7.p1 to nets.n_B_AIN0;
    connection wire_C7_2 connect C7.p2 to nets.n_GND;
    connection wire_R15_1 connect R15.p1 to nets.n_B_IN2;
    connection wire_R15_2 connect R15.p2 to nets.n_B_AIN1;
    connection wire_R16_1 connect R16.p1 to nets.n_B_AIN1;
    connection wire_R16_2 connect R16.p2 to nets.n_GND;
    connection wire_C8_1 connect C8.p1 to nets.n_B_AIN1;
    connection wire_C8_2 connect C8.p2 to nets.n_GND;
    connection wire_R17_1 connect R17.p1 to nets.n_B_IN3;
    connection wire_R17_2 connect R17.p2 to nets.n_B_AIN2;
    connection wire_R18_1 connect R18.p1 to nets.n_B_AIN2;
    connection wire_R18_2 connect R18.p2 to nets.n_GND;
    connection wire_C9_1 connect C9.p1 to nets.n_B_AIN2;
    connection wire_C9_2 connect C9.p2 to nets.n_GND;
    connection wire_R19_1 connect R19.p1 to nets.n_B_IN4;
    connection wire_R19_2 connect R19.p2 to nets.n_B_AIN3;
    connection wire_R20_1 connect R20.p1 to nets.n_B_AIN3;
    connection wire_R20_2 connect R20.p2 to nets.n_GND;
    connection wire_C10_1 connect C10.p1 to nets.n_B_AIN3;
    connection wire_C10_2 connect C10.p2 to nets.n_GND;
    connection wire_U3_1 connect U3.p1 to nets.n_GND;
    connection wire_U3_3 connect U3.p3 to nets.n_GND;
    connection wire_U3_4 connect U3.p4 to nets.n_C_AIN0;
    connection wire_U3_5 connect U3.p5 to nets.n_C_AIN1;
    connection wire_U3_6 connect U3.p6 to nets.n_C_AIN2;
    connection wire_U3_7 connect U3.p7 to nets.n_C_AIN3;
    connection wire_U3_8 connect U3.p8 to nets.n_V3V3;
    connection wire_U3_9 connect U3.p9 to nets.n_C_SDA;
    connection wire_U3_10 connect U3.p10 to nets.n_C_SCL;
    connection wire_J5_1 connect J5.p1 to nets.n_C_IN1;
    connection wire_J5_2 connect J5.p2 to nets.n_C_IN2;
    connection wire_J5_3 connect J5.p3 to nets.n_C_IN3;
    connection wire_J5_4 connect J5.p4 to nets.n_C_IN4;
    connection wire_J5_5 connect J5.p5 to nets.n_GND;
    connection wire_J6_1 connect J6.p1 to nets.n_V3V3;
    connection wire_J6_2 connect J6.p2 to nets.n_GND;
    connection wire_J6_3 connect J6.p3 to nets.n_C_SDA;
    connection wire_J6_4 connect J6.p4 to nets.n_C_SCL;
    connection wire_C11_1 connect C11.p1 to nets.n_V3V3;
    connection wire_C11_2 connect C11.p2 to nets.n_GND;
    connection wire_R21_1 connect R21.p1 to nets.n_V3V3;
    connection wire_R21_2 connect R21.p2 to nets.n_C_SDA;
    connection wire_R22_1 connect R22.p1 to nets.n_V3V3;
    connection wire_R22_2 connect R22.p2 to nets.n_C_SCL;
    connection wire_R23_1 connect R23.p1 to nets.n_C_IN1;
    connection wire_R23_2 connect R23.p2 to nets.n_C_AIN0;
    connection wire_R24_1 connect R24.p1 to nets.n_C_AIN0;
    connection wire_R24_2 connect R24.p2 to nets.n_GND;
    connection wire_C12_1 connect C12.p1 to nets.n_C_AIN0;
    connection wire_C12_2 connect C12.p2 to nets.n_GND;
    connection wire_R25_1 connect R25.p1 to nets.n_C_IN2;
    connection wire_R25_2 connect R25.p2 to nets.n_C_AIN1;
    connection wire_R26_1 connect R26.p1 to nets.n_C_AIN1;
    connection wire_R26_2 connect R26.p2 to nets.n_GND;
    connection wire_C13_1 connect C13.p1 to nets.n_C_AIN1;
    connection wire_C13_2 connect C13.p2 to nets.n_GND;
    connection wire_R27_1 connect R27.p1 to nets.n_C_IN3;
    connection wire_R27_2 connect R27.p2 to nets.n_C_AIN2;
    connection wire_R28_1 connect R28.p1 to nets.n_C_AIN2;
    connection wire_R28_2 connect R28.p2 to nets.n_GND;
    connection wire_C14_1 connect C14.p1 to nets.n_C_AIN2;
    connection wire_C14_2 connect C14.p2 to nets.n_GND;
    connection wire_R29_1 connect R29.p1 to nets.n_C_IN4;
    connection wire_R29_2 connect R29.p2 to nets.n_C_AIN3;
    connection wire_R30_1 connect R30.p1 to nets.n_C_AIN3;
    connection wire_R30_2 connect R30.p2 to nets.n_GND;
    connection wire_C15_1 connect C15.p1 to nets.n_C_AIN3;
    connection wire_C15_2 connect C15.p2 to nets.n_GND;
    connection wire_U4_1 connect U4.p1 to nets.n_GND;
    connection wire_U4_3 connect U4.p3 to nets.n_GND;
    connection wire_U4_4 connect U4.p4 to nets.n_D_AIN0;
    connection wire_U4_5 connect U4.p5 to nets.n_D_AIN1;
    connection wire_U4_6 connect U4.p6 to nets.n_D_AIN2;
    connection wire_U4_7 connect U4.p7 to nets.n_D_AIN3;
    connection wire_U4_8 connect U4.p8 to nets.n_V3V3;
    connection wire_U4_9 connect U4.p9 to nets.n_D_SDA;
    connection wire_U4_10 connect U4.p10 to nets.n_D_SCL;
    connection wire_J7_1 connect J7.p1 to nets.n_D_IN1;
    connection wire_J7_2 connect J7.p2 to nets.n_D_IN2;
    connection wire_J7_3 connect J7.p3 to nets.n_D_IN3;
    connection wire_J7_4 connect J7.p4 to nets.n_D_IN4;
    connection wire_J7_5 connect J7.p5 to nets.n_GND;
    connection wire_J8_1 connect J8.p1 to nets.n_V3V3;
    connection wire_J8_2 connect J8.p2 to nets.n_GND;
    connection wire_J8_3 connect J8.p3 to nets.n_D_SDA;
    connection wire_J8_4 connect J8.p4 to nets.n_D_SCL;
    connection wire_C16_1 connect C16.p1 to nets.n_V3V3;
    connection wire_C16_2 connect C16.p2 to nets.n_GND;
    connection wire_R31_1 connect R31.p1 to nets.n_V3V3;
    connection wire_R31_2 connect R31.p2 to nets.n_D_SDA;
    connection wire_R32_1 connect R32.p1 to nets.n_V3V3;
    connection wire_R32_2 connect R32.p2 to nets.n_D_SCL;
    connection wire_R33_1 connect R33.p1 to nets.n_D_IN1;
    connection wire_R33_2 connect R33.p2 to nets.n_D_AIN0;
    connection wire_R34_1 connect R34.p1 to nets.n_D_AIN0;
    connection wire_R34_2 connect R34.p2 to nets.n_GND;
    connection wire_C17_1 connect C17.p1 to nets.n_D_AIN0;
    connection wire_C17_2 connect C17.p2 to nets.n_GND;
    connection wire_R35_1 connect R35.p1 to nets.n_D_IN2;
    connection wire_R35_2 connect R35.p2 to nets.n_D_AIN1;
    connection wire_R36_1 connect R36.p1 to nets.n_D_AIN1;
    connection wire_R36_2 connect R36.p2 to nets.n_GND;
    connection wire_C18_1 connect C18.p1 to nets.n_D_AIN1;
    connection wire_C18_2 connect C18.p2 to nets.n_GND;
    connection wire_R37_1 connect R37.p1 to nets.n_D_IN3;
    connection wire_R37_2 connect R37.p2 to nets.n_D_AIN2;
    connection wire_R38_1 connect R38.p1 to nets.n_D_AIN2;
    connection wire_R38_2 connect R38.p2 to nets.n_GND;
    connection wire_C19_1 connect C19.p1 to nets.n_D_AIN2;
    connection wire_C19_2 connect C19.p2 to nets.n_GND;
    connection wire_R39_1 connect R39.p1 to nets.n_D_IN4;
    connection wire_R39_2 connect R39.p2 to nets.n_D_AIN3;
    connection wire_R40_1 connect R40.p1 to nets.n_D_AIN3;
    connection wire_R40_2 connect R40.p2 to nets.n_GND;
    connection wire_C20_1 connect C20.p1 to nets.n_D_AIN3;
    connection wire_C20_2 connect C20.p2 to nets.n_GND;
    assert constraint minimumTrace { board.trackWidth >= 0.16 [mm] }
    assert constraint minimumSpacing { board.spacing >= 0.16 [mm] }
    assert constraint fitsWidth { board.boardWidth > board.trackWidth + board.spacing }
    assert constraint fitsHeight { board.boardHeight > board.trackWidth + board.spacing }
}
