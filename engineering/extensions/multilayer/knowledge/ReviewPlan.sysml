package ReviewPlan {
    private import ScalarValues::*;
    // 原始观测量到设计规则的绑定表。观察项来自模型、几何求解、仿真和编辑器回读。比较接口的阻断策略引用 EvidencePolicy。
    part evidence[1] {
        attribute requiredMeasurements : Integer = 1;
        attribute deviceStatus : String = "passed";
        attribute numericalSlack : Real = 0.000001;
    }
    part rule1[1] {
        attribute usageName : String = "geometryClear";
        attribute labelText : String = "几何与连通性违规";
        attribute recordGroup : String = "board";
        attribute stageName : String = "routing";
        attribute observationKey : String = "geometry.errors";
        attribute lawName : String = "NoFinding";
        attribute blocks : Boolean = true;
    }
    part rule2[1] {
        attribute usageName : String = "placementComplete";
        attribute labelText : String = "放置覆盖";
        attribute recordGroup : String = "board";
        attribute stageName : String = "layout";
        attribute observationKey : String = "geometry.components";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "model.parts";
    }
    part rule3[1] {
        attribute usageName : String = "netsComplete";
        attribute labelText : String = "铜连接的完整网络";
        attribute recordGroup : String = "board";
        attribute stageName : String = "routing";
        attribute observationKey : String = "geometry.connected";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "geometry.totalNets";
    }
    part rule4[1] {
        attribute usageName : String = "contactComplete";
        attribute labelText : String = "已建模的接点";
        attribute recordGroup : String = "board";
        attribute stageName : String = "model";
        attribute observationKey : String = "geometry.ends";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "model.wired";
    }
    part rule5[1] {
        attribute usageName : String = "mazeComplete";
        attribute labelText : String = "求解器未布通网络";
        attribute recordGroup : String = "board";
        attribute stageName : String = "routing";
        attribute observationKey : String = "router.remaining";
        attribute lawName : String = "NoFinding";
        attribute blocks : Boolean = true;
    }
    part rule6[1] {
        attribute usageName : String = "edgeHolds";
        attribute labelText : String = "铜到板边";
        attribute recordGroup : String = "board";
        attribute stageName : String = "routing";
        attribute observationKey : String = "edge";
        attribute lawName : String = "Clearance";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "mechanical.copperToEdge";
    }
    part rule7[1] {
        attribute usageName : String = "gapHolds";
        attribute labelText : String = "异网铜间距";
        attribute recordGroup : String = "board";
        attribute stageName : String = "routing";
        attribute observationKey : String = "gap";
        attribute lawName : String = "Clearance";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "design.gap";
    }
    part rule8[1] {
        attribute usageName : String = "viaToPadHolds";
        attribute labelText : String = "过孔到焊盘";
        attribute recordGroup : String = "board";
        attribute stageName : String = "routing";
        attribute observationKey : String = "viaToPad";
        attribute lawName : String = "Clearance";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "mechanical.viaToPad";
    }
    part rule9[1] {
        attribute usageName : String = "trackWidthHolds";
        attribute labelText : String = "最窄线宽";
        attribute recordGroup : String = "board";
        attribute stageName : String = "routing";
        attribute observationKey : String = "trackWidth";
        attribute lawName : String = "Clearance";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "design.minTrace";
    }
    part rule10[1] {
        attribute usageName : String = "goalsTested";
        attribute labelText : String = "电气目标覆盖";
        attribute recordGroup : String = "targets";
        attribute stageName : String = "electrical";
        attribute observationKey : String = "test.evaluatedGoals";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "test.goals";
    }
    part rule11[1] {
        attribute usageName : String = "pinsRead";
        attribute labelText : String = "含留空脚的原生引脚覆盖";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.pins";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "model.contacts";
    }
    part rule12[1] {
        attribute usageName : String = "blocksSch";
        attribute labelText : String = "原理图独立分组归网数";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.schematicAssignments";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "model.wired";
    }
    part rule13[1] {
        attribute usageName : String = "blocksPcb";
        attribute labelText : String = "板图独立分组归网数";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.boardAssignments";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "model.wired";
    }
    part rule14[1] {
        attribute usageName : String = "comparisonDiagnostic";
        attribute labelText : String = "跨图比较试验接口差异";
        attribute recordGroup : String = "comparator";
        attribute stageName : String = "diagnostic";
        attribute observationKey : String = "editor.comparisonRows";
        attribute lawName : String = "NoFinding";
        attribute blocks : Boolean = false;
    }
    part rule15[1] {
        attribute usageName : String = "comparisonMissing";
        attribute labelText : String = "跨图比较试验接口未返回结果";
        attribute recordGroup : String = "comparator";
        attribute stageName : String = "diagnostic";
        attribute observationKey : String = "editor.comparisonMissing";
        attribute lawName : String = "NoFinding";
        attribute blocks : Boolean = false;
    }
    part rule16[1] {
        attribute usageName : String = "coveredTests";
        attribute labelText : String = "执行的电气测量";
        attribute recordGroup : String = "fallback";
        attribute stageName : String = "electrical";
        attribute observationKey : String = "test.measured";
        attribute lawName : String = "MinimumCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "policy.requiredMeasurements";
    }
    part rule17[1] {
        attribute usageName : String = "physicalEnabled";
        attribute labelText : String = "重开后的铜层数量";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.enabled";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "stack.count";
    }
    part rule18[1] {
        attribute usageName : String = "verifiedCoreCount";
        attribute labelText : String = "层表与物理表中的介质登记";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.substrate";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "stack.dielectrics";
    }
    part rule19[1] {
        attribute usageName : String = "nativeMountCount";
        attribute labelText : String = "重读安装孔数量";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.mounts";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "model.mounts";
    }
    part rule20[1] {
        attribute usageName : String = "nativeStackIssues";
        attribute labelText : String = "层序、材料、层厚或启用状态差异";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.stackErrors";
        attribute lawName : String = "NoFinding";
        attribute blocks : Boolean = true;
    }
    part rule21[1] {
        attribute usageName : String = "savedPlaneCount";
        attribute labelText : String = "已保存的重铺区域";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.rebuilt";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "stack.planes";
    }
    part rule22[1] {
        attribute usageName : String = "referenceAreas";
        attribute labelText : String = "铜形逐面复核";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.planeCount";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "stack.planes";
    }
    part rule23[1] {
        attribute usageName : String = "referenceIssues";
        attribute labelText : String = "参考地铜覆盖、开窗和接触问题";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.planeIssues";
        attribute lawName : String = "NoFinding";
        attribute blocks : Boolean = true;
    }
    part rule24[1] {
        attribute usageName : String = "fabricationLayers";
        attribute labelText : String = "制版铜层文件数";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "image.layers";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "stack.count";
    }
    part rule25[1] {
        attribute usageName : String = "fabricationTraces";
        attribute labelText : String = "制版逐层线段总数";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "image.tracks";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "geometry.tracks";
    }
    part rule26[1] {
        attribute usageName : String = "imageGroundFiles";
        attribute labelText : String = "含重铺地铜的制版层";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "image.planes";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "stack.planes";
    }
    part rule27[1] {
        attribute usageName : String = "platedHoles";
        attribute labelText : String = "制版过孔钻孔清单";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "image.vias";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "geometry.vias";
    }
    part rule28[1] {
        attribute usageName : String = "unplatedHoles";
        attribute labelText : String = "制版非金属化安装孔";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "image.unplated";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "model.mounts";
    }
    part rule29[1] {
        attribute usageName : String = "probeNames";
        attribute labelText : String = "飞针表去重后的引脚";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "image.unique";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "model.contacts";
    }
    part rule30[1] {
        attribute usageName : String = "artworkErrors";
        attribute labelText : String = "制版图元、边框、钻孔和飞针表差异";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "image.issues";
        attribute lawName : String = "NoFinding";
        attribute blocks : Boolean = true;
    }
    part rule31[1] {
        attribute usageName : String = "primaryGroupCount";
        attribute labelText : String = "原生规则检查组覆盖";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.reportedGroups";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "policy.requiredGroups";
    }
    part rule32[1] {
        attribute usageName : String = "fullBarrels";
        attribute labelText : String = "至少接通两层走线的贯通孔";
        attribute recordGroup : String = "board";
        attribute stageName : String = "routing";
        attribute observationKey : String = "geometry.barrels";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "geometry.vias";
    }
    part rule33[1] {
        attribute usageName : String = "declaredLayers";
        attribute labelText : String = "求解层表与模型一致";
        attribute recordGroup : String = "board";
        attribute stageName : String = "routing";
        attribute observationKey : String = "geometry.layerCount";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "stack.count";
    }
    part rule34[1] {
        attribute usageName : String = "planeIntrusions";
        attribute labelText : String = "非参考网络侵占专用层";
        attribute recordGroup : String = "board";
        attribute stageName : String = "routing";
        attribute observationKey : String = "geometry.trespass";
        attribute lawName : String = "NoFinding";
        attribute blocks : Boolean = true;
    }
    part rule35[1] {
        attribute usageName : String = "stackPathDefects";
        attribute labelText : String = "跨层连接、非法层号与贯通孔异常";
        attribute recordGroup : String = "board";
        attribute stageName : String = "routing";
        attribute observationKey : String = "geometry.vertical";
        attribute lawName : String = "NoFinding";
        attribute blocks : Boolean = true;
    }
    part rule36[1] {
        attribute usageName : String = "routedMatrixEscapes";
        attribute labelText : String = "求解板 · 阵列引线、过孔和跨层接触逐点匹配";
        attribute recordGroup : String = "array";
        attribute stageName : String = "routing";
        attribute observationKey : String = "geometry.escapes";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "matrix.expected";
    }
    part rule37[1] {
        attribute usageName : String = "importedMatrixEscapes";
        attribute labelText : String = "原生重读 · 阵列引线、过孔和跨层接触逐点匹配";
        attribute recordGroup : String = "arrayReadback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.escapes";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "matrix.expected";
    }
    part rule38[1] {
        attribute usageName : String = "plannedBypasses";
        attribute labelText : String = "求解板 · 独立本地旁路与器件面供电路径";
        attribute recordGroup : String = "localPower";
        attribute stageName : String = "routing";
        attribute observationKey : String = "geometry.localPower";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "power.expected";
    }
    part rule39[1] {
        attribute usageName : String = "observedBypasses";
        attribute labelText : String = "原生重读 · 独立本地旁路与器件面供电路径";
        attribute recordGroup : String = "localReadback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.localPower";
        attribute lawName : String = "ExactCount";
        attribute blocks : Boolean = true;
        attribute boundKey : String = "power.expected";
    }
    part rule40[1] {
        attribute usageName : String = "unchangedPhysicalRecords";
        attribute labelText : String = "板图和封装逐条核对的差异";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.recordDelta";
        attribute lawName : String = "NoFinding";
        attribute blocks : Boolean = true;
    }
    part rule41[1] {
        attribute usageName : String = "physicalRecordCount";
        attribute labelText : String = "板图与封装的有效原始记录数";
        attribute recordGroup : String = "readback";
        attribute stageName : String = "native";
        attribute observationKey : String = "editor.records";
        attribute lawName : String = "ExactCount";
        attribute boundKey : String = "model.records";
        attribute blocks : Boolean = true;
    }
    constraint def NativeAccepted {
        in deviceFinished : Boolean;
        in findingCount : Integer;
        deviceFinished and findingCount == 0
    }
    constraint def GeometryAccepted {
        in failedItems : Integer;
        in intendedNets : Integer;
        in completeNets : Integer;
        failedItems == 0 and intendedNets == completeNets
    }
}
