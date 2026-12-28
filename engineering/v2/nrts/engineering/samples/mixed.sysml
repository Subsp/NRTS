package Imaging {
    port def Pixel;
    port def FastPixel;
    part Camera {
        port DATA0 : Pixel;
        port DATA1 : Pixel;
        port DATA2 : Pixel;
        port DATA3 : Pixel;
        port DATA4 : Pixel;
        port DATA5 : Pixel;
        port DATA6 : Pixel;
        port DATA7 : Pixel;
    }
    part FPGA {
        port RX0 : Pixel;
        port RX1 : Pixel;
        port RX2 : Pixel;
        port RX3 : Pixel;
        port RX4 : Pixel;
        port RX5 : Pixel;
        port RX6 : Pixel;
        port RX7 : Pixel;
        port RX8 : Pixel;
        port RX9 : Pixel;
        port RX10 : Pixel;
    }
    connection Wire0 connect Camera.DATA0 to FPGA.RX0;
    connection Wire1 connect Camera.DATA1 to FPGA.RX1;
    connection Wire2 connect Camera.DATA2 to FPGA.RX9;
    connection Wire3 connect Camera.DATA3 to FPGA.RX3;
    connection Wire4 connect Camera.DATA4 to FPGA.RX4;
    connection Wire5 connect Camera.DATA5 to FPGA.RX5;
    connection Wire6 connect Camera.DATA6 to FPGA.RX6;
    connection Wire7 connect Camera.DATA7 to FPGA.RX7;
    connection Tap6 connect Camera.DATA6 to FPGA.RX10;
}
