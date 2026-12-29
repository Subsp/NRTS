package PackageGeometry {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;
    // 公开几何算例。所有尺寸均为本次试验的简化输入，不是器件厂商推荐的生产封装。
    part pattern1[1] {
        attribute landPattern : String = "0603";
        attribute outlineWidth : LengthValue = 1.6 [mm];
        attribute outlineHeight : LengthValue = 0.8 [mm];
        part bank1[1] {
            attribute across : Integer = 2;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -0.775 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 1.55 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 0.85 [mm];
            attribute padHeight : LengthValue = 0.9 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "RECT";
        }
    }
    part pattern2[1] {
        attribute landPattern : String = "0805";
        attribute outlineWidth : LengthValue = 2 [mm];
        attribute outlineHeight : LengthValue = 1.25 [mm];
        part bank1[1] {
            attribute across : Integer = 2;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -1.0 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 2.0 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.1 [mm];
            attribute padHeight : LengthValue = 1.35 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "RECT";
        }
    }
    part pattern3[1] {
        attribute landPattern : String = "1206";
        attribute outlineWidth : LengthValue = 3.2 [mm];
        attribute outlineHeight : LengthValue = 1.6 [mm];
        part bank1[1] {
            attribute across : Integer = 2;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -1.525 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 3.05 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.4 [mm];
            attribute padHeight : LengthValue = 1.75 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "RECT";
        }
    }
    part pattern4[1] {
        attribute landPattern : String = "SMB";
        attribute outlineWidth : LengthValue = 4.55 [mm];
        attribute outlineHeight : LengthValue = 3.6 [mm];
        part bank1[1] {
            attribute across : Integer = 2;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -2.175 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 4.35 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 2.0 [mm];
            attribute padHeight : LengthValue = 2.15 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "RECT";
        }
    }
    part pattern5[1] {
        attribute landPattern : String = "HDR2.54_1";
        attribute outlineWidth : LengthValue = 2.54 [mm];
        attribute outlineHeight : LengthValue = 2.54 [mm];
        part bank1[1] {
            attribute across : Integer = 1;
            attribute down : Integer = 1;
            attribute originX : LengthValue = 0.0 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 2.54 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.7 [mm];
            attribute padHeight : LengthValue = 1.7 [mm];
            attribute drillSize : LengthValue = 1.0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern6[1] {
        attribute landPattern : String = "HDR2.54_2";
        attribute outlineWidth : LengthValue = 5.08 [mm];
        attribute outlineHeight : LengthValue = 2.54 [mm];
        part bank1[1] {
            attribute across : Integer = 2;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -1.27 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 2.54 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.7 [mm];
            attribute padHeight : LengthValue = 1.7 [mm];
            attribute drillSize : LengthValue = 1.0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern7[1] {
        attribute landPattern : String = "HDR2.54_3";
        attribute outlineWidth : LengthValue = 7.62 [mm];
        attribute outlineHeight : LengthValue = 2.54 [mm];
        part bank1[1] {
            attribute across : Integer = 3;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -2.54 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 2.54 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.7 [mm];
            attribute padHeight : LengthValue = 1.7 [mm];
            attribute drillSize : LengthValue = 1.0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern8[1] {
        attribute landPattern : String = "HDR2.54_4";
        attribute outlineWidth : LengthValue = 10.16 [mm];
        attribute outlineHeight : LengthValue = 2.54 [mm];
        part bank1[1] {
            attribute across : Integer = 4;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -3.81 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 2.54 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.7 [mm];
            attribute padHeight : LengthValue = 1.7 [mm];
            attribute drillSize : LengthValue = 1.0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern9[1] {
        attribute landPattern : String = "HDR2.54_5";
        attribute outlineWidth : LengthValue = 12.7 [mm];
        attribute outlineHeight : LengthValue = 2.54 [mm];
        part bank1[1] {
            attribute across : Integer = 5;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -5.08 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 2.54 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.7 [mm];
            attribute padHeight : LengthValue = 1.7 [mm];
            attribute drillSize : LengthValue = 1.0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern10[1] {
        attribute landPattern : String = "HDR2.54_6";
        attribute outlineWidth : LengthValue = 15.24 [mm];
        attribute outlineHeight : LengthValue = 2.54 [mm];
        part bank1[1] {
            attribute across : Integer = 6;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -6.35 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 2.54 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.7 [mm];
            attribute padHeight : LengthValue = 1.7 [mm];
            attribute drillSize : LengthValue = 1.0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern11[1] {
        attribute landPattern : String = "HDR2.54_7";
        attribute outlineWidth : LengthValue = 17.78 [mm];
        attribute outlineHeight : LengthValue = 2.54 [mm];
        part bank1[1] {
            attribute across : Integer = 7;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -7.62 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 2.54 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.7 [mm];
            attribute padHeight : LengthValue = 1.7 [mm];
            attribute drillSize : LengthValue = 1.0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern12[1] {
        attribute landPattern : String = "HDR2.54_8";
        attribute outlineWidth : LengthValue = 20.32 [mm];
        attribute outlineHeight : LengthValue = 2.54 [mm];
        part bank1[1] {
            attribute across : Integer = 8;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -8.89 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 2.54 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.7 [mm];
            attribute padHeight : LengthValue = 1.7 [mm];
            attribute drillSize : LengthValue = 1.0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern13[1] {
        attribute landPattern : String = "HDR2.54_9";
        attribute outlineWidth : LengthValue = 22.86 [mm];
        attribute outlineHeight : LengthValue = 2.54 [mm];
        part bank1[1] {
            attribute across : Integer = 9;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -10.16 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 2.54 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.7 [mm];
            attribute padHeight : LengthValue = 1.7 [mm];
            attribute drillSize : LengthValue = 1.0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern14[1] {
        attribute landPattern : String = "HDR2.54_10";
        attribute outlineWidth : LengthValue = 25.4 [mm];
        attribute outlineHeight : LengthValue = 2.54 [mm];
        part bank1[1] {
            attribute across : Integer = 10;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -11.43 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 2.54 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.7 [mm];
            attribute padHeight : LengthValue = 1.7 [mm];
            attribute drillSize : LengthValue = 1.0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern15[1] {
        attribute landPattern : String = "HDR2.54_12";
        attribute outlineWidth : LengthValue = 30.48 [mm];
        attribute outlineHeight : LengthValue = 2.54 [mm];
        part bank1[1] {
            attribute across : Integer = 12;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -13.97 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 2.54 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.7 [mm];
            attribute padHeight : LengthValue = 1.7 [mm];
            attribute drillSize : LengthValue = 1.0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern16[1] {
        attribute landPattern : String = "HDR2.54_16";
        attribute outlineWidth : LengthValue = 40.64 [mm];
        attribute outlineHeight : LengthValue = 2.54 [mm];
        part bank1[1] {
            attribute across : Integer = 16;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -19.05 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 2.54 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 1.7 [mm];
            attribute padHeight : LengthValue = 1.7 [mm];
            attribute drillSize : LengthValue = 1.0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern17[1] {
        attribute landPattern : String = "TERM5.08_2";
        attribute outlineWidth : LengthValue = 10.16 [mm];
        attribute outlineHeight : LengthValue = 7.2 [mm];
        part bank1[1] {
            attribute across : Integer = 2;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -2.54 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 5.08 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 2.55 [mm];
            attribute padHeight : LengthValue = 2.55 [mm];
            attribute drillSize : LengthValue = 1.25 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern18[1] {
        attribute landPattern : String = "TERM5.08_4";
        attribute outlineWidth : LengthValue = 20.32 [mm];
        attribute outlineHeight : LengthValue = 7.2 [mm];
        part bank1[1] {
            attribute across : Integer = 4;
            attribute down : Integer = 1;
            attribute originX : LengthValue = -7.62 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 5.08 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 2.55 [mm];
            attribute padHeight : LengthValue = 2.55 [mm];
            attribute drillSize : LengthValue = 1.25 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern19[1] {
        attribute landPattern : String = "SOIC8";
        attribute outlineWidth : LengthValue = 3.9 [mm];
        attribute outlineHeight : LengthValue = 4.9 [mm];
        part bank1[1] {
            attribute across : Integer = 1;
            attribute down : Integer = 4;
            attribute originX : LengthValue = -2.675 [mm];
            attribute originY : LengthValue = 1.905 [mm];
            attribute incrementX : LengthValue = 0 [mm];
            attribute incrementY : LengthValue = -1.27 [mm];
            attribute padWidth : LengthValue = 1.6 [mm];
            attribute padHeight : LengthValue = 0.6 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "RECT";
        }
        part bank2[1] {
            attribute across : Integer = 1;
            attribute down : Integer = 4;
            attribute originX : LengthValue = 2.675 [mm];
            attribute originY : LengthValue = -1.905 [mm];
            attribute incrementX : LengthValue = 0 [mm];
            attribute incrementY : LengthValue = 1.27 [mm];
            attribute padWidth : LengthValue = 1.6 [mm];
            attribute padHeight : LengthValue = 0.6 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "RECT";
        }
    }
    part pattern20[1] {
        attribute landPattern : String = "SOIC14";
        attribute outlineWidth : LengthValue = 3.9 [mm];
        attribute outlineHeight : LengthValue = 8.6 [mm];
        part bank1[1] {
            attribute across : Integer = 1;
            attribute down : Integer = 7;
            attribute originX : LengthValue = -2.675 [mm];
            attribute originY : LengthValue = 3.81 [mm];
            attribute incrementX : LengthValue = 0 [mm];
            attribute incrementY : LengthValue = -1.27 [mm];
            attribute padWidth : LengthValue = 1.6 [mm];
            attribute padHeight : LengthValue = 0.6 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "RECT";
        }
        part bank2[1] {
            attribute across : Integer = 1;
            attribute down : Integer = 7;
            attribute originX : LengthValue = 2.675 [mm];
            attribute originY : LengthValue = -3.81 [mm];
            attribute incrementX : LengthValue = 0 [mm];
            attribute incrementY : LengthValue = 1.27 [mm];
            attribute padWidth : LengthValue = 1.6 [mm];
            attribute padHeight : LengthValue = 0.6 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "RECT";
        }
    }
    part pattern21[1] {
        attribute landPattern : String = "DGS10";
        attribute outlineWidth : LengthValue = 3.0 [mm];
        attribute outlineHeight : LengthValue = 3.0 [mm];
        part bank1[1] {
            attribute across : Integer = 1;
            attribute down : Integer = 5;
            attribute originX : LengthValue = -2.125 [mm];
            attribute originY : LengthValue = 1.0 [mm];
            attribute incrementX : LengthValue = 0 [mm];
            attribute incrementY : LengthValue = -0.5 [mm];
            attribute padWidth : LengthValue = 1.25 [mm];
            attribute padHeight : LengthValue = 0.29 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "RECT";
        }
        part bank2[1] {
            attribute across : Integer = 1;
            attribute down : Integer = 5;
            attribute originX : LengthValue = 2.125 [mm];
            attribute originY : LengthValue = -1.0 [mm];
            attribute incrementX : LengthValue = 0 [mm];
            attribute incrementY : LengthValue = 0.5 [mm];
            attribute padWidth : LengthValue = 1.25 [mm];
            attribute padHeight : LengthValue = 0.29 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "RECT";
        }
    }
    part pattern22[1] {
        attribute landPattern : String = "SOT23";
        attribute outlineWidth : LengthValue = 1.42 [mm];
        attribute outlineHeight : LengthValue = 2.9 [mm];
        part bank1[1] {
            attribute across : Integer = 1;
            attribute down : Integer = 2;
            attribute originX : LengthValue = -1.02 [mm];
            attribute originY : LengthValue = 0.95 [mm];
            attribute incrementX : LengthValue = 0 [mm];
            attribute incrementY : LengthValue = -1.9 [mm];
            attribute padWidth : LengthValue = 0.95 [mm];
            attribute padHeight : LengthValue = 0.73 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "RECT";
        }
        part bank2[1] {
            attribute across : Integer = 1;
            attribute down : Integer = 1;
            attribute originX : LengthValue = 1.02 [mm];
            attribute originY : LengthValue = 0 [mm];
            attribute incrementX : LengthValue = 0 [mm];
            attribute incrementY : LengthValue = 0 [mm];
            attribute padWidth : LengthValue = 0.95 [mm];
            attribute padHeight : LengthValue = 0.73 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "RECT";
        }
    }
    part pattern23[1] {
        attribute landPattern : String = "COUPON_100_P127";
        attribute outlineWidth : LengthValue = 13.0 [mm];
        attribute outlineHeight : LengthValue = 13.0 [mm];
        part bank1[1] {
            attribute across : Integer = 10;
            attribute down : Integer = 10;
            attribute originX : LengthValue = -5.715 [mm];
            attribute originY : LengthValue = 5.715 [mm];
            attribute incrementX : LengthValue = 1.27 [mm];
            attribute incrementY : LengthValue = -1.27 [mm];
            attribute padWidth : LengthValue = 0.635 [mm];
            attribute padHeight : LengthValue = 0.635 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
    part pattern24[1] {
        attribute landPattern : String = "COUPON_144_P127";
        attribute outlineWidth : LengthValue = 15.54 [mm];
        attribute outlineHeight : LengthValue = 15.54 [mm];
        part bank1[1] {
            attribute across : Integer = 12;
            attribute down : Integer = 12;
            attribute originX : LengthValue = -6.985 [mm];
            attribute originY : LengthValue = 6.985 [mm];
            attribute incrementX : LengthValue = 1.27 [mm];
            attribute incrementY : LengthValue = -1.27 [mm];
            attribute padWidth : LengthValue = 0.635 [mm];
            attribute padHeight : LengthValue = 0.635 [mm];
            attribute drillSize : LengthValue = 0 [mm];
            attribute padShape : String = "OVAL";
        }
    }
}
