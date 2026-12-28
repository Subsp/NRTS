"""Shared instructions for human-facing engineering names, never for resolving identity."""

POLICY = """工程命名与编号（创建、修订、协作、恢复和解释时共用）
用户可见名称用简明中文说明用途。部件、分组、端口、连接、状态和动作都适用。单件不加序号。
先核对所属工程、构型、上级和同类对象全集。多组共用组号，组内同类多件再编号。按实际对象选路、轴、组、根、颗等量词。写成“功能第几组 · 组内用途”，数字用阿拉伯数字。
先沿用工程已确认的编号和用户指定的名称。新编号须能从已核对的通道、位置或连接顺序复查，注明基准和原编号对应。无可靠次序就保留可证实的差别，必要时集中询问。禁止按检索、分页、绘图或并行返回次序编临时号。
以工程内的稳定身份复用已确认名称和编号。增删、重排、重开、换版、重新导入均不挤号、不补用已移除编号。协作合稿先核对组号和重复占号。身份或编号冲突先查证，未经授权不改旧号。
型号、数值、单位、原图位号、引脚、网络、版本、精确位置单列并可回查。名称不能替代身份、技术编号、连接或实装证据。不得把子件型号当作总成型号，不得把拟接说成已接。
原文、查找用的精确名称和受保护声明保持原样。只在获准范围中提议显示名。不可见名称不得猜测或外发。只读时不改名，写入仍需预览、校验和用户确认。
"""

# The host chooses which tools exist. These hints neither add tools nor grant access.
_EDIT = "新名称用中文功能名，单件不编号，同组共用组号，组内重复再编号。保留已确认编号和原图依据。"
_REUSE = "按稳定身份沿用已确认名称和编号。重读不重排，不改写来源，未知对应关系保留待核。"
HINTS = {
    "prepare_edits": _EDIT,
    "prepare_relation_draft": _REUSE,
    "prepare_revision": _EDIT,
    "prepare_behavior": _EDIT,
    "prepare_joint_edit": "合稿按工程和上级核对组号与重复占号，不以角色返回次序编号。",
    "prepare_import": _REUSE,
    "prepare_system": _REUSE,
    "prepare_system_import": _REUSE,
    "prepare_model": _REUSE,
    "prepare_model_refresh": _REUSE,
    "prepare_refresh": _REUSE,
    "prepare_layout": _REUSE,
    "prepare_networks": _REUSE,
    "objects": "查同类要核对上级和全部分页。列表序号不作工程编号，功能名不代替身份。",
}
