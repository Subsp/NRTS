using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Windows.Forms;

namespace LayerDesk {
public partial class MainForm {
    readonly Dictionary<string,SourceEditSession> sourceEditSessions=new Dictionary<string,SourceEditSession>(StringComparer.OrdinalIgnoreCase);
    void ChooseGraphSourceEdit(RefinementRow row){
        var proofs=row.evidence.GroupBy(p=>p.owner+"\0"+p.doc).Select(g=>g.First()).ToList();
        if(proofs.Count==1){EditSourceDocument(model,proofs[0].owner,proofs[0].doc);return;}
        var menu=new WorkbenchTheme.Menu{ShowImageMargin=false};
        foreach(var proof in proofs){var p=proof;menu.Items.Add(Path.GetFileName(p.doc),null,(s,e)=>Guard(()=>EditSourceDocument(model,p.owner,p.doc)));}
        menu.Closed+=(s,e)=>menu.Dispose();menu.Show(info,new Point(0,0));
    }
    static bool InlineSourceText(string path){
        return new[]{".txt",".md",".csv",".tsv",".json",".xml",".yaml",".yml",".ini",".log"}.Contains(Path.GetExtension(path).ToLowerInvariant());
    }
    void EditSourceDocument(Project origin,string owner,string file){
        var current=new Project(origin.Root);string documentId=current.DocumentId(owner,file),key=origin.Root+"\0"+documentId;
        SourceEditSession session;
        if(!sourceEditSessions.TryGetValue(key,out session)||!File.Exists(session.workPath)){
            session=current.BeginSourceEdit(owner,file);sourceEditSessions[key]=session;
        }
        if(InlineSourceText(file)&&new FileInfo(session.workPath).Length<=2*1024*1024){
            Encoding encoding;string text;
            try{
                byte[] bytes=File.ReadAllBytes(session.workPath);
                using(var stream=new MemoryStream(bytes))using(var reader=new StreamReader(stream,new UTF8Encoding(false,true),true)){
                    text=reader.ReadToEnd();encoding=reader.CurrentEncoding;
                }
                if(text.IndexOf('\0')>=0)throw new InvalidDataException("该文件需要外部编辑器读取。");
                if(encoding.CodePage==Encoding.UTF8.CodePage)encoding=new UTF8Encoding(bytes.Length>=3&&bytes[0]==239&&bytes[1]==187&&bytes[2]==191,true);
            }catch(DecoderFallbackException){ShowExternalSourceEditor(origin,session,key);return;}
             catch(InvalidDataException){ShowExternalSourceEditor(origin,session,key);return;}
            string original=text,newline=text.Contains("\r\n")?"\r\n":"\n";
            var page=Dialog("修改当前资料 · "+Path.GetFileName(file),800,610);
            var box=new TextBox{Dock=DockStyle.Fill,Multiline=true,AcceptsReturn=true,AcceptsTab=true,WordWrap=false,ScrollBars=ScrollBars.Both,
                Font=Face(10),Text=text.Replace("\r\n","\n").Replace("\n","\r\n")};
            var label=LabelOf("保存为新修订，原资料和旧引用保留。",Sub,9);label.Dock=DockStyle.Top;label.Height=36;
            page.Controls.Add(box);page.Controls.Add(label);
            DialogButtons(page,"保存新修订",()=>{
                string normalized=box.Text.Replace("\r\n","\n");
                string next=normalized==original.Replace("\r\n","\n")?original:normalized.Replace("\n",newline);
                File.WriteAllText(session.workPath,next,encoding);
                var result=new Project(origin.Root).RegisterSourceEdit(session);FinishSourceRevision(origin,session,result,key);
            });
            ShowPage(PageKey("修改资料",origin.Root,documentId),page);return;
        }
        ShowExternalSourceEditor(origin,session,key);
    }
    void ShowExternalSourceEditor(Project origin,SourceEditSession session,string key){
        string ext=Path.GetExtension(session.file).ToLowerInvariant();
        bool import=new[]{".pdf",".png",".jpg",".jpeg",".webp",".bmp",".tif",".tiff"}.Contains(ext);
        var page=Dialog("修改资料 · "+Path.GetFileName(session.file),570,230);
        var label=LabelOf(import?"导入修正版后会保留旧资料，并重新检查相关建议。":"在对应应用中编辑工作副本，保存后点击“读取已保存修改”。",TextInk,10);
        label.Dock=DockStyle.Top;label.Height=80;label.Padding=new Padding(12);page.Controls.Add(label);
        var actions=new FlowLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(10),AutoScroll=true,WrapContents=true};
        if(!import){
            actions.Controls.Add(Btn("打开工作副本",()=>Guard(()=>Process.Start(new ProcessStartInfo(session.workPath){UseShellExecute=true}))));
            actions.Controls.Add(Btn("读取已保存修改",()=>Guard(()=>{
                var result=new Project(origin.Root).RegisterSourceEdit(session);FinishSourceRevision(origin,session,result,key);if(result.changed)page.Close();
            })));
        }
        actions.Controls.Add(Btn("导入修正版…",()=>Browse(PageKey("导入资料修订",origin.Root,session.documentId),
            ()=>new OpenFileDialog{Title="选择这份资料的修正版",Filter="同格式文件|*"+ext+"|所有文件|*.*",CheckFileExists=true,Multiselect=false},path=>{
                Project.Check(String.Equals(Path.GetExtension(path),ext,StringComparison.OrdinalIgnoreCase),"请选择相同格式的修正版，避免沿用错误的阅读方式。");
                var result=new Project(origin.Root).RegisterSourceReplacement(session.owner,session.file,path);
                FinishSourceRevision(origin,session,result,key);page.Close();
            })));
        actions.Controls.Add(Btn("查看修订历史",()=>ShowSourceHistory(origin,session.documentId)));
        page.Controls.Add(actions);DialogButtons(page,"关闭",()=>{});ShowPage(PageKey("修改资料",origin.Root,session.documentId),page);
    }
    void FinishSourceRevision(Project origin,SourceEditSession session,SourceRevisionResult result,string editKey){
        if(!result.changed){SetStatus("内容没有变化，未创建新修订。");return;}
        sourceEditSessions.Remove(editKey);
        foreach(var work in graphWorkspaces.Values.Where(w=>Project.Eq(w.Root,origin.Root)))foreach(var draft in work.Drafts.Values)
            draft.InvalidateSource(session.owner,session.file);
        if(IsCurrent(origin)){
            Reload(false);RefreshGraphCanvas();
            SetStatus("资料已保存为新修订。相关建议需要重新检查；点击“更新建议”读取新内容。");
        }
    }
    void ShowSourceHistory(Project origin,string documentId){
        var current=new Project(origin.Root);var records=current.SourceHistory(documentId);
        var menu=new WorkbenchTheme.Menu{ShowImageMargin=false};
        foreach(var record in records.AsEnumerable().Reverse()){
            var r=record;
            string caption=r.createdUtc+" · "+r.revisionId.Substring(0,Math.Min(8,r.revisionId.Length));
            menu.Items.Add(caption,null,(s,e)=>Guard(()=>{
                string path=new Project(origin.Root).ResolveSourceRevision(documentId,r.sha256);
                Project.Check(path!=null,"找不到此修订的原文。");ShowOriginal(path,null);
            }));
        }
        if(menu.Items.Count==0){menu.Dispose();SetStatus("这份资料还没有已登记的修订。");return;}
        menu.Closed+=(s,e)=>menu.Dispose();menu.Show(info,new Point(0,0));
    }
}
}
