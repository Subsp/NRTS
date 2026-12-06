using System;
using System.Collections.Generic;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed class KnowledgeDependencies {
    readonly List<Map> edges=new List<Map>();
    readonly Dictionary<string,string> types=new Dictionary<string,string>(StringComparer.Ordinal);
    readonly Dictionary<string,List<Map>> reverse,forward;
    readonly HashSet<string> invalidated=new HashSet<string>(StringComparer.Ordinal);
    internal KnowledgeDependencies(KnowledgeStore store){
        foreach(var record in store.Records){
            string id=D.Text(record,"id"),type=D.Text(record,"type");
            var data=D.MapAt(record,"data");
            types.Add(id,type);
            switch(type){
                case "ClaimRevision":
                    foreach(var link in D.Maps(data,"evidenceLinks"))Add("claim_depends_on_evidence",id,D.Text(link,"evidenceId"));
                    foreach(string refId in D.Strings(data,"premiseClaimRevisions"))Add("claim_depends_on_claim",id,refId);
                    foreach(var premise in D.Maps(data,"premiseClaimRevisionRefs"))Add("claim_depends_on_claim",id,D.Text(premise,"id"));
                    break;
                case "EvidenceVerification":
                    Add("verification_depends_on_evidence",id,D.Text(data,"evidenceId"));
                    foreach(var basis in D.Maps(data,"basisRefs").Where(x=>D.Text(x,"kind")=="evidence_read_event"))
                        Add("verification_depends_on_read",id,D.Text(basis,"id"));
                    break;
                case "ClaimAssessment":
                    Add("assessment_depends_on_revision",id,D.Text(data,"claimRevisionId"));
                    foreach(var finding in D.Int(data,"schemaVersion")==2?D.Maps(data,"findings"):Enumerable.Empty<Map>()){
                        foreach(var used in D.Maps(finding,"verificationRefs"))Add("assessment_depends_on_verification",id,D.Text(used,"verificationId"));
                        foreach(var premise in D.Maps(finding,"premiseRefs"))
                            foreach(string basis in D.Strings(premise,"assessmentRefs"))Add("assessment_depends_on_assessment",id,basis);
                    }
                    break;
                case "Candidate":
                    foreach(string refId in D.Strings(data,"claimRevisionRefs"))Add("candidate_depends_on_claim",id,refId);
                    foreach(string refId in D.Strings(data,"evidenceRefs"))Add("candidate_depends_on_evidence",id,refId);
                    Add("candidate_depends_on_project_revision",id,"project:"+D.Text(data,"baseProjectRevision"));
                    break;
                case "Decision":Add("decision_depends_on_candidate",id,D.Text(data,"targetRef"));break;
            }
        }
        foreach(var record in store.Of("hypotheses")){
            string id=D.Text(record,"id");var data=D.MapAt(record,"data");
            var last=Events(store,id,"hypothesis_update").LastOrDefault();
            var current=last??data;
            foreach(var e in D.Strings(current,"supportingEvidence").Concat(D.Strings(current,"contradictingEvidence")).Distinct())
                Add("hypothesis_depends_on_evidence",id,e);
        }
        edges.Sort((a,b)=>StringComparer.Ordinal.Compare(D.Json(a),D.Json(b)));
        reverse=edges.GroupBy(e=>D.Text(e,"sourceRef")).ToDictionary(g=>g.Key,g=>g.ToList(),StringComparer.Ordinal);
        forward=edges.GroupBy(e=>D.Text(e,"dependingRef")).ToDictionary(g=>g.Key,g=>g.ToList(),StringComparer.Ordinal);
        foreach(var change in store.Events.SelectMany(e=>D.Maps(e,"changes"))){
            string kind=D.Text(change,"kind");
            if(kind=="source_changed"||kind=="claim_superseded")
                foreach(var refId in Walk(D.Text(change,"subjectRef"),true).Select(e=>D.Text(e,"dependingRef"))
                    .Concat(new[]{D.Text(change,"subjectRef")}))invalidated.Add(refId);
        }
    }
    void Add(string kind,string dependent,string source){edges.Add(D.Obj("kind",kind,"dependingRef",dependent,"sourceRef",source));}
    internal static IEnumerable<Map> Events(KnowledgeStore store,string id,string kind){
        return store.Events.SelectMany(e=>D.Maps(e,"changes")).Where(c=>D.Text(c,"kind")==kind&&D.Text(c,"subjectRef")==id);
    }
    internal IEnumerable<Map> Walk(string start,bool affected){
        var index=affected?reverse:forward;
        string next=affected?"dependingRef":"sourceRef";
        var visited=new HashSet<string>(StringComparer.Ordinal);
        var queue=new Queue<string>();queue.Enqueue(start);
        while(queue.Count>0){
            string id=queue.Dequeue();
            List<Map> links;
            if(!visited.Add(id)||!index.TryGetValue(id,out links))continue;
            foreach(var link in links){yield return link;queue.Enqueue(D.Text(link,next));}
        }
    }
    internal string Status(string id,string currentProject){
        if(invalidated.Contains(id))return Kind(id)=="Candidate"?"stale":
            Kind(id)=="Decision"?"blocked":"needs_revalidation";
        var nodes=Walk(id,false).Select(m=>D.Text(m,"sourceRef"));
        if(nodes.Any(n=>n.StartsWith("project:",StringComparison.Ordinal)&&n!="project:"+currentProject))
            return Kind(id)=="Candidate"?"stale":"blocked";
        return "current";
    }
    string Kind(string id){string type;return types.TryGetValue(id,out type)?type:null;}
    internal static Map Index(KnowledgeStore store){
        var graph=new KnowledgeDependencies(store);
        return D.Obj("schemaVersion",1,"knowledgeSequence",store.Sequence,"edges",graph.edges.ToArray(),
            "invalidated",graph.invalidated.OrderBy(x=>x,StringComparer.Ordinal).ToArray());
    }
}
}
