using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    const string ClaimPolicy="nrts-claim/2";
    static readonly string[] Stages={"specified","designed","configured","assembled","tested","operational","retired"};
    static readonly string[] Roles={"supports","contradicts","context","qualifies"};
    static readonly Map[] Predicates={
        Predicate("identity.same_entity","project_object","project_object",true,"identity_correspondence",null,null,true),
        Predicate("design.represents","native_entity","project_object",false,"explicit_design_correspondence",null,"designed"),
        Predicate("structure.parent","native_entity|project_object","native_entity|project_object",false,"explicit_parent","native_parent/1",null),
        Predicate("design.has_declared_label","native_entity","literal:string",false,"native_label","native_label/1","designed"),
        Predicate("revision.applies_to","project_object","literal:string",false,"instance_revision_correspondence",null,null),
        Predicate("connectivity.same_net","native_entity","native_entity",true,"scoped_pad_memberships","native_same_net/1","designed"),
        Predicate("connectivity.design_path","native_entity","native_entity",false,"scoped_path_segments","native_path/1","designed"),
        Predicate("interface.specified_mate","project_object|project_port","project_object|project_port",true,"specified_contacts",null,"specified"),
        Predicate("interface.observed_mate","project_object|project_port","project_object|project_port",true,"observed_assembly",null,"assembled"),
        Predicate("system.implements","project_object","project_object|literal:string",false,"implementation_evidence",null,null),
        Predicate("behavior.tested_result","project_object","literal:string|literal:boolean|literal:integer|literal:decimal",false,"trusted_test_observation",null,"tested")
    };
    static Map Predicate(string id,string subject,string obj,bool symmetric,string obligation,string rule,string stage,bool allowAny=false){
        return D.Obj("id",id,"version",1,"subjectKinds",subject.Split('|'),"objectKinds",obj.Split('|'),"symmetric",symmetric,
            "requiredStage",stage,"nativeSnapshotRequired",true,"roles",Roles,"obligations",new[]{obligation},
            "conflictRuleId",id=="structure.parent"?"same_scope_parent_value/1":
                id=="design.has_declared_label"?"same_snapshot_label_value/1":"no_automatic_conflict/1",
            "validatorId",rule,"allowsAnyConfiguration",allowAny);
    }
    static Map PredicateSpec(Map statement){
        var reference=D.MapAt(statement,"predicate");
        var rule=Predicates.SingleOrDefault(p=>D.Text(p,"id")==D.Text(reference,"id")&&D.Int(p,"version")==D.Int(reference,"version"));
        D.Require(rule!=null,"predicate.unknown","Predicate and version must be registered.","statement.predicate");
        return rule;
    }
    static string ClaimScope(Map claim){return V2(claim)?D.Text(D.MapAt(claim,"scope"),"projectScope"):D.Text(claim,"scope");}
    static Map[] Set(IEnumerable<Map> values){
        return values.GroupBy(D.Json,StringComparer.Ordinal).OrderBy(x=>x.Key,StringComparer.Ordinal).Select(x=>x.First()).ToArray();
    }
    static void SemanticValue(object value,string field){
        var map=value as Map;
        var list=value as IEnumerable<object>;
        D.Require(!(value is decimal)&&!(value is double)&&!(value is float),"knowledge.schema","Use a typed decimal string and unit for measurements.",field);
        if(map!=null){foreach(var kv in map)SemanticValue(kv.Value,field+"."+kv.Key);}
        else if(list!=null){foreach(var item in list)SemanticValue(item,field+"[]");}
    }
    static void ScopeValue(Map value,bool allowAny,string field,bool condition){
        string state=D.Text(value,"state");object payload=D.Get(value,condition?"value":"id");
        D.Require(state!="any"||allowAny,"scope.invalid","Wildcard is not permitted by this predicate.","scope."+field);
        D.Require(state=="known"?payload!=null:!value.ContainsKey(condition?"value":"id"),"scope.invalid","Scope value does not agree with its declared state.","scope."+field);
    }
    Map ScopedSource(Map scope,string snapshot,string artifact){
        var known=store.Of("evidence").Select(Data).Concat(store.Of("evidence-reads").Select(Data))
            .FirstOrDefault(e=>V2(e)&&SnapshotId(e)==snapshot&&EvidenceDocument(e)==artifact);
        string doc=EvidenceDocument(known),sha=EvidenceSha(known);
        D.Require(doc.Length>0,"reference.not_found","Snapshot must resolve through committed evidence or a read event.","scope.designSnapshotRefs");
        D.Require(project.KnowledgeDocumentInScope(D.Text(scope,"projectScope"),doc),"reference.cross_project","Snapshot is outside project scope.","scope.designSnapshotRefs");
        D.Require(source.Digest(doc)==sha,"source.snapshot_mismatch","The scoped source no longer has the specified bytes.","scope.designSnapshotRefs");
        return known;
    }
    string EndpointKind(Map e,Map scope){
        string kind=D.Text(e,"kind"),id=D.Text(e,"id"),scopeId=D.Text(scope,"projectScope");
        if(kind=="literal"){
            string valueType=D.Text(e,"valueType");object v=D.Get(e,"value");
            bool valid=valueType=="string"&&v is string||valueType=="boolean"&&v is bool||
                valueType=="integer"&&(v is long||v is int)||valueType=="decimal"&&v is string
                &&Regex.IsMatch((string)v,@"\A-?(0|[1-9][0-9]*)(\.[0-9]+)?\z")&&D.Text(e,"unit").Length>0;
            D.Require(valid&&(valueType=="decimal"||!e.ContainsKey("unit")),"reference.type_mismatch","Literal value does not match its type.","statement.object");
            return "literal:"+valueType;
        }
        if(kind=="native_entity"){
            string snap=D.Text(e,"snapshotId");
            Map binding=D.Maps(scope,"designSnapshotRefs").SingleOrDefault(s=>D.Text(s,"id")==snap);
            D.Require(binding!=null,"scope.invalid","Native endpoint requires its exact design snapshot in scope.","statement.endpoint.snapshotId");
            var known=ScopedSource(scope,snap,D.Text(binding,"artifactId"));
            var pack=source.Native(EvidenceDocument(known),EvidenceSha(known));
            D.Require(D.Maps(pack,"entities").Any(x=>D.Text(x,"id")==id),"reference.not_found","Native endpoint is absent from the exact snapshot.","statement.endpoint.id");
        }else{
            D.Require(!e.ContainsKey("snapshotId"),"scope.invalid","Engineering identity cannot include a native snapshot.","statement.endpoint.snapshotId");
            if(kind=="project_port"){
                var snap=project.KnowledgeSnapshot(scopeId);
                D.Require(D.Maps(snap,"objects").Any(x=>D.Maps(x,"ports").Any(p=>D.Text(p,"id")==id)),
                    "reference.not_found","Port is absent from the engineering scope.","statement.endpoint.id");
            }else D.Require(project.KnowledgeProjectRef(scopeId,"@id:"+id),"reference.cross_project","Engineering endpoint is outside the project scope.","statement.endpoint.id");
        }
        return kind;
    }
    Map ProposeV2(Map args){
        var input=D.MapAt(args,"statement");
        var rule=PredicateSpec(input);
        var scope=new Map(D.MapAt(args,"scope"));
        Scope(D.Text(scope,"projectScope"));
        string stage=D.Text(scope,"engineeringStage");
        D.Require(Stages.Contains(stage)&&(D.Text(rule,"requiredStage").Length==0||D.Text(rule,"requiredStage")==stage),
            "scope.invalid","Predicate does not support this engineering stage.","scope.engineeringStage");
        ScopeValue(D.MapAt(scope,"configuration"),D.Flag(rule,"allowsAnyConfiguration"),"configuration",false);
        foreach(var c in D.Maps(scope,"conditions"))ScopeValue(c,false,"conditions[]",true);
        scope["conditions"]=Set(D.Maps(scope,"conditions"));scope["designSnapshotRefs"]=Set(D.Maps(scope,"designSnapshotRefs"));
        D.Require(!D.Maps(scope,"designSnapshotRefs").GroupBy(x=>D.Text(x,"id")).Any(g=>g.Count()>1),
            "scope.invalid","A snapshot cannot be supplied with different artifact bindings.","scope.designSnapshotRefs");
        foreach(var binding in D.Maps(scope,"designSnapshotRefs"))ScopedSource(scope,D.Text(binding,"id"),D.Text(binding,"artifactId"));
        var subject=D.MapAt(input,"subject");var obj=D.MapAt(input,"object");
        string sk=EndpointKind(subject,scope),ok=EndpointKind(obj,scope);
        D.Require(D.Strings(rule,"subjectKinds").Contains(sk)&&D.Strings(rule,"objectKinds").Contains(ok),
            "reference.type_mismatch","Endpoint kinds disagree with the predicate signature.","statement");
        if(D.Flag(rule,"symmetric")&&StringComparer.Ordinal.Compare(D.Json(subject),D.Json(obj))>0){
            var swap=subject;subject=obj;obj=swap;
        }
        var qualifiers=D.MapAt(input,"qualifiers");
        SemanticValue(qualifiers,"statement.qualifiers");SemanticValue(scope,"scope");
        if(D.Text(rule,"id")=="connectivity.design_path"){
            KnowledgeContract.Record("PathQualifiers",qualifiers);
            foreach(var member in D.Maps(qualifiers,"via"))
                D.Require(EndpointKind(member,scope)=="native_entity","reference.type_mismatch","Path intermediate must be native.","statement.qualifiers.via");
        }
        var statement=D.Obj("subject",subject,"predicate",D.MapAt(input,"predicate"),"object",obj,"qualifiers",qualifiers);
        string id=D.Id("Claim",project.RootId,statement,scope);
        var old=store.Find(id);
        if(old!=null){NoMutation=true;return D.Obj("claim",Data(old),"head",ClaimHead(id),"status","no_change");}
        var lineage=D.MapAt(args,"lineage");
        if(lineage.Count>0){
            var prior=Get(D.Text(lineage,"claimId"),"Claim");
            D.Require(ClaimScope(prior)==D.Text(scope,"projectScope"),"reference.cross_project","Claim lineage crosses project scope.","lineage.claimId");
            Change("claim_"+D.Text(lineage,"kind"),id,D.Obj("priorClaimRef",D.Text(lineage,"claimId"),"reason",D.Text(lineage,"reason")));
        }
        var claim=D.Obj("schemaVersion",2,"claimId",id,"projectId",project.RootId,"statement",statement,"scope",scope,
            "displayText",D.Get(args,"displayText"),"createdAt",D.Utc(),"createdBy","workspace_requester","runRef",run);
        Add("claims",id,"Claim",claim);
        return D.Obj("claim",claim,"head",NewRevision(claim,null,args,rule),"status","proposed");
    }
    Map ReviseV2(Map args){
        string id=D.Text(args,"claimId");
        var claim=Get(id,"Claim");
        D.Require(V2(claim),"reference.type_mismatch","Legacy claims require an explicit new-claim mapping.","claimId");
        var old=ClaimHead(id);
        D.Require(D.Text(old,"claimRevisionId")==D.Text(args,"expectedHeadRevisionId"),"revision.conflict","Claim head changed.","expectedHeadRevisionId");
        return NewRevision(claim,old,args,PredicateSpec(D.MapAt(claim,"statement")));
    }
    static IEnumerable<string> PremiseIds(Map r){
        return V2(r)?D.Maps(r,"premiseClaimRevisionRefs").Select(x=>D.Text(x,"id")):D.Strings(r,"premiseClaimRevisions");
    }
    void CheckPremise(string root,string id,string scope,HashSet<string> visited){
        var p=Get(id,"ClaimRevision");
        string claim=D.Text(p,"claimId");
        D.Require(root!=claim,"dependency.cycle","Hard premises cannot depend on any revision of the same claim.","premiseClaimRevisionRefs");
        D.Require(ClaimScope(Get(claim,"Claim"))==scope,"reference.cross_project","Premise is outside the claim scope.","premiseClaimRevisionRefs");
        if(visited.Add(id))foreach(string parent in PremiseIds(p))CheckPremise(root,parent,scope,visited);
    }
    Map NewRevision(Map claim,Map old,Map args,Map rule){
        string id=D.Text(claim,"claimId"),scope=ClaimScope(claim);
        var links=Set(D.Maps(args,"evidenceLinks"));
        var obligations=D.Strings(rule,"obligations");
        foreach(var link in links){
            D.Require(obligations.Contains(D.Text(link,"obligation")),"assessment.obligation_missing","Evidence link uses an unregistered obligation.","evidenceLinks[].obligation");
            CheckEvidenceScope(new[]{D.Text(link,"evidenceId")},scope);
        }
        var premises=Set(D.Maps(args,"premiseClaimRevisionRefs"));
        var visited=new HashSet<string>(StringComparer.Ordinal);
        foreach(var premise in premises)CheckPremise(id,D.Text(premise,"id"),scope,visited);
        string rationale=D.Text(args,"rationale");
        if(old!=null&&D.Json(links)==D.Json(D.Get(old,"evidenceLinks"))&&D.Json(premises)==D.Json(D.Get(old,"premiseClaimRevisionRefs"))&&rationale==D.Text(old,"rationale")){
            NoMutation=true;
            var result=new Map(old);result.Add("status","no_change");return result;
        }
        long n=old==null?1:D.Int(old,"revisionNumber")+1;
        var basis=D.Obj("evidenceLinks",links,"premiseClaimRevisionRefs",premises,"rationale",rationale);
        string rev=D.Id("ClaimRevision",project.RootId,id,n,D.Get(old,"claimRevisionId"),basis);
        var roles=links.GroupBy(x=>D.Text(x,"evidenceId")).Where(g=>g.Any(x=>D.Text(x,"role")=="supports")
            &&g.Any(x=>D.Text(x,"role")=="contradicts")).Select(g=>g.Key).ToArray();
        var value=new Map(basis){{"schemaVersion",2},{"claimRevisionId",rev},{"claimId",id},{"revisionNumber",n},
            {"previousRevisionId",D.Get(old,"claimRevisionId")},{"changeReason",D.Text(args,"changeReason")},
            {"conflictingEvidenceUses",roles},{"projectId",project.RootId},{"createdAt",D.Utc()},{"createdBy","workspace_requester"},{"runRef",run}};
        Add("claims",rev,"ClaimRevision",value);
        if(old!=null)Change("claim_superseded",D.Text(old,"claimRevisionId"),D.Obj("replacement",rev));
        return value;
    }
}
}
