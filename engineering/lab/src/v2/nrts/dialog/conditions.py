"""Bound natural-language assumptions to exact roles. No substring may become a source expression."""
import re

from .. import ratings

UNITS={"瓦特":"W","瓦":"W","安培":"A","安":"A","伏特":"V","伏":"V","秒钟":"s","秒":"s",
       "毫米":"mm","米":"m","帕斯卡":"Pa","帕":"Pa","开尔文":"K","开":"K","位":"bit","比特":"bit"}
UNITS.update({u:u for _,units,_ in ratings.SCHEMA.values() for u in units if u not in UNITS})
WORDS=r"如果|假如|假设|假定|要是|倘若|若|试算|试一下|试一试|临时按|暂按|改成.+的话|换成.+的话"
RESET=re.compile(r"(?:请|还是)?(?:按|用|恢复到?|取消假设[，,]?|结束试算[，,]?|回到|返回|重新看|再看|查看|看)"
                 r"(?:按|回到|看)?(?:原来|原始|实际|原有|原|基准|当前|正式)?(?:的)?"
                 r"(?:设计值?|声明|模型|工况|原值|原状|初始值|原始值|基准值|设计参数)(?:再算|重算|呢|吧|核对|复查)?"
                 r"|取消假设|撤销假设|取消试算|结束试算|不要假设|不再假设|清除假设")
PREFIX=re.compile(r"^(?:请(?:你)?|那(?:么)?|麻烦|帮我|替我|再|我想|只|算一下|看看|试算一下|试算|试一下|试一试|"
                  r"如果|假如|假设|假定|要是|倘若|若|临时|暂时|暂|当|按|我们|我|把|将|让|取|以|[，,\s])+")
QUESTION=re.compile(r"(?:的情况(?:下)?|的话|时|下|那么|那)?[，,\s]*"
                    r"(?:(?>仍然|还是|还|也|再|能否|可否|能不能|可不可以|是否|是不是|会不会|会|可以|能|会有|有|能通过|"
                    r"兼容|匹配|适配|相等|合适|满足|通过|可行|成立|超限|违反|合格|风险|问题|有问题|要求|超标|相接|连接|够用|行|符合|"
                    r"怎么样|会怎样|如何|结果如何|会怎么样|算一下|算算|试算|怎么算|重新核对|重新检查|再算一次|重算|"
                    r"可以吗|行吗|吗|呢|吧|了|的|[，,\s]){0,25})$")
ACTION=r"(?:改用|改为|改成|调整到|调整为|变成|变为|换为|换成|提高到|降低到|增加到|减到|降到|升到|"
ACTION+=r"设为|设成|设置为|取值为|等于|作为|为|是|按|取|选|用|到|=|＝|[:：])"
UNKNOWN=r"(?:还不清楚|不确定|不清楚|不知道|未知|无数据|缺失|没有数据|未给出|未提供|不详|缺值|未定|不填)"
QTY=re.compile(r"("+UNKNOWN+r")|([0-9]+(?:\.[0-9]+)?)\s*("+"|".join(sorted(UNITS,key=len,reverse=True))+r")")
GLUE=re.compile(r"(?:[，,、；;\s]*(?:并且|并|且|同时|与|和|另|而|再|把|将|让|取|按|当|如果|假设|[，,、；;\s])+)")
def labelled(aliases):
    return re.compile("|".join(re.escape(a) for a in sorted(aliases,key=len,reverse=True)))


def display(a):
    if a["value"] is None:
        return "未知"
    from .analysis import unit
    if a["unit"] in ("bit","位"):
        return a["value"]+" 位"
    return unit(a["value"]+" ["+a["unit"]+"]")


def read_values(body,aliases,*,suffix=QUESTION,allow_reversed=False):
    """Consume every term including the units and trailing question. No skipped clauses."""
    match=labelled(aliases)
    entries=[]
    while len(entries)<2 and body:
        role=match.match(body)
        if role:
            rest=body[role.end():].lstrip()
            rest=re.sub(r"^(?:的)?(?:数值|值)?\s*"+ACTION+r"?\s*","",rest,count=1)
            value=QTY.match(rest)
            if not value:
                break
            body=rest[value.end():].strip()
        elif allow_reversed and (value:=QTY.match(body)):
            rest=body[value.end():].lstrip().removeprefix("的").strip()
            role=match.match(rest)
            if not role:
                break
            body=rest[role.end():].strip()
        else:
            break
        canonical=aliases[role[0]]
        v,u=(None,None) if value[1] else (value[2],UNITS[value[3]])
        if (v is not None and ratings.quantity_error(canonical,v,u)) or any(t["role"]==canonical for t in entries):
            return None
        entries.append(dict(role=canonical,value=v,unit=u))
        if suffix.fullmatch(body):
            return entries
        sep=GLUE.match(body)
        if not sep:
            break
        body=body[sep.end():].strip()
    return None
