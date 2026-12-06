using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    const string DependencyPolicy="nrts-dependency/1";
    sealed partial class DependencyIndex {
        readonly KnowledgeCore core;
        readonly Dictionary<string,Map> records;
        readonly Dictionary<string,Map> nodes=new Dictionary<string,Map>(StringComparer.Ordinal);
        readonly Dictionary<string,Map> selectors=new Dictionary<string,Map>(StringComparer.Ordinal);
        readonly Dictionary<string,List<Map>> forward=new Dictionary<string,List<Map>>(StringComparer.Ordinal),
            reverse=new Dictionary<string,List<Map>>(StringComparer.Ordinal);
        readonly Dictionary<string,Map> selected=new Dictionary<string,Map>(StringComparer.Ordinal);
        readonly Dictionary<string,string> gaps=new Dictionary<string,string>(StringComparer.Ordinal);
        int sourceReads;
        string ProjectId{get{return core.project.RootId;}}
        Map Data(string id){Map record;return records.TryGetValue(id,out record)?D.MapAt(record,"data"):null;}
        static string Key(Map reference){return D.Text(reference,"key");}
        static string Id(Map reference){return D.Text(reference,"id");}
        static bool Hard(Map edge){return D.Text(edge,"edgeKind")=="requires"||D.Text(edge,"edgeKind")=="input";}
        static bool Propagates(Map edge){return D.Text(edge,"propagationRuleId").Length>0;}
        internal DependencyIndex(KnowledgeCore core){
            this.core=core;
            records=core.store.Records.ToDictionary(r=>D.Text(r,"id"),StringComparer.Ordinal);
            foreach(var row in records.Values)Record(D.Text(row,"type"),D.Text(row,"id"));
            foreach(var row in records.Values)Extract(Record(D.Text(row,"type"),D.Text(row,"id")),D.MapAt(row,"data"));
        }
        Map Node(string kind,string id,Map identity,string fingerprint, string status){
            string key=D.Id("DependencyNode/1",ProjectId,kind,id,identity);Map existing;
            if(nodes.TryGetValue(key,out existing))return existing;
            var node=D.Obj("key",key,"projectId",ProjectId,"kind",kind,"id",id,"identity",identity,
                "fingerprint",fingerprint,"resolutionStatus",status);
            nodes.Add(key,node);return node;
        }
        Map Record(string kind,string id){
            Map row;
            bool exists=records.TryGetValue(id,out row),valid=exists&&D.Text(row,"type")==kind;
            return Node(kind,id,null,valid?D.Hash(D.Get(row,"data")):null,valid?"resolved":exists?"type_mismatch":"unresolved");
        }
        static void Index(Dictionary<string,List<Map>> index,string key,Map edge){
            List<Map> list;
            if(!index.TryGetValue(key,out list)){list=new List<Map>();index.Add(key,list);}
            list.Add(edge);
        }
        void Edge(Map dependent,Map input,string kind,string field,bool propagation=false,string status=null){
            if(status==null)status=D.Text(input,"resolutionStatus");
            var edge=D.Obj("dependentRef",dependent,"dependsOnRef",input,"edgeKind",kind,"sourceField",field,"resolutionStatus",status);
            if(propagation)edge.Add("propagationRuleId",DependencyPolicy);
            Index(forward,Key(dependent),edge);Index(reverse,Key(input),edge);
        }
        void Reference(Map owner,string kind,string id,string field,string edge="requires",string fingerprint=null){
            if(id.Length==0)return;
            var target=Record(kind,id);
            Edge(owner,target,edge,field,edge=="requires"||edge=="input",
                fingerprint!=null&&D.Text(target,"fingerprint")!=fingerprint?"fingerprint_mismatch":null);
        }
        static readonly Dictionary<string,string> Kinds=new Dictionary<string,string>(StringComparer.Ordinal){
            {"evidence","Evidence"},{"evidence_verification","EvidenceVerification"},{"evidence_read_event","EvidenceReadEvent"},
            {"claim_revision","ClaimRevision"},{"claim","Claim"},{"claim_assessment","ClaimAssessment"},{"issue","Issue"},
            {"hypothesis","Hypothesis"},{"candidate_revision","Candidate"},{"review_assignment","ReviewAssignment"},
            {"review_opinion","AgentReviewOpinion"},{"legacy_issue_diagnostic","LegacyIssueDiagnostic"},
            {"candidate_v2","CandidateV2"},{"candidate_revision_v2","CandidateRevisionV2"},
            {"candidate_validation_v2","CandidateValidationV2"},{"change_plan_v1","ChangePlanV1"},
            {"change_blob_v1","ChangeBlobV1"},{"archive_snapshot_v1","ArchiveSnapshotV1"},{"hypothesis_evaluation","HypothesisEvaluation"},
            {"decision_request_v2","DecisionRequestV2"},{"decision_v2","DecisionV2"},{"decision_revocation_v2","DecisionRevocationV2"},
            {"project_commit_v2","ProjectCommitV2"},{"authorization_consumption","AuthorizationConsumptionV1"}
        };
        void References(Map owner,Map row,string field,string edge){
            foreach(var pin in D.Maps(row,field))Pinned(owner,pin,field,edge);
        }
        void Pinned(Map owner,Map pin,string field,string edge){
            string kind=D.Text(pin,"kind"),id=D.Text(pin,"id"),fingerprint=D.Text(pin,"fingerprint"),type;
            if(Kinds.TryGetValue(kind,out type))Reference(owner,type,id,field,edge,fingerprint.Length==0?null:fingerprint);
            else if(kind.Length>0&&id.Length>0){
                string status=kind=="project_object"&&core.project.KnowledgeProjectRef(ProjectId,"@id:"+id)?"resolved":"unsupported";
                Edge(owner,Node(kind,id,null,fingerprint.Length>0?fingerprint:null,status),edge,field);
            }
        }
        Map Selector(Map owner,string name,string item,Map parameters,string field){
            if(item.Length==0)return null;
            var spec=D.Obj("name",name,"item",item,"parameters",parameters,"ruleVersion",DependencyPolicy);
            var node=Node("selector",item,spec,null,"resolved");selectors[Key(node)]=node;
            Edge(owner,node,"input",field,true);
            return node;
        }
        void Source(Map owner,Map row){
            var source=D.MapAt(row,"sourceRef");string artifact=D.Text(source,"artifactId"),snapshot=D.Text(source,"snapshotId"),hash=D.Text(source,"sha256");
            if(artifact.Length==0||snapshot.Length==0||hash.Length==0){gaps[Key(owner)]="legacy_unresolved";return;}
            var locator=D.MapAt(row,"locator");
            Edge(owner,Node("source_snapshot",snapshot,D.Obj("artifactId",artifact,"sha256",hash),hash,"resolved"),"anchor","sourceRef");
            Selector(owner,"source.current",artifact,null,"sourceRef.artifactId");
            if(D.Text(row,"sourceKind")=="native_fact"){
                string id=D.Text(locator,"factId"),pack=D.Text(locator,"factPackageFingerprint");
                Edge(owner,Node("native_fact",id,D.Obj("sourceRef",source,"packageFingerprint",pack),D.Text(row,"contentHash"),"resolved"),"anchor","locator");
            }
        }
        void Policy(Map owner,string kind,string id,object version,string fingerprint,string field){
            if(id.Length==0)return;
            Edge(owner,Node(kind,id,D.Obj("version",version),fingerprint.Length==0?null:fingerprint,"resolved"),"anchor",field);
        }
        void BoundProject(Map owner,string expected,string field){
            if(expected.Length==0)return;
            Edge(owner,Node("project_revision",expected,null,expected,"resolved"),"anchor",field);
            Selector(owner,"project.revision",ProjectId,null,field);
        }
        void ClaimInput(Map owner,string revision,string field){
            Reference(owner,"ClaimRevision",revision,field);
            var r=Data(revision);
            if(r==null)return;
            Selector(owner,"claim.head",D.Text(r,"claimId"),null,field+".currentHead");
            Selector(owner,"assessment.selection",revision,D.Obj("policy",ClaimPolicy),field+".assessmentSelection");
        }
        static bool FutureSchema(string kind,long version){
            if(version<0)return false;
            switch(kind){
                case "Evidence":case "EvidenceReadEvent":case "EvidenceVerification":case "Claim":case "ClaimRevision":case "ClaimAssessment":
                    return version>2;
                case "Issue":case "IssueEvent":case "Hypothesis":case "HypothesisEvent":return version>3;
                case "HypothesisRevision":return version>5;
                default:return version>1;
            }
        }
        void Extract(Map owner,Map row){
            string kind=D.Text(owner,"kind"),id=Id(owner),revision=D.Text(row,"claimRevisionId");
            long version=D.Int(row,"schemaVersion");
            if(FutureSchema(kind,version)){gaps[Key(owner)]="unsupported";return;}
            switch(kind){
                case "Evidence":case "EvidenceReadEvent":
                    Source(owner,row);
                    Reference(owner,"EvidenceReadEvent",D.Text(D.MapAt(row,"capture"),"readEventRef"),"capture.readEventRef","anchor");break;
                case "EvidenceVerification":
                    string evidenceId=D.Text(row,"evidenceId");Reference(owner,"Evidence",evidenceId,"evidenceId");
                    var source=D.MapAt(Data(evidenceId),"sourceRef");var locate=D.MapAt(Data(evidenceId),"locator");
                    foreach(var basis in D.Maps(row,"basisRefs")){
                        string basisKind=D.Text(basis,"kind"),basisId=Id(basis);
                        if(basisKind=="source_snapshot"||basisKind=="native_fact_package"){
                            bool bound=basisId==(basisKind=="source_snapshot"?D.Text(source,"snapshotId"):D.Text(locate,"factPackageFingerprint"));
                            Edge(owner,Node(basisKind,basisId,D.Obj("sourceRef",source),basisId,bound?"resolved":"fingerprint_mismatch"),"anchor","basisRefs");
                        }else Pinned(owner,basis,"basisRefs","anchor");
                    }
                    Policy(owner,"verification_policy",D.Text(row,"policyVersion"),null,"","policyVersion");break;
                case "ClaimRevision":
                    Reference(owner,"Claim",D.Text(row,"claimId"),"claimId","anchor");
                    Reference(owner,"ClaimRevision",D.Text(row,"previousRevisionId"),"previousRevisionId","lineage");
                    foreach(var link in D.Maps(row,"evidenceLinks")){
                        string evidence=D.Text(link,"evidenceId");Reference(owner,"Evidence",evidence,"evidenceLinks[].evidenceId","input");
                        Selector(owner,"verification.selection",evidence,D.Obj("rule",ClaimPolicy),"evidenceLinks[].evidenceId");
                    }
                    foreach(string p in D.Strings(row,"premiseClaimRevisions"))Reference(owner,"ClaimRevision",p,"premiseClaimRevisions");
                    References(owner,row,"premiseClaimRevisionRefs","requires");if(version!=2)gaps[Key(owner)]="legacy_unresolved";break;
                case "ClaimAssessment":
                    Reference(owner,"ClaimRevision",revision,"claimRevisionId");
                    var assessed=Data(revision);
                    Selector(owner,"claim.head",D.Text(assessed,"claimId"),null,"claimRevisionId.currentHead");
                    if(version!=2){gaps[Key(owner)]="legacy_unresolved";break;}
                    foreach(var finding in D.Maps(row,"findings")){
                        foreach(var v in D.Maps(finding,"verificationRefs"))Reference(owner,"EvidenceVerification",D.Text(v,"verificationId"),"findings[].verificationRefs","input");
                        foreach(var p in D.Maps(finding,"premiseRefs")){
                            string rid=D.Text(p,"claimRevisionId");Selector(owner,"assessment.selection",rid,D.Obj("policy",ClaimPolicy),"findings[].premiseRefs");
                            foreach(string aid in D.Strings(p,"assessmentRefs"))Reference(owner,"ClaimAssessment",aid,"findings[].premiseRefs[].assessmentRefs");
                        }
                    }
                    Policy(owner,"assessment_policy",D.Text(row,"policyId"),D.Get(row,"policyVersion"),"","policyId");break;
                case "ReviewAssignment":
                    Reference(owner,"ClaimRevision",revision,"claimRevisionId");BoundProject(owner,D.Text(row,"projectRevisionFingerprint"),"projectRevisionFingerprint");
                    Policy(owner,"review_profile",D.Text(row,"reviewerProfileId"),D.Get(row,"reviewerProfileVersion"),D.Text(row,"reviewerProfileFingerprint"),"reviewerProfileId");
                    Policy(owner,"prompt",D.Text(row,"promptSha256"),null,D.Text(row,"promptSha256"),"promptSha256");
                    Policy(owner,"tool_registry",D.Text(row,"toolRegistrySha256"),null,D.Text(row,"toolRegistrySha256"),"toolRegistrySha256");
                    foreach(var allowed in D.Maps(row,"allowedSourceRefs")){
                        Reference(owner,"Evidence",D.Text(allowed,"evidenceId"),"allowedSourceRefs[].evidenceId","input");
                        Reference(owner,"EvidenceVerification",D.Text(allowed,"verificationId"),"allowedSourceRefs[].verificationId","input");
                    }
                    Policy(owner,"review_policy",D.Text(row,"reviewPolicyId"),D.Get(row,"reviewPolicyVersion"),"","reviewPolicyId");
                    Selector(owner,"claim.head",D.Text(row,"claimId"),null,"claimRevisionId.currentHead");break;
                case "ReviewGrant":
                    Reference(owner,"ReviewAssignment",D.Text(row,"reviewAssignmentId"),"reviewAssignmentId");break;
                case "AgentRunAttestation":
                    Reference(owner,"ReviewAssignment",D.Text(row,"reviewAssignmentId"),"reviewAssignmentId");
                    foreach(var grant in core.store.Of(ReviewGrants).Select(KnowledgeCore.Data).Where(g=>D.Text(g,"agentRunId")==id&&
                        D.Text(g,"reviewAssignmentId")==D.Text(row,"reviewAssignmentId")))
                        Reference(owner,"ReviewGrant",D.Text(grant,"grantId"),"review_assignment_and_run_grant","anchor");
                    foreach(string rid in D.Strings(row,"readEventRefs"))Reference(owner,"ReviewReadEvent",rid,"readEventRefs","input");
                    foreach(string tool in D.Strings(row,"toolInvocationRefs"))Reference(owner,"ReviewToolInvocation",tool,"toolInvocationRefs","input");
                    Reference(owner,"ReviewModelInvocation",D.Text(row,"modelInvocationRef"),"modelInvocationRef","input");break;
                case "ReviewReadEvent":
                    Reference(owner,"ReviewAssignment",D.Text(row,"reviewAssignmentId"),"reviewAssignmentId");
                    Reference(owner,"Evidence",D.Text(row,"evidenceId"),"evidenceId","input");
                    Reference(owner,"EvidenceVerification",D.Text(row,"verificationId"),"verificationId","input");break;
                case "ReviewToolInvocation":
                    Reference(owner,"ReviewReadEvent",D.Text(row,"readEventId"),"readEventId","input",D.Text(row,"resultHash"));break;
                case "ReviewModelInvocation":
                    Reference(owner,"ReviewAssignment",D.Text(row,"reviewAssignmentId"),"reviewAssignmentId","input");break;
                case "AgentReviewOpinion":
                    Reference(owner,"AgentRunAttestation",D.Text(row,"runAttestationRef"),"runAttestationRef");
                    Reference(owner,"ReviewAssignment",D.Text(row,"reviewAssignmentId"),"reviewAssignmentId");
                    Reference(owner,"ClaimRevision",revision,"claimRevisionId");
                    foreach(string e in D.Strings(row,"evidenceRefs"))Reference(owner,"Evidence",e,"evidenceRefs","input");break;
                case "Issue":
                    References(owner,row,"subjectRefs","anchor");References(owner,row,"affectedRecordRefs","association");
                    Pinned(owner,D.MapAt(D.MapAt(row,"trigger"),"sourceRef"),"trigger.sourceRef","anchor");
                    Reference(owner,"Issue",D.Text(row,"supersedesIssueId"),"supersedesIssueId","lineage");
                    if(version!=3)gaps[Key(owner)]="legacy_unresolved";
                    else{
                        var events=core.DurableHistory(id).ToArray();
                        if(D.Text(events.LastOrDefault(),"toStatus")=="resolved"){
                            var selector=Selector(owner,"issue.resolution",id,D.Obj("occurrence",D.Text(row,"occurrenceFingerprint")),"resolutionRefs");
                            var resolution=events.LastOrDefault(e=>D.Text(e,"toStatus")=="resolved"&&D.Maps(e,"resolutionRefs").Any());
                            References(selector,resolution,"resolutionRefs","requires");
                        }
                    }
                    break;
                case "IssueEvent":
                    Reference(owner,"Issue",D.Text(row,"issueId"),"issueId","association");References(owner,row,"resolutionRefs","requires");
                    References(owner,row,"hypothesisRefs","association");References(owner,row,"recordRefs","association");
                    if(D.Maps(row,"hypothesisRefs").Any())References(Record("Issue",D.Text(row,"issueId")),row,"hypothesisRefs","association");break;
                case "Hypothesis":
                    Reference(owner,"Issue",D.Text(row,"issueId"),"issueId","association");
                    if(version!=3)gaps[Key(owner)]="legacy_unresolved";
                    else Selector(owner,"hypothesis.head",id,null,"hypothesisId.currentHead");break;
                case "HypothesisEvent":
                    Reference(owner,"Hypothesis",D.Text(row,"hypothesisId"),"hypothesisId","association");
                    Reference(owner,"Hypothesis",D.Text(row,"successorHypothesisId"),"successorHypothesisId","lineage");break;
                case "HypothesisRevision":
                    Reference(owner,"Hypothesis",D.Text(row,"hypothesisId"),"hypothesisId","anchor");
                    Reference(owner,"HypothesisRevision",D.Text(row,"previousRevisionId"),"previousRevisionId","lineage");
                    References(owner,row,"premiseClaimRevisionRefs","requires");
                    foreach(var link in D.Maps(row,"evidenceLinks")){
                        Pinned(owner,D.MapAt(link,"evidenceRef"),"evidenceLinks[].evidenceRef","input");References(owner,link,"verificationRefs","input");
                        var scope=D.MapAt(link,"scopeRef");if(D.Text(scope,"kind")=="native_design_member")
                            Edge(owner,Node("native_member",D.Text(scope,"nativeMemberId"),scope,D.Text(scope,"nativeFactsFingerprint"),"resolved"),"anchor","evidenceLinks[].scopeRef");
                    }
                    foreach(var req in D.Maps(row,"evidenceObligations"))References(owner,req,"requiredClaimRevisionRefs","requires");
                    if(version<3||version>5)gaps[Key(owner)]="unsupported";break;
                case "HypothesisEvaluation":
                    Reference(owner,"HypothesisRevision",D.Text(row,"hypothesisRevisionId"),"hypothesisRevisionId");
                    var manifest=D.MapAt(row,"inputManifest");
                    if(manifest.Count==0||version!=1){gaps[Key(owner)]="unsupported";break;}
                    foreach(var p in D.Maps(manifest,"premises")){
                        var claim=D.MapAt(p,"claimRevisionRef");string rid=Id(claim);Pinned(owner,claim,"inputManifest.premises[].claimRevisionRef","input");
                        Selector(owner,"claim.head",D.Text(Data(rid),"claimId"),null,"inputManifest.premises[].claimRevisionRef.currentHead");
                        Selector(owner,"assessment.selection",rid,D.Obj("policy",ClaimPolicy,"evidenceSetFingerprint",D.Get(p,"evidenceSetFingerprint"),
                            "premiseSetFingerprint",D.Get(p,"premiseSetFingerprint")),"inputManifest.premises[].assessments");
                        Selector(owner,"review.summary",rid,D.Obj("policyVersion",D.Get(p,"reviewPolicyVersion"),"evidenceSetFingerprint",
                            D.Get(p,"evidenceSetFingerprint")),"inputManifest.premises[].reviewSummaryRef");
                        foreach(var a in D.Maps(p,"assessments").Where(a=>D.Flag(a,"current")))
                            Reference(owner,"ClaimAssessment",D.Text(a,"assessmentId"),"inputManifest.premises[].assessments","input",D.Text(a,"fingerprint"));
                    }
                    foreach(var link in D.Maps(manifest,"links"))Pinned(owner,D.MapAt(link,"evidenceRef"),"inputManifest.links[].evidenceRef","input");
                    Policy(owner,"hypothesis_evaluation_policy",D.Text(row,"evaluationPolicyId"),D.Get(row,"evaluationPolicyVersion"),D.Text(manifest,"evaluationPolicyFingerprint"),"evaluationPolicyId");
                    Selector(owner,"policy.current",D.Text(row,"evaluationPolicyId"),null,"evaluationPolicyId");
                    break;
                case "Candidate":
                    foreach(string p in D.Strings(row,"claimRevisionRefs"))ClaimInput(owner,p,"claimRevisionRefs");
                    foreach(string e in D.Strings(row,"evidenceRefs"))Reference(owner,"Evidence",e,"evidenceRefs");
                    BoundProject(owner,D.Text(row,"baseProjectRevision"),"baseProjectRevision");gaps[Key(owner)]="legacy_unresolved";break;
                case "CandidateV2":
                    Selector(owner,"candidate.head",id,null,"candidateId.currentHead");
                    Selector(owner,"candidate.validation",id,null,"candidateId.currentValidation");
                    break;
                case "CandidateRevisionV2":
                    Reference(owner,"CandidateV2",D.Text(row,"candidateId"),"candidateId","lineage");
                    Selector(owner,"candidate.head",D.Text(row,"candidateId"),null,"candidateId.currentHead");
                    Reference(owner,"CandidateRevisionV2",D.Text(row,"previousRevisionId"),"previousRevisionId","lineage");
                    BoundProject(owner,D.Text(row,"baseProjectRevisionFingerprint"),"baseProjectRevisionFingerprint");
                    Pinned(owner,D.MapAt(row,"archiveSnapshotRef"),"archiveSnapshotRef","input");
                    Pinned(owner,D.MapAt(row,"sourceManifestSnapshotRef"),"sourceManifestSnapshotRef","input");
                    References(owner,row,"issueRefs","association");References(owner,row,"hypothesisEvaluationRefs","input");
                    foreach(var binding in D.Maps(row,"basisBindings")){
                        var claim=D.MapAt(binding,"claimRevisionRef");
                        Pinned(owner,claim,"basisBindings[].claimRevisionRef","input");ClaimInput(owner,Id(claim),"basisBindings[].currentClaim");
                        Pinned(owner,D.MapAt(binding,"assessmentRef"),"basisBindings[].assessmentRef","input");
                        References(owner,binding,"evidenceRefs","input");References(owner,binding,"verificationRefs","input");
                        var reviewArgs=D.Obj("policyVersion",ReviewProfile.PolicyVersion,
                            "evidenceSetFingerprint",D.Get(Data(Id(D.MapAt(binding,"assessmentRef"))),"evidenceSetFingerprint"));
                        Selector(owner,"review.summary",Id(claim),reviewArgs,"basisBindings[].currentReview");
                    }
                    break;
                case "ChangePlanV1":case "CandidateValidationV2":
                    Pinned(owner,D.MapAt(row,"candidateRevisionRef"),"candidateRevisionRef","input");
                    Pinned(owner,D.MapAt(row,"planRef"),"planRef","input");
                    foreach(var entry in D.Maps(row,"entries")){
                        Pinned(owner,D.MapAt(entry,"beforeBytesRef"),"entries[].beforeBytesRef","input");
                        Pinned(owner,D.MapAt(entry,"afterBytesRef"),"entries[].afterBytesRef","input");
                    }
                    break;
                case "ChangeBlobV1":case "ArchiveSnapshotV1":break;
                case "DecisionRequestV2":case "DecisionV2":case "DecisionRevocationV2":
                    foreach(string field in new[]{"candidateRevisionRef","validationRef","planRef","requestRef","decisionRef"})
                        Pinned(owner,D.MapAt(row,field),field,"input");
                    BoundProject(owner,D.Text(row,"baseProjectRevisionFingerprint"),"baseProjectRevisionFingerprint");
                    break;
                case "ProjectCommitV2":case "AuthorizationConsumptionV1":
                    foreach(string field in new[]{"candidateRevisionRef","validationRef","planRef","decisionRef","commitRef"})
                        Pinned(owner,D.MapAt(row,field),field,"lineage");
                    BoundProject(owner,D.Text(row,"projectRevisionFingerprint"),"projectRevisionFingerprint");
                    break;
                case "DecisionRequest":case "Decision":case "ProjectCommit":
                    Reference(owner,"Candidate",D.Text(row,"targetRef"),"targetRef","lineage");gaps[Key(owner)]="legacy_unresolved";break;
                case "Claim":case "LegacyIssueDiagnostic":break;
                default:gaps[Key(owner)]="unsupported";break;
            }
        }
    }
}
}
