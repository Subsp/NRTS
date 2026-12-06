using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    DependencyIndex dependencyIndex;
    DependencyIndex ScopedDependencyIndex(Map args){
        AssertHypothesisProject(args);Scope(D.Text(args,"scope"));
        return dependencyIndex??(dependencyIndex=new DependencyIndex(this));
    }
    Map QueryDependencies(Map args,string operation){return ScopedDependencyIndex(args).Query(args,operation);}
    Map RebuildDependencies(Map args){
        var index=ScopedDependencyIndex(args);
        D.Require(D.Text(args,"scope")==project.RootId,"scope.invalid","Rebuilding the project index requires the project root scope.","scope");
        store.MaterializeDependencyIndex(index.Projection());
        NoMutation=true;
        return index.Query(args,"rebuild");
    }
    sealed partial class DependencyIndex {
        internal Map Projection(){
            return D.Obj("schemaVersion",1,"extractorVersion",DependencyPolicy,"knowledgeSequence",core.store.Sequence,
                "eventPrefixFingerprint",D.Get(core.store.Manifest(core.projectRevision),"storeFingerprint"),
                "nodes",Set(nodes.Values),"edges",Set(forward.Values.SelectMany(e=>e)),"selectors",Set(selectors.Values),
                "gaps",gaps.ToDictionary(p=>p.Key,p=>(object)p.Value,StringComparer.Ordinal));
        }
        Map Selected(Map node){
            string key=Key(node);Map result;
            if(selected.TryGetValue(key,out result))return result;
            var selector=D.MapAt(node,"identity");string item=D.Text(selector,"item"),name=D.Text(selector,"name");
            object value=null;string status="resolved";
            try{
                switch(name){
                    case "source.current":sourceReads++;value=D.Obj("sha256",core.source.Digest(item),"readable",true);break;
                    case "project.revision":value=core.projectRevision;break;
                    case "verification.selection":
                        var evidence=Data(item);var selectedVerification=core.Verifications(item).LastOrDefault();
                        value=D.Obj("verificationId",D.Get(selectedVerification,"verificationId"),"fingerprint",selectedVerification==null?null:D.Hash(selectedVerification),
                            "eligible",D.Text(selectedVerification,"result")=="verified"&&SourceStatus(evidence)=="current");break;
                    case "claim.head":value=D.Get(core.ClaimHead(item),"claimRevisionId");break;
                    case "hypothesis.head":
                        var hypothesis=Data(item);value=D.Get(D.MapAt(core.DurableHypothesisView(hypothesis,core.IssueView(D.Text(hypothesis,"issueId"))),"head"),"hypothesisRevisionId");break;
                    case "candidate.head":value=D.Get(core.CandidateV2Head(item),"revisionId");break;
                    case "candidate.validation":
                        var head=core.CandidateV2Head(item);
                        value=D.Get(core.CandidateValidationHistory(item).LastOrDefault(v=>Id(D.MapAt(v,"candidateRevisionRef"))==D.Text(head,"revisionId")),"validationId");break;
                    case "assessment.selection":
                        var revision=Data(item);var assessmentInputs=core.ReviewInputs(revision);
                        value=D.Obj("evidenceSetFingerprint",assessmentInputs.EvidenceFingerprint,"premiseSetFingerprint",assessmentInputs.PremiseFingerprint,
                            "assessments",core.Assessments(item).Where(a=>core.AssessmentCurrent(a,new HashSet<string>(StringComparer.Ordinal)))
                                .Select(a=>D.Text(a,"assessmentId")).OrderBy(x=>x,StringComparer.Ordinal).ToArray());break;
                    case "review.summary":
                        var reviewed=Data(item);var claim=Data(D.Text(reviewed,"claimId"));var summary=core.ReviewSummary(item,ClaimScope(claim));
                        var basis=core.ReviewInputs(reviewed);var parameters=D.MapAt(selector,"parameters");
                        value=D.Obj("evidenceSetFingerprint",basis.EvidenceFingerprint,"summary",summary,
                            "boundSetMatches",D.Text(parameters,"evidenceSetFingerprint")==basis.EvidenceFingerprint&&
                                D.Int(parameters,"policyVersion")==D.Int(summary,"reviewPolicyVersion"),
                            "opinionFingerprints",D.Strings(summary,"opinionRefs").Select(x=>D.Hash(Data(x))).OrderBy(x=>x,StringComparer.Ordinal).ToArray());break;
                    case "issue.resolution":value=ResolutionState(Data(item));break;
                    case "policy.current":var policy=HypothesisEvaluationPolicies.SingleOrDefault(p=>D.Text(p,"policyId")==item&&D.Flag(p,"enabled"));
                        value=policy==null?null:D.Hash(policy);break;
                    default:status="unsupported";break;
                }
            }catch(IOException){status="unavailable";}
            catch(UnauthorizedAccessException){status="unavailable";}
            catch(KnowledgeError error){
                if(error.Code=="store.corrupt")throw;
                status=error.Code=="knowledge.source_unknown"||error.Code=="reference.not_found"?"unavailable":"unsupported";
            }
            result=D.Obj("ref",node,"status",status,"value",value,"fingerprint",D.Id("DependencySelection/1",key,status,value));
            selected.Add(key,result);return result;
        }
        string SourceStatus(Map row){
            string artifact=EvidenceDocument(row),hash=EvidenceSha(row);
            if(artifact.Length==0||hash.Length==0)return "unavailable";
            var spec=D.Obj("name","source.current","item",artifact,"parameters",null,"ruleVersion",DependencyPolicy);
            var value=Selected(Node("selector",artifact,spec,null,"resolved"));
            return D.Text(value,"status")!="resolved"?"unavailable":D.Text(D.MapAt(value,"value"),"sha256")==hash?"current":"stale";
        }
        Map Seed(Map input,string scope){
            string kind=D.Text(input,"kind"),id=D.Text(input,"id"),key=D.Text(input,"key");Map node;
            if(key.Length>0){
                D.Require(nodes.TryGetValue(key,out node)&&D.Text(node,"kind")==kind&&Id(node)==id,"reference.not_found","Unknown dependency key.","recordRef");
            }else node=Record(kind,id);
            D.Require(D.Text(node,"resolutionStatus")=="resolved"&&InScope(node,scope),"reference.not_found","No such scoped dependency record.","recordRef");
            D.Require(!input.ContainsKey("fingerprint")||D.Text(input,"fingerprint")==D.Text(node,"fingerprint"),
                "reference.fingerprint_mismatch","Dependency record fingerprint differs.","recordRef");
            return node;
        }
        bool InScope(Map node,string scope){
            if(scope==ProjectId)return true;
            string kind=D.Text(node,"kind"),id=Id(node);var row=Data(id);
            if(kind=="source_snapshot"||kind=="native_fact"||kind=="native_member"||kind=="native_fact_package"){
                var identity=D.MapAt(node,"identity");string artifact=D.Text(identity,"artifactId");
                if(artifact.Length==0)artifact=D.Text(D.MapAt(identity,"sourceRef"),"artifactId");
                return core.project.KnowledgeDocumentInScope(scope,artifact);
            }
            if(kind=="project_object")return core.project.KnowledgeProjectRef(scope,"@id:"+id);
            if(kind=="selector"){
                var spec=D.MapAt(node,"identity");
                if(D.Text(spec,"name")=="policy.current"||D.Text(spec,"name")=="project.revision")return true;
                if(D.Text(spec,"name")=="source.current")return core.project.KnowledgeDocumentInScope(scope,id)||core.project.KnowledgeHistoricalDocumentInScope(scope,id);
                var record=Data(id);Map wrapper;
                return record!=null&&records.TryGetValue(id,out wrapper)&&InScope(Record(D.Text(wrapper,"type"),id),scope);
            }
            if(row==null)return true;
            if(kind=="Evidence"||kind=="EvidenceReadEvent")return core.project.KnowledgeDocumentInScope(scope,EvidenceDocument(row))||
                core.project.KnowledgeHistoricalDocumentInScope(scope,EvidenceDocument(row));
            if(kind=="EvidenceVerification")return InScope(Record("Evidence",D.Text(row,"evidenceId")),scope);
            if(kind=="Claim")return ClaimScope(row)==scope;
            if(kind=="ClaimRevision")return ClaimScope(Data(D.Text(row,"claimId")))==scope;
            if(kind=="Issue")return IssueProjectScope(row)==scope;
            if(kind=="Hypothesis"||kind=="HypothesisEvaluation"||kind=="IssueEvent")return IssueProjectScope(Data(D.Text(row,"issueId")))==scope;
            if(kind=="HypothesisRevision"||kind=="HypothesisEvent")return IssueProjectScope(Data(D.Text(Data(D.Text(row,"hypothesisId")),"issueId")))==scope;
            string projectScope=D.Text(row,"projectScope");
            if(projectScope.Length>0)return projectScope==scope;
            string assignment=D.Text(row,"reviewAssignmentId");
            if(assignment.Length>0)return InScope(Record("ReviewAssignment",assignment),scope);
            if(kind=="ReviewToolInvocation")return InScope(Record("ReviewReadEvent",D.Text(row,"readEventId")),scope);
            string boundClaim=D.Text(row,"claimRevisionId");
            if(boundClaim.Length>0)return InScope(Record("ClaimRevision",boundClaim),scope);
            return D.Text(row,"scope")==scope;
        }
        IEnumerable<Map> From(Dictionary<string,List<Map>> index,string key){List<Map> list;return index.TryGetValue(key,out list)?list:Enumerable.Empty<Map>();}
        bool HasHardCycle(IEnumerable<Map> edges){
            var counts=new Dictionary<string,int>(StringComparer.Ordinal);var successors=new Dictionary<string,List<string>>(StringComparer.Ordinal);
            foreach(var edge in edges.Where(Hard)){
                string from=Key(D.MapAt(edge,"dependentRef")),to=Key(D.MapAt(edge,"dependsOnRef"));List<string> found;
                if(!counts.ContainsKey(from))counts[from]=0;
                if(!counts.ContainsKey(to))counts[to]=0;
                if(!successors.TryGetValue(from,out found)){found=new List<string>();successors[from]=found;}
                found.Add(to);counts[to]++;
            }
            var open=new Queue<string>(counts.Where(kv=>kv.Value==0).Select(kv=>kv.Key));int count=0;
            while(open.Count>0){string key=open.Dequeue();List<string> next;count++;
                if(successors.TryGetValue(key,out next))foreach(string child in next)if(--counts[child]==0)open.Enqueue(child);
            }
            return count!=counts.Count;
        }
        internal Map Query(Map args,string op){
            string scope=D.Text(args,"scope");
            if(op=="rebuild")return D.Obj("projectId",ProjectId,"knowledgeSequence",core.store.Sequence,"complete",true,"items",new Map[0],
                "reasonCodes",new string[0],"nextOffset",null,"policyVersion",DependencyPolicy,"nodeCount",nodes.Count,"edgeCount",forward.Values.Sum(x=>x.Count));
            bool backwards=op=="affected"||D.Text(args,"direction")=="reverse",closure=op=="closure"||op=="validate";
            bool historical=closure&&D.Text(args,"purpose")=="historical",current=closure&&!historical;
            int depth=op=="direct"?1:D.Int(args,"maxDepth")<0?32:(int)D.Int(args,"maxDepth");
            int budget=D.Int(args,"maxNodes")<0?2048:(int)D.Int(args,"maxNodes");
            var requested=D.Strings(args,"edgeKinds");
            var seeds=(op=="affected"?D.Maps(args,"changedRefs"):new[]{D.MapAt(args,"recordRef")}).Select(x=>Seed(x,scope)).ToArray();
            if(op=="affected")seeds=seeds.Concat(seeds.SelectMany(Subscriptions)).GroupBy(Key).Select(g=>g.First()).ToArray();
            var reasons=new SortedSet<string>(StringComparer.Ordinal);var visited=new Dictionary<string,Map>(StringComparer.Ordinal);
            var paths=new Dictionary<string,Map[]>(StringComparer.Ordinal);var edges=new List<Map>();
            var queue=new Queue<Tuple<Map,int,bool>>();
            foreach(var root in seeds){queue.Enqueue(Tuple.Create(root,0,true));paths[Key(root)]=new Map[0];}
            while(queue.Count>0){
                var entry=queue.Dequeue();var node=entry.Item1;string key=Key(node),gap;
                if(visited.ContainsKey(key))continue;
                if(visited.Count==budget){reasons.Add("max_nodes");break;}
                visited.Add(key,node);
                if(current&&gaps.TryGetValue(key,out gap))reasons.Add(gap);
                if(D.Text(node,"resolutionStatus")!="resolved")reasons.Add(D.Text(node,"resolutionStatus"));
                if(!entry.Item3)continue;
                var adjacent=From(backwards?reverse:forward,key).Where(edge=>
                    (requested.Length==0||requested.Contains(D.Text(edge,"edgeKind")))&&(!current||Propagates(edge)||D.Text(edge,"edgeKind")=="anchor")&&
                    (!historical||D.Text(D.MapAt(edge,"dependsOnRef"),"kind")!="selector"&&D.Text(edge,"edgeKind")!="association")&&(op!="affected"||Propagates(edge))).ToArray();
                if(entry.Item2>=depth){if(op!="direct"&&adjacent.Any(x=>!visited.ContainsKey(Key(D.MapAt(x,backwards?"dependentRef":"dependsOnRef")))))reasons.Add("max_depth");continue;}
                foreach(var edge in adjacent){
                    var other=D.MapAt(edge,backwards?"dependentRef":"dependsOnRef");string next=Key(other);
                    if(!InScope(other,scope)){if(closure)reasons.Add("out_of_scope");continue;}
                    edges.Add(edge);
                    if(D.Text(edge,"resolutionStatus")!="resolved")reasons.Add(D.Text(edge,"resolutionStatus"));
                    if(!paths.ContainsKey(next)){paths.Add(next,paths[key].Concat(new[]{edge}).ToArray());
                        queue.Enqueue(Tuple.Create(other,entry.Item2+1,!current||D.Text(edge,"edgeKind")!="anchor"||Propagates(edge)));}
                }
            }
            if(HasHardCycle(edges))reasons.Add("hard_dependency_cycle");
            var sorted=Set(edges);int offset=D.Int(args,"offset")<0?0:(int)D.Int(args,"offset"),limit=D.Int(args,"limit")<0?100:(int)D.Int(args,"limit");
            var inputs=current?Set(visited.Values.Where(n=>D.Text(n,"kind")=="selector").Select(Selected)):new Map[0];
            foreach(var input in inputs.Where(i=>D.Text(i,"status")!="resolved"))reasons.Add(D.Text(input,"status"));
            var result=D.Obj("projectId",ProjectId,"knowledgeSequence",core.store.Sequence,"complete",reasons.Count==0,"items",sorted.Skip(offset).Take(limit).ToArray(),
                "reasonCodes",reasons.ToArray(),"nextOffset",offset+limit<sorted.Length?(object)(offset+limit):null,"policyVersion",DependencyPolicy,
                "nodeCount",visited.Count,"edgeCount",sorted.Length,"sourceReadCount",sourceReads);
            if(closure){
                var manifest=D.Obj("roots",Set(seeds),"nodes",Set(visited.Values),"edges",sorted,"selections",inputs,"policyVersion",DependencyPolicy);
                if(current){
                    string eligibility=Eligibility(seeds.Single());
                    manifest.Add("rootEligibility",eligibility);result.Add("eligibility",eligibility);
                    if(reasons.Count==0&&eligibility=="unavailable")reasons.Add("unavailable");
                    result["complete"]=reasons.Count==0;result["reasonCodes"]=reasons.ToArray();
                }
                result.Add("manifest",manifest);
                if(reasons.Count==0)result.Add(historical?"historicalClosureFingerprint":"dependencyClosureFingerprint",
                    D.Id(historical?"NRTS.HistoricalDependencyClosure/1":"NRTS.DependencyClosure/1",manifest));
            }
            if(op=="affected"){
                result.Add("paths",Set(visited.Values.Where(n=>paths[Key(n)].Length>0).Select(n=>D.Obj("recordRef",n,"path",paths[Key(n)]))));
                result.Add("checkedRootKeys",seeds.Select(Key).Where(visited.ContainsKey).Distinct(StringComparer.Ordinal).ToArray());
            }
            return result;
        }
    }
}
}
