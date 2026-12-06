using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    internal const string CandidatePolicy="nrts-candidate/1";
    internal const string CandidateIdentities="candidate-identities-v2",CandidateRevisions="candidate-revisions-v2",
        CandidateValidations="candidate-validations-v2",ChangePlans="change-plans-v1",ChangeBlobs="change-blobs-v1",
        ArchiveSnapshots="archive-snapshots-v1";
    internal string CandidateIdempotencyKey {get;set;}
    const string CandidateCore="nrts.candidate_core";
    static readonly Dictionary<string,string> CandidateRecordKinds=new Dictionary<string,string>(StringComparer.Ordinal){
        {"candidate_v2","CandidateV2"},{"candidate_revision_v2","CandidateRevisionV2"},
        {"candidate_validation_v2","CandidateValidationV2"},{"change_plan_v1","ChangePlanV1"},
        {"change_blob_v1","ChangeBlobV1"},{"archive_snapshot_v1","ArchiveSnapshotV1"},
        {"claim_revision","ClaimRevision"},{"claim_assessment","ClaimAssessment"},{"evidence","Evidence"},
        {"evidence_verification","EvidenceVerification"},{"issue","Issue"},{"hypothesis_evaluation","HypothesisEvaluation"},
        {"decision_request_v2","DecisionRequestV2"},{"decision_v2","DecisionV2"},{"decision_revocation_v2","DecisionRevocationV2"}
    };
    static Map CandidateReference(string kind,string id,Map data){return D.Obj("kind",kind,"id",id,"fingerprint",D.Hash(data));}
    Map CandidateResolve(Map reference,string kind){
        D.Require(D.Text(reference,"kind")==kind&&CandidateRecordKinds.ContainsKey(kind),"reference.type_mismatch","Unexpected candidate reference kind.");
        Map data=Get(D.Text(reference,"id"),CandidateRecordKinds[kind]);
        D.Require(D.Text(data,"projectId")==project.RootId&&D.Hash(data)==D.Text(reference,"fingerprint"),
            "reference.fingerprint_mismatch","Candidate reference is outside this project or its content fingerprint differs.");
        return data;
    }
    Map ScopedCandidateRecord(string id,string type,string scope){
        Map data=Get(id,type);
        D.Require(D.Text(data,"scope")==scope&&D.Text(data,"projectId")==project.RootId,"reference.cross_project","Candidate record is outside the requested scope.");
        return data;
    }
    Map[] CandidateHistory(string id){
        var list=store.Of(CandidateRevisions).Select(Data).Where(d=>D.Text(d,"candidateId")==id).ToArray();
        var headChanges=KnowledgeDependencies.Events(store,id,"candidate_v2_head").ToArray();
        D.Require(list.Length>0&&list.Length==headChanges.Length,"store.corrupt","Candidate head history is missing.");
        for(int i=0;i<list.Length;i++)
            D.Require(D.Int(list[i],"revisionNumber")==i+1&&D.Text(list[i],"revisionId")==D.Text(headChanges[i],"revisionId")&&
                (i==0?D.Get(list[i],"previousRevisionId")==null:D.Text(list[i],"previousRevisionId")==D.Text(list[i-1],"revisionId")),
                "store.corrupt","Candidate revision history is inconsistent.");
        return list;
    }
    Map CandidateV2Head(string id){return CandidateHistory(id).Last();}
    string CandidateStatus(Map head){
        if(CandidateWasCommitted(D.Text(head,"revisionId")))return "committed";
        if(D.Text(head,"baseProjectRevisionFingerprint")!=projectRevision)return "stale";
        var validation=CandidateValidationHistory(D.Text(head,"candidateId")).LastOrDefault();
        if(validation==null||D.Text(D.MapAt(validation,"candidateRevisionRef"),"id")!=D.Text(head,"revisionId"))return "draft";
        if(D.Text(validation,"verdict")!="valid")return "blocked";
        try{
            RequireCurrentPlan(validation,CandidateResolve(D.MapAt(validation,"planRef"),"change_plan_v1"));
            return "validated";
        }catch(KnowledgeError error){if(error.Code=="store.corrupt")throw;return "stale";}
        catch(IOException){return "stale";}
    }
    static Map CandidateViewV2(Map candidate,Map head,string state){return D.Obj("candidate",candidate,"head",head,"status",state);}
    Map CandidateGetV2(string id,string scope){
        var candidate=ScopedCandidateRecord(id,"CandidateV2",scope);
        var head=CandidateV2Head(id);
        return CandidateViewV2(candidate,head,CandidateStatus(head));
    }
    IEnumerable<Map> CandidateValidationHistory(string id){
        var revisionIds=new HashSet<string>(CandidateHistory(id).Select(r=>D.Text(r,"revisionId")),StringComparer.Ordinal);
        return store.Of(CandidateValidations).Select(Data).Where(v=>revisionIds.Contains(D.Text(D.MapAt(v,"candidateRevisionRef"),"id")));
    }
    Map DispatchCandidateV2(string command,Map args){
        string scope=D.Text(args,"scope"),id=D.Text(args,"id");
        Scope(scope);
        switch(command){
            case "candidate.v2.get":return CandidateGetV2(id,scope);
            case "candidate.v2.list":
                return Page(store.Of(CandidateIdentities).Select(Data).Where(d=>D.Text(d,"scope")==scope)
                    .Select(d=>CandidateGetV2(D.Text(d,"candidateId"),scope)),args,32);
            case "candidate.v2.revisions":
                ScopedCandidateRecord(id,"CandidateV2",scope);
                return D.Obj("items",CandidateHistory(id));
            case "candidate.v2.diff":
                var view=CandidateGetV2(id,scope);var head=D.MapAt(view,"head");
                return D.Obj("head",head,"operations",D.Get(head,"operationSet"));
            case "candidate.v2.validations":
                ScopedCandidateRecord(id,"CandidateV2",scope);
                return D.Obj("items",CandidateValidationHistory(id).ToArray());
            case "change_plan.get":return ScopedCandidateRecord(id,"ChangePlanV1",scope);
            case "candidate.v2.propose":return UpdateCandidateV2(args,null);
            case "candidate.v2.revise":return UpdateCandidateV2(args,ScopedCandidateRecord(D.Text(args,"candidateId"),"CandidateV2",scope));
            case "candidate.v2.validate":return ValidateCandidateV2(id,scope);
            default:throw new KnowledgeError("knowledge.operation_unknown","Unknown candidate operation.");
        }
    }
    Map UpdateCandidateV2(Map args,Map candidate){
        D.Require(!String.IsNullOrEmpty(CandidateIdempotencyKey),"candidate.unauthorized","Trusted candidate maintenance is required.");
        string scope=D.Text(args,"scope"),now=D.Utc();
        string id=candidate==null?D.Id("CandidateV2/1",project.RootId,scope,CandidateIdempotencyKey):D.Text(candidate,"candidateId");
        var old=candidate==null?null:CandidateV2Head(id);
        if(old!=null)D.Require(D.Text(old,"revisionId")==D.Text(args,"expectedHeadRevisionId"),"revision.conflict","Candidate head changed.");
        var operations=D.Maps(args,"operationSet").OrderBy(a=>D.Text(a,"operationKey"),StringComparer.Ordinal).ToArray();
        var bindings=D.Maps(args,"basisBindings").OrderBy(a=>D.Text(a,"operationKey"),StringComparer.Ordinal).Select(a=>{
            var value=new Map(a);
            value["evidenceRefs"]=Set(D.Maps(a,"evidenceRefs"));value["verificationRefs"]=Set(D.Maps(a,"verificationRefs"));
            return value;
        }).ToArray();
        var keys=operations.Select(op=>D.Text(op,"operationKey")).ToArray();
        D.Require(keys.Distinct(StringComparer.Ordinal).Count()==keys.Length&&keys.SequenceEqual(bindings.Select(a=>D.Text(a,"operationKey"))),
            "candidate.basis_mismatch","Each operation needs one exact basis binding and a unique key.");
        var owners=operations.SelectMany(op=>new[]{D.Text(D.MapAt(op,"from"),"objectId"),D.Text(D.MapAt(op,"to"),"objectId")})
            .Distinct(StringComparer.Ordinal).OrderBy(x=>x,StringComparer.Ordinal).ToArray();
        D.Require(owners.All(owner=>project.KnowledgeProjectRef(scope,"@id:"+owner)),
            "reference.cross_project","An operation endpoint is outside the candidate scope.");
        var content=D.Obj("scope",scope,"baseProjectRevisionFingerprint",projectRevision,"operationSet",operations,"basisBindings",bindings,
            "affectedObjectRefs",owners,"issueRefs",Set(D.Maps(args,"issueRefs")),
            "hypothesisEvaluationRefs",Set(D.Maps(args,"hypothesisEvaluationRefs")),"policyVersion",CandidatePolicy,
            "changeReason",D.Text(args,"changeReason"));
        foreach(var entry in bindings){
            CandidateResolve(D.MapAt(entry,"claimRevisionRef"),"claim_revision");
            CandidateResolve(D.MapAt(entry,"assessmentRef"),"claim_assessment");
            foreach(var evidence in D.Maps(entry,"evidenceRefs"))CandidateResolve(evidence,"evidence");
            foreach(var verification in D.Maps(entry,"verificationRefs"))CandidateResolve(verification,"evidence_verification");
        }
        foreach(var issue in D.Maps(content,"issueRefs"))
            D.Require(IssueProjectScope(CandidateResolve(issue,"issue"))==scope,"reference.cross_project","Issue ref is outside the candidate scope.");
        foreach(var hypothesis in D.Maps(content,"hypothesisEvaluationRefs"))CandidateResolve(hypothesis,"hypothesis_evaluation");
        FreezeCandidateArchive(args,content,scope);
        string fingerprint=D.Id("CandidateRevisionContent/1",content);
        if(old!=null&&D.Text(old,"contentFingerprint")==fingerprint){
            NoMutation=true;return CandidateViewV2(candidate,old,CandidateStatus(old));
        }
        if(candidate==null){
            candidate=D.Obj("schemaVersion",1,"candidateId",id,"projectId",project.RootId,"scope",scope,"purpose",D.Text(args,"purpose"),
                "createdBy",CandidateCore,"createdAt",now);
            Add(CandidateIdentities,id,"CandidateV2",candidate);
        }
        long revisionNumber=old==null?1:D.Int(old,"revisionNumber")+1;
        D.Require(revisionNumber<=128,"knowledge.budget","Candidate history reached its revision budget.");
        object previous=D.Get(old,"revisionId");
        string revisionId=D.Id("CandidateRevisionV2/1",project.RootId,id,revisionNumber,previous,fingerprint);
        var revision=new Map(content){{"schemaVersion",1},{"revisionId",revisionId},{"candidateId",id},{"projectId",project.RootId},
            {"revisionNumber",revisionNumber},{"previousRevisionId",previous},{"contentFingerprint",fingerprint},{"createdBy",CandidateCore},{"createdAt",now}};
        Add(CandidateRevisions,revisionId,"CandidateRevisionV2",revision);
        Change("candidate_v2_head",id,D.Obj("revisionId",revisionId,"previousRevisionId",previous));
        return CandidateViewV2(candidate,revision,"draft");
    }
    Map CandidateBlob(string group,string kind,string type,string scope,byte[] bytes){
        D.Require(bytes.Length<=1024*1024,"knowledge.budget","Candidate snapshot or plan blob exceeds its size limit.");
        string sha=NativeFactJson.Hash(bytes),id=D.Id(type,project.RootId,scope,sha);
        var data=D.Obj("schemaVersion",1,"projectId",project.RootId,"scope",scope,"blobId",id,
            "sha256",sha,"byteLength",bytes.Length,"base64",Convert.ToBase64String(bytes));
        if(store.Find(id)==null&&!Records.Any(row=>D.Text(row,"id")==id))Add(group,id,type,data);
        return CandidateReference(kind,id,data);
    }
    static byte[] SmallCandidateFile(string path){
        using(var stream=new FileStream(Project.DiskPath(path),FileMode.Open,FileAccess.Read,FileShare.Read)){
            D.Require(stream.Length<=1024*1024,"knowledge.budget","Candidate file exceeds its size limit.");
            using(var buffer=new MemoryStream()){stream.CopyTo(buffer);return buffer.ToArray();}
        }
    }
    void FreezeCandidateArchive(Map args,Map content,string scope){
        string path=D.Text(args,"legacyArchive");
        D.Require((path.Length>0)==args.ContainsKey("selectedRowKeys"),"candidate.archive","An archive import requires selected rows.");
        if(path.Length==0)return;
        D.Require(Path.IsPathRooted(path),"candidate.archive","An absolute archive path is required.");
        path=Path.GetFullPath(path);
        D.Require(!path.StartsWith(project.Root.TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase),
            "candidate.archive","Candidate archives must be outside the project tree.");
        for(string dir=path;!String.IsNullOrEmpty(dir);dir=Path.GetDirectoryName(dir))
            D.Require((File.GetAttributes(dir)&FileAttributes.ReparsePoint)==0,"candidate.archive","Candidate archives cannot traverse a reparse point.");
        string catalogPath=Path.Combine(Path.GetDirectoryName(path),"来源清单.json");
        D.Require((File.GetAttributes(catalogPath)&FileAttributes.ReparsePoint)==0,"candidate.archive","The source catalog is a reparse point.");
        var archive=SmallCandidateFile(path);var catalog=SmallCandidateFile(catalogPath);
        var plan=Project.Decode<RefinementPlan>(DecodeText(archive));
        var identity=Project.Decode<RefinementArchive.Catalog>(DecodeText(catalog));
        D.Require(plan!=null&&identity!=null&&plan.scope==scope&&identity.scope==scope&&identity.projectId==project.RootId&&
            plan.agentBaseRevision==projectRevision,"candidate.archive","Archive or source catalog is outside the candidate's scope or base.");
        var index=plan.Index();
        var keys=new HashSet<string>(D.Strings(args,"selectedRowKeys"),StringComparer.Ordinal);
        D.Require(keys.All(index.ContainsKey)&&keys.All(k=>index[k].Dependencies().All(dep=>!index.ContainsKey(dep)||keys.Contains(dep))),
            "candidate.archive","Archive selection is incomplete or refers to absent rows.");
        var edges=index.Values.Where(row=>keys.Contains(row.key)&&row.kind=="edge").ToArray();
        var operations=D.Maps(content,"operationSet").ToArray();
        D.Require(edges.Length==operations.Length&&keys.SetEquals(edges.SelectMany(edge=>edge.Dependencies()).Concat(edges.Select(edge=>edge.key))),
            "candidate.archive","A same-net import must contain only the matching edges and their existing port dependencies.");
        var unused=new HashSet<string>(edges.Select(edge=>edge.key),StringComparer.Ordinal);
        foreach(var operation in operations){
            var matching=edges.Where(edge=>unused.Contains(edge.key)&&edge.relationType=="同网连接"&&edge.direction=="无向"&&
                edge.pathKind=="直接"&&edge.dimension==Project.Electric&&
                (ArchiveMatches(index[edge.source],D.MapAt(operation,"from"),scope)&&ArchiveMatches(index[edge.target],D.MapAt(operation,"to"),scope)||
                 ArchiveMatches(index[edge.target],D.MapAt(operation,"from"),scope)&&ArchiveMatches(index[edge.source],D.MapAt(operation,"to"),scope))).ToArray();
            D.Require(matching.Length==1,"candidate.archive","Archive edges do not resolve to the exact declared existing ports.");
            unused.Remove(matching[0].key);
        }
        content.Add("archiveSnapshotRef",CandidateBlob(ArchiveSnapshots,"archive_snapshot_v1","ArchiveSnapshotV1",scope,archive));
        content.Add("sourceManifestSnapshotRef",CandidateBlob(ArchiveSnapshots,"archive_snapshot_v1","ArchiveSnapshotV1",scope,catalog));
        content.Add("selectedRowKeys",keys.OrderBy(k=>k,StringComparer.Ordinal).ToArray());
    }
    bool ArchiveMatches(RefinementRow port,Map terminal,string scope){
        string objectId=D.Text(terminal,"objectId"),portId=D.Text(terminal,"portId");
        if(port.kind!="port"||(port.owner=="@module"?objectId!=scope:port.owner!="@id:"+objectId))return false;
        var matches=project.Items[objectId].Part.ports.Where(p=>p.name==port.name&&p.dimension==Project.Electric).ToArray();
        return matches.Length==1&&matches[0].id==portId;
    }
    internal static string DecodeText(byte[] data){
        using(var stream=new MemoryStream(data))
        using(var reader=new StreamReader(stream,System.Text.Encoding.UTF8,true))return reader.ReadToEnd();
    }
}
}
