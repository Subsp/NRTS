using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    internal Action DependencyBeforePublication;
    Map MaintainDependencies(Map args,bool apply){return ScopedDependencyIndex(args).Maintain(args,apply);}
    sealed partial class DependencyIndex {
        Map LookupRecord(string id){Map wrapper;return records.TryGetValue(id,out wrapper)?Record(D.Text(wrapper,"type"),id):null;}
        IEnumerable<Map> Subscriptions(Map node){
            string type=D.Text(node,"kind"),id=Id(node);var data=Data(id);
            string item=type=="EvidenceVerification"?D.Text(data,"evidenceId"):
                type=="ClaimAssessment"||type=="AgentReviewOpinion"||type=="ReviewAssignment"?D.Text(data,"claimRevisionId"):
                type=="ClaimRevision"?D.Text(data,"claimId"):type=="HypothesisRevision"?D.Text(data,"hypothesisId"):
                type=="CandidateRevisionV2"||type=="CandidateValidationV2"?
                    D.Text(type=="CandidateRevisionV2"?data:Data(Id(D.MapAt(data,"candidateRevisionRef"))),"candidateId"):"";
            return selectors.Values.Where(s=>{
                var descriptor=D.MapAt(s,"identity");string name=D.Text(descriptor,"name");
                if(item.Length==0||Id(s)!=item)return false;
                return type=="EvidenceVerification"?name=="verification.selection":type=="ClaimAssessment"?name=="assessment.selection":
                    type=="AgentReviewOpinion"||type=="ReviewAssignment"?name=="review.summary":
                    type=="ClaimRevision"?name=="claim.head":type=="HypothesisRevision"?name=="hypothesis.head":
                    type=="CandidateRevisionV2"?name=="candidate.head":type=="CandidateValidationV2"&&name=="candidate.validation";
            });
        }
        string Eligibility(Map node){
            var row=Data(Id(node));string kind=D.Text(node,"kind");
            if(D.Text(node,"resolutionStatus")!="resolved")return "unavailable";
            string gap;
            if(gaps.TryGetValue(Key(node),out gap)&&gap=="unsupported")return "blocked";
            switch(kind){
                case "Evidence":case "EvidenceReadEvent":return SourceStatus(row);
                case "EvidenceVerification":
                    string state=SourceStatus(Data(D.Text(row,"evidenceId")));
                    if(state!="current")return state;
                    return D.Text(row,"result")=="verified"?"current":D.Text(row,"result")=="unavailable"?"unavailable":"blocked";
                case "ClaimRevision":return D.Text(core.ClaimHead(D.Text(row,"claimId")),"claimRevisionId")==Id(node)?"current":"stale";
                case "ClaimAssessment":return core.AssessmentCurrent(row,new HashSet<string>(StringComparer.Ordinal))?"current":"needs_revalidation";
                case "ReviewAssignment":return core.ReviewCurrent(row)?"current":"needs_revalidation";
                case "AgentReviewOpinion":return core.ReviewCurrent(Data(D.Text(row,"reviewAssignmentId")))?"current":"needs_revalidation";
                case "HypothesisEvaluation":
                    var h=Data(D.Text(row,"hypothesisId"));var issue=core.IssueView(D.Text(h,"issueId"));var revision=Data(D.Text(row,"hypothesisRevisionId"));
                    var current=core.CollectHypothesisEvaluation(h,revision,issue);
                    return current.Failure!=null?"unavailable":current.Fingerprint==D.Text(row,"inputFingerprint")?"current":"needs_revalidation";
                case "Hypothesis":
                    if(!IsDurableHypothesis(row))return "blocked";
                    string life=D.Text(core.DurableHypothesisView(row,core.IssueView(D.Text(row,"issueId"))),"lifecycle");
                    return life=="withdrawn"||life=="superseded"?"blocked":"current";
                case "HypothesisRevision":
                    var parent=Data(D.Text(row,"hypothesisId"));var view=core.DurableHypothesisView(parent,core.IssueView(D.Text(parent,"issueId")));
                    return D.Text(D.MapAt(view,"head"),"hypothesisRevisionId")!=Id(node)?"stale":
                        D.Text(view,"lifecycle")=="withdrawn"||D.Text(view,"lifecycle")=="superseded"?"blocked":"current";
                case "Candidate":return D.Text(row,"baseProjectRevision")!=core.projectRevision?"stale":"blocked";
                case "CandidateRevisionV2":
                    return D.Text(row,"baseProjectRevisionFingerprint")!=core.projectRevision||
                        D.Text(core.CandidateV2Head(D.Text(row,"candidateId")),"revisionId")!=Id(node)?"stale":"current";
                case "Issue":return ResolutionState(row);
                case "selector":return D.Text(Selected(node),"status")=="resolved"?"current":"unavailable";
                default:return gaps.ContainsKey(Key(node))?"blocked":"current";
            }
        }
        string ResolutionState(Map issue){
            if(!IsDurableIssue(issue))return "blocked";
            var view=core.IssueView(D.Text(issue,"issueId"));if(D.Text(view,"status")!="resolved")return "current";
            var resolution=core.DurableHistory(D.Text(issue,"issueId")).LastOrDefault(e=>D.Text(e,"toStatus")=="resolved"&&D.Maps(e,"resolutionRefs").Any());
            if(resolution==null)return "unavailable";
            var states=D.Maps(resolution,"resolutionRefs").Select(pin=>{
                var node=LookupRecord(Id(pin));if(node==null)return "unavailable";
                if(D.Text(node,"kind")=="Issue")return "blocked";
                return Eligibility(node);
            }).ToArray();
            return states.Contains("unavailable")?"unavailable":states.All(s=>s=="current")?"current":"stale";
        }
        static Map ArgumentRef(Map node){return D.Obj("kind",D.Text(node,"kind"),"id",Id(node),"key",Key(node));}
        Map MaintenanceIssue(string type,Map trigger,Map basis,string scope,bool apply){
            string recordKind=D.Text(trigger,"kind");string kind=Kinds.FirstOrDefault(k=>k.Value==recordKind).Key;
            if(kind==null)return null;
            var pin=D.Obj("kind",kind,"id",Id(trigger),"fingerprint",D.Text(trigger,"fingerprint"));
            var scopeMap=D.Obj("projectScope",scope);
            var issuePin=recordKind=="Evidence"&&!core.project.KnowledgeDocumentInScope(scope,EvidenceDocument(Data(Id(trigger))))?
                D.Obj("kind","project_object","id",scope,"fingerprint",D.Id("IssueProjectObject/1",ProjectId,scope)):pin;
            string sourceKind=type=="review_dispute"?"review_summary":type=="claim_contradiction"?"claim_assessment":
                type=="source_changed"&&recordKind=="EvidenceVerification"?"evidence_verification":
                type=="native_structure_ambiguity"?"native_diagnostic":type.StartsWith("dependency_",StringComparison.Ordinal)?"dependency_graph":"core";
            string rule="core."+type;long version=D.Int(IssueTypeSpec(type),"version");
            string stable=D.Id("DependencyIssueBasis/1",scope,type,pin,basis);
            string occurrenceTrigger=D.Id("IssueTrigger/1",sourceKind,stable,rule,version);
            string identity=D.Id("IssueIdentity/1",ProjectId,type,scopeMap,Set(new[]{issuePin}),new Map[0],rule,version);
            string occurrence=D.Id("IssueOccurrence/1",identity,occurrenceTrigger),issueId=D.Id("DurableIssue/1",identity,occurrence);
            string previousIssue=core.store.Of(IssueRecords).Select(KnowledgeCore.Data).Where(i=>D.Text(i,"identityFingerprint")==identity).Select(i=>D.Text(i,"issueId")).LastOrDefault();
            bool exists=records.ContainsKey(issueId)||core.Records.Any(r=>D.Text(r,"id")==issueId);
            if(apply&&!exists){
                var request=D.Obj("issueType",type,"trigger",D.Obj("sourceKind",sourceKind),"subjectRefs",new[]{issuePin},"affectedRecordRefs",new Map[0],
                    "reason","Verified dependency maintenance found "+type+".");
                if(previousIssue!=null)request.Add("supersedesIssueId",previousIssue);
                var issued=core.RegisterDurableIssue(request,scopeMap,issuePin,issuePin,stable);
                D.Require(D.Text(issued,"issueId")==issueId,"store.corrupt","Dependency issue identity differs from the registered occurrence.");
            }
            return D.Obj("issueType",type,"issueId",issueId,"occurrenceFingerprint",occurrence,"sourceRef",pin,"basis",basis,
                "action",exists?"reused":apply?"opened":"proposed");
        }
        internal Map Maintain(Map args,bool apply){
            string scope=D.Text(args,"scope");var seeds=D.Maps(args,"recordRefs").Select(r=>Seed(r,scope)).ToList();
            long after=D.Int(args,"fromKnowledgeSequence");
            D.Require(after<=core.store.Sequence,"knowledge.version_conflict","The requested event watermark is ahead of publication.","fromKnowledgeSequence");
            if(after>=0)foreach(var record in core.store.Events.Where(e=>D.Int(e,"sequence")>after).SelectMany(e=>D.Maps(e,"records"))){
                var node=LookupRecord(D.Text(record,"id"));if(node!=null&&InScope(node,scope))seeds.Add(node);
            }
            var artifacts=new SortedSet<string>(D.Strings(args,"artifactIds"),StringComparer.Ordinal);
            D.Require(seeds.Count>0||artifacts.Count>0||after>=0,"scope.invalid","Maintenance requires an explicit artifact, record or event range.","scope");
            var changes=new List<Map>();var affected=new Dictionary<string,Map>(StringComparer.Ordinal);var issues=new List<Map>();
            foreach(string artifact in artifacts){
                var matching=selectors.Values.Where(n=>D.Text(D.MapAt(n,"identity"),"name")=="source.current"&&Id(n)==artifact&&InScope(n,scope)).ToArray();
                D.Require(matching.Length==1,"reference.not_found","No scoped committed source subscription exists.","artifactIds");
                var node=matching[0];var source=Selected(node);
                var old=From(reverse,Key(node)).Select(e=>D.MapAt(e,"dependentRef")).Where(n=>D.Text(n,"kind")=="Evidence"&&InScope(n,scope)).ToArray();
                string hash=D.Text(D.MapAt(source,"value"),"sha256");
                var before=old.Select(n=>EvidenceSha(Data(Id(n)))).Distinct().OrderBy(k=>k,StringComparer.Ordinal).ToArray();
                if(hash.Length==0||before.Any(h=>h!=hash)){
                    seeds.Add(node);changes.Add(D.Obj("sourceRef",node,"before",before,"after",D.Get(source,"fingerprint"),"currentSha256",hash));
                    foreach(var pinned in old.Where(n=>EvidenceSha(Data(Id(n)))!=hash)){
                        var issue=MaintenanceIssue(hash.Length==0?"dependency_unavailable":"source_changed",pinned,D.Obj("artifactId",artifact,"currentSha256",hash),scope,false);
                        if(issue!=null)issues.Add(issue);
                    }
                }
                if(hash.Length>0&&old.Any(n=>D.Text(Data(Id(n)),"sourceKind")=="native_fact")){
                    var pack=core.source.Native(artifact,hash);
                    var factOwners=D.Maps(pack,"facts").ToDictionary(f=>D.Text(f,"factId"),f=>D.Text(f,"nativeMemberRef"),StringComparer.Ordinal);
                    foreach(var finding in D.Maps(pack,"issues").Where(i=>D.Text(i,"code")=="native.parent_unresolved"||D.Text(i,"code")=="native.parent_ambiguous")){
                        string member=D.Text(finding,"memberRef");
                        var witness=old.Where(n=>EvidenceSha(Data(Id(n)))==hash).FirstOrDefault(n=>{
                            string owner;return factOwners.TryGetValue(D.Text(D.MapAt(Data(Id(n)),"locator"),"factId"),out owner)&&owner==member;
                        });
                        if(witness!=null)issues.Add(MaintenanceIssue("native_structure_ambiguity",witness,
                            D.Obj("memberRef",member,"factPackageFingerprint",D.Text(pack,"fingerprint"),"nativeIssueId",D.Text(finding,"issueId")),scope,false));
                    }
                }
            }
            var starts=seeds.Concat(seeds.SelectMany(Subscriptions)).GroupBy(Key).Select(g=>g.First()).ToArray();
            var query=new Map(args);query["changedRefs"]=starts.Select(ArgumentRef).ToArray();
            var graph=Query(query,"affected");
            foreach(var path in D.Maps(graph,"paths")){
                var node=D.MapAt(path,"recordRef");affected[Key(node)]=Impact(node,D.Maps(path,"path").ToArray());
            }
            var checkedRoots=new HashSet<string>(D.Strings(graph,"checkedRootKeys"),StringComparer.Ordinal);
            var checkedStarts=starts.Where(start=>checkedRoots.Contains(Key(start))).ToArray();
            foreach(var seed in checkedStarts)if(!affected.ContainsKey(Key(seed)))affected.Add(Key(seed),Impact(seed,new Map[0]));
            foreach(var start in checkedStarts.Where(n=>D.Text(D.MapAt(n,"identity"),"name")=="review.summary")){
                var summary=Selected(start);var summaryInputs=D.MapAt(summary,"value");var value=D.MapAt(summaryInputs,"summary");
                if(D.Flag(summaryInputs,"boundSetMatches")&&D.Text(value,"status")=="disputed")issues.Add(MaintenanceIssue("review_dispute",Record("ClaimRevision",Id(start)),
                    D.Obj("selectorFingerprint",D.Get(summary,"fingerprint")),scope,false));
            }
            foreach(var start in checkedStarts.Where(n=>D.Text(n,"kind")=="ClaimAssessment"&&D.Text(Data(Id(n)),"verdict")=="contradicted"&&Eligibility(n)=="current"))
                issues.Add(MaintenanceIssue("claim_contradiction",start,D.Obj("assessmentId",Id(start)),scope,false));
            foreach(var item in affected.Values.Where(v=>D.Text(v,"resolutionCurrentness")=="stale"||D.Text(v,"resolutionCurrentness")=="unavailable")){
                var original=D.MapAt(item,"ref");
                issues.Add(MaintenanceIssue(D.Text(item,"resolutionCurrentness")=="unavailable"?"dependency_unavailable":"dependency_stale",original,
                    D.Obj("issueId",Id(original),"resolutionCurrentness",D.Text(item,"resolutionCurrentness")),scope,false));
            }
            var limits=D.Strings(graph,"reasonCodes");
            bool budgetOnly=!D.Flag(graph,"complete")&&limits.Length>0&&limits.All(r=>r=="max_nodes"||r=="max_depth");
            if(budgetOnly){
                issues.Clear();
                var pinned=seeds.Where(n=>checkedRoots.Contains(Key(n))&&Kinds.ContainsValue(D.Text(n,"kind"))).OrderBy(Key,StringComparer.Ordinal).FirstOrDefault();
                if(pinned!=null)issues.Add(MaintenanceIssue("dependency_unavailable",pinned,D.Obj("reasonCodes",limits,"maxNodes",D.Get(args,"maxNodes"),
                    "maxDepth",D.Get(args,"maxDepth")),scope,false));
            }
            var ordered=issues.Where(i=>i!=null).GroupBy(i=>D.Text(i,"issueId"),StringComparer.Ordinal).Select(g=>g.First()).OrderBy(i=>D.Text(i,"issueId"),StringComparer.Ordinal).ToArray();
            if(apply&&(D.Flag(graph,"complete")||budgetOnly)){
                ordered=ordered.Select(issue=>MaintenanceIssue(D.Text(issue,"issueType"),LookupRecord(Id(D.MapAt(issue,"sourceRef"))),D.MapAt(issue,"basis"),scope,true)).ToArray();
                if(ordered.Any(i=>D.Text(i,"action")=="opened")){
                    var observed=selected.Values.Where(s=>D.Text(D.MapAt(D.MapAt(s,"ref"),"identity"),"name")=="source.current").ToArray();
                    core.DependencyBeforePublication=()=>VerifyPublicationSources(observed);
                    graph.Add("publicationSourceChecks",observed.Length);
                    core.Change("dependency_refreshed",ProjectId,D.Obj("scope",scope,"observations",changes.ToArray(),
                        "issueIds",ordered.Select(i=>D.Text(i,"issueId")).ToArray(),"issueBases",ordered));
                }
                else core.NoMutation=true;
            }else if(apply)core.NoMutation=true;
            graph["items"]=Set(affected.Values).Take(128).ToArray();graph["sourceReadCount"]=sourceReads;
            graph.Add("checkedScope",scope);graph.Add("inputKnowledgeSequence",core.store.Sequence);graph.Add("changes",changes.ToArray());
            graph.Add("affectedCount",affected.Count);graph.Add("issues",ordered);graph.Add("mode",apply?"apply":"preview");
            return graph;
        }
        void VerifyPublicationSources(IEnumerable<Map> observed){
            foreach(var selection in observed){
                string artifact=Id(D.MapAt(selection,"ref")),expected=D.Text(D.MapAt(selection,"value"),"sha256"),now;
                try{now=core.source.Digest(artifact);}catch(KnowledgeError error){if(error.Code!="knowledge.source_unknown")throw;now="";}
                catch(IOException){now="";}catch(UnauthorizedAccessException){now="";}
                D.Require(now==expected,"knowledge.version_conflict","Source changed during dependency maintenance.","artifactIds");
            }
            D.Require(new Project(core.project.Root).AgentRevision()==core.projectRevision,"knowledge.version_conflict","Project changed during dependency maintenance.");
        }
        Map Impact(Map node,Map[] path){
            string eligibility=Eligibility(node);var record=Data(Id(node));
            var result=D.Obj("ref",node,"historicalIntegrity",D.Text(node,"resolutionStatus"),"eligibility",eligibility,"path",path);
            if(D.Text(node,"kind")=="Issue")result.Add("resolutionCurrentness",eligibility);
            if(record!=null&&record.ContainsKey("verdict"))result.Add("verdict",D.Get(record,"verdict"));
            return result;
        }
    }
}
}
