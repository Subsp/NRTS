"""Resolve whole spoken operands. Never replace an unknown name with the sole peer."""
import re

NUM=r"(?:[0-9]{1,15}|[零一二三四五六七八九十两]{1,3})"
REV=rf"(?:(?:修订号?|版本|第)({NUM})(?:版|次修订|次)?|({NUM})版)"
LEAD=r"^(?:请你|请|能否|麻烦|帮我|给我|我想|我要|先|再|看一下|看看){0,4}"
JOIN=r"和|跟|与|及|、|到|对比|相比|比较|[,]"


def _plain(q):
    return re.sub(r'[\s“”「」‘’"]+', '', q)


def _as_names(row, current):
    name=_plain(row["name"])
    names={name,"方案"+name,name+"方案"}
    if row["main"]:
        names.update(("原方案","主方案","原版"))
    if row["key"]==current:
        names.update(("本方案","当前方案"))
    return names


def one_peer(q, options, *, merge):
    """Resolve optional explicit source name and never silently narrow an ambiguous match."""
    text=re.sub(LEAD,"",_plain(q))
    if merge:
        m=re.fullmatch(r"(?:合并|合入)(.*?)(?:到原方案|到主方案|进原方案|进主方案)?",text)
        if not m:
            m=re.fullmatch(r"(?:把|将)(.+?)(?:合入|合并到?)(?:原方案|主方案)",text)
    else:
        m=re.fullmatch(r"(?:切换到|切换|切到|进入|换到|打开)(.+)",text)
    if not m:
        return
    token=m[1]
    peers=[p for p in options if not (merge and p["main"])]
    if not (merge and token in ("","方案","两个方案","这两个方案")):
        peers=[p for p in peers if token in _as_names(p,None)]
    if len(peers)==1:
        return peers[0]


def _operand(value, options, current):
    from .turns import number
    answers=set()
    rev=re.fullmatch(REV,value)
    if rev:
        answers.add((current,number(rev[1] or rev[2])))
    for opt in options:
        for name in _as_names(opt,current):
            if value==name:
                answers.add((opt["key"],None))
            elif value.startswith(name):
                match=re.fullmatch("的?"+REV,value[len(name):])
                if match:
                    answers.add((opt["key"],number(match[1] or match[2])))
    return answers


def resolve(q,options,current):
    """Return the ordered pair, with the current revision pinned for implicit operands."""
    all_rows={p["key"]:p for p in options}
    if current not in all_rows:
        return
    root=next(x["key"] for x in options if x["main"])
    text=re.sub(LEAD,"",_plain(q))
    text=re.sub(r"^(?:对比|比较|查看|看)(?:一下|下)?","",text)
    text=re.sub(r"(?:的)?(?:差异|不同之处|有什么不同|有什么区别|有何不同|有什么变化|有何变化|对比|比较)$","",text)
    pairs=set()
    main=(root,None)
    if text in ("","方案","两个方案","两份方案","这两个方案","版本","功耗","修订","方案功耗"):
        if len(options)==2:
            pairs.add((main,(next(k for k in all_rows if k!=root),None)))
        elif current!=root and text in ("方案","功耗"):
            pairs.add((main,(current,None)))
    for candidate in _operand(text,options,current):
        if candidate[1] is None and candidate[0]!=root:
            pairs.add((main,candidate))
    for sep in re.finditer(JOIN,text):
        first,second=text[:sep.start()],text[sep.end():]
        if not second:
            continue
        if not first:
            # "和原方案对比" from inside another design reads as change from its origin.
            choices=_operand(second,options,current)
            for side in choices:
                if side==main and current!=root:
                    pairs.add((main,(current,None)))
                elif side[0]!=current and side[1] is None:
                    pairs.add(((current,None),side))
            continue
        left=_operand(first,options,current)
        right=_operand(second,options,current)
        for a in left:
            for b in right:
                if (a[1] is None)==(b[1] is None):
                    pairs.add((a,b))
    if len(pairs)!=1:
        return
    pair,=pairs
    selected=[]
    for key,rev in pair:
        row=all_rows[key]
        if rev is not None and not 1<=rev<=row["revision"]:
            return
        selected.append(dict(name=row["name"],latest=rev is None,
                             point=dict(project=key,revision=rev or row["revision"])))
    return selected
