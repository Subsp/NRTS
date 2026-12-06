using System;
using System.Collections.Generic;
using System.Linq;
using Map=System.Collections.Generic.Dictionary<string,object>;
using D=LayerDesk.KnowledgeData;

namespace LayerDesk {
internal sealed partial class KnowledgeCore {
    sealed class AssessmentInputs {
        internal Map[] Evidence,Premises;
        internal string EvidenceFingerprint{get{return D.Id("EvidenceSet",Evidence);}}
        internal string PremiseFingerprint{get{return D.Id("PremiseSet",Premises);}}
    }
    AssessmentInputs Inputs(Map revision,HashSet<string> path){
        var links=D.Maps(revision,"evidenceLinks").Select(link=>{
            string id=D.Text(link,"evidenceId");
            var e=Get(id,"Evidence");
            var v=Verifications(id).LastOrDefault();
            return D.Obj("evidenceId",id,"role",D.Text(link,"role"),"obligation",D.Text(link,"obligation"),
                "verificationId",D.Get(v,"verificationId"),"verificationHash",v==null?null:D.Hash(v),
                "usable",D.Text(v,"result")=="verified"&&Currentness(e,"")=="current");
        }).ToArray();
        var premises=PremiseIds(revision).Select(id=>{
            var active=Assessments(id).Where(a=>AssessmentCurrent(a,path)).ToArray();
            return D.Obj("claimRevisionId",id,"state",Verdicts(active),
                "assessmentRefs",active.Select(a=>D.Text(a,"assessmentId")).OrderBy(x=>x,StringComparer.Ordinal).ToArray());
        }).ToArray();
        return new AssessmentInputs{Evidence=Set(links),Premises=Set(premises)};
    }
    IEnumerable<Map> Assessments(string revision){
        return store.Of("assessments").Select(Data).Where(a=>D.Text(a,"claimRevisionId")==revision);
    }
    bool AssessmentCurrent(Map a,HashSet<string> path){
        if(!V2(a)||D.Text(a,"policyId")!=ClaimPolicy||D.Int(a,"policyVersion")!=2)return false;
        string rev=D.Text(a,"claimRevisionId");
        if(!path.Add(rev))return false;
        try{
            var r=Get(rev,"ClaimRevision");
            var claim=Get(D.Text(r,"claimId"),"Claim");
            if(D.Text(ClaimHead(D.Text(r,"claimId")),"claimRevisionId")!=rev)return false;
            if(!Object.Equals(D.Get(a,"validatorId"),D.Get(PredicateSpec(D.MapAt(claim,"statement")),"validatorId")))return false;
            var basis=Inputs(r,path);
            return D.Text(a,"evidenceSetFingerprint")==basis.EvidenceFingerprint&&D.Text(a,"premiseSetFingerprint")==basis.PremiseFingerprint;
        }finally{path.Remove(rev);}
    }
    static string Verdicts(IEnumerable<Map> active){
        var v=new HashSet<string>(active.Select(a=>D.Text(a,"verdict")),StringComparer.Ordinal);
        if(v.Contains("supported")&&v.Contains("contradicted"))return "disputed";
        if(v.Contains("supported"))return "supported";
        if(v.Contains("contradicted"))return "contradicted";
        return v.Contains("inconclusive")?"inconclusive":"unassessed";
    }
    string AssessmentState(string rev){
        if(rev.Length==0)return "unassessed";
        var all=Assessments(rev).Where(V2).ToArray();
        var current=all.Where(a=>AssessmentCurrent(a,new HashSet<string>(StringComparer.Ordinal))).ToArray();
        return current.Length==0&&all.Length>0?"stale":Verdicts(current);
    }
    Map AssessmentView(Map value){
        var view=new Map(value);
        view["validity"]=!V2(value)?"legacy_unresolved":AssessmentCurrent(value,new HashSet<string>(StringComparer.Ordinal))?"current":"stale";
        return view;
    }
    Map ValidateV2(Map args,bool write){
        if(write)D.Require(D.Text(args,"assessmentMethod")=="deterministic_rule","assessment.unauthorized",
            "ClaimAssessment is reserved for Core rules. Independent opinions use the isolated review ingress.","assessmentMethod");
        D.Require(!args.ContainsKey("reviewResultRef"),"assessment.unauthorized",
            "The deterministic endpoint does not import caller review results.","reviewResultRef");
        string rev=D.Text(args,"claimRevisionId");
        var r=Get(rev,"ClaimRevision");
        D.Require(V2(r),"evidence.unverified","Legacy revisions are unresolved under the current contract.","claimRevisionId");
        var c=Get(D.Text(r,"claimId"),"Claim");var statement=D.MapAt(c,"statement");
        var rule=PredicateSpec(statement);var scope=D.MapAt(c,"scope");
        var target=D.MapAt(args,"targetScope");
        if(target.Count>0)D.Require(D.Json(target)==D.Json(scope),"scope.invalid","Target scope must equal the fixed claim scope.","targetScope");
        if(write)D.Require(D.Text(ClaimHead(D.Text(c,"claimId")),"claimRevisionId")==rev,"revision.conflict","Review requires the current exact revision.","claimRevisionId");
        var basis=Inputs(r,new HashSet<string>(StringComparer.Ordinal){rev});
        string validator=D.Text(rule,"validatorId");
        var used=new List<Map>();
        var proof=new List<Map>();
        string verdict="inconclusive",reason="Required independent semantic verification is unavailable.";
        if(!basis.Premises.All(p=>D.Text(p,"state")=="supported"))
            reason="At least one exact hard premise lacks a current supported assessment.";
        else if((validator!="native_path/1"&&D.MapAt(statement,"qualifiers").Count>0)
            ||D.Text(D.MapAt(scope,"configuration"),"state")=="known"
            ||D.Maps(scope,"conditions").Any(cn=>D.Text(cn,"state")!="not_applicable"))
            reason="The published deterministic rule does not prove the stated qualifiers, configuration or conditions.";
        else if(validator.Length>0){
            string obligation=D.Strings(rule,"obligations").Single();
            var facts=new List<Map>();
            foreach(var link in basis.Evidence.Where(l=>D.Flag(l,"usable")&&D.Text(l,"obligation")==obligation
                &&(D.Text(l,"role")=="supports"||D.Text(l,"role")=="contradicts"))){
                var e=Get(D.Text(link,"evidenceId"),"Evidence");
                if(D.Text(e,"sourceKind")!="native_fact")continue;
                var package=source.Native(EvidenceDocument(e),EvidenceSha(e));
                string snap=SnapshotId(e),factId=D.Text(D.MapAt(e,"locator"),"factId");
                if(!D.Maps(scope,"designSnapshotRefs").Any(s=>D.Text(s,"id")==snap))continue;
                var f=D.Maps(package,"facts").SingleOrDefault(x=>D.Text(x,"factId")==factId);
                if(f==null||D.Text(f,"validationStatus")!="verified")continue;
                var fact=new Map(f);
                fact.Add("proof",link);fact.Add("snapshotId",snap);
                fact.Add("subjectEntity",D.Maps(package,"entities").SingleOrDefault(x=>D.Text(x,"id")==D.Text(f,"subjectRef")));
                facts.Add(fact);
            }
            verdict=Prove(statement,validator,facts,proof);
            foreach(var f in proof)used.Add(D.MapAt(f,"proof"));
            // A role declared by the caller is not proof. Check the computed relation first.
            reason=verdict=="inconclusive"?"Native facts do not establish the full scoped statement.":
                verdict=="supported"?"Independent native facts establish the scoped statement.":
                "Independent native facts directly disprove the scoped same-net statement.";
        }
        var findings=new[]{
            D.Obj("obligation",D.Strings(rule,"obligations").Single(),"status",verdict=="inconclusive"?"missing":"satisfied",
                "message",reason,"verificationRefs",Set(used),"premiseRefs",basis.Premises,
                "factRefs",proof.Select(f=>D.Obj("kind","native_fact","id",D.Text(f,"factId"),"snapshotId",D.Text(f,"snapshotId"))).ToArray())
        };
        if(!write)return D.Obj("claimRevisionId",rev,"evidenceSetFingerprint",basis.EvidenceFingerprint,
            "premiseSetFingerprint",basis.PremiseFingerprint,"policyId",ClaimPolicy,"validatorId",D.Get(rule,"validatorId"),
            "proofStatus",verdict=="inconclusive"?"incomplete":"complete","findings",findings);
        D.Require(D.Text(args,"policyId")==ClaimPolicy,"assessment.unauthorized","Unknown assessment policy.","policyId");
        foreach(var field in new[]{Tuple.Create("evidenceSetFingerprint",basis.EvidenceFingerprint),Tuple.Create("premiseSetFingerprint",basis.PremiseFingerprint)}){
            string expected=D.Text(args,field.Item1);
            D.Require(expected.Length==0||expected==field.Item2,"revision.conflict","Assessment inputs changed.",""+field.Item1);
        }
        var a=D.Obj("schemaVersion",2,"projectId",project.RootId,"claimRevisionId",rev,"evidenceSetFingerprint",basis.EvidenceFingerprint,
            "premiseSetFingerprint",basis.PremiseFingerprint,"policyId",ClaimPolicy,"policyVersion",2,"validatorId",D.Get(rule,"validatorId"),
            "reviewerRole","deterministic_rule","reviewerPrincipal","nrts.core","method","deterministic_rule","runRef",run,
            "findings",findings,"verdict",verdict,"createdAt",D.Utc());
        string assessment=D.Id("ClaimAssessment",project.RootId,rev,store.Sequence+1,a);
        a.Add("assessmentId",assessment);Add("assessments",assessment,"ClaimAssessment",a);
        return a;
    }
    static string Prove(Map s,string validator,List<Map> facts,List<Map> proof){
        var subject=D.MapAt(s,"subject");var obj=D.MapAt(s,"object");
        string sn=D.Text(subject,"snapshotId"),on=D.Text(obj,"snapshotId");
        string sub=D.Text(subject,"id"),end=D.Text(obj,"id");
        var scoped=facts.Where(f=>D.Text(f,"snapshotId")==sn).GroupBy(f=>D.Text(f,"factId")).Select(g=>g.First()).ToArray();
        if(validator=="native_parent/1"&&sn==on){
            var f=scoped.FirstOrDefault(x=>D.Text(x,"predicate")=="nativeMemberParent"&&D.Text(x,"subjectRef")==sub&&D.Text(x,"objectRef")==end
                ||D.Text(x,"predicate")=="componentOwnsPad"&&D.Text(x,"subjectRef")==end&&D.Text(x,"objectRef")==sub);
            if(f!=null){proof.Add(f);return "supported";}
        }else if(validator=="native_label/1"){
            var member=scoped.FirstOrDefault(x=>D.Text(x,"predicate")=="memberBelongsToArtifactSnapshot"&&D.Text(x,"subjectRef")==sub);
            var entity=D.MapAt(member,"subjectEntity");
            if(member!=null&&D.Maps(entity,"titleSources").Any()&&D.Text(entity,"title")==D.Text(obj,"value")){
                proof.Add(member);return "supported";
            }
        }else if(sn==on&&sn.Length>0&&(validator=="native_same_net/1"||validator=="native_path/1")){
            var pads=scoped.Where(x=>D.Text(x,"predicate")=="padOnNet").ToArray();
            var a=pads.Where(p=>D.Text(p,"subjectRef")==sub).ToArray();var b=pads.Where(p=>D.Text(p,"subjectRef")==end).ToArray();
            if(a.Length!=1||b.Length!=1||D.Text(a[0],"nativeMemberRef")!=D.Text(b[0],"nativeMemberRef"))return "inconclusive";
            string left=D.Text(a[0],"objectRef"),right=D.Text(b[0],"objectRef");
            if(validator=="native_same_net/1"){proof.Add(a[0]);proof.Add(b[0]);return left==right?"supported":"contradicted";}
            string board=D.Text(a[0],"nativeMemberRef");
            var owners=scoped.Where(f=>D.Text(f,"predicate")=="componentOwnsPad"&&D.Text(f,"nativeMemberRef")==board).ToArray();
            var via=D.Maps(D.MapAt(s,"qualifiers"),"via").ToArray();
            var segments=D.Strings(D.MapAt(s,"qualifiers"),"segmentNetIds");
            if(via.Length==0||segments.Length!=via.Length+1||segments[0]!=left||segments[segments.Length-1]!=right)return "inconclusive";
            var derived=new List<Map>{a[0],b[0]};
            for(int i=0;i<via.Length;i++){
                if(D.Text(via[i],"snapshotId")!=sn||segments[i]==segments[i+1])return "inconclusive";
                string component=D.Text(via[i],"id");
                foreach(string net in new[]{segments[i],segments[i+1]}){
                    var pairs=(from own in owners where D.Text(own,"subjectRef")==component
                        from pad in pads where D.Text(pad,"subjectRef")==D.Text(own,"objectRef")&&D.Text(pad,"objectRef")==net
                        &&D.Text(pad,"nativeMemberRef")==board select new[]{own,pad}).ToArray();
                    if(pairs.Length!=1)return "inconclusive";
                    derived.AddRange(pairs[0]);
                }
            }
            proof.AddRange(derived.GroupBy(x=>D.Text(x,"factId")).Select(g=>g.First()));return "supported";
        }
        return "inconclusive";
    }
}
}
