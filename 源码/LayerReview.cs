using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;

namespace LayerDesk {
internal sealed class ReviewNote {
    public string key,caption,detail;public bool conflict;
    public List<RefinementProof> proofs=new List<RefinementProof>();
    public string legacyKey, factKey, issueCode;
    static string Field(Dictionary<string,object> row,string name){
        object value;return row!=null&&row.TryGetValue(name,out value)?value as string:null;
    }
    public ReviewNote(string text){caption=detail=text;key=factKey=legacyKey=LayerReview.NoteId(text);}
    static Dictionary<string,object> ResolveProof(object value,Dictionary<string,Dictionary<string,object>> catalog){
        var record=value as Dictionary<string,object>;
        if(record!=null)return record;
        return value is string&&catalog!=null&&catalog.TryGetValue((string)value,out record)?record:null;
    }
    static object ProofFacts(Dictionary<string,object> record){
        var result=new SortedDictionary<string,object>(StringComparer.Ordinal);
        foreach(var pair in record){
            if(pair.Key=="read_id"||pair.Key=="id"||pair.Key=="sourceId"||pair.Key=="anchor")continue;
            if(pair.Key=="versionScope"&&pair.Value is Dictionary<string,object>)result[pair.Key]=ProofFacts((Dictionary<string,object>)pair.Value);
            else if(pair.Key=="roles"&&pair.Value is System.Collections.IEnumerable)
                result[pair.Key]=((System.Collections.IEnumerable)pair.Value).Cast<object>().Select(Convert.ToString).OrderBy(x=>x,StringComparer.Ordinal).ToArray();
            else result[pair.Key]=SemanticReview.Canonical(pair.Value);
        }
        return result;
    }
    public ReviewNote(Dictionary<string,object> entry,string scope="",string dimension="",Dictionary<string,Dictionary<string,object>> catalog=null){
        // Preserve the exact historical hash before selecting or sorting fields.
        legacyKey=LayerReview.NoteId(Project.Json(entry));
        object value;
        var issues=entry.TryGetValue("issues",out value)&&value is System.Collections.IEnumerable&&!(value is string)?
            ((System.Collections.IEnumerable)value).Cast<object>().Select(Convert.ToString).ToList():new List<string>();
        var candidate=entry.TryGetValue("candidate",out value)?value as Dictionary<string,object>:null;
        string name=Field(candidate,"name"), reason=Field(entry,"reason"),category=Field(entry,"category");
        conflict=category==null?issues.Concat(new[]{reason??""}).Any(s=>s.Contains("冲突")):category=="conflict";
        caption=String.Join(" · ",new[]{name,issues.FirstOrDefault()??reason??"原文支持还需确认"}.Where(s=>!String.IsNullOrWhiteSpace(s)));
        detail=String.Join(Environment.NewLine,new[]{name,reason}.Concat(issues).Where(s=>!String.IsNullOrWhiteSpace(s)).Distinct());
        var source=entry.ContainsKey("evidence")?entry:candidate;var anchors=new List<string>();
        if(source!=null&&source.TryGetValue("evidence",out value)&&value is System.Collections.IEnumerable&&!(value is string)){
            foreach(var raw in (System.Collections.IEnumerable)value){
                var p=ResolveProof(raw,catalog);
                if(p==null){anchors.Add(Project.Json(raw));continue;}
                anchors.Add(Project.Json(ProofFacts(p)));
                if(p.ContainsKey("doc")&&p.ContainsKey("location")&&p.ContainsKey("owner"))proofs.Add(Project.Decode<RefinementProof>(Project.Json(p)));
            }
        }
        var fact=new SortedDictionary<string,object>(StringComparer.Ordinal);
        fact["scope"]=scope;fact["dimension"]=dimension;
        if(candidate!=null&&candidate.Count>0){
            var fields=new SortedDictionary<string,object>(StringComparer.Ordinal);
            foreach(var pair in candidate){
                if(pair.Key=="evidence")continue;
                if(pair.Key=="nameEvidence"||pair.Key=="leftEvidence"||pair.Key=="rightEvidence"){
                    var refProof=ResolveProof(pair.Value,catalog);fields[pair.Key]=refProof==null?pair.Value:ProofFacts(refProof);
                }else fields[pair.Key]=pair.Value;
            }
            fact["candidate"]=fields;
        }
        if(entry.TryGetValue("subject",out value)&&value!=null)fact["subject"]=value;
        if(anchors.Count>0)fact["evidence"]=anchors.Distinct().OrderBy(v=>v,StringComparer.Ordinal).ToArray();
        // An unanchored observation can describe any issue; never transfer it by category alone.
        issueCode=Field(entry,"issueCode");
        if(fact.Count==2){key=factKey=legacyKey;return;}
        factKey=LayerReview.NoteId(Project.Json(SemanticReview.Canonical(Project.Decode<object>(Project.Json(fact)))));
        key="note-v2-"+LayerReview.NoteId(Project.Json(new[]{factKey,issueCode,conflict?"conflict":"unresolved"})).Substring(5);
    }
    internal static void Disambiguate(IEnumerable<ReviewNote> notes){
        foreach(var group in notes.GroupBy(n=>n.key,StringComparer.Ordinal).Where(g=>g.Count()>1))
            foreach(var note in group)note.key=note.legacyKey;
    }
}
internal sealed partial class LayerReview {
    public Dictionary<string,string> excluded=new Dictionary<string,string>();
    public List<string> accepted=new List<string>();
    internal static LayerReview Read(string file){
        return File.Exists(file)?Project.Decode<LayerReview>(File.ReadAllText(file)):new LayerReview();
    }
    // Keys before migration remain in the decision history. The map also records a migration
    // after a user restores the new key, so reopening the archive cannot reapply an exclusion.
    public Dictionary<string,string> legacyNoteIds=new Dictionary<string,string>();
    static List<ReviewNote> PreviousNotes(RefinementPlan plan,out LayerReview state){
        state=new LayerReview();var result=new List<ReviewNote>();
        string prior=plan.previousArchive;
        if(String.IsNullOrEmpty(prior)||String.IsNullOrEmpty(plan.archiveFolder)||!Path.IsPathRooted(prior))return result;
        try{
            var file=new FileInfo(prior);
            var current=new DirectoryInfo(plan.archiveFolder);var other=file.Directory;
            if(file.Name!="待语义复核.json"||other==null||current.Parent==null||other.Parent==null)return result;
            // Single-object runs are siblings. Layer runs have dim-N folders under sibling 初建-* runs.
            bool related=current.Name.StartsWith("取证-")&&other.Name.StartsWith("取证-")&&Project.Eq(current.Parent.FullName,other.Parent.FullName);
            if(!related&&current.Name.StartsWith("dim-")&&other.Name.StartsWith("dim-")&&current.Parent.Name.StartsWith("初建-")&&other.Parent.Name.StartsWith("初建-")
                &&current.Parent.Parent!=null&&other.Parent.Parent!=null)related=Project.Eq(current.Parent.Parent.FullName,other.Parent.Parent.FullName);
            if(!related||Project.Eq(current.FullName,other.FullName)||!file.Exists)return result;
            Func<DirectoryInfo,RefinementArchive.Catalog> catalog=d=>Project.Decode<RefinementArchive.Catalog>(File.ReadAllText(Path.Combine(d.FullName,"来源清单.json")));
            var a=catalog(current);var b=catalog(other);
            if(a==null||b==null||String.IsNullOrWhiteSpace(a.projectId)||a.projectId!=b.projectId||a.scope!=plan.scope||a.scope!=b.scope)return result;
            state=Read(StatePath(file.FullName));if(state.excluded.Count==0)return result;
            var old=RefinementArchive.Read(file.FullName);if(old.scope!=plan.scope||old.dimension!=plan.dimension)return result;
            result.AddRange(old.DeferredNotes());
            ReviewNote.Disambiguate(result);
        }catch(IOException){return new List<ReviewNote>();}catch(UnauthorizedAccessException){return new List<ReviewNote>();}
         catch(InvalidDataException){return new List<ReviewNote>();}catch(ArgumentException){return new List<ReviewNote>();}catch(InvalidOperationException){return new List<ReviewNote>();}
        return result;
    }
    internal static LayerReview ReconcileNotes(string file,List<ReviewNote> notes,RefinementPlan plan){
        var current=Read(file);if(notes.Count==0)return current;
        var local=notes.Where(n=>n.key!=n.legacyKey&&current.excluded.ContainsKey(n.legacyKey)).ToList();
        LayerReview previous;
        var old=PreviousNotes(plan,out previous).ToLookup(n=>n.factKey);
        var imports=new Dictionary<string,string>();
        foreach(var group in notes.GroupBy(n=>n.factKey).Where(g=>g.Count()==1)){
            var note=group.First();if(current.legacyNoteIds.ContainsKey(note.key)||current.history.Any(h=>h.key==note.key))continue;
            var matches=old[note.factKey].ToList();
            if(matches.Count!=1)continue;
            var prior=matches[0];string reason;
            if(prior.conflict==note.conflict&&(prior.issueCode==null||prior.issueCode==note.issueCode)
                &&(previous.excluded.TryGetValue(prior.key,out reason)||previous.excluded.TryGetValue(prior.legacyKey,out reason)))imports[note.key]=reason;
        }
        if(local.Count==0&&imports.Count==0)return current;
        return Edit(file,s=>{
            foreach(var note in local){
                string reason;if(!s.excluded.TryGetValue(note.legacyKey,out reason))continue;
                s.excluded.Remove(note.legacyKey);s.legacyNoteIds[note.legacyKey]=note.key;
                if(!s.history.Any(h=>h.key==note.key))s.excluded[note.key]=reason;
            }
            foreach(var pair in imports){
                if(s.legacyNoteIds.ContainsKey(pair.Key)||s.history.Any(h=>h.key==pair.Key)||s.excluded.ContainsKey(pair.Key))continue;
                s.excluded[pair.Key]=pair.Value;s.legacyNoteIds[pair.Key]=pair.Key;
                s.history.Add(new DecisionChange{utc=DateTime.UtcNow.ToString("o"),key=pair.Key,action="排除",reason=pair.Value});
            }
        });
    }
    internal static LayerReview Edit(string file,Action<LayerReview> change){
        return Locked(file,()=>EditLocked(file,change));
    }
    static LayerReview EditLocked(string file,Action<LayerReview> change){
        for(int attempt=0;;attempt++){
            string old=File.Exists(file)?File.ReadAllText(file):null;
            var state=old==null?new LayerReview():Project.Decode<LayerReview>(old);
            change(state);
            try{Project.Write(file,Project.Json(state),old);return state;}
            catch(InvalidDataException){if(attempt>=2)throw;}
        }
    }
    internal static string NoteId(string raw){
        using(var hash=SHA256.Create())return "note-"+BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(raw))).Replace("-","");
    }
}
}
