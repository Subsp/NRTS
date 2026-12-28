// Fictional training exercise. All values are integer watts for one operating mode.
// The workbench checks the remaining power at system level when a branch changes.
package PowerBudget {
    private import ScalarValues::*;
    port def Supply;
    part source {
        port imagingFeed : Supply;
        port computeFeed : Supply;
        port coolingFeed : Supply;
        attribute availableWatts : Integer = 120;
    }
    part camera {
        port inputPower : Supply;
        attribute demandWatts : Integer = 25;
    }
    part processor {
        port inputPower : Supply;
        attribute demandWatts : Integer = 60;
    }
    part fan {
        port inputPower : Supply;
        attribute demandWatts : Integer = 15;
    }
    connection imaging connect source.imagingFeed to camera.inputPower;
    connection computing connect source.computeFeed to processor.inputPower;
    connection cooling connect source.coolingFeed to fan.inputPower;
}

