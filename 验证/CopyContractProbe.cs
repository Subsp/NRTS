using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace LayerDesk {
internal static class CopyContractProbe {
    static void Check(bool condition,string message){if(!condition)throw new InvalidDataException(message);}
    static Dictionary<string,object> Note(string text,string kind,string excerpt){
        var evidence=new Dictionary<string,object>{{"owner","root"},{"doc","A.txt"},{"location","第2-2行"},{"text",excerpt},{"sha256","1234"}};
        var note=new Dictionary<string,object>{{"reason",text},{"evidence",new[]{evidence}},{"candidate",new Dictionary<string,object>{{"name","端口 A"}}}};
        if(kind!=null){note.Add("category",kind);note.Add("issueCode","pin.definition");}
        return Project.Decode<Dictionary<string,object>>(Project.Json(note));
    }
    static string SaveArchive(string dir,Dictionary<string,object> record,string prior=null){
        Directory.CreateDirectory(dir);var file=Path.Combine(dir,"待语义复核.json");
        File.WriteAllText(file,Project.Json(new{refinementVersion=1,scope="root",dimension="电子",selectionRows=new object[0],deferred=new[]{record},previousArchive=prior}));
        File.WriteAllText(Path.Combine(dir,"来源清单.json"),Project.Json(new{projectId="project",scope="root"}));
        return file;
    }
    static LayerReview Open(string file,out ReviewNote note){
        var plan=RefinementArchive.Read(file);note=plan.DeferredNotes().Single();
        return LayerReview.ReconcileNotes(LayerReview.StatePath(file),new List<ReviewNote>{note},plan);
    }
    static void Review(string root){
        const string quote="J1  3V±5%";
        var raw=Note("旧冲突说明",null,quote);
        var old=SaveArchive(Path.Combine(root,"取证-old"),raw);
        var state=LayerReview.StatePath(old);var originalKey=LayerReview.NoteId(Project.Json(raw));
        LayerReview.Decide(state,new[]{originalKey},"排除","只适用于样机");
        var current=SaveArchive(Path.Combine(root,"取证-new"),Note("引脚定义彼此互斥","conflict",quote),old);
        ReviewNote first;
        var review=Open(current,out first);
        Check(first.conflict&&review.excluded[first.key]=="只适用于样机","old archive exclusion was lost");
        Check(first.proofs.Single().text==quote&&first.proofs.Single().location=="第2-2行","raw evidence changed");
        SaveArchive(Path.GetDirectoryName(current),Note("同一位置有两种引脚定义","conflict",quote),old);
        ReviewNote second;Check(!Open(current,out second).Eligible(first.key)&&first.key==second.key,"rewording lost exclusion");
        LayerReview.Decide(LayerReview.StatePath(current),new[]{second.key},"恢复","重新考虑");
        Check(Open(current,out second).Eligible(first.key),"restore undone on reopen");
        SaveArchive(Path.GetDirectoryName(current),Note("引脚定义彼此互斥","conflict","J1  5V"),old);
        Check(Open(current,out second).Eligible(second.key)&&second.key!=first.key,"revised evidence inherited exclusion");
        var plain=new ReviewNote(Note("未发现冲突","unresolved",quote),"root","电子");
        Check(!plain.conflict&&new ReviewNote(raw,"root","电子").conflict,"classification depends on display wording");
        Check(new ReviewNote(raw,"sub","电子").key!=new ReviewNote(raw,"root","电子").key,"scope collision");
        var oldProof=new Dictionary<string,object>{{"id","ref-old"},{"read_id","session-1"},{"sourceId","T3"},{"doc","A.txt"},{"owner","root"},{"location","第2-2行"},{"text",quote},{"sha256","1234"}};
        var newProof=new Dictionary<string,object>(oldProof);newProof["id"]="ref-new";newProof["read_id"]="session-2";newProof["sourceId"]="T1";
        Func<Dictionary<string,object>,bool,ReviewNote> fromReport=(proof,expanded)=>{
            string id=(string)proof["id"];
            var entry=new Dictionary<string,object>{{"candidate",new Dictionary<string,object>{{"name","端口 A"},{"evidence",new[]{id}},{"nameEvidence",id}}},{"reason","证据不足"}};
            if(expanded)entry["evidence"]=new[]{proof};
            var report=new RefinementPlan{scope="root",dimension="电子",evidence=new List<Dictionary<string,object>>{proof},
                deferred=new List<Dictionary<string,object>>{Project.Decode<Dictionary<string,object>>(Project.Json(entry))}};
            return report.DeferredNotes().Single();
        };
        Check(fromReport(oldProof,false).key==fromReport(newProof,true).key,"per-run evidence references changed identity");
        newProof["sha256"]="different";
        Check(fromReport(oldProof,false).key!=fromReport(newProof,true).key,"changed source failed to invalidate identity");
        var loaded=Open(old,out second);
        Check(loaded.excluded[second.key]=="只适用于样机"&&loaded.legacyNoteIds[originalKey]==second.key,"same-archive migration");
        LayerReview.Decide(state,new[]{second.key},"恢复","撤回");
        Check(Open(old,out second).Eligible(second.key)&&LayerReview.Read(state).history.Any(h=>h.key==originalKey),"lost audit or repeated exclusion");
        Console.WriteLine("PASS category override, original exclusion, rewritten reason, changed evidence, scope, restore, exact quote and locator");
    }
    static void Range(string name,string unit){
        var doc=new SourceDocument{FileName=name,Pages=Enumerable.Repeat("J1  3V±5%",15).ToArray()};
        Check(doc.Locator==unit&&doc.Excerpts("1,3-5","").Keys.SequenceEqual(new[]{1,3,4,5}),"valid source range");
        foreach(var spec in new[]{"4-2","0","16","1-13","1-12,15","1-999999999999999999999","x"}){
            try{doc.Excerpts(spec,"");}catch(InvalidDataException ex){Check(ex.Message.Contains(unit),spec+" wrong unit");continue;}
            throw new Exception("accepted "+spec);
        }
        Console.WriteLine("PASS ranges and displayed units for "+name);
    }
    public static void Main(string[] args){Review(args[0]);Range("note.txt","段");Range("guide.pdf","页");}
}
}
