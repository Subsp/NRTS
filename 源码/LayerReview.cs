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
    public ReviewNote(string text){caption=detail=text;key=LayerReview.NoteId(text);}
    public ReviewNote(Dictionary<string,object> entry){
        object value;var issues=entry.TryGetValue("issues",out value)&&value is System.Collections.IEnumerable?
            ((System.Collections.IEnumerable)value).Cast<object>().Select(Convert.ToString).ToList():new List<string>();
        var candidate=entry.TryGetValue("candidate",out value)?value as Dictionary<string,object>:null;
        string name=candidate!=null&&candidate.TryGetValue("name",out value)?Convert.ToString(value):null;
        string reason=entry.TryGetValue("reason",out value)?Convert.ToString(value):null;
        conflict=issues.Concat(new[]{reason??""}).Any(s=>s.Contains("冲突"));
        caption=String.Join(" · ",new[]{name,issues.FirstOrDefault()??reason??"证据待核"}.Where(s=>!String.IsNullOrWhiteSpace(s)));
        detail=String.Join(Environment.NewLine,new[]{name,reason}.Concat(issues).Where(s=>!String.IsNullOrWhiteSpace(s)).Distinct());
        var source=entry.ContainsKey("evidence")?entry:candidate;
        if(source!=null&&source.TryGetValue("evidence",out value)&&value is System.Collections.IEnumerable)
            foreach(var p in ((System.Collections.IEnumerable)value).OfType<Dictionary<string,object>>())
                if(p.ContainsKey("doc")&&p.ContainsKey("location")&&p.ContainsKey("owner"))proofs.Add(Project.Decode<RefinementProof>(Project.Json(p)));
        key=LayerReview.NoteId(Project.Json(entry));
    }
}
internal sealed partial class LayerReview {
    public Dictionary<string,string> excluded=new Dictionary<string,string>();
    public List<string> accepted=new List<string>();
    internal static LayerReview Read(string file){
        return File.Exists(file)?Project.Decode<LayerReview>(File.ReadAllText(file)):new LayerReview();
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
