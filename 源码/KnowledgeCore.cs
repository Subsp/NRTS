using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    readonly Project project;
    readonly KnowledgeStore store;
    readonly KnowledgeSource source;
    readonly string projectRevision,run;
    internal readonly List<Map> Records=new List<Map>(),Changes=new List<Map>();

    internal KnowledgeCore(Project project,KnowledgeStore store,string projectRevision,Map audit){
        this.project=project;this.store=store;this.projectRevision=projectRevision;
        source=new KnowledgeSource(project);run=D.Text(audit,"runId");
    }
    internal Map Dispatch(string command,Map args){
        string id=D.Text(args,"id");
        switch(command){
            case "project.snapshot":
                var snapshot=project.KnowledgeSnapshot(D.Text(args,"scope"));
                snapshot["knowledge"]=store.Manifest(projectRevision);
                snapshot["toolContractHash"]=KnowledgeContract.Fingerprint;
                return snapshot;
            case "facts.query":return NativeFactsQuery(args);
            case "store.initialize":
                D.Require(store.Sequence==0,"knowledge.precondition","Knowledge store already has committed records.");
                return D.Obj("initialized",true);
            case "store.rebuild_indexes":return D.Obj("rebuilt",true,"knowledgeSequence",store.Sequence);
            case "evidence.get":return EvidenceView(Get(id,"Evidence"),args);
            case "evidence.search":
                string artifact=D.Text(args,"artifactId"),kind=D.Text(args,"sourceKind"),scope=D.Text(args,"scope"),query=D.Text(args,"query");
                var evidence=store.Of("evidence").Select(Data).Where(e=>(artifact.Length==0||artifact==EvidenceDocument(e))
                    &&(kind.Length==0||kind==D.Text(e,"sourceKind"))
                    &&(scope.Length==0||project.KnowledgeDocumentInScope(scope,EvidenceDocument(e)))
                    &&(query.Length==0||EvidenceDocument(e).IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0||D.Text(e,"sourceKind").IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0));
                var page=Page(evidence,args,32);
                page["items"]=D.Maps(page,"items").Select(e=>EvidenceView(e,D.Obj("limit",1,"targetSnapshotId",D.Get(args,"targetSnapshotId")))).ToArray();
                return page;
            case "evidence.read":return ReadSource(args);
            case "evidence.read.get":return Get(id,"EvidenceReadEvent");
            case "evidence.register":return RegisterEvidence(args);
            case "evidence.verify":return VerifyEvidence(id);
            case "evidence.capture":return Capture(args);
            case "evidence.refresh":return Refresh(id);
            case "claim.get":return ClaimView(id,args);
            case "claim.search":
                string claimScope=D.Text(args,"scope"),predicate=D.Text(args,"predicateId"),q=D.Text(args,"query");
                return Page(store.Of("claims").Where(r=>D.Text(r,"type")=="Claim").Select(Data)
                    .Where(c=>(claimScope.Length==0||ClaimScope(c)==claimScope)&&(predicate.Length==0||
                    D.Text(D.MapAt(D.MapAt(c,"statement"),"predicate"),"id")==predicate||D.Text(c,"predicate")==predicate)
                    &&(q.Length==0||D.Json(D.Get(c,"statement")).IndexOf(q,StringComparison.OrdinalIgnoreCase)>=0
                    ||D.Text(c,"displayText").IndexOf(q,StringComparison.OrdinalIgnoreCase)>=0)),args,32);
            case "claim.propose":return args.ContainsKey("statement")&&D.Get(args,"statement") is Map?ProposeV2(args):ProposeClaim(args);
            case "claim.revise":return args.ContainsKey("expectedHeadRevisionId")?ReviseV2(args):ReviseClaim(args);
            case "claim.assess":return args.ContainsKey("assessmentMethod")?ValidateV2(args,true):AssessClaim(args);
            case "claim.validate":return ValidateV2(args,false);
            case "claim.assessment.get":return AssessmentView(Get(id,"ClaimAssessment"));
            case "claim.assessment.list":
                Get(D.Text(args,"claimRevisionId"),"ClaimRevision");
                return Page(Assessments(D.Text(args,"claimRevisionId")).Select(AssessmentView),args,32);
            case "predicates.list":return D.Obj("registryVersion",2,"policyId",ClaimPolicy,"items",Predicates);
            case "review.assignment.get":return AssignmentView(id,D.Text(args,"scope"));
            case "review.opinion.get":return GetOpinion(id,D.Text(args,"scope"));
            case "review.opinion.list":return Page(Opinions(D.Text(args,"claimRevisionId"),D.Text(args,"scope")).Select(OpinionView),args,32);
            case "review.summary.get":return ReviewSummary(D.Text(args,"claimRevisionId"),D.Text(args,"scope"));
            case "issue.get":return IssueView(id);
            case "issue.list":return IssueList(args);
            case "issue.types.list":return D.Obj("version",DurableIssueVersion,"items",DurableIssueTypes);
            case "issue.open":return args.ContainsKey("issueType")?OpenDurableIssue(args):OpenIssue(args);
            case "issue.transition":return TransitionIssue(args);
            case "issue.request_transition":return ChangeDurableIssue(args,false);
            case "issue.reopen":return ChangeDurableIssue(args,true);
            case "issue.link_record":return LinkDurableIssue(args,false);
            case "issue.attach_hypothesis":return LinkDurableIssue(args,true);
            case "issue.legacy.get":return LegacyIssueProvenance(id,D.Text(args,"scope"));
            case "issue.legacy.import":return ImportLegacyIssue(args);
            case "hypothesis.types.list":return D.Obj("version",HypothesisRegistryVersion,"items",HypothesisKinds,"localPredicates",HypothesisOnlyPredicates);
            case "hypothesis.get":return ReadHypothesis(args);
            case "hypothesis.list":return ListHypotheses(args);
            case "hypothesis.propose":return args.ContainsKey("hypothesisKind")?ProposeDurableHypothesis(args):ProposeHypothesis(args);
            case "hypothesis.revise":return ReviseDurableHypothesis(args);
            case "hypothesis.revisions.list":return ReadHypothesisRevisions(args);
            case "hypothesis.revision.get":return ReadHypothesisRevision(args);
            case "hypothesis.evidence.list":return ReadHypothesisEvidenceLinks(args);
            case "hypothesis.requirements.list":return RequirementRegistry();
            case "hypothesis.obligations.validate":return ValidateHypothesisObligations(args);
            case "hypothesis.obligations.get":return ReadHypothesisObligations(args);
            case "hypothesis.activate":return TransitionHypothesis(args,"activated");
            case "hypothesis.withdraw":return TransitionHypothesis(args,"withdrawn");
            case "hypothesis.supersede":return TransitionHypothesis(args,"superseded");
            case "hypothesis.events.list":return ReadHypothesisEvents(args);
            case "hypothesis.evaluate":return EvaluateHypothesis(args);
            case "hypothesis.evaluation.get":
            case "hypothesis.evaluation.currentness":return ReadHypothesisEvaluation(args);
            case "hypothesis.evaluations.list":return ListHypothesisEvaluations(args);
            case "hypothesis.update":return UpdateHypothesis(args);
            case "dependency.direct":return QueryDependencies(args,"direct");
            case "dependency.trace":return args.ContainsKey("ref")?Dependencies(args,false):QueryDependencies(args,"trace");
            case "dependency.affected":return args.ContainsKey("ref")?Dependencies(args,true):QueryDependencies(args,"affected");
            case "dependency.closure":return QueryDependencies(args,"closure");
            case "dependency.validate":return QueryDependencies(args,"validate");
            case "dependency.rebuild":return RebuildDependencies(args);
            case "knowledge.maintenance.preview":return MaintainDependencies(args,false);
            case "knowledge.maintenance.refresh":return MaintainDependencies(args,true);
            case "candidate.get":return CandidateView(id);
            case "candidate.diff":return CandidateDiff(id);
            case "legacy.trace":
                var candidates=store.Of("candidates").Select(Data).Where(c=>D.Text(c,"archiveSha256")==D.Text(args,"archiveSha256"));
                string key=D.Text(args,"rowKey");
                return D.Obj("items",candidates.Where(c=>key.Length==0||D.Maps(c,"operations").Any(op=>D.Text(op,"key")==key))
                    .Select(c=>D.Obj("candidateId",D.Text(c,"candidateId"),"revision",D.Int(c,"revision"),
                        "claimRevisionRefs",D.Get(c,"claimRevisionRefs"),"evidenceRefs",D.Get(c,"evidenceRefs"))).ToArray());
            case "candidate.propose":return ProposeCandidate(args);
            case "candidate.validate":return ValidateCandidate(id);
            case "decision.request_approval":return RequestApproval(args);
            case "candidate.v2.get":case "candidate.v2.list":case "candidate.v2.revisions":
            case "candidate.v2.diff":case "candidate.v2.validations":case "change_plan.get":
            case "candidate.v2.propose":case "candidate.v2.revise":case "candidate.v2.validate":
                return DispatchCandidateV2(command,args);
            case "decision.request.create":case "decision.request.get":case "decision.request.list":
            case "decision.get":case "decision.list":case "change_plan.blob.get":
                return DispatchDecisionV2(command,args);
            case "project.commit.get":case "project.commit.list":return ProjectCommitView(command,args);
            default:throw new KnowledgeError("knowledge.operation_unknown","Unknown or unauthorized knowledge command.");
        }
    }
    static Map Data(Map record){return new Map(D.MapAt(record,"data"),StringComparer.Ordinal);}
    Map Get(string id,string type){
        var row=store.Find(id);
        D.Require(row!=null,"reference.not_found","Knowledge record was not found: "+type+".","id");
        D.Require(D.Text(row,"type")==type,"reference.type_mismatch","Reference points to a different knowledge record type.","id");
        return Data(row);
    }
    void Add(string group,string id,string type,Map data){
        var versioned=V2(data)&&(type=="Evidence"||type=="Claim"||type=="ClaimRevision"||type=="ClaimAssessment");
        string schema=type;
        if(type=="Issue"&&IsDurableIssue(data)||type=="Hypothesis"&&IsDurableHypothesis(data))schema=type+"V3";
        else if(type=="HypothesisRevision"&&D.Int(data,"schemaVersion")==CurrentHypothesisRevisionVersion)schema=type+"V5";
        else if(type=="HypothesisEvent"&&D.Text(data,"eventType")!="opened")schema="HypothesisTransitionEvent";
        else if(versioned)schema=type+"V2";
        KnowledgeContract.Record(schema,data);
        Records.Add(store.Record(group,id,type,data));
    }
    void Change(string kind,string id,Map extra){
        var result=new Map(extra,StringComparer.Ordinal);
        result.Add("kind",kind);result.Add("subjectRef",id);result.Add("createdAt",D.Utc());
        Changes.Add(result);
    }
    void Scope(string scope){D.Require(project.Items.ContainsKey(scope),"knowledge.scope","Project scope does not exist.");}
    static Map Search(IEnumerable<Map> records,Map args,params string[] searchable){
        string scope=D.Text(args,"scope"),q=D.Text(args,"query");
        var matches=records.Where(r=>(scope.Length==0||scope==D.Text(r,"scope"))
            &&(q.Length==0||searchable.Any(k=>D.Text(r,k).IndexOf(q,StringComparison.OrdinalIgnoreCase)>=0))).ToArray();
        return Page(matches,args,50);
    }
    static Map Page(IEnumerable<Map> records,Map args,int defaultLimit){
        int skip=(int)Math.Min(Int32.MaxValue,Math.Max(0,D.Int(args,"offset")));
        int limit=(int)(D.Int(args,"limit")<0?defaultLimit:D.Int(args,"limit"));
        var array=records.ToArray();
        return D.Obj("items",array.Skip(skip).Take(limit).ToArray(),"total",array.Length,"offset",skip,
            "nextOffset",(long)skip+limit<array.Length?(object)(skip+limit):null);
    }
    Map NativeFactsQuery(Map args){
        string doc=D.Text(args,"documentId"),id=D.Text(args,"factId"),scope=D.Text(args,"memberRef"),p=D.Text(args,"predicate");
        var package=source.Native(doc,D.Text(args,"sha256"));
        var facts=D.Maps(package,"facts").Where(r=>(id.Length==0||D.Text(r,"factId")==id)
            &&(scope.Length==0||D.Text(r,"nativeMemberRef")==scope)&&(p.Length==0||D.Text(r,"predicate")==p));
        D.Require(D.Text(args,"snapshotId").Length==0||D.Text(args,"snapshotId")==D.Text(package,"artifactSnapshotId"),
            "source.snapshot_mismatch","Requested snapshot is not the parsed fact package.","snapshotId");
        var page=Page(facts,args,32);
        page.Add("fingerprint",D.Text(package,"fingerprint"));page.Add("artifactSnapshotId",D.Text(package,"artifactSnapshotId"));
        var refs=new HashSet<string>(D.Maps(page,"items").SelectMany(r=>new[]{D.Text(r,"subjectRef"),D.Text(r,"objectRef"),D.Text(r,"nativeMemberRef")}));
        page.Add("entities",D.Maps(package,"entities").Where(r=>refs.Contains(D.Text(r,"id"))).ToArray());
        return page;
    }
    Map Capture(Map args){
        var proof=source.Capture(args);
        InvalidateOlderEvidence(D.Text(proof,"documentId"),D.Text(proof,"sha256"));
        string id=D.Text(proof,"evidenceId");
        var old=store.Find(id);
        if(old!=null)return Data(old);
        Add("evidence",id,"Evidence",proof);return proof;
    }
    Map Refresh(string id){
        var prior=Get(id,"Evidence");
        string document=EvidenceDocument(prior),old=EvidenceSha(prior);
        string observed=null;
        try{observed=source.Digest(document);}
        catch(KnowledgeError ex){if(ex.Code!="knowledge.source_unknown")throw;}
        bool changed=old!=observed;
        var impacted=InvalidateOlderEvidence(document,observed);
        return D.Obj("evidenceId",id,"documentId",document,"status",changed?"source_changed":"current","observedSnapshot",observed,
            "invalidatedEvidence",impacted.ToArray());
    }
    List<string> InvalidateOlderEvidence(string document,string observed){
        var impacted=new List<string>();
        foreach(var record in store.Of("evidence").Select(Data).Where(r=>EvidenceDocument(r)==document&&EvidenceSha(r)!=observed)){
            string evidence=D.Text(record,"evidenceId");
            if(!KnowledgeDependencies.Events(store,evidence,"source_changed").Any()){
                Change("source_changed",evidence,D.Obj("documentId",document,"priorSnapshot",EvidenceSha(record),"currentSnapshot",observed));
                impacted.Add(evidence);
            }
        }
        return impacted;
    }
    IEnumerable<string> TransitiveEvidence(string revision,KnowledgeDependencies graph){
        return graph.Walk(revision,false).Where(e=>D.Text(e,"kind")=="claim_depends_on_evidence")
            .Select(e=>D.Text(e,"sourceRef")).Distinct();
    }
    void CheckEvidenceScope(IEnumerable<string> refs,string scope){
        foreach(string id in refs){
            var e=Get(id,"Evidence");
            D.Require(project.KnowledgeDocumentInScope(scope,EvidenceDocument(e)),"reference.cross_project","Evidence belongs to another project scope.","evidenceId");
        }
    }
    void RequireCurrentEvidence(IEnumerable<string> ids,bool allowVisual){
        var graph=new KnowledgeDependencies(store);
        var hashes=new Dictionary<string,string>(StringComparer.Ordinal);
        foreach(string id in ids.Distinct()){
            var e=Get(id,"Evidence");string doc=EvidenceDocument(e);string sha;
            if(!hashes.TryGetValue(doc,out sha)){sha=source.Digest(doc);hashes.Add(doc,sha);}
            D.Require(graph.Status(id,projectRevision)=="current"&&sha==EvidenceSha(e),
                "knowledge.source_changed","Evidence no longer matches the current source.");
            D.Require(allowVisual||D.Text(e,"sourceKind")!="image_region","knowledge.visual_approval","Image evidence still requires human adjudication.");
        }
    }
    bool ClaimEndpoint(string reference,string scope,Map qualifiers){
        if(project.KnowledgeProjectRef(scope,reference))return true;
        if(!reference.StartsWith("native:",StringComparison.Ordinal)||!D.Digest(reference.Substring(7)))return false;
        string id=D.Text(qualifiers,"nativeEvidenceId");
        var proof=D.Digest(id)?Get(id,"Evidence"):null;
        if(proof==null||D.Text(proof,"sourceKind")!="native_fact")return false;
        string doc=D.Text(proof,"documentId");
        if(!project.KnowledgeDocumentInScope(scope,doc))return false;
        string fact=D.Text(D.MapAt(proof,"locator"),"factId");
        string raw=reference.Substring(7);
        return D.Maps(source.Native(doc,D.Text(proof,"sha256")),"facts").Any(f=>D.Text(f,"factId")==fact
            &&(D.Text(f,"subjectRef")==raw||D.Text(f,"objectRef")==raw||D.Text(f,"nativeMemberRef")==raw));
    }
    Map ProposeClaim(Map args){
        string scope=D.Text(args,"scope"),dimension=D.Text(args,"dimension"),predicate=D.Text(args,"predicate");
        Scope(scope);DimensionDefinition def;
        D.Require(D.Text(args,"predicateRegistryVersion")==project.PredicateRegistryVersion()&&
            project.Registry.dimensions.TryGetValue(dimension,out def)&&def.types.Contains(predicate,StringComparer.Ordinal),
            "knowledge.predicate_unregistered","Predicate or its registry version is not registered for this dimension.");
        var qualifiers=D.MapAt(args,"qualifiers");
        // Interpretative details stay qualifiers; all endpoint identities are typed refs.
        D.Require(ClaimEndpoint(D.Text(args,"subjectRef"),scope,qualifiers),"knowledge.identity","Claim subject identity is unverified.");
        D.Require(args.ContainsKey("objectRef")!=args.ContainsKey("literalValue"),"knowledge.claim_object","Claim needs exactly one object reference or literal value.");
        if(args.ContainsKey("objectRef"))D.Require(ClaimEndpoint(D.Text(args,"objectRef"),scope,qualifiers),
            "knowledge.identity","Claim object identity is unverified.");
        string prior=D.Text(args,"supersedesClaimId");
        if(prior.Length>0){
            var older=Get(prior,"Claim");
            D.Require(D.Text(older,"scope")==scope,"knowledge.scope","A superseding claim must refer to the same engineering scope.");
        }
        var semantics=new Map(args);semantics.Remove("supersedesClaimId");
        string id=D.Hash(new object[]{"Claim",project.RootId,semantics});
        D.Require(id!=prior,"knowledge.immutable","A new claim must change the claim content.");
        var existing=store.Find(id);
        D.Require(existing==null||prior.Length==0||D.Text(Data(existing),"supersedesClaimId")==prior,
            "knowledge.immutable","This claim already exists with a different history.");
        if(existing!=null)return Data(existing);
        var claim=new Map(args){{"claimId",id},{"createdAt",D.Utc()},{"createdBy",run}};
        Add("claims",id,"Claim",claim);
        if(prior.Length>0){
            var latest=ClaimHead(prior);
            Change("claim_superseded",prior,D.Obj("replacement",id));
            if(latest!=null)Change("claim_superseded",D.Text(latest,"claimRevisionId"),D.Obj("replacement",id));
        }
        return claim;
    }
    IEnumerable<Map> Revisions(string claim){
        return store.Of("claims").Where(r=>D.Text(r,"type")=="ClaimRevision"&&D.Text(D.MapAt(r,"data"),"claimId")==claim).Select(Data);
    }
    Map ClaimHead(string claim){return Revisions(claim).LastOrDefault();}
    Map ClaimView(string id,Map args){
        var claim=Get(id,"Claim");
        var revisions=Revisions(id).ToArray();
        var ids=new HashSet<string>(revisions.Select(r=>D.Text(r,"claimRevisionId")));
        var graph=new KnowledgeDependencies(store);
        string requested=D.Text(args,"revisionId");
        var selected=requested.Length==0?revisions.LastOrDefault():Get(requested,"ClaimRevision");
        D.Require(requested.Length==0&&selected==null||selected!=null&&D.Text(selected,"claimId")==id,
            "reference.type_mismatch","Requested revision does not belong to this claim.","revisionId");
        string rev=D.Text(selected,"claimRevisionId");
        return D.Obj("claim",claim,"revisions",Page(revisions,args,32)["items"],"head",revisions.LastOrDefault(),"revision",selected,
            "evidenceSetFingerprint",selected==null?null:V2(selected)?Inputs(selected,new HashSet<string>{rev}).EvidenceFingerprint:EvidenceSet(selected),
            "assessmentItems",Page(store.Of("assessments").Select(Data).Where(a=>ids.Contains(D.Text(a,"claimRevisionId"))).Select(AssessmentView),args,32)["items"],
            "assessmentState",V2(claim)?AssessmentState(rev):"legacy_unresolved",
            "status",graph.Status(rev.Length==0?id:rev,projectRevision));
    }
    Map ReviseClaim(Map args){
        string id=D.Text(args,"claimId");
        var claim=Get(id,"Claim");
        D.Require(!V2(claim),"reference.type_mismatch","Version 2 claims require the version 2 revision contract.","claimId");
        D.Require(!KnowledgeDependencies.Events(store,id,"claim_superseded").Any(),"knowledge.immutable","Claim is superseded.");
        var previous=ClaimHead(id);
        D.Require(Object.Equals(D.Get(args,"previousRevisionId"),D.Get(previous,"claimRevisionId")),
            "knowledge.version_conflict","Claim head is not the requested prior revision.");
        string scope=D.Text(claim,"scope");
        var evidence=D.Maps(args,"evidenceLinks").Select(l=>D.Text(l,"evidenceId")).ToArray();
        CheckEvidenceScope(evidence,scope);
        foreach(string premise in D.Strings(args,"premiseClaimRevisions")){
            var basis=Get(premise,"ClaimRevision");var basisClaim=Get(D.Text(basis,"claimId"),"Claim");
            D.Require(D.Text(basisClaim,"scope")==scope&&D.Text(basis,"claimId")!=id,"knowledge.dependency","Invalid or recursive claim premise.");
        }
        long number=previous==null?1:D.Int(previous,"revisionNumber")+1;
        string rev=D.Hash(new object[]{"ClaimRevision",id,number,args});
        var values=new Map(args){{"claimRevisionId",rev},{"revisionNumber",number},{"createdAt",D.Utc()},{"createdBy",run}};
        Add("claims",rev,"ClaimRevision",values);
        if(previous!=null)Change("claim_superseded",D.Text(previous,"claimRevisionId"),D.Obj("replacement",rev));
        return values;
    }
    static string EvidenceSet(Map rev){
        var order=D.Maps(rev,"evidenceLinks").OrderBy(D.Json,StringComparer.Ordinal).ToArray();
        return D.Hash(order);
    }
    Map AssessClaim(Map args){
        string revision=D.Text(args,"claimRevisionId"),v=D.Text(args,"verdict");
        D.Require(v=="inconclusive","assessment.unauthorized","Legacy caller verdicts cannot be decisive.","verdict");
        var r=Get(revision,"ClaimRevision");
        D.Require(!V2(r),"assessment.unauthorized","Use the registered assessment method for version 2 revisions.","assessmentMethod");
        string claim=D.Text(r,"claimId");
        var graph=new KnowledgeDependencies(store);
        D.Require(D.Text(ClaimHead(claim),"claimRevisionId")==revision&&
            graph.Status(revision,projectRevision)=="current","knowledge.version_conflict","Assessment does not refer to a current claim revision.");
        D.Require(D.Text(r,"createdBy")!=run,"knowledge.reviewer","Assessment requires a separate run.");
        var links=D.Maps(r,"evidenceLinks").ToArray();
        var permitted=new HashSet<string>(links.Select(l=>D.Text(l,"evidenceId")),StringComparer.Ordinal);
        var refs=D.Strings(args,"evidenceRefs");
        D.Require(D.Text(args,"evidenceSetFingerprint")==EvidenceSet(r)&&refs.All(permitted.Contains),
            "knowledge.evidence_set","Assessment uses a different evidence set.");
        string id=D.Hash(new object[]{"ClaimAssessment",claim,revision,run,args});
        var prior=store.Find(id);
        NoMutation=true;
        if(prior!=null)return Data(prior);
        return new Map(args){{"assessmentId",null},{"reviewerRole","legacy_unresolved"},{"status","legacy_unresolved"}};
    }
    Map Dependencies(Map args,bool affected){
        string id=D.Text(args,"ref");
        D.Require(store.Find(id)!=null||id.StartsWith("project:",StringComparison.Ordinal)&&D.Digest(id.Substring(8)),
            "knowledge.not_found","Unknown dependency reference.");
        var graph=new KnowledgeDependencies(store);
        var found=graph.Walk(id,affected).ToArray();
        int limit=(int)D.Int(args,"limit");if(limit<0)limit=100;
        var selected=found.Take(limit).ToArray();
        return D.Obj("edges",selected,"total",found.Length,
            "affected",affected?selected.Select(e=>D.Text(e,"dependingRef")).Distinct().Select(x=>D.Obj("ref",x,"status",graph.Status(x,projectRevision))).ToArray():new Map[0]);
    }
}
}
