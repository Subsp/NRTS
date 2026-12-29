package Circuit {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;
    port def Contact;
    part board[1] {
        attribute projectName : String = "电阻电容低通试片";
        attribute designPurpose : String = "公开合成电路，用于复核模型连接、分层布线与几何检查。";
        attribute designKey : String = "3d2c7c5303ca331d42dbde409a922116";
        attribute boardWidth : LengthValue = 32 [mm];
        attribute boardHeight : LengthValue = 18 [mm];
        attribute trackWidth : LengthValue = 0.22 [mm];
        attribute spacing : LengthValue = 0.2 [mm];
        attribute stackKey : String = "S2";
        attribute copperCount : Integer = 2;
        attribute groundPlanes : Integer = 0;
        attribute nominalHeight : LengthValue = 1.6 [mm];
        attribute platedHoleType : String = "NORMAL";
        attribute foil1EditorId : Integer = 1;
        attribute foil1Reference : String = "";
        attribute foil1Copper : LengthValue = 0.035 [mm];
        attribute foil1DielectricBelow : LengthValue = 1.51 [mm];
        attribute foil2EditorId : Integer = 2;
        attribute foil2Reference : String = "";
        attribute foil2Copper : LengthValue = 0.035 [mm];
        attribute foil2DielectricBelow : LengthValue = 0 [mm];
        attribute knowledgeRevision : String = "2864876a2a3e0b1c1fcb812a652d825a9303f92732c3d2e321abf2e2cad7da86";
        attribute note1 : String = "简化几何只供算法试验。封装、层叠及电气模型均须按实际项目复核。";
    }
    part supply1[1] {
        attribute itemNet : String = "GND";
        attribute itemVolts : ElectricPotentialValue = 0 [V];
    }
    part experiment1[1] {
        attribute itemKind : String = "ac";
        attribute itemSource : String = "VIN";
        attribute itemTarget : String = "VOUT";
        attribute itemAt : Real = 1000;
        attribute itemLow : Real = 0.684;
        attribute itemHigh : Real = 0.727;
    }
    part nets[1] {
        port n_GND : Contact;
        port n_VIN : Contact;
        port n_VOUT : Contact;
    }
    part J1[1] {
        attribute componentType : String = "J2";
        attribute labelText : String = "传感器输入排针";
        attribute nominal : String = "2.54 mm";
        attribute edgePreference : String = "left";
        attribute packageName : String = "HDR2.54_2";
        attribute drawingStyle : String = "connector";
        attribute stableKey : String = "ebb50d2350476e9d32b63943ee9439de";
        attribute definitionKey : String = "Components.device_J2";
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "terminal";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "terminal";
        port p2 : Contact;
    }
    part J2[1] {
        attribute componentType : String = "J2";
        attribute labelText : String = "滤波输出排针";
        attribute nominal : String = "2.54 mm";
        attribute edgePreference : String = "right";
        attribute packageName : String = "HDR2.54_2";
        attribute drawingStyle : String = "connector";
        attribute stableKey : String = "3f7f02fc4454308c1a52740cd9ff6e8d";
        attribute definitionKey : String = "Components.device_J2";
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "terminal";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "terminal";
        port p2 : Contact;
    }
    part R1[1] {
        attribute componentType : String = "R0805";
        attribute labelText : String = "串联滤波电阻";
        attribute nominal : String = "1k6";
        attribute edgePreference : String = "free";
        attribute packageName : String = "0805";
        attribute drawingStyle : String = "resistor";
        attribute stableKey : String = "b4e8ff92f4ef4bd6e2aac8238a97726a";
        attribute definitionKey : String = "Components.device_R0805";
        attribute resistanceNominal : ResistanceValue = 1600 [ohm];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    part C1[1] {
        attribute componentType : String = "C1206";
        attribute labelText : String = "对地滤波电容";
        attribute nominal : String = "100nF";
        attribute edgePreference : String = "free";
        attribute packageName : String = "1206";
        attribute drawingStyle : String = "capacitor";
        attribute stableKey : String = "911de60e62c6628676403cb87f6cf3e5";
        attribute definitionKey : String = "Components.device_C1206";
        attribute capacitanceNominal : CapacitanceValue = 0.00000010000000000000001 [F];
        attribute pinLabel1 : String = "1";
        attribute pinRole1 : String = "passive";
        port p1 : Contact;
        attribute pinLabel2 : String = "2";
        attribute pinRole2 : String = "passive";
        port p2 : Contact;
    }
    connection wire_J1_1 connect J1.p1 to nets.n_VIN;
    connection wire_J1_2 connect J1.p2 to nets.n_GND;
    connection wire_J2_1 connect J2.p1 to nets.n_VOUT;
    connection wire_J2_2 connect J2.p2 to nets.n_GND;
    connection wire_R1_1 connect R1.p1 to nets.n_VIN;
    connection wire_R1_2 connect R1.p2 to nets.n_VOUT;
    connection wire_C1_1 connect C1.p1 to nets.n_VOUT;
    connection wire_C1_2 connect C1.p2 to nets.n_GND;
    assert constraint minimumTrace { board.trackWidth >= 0.16 [mm] }
    assert constraint minimumSpacing { board.spacing >= 0.16 [mm] }
    assert constraint fitsWidth { board.boardWidth > board.trackWidth + board.spacing }
    assert constraint fitsHeight { board.boardHeight > board.trackWidth + board.spacing }
}
