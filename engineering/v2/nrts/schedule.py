"""Recognize explicit equipment registers and connection schedules without interpreting free text."""
import re

from .kernel import UNITS, packed, require
from .ratings import circuit_error, parameter_error

COLUMNS = {
    "system": ("系统标识", "系统编号", "项目编号", "system_id", "project_id"),
    "revision": ("设计版本", "设计修订", "design_revision", "design_rev"),
    "configuration": ("构型", "配置编号", "config"),
    "condition": ("工况", "适用条件", "operating_condition"),
    "basis": ("依据类型", "记录类别"),
    "object_id": ("对象标识","对象编号", "设备编码", "设备编号", "部件编号", "equipment_id", "component_id"),
    "parent_id": ("上级编号","上级设备编码","上级设备编号","父级标识","parent"),
    "name": ("对象名称","名称", "设备名称", "部件名称","equipment_name"),
    "model": ("型号", "物料型号","part_number"),
    "manufacturer": ("厂商","厂家","制造商","maker"),
    "component_revision": ("部件版本","部件修订","part_revision"),
    "quantity": ("数量","qty"),
    "property": ("参数","参数名","parameter"),
    "value": ("数值","参数值"),
    "unit": ("单位",),
    "connection_id": ("连接编号","接线编号","回路编号","电缆编号","线号","link_id","wire_id","cable_id"),
    "from_id": ("起点设备编码","起点设备编号","起点编号","源对象标识","source_id"),
    "from_port": ("起点端子", "起点端口", "源端口", "source_port","from_terminal"),
    "to_id": ("终点设备编码","终点设备编号","终点编号","目标对象标识","target_id"),
    "to_port": ("终点端子", "终点端口", "目标端口", "target_port","to_terminal"),
    "kind": ("关系类型", "连接类型", "connection_type"),
    "terminal": ("端口","端子","port"),
    "circuit": ("回路类型","电路类型","circuit_type"),
    "from_role": ("起点用途","起点角色","source_role"),
    "to_role": ("终点用途","终点角色","target_role"),
    "domain": ("专业","领域","维度"),
    "item": ("传输内容", "载荷类型", "payload"),
}
# These optional columns annotate the declared ends of a connection. Merely
# seeing a designator, pin or file name never establishes this correspondence.
NATIVE_END={
    "design_sha256":"设计文件指纹",
    "board_key":"板标识",
    "pcb_key":"版图标识",
    "component_key":"器件标识",
    "ref":"位号",
    "pin_number":"引脚号",
}
END_LABELS={side+"_"+key:label+value for side,label in (("from","起点"),("to","终点"))
            for key,value in NATIVE_END.items()}
COLUMNS.update({key:(label,) for key,label in END_LABELS.items()})
ALIASES = {alias:key for key,names in COLUMNS.items() for alias in (key,*names)}
REQUIRED = {
    "equipment": {"object_id","parent_id","name"},
    "connection": {"connection_id","from_id","from_port","to_id","to_port","domain","kind"},
}
CONTEXT = ("system","revision","configuration","condition","basis")
KINDS = {s:key for key,names in {
    "connection": ("wire","connection","接线","连接","配线","连接线","导线"),
    "interface": ("mating","interface","配接","接口连接"),
    "internal": ("internal","器件内通路","内部通路"),
    "flow": ("flow","有向流","传输"),
}.items() for s in names}
DOMAINS = {s:key for key,names in {
    "Electrical": ("electrical","电气","电子"),
    "Mechanical": ("mechanical","机械"),
    "Thermal": ("thermal","热学","热"),
    "Optical": ("optical","光学","光路"),
    "Energy": ("energy","能量"),
    "Fluid": ("fluid","流体"),
    "Data": ("data","数据"),
    "Communication": ("communication","通信"),
    "Software": ("software","软件"),
}.items() for s in names}


def valid_name(value):
    return isinstance(value,str) and 1 <= len(value) <= 80 and bool(
        re.fullmatch(r"[\w .+()/#@%Ωµ,·\-]+",value)) and value == value.strip()


def validate(kind, values):
    if not all(values.get(k) for k in CONTEXT[:3]):
        return "context"
    if not all(valid_name(v) for v in values.values() if v):
        return "literal"
    if kind!="connection" and any(values.get(k) for k in END_LABELS):
        return "mixed_columns"
    if kind == "parameter":
        return parameter_error(values)
    if kind == "equipment":
        if not values["object_id"] or not values["name"]:
            return "identity"
        if values["parent_id"] == values["object_id"]:
            return "cycle"
        if values.get("quantity") not in (None, "", "1"):
            return "quantity"
        if any(values.get(k) for k in ("property","value","unit")):
            if (not values.get("property") or values.get("unit") not in UNITS
                    or not re.fullmatch(r"-?(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,14})?",values.get("value",""))):
                return "quantity_value"
    else:
        if not all(values.get(k) for k in REQUIRED["connection"]):
            return "endpoint"
        if values["domain"].casefold() not in DOMAINS:
            return "domain"
        relation = KINDS.get(values["kind"].casefold())
        if not relation or bool(values.get("item")) != (relation == "flow"):
            return "relation"
        a,b = values["from_id"],values["to_id"]
        if (a == b) != (relation == "internal") or (a == b and values["from_port"] == values["to_port"]):
            return "internal"
        return circuit_error(values, relation, DOMAINS[values["domain"].casefold()])
    return ""


def extract(sheet, table):
    if not table:
        return
    header = [h.strip().casefold().replace(" ","_") for h in table[0]]
    mapped = [ALIASES.get(h) for h in header]
    recognized = set(mapped) - {None}
    parameter = ({"property","value","unit"} <= recognized and
                 ({"object_id","terminal"} <= recognized or "connection_id" in recognized)
                 and not {"parent_id","from_id","to_id"} & recognized)
    if not (parameter or {"object_id","parent_id"} <= recognized or {"from_id","to_id"} <= recognized):
        return
    require(len(header) <= 96 and len(set(header)) == len(header) and all(0 < len(h) <= 96 for h in header)
            and len(recognized) == sum(k is not None for k in mapped), "schedule.columns",sheet)
    kinds = [k for k,fields in REQUIRED.items() if fields <= recognized]
    if parameter:
        kinds.append("parameter")
    require(len(kinds)==1 and set(CONTEXT[:3]) <= recognized,"schedule.schema",sheet)
    kind, = kinds
    out, problems = [], []
    for index,cells in enumerate(table[1:],2):
        if not any(cells):
            continue
        fields = {key:v.strip() for key,v in zip(mapped,cells+[""]*len(header)) if key}
        # Blank optional columns do not turn unrelated equipment and wiring
        # rows into different claims. The original cells remain in the quote.
        fields={k:v for k,v in fields.items() if v or k not in END_LABELS}
        source = {h:v for h,v in zip(table[0],cells+[""]*len(header))}
        problem = "malformed" if (len(cells)>len(header) or any(len(x)>1000 or x.lstrip().startswith("=")
                                                            for x in cells)) else validate(kind,fields)
        locator = dict(sheet=sheet,row=index)
        row = dict(locator=locator, text=packed(source), fields=fields, table=kind,
                   columns={key:table[0][i] for i,key in enumerate(mapped) if key})
        if problem:
            row["invalid"] = problem
            problems.append(("schedule."+problem,[],locator))
        out.append(row)
    return out,problems
