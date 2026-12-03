using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace LayerDesk {
internal sealed class AdoptionResult {
    public string key,status,modelId;
    internal void Set(string id,bool added,bool updated){modelId=id;status=added?"新增":updated?"更新":"相同";}
}
internal sealed partial class LayerReview {
    public Dictionary<string,AdoptionResult> applied=new Dictionary<string,AdoptionResult>();
    internal static List<AdoptionResult> Adopt(string file,Project project,RefinementPlan plan,string[] keys){
        return Locked(file,()=>{
            VerifySelection(file,keys);
            var changes=project.ApplyWithResults(plan,keys);
            Edit(file,s=>{
                foreach(var entry in changes){
                    s.applied[entry.key]=entry;
                    if(!s.accepted.Contains(entry.key))s.accepted.Add(entry.key);
                    s.history.Add(new DecisionChange{utc=DateTime.UtcNow.ToString("o"),key=entry.key,action="采纳",reason=entry.status+" · "+entry.modelId});
                }
            });return changes;
        });
    }
    internal static T Locked<T>(string file,Func<T> action){
        string key=NoteId(Path.GetFullPath(file).ToUpperInvariant());
        using(var mutex=new System.Threading.Mutex(false,@"Local\NRTS-Review-"+key)){
            bool held=false;try{
                try{held=mutex.WaitOne(TimeSpan.FromSeconds(15));}catch(System.Threading.AbandonedMutexException){held=true;}
                Project.Check(held,"其他窗口正在保存复核决定，请稍后重试。");return action();
            }finally{if(held)mutex.ReleaseMutex();}
        }
    }

    public List<DecisionChange> history=new List<DecisionChange>();
    internal static string StatePath(string archive){return Path.Combine(Path.GetDirectoryName(archive),"复核状态.json");}
    internal bool Eligible(string key){return !excluded.ContainsKey(key);}
    internal string Caption(string key){
        return !Eligible(key)?"已排除 · ":accepted.Contains(key)?"已采纳 · ":"";
    }
    internal static LayerReview Decide(string path,IEnumerable<string> keys,string action,string reason){
        return Edit(path,state=>{
            foreach(var key in keys.Distinct().OrderBy(x=>x,StringComparer.Ordinal)){
                if(action=="恢复"){if(!state.excluded.Remove(key))continue;}
                else if(action=="排除"){if(!state.Eligible(key)&&state.excluded[key]==reason)continue;state.excluded[key]=reason;}
                else if(action=="采纳"){
                    if(state.accepted.Contains(key))continue;
                    Project.Check(state.Eligible(key),"候选已由另一窗口排除："+key);state.accepted.Add(key);
                }else throw new ArgumentException("未知复核决定");
                state.history.Add(new DecisionChange{utc=DateTime.UtcNow.ToString("o"),key=key,action=action,reason=reason});
            }
        });
    }
    internal static void VerifySelection(string path,IEnumerable<string> keys){
        var state=Read(path);foreach(var key in keys)
            Project.Check(state.Eligible(key),"候选已排除，请先显式恢复："+key);
    }
}
internal sealed class DecisionChange {public string utc,key,action,reason;}
}
