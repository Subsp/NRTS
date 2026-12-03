using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace LayerDesk {
internal sealed partial class LayerReview {
    // This is only a location for an unresolved observation, never a topology adoption.
    public Dictionary<string,string> noteTargets=new Dictionary<string,string>();
}
public partial class Project {
    internal void AssociateReviewNote(string key,string node){
        if(!canvasProjection||!Items.ContainsKey(node))return;
        AssociateElement(new CanvasElementRef("node",node,node),new RefinementRow{key=key});
    }
}
public partial class MainForm {
    List<ReviewNote> GraphNotes(){
        var work=CurrentWorkspace();List<ReviewNote> notes;
        return work!=null&&work.Notes.TryGetValue(canvas.Mode,out notes)?notes:new List<ReviewNote>();
    }
    string GraphNoteFile(){
        var work=CurrentWorkspace();string file;
        return work!=null&&work.NoteFiles.TryGetValue(canvas.Mode,out file)?file:null;
    }
    LayerReview GraphNoteReview(){string file=GraphNoteFile();return file==null?new LayerReview():LayerReview.Read(file);}
    string GraphNoteState(string key){
        if(!GraphNotes().Any(n=>n.key==key))return null;
        return GraphNoteReview().excluded.ContainsKey(key)?GraphDraft.Excluded:GraphDraft.Recheck;
    }
    bool GraphNoteLocated(string key){
        string id;var review=GraphNoteReview();
        return review.noteTargets!=null&&review.noteTargets.TryGetValue(key,out id)&&model.Items.ContainsKey(id)&&
            (id==canvas.Scope||model.Items[id].Parent==canvas.Scope);
    }
    IEnumerable<ReviewNote> GraphNotesForNode(string node){
        var review=GraphNoteReview();
        return GraphNotes().Where(n=>review.noteTargets!=null&&review.noteTargets.ContainsKey(n.key)&&review.noteTargets[n.key]==node&&!review.excluded.ContainsKey(n.key)).ToList();
    }
    void AssignGraphNote(string key,string target){
        string file=GraphNoteFile();Project.Check(file!=null&&GraphNotes().Any(n=>n.key==key),"这条待核内容已不在当前建议中。");
        Project.Check(model.Items.ContainsKey(target)&&model.Below(target,canvas.Scope),"请选择当前对象范围内的工程对象。");
        LayerReview.Edit(file,review=>{
            if(review.noteTargets==null)review.noteTargets=new Dictionary<string,string>();
            review.noteTargets[key]=target;
            review.history.Add(new DecisionChange{utc=DateTime.UtcNow.ToString("o"),key=key,action="定位",reason="关联工程对象 "+target});
        });
        SetStatus("已把待核内容标在对象上。定位不会自动确认关系。");
    }
    void AttachGraphNotes(Project target){
        if(CurrentDraft()==null)return;var review=GraphNoteReview();
        foreach(var note in GraphNotes()){
            string node;if(!review.excluded.ContainsKey(note.key)&&review.noteTargets!=null&&review.noteTargets.TryGetValue(note.key,out node))target.AssociateReviewNote(note.key,node);
        }
    }
    bool ShowGraphNote(string key){
        var note=GraphNotes().FirstOrDefault(n=>n.key==key);
        if(note==null){graphSelectedKey=null;return false;}
        canvas.HighlightedSuggestionKeys.Clear();canvas.Invalidate();
        info.SuspendLayout();
        try{
            while(info.Controls.Count>0){var child=info.Controls[0];tips.SetToolTip(child,null);info.Controls.Remove(child);child.Dispose();}
            InfoText(note.conflict?"来源有冲突":"尚需核对",28,true);InfoText(note.caption,70,true);
            if(graphError!=null)InfoText(graphError,60,true);
            if(graphPickingDraft==CurrentDraft()&&graphPickKind=="note"){
                InfoText("点击图中与这条内容有关的对象。",48,true);InfoBtn("取消选择",()=>{CancelGraphPick();ShowGraphSelection();});return true;
            }
            string target;var state=GraphNoteReview();
            if(state.noteTargets!=null&&state.noteTargets.TryGetValue(key,out target)&&model.Items.ContainsKey(target)){
                InfoText("关联对象："+model.ObjectPath(target),44);
                InfoBtn("定位到图中",()=>{canvas.FocusElement(new CanvasElementRef("node",target,target));});
            }
            InfoBtn("选择关联对象",()=>StartGraphObjectPick(key,"note",false));
            if(note.detail!=note.caption)InfoBtn("查看问题详情",()=>TextDialog("问题详情",note.detail,false,null));
            foreach(var proof in note.proofs.Take(3)){
                var p=proof;InfoBtn(Path.GetFileName(p.doc)+" · "+p.location,()=>OpenGraphProof(p));
            }
            if(note.proofs.Count>0){
                var sources=new RefinementRow{evidence=note.proofs};
                if(note.proofs.Count>3)InfoBtn("查看全部出处",()=>ShowGraphSources(sources));
                InfoBtn("修正来源资料…",()=>ChooseGraphSourceEdit(sources));
            }else InfoText("没有可定位的来源。可先关联对象，再从该对象的资料中核对。",68);
            bool excluded=state.excluded.ContainsKey(key);
            InfoBtn(excluded?"恢复此项":"暂不处理",()=>GraphAction(()=>{
                LayerReview.Decide(GraphNoteFile(),new[]{key},excluded?"恢复":"排除",excluded?"重新检查该项":"在主拓扑暂不处理该项");
            }));
            return true;
        }finally{info.ResumeLayout(true);}
    }
}
}
