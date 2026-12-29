package Imaging {
    port def Pixel;
    port def FastPixel;
    part Camera {
        port DATA0 : Pixel;
        port DATA1 : Pixel;
        port DATA2 : Pixel;
        port DATA3 : Pixel;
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
    connection Wire2 connect Camera.DATA2 to FPGA.RX2;
    connection Wire3 connect Camera.DATA3 to FPGA.RX3;
}
