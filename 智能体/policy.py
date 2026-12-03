"""Project dimension policy and candidate checks for object-scoped reading."""
from pathlib import Path
from hashlib import sha256
import json
import os
import tempfile
from diagnostics import ReviewIssues


RULE_FILE = Path(__file__).resolve().parents[1] / "建模规范/拓扑语义.json"
RULES = json.loads(RULE_FILE.read_text(encoding="utf-8"))
PREVIOUS_DEFAULTS = RULES.pop("previousDefaults", {})

# A role describes what the model found in one cited passage or figure.
PROOF_ROLES = ("同网端点","网络作用域","电气连通","源汇或驱动","实际装配","运动约束","传力路径",
               "发送","载荷","接收","路由匹配","运行收发","中介","工况")

def default_proof_issues(edge, definition, proofs):
    dimension = edge["dimension"]
    basis = definition.get("basis", [])
    kind = edge["relationType"]
    required = set()
    issues = ReviewIssues()
    if dimension == "电子" and "文本网络表" in basis:
        if kind=="接口配接" and (edge["direction"]!="无向" or edge["basis"] not in ("文档明确说明互连","原理图连通","引脚对照")):
            issues.add("electronics.mating_proof","接口配接须用明确接线或配接依据并取无向")
        if kind == "同网连接":
            required.update(("同网端点","网络作用域"))
            if edge["direction"] != "无向" or edge["pathKind"] != "直接":
                issues.add("electronics.net_direction","同网连接应为直接、无向，跨器件请选择通路")
        else:
            required.add("电气连通")
            if edge["direction"] != "无向":
                required.add("源汇或驱动")
    elif dimension == "机械" and "装配约束记录" in basis:
        role = {"安装配合":"实际装配","运动副":"运动约束","传力传动":"传力路径"}.get(kind)
        if role:
            required.add(role)
        if kind == "传力传动" and edge["direction"] != "无向":
            required.add("工况")
            if not edge.get("condition","").strip():
                issues.add("mechanical.load_condition","有方向的传力缺少适用工况")
    elif dimension == "数据流" and "源码与配置闭合路径" in basis:
        required.update(("发送","载荷","接收"))
        level = edge.get("claimLevel")
        if level not in ("设计交付","运行观测"):
            issues.add("flow.claim_level","软件交付须区分设计交付与运行观测")
        if edge["basis"] == "源码与配置闭合路径":
            required.add("路由匹配")
        if level == "运行观测" or edge["basis"] == "运行收发记录":
            required.add("运行收发")
            if level != "运行观测" or edge["basis"] != "运行收发记录":
                issues.add("flow.runtime_link","运行观测须对应本次运行的收发记录")
    else:
        return issues  # Other project-defined contracts use their own evidence list.
    if dimension != "数据流" and edge.get("claimLevel"):
        issues.add("flow.unexpected_claim","软件交付级别只用于数据流")
    if edge.get("via","").strip() and edge["pathKind"] == "直接":
        issues.add("path.direct_via","有中介的关系不能标为直接")
    if edge["pathKind"] == "经中介":
        required.add("中介")
    roles = {role for proof in proofs for role in proof.get("roles", [])}
    missing = required - roles
    if missing:
        issues.add("evidence.roles_missing","所引证据尚未标明以下事实角色："+"、".join(sorted(missing)))
    return issues
def project_rules(root):
    if root is None:
        return RULES
    root=Path(root)
    if not (root/"对象.json").is_file():
        raise ValueError(f"工程中缺少对象.json：{root}")
    file=root/"维度.json"
    if not file.exists():
        template = RULE_FILE.read_bytes()
        current = json.loads(template.decode("utf-8-sig"))
        snapshot = {
            "schemaVersion": 1, "policyVersion": current["version"],
            "baselineHash": sha256(template).hexdigest(), "history": [],
            "dimensions": {k: {**v, "name": k} for k, v in current["dimensions"].items()},
        }
        # Publish a complete snapshot, without replacing another writer's baseline.
        with tempfile.NamedTemporaryFile(dir=root, prefix=".layer-", delete=False) as output:
            temporary = Path(output.name)
            try:
                output.write(json.dumps(snapshot, ensure_ascii=False, indent=2).encode())
                output.flush()
                os.fsync(output.fileno())
            except BaseException:
                output.close()
                temporary.unlink(missing_ok=True)
                raise
        try:
            if os.name == "nt":
                temporary.rename(file)
            else:
                os.link(temporary, file)
        except FileExistsError:
            pass
        finally:
            temporary.unlink(missing_ok=True)
    registry=json.loads(file.read_text(encoding="utf-8-sig"))
    if registry.get("schemaVersion")!=1 or not isinstance(registry.get("dimensions"),dict) or not registry["dimensions"]:
        raise ValueError(f"维度文件的格式或版本无效：{file}")
    dimensions=registry["dimensions"]
    digest=sha256(json.dumps(dimensions,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    return {**RULES,"version":registry.get("policyVersion") or "1.5","dimensions":dimensions,"dimensionRevision":digest}

def select_dimension(rules, selection):
    definitions=rules["dimensions"]
    key=selection if selection in definitions else next((k for k,d in definitions.items() if d.get("name")==selection),None)
    if key is None:
        raise ValueError(f"工程中没有这个维度：{selection}")
    selected=definitions[key]
    if not all(selected.get(f) for f in ("question","endpoints","types","basis")):
        raise ValueError(f"请先补齐维度「{selected.get('name',key)}」的问题、端点、关系类型和证据类型。")
    return {**rules,"dimensions":{key:selected}}

def edge_issues(edge,scope,allowed,documents,rules):
    issues=ReviewIssues()
    dimension=rules["dimensions"].get(edge.get("dimension"),{})
    if edge.get("scope")!=scope: issues.add("scope.mismatch","不属于请求层")
    if edge.get("relationType") not in dimension.get("types",[]) or edge.get("relationType") not in allowed:
        issues.add("edge.type","关系类型与维度或本次任务不符")
    if edge.get("basis") not in dimension.get("basis",[]): issues.add("edge.basis","所选证据类型不在当前维度允许的列表中")
    if not all(str(edge.get(k) or "").strip() for k in ("a","ap","b","bp","carrier","name")):
        issues.add("edge.incomplete","端点、关系名称或传递对象不完整")
    if (edge.get("a"),edge.get("ap"))==(edge.get("b"),edge.get("bp")): issues.add("edge.same_end","端点相同")
    direction=edge.get("direction")
    if direction not in ("单向","双向","无向") or (edge.get("dimension")=="数据流" and direction!="单向"):
        issues.add("edge.direction","方向未区分；双向载荷须分别举证")
    if edge.get("dimension")=="机械" and edge.get("relationType") in ("安装配合","运动副") and direction!="无向":issues.add("mechanical.passive_direction","配合或运动约束不能自动赋予传动方向")
    overview=edge.get("dimension")=="示意图" and "多处原文归纳" in dimension.get("basis",[])
    if overview:
        if edge.get("pathKind")!="示意关联" or edge.get("claimLevel"):
            issues.add("overview.path","示意图应明确为示意关联，交付级别留空")
    elif edge.get("pathKind") not in ("直接","经中介","功能交付"):issues.add("path.missing","通路性质缺失")
    if edge.get("pathKind")=="经中介" and not (edge.get("via") or "").strip():issues.add("path.via_missing","缺少中介")
    if edge.get("dimension") in ("电子","机械") and edge.get("pathKind")=="功能交付":
        issues.add("path.insufficient","功能交付不足以证明该维度的物理通路")
    if edge.get("variant") not in ("确定","参考构型","择一"):issues.add("variant.unknown","构型未确定")
    if edge.get("variant")=="择一" and not (edge.get("condition") or "").strip():issues.add("variant.condition","缺少择一条件")
    refs=edge.get("evidence") or []
    issues.extend(default_proof_issues(edge,dimension,refs))
    def located(r):
        visual = r.get("needsVisualReview") and r.get("region") and (r.get("observation") or "").strip()
        return r.get("doc") in documents and (r.get("location") or "").strip() and ((r.get("text") or "").strip() or visual)
    if not refs or not all(located(r) for r in refs):
        issues.add("evidence.locator","缺少源文件、定位或依据")
    return issues

