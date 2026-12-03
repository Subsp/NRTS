using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace LayerDesk {
internal sealed class ParameterDialog:WorkbenchForm {
    readonly TextBox question=new TextBox{Dock=DockStyle.Fill},range=new TextBox{Width=100},evidence=new TextBox{Multiline=true,ReadOnly=true,Dock=DockStyle.Fill,ScrollBars=ScrollBars.Vertical};
    readonly ListView list=new ListView{View=View.Details,Dock=DockStyle.Fill,FullRowSelect=true,CheckBoxes=true,HideSelection=false};
    readonly Label status=new Label{Dock=DockStyle.Fill,AutoEllipsis=true,TextAlign=ContentAlignment.MiddleLeft};
    readonly Button run=new Button(),export=new Button(),import=new Button(),save=new Button();
    readonly CancellationTokenSource cancel=new CancellationTokenSource();readonly Project project;readonly string owner,file;
    SourceDocument doc;bool working;bool pending;
    readonly Action beforeSave;
    public ParameterDialog(Project project,string owner,string file,Action beforeSave=null){
        file=project.CanonicalSourceFile(owner,file);
        this.beforeSave=beforeSave;
        this.project=project;this.owner=owner;this.file=file;
        SuspendLayout();AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;Font=new Font("Microsoft YaHei UI",9);
        Text="提取参数 · "+Path.GetFileName(file);StartPosition=FormStartPosition.CenterParent;Size=new Size(880,650);MinimumSize=new Size(650,480);
        var layout=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=6,Padding=new Padding(12)};
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,62));layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        foreach(int h in new[]{36,54})layout.RowStyles.Add(new RowStyle(SizeType.Absolute,h));
        layout.RowStyles.Add(new RowStyle(SizeType.Percent,54));layout.RowStyles.Add(new RowStyle(SizeType.Percent,46));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute,34));layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        question.Text="从 "+Path.GetFileNameWithoutExtension(file)+" 中提取工作供电范围、工作温度和机械尺寸，分别列出不同型号和工况下的结果。";
        layout.Controls.Add(new Label{Text="提取要求",AutoSize=true,Anchor=AnchorStyles.Left},0,0);layout.Controls.Add(question,1,0);
        layout.Controls.Add(new Label{Text="页 / 段",AutoSize=true,Anchor=AnchorStyles.Left},0,1);
        var pageRow=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=1};
        pageRow.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,110));pageRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        pageRow.Controls.Add(range,0,0);
        var rangeHint=new Label{Text="留空由程序选择范围，也可输入 1,3-5。提取时会把选取的文字发送给模型。",Dock=DockStyle.Fill};
        pageRow.Controls.Add(rangeHint,1,0);layout.Controls.Add(pageRow,1,1);
        list.Columns.Add("器件 / 对象",150);list.Columns.Add("参数",160);list.Columns.Add("原文值",160);list.Columns.Add("条件",165);list.Columns.Add("页/段",56);
        list.Resize+=(s,e)=>{int w=Math.Max(400,list.ClientSize.Width-6);var parts=new[]{26,18,19,30,7};
            for(int i=0;i<parts.Length;i++)list.Columns[i].Width=w*parts[i]/100;};
        var parameters=WorkbenchTheme.Section("待确认参数",list);var source=WorkbenchTheme.Section("选中参数的原文",evidence);
        layout.Controls.Add(parameters,0,2);layout.SetColumnSpan(parameters,2);layout.Controls.Add(source,0,3);layout.SetColumnSpan(source,2);
        layout.Controls.Add(status,0,4);layout.SetColumnSpan(status,2);
        var buttons=new FlowLayoutPanel{Dock=DockStyle.Fill,AutoSize=true,WrapContents=true};layout.Controls.Add(buttons,0,5);layout.SetColumnSpan(buttons,2);
        foreach(var b in new[]{run,export,import,save}){b.AutoSize=true;buttons.Controls.Add(b);}
        run.Text="开始提取";export.Text="导出提取任务";import.Text="导入提取结果…";save.Text="应用勾选项";
        WorkbenchTheme.Primary(save);
        run.Click+=async(s,e)=>await Generate();export.Click+=(s,e)=>Guard(Export);import.Click+=(s,e)=>Guard(Import);save.Click+=(s,e)=>Guard(Save);
        list.SelectedIndexChanged+=(s,e)=>ShowEvidence();list.ItemChecked+=(s,e)=>{if(!IsDisposed&&IsHandleCreated)PostIfOpen(this,State);};
        EventHandler queryChanged=(s,e)=>{if(pending){Display(null,false);status.Text="提取要求或页码已更改，请重新运行或导入对应结果。";}};
        question.TextChanged+=queryChanged;range.TextChanged+=queryChanged;
        Shown+=async(s,e)=>{try{doc=await Task.Run(()=>project.OpenParameterSource(owner,file,cancel.Token));if(IsDisposed)return;
            rangeHint.Text="留空由程序选择"+(doc.Locator=="页"?"页码":"段号")+"，也可输入 1,3-5。提取时会把选取的文字发送给模型。";
            list.Columns[4].Text=doc.Locator=="页"?"页码":"段号";
            FactSet existing;var it=project.Items[owner];string key=Project.DocumentKey(it,file);
            if(it.Part.documentParameters!=null&&it.Part.documentParameters.TryGetValue(key,out existing)&&existing!=null){
                if(existing.sha256==doc.Digest){Display(existing.rows,false);status.Text="已保存的参数。应用时更新同一参数，保留其他参数。";}
                else status.Text="资料文件已改变。请重新提取并确认。应用新结果后，会替换这份资料原有的参数记录。";
            }else status.Text="共 "+doc.Pages.Length+" "+doc.Locator+"。填写提取要求后，点击“开始提取”。";
        }catch(Exception x){if(!IsDisposed)status.Text=x.Message;}if(!IsDisposed)State();};
        Disposed+=(s,e)=>cancel.Cancel();
        Controls.Add(layout);status.Text="正在读取文档文本…";State();ResumeLayout(true);
    }
    void State(){bool ready=doc!=null&&!working;run.Enabled=export.Enabled=import.Enabled=range.Enabled=question.Enabled=ready;
        var chosen=list.CheckedItems.Cast<ListViewItem>().Select(x=>(Fact)x.Tag).ToArray();
        save.Enabled=ready&&pending&&chosen.Length>0&&chosen.GroupBy(ParameterAgent.Identity).All(g=>g.Count()==1);
        if(ready&&pending&&chosen.GroupBy(ParameterAgent.Identity).Any(g=>g.Count()>1))status.Text="同一参数勾选了多个值，请核对原文后只选一个。";}
    void Guard(Action a){try{a();}catch(Exception ex){status.Text=ex.Message;}}
    SortedDictionary<int,string> Pages(){Project.Check(!String.IsNullOrWhiteSpace(question.Text),"请填写提取要求。");return doc.Excerpts(range.Text,question.Text);}
    async Task Generate(){
        try{var pages=Pages();string prompt=ParameterAgent.Prompt(doc,pages,question.Text);working=true;State();
            status.Text="正在提取参数，范围：第 "+String.Join("、",pages.Keys)+" "+doc.Locator+"。";var token=cancel.Token;
            string raw=await Task.Run(()=>ParameterAgent.Run(prompt,token),token);if(!IsDisposed)Review(raw,pages);
        }catch(Exception ex){if(!IsDisposed)status.Text=ex.Message;}finally{working=false;if(!IsDisposed)State();}
    }
    void Export(){var prompt=ParameterAgent.Prompt(doc,Pages(),question.Text);
        Browse("导出",()=>new SaveFileDialog{FileName=Path.GetFileNameWithoutExtension(file)+".task.txt",Filter="文本任务|*.txt"},
            path=>{File.WriteAllText(path,prompt,new UTF8Encoding(false));status.Text="提取任务已导出，包含提取要求、所选文字、位置和结果格式。";});}
    void Import(){var pages=Pages();string asked=question.Text,selected=range.Text;
        Browse("导入",()=>new OpenFileDialog{Filter="模型结果|*.json|所有文件|*.*"},path=>{
            Project.Check(!working&&asked==question.Text&&selected==range.Text,"当前任务已改变，请重新选择要导入的结果。");
            Review(File.ReadAllText(path),pages);});}
    void Review(string raw,IDictionary<int,string> pages){
        var result=ParameterAgent.Validate(raw,pages);FactSet prior;
        var ownerItem=project.Items[owner];var known=ownerItem.Part.documentParameters;
        if(known!=null&&known.TryGetValue(Project.DocumentKey(ownerItem,file),out prior)&&prior!=null&&prior.sha256==doc.Digest&&prior.rows!=null){
            var keys=new HashSet<string>(result.rows.Select(ParameterAgent.Identity));
            result.rows=ParameterAgent.Combine(result.rows.Concat(prior.rows.Where(f=>keys.Contains(ParameterAgent.Identity(f)))));
        }
        Display(result.rows,true);
        var missing=String.Join("；",result.missing);status.Text=(result.rows.Count==0?"本次没有得到可应用的参数。请查看检查结果，或调整范围后重试。":"找到 "+result.rows.Count+" 项可供确认的参数，请对照原文检查。")+(missing.Length==0?"":" 检查结果："+missing);
        if(result.rows.Count==0)evidence.Text=status.Text;
    }
    void Display(IEnumerable<Fact> rows,bool review){pending=review;list.BeginUpdate();list.Items.Clear();evidence.Clear();
        var data=(rows??Enumerable.Empty<Fact>()).ToList();var conflicts=new HashSet<string>(data.GroupBy(ParameterAgent.Identity).Where(g=>g.Select(x=>x.value).Distinct().Count()>1).Select(g=>g.Key));
        foreach(var f in data){var row=new ListViewItem(new[]{f.subject,(conflicts.Contains(ParameterAgent.Identity(f))?"[值冲突] ":"")+f.name,f.value,f.condition,f.page.ToString()}){Tag=f};list.Items.Add(row);}
        list.EndUpdate();if(list.Items.Count>0)list.Items[0].Selected=true;State();}
    void ShowEvidence(){if(list.SelectedItems.Count==0||doc==null)return;var f=(Fact)list.SelectedItems[0].Tag;
        if(f.page<1||f.page>doc.Pages.Length)return;
        evidence.Text=f.subject+" · "+f.name+" · "+f.value+"  "+f.condition+"\r\n"+Path.GetFileName(file)+" · 第 "+f.page+" "+doc.Locator+"\r\n"+f.quote+"\r\n\r\n本"+doc.Locator+"读取到的文字\r\n"+doc.Pages[f.page-1];
        if(f.citations!=null&&f.citations.Count>1)evidence.AppendText("\r\n\r\n全部引文\r\n"+String.Join("\r\n",f.citations.Select(c=>"第 "+c.page+" "+doc.Locator+" · "+c.quote)));
        var it=project.Items[owner];FactSet saved;
        if(it.Part.documentParameters!=null&&it.Part.documentParameters.TryGetValue(Project.DocumentKey(it,file),out saved)&&saved!=null&&saved.decisions!=null){
            foreach(var decision in saved.decisions.Where(d=>d.key==ParameterAgent.Identity(f)&&d.sha256==doc.Digest)){
                evidence.AppendText(Environment.NewLine+decision.utc+" · 人工选择 "+decision.selected);
                foreach(var alternative in decision.alternatives)evidence.AppendText(Environment.NewLine+alternative.value+" · 第 "+alternative.page+" "+doc.Locator+" · "+alternative.quote);
            }
        }
        evidence.SelectionStart=0;evidence.ScrollToCaret();}
    void Save(){var rows=list.CheckedItems.Cast<ListViewItem>().Select(x=>(Fact)x.Tag).ToList();
        if(beforeSave!=null)beforeSave();project.SaveReviewedFacts(owner,file,doc,rows,list.Items.Cast<ListViewItem>().Select(i=>(Fact)i.Tag).ToList());Complete(DialogResult.OK);}
}
}
