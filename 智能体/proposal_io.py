"""Keep good model rows and locate structural failures before semantic validation."""
import json
import hashlib
from diagnostics import DiagnosticError

def file_digest(path):
    with open(path,"rb") as stream:
        digest=hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024*1024),b""):digest.update(chunk)
        return digest.hexdigest()

def mismatch(value,schema,field):
    if "anyOf" in schema:
        return None if any(mismatch(value,s,field) is None for s in schema["anyOf"]) else field+" 类型或内容不符"
    types={"object":dict,"array":list,"string":str,"integer":int,"null":type(None),"boolean":bool}
    if type(value) is not types[schema["type"]]:return field+" 类型不符"
    if "enum" in schema and value not in schema["enum"]:return field+" 不在允许值中"
    if type(value) is dict:
        for k in schema["required"]:
            if k not in value:return field+"."+k+" 缺失"
        for k,v in value.items():
            if k not in schema["properties"]:return field+"."+k+" 未定义"
            issue=mismatch(v,schema["properties"][k],field+"."+k)
            if issue:return issue
    if type(value) is list:
        for i,v in enumerate(value):
            issue=mismatch(v,schema["items"],f"{field}[{i}]")
            if issue:return issue
    return None

def model_rows(folder,schema):
    path=folder/"proposal.json"
    if not path.is_file(): raise DiagnosticError("model.output_missing","模型已退出但未生成 proposal.json · "+str(folder))
    try:data=json.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError,UnicodeError) as exc:raise DiagnosticError("model.output_unreadable","模型输出不可解析 · "+str(path)) from exc
    if not isinstance(data,dict):raise DiagnosticError("model.output_invalid","模型输出根节点应是对象 · "+str(path))
    cleaned={};errors=[]
    for group,shape in schema["properties"].items():
        cleaned[group]=[]
        values=data.get(group)
        if not isinstance(values,list):
            errors.append(f"{group} 缺失或不是列表");continue
        invalid_ids=set()
        for i,value in enumerate(values):
            if group=="deferred" and isinstance(value,dict) and "category" in shape["items"].get("properties",{}) and "category" not in value:
                value={**value,"category":"unresolved"}
            fault=mismatch(value,shape["items"],f"{group}[{i}]")
            if fault:
                errors.append(fault)
                if group=="evidence" and isinstance(value,dict) and isinstance(value.get("id"),str):invalid_ids.add(value["id"])
            else:
                cleaned[group].append(value)
        if invalid_ids:
            cleaned[group]=[r for r in cleaned[group] if r["id"] not in invalid_ids]
    return cleaned,errors

