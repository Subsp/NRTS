using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    static readonly Dictionary<string,string[]> IssueTransitions=new Dictionary<string,string[]>{
        {"open",new[]{"triaged","superseded"}},
        {"triaged",new[]{"investigating","waiting_evidence","waiting_human","unresolved","superseded"}},
        {"investigating",new[]{"waiting_evidence","waiting_human","ready_to_validate","unresolved","superseded"}},
        {"waiting_evidence",new[]{"investigating","ready_to_validate","unresolved","superseded"}},
        {"waiting_human",new[]{"investigating","ready_to_validate","unresolved","superseded"}},
        {"ready_to_validate",new[]{"resolved","investigating","waiting_evidence","waiting_human","unresolved","superseded"}},
        {"unresolved",new[]{"triaged","superseded"}},{"resolved",new[]{"superseded"}},{"superseded",new string[0]}
    };
    static readonly Dictionary<string,string[]> HypothesisTransitions=new Dictionary<string,string[]>{
        {"proposed",new[]{"investigating","withdrawn"}},
        {"investigating",new[]{"investigating","supported","refuted","inconclusive","withdrawn"}},
        {"supported",new[]{"investigating","withdrawn"}},{"refuted",new[]{"investigating","withdrawn"}},
        {"inconclusive",new[]{"investigating","withdrawn"}},{"withdrawn",new string[0]}
    };
    Map IssueView(string id){
        var issue=Get(id,"Issue");
        if(IsDurableIssue(issue))return DurableIssueView(issue);
        var history=D.Maps(issue,"stateHistory").Concat(KnowledgeDependencies.Events(store,id,"issue_transition")).ToArray();
        var last=history.Last();string state=D.Text(last,"to");
        issue["stateHistory"]=history;issue["status"]=state;issue["attemptCount"]=history.Count(e=>D.Text(e,"to")=="investigating");
        issue["allowedActions"]=IssueTransitions[state];issue["resolutionRef"]=D.Get(last,"resolutionRef");
        return issue;
    }
    Map OpenIssue(Map args){
        string scope=D.Text(args,"scope");Scope(scope);
        foreach(string claimId in D.Strings(args,"affectedClaims"))
            D.Require(D.Text(Get(claimId,"Claim"),"scope")==scope,"knowledge.scope","Affected claim belongs to another scope.");
        foreach(string reference in D.Strings(args,"subjectRefs")){
            var row=store.Find(reference);
            D.Require(project.KnowledgeProjectRef(scope,reference)||row!=null&&
                (D.Text(Data(row),"scope")==scope||D.Text(row,"type")=="Evidence"&&
                 project.KnowledgeDocumentInScope(scope,D.Text(Data(row),"documentId"))),"knowledge.identity","Issue subject is outside its scope.");
        }
        var identity=new Map(args);identity.Remove("severity");identity.Remove("affectedClaims");
        identity["subjectRefs"]=D.Strings(args,"subjectRefs").OrderBy(x=>x,StringComparer.Ordinal).ToArray();
        string id=D.Hash(new object[]{"Issue",project.RootId,identity});
        if(store.Find(id)!=null)return IssueView(id);
        string now=D.Utc();
        var values=new Map(args){{"issueId",id},{"status","open"},{"allowedActions",IssueTransitions["open"]},
            {"attemptCount",0},{"resolutionRef",null},{"stateHistory",new[]{D.Obj("to","open","createdAt",now,"actor",run)}},{"createdAt",now}};
        Add("issues",id,"Issue",values);return values;
    }
    Map TransitionIssue(Map args){
        string id=D.Text(args,"issueId"),from=D.Text(args,"from"),to=D.Text(args,"to"),resolution=D.Text(args,"resolutionRef");
        var issue=IssueView(id);
        D.Require(!IsDurableIssue(issue),"issue.sequence_required","Durable issues require the Core compare-and-swap command.","issueId");
        D.Require(D.Text(issue,"status")==from&&IssueTransitions[from].Contains(to),"knowledge.issue_transition","Illegal issue state transition.");
        D.Require((to=="resolved"||to=="superseded")==args.ContainsKey("resolutionRef"),"knowledge.issue_transition","A resolution is required only for a terminal resolution or supersession.");
        D.Require(to!="resolved"&&to!="superseded"||IssueIdempotencyKey!=null,
            "issue.unauthorized","Terminal legacy transitions require Core authority.","to");
        if(to=="superseded"){
            var successor=Get(resolution,"Issue");
            D.Require(resolution!=id&&D.Text(successor,"scope")==D.Text(issue,"scope"),"knowledge.scope","Issue successor is outside its scope.");
        }
        if(to=="resolved"){
            var assessment=Get(resolution,"ClaimAssessment");
            var r=Get(D.Text(assessment,"claimRevisionId"),"ClaimRevision");
            D.Require(D.Text(assessment,"verdict")=="supported"&&AssessmentCurrent(assessment,new HashSet<string>(StringComparer.Ordinal))
                &&D.Strings(issue,"affectedClaims").Contains(D.Text(r,"claimId"))
                &&new KnowledgeDependencies(store).Status(D.Text(assessment,"claimRevisionId"),projectRevision)=="current",
                "knowledge.issue_transition","Issue resolution requires a current decisive assessment of an affected claim.");
            RequireCurrentEvidence(TransitiveEvidence(D.Text(assessment,"claimRevisionId"),new KnowledgeDependencies(store)),false);
        }
        var change=D.Obj("from",from,"to",to,"reason",D.Text(args,"reason"),"resolutionRef",D.Get(args,"resolutionRef"),"actor",run);
        Change("issue_transition",id,change);
        issue["status"]=to;issue["allowedActions"]=IssueTransitions[to];issue["resolutionRef"]=D.Get(args,"resolutionRef");
        if(to=="investigating")issue["attemptCount"]=D.Int(issue,"attemptCount")+1;
        issue["stateHistory"]=D.Maps(issue,"stateHistory").Concat(new[]{Changes.Last()}).ToArray();
        return issue;
    }
    Map HypothesisView(string id){
        var result=Get(id,"Hypothesis");
        var history=D.Maps(result,"revisionHistory").Concat(KnowledgeDependencies.Events(store,id,"hypothesis_update")).ToArray();
        var last=history.Last();result["revisionHistory"]=history;result["status"]=D.Text(last,"to");
        result["supportingEvidence"]=D.Strings(last,"supportingEvidence");result["contradictingEvidence"]=D.Strings(last,"contradictingEvidence");
        result["dependencyStatus"]=new KnowledgeDependencies(store).Status(id,projectRevision);
        return result;
    }
    Map ProposeHypothesis(Map args){
        string issue=D.Text(args,"issueId");var parent=IssueView(issue);
        D.Require(!IsDurableIssue(parent),"issue.hypothesis_contract","Durable issues require the versioned hypothesis workflow.","issueId");
        string scope=D.Text(parent,"scope");
        D.Require(D.Text(parent,"status")!="superseded","knowledge.precondition","Issue has been superseded.");
        foreach(var id in D.Strings(args,"proposedClaims"))D.Require(D.Text(Get(id,"Claim"),"scope")==scope,"knowledge.scope","Proposed claim belongs to another scope.");
        var supports=D.Strings(args,"supportingEvidence");var contradicts=D.Strings(args,"contradictingEvidence");
        CheckEvidenceScope(supports.Concat(contradicts),scope);
        string idRef=D.Hash(new object[]{"Hypothesis",issue,D.Text(args,"statement")});
        D.Require(store.Find(idRef)==null,"knowledge.immutable","Hypothesis already exists. Append a hypothesis revision.");
        string now=D.Utc();
        var first=D.Obj("to","proposed","actor",run,"createdAt",now,"supportingEvidence",supports,"contradictingEvidence",contradicts);
        var h=new Map(args){{"hypothesisId",idRef},{"status","proposed"},{"revisionHistory",new[]{first}},{"createdAt",now}};
        Add("hypotheses",idRef,"Hypothesis",h);
        return h;
    }
    Map UpdateHypothesis(Map args){
        string id=D.Text(args,"hypothesisId"),from=D.Text(args,"from"),to=D.Text(args,"to");
        D.Require(!IsDurableHypothesis(Get(id,"Hypothesis")),"hypothesis.lifecycle_contract",
            "Durable hypotheses do not use the legacy state update command.","hypothesisId");
        var h=HypothesisView(id);var parent=IssueView(D.Text(h,"issueId"));
        D.Require(D.Text(h,"status")==from&&HypothesisTransitions[from].Contains(to),"knowledge.hypothesis_transition","Illegal hypothesis state transition.");
        var supports=D.Strings(args,"supportingEvidence");var contradicts=D.Strings(args,"contradictingEvidence");
        CheckEvidenceScope(supports.Concat(contradicts),D.Text(parent,"scope"));
        D.Require(to!="supported"&&to!="refuted","hypothesis.evaluation_unauthorized",
            "The legacy workspace cannot author a decisive hypothesis evaluation.","to");
        var change=new Map(args){{"actor",run}};change.Remove("hypothesisId");
        Change("hypothesis_update",id,change);
        h["supportingEvidence"]=supports;h["contradictingEvidence"]=contradicts;h["status"]=to;
        h["revisionHistory"]=D.Maps(h,"revisionHistory").Concat(new[]{Changes.Last()}).ToArray();
        var graph=new KnowledgeDependencies(store);
        h["dependencyStatus"]=supports.Concat(contradicts).Any(e=>graph.Status(e,projectRevision)!="current")?
            "needs_revalidation":"current";
        return h;
    }
    Map CandidateView(string id){
        var c=Get(id,"Candidate");
        var reports=KnowledgeDependencies.Events(store,id,"candidate_validation").ToArray();
        c["validationReports"]=reports;
        c["status"]=new KnowledgeDependencies(store).Status(id,projectRevision)!="current"?"stale":
            reports.Length==0?"draft":D.Flag(reports.Last(),"valid")?"validated":"blocked";
        return c;
    }
    RefinementPlan CandidatePlan(Map values){
        string archive=D.Text(values,"archive");
        D.Require(Path.IsPathRooted(archive),"knowledge.candidate_archive","Expected a frozen absolute archive reference.");
        string resolved=Path.GetFullPath(archive),prefix=project.Root.TrimEnd(Path.DirectorySeparatorChar,Path.AltDirectorySeparatorChar)+Path.DirectorySeparatorChar;
        D.Require(!resolved.StartsWith(prefix,StringComparison.OrdinalIgnoreCase)&&File.Exists(resolved),"knowledge.candidate_archive","Archive must be outside the project tree.");
        for(string entry=resolved;!String.IsNullOrEmpty(entry);entry=Path.GetDirectoryName(entry))
            D.Require((File.GetAttributes(entry)&FileAttributes.ReparsePoint)==0,"knowledge.candidate_archive","Archive may not traverse a link.");
        var plan=RefinementArchive.Read(resolved);
        D.Require(plan.archiveSha256==D.Text(values,"archiveSha256")&&plan.scope==D.Text(values,"scope")&&plan.agentBaseRevision==projectRevision,
            "knowledge.candidate_archive","Frozen archive identity, scope, or project baseline changed.");
        string catalogPath=Path.Combine(Path.GetDirectoryName(resolved),"来源清单.json");
        var file=new FileInfo(catalogPath);
        D.Require(file.Exists&&file.Length<=16*1024*1024&&(file.Attributes&FileAttributes.ReparsePoint)==0,
            "knowledge.candidate_archive","Frozen archive source catalog is missing or invalid.");
        var catalog=Project.Decode<RefinementArchive.Catalog>(File.ReadAllText(catalogPath));
        D.Require(catalog!=null&&catalog.projectId==project.RootId&&catalog.scope==plan.scope,
            "knowledge.candidate_archive","Archive source catalog belongs to another engineering scope.");
        return plan;
    }
    Map ProposeCandidate(Map args){
        string scope=D.Text(args,"scope");Scope(scope);
        var plan=CandidatePlan(args);
        var index=plan.Index();
        string[] keys=D.Maps(args,"operations").Select(op=>D.Text(op,"key")).ToArray();
        D.Require(keys.Distinct().Count()==keys.Length&&keys.All(index.ContainsKey),"knowledge.candidate_operation","Candidate operation does not address a unique archived row.");
        foreach(var rev in D.Strings(args,"claimRevisionRefs")){
            var claim=Get(D.Text(Get(rev,"ClaimRevision"),"claimId"),"Claim");
            D.Require(ClaimScope(claim)==scope,"knowledge.scope","Candidate claim belongs to another project scope.");
        }
        CheckEvidenceScope(D.Strings(args,"evidenceRefs"),scope);
        string id=D.Hash(new object[]{"Candidate",project.RootId,projectRevision,args});
        if(store.Find(id)!=null)return CandidateView(id);
        var c=new Map(args){{"candidateId",id},{"revision",1},{"baseProjectRevision",projectRevision},
            {"knowledgeRevision",store.Sequence},{"validationReports",new object[0]},{"status","draft"},{"createdAt",D.Utc()}};
        Add("candidates",id,"Candidate",c);return c;
    }
    Map CandidateDiff(string id){
        var c=CandidateView(id);
        return D.Obj("candidateId",id,"revision",D.Int(c,"revision"),"archiveSha256",D.Text(c,"archiveSha256"),
            "status",D.Text(c,"status"),"operations",D.Get(c,"operations"),"applied",false);
    }
    bool SupportedRevision(string id){
        var rev=Get(id,"ClaimRevision");
        var claim=Get(D.Text(rev,"claimId"),"Claim");
        var graph=new KnowledgeDependencies(store);
        if(!V2(claim)||D.Text(ClaimHead(D.Text(rev,"claimId")),"claimRevisionId")!=id||
            graph.Status(id,projectRevision)!="current")return false;
        if(AssessmentState(id)!="supported")return false;
        RequireCurrentEvidence(TransitiveEvidence(id,graph),false);
        return true;
    }
    Map ValidateCandidate(string id){
        var candidate=CandidateView(id);
        D.Require(D.Text(candidate,"status")!="stale","knowledge.version_conflict","Candidate dependencies or project baseline are stale.");
        var refs=D.Strings(candidate,"claimRevisionRefs");
        var errors=new List<Map>();
        Map native=null;
        try{
            bool supported=refs.Length>0&&refs.All(SupportedRevision);
            if(!supported)errors.Add(D.Obj("code","knowledge.claim_unsupported","message","Candidate requires supported, current claim revisions."));
            RequireCurrentEvidence(D.Strings(candidate,"evidenceRefs"),false);
            CandidatePlan(candidate);
            var cmd=new AgentCommandRequest{operation="validate",archive=D.Text(candidate,"archive"),
                scope=D.Text(candidate,"scope"),baseRevision=projectRevision,expectedArchiveSha256=D.Text(candidate,"archiveSha256"),
                keys=D.Maps(candidate,"operations").Select(a=>D.Text(a,"key")).ToArray()};
            native=(Map)NativeFactJson.Read(Project.Json(Project.AgentQuery(project.Root,cmd)));
            if(!D.Flag(native,"valid"))errors.Add(D.Obj("code","knowledge.kernel_rejected","message","Existing project validity check rejected the candidate."));
        }catch(KnowledgeError ex){errors.Add(D.Obj("code",ex.Code,"message",ex.Message));}
        catch(Exception ex){errors.Add(D.Obj("code","knowledge.kernel_rejected","message",ex.GetBaseException().Message));}
        bool valid=errors.Count==0;
        Change("candidate_validation",id,D.Obj("valid",valid,"projectRevision",projectRevision,
            "knowledgeRevision",store.Sequence,"errors",errors.ToArray(),"native",native,"actor",run));
        candidate["status"]=valid?"validated":"blocked";
        candidate["validationReports"]=D.Maps(candidate,"validationReports").Concat(new[]{Changes.Last()}).ToArray();
        return candidate;
    }
    Map RequestApproval(Map args){
        string target=D.Text(args,"targetRef");
        var c=CandidateView(target);
        D.Require(D.Text(c,"status")=="validated","knowledge.precondition","Candidate has no current successful validation.");
        D.Require(D.Strings(c,"claimRevisionRefs").All(SupportedRevision),"knowledge.claim_unsupported","Candidate claim assessment changed.");
        D.Require(!D.Strings(c,"claimRevisionRefs").Any(refId=>V2(Get(refId,"ClaimRevision"))),"knowledge.precondition",
            "B2 assessments have no approval binding to an archived candidate operation.","targetRef");
        RequireCurrentEvidence(D.Strings(c,"evidenceRefs"),false);
        CandidatePlan(c);
        string id=D.Hash(new object[]{"Decision",target,projectRevision,run,D.Text(args,"reason")});
        if(store.Find(id)!=null)return Get(id,"Decision");
        var values=new Map(args){{"decisionId",id},{"action","request_approval"},{"actor",run},{"scope",D.Text(c,"scope")},
            {"policyVersion",project.Registry.policyVersion},{"createdAt",D.Utc()}};
        Add("decisions",id,"Decision",values);return values;
    }
}
}
