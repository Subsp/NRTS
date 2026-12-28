"""Read-only conversational questions grounded in the current projected model."""
from dataclasses import replace
import re

from .. import intent
from . import equipment, explore, relations
from .state import Focus


ORDERS=r"一键建立|创建|删除|设为|设置|添加|批量|批准|确认(?:应用|撤销|写入)|提交|取消|撤销|改为|调整|改名|重命名|改成|修改|换版|补读|扫描|导入|建模|仿真|回放|发送事件|替换"
CURRENT=("它","他","这个","这条","这个部件","当前","当前对象","当前部件","当前端口","当前选区","这个器件","这个对象")
PREFIX=r"^(?:请问|请|帮我|给我|麻烦|我想知道|我想了解|告诉我|能否|可以|看看|查看|查一下|查查|检查一下|介绍一下|介绍|看一下|看|查)+"


def selected(desk):
    return (desk.d.view.get("selection") or {}).get("id")


def resolve(desk,text):
    """Resolve whole model names or an exact, qualified port. No partial or fuzzy pairing."""
    g=desk.g
    if text in CURRENT:
        key=selected(desk)
        return [key] if key in g.nodes or key in g.ports else []
    keys=explore.matching(g,text)
    if not keys and "的" in text:
        parent,_,name=text.rpartition("的")
        owners=explore.matching(g,parent,terminals=False)
        keys=[p for p in explore.matching(g,name) if g.ports.get(p,{}).get("owner") in owners]
    if len(keys)>1 and desk.f.scope:
        local=[k for k in keys if desk.f.scope in explore.trail(g,explore.owner(g,k))]
        if local:
            keys=local
    return keys


def pair(desk,q):
    """Bounded two-argument grammar, with routes and direct contacts as distinct questions."""
    if not re.search("连接|连通|相连|相接|接在一起|直连|关系|共用|共享|共同|关联|经过|有联系|有关联|通路|怎么连",q):
        return None
    q=re.sub(PREFIX,"",q)
    m=re.fullmatch(r"(.+?)(?:和|与|跟|到|及)(.+?)(?:之间)?(?:有没有|是否有|是不是|是否|能否|有什么|怎么|可以|到底|两者|的|是|有|会){0,3}"
                   r"((?:直接|间接)?(?:连接|连通|相连|相接|接在一起|直连|联系|关系|关联|怎么连|通路)|(?:共享|共用|共同).*)"
                   r"(?:在一起|了|着|的|如何|怎么样|怎样|什么|是什么|吗|没|呢|么|呀|啊)*",q)
    if not m or q.startswith(("从","追踪","沿")):
        return None
    a,b=(resolve(desk,name) for name in m.groups()[:2])
    if not a or not b:
        return desk.d.say("没有唯一找到这两个名称。请告诉我两端的部件名或带所属部件的端口名。")
    if len(a)!=1 or len(b)!=1:
        options=a if len(a)>1 else b
        names=[desk.g.book.path(key,3) for key in options[:3]]
        return desk.d.say("找到多个同名端点。请说明是哪两个，例如用所属部件区分"+"、".join(names)+"。")
    shared=m[3].startswith(("共享","共用","共同"))
    direct="直接" in m[3] or "直连" in m[3]
    return relations.answer(desk,a[0],b[0],shared=shared,direct=direct,relationship=not shared)


def power(desk,q):
    """Questions about the shipped example use its *actual* model values and path status."""
    g,d=desk.g,desk.d
    motor=g.example(equipment.MOTOR)
    k=selected(desk)
    if not motor or q.startswith(("定位","选中","选择")) or re.search(r"步骤|事件|参数修改|对比|材料|资料|来源|原文|传感器|记录器|主轴|转轴|轴径|直径|类型|有哪些端口",q):
        return None
    relevant=("电机" in q or (k==motor or desk.f.view=="current") and re.search(r"它|那|如果|换成|启动|起动|堵转|稳态|过热",q))
    electrical=re.search("供电|电源",q)
    if not relevant and not electrical:
        return None
    if relevant and re.search("过热|发热|温度|热不热|能散热|温升",q):
        return desk.show(Focus("adjacent",key=motor),"温升未知。热连接只说明设计中的接触关系，还缺损耗、环境温度、热阻和允许温度。")
    if relevant and re.search("堵转|启动|起动|瞬态|峰值|浪涌",q):
        state="堵转" if "堵转" in q else "启动" if re.search("启动|起动",q) else "瞬态"
        return desk.show(Focus("current"),state+"工况未知。图中只有连续工况的估算，还需"+state+"电流、持续时间及保护器件的时间特性。")
    if (relevant and re.search("功率|额定值|供电条件|输入条件|供多少|多少伏|电压|供电是多少",q)
            or electrical and re.search("可行|够不够|是否足够|是否够|有无问题|风险|能带动|是否能带动",q)):
        desk.show(Focus("current"))
        r=d.view["analysis"]
        volts,watts=r["inputs"]
        info="模型声明电机输入功率"+(f' {watts["value"]} 瓦' if watts["value"] else "未知")
        info+="，电源电压"+(f' {volts["value"]} 伏' if volts["value"] else "未知")+"。"
        if not r["connected"]:
            info+="通路未确认，不能判定可用。"
        elif r["demand"]["value"] is None:
            info+="连续电流未知。"
        else:
            info+="连续工况估算 "+r["demand"]["value"]+" 安。"
            label="有器件超限" if any(x["applied"] and x["verdict"]=="violated" for x in r["ratings"]) else (
                "所列器件未超限" if all(x["applied"] for x in r["ratings"]) else "有额定值待查")
            info+=label+"，未核实启动工况。"
        return d.say(info)


def question(desk,q):
    """Mixed operation requests must continue to the normal change/authorization controller."""
    d,g,f=desk.d,desk.g,desk.f
    sel=d.view.get("selection") or {}
    k=sel.get("id")
    if re.fullmatch(r"(?:请问|请|告诉我)?(?:我|现在|我现在|刚才|当前|目前|现在我|图上|我们)?"
                    r"(?:选中|选的|选区|选择|选了|选中的是|选中对象|当前对象|这个对象|我选的|当前选区|指向)(?:的是|的|是|了)?"
                    r"(?:什么|什么对象|哪个|哪一个|哪一项|哪个对象|谁)(?:呢|呀|吗)?",q):
        if not k:
            return d.say("当前没有选中任何对象。")
        return d.say("当前选中"+sel.get("current",sel.get("title",""))+"。"+(
            sel["detail"]+"。" if sel.get("detail") else ""))
    if re.search(ORDERS,q) or re.search(intent.EDIT_WORDS,q):
        return None
    if re.fullmatch(r"(?:可以|能|请|请你|能否|看看|查看|看一下|展开|给我|核对|查一下|再看)?"
                    r"(?:它|这条|这|这个|它们|这个对象|当前对象|当前选区|当前|所选|选中项|刚才那条|上面这条)?"
                    r"(?:的|有|有什么|从)?(?:原文|依据|来源|证据|出处|哪来的|哪里来|哪儿来)(?:呢|吗|是什么|在哪|在哪里|是哪条|是哪一行|的)?",q):
        if not k:
            return d.say("请先告诉我要回查哪一项。")
        return desk.show(replace(f,source=True,citation=0))
    if not g:
        return None
    from .inspection import current
    if r:=current(desk,q):
        return r
    if r:=pair(desk,q):
        return r
    if desk.instrument:
        if r:=power(desk,q):
            return r
    if m:=re.search(r"(?:只讲|只显示|只保留|只展开|只看|只聊|聚焦到|只说)(.+?)(?:就行|就好|好了|吧)?$",q):
        if re.search("太多|精简|简化|看不懂|太乱|更简单|太密|简单点",q[:m.start()]) and m[1]!="重点":
            keys=resolve(desk,m[1])
            if len(keys)!=1:
                return d.say("有多个同名对象，请说出所属部件。" if keys else "当前范围里找不到这个部件。请告诉我图上的完整名称。")
            d.simple=True
            return desk.show(explore.point_key(g,keys[0],near=True),
                             "只看"+g.title(keys[0])+"及其直接联系。没有展开其他部分。")
    if re.fullmatch(r"(?:恢复默认|恢复原来|恢复正常|多一点|恢复)(?:信息量|显示|视图|范围)?(?:看看|看|显示|回到)?(?:整机总图|整机图|总图|全图)?",q):
        d.simple=False
        if re.search("总图|全图|整机图",q):
            return desk.show(Focus("system" if desk.instrument else "generic"))
        return desk.show(f,"已恢复默认信息量。",remember=False)
    if re.fullmatch(r"(?:回到|返回|显示|打开|恢复|我要看|看看|看)?(?:整机总图|整机拓扑|整机图|工程总图|总图)",q):
        return desk.show(Focus("system" if desk.instrument else "generic"))
    if re.search(r"信息太多|太复杂|图太密|太挤|看不懂|只讲重点|少显示|精简|简单点|只保留重点|少一点",q):
        d.simple=True
        if f.view=="generic":
            target=replace(f,page=0,slice=0)
        elif k in g.edges:
            e=g.edges[k]
            target=Focus("generic",key=k,section="direct",pair=(e["left"],e["right"])) if k in g.bonds else explore.point_key(g,e["left"],near=True)
        elif k in g.nodes or k in g.ports:
            target=explore.point_key(g,k,near=True)
        else:
            target=Focus("generic")
        return desk.show(target,"已精简到一组。可以继续问相邻关系，或让我看下一组。")
    if m:=re.fullmatch(r"(?:我想知道|我想看|看看|检查|查看|查一下|给我|列出|说说)?(.+?)(?:有什么|有哪些|有多少个|有几个|的)?(?:直接)?端口(?:数量|有哪些|有几个|呢|吗)?",q):
        keys=resolve(desk,m[1])
        if len(keys)==1:
            return desk.show(explore.point_key(g,explore.owner(g,keys[0]),section="ports"))
    if m:=re.fullmatch(r"(?:告诉我|看看|查看|查一下|看|只看)?(.+?)(?:的|还|又|都|又还|还都)?"
                        r"(?:连着谁|连接了谁|接到了谁|连到了谁|接着谁|和谁相连|与谁相连|连了谁|接到哪里|连到哪里|连着什么|连到了什么|连在哪|连了哪些部件|有哪些邻居|直接相连的部件)(?:呢|吗|呀)?",q):
        keys=resolve(desk,m[1])
        if len(keys)==1:
            return desk.show(explore.point_key(g,keys[0],near=True))
    if m:=re.fullmatch(r"(?:我想知道|我想看|查看|看看|查|给我看)?(.+?)(?:有什么|有哪些|的)(?:资料|来源|依据|原文|证据|出处)(?:呢|吗|是什么)?",q):
        keys=resolve(desk,m[1])
        if len(keys)==1:
            return desk.show(replace(explore.point_key(g,keys[0],near=True),source=True))
        if keys:
            return d.say("有多个同名对象。请说明所属部件，暂时没有选择出处。")
        if (m[1] not in CURRENT and not re.search("哪一|这条|上次|上面|当前|刚才|本次|这次|第.+段|其他|下一|上一|另|手册|方向|表格|型号|位号",m[1])
                and not any(item["title"] in q for item in d.view.get("selectable",[]))):
            if f.source:
                desk.show(replace(f,source=False),remember=False)
            d.proofs=[]
            return d.say("没有找到可唯一定位的指定对象。未使用上一项的出处。")
    if m:=re.fullmatch(r"(?:只看|只显示|仅看|单独看|请只看|只展示|聚焦到)(.+)",q):
        keys=resolve(desk,m[1])
        if len(keys)==1:
            return desk.show(explore.point_key(g,keys[0],near=True))
    if f.view!="generic" and (term:=explore.view_request(q)):
        if f.explicit and (k in g.nodes or k in g.ports):
            return desk.show(replace(explore.point_key(g,k,near=True),facet=term))
        return desk.show(Focus("generic",facet=term))
