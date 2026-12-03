using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace LayerDesk {
public sealed class GraphDraftAction {
    public string id,action,utc,reviewer,reason;
    public string[] selectedKeys,affectedKeys;
    public bool visualChecked;
    public Dictionary<string,string> values=new Dictionary<string,string>();
}
internal sealed class GraphDraftDocument {
    public int schemaVersion=1;
    public string projectId,inputFingerprint;
    public RefinementPlan originalPlan,workingPlan;
    public Dictionary<string,string> states=new Dictionary<string,string>();
    public Dictionary<string,string> issues=new Dictionary<string,string>();
    public Dictionary<string,SemanticDecision> confirmations=new Dictionary<string,SemanticDecision>();
    public List<SemanticDecision> semanticHistory=new List<SemanticDecision>();
    public List<GraphDraftAction> actions=new List<GraphDraftAction>();
    public Dictionary<string,AdoptionResult> applied=new Dictionary<string,AdoptionResult>();
    public Dictionary<string,string> appliedVersions=new Dictionary<string,string>();
    public Dictionary<string,string> legacyExclusions=new Dictionary<string,string>();
    public List<string> restoredLegacyKeys=new List<string>();
}
internal sealed class GraphDraftReceipt {
    public int schemaVersion=1;
    public string projectId,inputFingerprint,workingFile,priorWorkingHash,versionId,appliedVersion,utc;
    public List<AdoptionResult> results;
}

// One editable proposal for both projection and adoption. Existing accepted history is
// deliberately not treated as a fresh confirmation of this working copy.
internal sealed class GraphDraft {
    internal const string Pending="待确认",Confirmed="已确认，待应用",Excluded="暂不采用",Recheck="需要重新检查";
    Project origin;
    readonly RefinementPlan input;
    readonly string decisionFile;
    GraphDraftDocument data;
    string savedText;
    readonly Stack<string> undo=new Stack<string>();
    internal string WorkingFile {get;private set;}
    internal string LastVersionId {get;private set;}
    internal Project Origin {get{return origin;}}
    internal RefinementPlan OriginalPlan {get{return ClonePlan(input);}}
    internal RefinementPlan Plan {get{return data.workingPlan;}}
    internal IList<RefinementRow> Rows {get{return Plan.selectionRows;}}
    internal List<RefinementRow> VisibleRows {get{return Rows.Where(r=>State(r.key)!=Excluded&&!IsApplied(r.key)).ToList();}}
    internal List<RefinementRow> ProjectionRows {get{
        RefreshOrigin();ReconcileAppliedReferences();
        var visible=VisibleRows;var needed=new HashSet<string>(DependencyClosure(visible.Select(r=>r.key)));
        return Rows.Where(r=>needed.Contains(r.key)).Select(r=>{if(!IsApplied(r.key))return r;var reference=Copy(r);reference.projectionReference=true;return reference;}).ToList();
    }}
    internal Dictionary<string,string> Issues {get{return data.issues;}}
    internal IList<GraphDraftAction> Actions {get{return data.actions.AsReadOnly();}}
    internal bool CanUndo {get{return undo.Count>0;}}
    internal List<string> ConfirmedKeys {get{return Rows.Where(r=>State(r.key)==Confirmed&&!IsApplied(r.key)).Select(r=>r.key).ToList();}}
    internal bool IsApplied(string key){return data.applied.ContainsKey(key);}
    internal string State(string key){string value;return data.states.TryGetValue(key,out value)?value:Pending;}

    static T Copy<T>(T value){return Project.Decode<T>(Project.Json(value));}
    static RefinementPlan ClonePlan(RefinementPlan plan){
        var copy=Copy(plan);copy.archiveFolder=plan.archiveFolder;return copy;
    }
    static string InputFingerprint(RefinementPlan plan){
        return Project.IdentityHash(Project.Json(SemanticReview.Canonical(Project.Decode<object>(Project.Json(plan)))));
    }
    internal GraphDraft(Project project,RefinementPlan plan,string archiveOrDecisionFile){
        origin=project;input=ClonePlan(plan);input.Index();
        Project.Check(!String.IsNullOrWhiteSpace(archiveOrDecisionFile),"图上建议缺少归档位置。");
        decisionFile=Path.GetFileName(archiveOrDecisionFile)=="复核状态.json"?archiveOrDecisionFile:LayerReview.StatePath(archiveOrDecisionFile);
        string fingerprint=InputFingerprint(input);
        WorkingFile=Path.Combine(Path.GetDirectoryName(Path.GetFullPath(decisionFile)),"图上修改-"+fingerprint.Substring(0,24)+".json");
        savedText=File.Exists(WorkingFile)?File.ReadAllText(WorkingFile):null;
        if(savedText!=null){
            data=Project.Decode<GraphDraftDocument>(savedText);
            Project.Check(data!=null&&data.schemaVersion==1&&data.projectId==project.RootId&&data.inputFingerprint==fingerprint&&
                data.originalPlan!=null&&InputFingerprint(data.originalPlan)==fingerprint,"图上修改与原始生成结果不匹配，请打开对应归档。");
            Project.Check(data.workingPlan!=null&&data.states!=null&&data.confirmations!=null&&data.semanticHistory!=null&&
                data.actions!=null&&data.applied!=null&&data.appliedVersions!=null&&data.issues!=null&&data.legacyExclusions!=null&&data.restoredLegacyKeys!=null,"图上修改记录不完整。");
            Project.Check(data.states.Values.All(s=>new[]{Pending,Confirmed,Excluded,Recheck}.Contains(s)),"图上建议的状态无效。");
        }else{
            data=new GraphDraftDocument{projectId=project.RootId,inputFingerprint=fingerprint,originalPlan=ClonePlan(input),workingPlan=ClonePlan(input)};
            data.legacyExclusions=new Dictionary<string,string>(LayerReview.Read(decisionFile).excluded);
            NormalizeIdentities();
            foreach(var row in Rows)data.states[row.key]=data.legacyExclusions.ContainsKey(row.key)?Excluded:Pending;
        }
        AttachContext();Plan.Index();RecoverCompletionReceipt();InvalidateChanged();ReconcileApplications();
    }
    internal static GraphDraft Load(Project project,RefinementPlan plan,string archiveOrDecisionFile){return new GraphDraft(project,plan,archiveOrDecisionFile);}
    void AttachContext(){
        Plan.archiveFolder=input.archiveFolder;Plan.decisionFile=WorkingFile;
        Plan.approvals=new Dictionary<string,SemanticDecision>(data.confirmations);
    }
    string ObjectReference(string reference){
        if(reference=="@module")return Plan.scope;
        if(reference!=null&&reference.StartsWith("@id:",StringComparison.Ordinal))return reference.Substring(4);
        var row=Rows.FirstOrDefault(r=>r.key==reference&&r.kind=="object");
        if(row==null)return null;
        return origin.ResolvedObjectId(ObjectReference(row.parent),row);
    }
    bool InScope(string id){
        return id!=null&&origin.Items.ContainsKey(id)&&(Plan.layerVersion==1?id==Plan.scope||origin.Items[id].Parent==Plan.scope:origin.Below(id,Plan.scope));
    }
    void RefreshOrigin(){origin=new Project(origin.Root);}
    void NormalizeIdentities(){
        foreach(var row in Rows){
            if(row.kind=="object"){
                string parent=ObjectReference(row.parent),id=origin.ResolvedObjectId(parent,row);
                if(row.identityMode==null){
                    row.resolvedId=id;
                    if(origin.Items.ContainsKey(id)&&origin.Items[id].Part.acceptedCandidate==id){row.identityMode="existing";row.identityFingerprint=origin.ObjectIdentityFingerprint(id);}
                    else row.identityMode=origin.Items.Values.Any(i=>i.Parent==parent&&String.Equals(i.Part.name,row.name,StringComparison.OrdinalIgnoreCase))?"unresolved":"new";
                }
            }else if(row.kind=="port"){
                string owner=ObjectReference(row.owner),id=Project.ResolvedPortId(owner,row);
                if(row.identityMode==null){
                    row.resolvedId=id;Item item;
                    var ports=owner!=null&&origin.Items.TryGetValue(owner,out item)?item.Part.ports:new List<Port>();
                    var known=ports.FirstOrDefault(p=>p.id==id&&p.dimension==Plan.dimension);
                    if(known!=null){row.identityMode="existing";row.identityFingerprint=Project.PortIdentityFingerprint(known);}
                    else row.identityMode=ports.Any(p=>p.name==row.name&&p.dimension==Plan.dimension)?"unresolved":"new";
                }
            }
            if(row.identityMode=="unresolved")data.issues[row.key]="请确认对应已有对象或端口，还是保留独立实例。";
        }
    }
    internal List<string> DependencyClosure(string key){return DependencyClosure(new[]{key});}
    internal List<string> DependencyClosure(IEnumerable<string> keys){
        var index=Plan.Index();var found=new HashSet<string>();var pending=new Stack<string>(keys);
        while(pending.Count>0){string key=pending.Pop();RefinementRow row;Project.Check(index.TryGetValue(key,out row),"找不到所选建议："+key);
            if(!found.Add(key))continue;foreach(string dependency in row.Dependencies())if(index.ContainsKey(dependency))pending.Push(dependency);}
        return Rows.Where(r=>found.Contains(r.key)).Select(r=>r.key).ToList();
    }
    internal List<string> DependentClosure(IEnumerable<string> keys){
        var found=Project.Dependents(Plan,keys);return Rows.Where(r=>found.Contains(r.key)).Select(r=>r.key).ToList();
    }
    GraphDraftAction Action(string kind,IEnumerable<string> selected,IEnumerable<string> affected,string reason=null,bool visual=false){
        return new GraphDraftAction{id=Project.Key(),action=kind,selectedKeys=selected.Distinct().ToArray(),affectedKeys=affected.Distinct().ToArray(),
            reason=reason??"",visualChecked=visual,reviewer=Environment.UserName,utc=DateTime.UtcNow.ToString("o")};
    }
    string Capture(){return Project.Json(data);}
    void RestoreFrame(string json){data=Project.Decode<GraphDraftDocument>(json);AttachContext();}
    void Revoke(string key,string state,string reason){
        SemanticDecision prior;
        if(data.confirmations.TryGetValue(key,out prior)){
            data.semanticHistory.Add(new SemanticDecision{fingerprint=prior.fingerprint,verdict=state,reason=reason,utc=DateTime.UtcNow.ToString("o"),reviewer=Environment.UserName,action="invalidate"});
            data.confirmations.Remove(key);Plan.approvals.Remove(key);
        }
        data.states[key]=state;
    }
    void Invalidate(IEnumerable<string> keys,string reason){
        foreach(string key in DependentClosure(keys)){
            if(IsApplied(key))continue;
            if(State(key)!=Excluded)Revoke(key,Recheck,reason);else Revoke(key,Excluded,reason);
            data.issues[key]=reason;
        }
    }
    void InvalidateChanged(){
        var index=Plan.Index();var changed=data.confirmations.Where(p=>!index.ContainsKey(p.Key)||p.Value==null||p.Value.fingerprint!=SemanticReview.Fingerprint(Plan,index[p.Key],index)).Select(p=>p.Key).ToArray();
        foreach(string key in changed){if(index.ContainsKey(key))Invalidate(new[]{key},"建议或依赖已修改，请重新确认。");else{data.confirmations.Remove(key);Plan.approvals.Remove(key);}}
    }
    void Finish(string before,GraphDraftAction action){
        data.actions.Add(action);AttachContext();
        try{PruneUnusedReferences();OrderDependencies();Persist();undo.Push(before);}catch{RestoreFrame(before);throw;}
    }
    void PruneUnusedReferences(){
        var used=new HashSet<string>(Rows.SelectMany(r=>r.Dependencies()));
        foreach(var row in Rows.Where(r=>r.referenceOnly&&!used.Contains(r.key)&&!IsApplied(r.key)).ToList()){
            Revoke(row.key,Recheck,"此端点引用已不再被建议使用。");Plan.selectionRows.Remove(row);data.states.Remove(row.key);data.issues.Remove(row.key);
        }
    }
    void OrderDependencies(){
        var remaining=Plan.selectionRows.ToList();var all=new HashSet<string>(remaining.Select(r=>r.key));var ready=new HashSet<string>();var ordered=new List<RefinementRow>();
        while(remaining.Count>0){var batch=remaining.Where(r=>r.Dependencies().All(k=>!all.Contains(k)||ready.Contains(k))).ToList();
            Project.Check(batch.Count>0,"建议的结构依赖形成循环，请撤销本次对应。");
            foreach(var row in batch){ordered.Add(row);ready.Add(row.key);remaining.Remove(row);}}
        Plan.selectionRows=ordered;
    }
    internal void Persist(){
        InvalidateChanged();Plan.Index();
        LayerReview.Locked(WorkingFile,()=>{
            string text=Project.Json(data);Project.Write(WorkingFile,text,savedText);savedText=text;return true;
        });
    }
    internal List<string> Confirm(string key,bool visualChecked=false,string optionalReason=null){return Confirm(new[]{key},visualChecked,optionalReason);}
    internal List<string> Confirm(IEnumerable<string> keys,bool visualChecked=false,string optionalReason=null){
        RefreshOrigin();var changed=ReconcileAppliedReferences();if(changed.Count>0){Persist();throw new Project.RowConflict(Rows.First(r=>r.key==changed[0]),data.issues[changed[0]]);}
        InvalidateChanged();string[] selected=keys.Distinct().ToArray();var closure=DependencyClosure(selected);var index=Plan.Index();
        Project.Check(closure.All(k=>State(k)!=Excluded),"这组建议包含暂不采用的依赖，请先恢复该项或调整连接。");
        Project.Check(visualChecked||closure.All(k=>!index[k].evidence.Any(p=>p.needsVisualReview)),"这组建议包含图面证据，请先核对图面并勾选确认。");
        var problems=origin.CheckSelection(Plan,closure);
        if(problems.Count>0){foreach(var p in problems){Revoke(p.Key,Recheck,p.Value);data.issues[p.Key]=p.Value;}Persist();var first=problems.First();throw new Project.RowConflict(index[first.Key],first.Value);}
        string before=Capture();var action=Action("confirm",selected,closure,optionalReason,visualChecked);
        foreach(string key in closure){
            if(IsApplied(key))continue;
            var row=index[key];var record=new SemanticDecision{fingerprint=SemanticReview.Fingerprint(Plan,row,index),verdict="支持",
                reason=String.IsNullOrWhiteSpace(optionalReason)?"在主拓扑确认所选建议及已列出的结构依赖":optionalReason.Trim(),
                reviewer=action.reviewer,utc=action.utc,visualChecked=visualChecked,actionId=action.id,action="graph-confirm",relatedKeys=closure.ToArray()};
            data.confirmations[key]=record;data.semanticHistory.Add(record);data.states[key]=Confirmed;data.issues.Remove(key);
        }
        Finish(before,action);return closure;
    }
    internal List<string> Exclude(string key){return Exclude(new[]{key});}
    internal List<string> Exclude(IEnumerable<string> keys){
        string[] selected=keys.Distinct().ToArray();DependencyClosure(selected);var affected=DependentClosure(selected).Where(k=>!IsApplied(k)).ToList();
        string before=Capture();foreach(string key in affected){Revoke(key,Excluded,"图上暂不采用该项及依赖它的建议");data.issues.Remove(key);}
        Finish(before,Action("exclude",selected,affected));return affected;
    }
    internal List<string> Restore(string key){return Restore(new[]{key});}
    internal List<string> Restore(IEnumerable<string> keys){
        string[] selected=keys.Distinct().ToArray();var affected=DependencyClosure(selected).Where(k=>State(k)==Excluded&&!IsApplied(k)).ToList();
        string before=Capture();foreach(string key in affected){data.states[key]=Pending;data.issues.Remove(key);
            if(data.legacyExclusions.ContainsKey(key)&&!data.restoredLegacyKeys.Contains(key))data.restoredLegacyKeys.Add(key);}
        Finish(before,Action("restore",selected,affected));return affected;
    }
    internal void Undo(){
        Project.Check(CanUndo,"没有可撤销的草稿操作。");
        string current=Capture(),previous=undo.Pop();var history=data.semanticHistory.ToList();var actions=data.actions.ToList();
        var currentConfirmations=data.confirmations.Values.ToList();RestoreFrame(previous);
        foreach(var record in currentConfirmations)history.Add(new SemanticDecision{fingerprint=record.fingerprint,verdict="撤销",reason="撤销上一步图上操作",utc=DateTime.UtcNow.ToString("o"),action="undo"});
        history.AddRange(data.confirmations.Values);data.semanticHistory=history;
        actions.Add(Action("undo",new string[0],Rows.Select(r=>r.key)));data.actions=actions;
        try{Persist();}catch{RestoreFrame(current);undo.Push(previous);throw;}
    }
    RefinementRow Row(string key,string kind){var row=Rows.FirstOrDefault(r=>r.key==key);Project.Check(row!=null&&row.kind==kind,"请选择对应类型的建议。");Project.Check(!IsApplied(key),"此项已经应用；请先撤销工程应用或生成新的修改建议。");return row;}
    internal void PickObject(string rowKey,string targetId){
        RefreshOrigin();
        var row=Row(rowKey,"object");string before=Capture();
        if(String.IsNullOrEmpty(targetId)){row.identityMode="new";row.resolvedId="obj-"+Project.Key();row.identityFingerprint=null;}
        else{if(targetId.StartsWith("@id:",StringComparison.Ordinal))targetId=targetId.Substring(4);Project.Check(InScope(targetId),"请选择本次范围中的已有对象。");
            row.identityMode="existing";row.resolvedId=targetId;row.identityFingerprint=origin.ObjectIdentityFingerprint(targetId);}
        // An owner change also changes the address of every dependent new port.
        foreach(var port in Rows.Where(r=>r.kind=="port"&&r.owner==rowKey)){
            bool ambiguous=port.identityMode=="existing"||origin.Items.ContainsKey(row.resolvedId)&&origin.Items[row.resolvedId].Part.ports.Any(p=>p.name==port.name&&p.dimension==Plan.dimension);
            port.identityFingerprint=null;port.resolvedId="port-"+Project.Key();port.identityMode=ambiguous?"unresolved":"new";
        }
        Invalidate(new[]{rowKey},"对象对应已修改，请重新检查相关端口和关系。");
        var action=Action("object-identity",new[]{rowKey},DependentClosure(new[]{rowKey}));action.values["mode"]=row.identityMode;action.values["targetId"]=row.resolvedId;Finish(before,action);
    }
    internal void PickPort(string rowKey,string targetPortId){
        RefreshOrigin();
        var row=Row(rowKey,"port");string owner=ObjectReference(row.owner);string before=Capture();
        if(String.IsNullOrEmpty(targetPortId)){Project.Check(!row.referenceOnly,"端点引用不能直接变成无依据的新端口。");row.identityMode="new";row.resolvedId="port-"+Project.Key();row.identityFingerprint=null;}
        else{Project.Check(owner!=null&&origin.Items.ContainsKey(owner),"请先选择已有的端口所属对象。");var port=origin.Items[owner].Part.ports.FirstOrDefault(p=>p.id==targetPortId&&p.dimension==Plan.dimension);
            Project.Check(port!=null,"所选端口不存在或图类型不匹配。");row.identityMode="existing";row.resolvedId=port.id;row.identityFingerprint=Project.PortIdentityFingerprint(port);}
        Invalidate(new[]{rowKey},"端口对应已修改，请重新确认依赖关系。");var action=Action("port-identity",new[]{rowKey},DependentClosure(new[]{rowKey}));action.values["targetId"]=row.resolvedId;Finish(before,action);
    }
    internal void ResolveRole(string rowKey,bool left,string targetId){
        RefreshOrigin();
        var row=Row(rowKey,"sketch");string before=Capture();string reference=null;
        if(!String.IsNullOrEmpty(targetId)){
            if(targetId.StartsWith("@new:",StringComparison.Ordinal)){Project.Check(Rows.Any(r=>r.key==targetId&&r.kind=="object"),"找不到所选候选对象。");reference=targetId;}
            else{if(targetId.StartsWith("@id:",StringComparison.Ordinal))targetId=targetId.Substring(4);Project.Check(origin.Items.ContainsKey(targetId),"找不到所选工程对象。");reference="@id:"+targetId;}
        }
        string mention=Project.MentionOf(row,left).id;var changed=new HashSet<string>();
        foreach(var sketch in Rows.Where(r=>r.kind=="sketch"&&!IsApplied(r.key))){
            if(Project.MentionOf(sketch,true).id==mention){sketch.leftId=reference;sketch.leftIdentityMode=reference==null?"independent":"mapped";changed.Add(sketch.key);}
            if(Project.MentionOf(sketch,false).id==mention){sketch.rightId=reference;sketch.rightIdentityMode=reference==null?"independent":"mapped";changed.Add(sketch.key);}
        }
        Invalidate(changed,"提及对应已修改；相关关系仍需分别确认。");var action=Action("role-identity",new[]{rowKey},changed);action.values["mentionId"]=mention;action.values["target"]=reference??"independent";Finish(before,action);
    }
    internal void ReconnectToPort(string edgeKey,bool source,string portRowKey){
        var edge=Row(edgeKey,"edge");var port=Rows.FirstOrDefault(r=>r.key==portRowKey&&r.kind=="port");Project.Check(port!=null,"找不到所选候选端口。");
        string before=Capture();if(source)edge.source=portRowKey;else edge.target=portRowKey;
        Invalidate(new[]{edgeKey},"连线端点已修改，请重新确认方向、接口和依据。");var action=Action("reconnect",new[]{edgeKey},DependentClosure(new[]{edgeKey}));action.values[source?"source":"target"]=portRowKey;Finish(before,action);
    }
    internal void Reconnect(string edgeKey,bool source,string nodeId,string portId){
        RefreshOrigin();
        var edge=Row(edgeKey,"edge");if(nodeId!=null&&nodeId.StartsWith("@id:",StringComparison.Ordinal))nodeId=nodeId.Substring(4);
        Project.Check(InScope(nodeId),"请选择本次范围中的端口。");var port=origin.Items[nodeId].Part.ports.FirstOrDefault(p=>p.id==portId&&p.dimension==Plan.dimension);
        Project.Check(port!=null,"所选端口不存在或图类型不匹配。");string before=Capture();
        string key="graph-port-"+Project.Key();var reference=new RefinementRow{key=key,kind="port",owner="@id:"+nodeId,name=port.name,side=port.side,dimension=Plan.dimension,
            terminalKind=port.terminalKind,members=Copy(port.members),identityMode="existing",resolvedId=port.id,identityFingerprint=Project.PortIdentityFingerprint(port),referenceOnly=true,evidence=new List<RefinementProof>()};
        Plan.selectionRows.Insert(Plan.selectionRows.IndexOf(edge),reference);data.states[key]=Pending;
        if(source)edge.source=key;else edge.target=key;
        Invalidate(new[]{edgeKey},"连线端点已修改，请重新确认方向、接口和依据。");var action=Action("reconnect",new[]{edgeKey},new[]{edgeKey,key});action.values[source?"source":"target"]=nodeId+"/"+portId;Finish(before,action);
    }
    internal void ReplaceExisting(string rowKey,string existingId){
        RefreshOrigin();
        if(String.IsNullOrEmpty(existingId)){CancelReplacement(rowKey);return;}
        var row=Rows.FirstOrDefault(r=>r.key==rowKey);Project.Check(row!=null&&(row.kind=="edge"||row.kind=="sketch")&&!IsApplied(rowKey),"请选择尚未应用的连接建议。");
        if(row.kind=="edge"){
            var old=origin.Links.edges.FirstOrDefault(e=>e.id==existingId);
            Project.Check(old!=null&&old.dimension==Plan.dimension&&(origin.Below(old.from.node,Plan.scope)||origin.Below(old.to.node,Plan.scope)),"请选择本次范围内、相同图类型的已有连线。");
        }else{
            Project.Check(existingId!=rowKey,"这是同一份示意记录，将按相同标识更新，无需另设替换。");
            Project.Check((origin.Links.layerSketches??new List<RefinementRow>()).Any(r=>r.key==existingId&&r.scope==Plan.scope&&r.dimension==Plan.dimension),"请选择本层相同图类型的已有示意。");
        }
        string fingerprint=origin.ExistingRelationFingerprint(existingId,row.kind=="sketch");Project.Check(fingerprint!=null,"旧关系已不存在，请刷新。");
        string before=Capture();row.replacesEdgeId=row.kind=="edge"?existingId:null;row.replacesSketchKey=row.kind=="sketch"?existingId:null;row.replacedFingerprint=fingerprint;
        Invalidate(new[]{rowKey},"已指定待替换旧关系，请对照旧线和新线后重新确认。");var action=Action("replace",new[]{rowKey},DependentClosure(new[]{rowKey}));action.values["oldId"]=existingId;action.values["oldFingerprint"]=fingerprint;Finish(before,action);
    }
    internal void CancelReplacement(string rowKey){
        var row=Rows.FirstOrDefault(r=>r.key==rowKey);Project.Check(row!=null&&(row.kind=="edge"||row.kind=="sketch")&&!IsApplied(rowKey),"请选择尚未应用的连接建议。");
        string before=Capture();row.replacesEdgeId=row.replacesSketchKey=row.replacedFingerprint=null;Invalidate(new[]{rowKey},"已取消替换；请确认是否将此关系独立加入。");Finish(before,Action("cancel-replacement",new[]{rowKey},DependentClosure(new[]{rowKey})));
    }
    internal List<string> InvalidateSource(string owner,string file){
        RefreshOrigin();string family=origin.CurrentDocumentId(origin.DocumentId(owner,file));
        var families=new Dictionary<string,string>(StringComparer.Ordinal);
        Func<string,string,string,bool> matches=(knownId,proofOwner,proofFile)=>{
            string id=knownId;
            if(String.IsNullOrWhiteSpace(id)){
                if(String.IsNullOrWhiteSpace(proofOwner)||String.IsNullOrWhiteSpace(proofFile))return false;
                id=origin.DocumentId(proofOwner,proofFile);
            }
            string current;if(!families.TryGetValue(id,out current))families[id]=current=origin.CurrentDocumentId(id);
            return current==family;
        };
        var affected=Rows.Where(r=>r.evidence.Any(p=>matches(p.documentId,p.owner,p.doc)||p.versionScope!=null&&matches(p.versionScope.documentId,p.versionScope.owner,p.versionScope.file))).Select(r=>r.key).ToArray();
        if(affected.Length==0)return new List<string>();string before=Capture();Invalidate(affected,"来源文件已有新修订，请更新建议并重新检查引用位置。");
        var all=DependentClosure(affected);var action=Action("source-change",affected,all);action.values["owner"]=owner;action.values["file"]=file;action.values["documentId"]=family;Finish(before,action);return all;
    }
    internal void MarkNeedsReview(string reason){
        string before=Capture();var keys=Rows.Where(r=>!IsApplied(r.key)).Select(r=>r.key).ToArray();Invalidate(keys,String.IsNullOrWhiteSpace(reason)?"工程或输入已变化，请重新检查。":reason);Finish(before,Action("recheck",keys,keys,reason));
    }
    void ReconcileApplications(){
        if(data.applied.Count==0)return;
        var active=new HashSet<string>(origin.ActiveTopologyVersionIds());
        var stale=data.applied.Keys.Where(k=>!data.appliedVersions.ContainsKey(k)||!String.IsNullOrEmpty(data.appliedVersions[k])&&!active.Contains(data.appliedVersions[k])).ToArray();
        foreach(string key in stale){data.applied.Remove(key);data.appliedVersions.Remove(key);}
        if(stale.Length>0)Invalidate(stale,"这组建议对应的拓扑应用已回退，请按当前版本重新检查。");
        ReconcileAppliedReferences();
    }
    List<string> ReconcileAppliedReferences(){
        // Completed history stays history. Only dependencies still used by pending
        // proposals are re-opened; a user-deleted old line is never resurrected.
        var pending=Rows.Where(r=>!IsApplied(r.key)&&State(r.key)!=Excluded).Select(r=>r.key).ToArray();
        var needed=new HashSet<string>(DependencyClosure(pending));var changed=new List<string>();
        foreach(var row in Rows.Where(r=>IsApplied(r.key)&&needed.Contains(r.key)&&(r.kind=="object"||r.kind=="port"))){
            string id=data.applied[row.key].modelId;bool matches;
            if(row.kind=="object"){
                Item item;matches=origin.Items.TryGetValue(id,out item);
                if(matches)matches=row.identityMode=="existing"?origin.ObjectIdentityFingerprint(id)==row.identityFingerprint:
                    item.Part.acceptedCandidate==id&&item.Parent==ObjectReference(row.parent)&&item.Part.name==row.name;
            }else{
                string owner=ObjectReference(row.owner);Item item;
                var port=owner!=null&&origin.Items.TryGetValue(owner,out item)?item.Part.ports.FirstOrDefault(p=>p.id==Project.ResolvedPortId(owner,row)&&p.dimension==Plan.dimension):null;
                string expected=row.identityMode=="existing"?row.identityFingerprint:Project.PortIdentityFingerprint(new Port{id=Project.ResolvedPortId(owner,row),name=row.name,dimension=Plan.dimension,terminalKind=row.terminalKind,members=row.members});
                matches=port!=null&&Project.PortIdentityFingerprint(port)==expected;
            }
            if(!matches)changed.Add(row.key);
        }
        foreach(string key in changed){data.applied.Remove(key);data.appliedVersions.Remove(key);}
        if(changed.Count>0){Invalidate(changed,"已应用的依赖已被删除或修改。请先重新确认对象或端口，再确认使用它的建议。");data.actions.Add(Action("reference-changed",changed,DependentClosure(changed)));}
        return changed;
    }
    internal void OnTopologyUndone(string versionId){
        RefreshOrigin();string before=Capture();
        var keys=data.appliedVersions.Where(p=>p.Value==versionId).Select(p=>p.Key).ToArray();
        foreach(string key in keys){data.applied.Remove(key);data.appliedVersions.Remove(key);}
        if(keys.Length>0)Invalidate(keys,"这次拓扑应用已撤销，请按当前版本重新检查。");
        ReconcileApplications();data.actions.Add(Action("topology-undone",keys,DependentClosure(keys),versionId));
        try{Persist();undo.Clear();}catch{RestoreFrame(before);throw;}
    }
    string ReceiptFile(){return origin.HistoryPath("graph-receipts/"+Project.IdentityHash(Path.GetFullPath(WorkingFile).ToUpperInvariant())+".json");}
    void RecordApplied(IEnumerable<AdoptionResult> results,string version){
        foreach(var result in results){
            if(!data.applied.ContainsKey(result.key)||result.status!="相同")data.appliedVersions[result.key]=version??"";
            data.applied[result.key]=result;
        }
    }
    static void Warn(IEnumerable<AdoptionResult> results,string text){foreach(var result in results)result.warning=String.IsNullOrEmpty(result.warning)?text:result.warning+Environment.NewLine+text;}
    void SaveCompletionReceipt(List<AdoptionResult> results,string appliedVersion,string priorHash){
        var receipt=new GraphDraftReceipt{projectId=origin.RootId,inputFingerprint=data.inputFingerprint,workingFile=Path.GetFullPath(WorkingFile),
            priorWorkingHash=priorHash,versionId=LastVersionId,appliedVersion=appliedVersion,utc=DateTime.UtcNow.ToString("o"),results=results};
        using(Project.AcquireProjectLock(origin.Root)){
            origin.EnsureHistoryFolder("graph-receipts");string path=ReceiptFile();
            Project.Write(path,Project.Json(receipt),File.Exists(path)?File.ReadAllText(path):null);
        }
    }
    void RecoverCompletionReceipt(){
        string path=ReceiptFile();if(!File.Exists(path))return;
        var receipt=Project.Decode<GraphDraftReceipt>(File.ReadAllText(path));
        Project.Check(receipt!=null&&receipt.schemaVersion==1&&receipt.projectId==origin.RootId&&receipt.inputFingerprint==data.inputFingerprint&&
            Project.Eq(receipt.workingFile,Path.GetFullPath(WorkingFile))&&receipt.results!=null&&receipt.results.All(r=>r!=null&&!String.IsNullOrEmpty(r.key)&&!String.IsNullOrEmpty(r.modelId)),"建议应用完成记录不完整，请核对当前工程版本。");
        if(receipt.priorWorkingHash!=Project.TextHash(savedText))return;
        Project.Check(receipt.results.All(r=>Rows.Any(row=>row.key==r.key)),"建议应用完成记录与工作副本的条目不匹配。");
        if(!String.IsNullOrEmpty(receipt.appliedVersion)&&!origin.ActiveTopologyVersionIds().Contains(receipt.appliedVersion)){
            Invalidate(receipt.results.Select(r=>r.key),"这次应用已经回退，请按当前版本重新检查。");return;
        }
        RecordApplied(receipt.results,receipt.appliedVersion);LastVersionId=receipt.versionId;
        data.actions.Add(Action("recover-application",receipt.results.Select(r=>r.key),receipt.results.Select(r=>r.key),"已从工程完成记录恢复应用状态。"));
    }
    internal List<AdoptionResult> Apply(){
        RefreshOrigin();var changed=ReconcileAppliedReferences();if(changed.Count>0){Persist();throw new Project.RowConflict(Rows.First(r=>r.key==changed[0]),data.issues[changed[0]]);}
        InvalidateChanged();var confirmed=ConfirmedKeys;Project.Check(confirmed.Count>0,"请先在主拓扑确认要应用的建议。");var keys=DependencyClosure(confirmed);
        Project.Check(keys.All(k=>State(k)==Confirmed||IsApplied(k)),"确认的建议仍有未确认依赖，请先确认该组。");
        var problems=origin.CheckSelection(Plan,keys);if(problems.Count>0){foreach(var problem in problems){Revoke(problem.Key,Recheck,problem.Value);data.issues[problem.Key]=problem.Value;}Persist();var first=problems.First();throw new Project.RowConflict(Rows.First(r=>r.key==first.Key),first.Value);}
        Persist();
        return LayerReview.Locked(WorkingFile,()=>{
            Project.Check(File.ReadAllText(WorkingFile)==savedText,"图上建议已被其他窗口修改，请重新打开。");
            string priorHash=Project.TextHash(savedText);
            var results=LayerReview.Locked(decisionFile,()=>{
                var current=LayerReview.Read(decisionFile);var restore=new List<string>();
                foreach(string key in keys){string reason,originalReason;if(!current.excluded.TryGetValue(key,out reason))continue;
                    Project.Check(data.restoredLegacyKeys.Contains(key)&&data.legacyExclusions.TryGetValue(key,out originalReason)&&reason==originalReason,"这条建议在其他复核记录中已被暂不采用，请先核对并恢复："+key);restore.Add(key);}
                if(restore.Count>0)LayerReview.Decide(decisionFile,restore,"恢复","在主拓扑恢复并确认所选建议");
                return LayerReview.Adopt(decisionFile,origin,Plan,keys.ToArray());
            });
            LastVersionId=origin.LastAppliedVersionId;
            string appliedVersion=LastVersionId;
            try{RefreshOrigin();if(appliedVersion==null)appliedVersion=origin.ActiveTopologyVersionIds().FirstOrDefault()??"";}
            catch(Exception ex){Warn(results,"拓扑应用已完成，但刷新当前工程状态失败："+ex.GetBaseException().Message);}
            RecordApplied(results,appliedVersion);data.actions.Add(Action("apply",confirmed,keys));undo.Clear();
            try{SaveCompletionReceipt(results,appliedVersion,priorHash);}catch(Exception ex){Warn(results,"拓扑应用已完成，但应用完成记录未能保存："+ex.GetBaseException().Message);}
            try{Persist();}catch(Exception ex){Warn(results,"拓扑应用已完成，但图上建议状态未能保存。请保留此窗口并核对当前版本："+ex.GetBaseException().Message);}
            return results;
        });
    }
}
}
