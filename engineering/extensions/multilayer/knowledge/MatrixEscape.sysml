package MatrixEscape {
    private import ScalarValues::*;
    private import ISQ::*;
    private import SI::*;
    // 无源方形球栅的试验扇出。外圈直接布线，内圈按所在象限朝外斜引。
    // 每个内圈接点从顶层到一只贯通孔，孔中心为相邻四个球栅焊盘的中心。
    part fanout[1] {
        attribute enabled : Boolean = true;
        attribute directRows : Integer = 1;
        attribute pitchRatio : Real = 0.5;
        attribute requireLowerTrace : Boolean = true;
        attribute placementTolerance : LengthValue = 0.0001 [mm];
        attribute referenceTitle : String = "NXP AN5126 Table 1 / AN1231 Figure 1a";
        attribute padReference : String = "https://www.nxp.com/docs/en/application-note/AN5126.pdf";
        attribute escapeReference : String = "https://www.nxp.com/docs/en/application-note/AN1231.pdf";
    }
    constraint def UseBarrel {
        in enabled : Boolean;
        in occupied : Boolean;
        in ringIndex : Integer;
        in copperRows : Integer;
        enabled and occupied and ringIndex >= copperRows
    }
    calc def EscapeOffset {
        in landPitchMm : Real;
        in spacingRatio : Real;
        return : Real;
        landPitchMm * spacingRatio
    }
    constraint def BarrelAccess {
        in separationMm : Real;
        in landDiameterMm : Real;
        in outsideDiameterMm : Real;
        in minimumGapMm : Real;
        separationMm >= (landDiameterMm + outsideDiameterMm) / 2 + minimumGapMm
    }
    constraint def VerifiedEscape {
        in hasStub : Boolean;
        in hasBarrel : Boolean;
        in lowerContact : Boolean;
        in requireLower : Boolean;
        hasStub and hasBarrel and (not requireLower or lowerContact)
    }
}
