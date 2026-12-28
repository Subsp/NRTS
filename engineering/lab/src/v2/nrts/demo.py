"""Deterministic non-customer data, reusable for UI and acceptance."""

from .sources import annotate, ingest

COMPONENTS = [
    ("sensor", "ImageSensor", "图像传感器", "IMAGING"),
    ("core", "MainBoard", "处理核心板", "PROCESSING"),
    ("out", "DataLink", "数据输出板", "INTERFACE"),
    ("power", "PowerUnit", "供电单元", "POWER"),
    ("clock", "SyncUnit", "同步控制", "TIMING"),
    ("memory", "FrameStore", "帧缓存", "STORAGE"),
]
ROUTES = [
    ("pixelBus", "sensor", "pixels", "core", "capture", "像素数据"),
    ("hostBus", "core", "stream", "out", "video", "视频流"),
    ("storageBus", "core", "frames", "memory", "frameIO", "帧数据"),
    ("syncBus", "clock", "syncOut", "core", "syncIn", "触发信号"),
    ("sensorSupply", "power", "railA", "sensor", "supplyA", "传感器供电"),
    ("coreSupply", "power", "railB", "core", "supplyB", "核心板供电"),
]


def seed(w):
    if w.read()[0]:
        return
    ops = []

    def create(key, name, kind, **fields):
        ops.append(dict(id=key, op="create", fields=dict(name=name, kind=kind, **fields)))

    for key, name, label, category in COMPONENTS:
        create(key, name, "part", note=label)
    for name, left, a, right, b, note in ROUTES:
        create(a, a, "port", owner=left)
        create(b, b, "port", owner=right)
        create(name, name, "connection", left=a, right=b, note=note)
    create("aux", "auxiliary", "port", owner="out")
    create("watts", "powerLimit", "attribute", owner="power", value=30, unit="W")
    create("frameRate", "frameRate", "attribute", owner="sensor")
    w.patch(0, ops, "建立六模块合成相机")
    source = w.path / "demo.md"
    rows = [f"设计连线 {name}：{a} 与 {b} 配接，用于{note}。" for name, _, a, _, b, note in ROUTES]
    with source.open("x", encoding="utf-8") as f:
        f.write("\n".join(rows))
    r = ingest(w, 1, "design_note", source)
    for index, (name, *_) in enumerate(ROUTES):
        annotate(w, 2 + index, name, "design_note", r["sha256"], index, rows[index], "绑定合成设计说明")
