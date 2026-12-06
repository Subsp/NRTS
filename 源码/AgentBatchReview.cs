using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Text;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace LayerDesk {
public sealed class AgentSemanticFinding {
    public string key,verdict,reason,taskDirectory;
    public List<RefinementProof> evidence;
}
internal static class AgentBatchReview {
    static string Flat(string s){return Regex.Replace((s??"").Trim(),@"\s+"," ");}
    static bool Covers(RefinementProof original,RefinementProof fresh){
        return fresh!=null&&!fresh.needsVisualReview&&!String.IsNullOrEmpty(fresh.read_id)&&
            fresh.read_id!=original.read_id&&fresh.owner==original.owner&&fresh.doc==original.doc&&
            fresh.sha256==original.sha256&&fresh.start<=original.start&&fresh.end>=original.end&&
            NativeDesignScope.Same(fresh.designScope,original.designScope)&&
            !String.IsNullOrWhiteSpace(original.text)&&Flat(fresh.text).Contains(Flat(original.text));
    }
    sealed class ReadEvent {
        public string read_id,doc,documentId,tool,sha256,unit,text;public int start,end;
        public NativeDesignRange[] designContexts;
    }
    sealed class TaskRecord {public int protocolVersion;public string taskType;}
    static bool Recorded(RefinementPlan plan,AgentSemanticFinding finding){
        if(String.IsNullOrEmpty(plan.archiveFile)||String.IsNullOrEmpty(plan.archiveSha256))return false;
        try{
            using(var stream=File.OpenRead(plan.archiveFile))
                if(SourceDocument.Hash(stream)!=plan.archiveSha256)return false;
            string folder=Path.Combine(plan.archiveFolder,finding.taskDirectory);
            var task=Project.Decode<TaskRecord>(File.ReadAllText(Path.Combine(folder,"agent-task.json"),Encoding.UTF8));
            if(task==null||task.protocolVersion!=1||task.taskType!="review_semantics")return false;
            var records=Project.Decode<List<AgentSemanticFinding>>(File.ReadAllText(Path.Combine(folder,"核验结论.json"),Encoding.UTF8));
            if(records==null||records.Count(r=>r!=null&&r.key==finding.key&&Project.Json(r)==Project.Json(finding))!=1)return false;
            var events=File.ReadLines(Path.Combine(folder,"阅读记录.jsonl"),Encoding.UTF8).Where(line=>!String.IsNullOrWhiteSpace(line))
                .Select(line=>Project.Decode<ReadEvent>(line)).Where(e=>e!=null&&e.read_id!=null).ToLookup(e=>e.read_id);
            foreach(var proof in finding.evidence){
                if(proof==null||proof.needsVisualReview||String.IsNullOrWhiteSpace(proof.text)||String.IsNullOrEmpty(proof.read_id))return false;
                var evs=events[proof.read_id].ToList();
                if(evs.Count!=1)return false;
                var ev=evs[0];
                if(ev.tool!="read_text"||ev.doc!=proof.sourceId||ev.sha256!=proof.sha256||ev.start>proof.start||ev.end<proof.end||ev.text==null)return false;
                if(SourceDocument.IsEasyEda(proof.doc)&&
                    (proof.designScope==null||ev.documentId!=proof.documentId||ev.designContexts==null||
                     !ev.designContexts.Any(span=>span.start<=proof.start&&proof.end<=span.end&&NativeDesignScope.Same(span.scope,proof.designScope))))return false;
                string fragment=ev.text;
                if(ev.unit=="行")fragment=String.Join("\n",fragment.Split('\n').Skip(proof.start-ev.start).Take(proof.end-proof.start+1));
                if(!Flat(fragment).Contains(Flat(proof.text)))return false;
            }
            return true;
        }catch(IOException){return false;}catch(ArgumentException){return false;}catch(InvalidOperationException){return false;}
    }
    internal static AgentSemanticFinding Supported(RefinementPlan plan,RefinementRow row){
        if(!SemanticReview.Required(row)||row.evidence.Any(p=>p.needsVisualReview))return null;
        var matches=(plan.agentSemanticReviews??new List<AgentSemanticFinding>()).Where(x=>x!=null&&x.key==row.key).ToList();
        if(matches.Count!=1)return null;
        var r=matches[0];
        if(r.verdict!="supported"||String.IsNullOrWhiteSpace(r.reason)||r.evidence==null||
            String.IsNullOrWhiteSpace(r.taskDirectory)||!Regex.IsMatch(r.taskDirectory,@"^独立核验-\d+$")||
            !row.evidence.All(p=>r.evidence.Any(f=>Covers(p,f))))return null;
        return Recorded(plan,r)?r:null;
    }
    internal static string Stamp(RefinementPlan plan,RefinementRow row,AgentSemanticFinding finding){
        var report=Project.Decode<Dictionary<string,object>>(Project.Json(finding));
        foreach(var proof in ((System.Collections.IEnumerable)report["evidence"]).Cast<Dictionary<string,object>>())
            SemanticReview.OmitUnspecifiedDesignScope(proof);
        return LayerReview.NoteId(Project.Json(new{archive=plan.archiveSha256,candidate=SemanticReview.Fingerprint(plan,row),report}));
    }
    internal static bool Matches(RefinementPlan plan,RefinementRow row,SemanticDecision decision){
        if(decision==null)return false;
        if(decision.method!="agent-assisted-batch")return true;
        var finding=Supported(plan,row);
        return finding!=null&&decision.agentReportFingerprint==Stamp(plan,row,finding);
    }
    internal static WorkbenchForm Page(RefinementPlan plan,List<RefinementRow> rows,string file){
        var form=new WorkbenchForm{Text="批准 Agent 核验结果",Size=new Size(620,420),MinimumSize=new Size(480,320)};
        var panel=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=3,Padding=new Padding(12)};
        panel.RowStyles.Add(new RowStyle(SizeType.Absolute,76));
        panel.RowStyles.Add(new RowStyle(SizeType.Percent,100));
        panel.RowStyles.Add(new RowStyle(SizeType.Absolute,44));
        panel.Controls.Add(new Label{Dock=DockStyle.Fill,Text="已独立回读原文："+rows.Count+" 项。请在主画布检查拟采用拓扑。批准表示接受 Agent 判断，不代表您逐条阅读原文。图面和未确定项不在本批。"});
        var list=new ListBox{Dock=DockStyle.Fill,HorizontalScrollbar=true};
        foreach(var row in rows)list.Items.Add(row.name+" · "+row.direction+" · "+row.condition);
        panel.Controls.Add(list);
        var buttons=new FlowLayoutPanel{Dock=DockStyle.Fill};
        var approve=new Button{Text="批准本批 Agent 核验项",AutoSize=true};
        var cancel=new Button{Text="返回",AutoSize=true};
        WorkbenchTheme.Primary(approve);
        approve.Click+=(s,e)=>{
            try{
                LayerReview.Edit(file,state=>{
                    foreach(var row in rows){
                        var finding=Supported(plan,row);
                        Project.Check(finding!=null,"核验结果已失效。");
                        string fp=SemanticReview.Fingerprint(plan,row);
                        var latest=state.semanticHistory.LastOrDefault(x=>x!=null&&x.fingerprint==fp);
                        Project.Check(latest==null||latest.verdict=="支持","已有人工反证或证据不足记录，请逐项处理。");
                        state.semanticHistory.Add(new SemanticDecision{fingerprint=fp,verdict="支持",
                            reason=finding.reason,reviewer=Environment.UserName,utc=DateTime.UtcNow.ToString("o"),
                            method="agent-assisted-batch",agentReportFingerprint=Stamp(plan,row,finding),visualChecked=false});
                    }
                });
                form.Complete(DialogResult.OK);
            }catch(Exception ex){WorkbenchNotice.Show(form,ex.Message,form.Text);}
        };
        cancel.Click+=(s,e)=>form.Close();
        buttons.Controls.Add(approve);buttons.Controls.Add(cancel);panel.Controls.Add(buttons);form.Controls.Add(panel);
        return form;
    }
}
}
