"""Session-local layout requests never change a model, a turn's scope or an approval."""
import re

COMMANDS=(
    ("chat",r"(?:展开|放大|加宽|多显示点|多显示一点)(?:右侧|工程)?(?:对话|聊天)(?:框|栏|区|记录)?|(?:对话|聊天)(?:框|栏|区)?(?:大一点|宽一些|太窄了)",
     "已展开工程对话，选区保持不变。"),
    ("drawing",r"(?:多留点地方给|放大|加大|展开|重点看|优先看|专心看|多看一点|让出更多空间给)(?:主)?(?:图面|画布|图区)|(?:图面|画布|图区)(?:优先|太小了|大一些|大一点|太小|再大点|放大(?:一些|一点)?)",
     "已给图面留出更多空间。可以说“展开详情栏”或“恢复布局”。"),
    ("detail",r"(?:展开|拉高|放大|加大|重点看|多看一点)(?:(?:下方|底部|下面的)(?:详情|详细信息|属性)(?:栏|区|面板)?|(?:详情|详细信息|属性)(?:栏|区|面板))|(?:详情|属性)(?:栏|区|面板)(?:太小了|大一点|再大点|大一些|太窄了)",
     "已放大下方详情，图面与选区保留。可以说“恢复布局”。"),
    ("normal",r"(?:还原|恢复|回到|切回)(?:普通|默认|原来|原来的|对话)?(?:布局|宽度|显示比例|窗口比例)|普通宽度|收起(?:工程)?对话|图和对话一起看",
     "已恢复普通宽度，图面和对话一起显示。"),
)


MOVES=(
    ("left",r"(?:左|左边|左侧)","左方"), ("right",r"(?:右|右边|右侧)","右方"),
    ("up",r"(?:上|上方|上面)","上方"), ("down",r"(?:下|下方|下面)","下方"),
)
CENTRE=r"(?:回到|定位到?|移到|对准|居中显示|让|把)(?:当前|刚才的|刚选的|选中的)?(?:选区|选择|选中项|选中的对象|选中的端子)(?:移到中间|放在中间|居中)?"
HOME=r"(?:画布|视窗|图面)(?:回到原点|回到左上角|移到左上角)|回到(?:画布|图面)(?:起点|左上角|原点)"


def _move(q):
    if re.fullmatch(HOME,q):
        return "origin","回到图面左上角。"
    if re.fullmatch(CENTRE,q):
        return "target","定位当前选区，保持原有选择。"
    for direction,pattern,name in MOVES:
        if re.fullmatch(r"(?:(?:画面|窗口|画布|图面|视窗)?(?:再)?(?:往|朝|向)"+pattern+
                        r"(?:移动|翻|移|滑|滚动|挪|查看|看|平移)?(?:一屏|一些|一点|半屏)?|(?:看|查看)图面"+pattern+r")",q):
            return (direction+"Half" if "半屏" in q or "一点" in q else direction),"查看画布"+name+"。可以说“回到当前选区”。"


def turn(d,q):
    if not (d.entry and d.entry.get("atlas")):
        return
    query=q.strip().rstrip("。！!")
    query=re.sub(r"^(?:请|帮我|麻烦|先|能否|能不能|你把|给我|把)+","",query).strip()
    if motion:=_move(query):
        command,message=motion
        if command=="target" and (not d.view.get("selection") or d.view.get("selectionHidden")):
            d.answer="当前图上没有可见的选区。请先说明要看哪个对象。"
            return d.payload()
        # This is a one-shot display hint. Never store/replay it on poll, refresh or approval.
        d.answer=message
        return dict(d.payload(),viewport=command)
    for mode,pattern,message in COMMANDS:
        if re.fullmatch(pattern,query):
            d.layout=mode
            if d.desk:
                d.desk.wide=mode=="chat"
                if d.view.get("kind")=="atlas":
                    d.view=dict(d.view,wide=d.desk.wide)
            # A request for more room must preserve any remaining long answer.
            d.answer=message+("提议仍未写入。" if d.pending else "")
            return d.payload()
