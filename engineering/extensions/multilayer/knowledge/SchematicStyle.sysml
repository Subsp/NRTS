package SchematicStyle {
    private import ScalarValues::*;
    // 原理图符号、分组和版面。坐标是编辑器原理图单位，独立于电路板长度。分组只影响图面，电气归网由设计连接决定。
    part pageStyle[1] {
        attribute nodeGrid : Integer = 10;
        attribute largeRailAfter : Integer = 12;
        attribute maxSignalBank : Integer = 4;
        attribute maxSupplyBank : Integer = 3;
        attribute minBank : Integer = 2;
        attribute initialExtent : Integer = 84;
        attribute verticalGap : Integer = 55;
        attribute terminalMargin : Integer = 26;
        attribute pinTextChar : Real = 4.35;
        attribute maxNameExtent : Integer = 150;
        attribute latinWidth : Real = 3.7;
        attribute cjkWidth : Real = 6.2;
        attribute labelMargin : Integer = 8;
        attribute unitClearance : Integer = 6;
        attribute minColumns : Integer = 2;
        attribute maxColumns : Integer = 6;
        attribute aspectTarget : Real = 1.1;
        attribute singleRowThrough : Integer = 3;
        attribute minimumCanvas : Integer = 380;
        attribute headingDepth : Integer = 72;
        attribute footerDepth : Integer = 36;
        attribute groupGap : Integer = 8;
        attribute anchorInset : Integer = 29;
        attribute minLabelLeader : Integer = 20;
        attribute netTextChar : Real = 4.25;
        attribute leadSpacing : Integer = 7;
        attribute linkHeight : Integer = 75;
        attribute cornerExit : Integer = 15;
        attribute boxPadding : Integer = 3;
        attribute groupOffset : Integer = 2;
        attribute labelOffsetX : Integer = 4;
        attribute labelOffsetY : Integer = 3;
    }
    part gridTuning[1] {
        part order1[1] {
            attribute firstCount : Integer = 7;
            attribute lastCount : Integer = 15;
            attribute fixedDevices : Integer = 0;
            attribute columnCount : Integer = 4;
        }
        part order2[1] {
            attribute firstCount : Integer = 13;
            attribute lastCount : Integer = 18;
            attribute fixedDevices : Integer = 5;
            attribute columnCount : Integer = 5;
        }
        part order3[1] {
            attribute firstCount : Integer = 1;
            attribute lastCount : Integer = 4;
            attribute fixedDevices : Integer = 0;
            attribute columnCount : Integer = 3;
        }
        attribute maxActiveBlock : Integer = 5;
    }
    part placementRank[1] {
        part pref1[1] {
            attribute edgeName : String = "left";
            attribute rankOrder : Integer = 0;
        }
        part pref2[1] {
            attribute edgeName : String = "top";
            attribute rankOrder : Integer = 1;
        }
        part pref3[1] {
            attribute edgeName : String = "free";
            attribute rankOrder : Integer = 2;
        }
        part pref4[1] {
            attribute edgeName : String = "bottom";
            attribute rankOrder : Integer = 3;
        }
        part pref5[1] {
            attribute edgeName : String = "right";
            attribute rankOrder : Integer = 4;
        }
    }
    part graphic_resistor[1] {
        attribute symbolName : String = "resistor";
        attribute styleKind : String = "vector";
        attribute passiveBank : Boolean = true;
        attribute halfSpan : Integer = 20;
        attribute halfHeight : Integer = 12;
        attribute showName : Boolean = false;
        part terminal1[1] {
            attribute sideCode : Integer = -1;
            attribute ordinate : Integer = 0;
        }
        part terminal2[1] {
            attribute sideCode : Integer = 1;
            attribute ordinate : Integer = 0;
        }
        part stroke1[1] {
            part vertex1[1] {
                attribute xValue : Integer = -20;
                attribute yValue : Integer = 0;
            }
            part vertex2[1] {
                attribute xValue : Integer = -16;
                attribute yValue : Integer = 0;
            }
            part vertex3[1] {
                attribute xValue : Integer = -16;
                attribute yValue : Integer = -5;
            }
            part vertex4[1] {
                attribute xValue : Integer = 16;
                attribute yValue : Integer = -5;
            }
            part vertex5[1] {
                attribute xValue : Integer = 16;
                attribute yValue : Integer = 5;
            }
            part vertex6[1] {
                attribute xValue : Integer = -16;
                attribute yValue : Integer = 5;
            }
            part vertex7[1] {
                attribute xValue : Integer = -16;
                attribute yValue : Integer = 0;
            }
        }
        part stroke2[1] {
            part vertex1[1] {
                attribute xValue : Integer = 16;
                attribute yValue : Integer = 0;
            }
            part vertex2[1] {
                attribute xValue : Integer = 20;
                attribute yValue : Integer = 0;
            }
        }
    }
    part graphic_capacitor[1] {
        attribute symbolName : String = "capacitor";
        attribute styleKind : String = "vector";
        attribute passiveBank : Boolean = true;
        attribute halfSpan : Integer = 20;
        attribute halfHeight : Integer = 12;
        attribute showName : Boolean = false;
        part terminal1[1] {
            attribute sideCode : Integer = -1;
            attribute ordinate : Integer = 0;
        }
        part terminal2[1] {
            attribute sideCode : Integer = 1;
            attribute ordinate : Integer = 0;
        }
        part stroke1[1] {
            part vertex1[1] {
                attribute xValue : Integer = -20;
                attribute yValue : Integer = 0;
            }
            part vertex2[1] {
                attribute xValue : Integer = -4;
                attribute yValue : Integer = 0;
            }
        }
        part stroke2[1] {
            part vertex1[1] {
                attribute xValue : Integer = -4;
                attribute yValue : Integer = -10;
            }
            part vertex2[1] {
                attribute xValue : Integer = -4;
                attribute yValue : Integer = 10;
            }
        }
        part stroke3[1] {
            part vertex1[1] {
                attribute xValue : Integer = 4;
                attribute yValue : Integer = -10;
            }
            part vertex2[1] {
                attribute xValue : Integer = 4;
                attribute yValue : Integer = 10;
            }
        }
        part stroke4[1] {
            part vertex1[1] {
                attribute xValue : Integer = 4;
                attribute yValue : Integer = 0;
            }
            part vertex2[1] {
                attribute xValue : Integer = 20;
                attribute yValue : Integer = 0;
            }
        }
    }
    part graphic_diode[1] {
        attribute symbolName : String = "diode";
        attribute styleKind : String = "vector";
        attribute passiveBank : Boolean = true;
        attribute halfSpan : Integer = 20;
        attribute halfHeight : Integer = 12;
        attribute showName : Boolean = false;
        part terminal1[1] {
            attribute sideCode : Integer = -1;
            attribute ordinate : Integer = 0;
        }
        part terminal2[1] {
            attribute sideCode : Integer = 1;
            attribute ordinate : Integer = 0;
        }
        part stroke1[1] {
            part vertex1[1] {
                attribute xValue : Integer = -20;
                attribute yValue : Integer = 0;
            }
            part vertex2[1] {
                attribute xValue : Integer = -9;
                attribute yValue : Integer = 0;
            }
        }
        part stroke2[1] {
            part vertex1[1] {
                attribute xValue : Integer = -9;
                attribute yValue : Integer = -9;
            }
            part vertex2[1] {
                attribute xValue : Integer = -9;
                attribute yValue : Integer = 9;
            }
        }
        part stroke3[1] {
            part vertex1[1] {
                attribute xValue : Integer = -9;
                attribute yValue : Integer = 0;
            }
            part vertex2[1] {
                attribute xValue : Integer = 9;
                attribute yValue : Integer = -9;
            }
            part vertex3[1] {
                attribute xValue : Integer = 9;
                attribute yValue : Integer = 9;
            }
            part vertex4[1] {
                attribute xValue : Integer = -9;
                attribute yValue : Integer = 0;
            }
        }
        part stroke4[1] {
            part vertex1[1] {
                attribute xValue : Integer = 9;
                attribute yValue : Integer = 0;
            }
            part vertex2[1] {
                attribute xValue : Integer = 20;
                attribute yValue : Integer = 0;
            }
        }
    }
    part graphic_inductor[1] {
        attribute symbolName : String = "inductor";
        attribute styleKind : String = "vector";
        attribute passiveBank : Boolean = true;
        attribute halfSpan : Integer = 20;
        attribute halfHeight : Integer = 12;
        attribute showName : Boolean = false;
        part terminal1[1] {
            attribute sideCode : Integer = -1;
            attribute ordinate : Integer = 0;
        }
        part terminal2[1] {
            attribute sideCode : Integer = 1;
            attribute ordinate : Integer = 0;
        }
        part stroke1[1] {
            part vertex1[1] {
                attribute xValue : Integer = -20;
                attribute yValue : Integer = 0;
            }
            part vertex2[1] {
                attribute xValue : Integer = -19;
                attribute yValue : Real = -2.47;
            }
            part vertex3[1] {
                attribute xValue : Integer = -18;
                attribute yValue : Real = -4.7;
            }
            part vertex4[1] {
                attribute xValue : Integer = -17;
                attribute yValue : Real = -6.47;
            }
            part vertex5[1] {
                attribute xValue : Integer = -16;
                attribute yValue : Real = -7.61;
            }
            part vertex6[1] {
                attribute xValue : Integer = -15;
                attribute yValue : Integer = -8;
            }
            part vertex7[1] {
                attribute xValue : Integer = -14;
                attribute yValue : Real = -7.61;
            }
            part vertex8[1] {
                attribute xValue : Integer = -13;
                attribute yValue : Real = -6.47;
            }
            part vertex9[1] {
                attribute xValue : Integer = -12;
                attribute yValue : Real = -4.7;
            }
            part vertex10[1] {
                attribute xValue : Integer = -11;
                attribute yValue : Real = -2.47;
            }
            part vertex11[1] {
                attribute xValue : Integer = -10;
                attribute yValue : Integer = 0;
            }
            part vertex12[1] {
                attribute xValue : Integer = -9;
                attribute yValue : Real = -2.47;
            }
            part vertex13[1] {
                attribute xValue : Integer = -8;
                attribute yValue : Real = -4.7;
            }
            part vertex14[1] {
                attribute xValue : Integer = -7;
                attribute yValue : Real = -6.47;
            }
            part vertex15[1] {
                attribute xValue : Integer = -6;
                attribute yValue : Real = -7.61;
            }
            part vertex16[1] {
                attribute xValue : Integer = -5;
                attribute yValue : Integer = -8;
            }
            part vertex17[1] {
                attribute xValue : Integer = -4;
                attribute yValue : Real = -7.61;
            }
            part vertex18[1] {
                attribute xValue : Integer = -3;
                attribute yValue : Real = -6.47;
            }
            part vertex19[1] {
                attribute xValue : Integer = -2;
                attribute yValue : Real = -4.7;
            }
            part vertex20[1] {
                attribute xValue : Integer = -1;
                attribute yValue : Real = -2.47;
            }
            part vertex21[1] {
                attribute xValue : Integer = 0;
                attribute yValue : Integer = 0;
            }
            part vertex22[1] {
                attribute xValue : Integer = 1;
                attribute yValue : Real = -2.47;
            }
            part vertex23[1] {
                attribute xValue : Integer = 2;
                attribute yValue : Real = -4.7;
            }
            part vertex24[1] {
                attribute xValue : Integer = 3;
                attribute yValue : Real = -6.47;
            }
            part vertex25[1] {
                attribute xValue : Integer = 4;
                attribute yValue : Real = -7.61;
            }
            part vertex26[1] {
                attribute xValue : Integer = 5;
                attribute yValue : Integer = -8;
            }
            part vertex27[1] {
                attribute xValue : Integer = 6;
                attribute yValue : Real = -7.61;
            }
            part vertex28[1] {
                attribute xValue : Integer = 7;
                attribute yValue : Real = -6.47;
            }
            part vertex29[1] {
                attribute xValue : Integer = 8;
                attribute yValue : Real = -4.7;
            }
            part vertex30[1] {
                attribute xValue : Integer = 9;
                attribute yValue : Real = -2.47;
            }
            part vertex31[1] {
                attribute xValue : Integer = 10;
                attribute yValue : Integer = 0;
            }
            part vertex32[1] {
                attribute xValue : Integer = 11;
                attribute yValue : Real = -2.47;
            }
            part vertex33[1] {
                attribute xValue : Integer = 12;
                attribute yValue : Real = -4.7;
            }
            part vertex34[1] {
                attribute xValue : Integer = 13;
                attribute yValue : Real = -6.47;
            }
            part vertex35[1] {
                attribute xValue : Integer = 14;
                attribute yValue : Real = -7.61;
            }
            part vertex36[1] {
                attribute xValue : Integer = 15;
                attribute yValue : Integer = -8;
            }
            part vertex37[1] {
                attribute xValue : Integer = 16;
                attribute yValue : Real = -7.61;
            }
            part vertex38[1] {
                attribute xValue : Integer = 17;
                attribute yValue : Real = -6.47;
            }
            part vertex39[1] {
                attribute xValue : Integer = 18;
                attribute yValue : Real = -4.7;
            }
            part vertex40[1] {
                attribute xValue : Integer = 19;
                attribute yValue : Real = -2.47;
            }
            part vertex41[1] {
                attribute xValue : Integer = 20;
                attribute yValue : Integer = 0;
            }
        }
    }
    part graphic_led[1] {
        attribute symbolName : String = "led";
        attribute styleKind : String = "vector";
        attribute passiveBank : Boolean = true;
        attribute halfSpan : Integer = 20;
        attribute halfHeight : Integer = 12;
        attribute showName : Boolean = false;
        part terminal1[1] {
            attribute sideCode : Integer = -1;
            attribute ordinate : Integer = 0;
        }
        part terminal2[1] {
            attribute sideCode : Integer = 1;
            attribute ordinate : Integer = 0;
        }
        part stroke1[1] {
            part vertex1[1] {
                attribute xValue : Integer = -20;
                attribute yValue : Integer = 0;
            }
            part vertex2[1] {
                attribute xValue : Integer = -9;
                attribute yValue : Integer = 0;
            }
        }
        part stroke2[1] {
            part vertex1[1] {
                attribute xValue : Integer = -9;
                attribute yValue : Integer = -9;
            }
            part vertex2[1] {
                attribute xValue : Integer = -9;
                attribute yValue : Integer = 9;
            }
        }
        part stroke3[1] {
            part vertex1[1] {
                attribute xValue : Integer = -9;
                attribute yValue : Integer = 0;
            }
            part vertex2[1] {
                attribute xValue : Integer = 9;
                attribute yValue : Integer = -9;
            }
            part vertex3[1] {
                attribute xValue : Integer = 9;
                attribute yValue : Integer = 9;
            }
            part vertex4[1] {
                attribute xValue : Integer = -9;
                attribute yValue : Integer = 0;
            }
        }
        part stroke4[1] {
            part vertex1[1] {
                attribute xValue : Integer = 9;
                attribute yValue : Integer = 0;
            }
            part vertex2[1] {
                attribute xValue : Integer = 20;
                attribute yValue : Integer = 0;
            }
        }
        part stroke5[1] {
            part vertex1[1] {
                attribute xValue : Integer = -6;
                attribute yValue : Integer = 7;
            }
            part vertex2[1] {
                attribute xValue : Integer = 0;
                attribute yValue : Integer = 13;
            }
            part vertex3[1] {
                attribute xValue : Integer = -3;
                attribute yValue : Integer = 13;
            }
        }
        part stroke6[1] {
            part vertex1[1] {
                attribute xValue : Integer = 0;
                attribute yValue : Integer = 13;
            }
            part vertex2[1] {
                attribute xValue : Integer = 0;
                attribute yValue : Integer = 10;
            }
        }
        part stroke7[1] {
            part vertex1[1] {
                attribute xValue : Integer = 1;
                attribute yValue : Integer = 7;
            }
            part vertex2[1] {
                attribute xValue : Integer = 7;
                attribute yValue : Integer = 13;
            }
            part vertex3[1] {
                attribute xValue : Integer = 4;
                attribute yValue : Integer = 13;
            }
        }
        part stroke8[1] {
            part vertex1[1] {
                attribute xValue : Integer = 7;
                attribute yValue : Integer = 13;
            }
            part vertex2[1] {
                attribute xValue : Integer = 7;
                attribute yValue : Integer = 10;
            }
        }
    }
    part graphic_connector[1] {
        attribute symbolName : String = "connector";
        attribute styleKind : String = "singleRow";
        attribute passiveBank : Boolean = false;
        attribute halfSpan : Integer = 10;
        attribute minHeight : Integer = 14;
        attribute clearanceUnits : Integer = 2;
        attribute reverseEdge : String = "right";
        attribute showName : Boolean = false;
        attribute markLeft : Integer = -4;
        attribute markRight : Integer = 3;
        attribute markRadius : Integer = 3;
    }
    part graphic_box[1] {
        attribute symbolName : String = "box";
        attribute styleKind : String = "splitRow";
        attribute passiveBank : Boolean = false;
        attribute minSpan : Integer = 38;
        attribute maxSpan : Integer = 89;
        attribute nameWidth : Integer = 5;
        attribute horizontalPadding : Integer = 12;
        attribute clearanceUnits : Integer = 3;
        attribute showName : Boolean = true;
    }
    part graphic_mos[1] {
        attribute symbolName : String = "mos";
        attribute styleKind : String = "splitRow";
        attribute passiveBank : Boolean = false;
        attribute minSpan : Integer = 38;
        attribute maxSpan : Integer = 89;
        attribute nameWidth : Integer = 5;
        attribute horizontalPadding : Integer = 12;
        attribute clearanceUnits : Integer = 3;
        attribute showName : Boolean = true;
    }
}
