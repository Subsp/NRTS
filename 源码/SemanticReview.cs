using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace LayerDesk {
public sealed class SemanticDecision {
    public string fingerprint, verdict, reason, reviewer, utc;
    public string method,agentReportFingerprint;
    public bool visualChecked;
}
internal sealed partial class LayerReview {
    public List<SemanticDecision> semanticHistory=new List<SemanticDecision>();
}
internal static class SemanticReview {
    internal static bool Required(RefinementRow row){
        return row.kind=="edge"||row.kind=="sketch"||row.bindingRole=="applicability"||row.evidence.Any(p=>p.needsVisualReview);
    }
    internal static string Prompt(RefinementRow row){
        return (String.IsNullOrWhiteSpace(row.reviewQuestion)?"":"待人工核对 · "+row.reviewQuestion+Environment.NewLine)+(row.evidence.Any(p=>p.needsVisualReview)?"图面范围待人工核对 · ":"")+(Required(row)?"引文定位与关系支持性分别复核":"按位置复检原文");
    }
    internal static bool VersionAnchor(string component,string revision,string excerpt){
        if(new[]{component,revision,excerpt}.Any(String.IsNullOrWhiteSpace))return false;
        Func<string,string> term=x=>@"(?<![a-zA-Z0-9_])"+Regex.Escape(x.Trim())+@"(?![a-zA-Z0-9_])";
        return Regex.IsMatch(excerpt,term(component)+@"\s*(?:(?:board\s+)?(?:rev(?:ision)?|version|版本|修订)\s*)?[(:：=,，/\-]?\s*"+term(revision),RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    }
    internal sealed class Event {
        public string read_id,doc,tool,sha256;public int start,end;public int[] region;
    }
    internal static void VerifyVisual(RefinementPlan plan,RefinementProof proof){
        Project.Check(proof.HasVisualObservation()&&!String.IsNullOrEmpty(plan.archiveFolder)&&!String.IsNullOrEmpty(proof.read_id),
            "图面证据缺少原始阅读事件，请补读取证。");
        if(plan.visualEvents==null){
            var catalog=Path.Combine(plan.archiveFolder,"来源清单.json");Project.Check(File.Exists(catalog),"图面证据包缺少来源清单。");
            var docs=Project.Decode<RefinementArchive.Catalog>(File.ReadAllText(catalog)).documents;
            Project.Check(docs!=null&&docs.All(d=>d!=null&&!String.IsNullOrEmpty(d.id))&&docs.Select(d=>d.id).Distinct().Count()==docs.Count,"图面来源清单无效。");
            plan.visualDocuments=docs.ToDictionary(d=>d.id);
            var records=new Dictionary<string,Event>();
            var file=Path.Combine(plan.archiveFolder,"阅读记录.jsonl");
            Project.Check(File.Exists(file),"缺少图面阅读日志，请补读取证。");
            foreach(var raw in File.ReadLines(file)){
                if(String.IsNullOrWhiteSpace(raw))continue;
                Event ev;
                try{ev=Project.Decode<Event>(raw);}catch(ArgumentException){throw new InvalidDataException("图面阅读日志损坏，请补读取证。");}
                if(ev!=null&&ev.tool=="view_page"&&ev.read_id!=null){
                    Event existing;if(records.TryGetValue(ev.read_id,out existing))Project.Check(Project.Json(existing)==Project.Json(ev),"图面阅读标识冲突。");
                    records[ev.read_id]=ev;
                }
            }
            plan.visualEvents=records;
        }
        Event found;RefinementArchive.Document doc;
        Project.Check(proof.sourceId!=null&&plan.visualDocuments.TryGetValue(proof.sourceId,out doc)&&doc.owner==proof.owner&&doc.file==proof.doc&&
            (String.IsNullOrEmpty(proof.documentId)||String.IsNullOrEmpty(doc.documentId)||doc.documentId==proof.documentId),"图面引证与归档的文献身份不符。");
        Project.Check(plan.visualEvents.TryGetValue(proof.read_id,out found)&&found.doc==proof.sourceId&&
            String.Equals(found.sha256,proof.sha256,StringComparison.OrdinalIgnoreCase)&&found.start==proof.start&&found.end==proof.end&&
            found.region!=null&&found.region.SequenceEqual(proof.region),"页码、图面范围或文件指纹与阅读事件不符。");
    }
    internal static object Canonical(object value){
        var map=value as Dictionary<string,object>;
        if(map!=null){
            var sorted=new SortedDictionary<string,object>(StringComparer.Ordinal);
            foreach(var pair in map)sorted.Add(pair.Key,Canonical(pair.Value));
            return sorted;
        }
        var seq=value as System.Collections.IEnumerable;
        return seq!=null&&!(value is string)?seq.Cast<object>().Select(Canonical).ToArray():value;
    }
    internal static void OmitUnspecifiedDesignScope(Dictionary<string,object> proof){
        object scope;
        if(proof.TryGetValue("designScope",out scope)&&scope==null)proof.Remove("designScope");
        object version;Dictionary<string,object> versionFields;
        if(proof.TryGetValue("versionScope",out version)&&(versionFields=version as Dictionary<string,object>)!=null&&
            versionFields.TryGetValue("designScope",out scope)&&scope==null)versionFields.Remove("designScope");
    }
    internal static string Fingerprint(RefinementPlan plan,RefinementRow row,Dictionary<string,RefinementRow> index=null){
        var seen=new HashSet<string>();index=index??plan.Index();var values=new List<object>{plan.scope,plan.dimension,plan.policyVersion,plan.definition};
        var stack=new Stack<RefinementRow>();stack.Push(row);
        while(stack.Count>0){var item=stack.Pop();if(!seen.Add(item.key))continue;
            var raw=Project.Decode<Dictionary<string,object>>(Project.Json(item));raw.Remove("semanticReview");
            foreach(var p in ((System.Collections.IEnumerable)raw["evidence"]).Cast<Dictionary<string,object>>()){
                p.Remove("documentId");OmitUnspecifiedDesignScope(p);
            }
            values.Add(raw);
            foreach(var id in item.Dependencies())if(index.ContainsKey(id))stack.Push(index[id]);
        }
        return LayerReview.NoteId(Project.Json(Canonical(Project.Decode<object>(Project.Json(values)))));
    }
    internal static SemanticDecision Require(RefinementPlan plan,RefinementRow row,Dictionary<string,RefinementRow> index=null,Dictionary<string,SemanticDecision> decisions=null){
        SemanticDecision record;
        Project.Check(plan.approvals.TryGetValue(row.key,out record)&&record!=null&&record.verdict=="支持"&&
            !String.IsNullOrWhiteSpace(record.reason),"需要逐项记录人工语义结论及依据："+row.name);
        Project.Check(AgentBatchReview.Matches(plan,row,record),"Agent 批量核验记录已失效："+row.name);
        Project.Check(record.fingerprint==Fingerprint(plan,row,index),"人工语义复核所依据的候选内容已变更："+row.name);
        Project.Check(!row.evidence.Any(p=>p.needsVisualReview)||record.visualChecked,"人工语义复核缺少图面确认："+row.name);
        if(plan.decisionFile!=null){
            SemanticDecision latest;var saved=decisions??Latest(plan.decisionFile);saved.TryGetValue(record.fingerprint,out latest);
            Project.Check(latest!=null&&latest.utc==record.utc&&latest.verdict=="支持","复核决定已更新，请重新打开采纳。");
        }
        return record;
    }
    internal static Dictionary<string,SemanticDecision> Latest(string file){
        return LayerReview.Read(file).semanticHistory.Where(d=>d!=null&&d.fingerprint!=null).GroupBy(d=>d.fingerprint).ToDictionary(g=>g.Key,g=>g.Last());
    }
    internal static bool Confirm(WorkbenchForm owner,Project project,RefinementPlan plan,IEnumerable<string> keys,string file,Action<string,EvidenceSource> open){
        var chosen=new HashSet<string>(keys);var state=Latest(file);plan.decisionFile=file;var index=plan.Index();
        var pending=new Queue<Tuple<RefinementRow,string,SemanticDecision>>();
        var batch=new List<RefinementRow>();
        foreach(var row in plan.selectionRows.Where(r=>chosen.Contains(r.key)&&Required(r))){
            string fp=Fingerprint(plan,row,index);SemanticDecision last;state.TryGetValue(fp,out last);
            if(last!=null&&last.verdict=="支持"&&!String.IsNullOrWhiteSpace(last.reason)&&AgentBatchReview.Matches(plan,row,last)&&(!row.evidence.Any(p=>p.needsVisualReview)||last.visualChecked)){
                plan.approvals[row.key]=last;continue;
            }
            if((last==null||last.method=="agent-assisted-batch"&&last.verdict=="支持")&&AgentBatchReview.Supported(plan,row)!=null){batch.Add(row);continue;}
            pending.Enqueue(Tuple.Create(row,fp,last));
        }
        if(batch.Count>0){
            owner.ShowPage(WorkbenchForm.PageKey("Agent批量核验",file,String.Join(",",batch.Select(r=>r.key))),
                ()=>AgentBatchReview.Page(plan,batch,file));
            return false;
        }
        if(pending.Count==0)return true;
        Action next=null;next=()=>{
            if(owner.IsDisposed||pending.Count==0)return;
            var item=pending.Dequeue();
            owner.ShowPage(WorkbenchForm.PageKey("语义复核",file,item.Item2),()=>Page(project,plan,item.Item1,item.Item2,file,item.Item3,open),page=>next());
        };
        next();return false;
    }
    static WorkbenchForm Page(Project project,RefinementPlan plan,RefinementRow row,string fp,string file,SemanticDecision last,Action<string,EvidenceSource> open){
        var form=new WorkbenchForm{Text="人工复核 · "+row.name,Size=new Size(800,650),MinimumSize=new Size(650,550)};
        var panel=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=7,Padding=new Padding(12)};
        foreach(var h in new[]{58,0,42,30,86,32,44})panel.RowStyles.Add(h==0?new RowStyle(SizeType.Percent,100):new RowStyle(SizeType.Absolute,h));
        var index=plan.Index();Func<string,string> endpoint=k=>k!=null&&index.ContainsKey(k)?index[k].owner+" / "+index[k].name:k;
        panel.Controls.Add(new Label{Dock=DockStyle.Fill,Text=row.name+"   "+(row.left??endpoint(row.source))+"   "+row.direction+"   "+(row.right??endpoint(row.target))+
            Environment.NewLine+"条件 · "+(row.condition??"未声明")+"   构型 · "+(row.variant??"未声明")+"   "+Prompt(row)});
        var evidence=new ListBox{Dock=DockStyle.Fill,HorizontalScrollbar=true};
        foreach(var p in row.evidence)evidence.Items.Add(p.doc+" "+p.location+"   "+p.text+"   "+p.observation);
        panel.Controls.Add(evidence);evidence.SelectedIndex=0;
        var openButton=new Button{Text="打开选中引文 / 原图",AutoSize=true};
        openButton.Click+=(s,e)=>{try{var citation=row.evidence[evidence.SelectedIndex].Citation();var path=LayerLiterature.Resolve(project,citation);
            Project.Check(path!=null,"无法定位与这条引用匹配的来源文件“"+citation.file+"”。请检查文件位置与内容。");open(path,citation);}catch(Exception ex){WorkbenchNotice.Show(form,ex.Message,form.Text);}};
        panel.Controls.Add(openButton);
        panel.Controls.Add(new Label{Text="请记录两端对象、适用条件和判断理由。若资料互相矛盾，请写明各自的出处。记录结论后返回建议列表，符合条件的勾选项才可应用到工程。",Dock=DockStyle.Fill});
        var reason=new TextBox{Dock=DockStyle.Fill,Multiline=true,ScrollBars=ScrollBars.Vertical,Text=last==null?"":last.reason};panel.Controls.Add(reason);
        bool image=row.evidence.Any(p=>p.needsVisualReview);
        var visual=new CheckBox{Dock=DockStyle.Fill,Text="已对照当前原件核对所有标记图面范围",Visible=image};panel.Controls.Add(visual);
        var buttons=new FlowLayoutPanel{Dock=DockStyle.Fill};
        foreach(var choice in new[]{"支持","反证","证据不足"}){
            string verdict=choice;var button=new Button{Text="记录 · "+choice,AutoSize=true};
            button.Click+=(s,e)=>{try{
                Project.Check(!String.IsNullOrWhiteSpace(reason.Text),"请填写判断理由，并说明哪段原文或哪处图面支持这项结论。");
                Project.Check(verdict!="支持"||!image||visual.Checked,"请先核对标记图面。");
                var result=new SemanticDecision{fingerprint=fp,verdict=verdict,reason=reason.Text.Trim(),utc=DateTime.UtcNow.ToString("o"),
                    reviewer=Environment.UserName,visualChecked=visual.Checked};
                LayerReview.Edit(file,state=>state.semanticHistory.Add(result));form.Complete(DialogResult.OK);
            }catch(Exception ex){WorkbenchNotice.Show(form,ex.Message,form.Text);}};buttons.Controls.Add(button);
        }
        panel.Controls.Add(buttons);form.Controls.Add(panel);return form;
    }
}
}
