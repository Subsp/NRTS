package CircuitBindings {
    private import ScalarValues::*;


    // 电路交换属性、板框、试验输入和用法名称。
    part boardBinding[1] {
        part field1[1] {
            attribute jsonKey : String = "title";
            attribute usageName : String = "projectName";
            attribute unitKey : String = "String";
        }
        part field2[1] {
            attribute jsonKey : String = "purpose";
            attribute usageName : String = "designPurpose";
            attribute unitKey : String = "String";
        }
        part field3[1] {
            attribute jsonKey : String = "identity";
            attribute usageName : String = "designKey";
            attribute unitKey : String = "String";
        }
        part field4[1] {
            attribute jsonKey : String = "width";
            attribute usageName : String = "boardWidth";
            attribute unitKey : String = "mm";
        }
        part field5[1] {
            attribute jsonKey : String = "height";
            attribute usageName : String = "boardHeight";
            attribute unitKey : String = "mm";
        }
        part field6[1] {
            attribute jsonKey : String = "trace";
            attribute usageName : String = "trackWidth";
            attribute unitKey : String = "mm";
        }
        part field7[1] {
            attribute jsonKey : String = "gap";
            attribute usageName : String = "spacing";
            attribute unitKey : String = "mm";
        }
        part field8[1] {
            attribute jsonKey : String = "stack";
            attribute usageName : String = "stackKey";
            attribute unitKey : String = "String";
        }
    }
    part table_keepouts[1] {
        attribute collectionKey : String = "keepouts";
        attribute usagePrefix : String = "reserved";
        part field1[1] {
            attribute jsonKey : String = "x";
            attribute usageName : String = "itemX";
            attribute unitKey : String = "mm";
        }
        part field2[1] {
            attribute jsonKey : String = "y";
            attribute usageName : String = "itemY";
            attribute unitKey : String = "mm";
        }
        part field3[1] {
            attribute jsonKey : String = "width";
            attribute usageName : String = "itemWidth";
            attribute unitKey : String = "mm";
        }
        part field4[1] {
            attribute jsonKey : String = "height";
            attribute usageName : String = "itemHeight";
            attribute unitKey : String = "mm";
        }
    }
    part table_mounts[1] {
        attribute collectionKey : String = "mounts";
        attribute usagePrefix : String = "mount";
        part field1[1] {
            attribute jsonKey : String = "x";
            attribute usageName : String = "centerX";
            attribute unitKey : String = "mm";
        }
        part field2[1] {
            attribute jsonKey : String = "y";
            attribute usageName : String = "centerY";
            attribute unitKey : String = "mm";
        }
        part field3[1] {
            attribute jsonKey : String = "diameter";
            attribute usageName : String = "unplatedDrill";
            attribute unitKey : String = "mm";
        }
    }
    part table_locks[1] {
        attribute collectionKey : String = "locks";
        attribute usagePrefix : String = "anchor";
        part field1[1] {
            attribute jsonKey : String = "ref";
            attribute usageName : String = "itemRef";
            attribute unitKey : String = "String";
        }
        part field2[1] {
            attribute jsonKey : String = "x";
            attribute usageName : String = "itemX";
            attribute unitKey : String = "mm";
        }
        part field3[1] {
            attribute jsonKey : String = "y";
            attribute usageName : String = "itemY";
            attribute unitKey : String = "mm";
        }
        part field4[1] {
            attribute jsonKey : String = "angle";
            attribute usageName : String = "itemAngle";
            attribute unitKey : String = "Integer";
        }
    }
    part table_rails[1] {
        attribute collectionKey : String = "rails";
        attribute usagePrefix : String = "supply";
        part field1[1] {
            attribute jsonKey : String = "net";
            attribute usageName : String = "itemNet";
            attribute unitKey : String = "String";
        }
        part field2[1] {
            attribute jsonKey : String = "volts";
            attribute usageName : String = "itemVolts";
            attribute unitKey : String = "V";
        }
    }
    part table_widths[1] {
        attribute collectionKey : String = "widths";
        attribute usagePrefix : String = "conductor";
        part field1[1] {
            attribute jsonKey : String = "net";
            attribute usageName : String = "itemNet";
            attribute unitKey : String = "String";
        }
        part field2[1] {
            attribute jsonKey : String = "mm";
            attribute usageName : String = "itemMm";
            attribute unitKey : String = "mm";
        }
    }
    part table_buses[1] {
        attribute collectionKey : String = "buses";
        attribute usagePrefix : String = "testBus";
        part field1[1] {
            attribute jsonKey : String = "ref";
            attribute usageName : String = "itemRef";
            attribute unitKey : String = "String";
        }
        part field2[1] {
            attribute jsonKey : String = "hertz";
            attribute usageName : String = "itemHertz";
            attribute unitKey : String = "Integer";
        }
        part field3[1] {
            attribute jsonKey : String = "loadPf";
            attribute usageName : String = "itemLoadpf";
            attribute unitKey : String = "Real";
        }
    }
    part table_goals[1] {
        attribute collectionKey : String = "goals";
        attribute usagePrefix : String = "experiment";
        part field1[1] {
            attribute jsonKey : String = "kind";
            attribute usageName : String = "itemKind";
            attribute unitKey : String = "String";
        }
        part field2[1] {
            attribute jsonKey : String = "source";
            attribute usageName : String = "itemSource";
            attribute unitKey : String = "String";
        }
        part field3[1] {
            attribute jsonKey : String = "target";
            attribute usageName : String = "itemTarget";
            attribute unitKey : String = "String";
        }
        part field4[1] {
            attribute jsonKey : String = "at";
            attribute usageName : String = "itemAt";
            attribute unitKey : String = "Real";
        }
        part field5[1] {
            attribute jsonKey : String = "low";
            attribute usageName : String = "itemLow";
            attribute unitKey : String = "Real";
        }
        part field6[1] {
            attribute jsonKey : String = "high";
            attribute usageName : String = "itemHigh";
            attribute unitKey : String = "Real";
        }
    }
}
