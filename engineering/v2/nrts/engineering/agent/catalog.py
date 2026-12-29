"""Display metadata for the desktop's explicitly supported read and simulation tools.

Discovery, validation and dispatch stay in contract.py. Catalog entries alone
cannot make a tool available, either to a model or to the local debugger.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    title: str
    group: str
    example: dict
    simulation: bool = False


CATALOG = {
    'overview': Entry('工程概况', '模型调查', {}),
    'locate': Entry('对象定位', '模型调查', {'query': 'Camera'}),
    'parameters': Entry('参数读取', '模型调查', {}),
    'topology': Entry('拓扑端点', '模型调查', {'key': 'Imaging::Camera', 'section': 'connections', 'offset': 0}),
    'impact': Entry('影响范围', '模型调查', {'key': 'Imaging::Camera'}),
    'checks': Entry('本版判据', '依据核对', {}),
    'board': Entry('板级归网', '依据核对', {}),
    'terminal': Entry('端子复核', '依据核对', {'layout': 'Board', 'ref': 'U1', 'pin': '1'}),
    'schedules': Entry('登记表来源', '依据核对', {'section': 'checks'}),
    'machines': Entry('状态机目录', '行为验证', {}),
    'trial': Entry('行为回放', '行为验证', {'machine': 'Imaging::Acquisition', 'events': []}),
    'difference': Entry('版本比较', '比较与预演', {}),
    'preview': Entry('参数预演', '比较与预演', {'key': 'Imaging::Camera::width', 'value': '1024'}, True),
    'preview_many': Entry('联合预演', '比较与预演', {
        'changes': [{'key':'Imaging::Camera::width', 'value':'1024'},
                    {'key':'Imaging::Camera::height', 'value':'768'}]}, True),
}
TITLES = {name:item.title for name,item in CATALOG.items()}

# Keep explanations with the structured parameters sent to all internal clients.
_FIELDS = {
    'offset': '起始位置，首次为 0。续查沿用原条件并填入上页 next。',
    'query': '筛选文字。查找对象时可用名称片段。',
    'key': '先用 locate 核对唯一的完整限定名。',
    'layout': '版图完整名称。',
    'ref': '器件位号。',
    'pin': '原引脚编号，保留前导零。',
    'machine': '来自 machines 的状态机完整限定名。',
    'events': '按回放顺序填写事件名。',
    'maxSteps': '本次回放的步数上限。',
    'pathBudget': '可达性探索预算，0 表示不额外探索。',
    'requirement': '可观测的需求限定名，须与 bindings 同时提供。',
    'bindings': '将需求字段关联到观测指标。',
    'changes': '同一方案中不重复的参数限定名与新数值。全部同时计算。',
    'value': '新的十进制数字字符串，不附单位。',
}
_SPECIFIC = {
    ('topology','section'): 'connections 查连接，ports 核查显式端口及图内覆盖。',
    ('schedules','section'): '选择接口判据、未配对项、来源行或多领域核算。',
    ('preview','key'): '来自 parameters 的可编辑参数完整限定名。',
}


def annotate(name, schema):
    if name in CATALOG:
        for field, spec in schema['properties'].items():
            label = _SPECIFIC.get((name, field), _FIELDS.get(field))
            if label:
                spec.setdefault('description', label)
    return schema


# Only static instructions can leave the host on failure. Never echo an exception or input.
RECOVERY = {
    'agent.arguments': '核对必填项、类型和允许字段，修正后再调用。',
    'agent.tool': '本轮没有开放此工具，请核对当前目录和比较基准。',
    'agent.result': '结果过大，请缩小查询范围。',
    'agent.timeout': '本轮已超时，请缩小任务后重新核对。',
    'source.stale': '版本或权限已变化，请刷新后重新核对。旧回执已失效。',
    'model.object_missing': '索引中没有匹配对象。先用 locate 查名称与归属。',
    'model.object_ambiguous': '存在同名对象。用 locate 核对所属对象及原件位置。',
    'model.view_missing': '对象未映射到当前互连图。请核对图面范围，无法据此判断是否接线。',
    'model.view_ambiguous': '当前图有多个匹配位置，请核对实例和图面范围。',
    'model.unresolved': '请核对完整限定名、对象归属和来源。',
    'model.no_board': '缺少配对的版图原件，无法判断板级接线。',
    'model.unknown_layout': '用 board 确认版图全名，核对是否有同名版图。',
    'model.permission': '请核对工程或区域授权，停止本次操作。',
    'model.branch': '需要已开放且有编辑权限的独立方案。',
    'model.duplicate': '每个参数只填一次。',
    'model.unchanged': '先查 parameters，去掉数值不变的参数。',
    'model.preview': '核对方案、可编辑参数和数值的单位。',
    'model.trial': '用 machines 核对事件、状态机名称和观测需求。',
    'model.binding': '观测需求与字段绑定需成对提供。',
    'model.schedule': '登记表核对未完成，不能据此判定接口符合要求。',
}

