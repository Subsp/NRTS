"""Display terms and questions bound to the shipped instrument example, never to external text."""
from ..example_terms import EXAMPLE_NAMES

DOMAINS = {
    "electrical":"电气", "mechanical":"机械", "data":"数据", "optical":"光学", "software":"控制",
    "thermal":"热连接", "fluid":"冷却液", "unclassified":"连接"
}
BASE = "InstrumentBench::bench::"
LABELS = {
    **EXAMPLE_NAMES,
    "bench":"多域采集台", "shunt":"分流器", "fuse":"熔断器", "inputPower":"电机输入功率",
    "powerCable":"供电电缆", "boardHarness":"供电线束", "coupling":"机械联接", "rail":"板内供电",
    "a":"输入端", "b":"输出端", "inlet":"输入端", "outlet":"输出端", "feed":"供电输入",
    "upstream":"输入接线", "intermediate":"器件间接线", "downstream":"输出接线", "shaft":"转轴",
    "driveThermal":"电机散热", "sensorThermal":"相机散热", "coolingLine":"冷却管路", "driveHeat":"电机侧",
    "sensorHeat":"相机侧", "coolant":"冷却口", "surface":"散热面", "cable":"视频接口",
    "frameTransfer":"帧传输", "commandChannel":"控制通道", "pixels":"图像帧输出",
    "inputStream":"视频输入", "outputStream":"视频输出", "caseHeat":"外壳散热", "inputPort":"帧输入",
    "controlIn":"控制输入", "controlOut":"控制输出", "exitBeam":"出光口", "beam":"光学输入",
    "continuousDemand":"连续电流", "fuseAmpacity":"熔断器额定电流", "shuntAmpacity":"分流器额定电流",
    "internalPath":"内部通路",
}
SPECIFIC = {
    "sensorBoard::videoTrace":"传感板内接线", "processorBoard::videoTrace":"处理板内接线",
    "protectionPanel::fuse::internalPath":"熔断器内部通路", "protectionPanel::shunt::internalPath":"分流器内部通路",
    "protectionPanel::fuse::ratedCurrent":"熔断器额定电流", "protectionPanel::shunt::ratedCurrent":"分流器额定电流",
}
NOTES = {
    "powerUnit":"提供电能", "protectionPanel":"输入保护", "driveBoard":"板内供电", "motor":"驱动转台",
    "turntable":"承载转动", "lens":"汇聚光线", "camera":"采集图像", "sensorBoard":"图像采集",
    "processorBoard":"处理与记录", "recorder":"记录图像", "pump":"循环冷却", "heatSink":"散热",
    "fuse":"过流保护", "shunt":"电流采样",
}


def label(e, instrument):
    if not instrument or e["file"] != "instrument.sysml":
        return e["name"]
    name = e["name"]
    return SPECIFIC.get(e["path"].removeprefix(BASE), LABELS.get(name, name))


def domain(facets):
    kinds = set(facets) & DOMAINS.keys()
    if "software" in kinds:
        kinds.discard("data")
    return next(iter(kinds)) if len(kinds) == 1 else "unclassified"
