using System;
using System.Collections.Generic;
using System.Linq;
namespace LayerDesk {
public partial class Project {
    internal static bool UpsertSketch(List<Dictionary<string,object>> records,RefinementRow incoming){
        var saved=records.SingleOrDefault(x=>Field(x,"scope")==incoming.scope&&Field(x,"key")==incoming.key);
        var next=Raw(incoming);
        next["leftOccurrence"]=Raw(ViewOccurrence.From(incoming,true));
        next["rightOccurrence"]=Raw(ViewOccurrence.From(incoming,false));
        if(saved==null){records.Add(next);return true;}
        foreach(string field in new[]{"dimension","left","right","direction","name","condition"})
            Check(Field(saved,field)==Field(next,field),"示意标识对应不同关系，请复核："+incoming.key);
        var active=Entries(saved,"evidence");bool changed=false;
        foreach(string side in new[]{"left","right"}){
            string field=side+"Mention";object before,after;
            saved.TryGetValue(field,out before);next.TryGetValue(field,out after);
            Check(before==null&&after==null||before!=null&&after!=null&&Field((Dictionary<string,object>)before,"id")==Field((Dictionary<string,object>)after,"id"),
                "同一示意关系的端点提及标识已变更。");
            if(after!=null&&Json(before)!=Json(after)){saved[field]=after;changed=true;}
            field=side+"Occurrence";
            if(next.TryGetValue(field,out after)&&after!=null&&(!saved.TryGetValue(field,out before)||Json(before)!=Json(after))){saved[field]=after;changed=true;}
            field=side+"Id";
            if(Field(saved,field)!=Field(next,field)){saved[field]=Field(next,field);changed=true;}
            field=side+"IdentityMode";
            if(Field(saved,field)!=Field(next,field)){saved[field]=Field(next,field);changed=true;}
        }
        foreach(var group in incoming.evidence.GroupBy(p=>p.owner+"\n"+p.doc)){
            var fresh=group.First();
            Check(group.All(p=>p.sha256==fresh.sha256),"同一关系包含同一原件的多个版本。");
            var old=active.Where(p=>Field(p,"owner")==fresh.owner&&Field(p,"doc")==fresh.doc&&Field(p,"sha256")!=fresh.sha256).ToList();
            foreach(var entry in old){Entries(saved,"evidenceHistory").Add(entry);active.Remove(entry);changed=true;}
            foreach(var proof in group){
                var data=Raw(proof);
                if(!active.Any(x=>Json(Decode<RefinementProof>(Json(x)))==Json(proof))){active.Add(data);changed=true;}
            }
        }
        if(incoming.semanticReview!=null&&(!saved.ContainsKey("semanticReview")||Json(saved["semanticReview"])!=Json(incoming.semanticReview))){
            if(saved.ContainsKey("semanticReview")&&saved["semanticReview"]!=null)Entries(saved,"semanticHistory").Add(Raw(saved["semanticReview"]));
            saved["semanticReview"]=Raw(incoming.semanticReview);changed=true;
        }
        return changed;
    }
}
}
