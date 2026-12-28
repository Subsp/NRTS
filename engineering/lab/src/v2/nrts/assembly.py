"""Compile one explicit engineering scope into native declarations. No inferred mates."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
import re

from . import native, refresh, ratings, register_support
from .kernel import Problem, UNITS, digest, packed, require
from .schedule import CONTEXT, DOMAINS, KINDS, valid_name
from .registers import replay as register_rows
from .store import record_issue, row_count, subject_stamp

ORIGIN = "schedule"
PROFILE = Path(__file__).with_name("view_profile.sysml")
MAX_ROWS = 3000
MAX_INPUT = 4096
MAX_DEPTH = 14
MAX_CITATIONS = 18000


def fingerprint(obj):
    return digest(packed(obj).encode())


def context(row):
    return {k: row["fields"].get(k,"") for k in CONTEXT}


def title(scope):
    return " · ".join(scope[k] for k in CONTEXT if scope[k])


def choices(w, base):
    rev, s = w.read()
    require(type(base) is int and base == rev, "edit.conflict", rev)
    require(w.roots is None and not w.frozen,"access.native","whole workspace required")
    groups, unknown = {}, 0
    for doc, b in sorted(s["bindings"].items()):
        if not b.get("schedules"):
            continue
        require(row_count(s["sources"][doc]) <= MAX_INPUT, "schedule.size", doc)
        for row in w.source_rows(s["sources"][doc]):
            if not row.get("table"):
                continue
            scope = context(row)
            if not all(valid_name(scope[k]) for k in CONTEXT[:3]) or not all(
                    valid_name(v) for v in scope.values() if v):
                unknown += 1
                continue
            key = fingerprint(scope)
            group = groups.setdefault(key,dict(key=key, scope=scope, title=title(scope),
                                equipment=0,connection=0,parameter=0,invalid=0,generated=key in s.get("assemblies",{})))
            group[row["table"]] += 1
            group["invalid"] += int(bool(row.get("invalid")))
            require(len(groups) <= 256,"schedule.groups",len(groups))
    return dict(revision=rev, choices=sorted(groups.values(),key=lambda r:r["title"]), unknown=unknown)


def records(lib, key, w, s, group):
    records, inputs, scanned = [], {}, 0
    prior=s.get("assemblies",{}).get(group,{}).get("inputs",{})
    require(prior.keys()<=s["bindings"].keys(),"schedule.snapshot","previous source missing")
    for doc,b in sorted(s["bindings"].items()):
        if not b.get("schedules") and doc not in prior:
            continue
        require(row_count(s["sources"][doc]) <= MAX_INPUT, "schedule.size", doc)
        rows = list(w.source_rows(s["sources"][doc]))
        scanned += len(rows)
        require(scanned <= 16000, "schedule.size", scanned)
        current = [(i,row) for i,row in enumerate(rows)
                   if row.get("table") and fingerprint(context(row)) == group]
        if not current and doc not in prior:
            continue
        # A file which stopped mentioning the old scope is itself the basis
        # of a withdrawal. Re-open it even when there is nothing to cite.
        sha, data = refresh.read(lib,key,s,doc)
        # Re-parse the original document, including headings and row locations.
        require(register_rows(data,b["ext"],doc) == rows,"schedule.snapshot",doc)
        if not current:
            continue
        inputs[doc] = sha
        records.extend((doc,i,r) for i,r in current)
    require(0 < len(records) <= MAX_ROWS, "schedule.size", len(records))
    return records, inputs


def _quoted(text):
    require("'" not in text and "\\" not in text and "\n" not in text and "::" not in text
            and 0 < len(text) <= 480, "schedule.name", len(text))
    return "'"+text+"'"


def _path(names):
    return "::".join(names)


@dataclass
class Build:
    group: str
    scope: dict
    inputs: dict
    file: str
    text: str
    anchors: list
    rejected: list
    summary: dict
    additions: list = field(default_factory=list)
    manual: list = field(default_factory=list)

    @property
    def request(self):
        return dict(origin=ORIGIN, group=self.group, inputs=self.inputs, sha=fingerprint([
            self.file,self.text,self.inputs,self.anchors,self.rejected,self.summary]))

    def stage(self,state):
        prior = state.get("assemblies",{}).get(self.group)
        current = state.get("native",{}).get(self.file)
        if prior:
            require(current is not None and prior["file"]==self.file and prior["scope"]==self.scope
                    and digest(current.encode())==prior["hash"],"schedule.edited",self.file)
        else:
            require(current is None,"schedule.exists",self.file)
        for b in state["bindings"].values():
            b["links"] = [l for l in b["links"] if not (l.get("origin")==ORIGIN and l["group"]==self.group)]

    def finish(self,state):
        items = state["items"]
        require(self.text == state["native"][self.file],"schedule.changed",self.file)
        by_path = {e["path"]:e for e in items.values() if e["file"]==self.file and not e.get("anonymous")}
        stamps, bound, relations = {}, set(), {}
        for claim in self.anchors:
            item = by_path.get(claim["path"])
            require(item and item["metaclass"] == claim["meta"],"schedule.compiler",claim["path"])
            if claim.get("ends"):
                require([items[item[k]]["path"] for k in ("left","right")] == claim["ends"],
                        "schedule.ends",item["path"])
                relations[claim["external"]] = dict(id=item["id"], path=item["path"],ends=claim["ends"])
            if claim.get("type"):
                typ = items.get(item.get("definition"),{})
                require(typ.get("path") == claim["type"],"schedule.typing",claim["path"])
            uid = item["id"]
            bound.add(uid)
            if uid not in stamps:
                stamps[uid] = subject_stamp(items,uid)
            for ref in claim["rows"]:
                doc=ref["doc"]
                binding=state["bindings"][doc]
                require(binding["sha256"]==self.inputs[doc],"schedule.source",doc)
                link = dict(origin=ORIGIN,group=self.group,id=uid,subject=stamps[uid],status="quoted_not_verified",
                            role=claim["meta"],externalId=claim["external"],domain=claim.get("domain"),
                            model=ref.get("directModel",claim.get("model")), value=claim.get("value"),
                            depends={d:self.inputs[d] for d in claim["depends"]},**ref["proof"])
                binding["links"].append(link)
        previous = state.setdefault("assemblies",{}).get(self.group,{})
        previous_relations = previous.get("relations",{})
        removed = sorted(set(previous_relations)-set(relations))
        rerouted = sorted(k for k,new in relations.items() if k in previous_relations
                          and previous_relations[k]["ends"]!=new["ends"])
        resolved=0
        for uid,issue in list(state["issues"].items()):
            detail=issue.get("detail",{})
            if not isinstance(detail,dict) or detail.get("group")!=self.group or detail.get("origin")!=ORIGIN:
                continue
            if issue["kind"]=="schedule.unresolved" or (issue["kind"]=="source.changed"
                    and all(i in bound or i not in items for i in issue["targets"])):
                del state["issues"][uid]
                resolved+=1
        for error in self.rejected:
            record_issue(state,"schedule.unresolved",error["doc"],[],
                         dict(origin=ORIGIN,group=self.group,**error))
        state["assemblies"][self.group]=dict(file=self.file,hash=digest(self.text.encode()),inputs=self.inputs,
               scope=self.scope,relations=relations,unresolved=len(self.rejected),
               additions=self.additions,manual=self.manual)
        return dict(self.summary,removed=removed,changedEnds=rerouted,rechecked=resolved,
                    quarantined=len(self.rejected),samples=self.rejected[:32],
                    cited=len(bound),files=len(self.inputs),file=self.file,partial=bool(self.rejected))


def assemble(records, inputs):
    scope=context(records[0][2])
    group=fingerprint(scope)
    require(all(context(r)==scope for _,_,r in records),"schedule.mixed",group)
    require(all(scope[k] for k in CONTEXT[:3]) and all(not v or valid_name(v) for v in scope.values()),
            "schedule.context",group)
    material=defaultdict(list)
    wires=defaultdict(list)
    parameter_rows=[]
    rejected=[]
    invalid_equipment=set()
    enriched=set()
    def skip(rows,why):
        for doc,i,row in rows:
            rejected.append(dict(doc=doc,index=i,locator=row["locator"],reason=why,table=row["table"],
                                 key=row["fields"].get("object_id") or row["fields"].get("connection_id","")))
    for doc,i,row in records:
        if row["table"]=="parameter":
            parameter_rows.append((doc,i,row))
            continue
        if row.get("invalid"):
            if row["table"]=="equipment":
                invalid_equipment.add(row["fields"].get("object_id"))
            skip([(doc,i,row)],row["invalid"])
            continue
        if row["table"]=="equipment":
            material[row["fields"]["object_id"]].append((doc,i,row))
        else:
            wires[row["fields"]["connection_id"]].append((doc,i,row))

    def unique(groups):
        result={}
        for name,rows in sorted(groups.items()):
            finding=register_support.classify(rows)
            if finding.fields is None or (finding.status=="enriched" and name in invalid_equipment):
                skip(rows,"conflict")
                continue
            if finding.status=="enriched":
                enriched.add(name)
            result[name]=finding.fields
        return result

    objects, links=unique(material),unique(wires)
    children=defaultdict(list)
    ancestors={}
    for uid, obj in objects.items():
        chain=[uid]
        parent=obj["parent_id"]
        while parent:
            if parent in chain or len(chain)>=MAX_DEPTH or parent not in objects:
                skip(material[uid],"cycle" if parent in chain else "depth" if len(chain)>=MAX_DEPTH else "parent")
                break
            chain.append(parent)
            parent=objects[parent]["parent_id"]
        else:
            ancestors[uid]=chain[::-1]
            children[obj["parent_id"]].append(uid)
    require(ancestors,"schedule.empty",dict(rejected=len(rejected),samples=rejected[:10]))
    # A terminal acquires a type only from declared usage. A two-pin part is never auto-bridged.
    endpoints=defaultdict(list)
    for uid, link in list(links.items()):
        a,b=link["from_id"],link["to_id"]
        if a not in ancestors or b not in ancestors:
            skip(wires[uid],"endpoint")
            del links[uid]
            continue
        relation=KINDS[link["kind"].casefold()]
        dimension=DOMAINS[link["domain"].casefold()]
        for owner,port,role in [(a,link["from_port"],"out"),(b,link["to_port"],"in")]:
            endpoints[owner,port].append((uid,dimension,(role,link["item"]) if relation=="flow" else None))
    conflicted=set()
    for uses in endpoints.values():
        if len({d for _,d,_ in uses})>1 or len({r for _,_,r in uses if r})>1:
            conflicted.update(k for k,_,_ in uses)
    for uid in sorted(conflicted):
        skip(wires[uid],"terminal_type")
        del links[uid]
    terminals=ratings.circuit_types(links,endpoints,wires,skip)
    endpoints={p:[r for r in uses if r[0] in links] for p,uses in endpoints.items() if any(r[0] in links for r in uses)}

    parameters=ratings.parameters(parameter_rows,terminals,links,endpoints,skip)
    package="系统资料 | "+" | ".join(k+" "+scope[k] for k in CONTEXT if scope[k])
    root=scope["system"]
    root_path=[package,root]
    lines=[f"package {_quoted(package)} {{"]
    anchors=[]
    number=0
    def cite(path,meta,external,rows,requires=(),**extra):
        nonlocal number
        unique_rows={(doc,i):row for doc,i,row in rows}
        number+=len(unique_rows)
        require(number<=MAX_CITATIONS,"schedule.citations",number)
        evidence=[]
        for (doc,i),row in sorted(unique_rows.items()):
            require(0<len(row["text"])<=3500,"schedule.row",row["locator"])
            ref=dict(doc=doc,proof=dict(index=i,locator=row["locator"],quote=row["text"]))
            if meta=="PartUsage" and extra.get("model") and not row["fields"].get("model"):
                # This source supports the occurrence but made no model claim.
                ref["directModel"]=None
            evidence.append(ref)
        deps=sorted({r["doc"] for r in evidence}|set(requires))
        anchors.append(dict(path=_path(path),meta=meta,external=external,rows=evidence,depends=deps,**extra))
    def object_docs(uid):
        return {doc for key in ancestors[uid] for doc,_,_ in material[key]}
    labels={}
    for parent,ids in children.items():
        counts=Counter(objects[k]["name"] for k in ids)
        for uid in ids:
            name=objects[uid]["name"]
            labels[uid]=name if counts[name]==1 else name+" | "+uid
    paths={uid:root_path+[labels[x] for x in chain] for uid,chain in ancestors.items()}
    definitions=defaultdict(list)
    types={}
    for uid in ancestors:
        obj=objects[uid]
        if obj.get("model"):
            name="型号 "+obj["model"]
            if obj.get("manufacturer"):
                name+=" | 厂商 "+obj["manufacturer"]
            if obj.get("component_revision"):
                name+=" | 修订 "+obj["component_revision"]
            if not (obj.get("manufacturer") and obj.get("component_revision")):
                name+=" | 设备 "+uid
            definitions[name].extend(r for r in material[uid]
                                     if register_support.covers(r[2],obj,register_support.TYPE))
            types[uid]=name
    for name,rows in sorted(definitions.items()):
        lines.append(f"    part def {_quoted(name)};")
        cite([package,name],"PartDefinition",name,rows)
    port_types, content, ports = {}, defaultdict(list), defaultdict(list)
    kinds=defaultdict(list)
    domains=defaultdict(list)
    for (owner,port),uses in sorted(endpoints.items()):
        domain=uses[0][1]
        role,payload=next((role for _,_,role in uses if role),("",""))
        typename="端口 "+domain+(" | "+payload if payload else "")
        rows=[row for k,_,_ in uses for row in wires[k]]
        if payload:
            content[payload].extend(r for k,_,role in uses if role for r in wires[k])
        if (owner,port) not in terminals:
            kinds[typename,payload,domain].extend(rows)
            domains[domain].extend(rows)
        ports[owner].append((port,typename,role,domain,rows))
        port_types[owner,port]=("NRTSOperating::"+terminals[owner,port] if (owner,port) in terminals
                                else ("~" if role=="in" else "")+_quoted(typename))
    # Keep namespace and port declarations local to a single source scope.
    base_types=set(re.findall(r"abstract port def (\w+);", PROFILE.read_text("utf8")))
    for domain,rows in sorted(domains.items()):
        require(domain in base_types,"schedule.domain",domain)
        lines.append(f"    abstract port def {domain};")
        cite([package,domain],"PortDefinition",domain,rows)
    for item, rows in sorted(content.items()):
        lines.append(f"    item def {_quoted('载荷 '+item)};")
        cite([package,"载荷 "+item],"ItemDefinition",item,rows)
    for (typename,payload,domain),rows in sorted(kinds.items()):
        statement=f"    port def {_quoted(typename)} :> {domain}"
        lines.append(statement+(" { out item value : "+_quoted("载荷 "+payload)+"; }" if payload else ";"))
        cite([package,typename],"PortDefinition",typename,rows,domain=domain)
    interface_types={}
    for uid, link in sorted(links.items()):
        if KINDS[link["kind"].casefold()]!="interface":
            continue
        a=port_types[link["from_id"],link["from_port"]]
        b=port_types[link["to_id"],link["to_port"]]
        name="配接 "+uid
        if link.get("circuit"):
            lines.append(f"    interface def {_quoted(name)} :> NRTSOperating::SeriesPath;")
        else:
            lines.append(f"    interface def {_quoted(name)} {{ end port a : {a}; end port b : {b}; }}")
        cite([package,name],"InterfaceDefinition",uid,wires[uid])
        interface_types[uid]=name
    first=next(iter(sorted(ancestors)))
    cite(root_path,"PartUsage",root,material[first])
    lines.append(f"    part {_quoted(root)}[1] {{")
    def emit_parameters(key,line,indent,path,deps):
        entries=parameters.get(key)
        if not entries:
            lines.append(indent+line+";")
            return
        lines.append(indent+line+" {")
        for name,code,value,rows in entries:
            lines.append(indent+"    "+code)
            cite(path+[name],"AttributeUsage",key[0],rows,deps,value=value)
        lines.append(indent+"}")
    def emit(uid,indent):
        name=labels[uid]
        tp=types.get(uid)
        parents=object_docs(uid)
        line=f"{indent}part {_quoted(name)}[1]"+(" : "+_quoted(tp) if tp else "")
        lines.append(line+" {")
        obj=objects[uid]
        typed={"type":_path([package,tp]),"model":obj["model"]} if tp else {}
        cite(paths[uid],"PartUsage",uid,material[uid],parents,**typed)
        if obj.get("property"):
            prop,unit=obj["property"],obj["unit"]
            lines.append(indent+"    attribute "+_quoted(prop)+" : ISQ::"+UNITS[unit]+" = "+obj["value"]+" [SI::"+unit+"];")
            direct=[r for r in material[uid] if register_support.covers(r[2],obj,register_support.ATTRIBUTE)]
            cite(paths[uid]+[prop],"AttributeUsage",uid,direct,parents,value=obj["value"]+" "+unit)
        for port,typename,role,domain,rows in ports[uid]:
            tp=port_types[uid,port]
            line="port "+_quoted(port)+("[1]" if (uid,port) in terminals or parameters.get((uid,port)) else "")+" : "+tp
            emit_parameters((uid,port),line,indent+"    ",paths[uid]+[port],parents|{d for d,_,_ in rows})
            extra={"type":tp} if (uid,port) in terminals else {}
            cite(paths[uid]+[port],"PortUsage",uid,rows,parents,domain=domain,**extra)
        for child in children[uid]:
            emit(child,indent+"    ")
        lines.append(indent+"}")
    for child in children[""]:
        emit(child,"        ")
    counts=Counter()
    for uid,link in sorted(links.items()):
        kind=KINDS[link["kind"].casefold()]
        from_id,to_id=link["from_id"],link["to_id"]
        start=paths[from_id]+[link["from_port"]]
        end=paths[to_id]+[link["to_port"]]
        a,b=[".".join(_quoted(k) for k in names[2:]) for names in (start,end)]
        label="连接 "+uid
        if kind=="flow":
            meta="FlowUsage"
            code="flow "+_quoted(label)+" of "+_quoted("载荷 "+link["item"])+f" from {a}.value to {b}.value;"
        elif kind=="interface":
            meta="InterfaceUsage"
            code="interface "+_quoted(label)+" : "+_quoted(interface_types[uid])+f" connect {a} to {b};"
        else:
            meta="ConnectionUsage"
            suffix=" : NRTSOperating::SeriesPath" if link.get("circuit") else ""
            code="connection "+_quoted(label)+suffix+f" connect {a} to {b};"
        if link.get("circuit"):
            code=code.replace(_quoted(label),_quoted(label)+"[1]",1)
        deps=object_docs(from_id)|object_docs(to_id)
        emit_parameters((uid,),code.removesuffix(";"),"        ",root_path+[label],deps|{d for d,_,_ in wires[uid]})
        cite(root_path+[label],meta,uid,wires[uid],deps,
             ends=[_path(start),_path(end)],domain=DOMAINS[link["domain"].casefold()],
             payload=_path([package,"载荷 "+link["item"]]) if kind=="flow" else "",
             series=bool(link.get("circuit")))
        counts[kind]+=1
    text="\n".join([*lines,"    }","}",""])
    summary=dict(title=title(scope),scope=scope,objects=len(ancestors),ports=len(endpoints),
                 links=len(links),relations=dict(counts),
                 attributes=sum(bool(objects[k].get("property")) for k in ancestors)+sum(map(len,parameters.values())),
                 operatingParameters=sum(map(len,parameters.values())),series=sum(bool(r.get("circuit")) for r in links.values()),
                 citations=number,physicalApplicability="unknown",sources=len(records))
    if enriched & ancestors.keys():
        summary["enrichedEquipment"]=len(enriched & ancestors.keys())
    return Build(group,scope,inputs,"System-"+group[:20]+".sysml",text,anchors,rejected,summary)


def _profile(plan,state):
    if "NRTSOperating::" not in plan.text:
        return [], []
    from .feasibility import PROFILE as source
    trusted=source.read_text("utf8")
    native_files=state.get("native",{})
    matches=[n for n,t in native_files.items() if t.replace("\r\n","\n")==trusted]
    require(len(matches)<=1,"study.profile","duplicate")
    if matches:
        return [], matches
    require(source.name not in native_files,"study.profile","unexpected file at profile path")
    return [dict(file=source.name,sha256=None,text=trusted)],[source.name]


def run(lib,key,w,job,preview):
    base,state=w.read()
    require(type(job["base"]) is int and base==job["base"],"edit.conflict",base)
    group=job["group"]
    require(isinstance(group,str) and re.fullmatch(r"[0-9a-f]{64}",group),"schedule.scope",base)
    require(lib is not None or (preview and key is None),"schedule.host","snapshot preview only")
    plan=stored(w,state,group) if lib is None else assemble(*records(lib,key,w,state,group))
    return apply_plan(w,job,preview,state,plan)


def apply_plan(w,job,preview,state,plan,*,initial=None):
    base=job["base"]
    group=job["group"]
    require(plan.group==group,"schedule.scope","plan changed")
    history=state.get("assemblies",{}).get(group,{}).get("additions",[])
    replay(plan,state,history)
    current=state.get("native",{}).get(plan.file)
    sha=digest(current.encode()) if current is not None else None
    edit=dict(file=plan.file,sha256=sha,text=plan.text)
    require(preview or job["sha"]==plan.request["sha"],"schedule.changed",group)
    profile,lock=_profile(plan,state)
    from . import renewal
    topo=renewal.summary(plan,renewal.compare(state,plan))
    result=native.patch(w,base,[*profile,edit],"Compile declared equipment and connections",lock=lock,
                        preview=preview,assembly=plan,initial=initial,expected_review=None if preview else job["review"])
    report=result["assembly"]
    pairs=[dict(name=c["external"],start=" / ".join(c["ends"][0].split("::")[2:]),
                end=" / ".join(c["ends"][1].split("::")[2:]),flow=c["meta"]=="FlowUsage",
                doc=c["rows"][0]["doc"],locator=c["rows"][0]["proof"]["locator"])
           for c in plan.anchors if "ends" in c][:120]
    checks=result["checks"]
    from .store import review_digest
    eligible=not (checks["verification"]["violated"] or checks["routeChanges"]
                  or checks["evidenceImpact"]["requiresReview"])
    return dict(report,revision=result["revision"],saved=result["saved"],eligible=eligible,topologyReview=topo,
                retainedManual=len(plan.manual),
                sha=plan.request["sha"], review=review_digest(checks,result["issues"]),
                affected=len(result["changed"]),pairs=pairs,
                evidenceReview=checks["evidenceImpact"]["requiresReview"],violated=checks["verification"]["violated"])


def invalidate(s,doc,old):
    """A changed endpoint register also suspends dependent edges from other documents."""
    for b in s["bindings"].values():
        if b is old:
            continue
        keep=[]
        for link in b["links"]:
            if link.get("origin") == ORIGIN and link.get("depends",{}).get(doc) == old["sha256"]:
                record_issue(s,"source.changed",doc,[link["id"]],
                             dict(previous=old["sha256"],group=link["group"],origin=ORIGIN,
                                  locator=link["locator"],quote_hash=digest(link["quote"].encode()),
                                  dependent=True))
            else:
                keep.append(link)
        b["links"]=keep


def support_changes(w,state,*,structural=False):
    """Find new or changed registers in a previously compiled scope, including uncited new conflicts."""
    groups=state.get("assemblies",{})
    if not groups:
        return set()
    changed=set()
    bindings=state["bindings"]
    for group,plan in groups.items():
        for doc,sha in plan["inputs"].items():
            b=bindings.get(doc,{})
            if b.get("sha256")!=sha and (not structural or b.get("schedules")!=["parameter"]):
                changed.add(group)
    for doc,b in bindings.items():
        if not b.get("schedules") or structural and b["schedules"]==["parameter"]:
            continue
        missing={k for k,rec in groups.items() if doc not in rec["inputs"]}-changed
        if not missing:
            continue
        require(row_count(state["sources"][doc])<=MAX_INPUT,"schedule.size",doc)
        for row in w.source_rows(state["sources"][doc]):
            if row.get("table") and (not structural or row["table"]!="parameter"):
                group=fingerprint(context(row))
                if group in missing:
                    changed.add(group)
    return changed


def outdated(state,w=None):
    """Generated routes with missing or revoked support must stop even if their old text is retained."""
    generated={r["id"] for b in state.get("assemblies",{}).values() for r in b["relations"].values()}
    if not generated:
        return set()
    proved=set()
    for b in state["bindings"].values():
        for link in b["links"]:
            uid=link["id"]
            if uid in generated and link.get("origin")==ORIGIN and all(
                state["bindings"].get(d,{}).get("sha256")==sha for d,sha in link["depends"].items()):
                proved.add(uid)
    stale=generated-proved
    if w is not None:
        for group in support_changes(w,state,structural=True):
            stale.update(r["id"] for r in state["assemblies"][group]["relations"].values())
    return stale


def stored(w,state,group):
    rows=[]
    inputs={}
    for doc,binding in sorted(state["bindings"].items()):
        if not binding.get("schedules"):
            continue
        require(row_count(state["sources"][doc])<=MAX_INPUT,"schedule.size",doc)
        for idx,row in enumerate(w.source_rows(state["sources"][doc])):
            if row.get("table") and fingerprint(context(row))==group:
                inputs[doc]=binding["sha256"]
                rows.append((doc,idx,row))
                require(len(rows)<=MAX_ROWS,"schedule.size",len(rows))
    require(rows,"schedule.empty",group)
    return assemble(rows,inputs)


def _identities(plan, items, commands):
    # A stable compiler path is necessary but insufficient. Replacing a device with
    # another using the same name must not carry a manually added child across.
    issued={c["path"]:c for c in plan.anchors}
    result={}
    for cmd in commands:
        for field in ("parent","target","left","right","definition","payload"):
            uid=cmd.get(field)
            if not uid or uid.startswith("@"):
                continue
            require(uid in items,"schedule.extension_target",uid)
            item=items[uid]
            require(item["file"]==plan.file,"schedule.extension_scope",item["path"])
            while item:
                external=issued.get(item["path"])
                if external:
                    result[item["path"]]=fingerprint({k:v for k,v in external.items() if k not in ("rows","depends")})
                item=items.get(item.get("owner"))
    return result


def replay(plan,state,history):
    """Recompile each earlier typed addition, with exact source identity, then verify the full result."""
    if not history:
        return plan
    from .authoring import Composer
    require(len(history)<=24 and sum(len(b["commands"]) for b in history)<=36,
            "schedule.extension_size","too many edits in one file")
    files=dict(state["native"])
    profile,_=_profile(plan,state)
    files.update({e["file"]:e["text"] for e in profile})
    files[plan.file]=plan.text
    baseline, _=native.compile_model(files)
    items=baseline
    for batch in history:
        commands=batch["commands"]
        require(_identities(plan,items,commands)==batch["references"],"schedule.extension_mismatch",plan.file)
        model=dict(native=files,items=items,bindings={},locked=state.get("locked",[]))
        files,items,_=Composer(model,[plan.file]).build(commands)
        require(all(items.get(uid)==item for uid,item in baseline.items()),
                "schedule.generated","cannot edit equipment register declarations")
    plan.text=files[plan.file]
    plan.additions=history
    plan.manual=sorted(items.keys()-baseline.keys())
    return plan


def extend(w,state,files,names,commands,undo):
    keys=[g for g,p in state.get("assemblies",{}).items() if p["file"] in names]
    if not keys:
        return
    require(len(names)==len(keys)==1,"schedule.extension_scope","one generated assembly at a time")
    group=keys[0]
    record=state["assemblies"][group]
    plan=stored(w,state,group)
    require(record["inputs"]==plan.inputs and not any(i["detail"].get("group")==group
            for i in state["issues"].values() if i["kind"]=="source.changed"),
            "schedule.extension_stale","recheck the assembly first")
    history=record.get("additions",[])
    if undo:
        require(history,"author.undo",plan.file)
        history=history[:-1]
    else:
        history=[*history,dict(commands=commands,references=_identities(plan,state["items"],commands))]
    replay(plan,state,history)
    require(plan.text==files[plan.file],"schedule.extension_mismatch",plan.file)
    return plan


def verify_bound(w,state):
    """Replay imported rows and every manual addition before publishing."""
    from copy import deepcopy
    seen={}
    for doc,binding in state["bindings"].items():
        for link in binding["links"]:
            if link.get("origin")==ORIGIN:
                seen.setdefault(link["group"],[]).append(packed([doc,link]))
    require(set(seen)==set(state.get("assemblies",{})),"release.schedule","missing group")
    for key,record in state.get("assemblies",{}).items():
        plan=replay(stored(w,state,key),state,record.get("additions",[]))
        require(not plan.rejected,"release.schedule","unresolved equipment")
        candidate=dict(state,bindings=deepcopy(state["bindings"]),assemblies=deepcopy(state["assemblies"]),
                       issues=deepcopy(state["issues"]))
        plan.stage(candidate)
        plan.finish(candidate)
        links=[packed([d,l]) for d,b in candidate["bindings"].items() for l in b["links"]
               if l.get("origin")==ORIGIN and l["group"]==key]
        require(sorted(links)==sorted(seen[key]) and candidate["assemblies"][key]==record,
                "release.schedule","model or evidence no longer matches the schedule")
