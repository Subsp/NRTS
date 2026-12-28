"""Compile explicit design requests to typed operations. No fuzzy target or port selection."""
from collections import defaultdict
import re

from .intent import clean,DONT,EDIT_WORDS,UNITS
from .kernel import Problem,require
from .notation import NUMBER,quote

CREATE=r"新建|新增|添加|增加|创建|加上|增设|定义|加"
NOUN=r"部件|零件|子模块|模块|对象|设备"
SEPARATOR=r"[；;\n]|[，,]\s*(?:接着|然后|再|并且|并)?(?=(?!命名为)(?:"+EDIT_WORDS+r"|把|将|在.+?(?:加|增|建)|给.+?(?:加|增|建)|用.+?连接))"
UNIT=r"[a-zA-Z\u4e00-\u9fff]*"
MEASURE=r"("+NUMBER+r")\s*("+UNIT+r")"
PARENT=r"(?:(?:在|给|为|向)\s*(.+?)\s*(?:之下|下面|内部|里|下|中|上|内)?\s*)?"
TYPE=r"\s*(?:[，,]\s*)?(?:端口类型为?|类型(?:为|是)?|使用类型|采用类型|[:：])\s*"
FIELD=r"(?:\s*[，,：:]\s*|\s+)"
LINK=r"(?:通过|采用|使用|用)\s*(?:接口类型|接口)?\s*(.+?)\s*(?:来)?"
LETTERS={"part":"part","part_def":"part_def","port":"port","port_def":"port_def",
         "quantity":"attribute","interface_def":"InterfaceDefinition","item_def":"ItemDefinition"}
TYPES={"部件类型":"part_def","模块类型":"part_def","器件类型":"part_def",
       "载荷":"item_def","载荷类型":"item_def","传输类型":"item_def","数据类型":"item_def",
       "端口类型":"port_def","接口类型":"interface_def","接口":"interface_def"}
SIGNS={"不大于":"<=","不得高于":"<=","不能高于":"<=","不得超过":"<=","不能超过":"<=","不超过":"<=",
       "至多":"<=","不高于":"<=","小于等于":"<=","至多为":"<=","最多为":"<=","必须小于等于":"<=",
       "不小于":">=","大于等于":">=","不低于":">=","至少为":">=","至少":">=","不得低于":">=","不能低于":">=",
       "小于":"<","低于":"<","必须低于":"<","必须小于":"<","大于":">","高于":">","必须高于":">",
       "必须等于":"==","等于":"==","相等于":"==","≤":"<=","≥":">=","==":"==","<=":"<=",">=":">=","<":"<",">":">"}
COMPARE=r"\s*("+"|".join(re.escape(s) for s in sorted(SIGNS,key=len,reverse=True))+r")\s*"
IMPLICIT={"","选区","当前选区","当前","当前对象","当前模块","这里","此处","当前参数","它","该对象","当前部件"}


def label(s):
    """Reject trailing unparsed operations instead of creating an object named for an instruction."""
    word=clean(s)
    require(word and not re.search(r"[，,；;、\n]|以及|并且|然后|再(?:加|建|移|设)|(?:新增|定义).*(?:端口|参数)|(?:连到|接到|改成|改为|设为|类型为)",word),
            "assistant.edit_clarify",word)
    quote(word)
    return word


def quantity(value,unit):
    return dict(value=value,unit=UNITS.get(unit,unit))


class Request:
    def __init__(self,index,names):
        self.target=index.target
        self.items={k:e for k,e in index.items.items() if not index.scope_file or e["file"]==index.scope_file}
        self.lookup=defaultdict(set)
        for word,ids in index.labels.items():
            self.lookup[word].update(i for i in ids if i in self.items)
        if names:
            for i,e in self.items.items():
                if not e.get("anonymous") and e["name"] in names:
                    self.lookup[names[e["name"]]].add(i)
        self.planned={}
        self.operations=[]

    def resolve(self,raw,kinds=()):
        text=clean(raw)
        if text in IMPLICIT:
            hits={self.target}
        else:
            hits=set(self.lookup.get(text,()))
            # The owner sequence is part of the identity. Do not fall back to
            # the last segment when the supplied parent does not match.
            path=[clean(t) for t in re.split(r"::|[./]|的",text)]
            if 1<len(path)<=20 and all(path):
                for i in self.lookup.get(path[-1],()):
                    current=i
                    for name in reversed(path[:-1]):
                        current=self.items[current].get("owner")
                        if current not in self.lookup.get(name,()):
                            break
                    else:
                        hits.add(i)
        hits=sorted(i for i in hits if i in self.items and (not kinds or self.items[i]["kind"] in kinds))
        require(hits,"assistant.missing",text)
        require(len(hits)==1,"assistant.ambiguous",[self.items[i]["path"] for i in hits[:6]])
        selected=hits[0]
        if selected in self.planned:
            self.planned[selected]["as"]=selected[1:]
        return selected

    def owner(self,where):
        if where:
            return self.resolve(where,("Package",))
        cursor=self.target
        while cursor in self.items:
            if self.items[cursor]["kind"]=="Package":
                return cursor
            cursor=self.items[cursor].get("owner")
        raise Problem("author.scope","name the package")

    def remember(self,c):
        self.operations.append(c)
        if c["op"] not in LETTERS:
            return
        i="@step"+str(len(self.operations))
        p=self.items[c["parent"]]
        self.planned[i]=c
        self.items[i]=dict(id=i,owner=c["parent"],kind=LETTERS[c["op"]],name=c["name"],
                           path=p["path"]+"::"+c["name"],file=p["file"])
        self.lookup[c["name"]].add(i)

    def constraint(self,where,desc):
        m=re.fullmatch(r"(?:约束|规则|限制条件)\s*(?:名为|叫做|叫)?\s*(.+?)"+FIELD+r"(?:要求|规定|确保)?\s*(.+?)"+COMPARE+r"(.+)",desc)
        require(m,"assistant.rule_clarify",desc)
        name,left,sign,right=m.groups()
        lhs=self.resolve(left,("attribute",))
        # Put a cross-child check at the enclosing package unless an explicit
        # common owner was supplied. The native writer verifies both references.
        parent=self.resolve(where,("part","Package")) if where else self.owner(None)
        base=dict(parent=parent,left=lhs,name=label(name),opSymbol=SIGNS[sign])
        if v:=re.fullmatch(MEASURE,clean(right)):
            return dict(op="bound",**base,**quantity(*v.groups()))
        return dict(op="constraint",**base,right=self.resolve(right,("attribute",)))

    def definition(self,where,desc):
        k=next((x for x in sorted(TYPES,key=len,reverse=True) if desc.startswith(x)),None)
        if not k:
            return
        op=TYPES[k]
        parent=self.owner(where)
        name=re.sub(r"^(?:名为|叫做|叫)\s*","",desc[len(k):].strip())
        args={}
        if op=="port_def":
            if m:=re.fullmatch(r"(.+?)(?:\s*[，,]?\s*)(?:传输|承载|发送|输出|载荷为|载荷是)\s*(.+)",name):
                name=m[1]
                args["payload"]=self.resolve(m[2],("ItemDefinition",))
        if op=="interface_def":
            m=re.fullmatch(r"(.+?)(?:\s*[，,]?\s*)(?:使用|采用|基于|配对|端口类型为|[:：])\s*(?:端口类型)?(.+)",name)
            require(m,"assistant.interface_clarify",name)
            name=m[1]
            args["definition"]=self.resolve(m[2],("port_def",))
        return dict(op=op,parent=parent,name=label(name),**args)

    def create(self,where,desc):
        desc=clean(re.sub(r"^(?:一(?:个|组|种|条|项|台|对))\s*","",desc))
        if re.match(r"约束|规则|限制条件",desc):
            return self.constraint(where,desc)
        if typedef:=self.definition(where,desc):
            return typedef
        if m:=re.fullmatch(r"(?:参数|属性)\s*(.+?)\s*(?:初值为?|数值为?|值为|为|是|等于|=|[:：])\s*"+MEASURE,desc):
            return dict(op="quantity",parent=self.resolve(where or "",("part","port","Package")),
                        name=label(m[1]),**quantity(m[2],m[3]))
        parent=self.resolve(where or "",("part","Package"))
        if m:=re.fullmatch(r"(共轭|接收|发送)?端口\s*(?:名为|叫做|叫)?\s*(.+?)"+TYPE+r"(.+)",desc):
            typ=self.resolve(m[3],("port_def",))
            conjugated=m[1] in ("共轭","接收")
            if m[1] in ("发送","接收"):
                from .wiring import declared_directions
                directions={"out"} if self.planned.get(typ,{}).get("payload") else declared_directions(self.items,typ)
                require(directions in ({"in"},{"out"}),"assistant.payload",m[3])
                conjugated=(m[1]=="接收") == (directions=={"out"})
            return dict(op="port",parent=parent,name=label(m[2]),definition=typ,conjugated=conjugated)
        if m:=re.fullmatch(r"(?:("+NOUN+r")\s*(?:名为|叫做|叫)?)?\s*(.+?)"+TYPE+r"(.+)",desc):
            require(not re.search("端口|约束|接口|参数",m[2]),"assistant.edit_clarify",desc)
            return dict(op="part",parent=parent,name=label(m[2]),definition=self.resolve(m[3],("part_def",)))
        require(not re.search("连线|关系|拓扑|连接|端口|接口|属性|参数|约束|状态|草稿|端子|电路|建立|规则|接线|类型|定义|设置",desc),
                "assistant.edit_clarify",desc)
        name=re.sub(r"^(?:"+NOUN+r")(?:名为|叫做|叫|\s+|[「“])","",desc)
        name=re.sub(r"^(?:名为|叫做|叫)(.+?)(?:的模块|的部件)$",r"\1",name)
        names=[label(n) for n in re.split("、|以及",name)]
        require(all(not re.fullmatch(NOUN,n) for n in names),"assistant.edit_clarify",name)
        return [dict(op="part",parent=parent,name=n) for n in names]

    def connection(self,q):
        m=re.fullmatch(r"(?:"+LINK+r")?(?:连接|连线|接通|把|将)\s*(.+?)\s*(?:和|与|到|接到|连到|连接到|跟|、)\s*(.+?)"
                       r"(?:连接起来|连起来|相连|连接)?\s*[，, ]*(?:这条线)?(?:命名为|取名为?|名为|叫做|叫)\s*(.+)",q)
        require(m,"assistant.interface_clarify",q)
        op=dict(op="connect",name=label(m[4]),left=self.resolve(m[2],("port",)),right=self.resolve(m[3],("port",)))
        if m[1]:
            op["definition"]=self.resolve(m[1],("InterfaceDefinition",))
        return op

    def clause(self,q):
        if m:=re.fullmatch(PARENT+r"(?:"+CREATE+r")\s*(.+)",q):
            return self.create(*m.groups())
        if m:=re.fullmatch(r"(?:将|把)?(.*?)\s*(?:重命名为|改名为|更名为|改名叫|改名成)\s*(.+)",q):
            return dict(op="rename",target=self.resolve(m[1]),name=label(m[2]))
        if m:=re.fullmatch(r"(?:删除|移除|删掉)\s*(.+)",q):
            return dict(op="delete",target=self.resolve(m[1]))
        if m:=re.fullmatch(r"(?:将|把)?(.*?)\s*(?:移动到|移到|移入|迁移到)\s*(.+?)(?:之下|下面|下|中|内)?",q):
            return dict(op="move",target=self.resolve(m[1],("part",)),parent=self.resolve(m[2],("part","Package")))
        if m:=re.fullmatch(r"(?:将|把|让)?\s*(.*?)\s*(?:参数值|的值)?\s*(?:修改为|改为|改成|调整为|调整到|设为|设成|调为|调到|改至|设置为|=)\s*"+MEASURE,q):
            return dict(op="set",target=self.resolve(m[1],("attribute",)),**quantity(m[2],m[3]))
        if re.search("连接|接通|连线|连到|接到",q):
            return self.connection(q)
        raise Problem("assistant.edit_clarify",q)

    def commands(self,q):
        q=clean(re.sub(r"^(?:请你|请|帮我|麻烦|帮忙|我想|我需要|想要|希望|你帮我|能帮我)+\s*","",q))
        require(not re.search(DONT,q),"assistant.edit_clarify",q)
        for clause in re.split(SEPARATOR,q):
            if not clause.strip():
                continue
            sub=clean(re.sub(r"^(?:并且|并|再|然后|接着)\s*","",clause.strip()))
            result=self.clause(sub)
            for cmd in result if isinstance(result,list) else [result]:
                self.remember(cmd)
            require(len(self.operations)<=12,"assistant.edit_clarify","请分成小批次")
        require(self.operations,"assistant.edit_clarify",q)
        return self.operations
