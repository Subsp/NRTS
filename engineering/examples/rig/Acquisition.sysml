// Reproducible public training model. No connection to a physical system.
package AcquisitionRig {
    private import ScalarValues::*;
    port def Sample;
    part source {
        port output : Sample;
        attribute width : Integer = 1920;
        attribute height : Integer = 1080;
        attribute sampleBits : Integer = 12;
        attribute lanes : Integer = 4;
    }
    part converter {
        port input : Sample;
        port output : Sample;
        attribute paddedWidth : Integer = 1928;
        attribute sampleBits : Integer = 12;
    }
    part recorder {
        port input : Sample;
        attribute capacityBits : Integer = 16;
        attribute queueSize : Integer = 64;
    }
    connection capture connect source.output to converter.input;
    connection persist connect converter.output to recorder.input;
}

