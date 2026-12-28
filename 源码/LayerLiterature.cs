using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace LayerDesk {
internal sealed class LayerLiterature {
    public string FileName,Path,Owner,Label,DocumentId,RevisionId,Digest;
    public bool Local,Explicit;
    public readonly List<EvidenceSource> Citations=new List<EvidenceSource>();
    static readonly HashSet<string> Documents=new HashSet<string>(StringComparer.OrdinalIgnoreCase){
        ".pdf",".txt",".md",".doc",".docx",".xls",".xlsx",".ppt",".pptx",".csv",".png",".jpg",".jpeg",".webp",".svg",".dxf",".step",".stp"};
    public static string Resolve(Project project,EvidenceSource source){
        if(source==null||String.IsNullOrWhiteSpace(source.file))return null;
        string documentId=source.documentId;
        if(String.IsNullOrWhiteSpace(documentId)&&!String.IsNullOrWhiteSpace(source.owner))documentId=project.DocumentId(source.owner,source.file);
        string historical=project.ResolveSourceRevision(documentId,source.sha256);
        if(historical!=null)return historical;
        var selected=project.CurrentSourceDocuments().FirstOrDefault(d=>d.documentId==documentId);
        if(selected!=null&&(String.IsNullOrWhiteSpace(source.sha256)||String.Equals(selected.sha256,source.sha256,StringComparison.OrdinalIgnoreCase)))return project.ResolveSourceRevision(selected.documentId,selected.sha256);
        Func<string,bool> matches=file=>{
            if(String.IsNullOrWhiteSpace(source.sha256))return true;
            try{using(var stream=File.OpenRead(Project.DiskPath(file)))return String.Equals(SourceDocument.Hash(stream),source.sha256,StringComparison.OrdinalIgnoreCase);}
            catch(IOException){return false;}catch(UnauthorizedAccessException){return false;}
        };
        Item owner;
        if(source.owner!=null&&project.Items.TryGetValue(source.owner,out owner)){
            var path=owner.Files.FirstOrDefault(f=>String.Equals(Project.DocumentKey(owner,f),source.file,StringComparison.OrdinalIgnoreCase));
            if(path!=null&&(source.documentId==null||project.DocumentId(source.owner,Project.DocumentKey(owner,path))==source.documentId)&&matches(path))return path;
        }
        string match=null;
        if(String.IsNullOrWhiteSpace(source.documentId)&&String.IsNullOrWhiteSpace(source.sha256))return null;
        foreach(var item in project.Items.Values)foreach(var file in item.Files){
            if(!String.IsNullOrWhiteSpace(source.documentId)){
                if(project.DocumentId(item.Part.id,Project.DocumentKey(item,file))!=source.documentId)continue;
            }else if(!String.Equals(System.IO.Path.GetFileName(file),System.IO.Path.GetFileName(source.file),StringComparison.OrdinalIgnoreCase))continue;
            if(!matches(file))continue;
            if(match!=null)return null;match=file;
        }
        return match;
    }
    public static List<LayerLiterature> Collect(Project project,string scope){
        var found=new Dictionary<string,LayerLiterature>(StringComparer.OrdinalIgnoreCase);
        var item=project.Items[scope];
        var managed=project.CurrentSourceDocuments();
        Func<string,string,string,LayerLiterature> current=(owner,key,path)=>{
            string id=project.DocumentId(owner,key);var selected=managed.FirstOrDefault(d=>d.documentId==id);
            return new LayerLiterature{FileName=key,Path=selected==null?path:selected.path,Owner=owner,Local=owner==scope,
                DocumentId=id,RevisionId=selected==null?null:selected.revisionId,Digest=selected==null?null:selected.sha256};
        };
        foreach(string file in item.Files){
            string key=Project.DocumentKey(item,file);string[] tags;
            if(project.IsHistoricalSource(scope,key))continue;
            bool tagged=item.Part.documentTags!=null&&item.Part.documentTags.TryGetValue(key,out tags)&&tags!=null&&tags.Contains("来源原件");
            if(!tagged&&((!Documents.Contains(System.IO.Path.GetExtension(file))&&!SourceDocument.HasSourceLines(file))||IsReport(item,key)))continue;
            found[scope+"\n"+key]=current(scope,key,file);
        }
        // A registered source remains usable even if its old visible copy was removed.
        // History contains many revisions, but this list contains one explicit selection per document.
        foreach(var selected in managed.Where(d=>d.owner==scope)){
            string key=scope+"\n"+selected.file;
            if(!found.ContainsKey(key)&&!IsReport(item,selected.file))found[key]=current(scope,selected.file,selected.path);
        }
        Action<EvidenceSource,bool> add=(refDoc,explicitRef)=>{
            if(refDoc==null||String.IsNullOrWhiteSpace(refDoc.owner)||String.IsNullOrWhiteSpace(refDoc.file))return;
            string ownerId=refDoc.owner,fileKey=refDoc.file,path=null;
            string id=String.IsNullOrWhiteSpace(refDoc.documentId)?project.DocumentId(ownerId,fileKey):refDoc.documentId;
            id=project.CurrentDocumentId(id);
            var selected=managed.FirstOrDefault(d=>d.documentId==id);
            if(selected!=null){ownerId=selected.owner;fileKey=selected.file;path=selected.path;}
            else foreach(var candidate in project.Items.Values){
                var match=candidate.Files.FirstOrDefault(f=>project.DocumentId(candidate.Part.id,Project.DocumentKey(candidate,f))==id);
                if(match!=null){ownerId=candidate.Part.id;fileKey=Project.DocumentKey(candidate,match);path=match;break;}
            }
            string key=ownerId+"\n"+fileKey;LayerLiterature doc;
            if(!found.TryGetValue(key,out doc)){
                found[key]=doc=path==null?new LayerLiterature{FileName=fileKey,Path=null,Owner=ownerId,DocumentId=id,Local=ownerId==scope}:current(ownerId,fileKey,path);
            }
            if(doc.DocumentId!=id)return;
            doc.Explicit|=explicitRef;
            // Old citations open their pinned historical bytes via Resolve. They must not
            // turn the current-source list into a mixture of old and new inputs or locations.
            if(doc.Path!=null&&doc.Digest==null)using(var stream=File.OpenRead(Project.DiskPath(doc.Path)))doc.Digest=SourceDocument.Hash(stream);
            if(doc.Digest!=null&&String.Equals(doc.Digest,refDoc.sha256,StringComparison.OrdinalIgnoreCase)&&
                !doc.Citations.Any(c=>c.location==refDoc.location&&c.sha256==refDoc.sha256))doc.Citations.Add(refDoc);
        };
        foreach(var source in item.Part.literature??new List<EvidenceSource>())add(source,true);
        foreach(var source in item.Part.nameSources??new List<EvidenceSource>())add(source,true);
        foreach(var port in item.Part.ports)foreach(var source in port.sources??new List<EvidenceSource>())add(source,false);
        foreach(var edge in project.Links.edges){
            if(!edge.MatchesReview()||edge.review.sources==null)continue;
            if(edge.from.node!=scope&&edge.to.node!=scope){
                string branch=Branch(project,edge.from.node,scope);
                string other=Branch(project,edge.to.node,scope);
                if(branch==other)continue;
            }
            foreach(var source in edge.review.sources)add(source,false);
        }
        var ordered=found.Values.OrderByDescending(d=>d.Citations.Count>0).ThenBy(d=>d.FileName).ThenBy(d=>d.Owner).ToList();
        foreach(var group in ordered.GroupBy(d=>System.IO.Path.GetFileName(d.FileName),StringComparer.OrdinalIgnoreCase)){
            bool duplicate=group.Count()>1;
            foreach(var doc in group){
                doc.Label=group.Key;
                if(duplicate){
                    Item owner;
                    string prefix=project.Items.TryGetValue(doc.Owner,out owner)?owner.Dir.Substring(project.Root.Length).TrimStart('\\','/'):doc.Owner;
                    var folder=System.IO.Path.GetDirectoryName(doc.FileName);
                    var qualifier=System.IO.Path.Combine(prefix??"",folder??"");
                    doc.Label+=" · "+(qualifier.Length==0?"工程根目录":qualifier);
                }
            }
        }
        return ordered;
    }
    static string Branch(Project p,string node,string scope){
        for(string k=node;k!=null;k=p.Items[k].Parent)if(p.Items[k].Parent==scope)return k;
        return null;
    }
    static bool IsReport(Item item,string key){
        string[] tags;return item.Part.documentTags!=null&&item.Part.documentTags.TryGetValue(key,out tags)&&tags!=null&&
            tags.Any(t=>t=="实测记录"||t=="实测汇总"||t=="拓扑复核"||t=="建模注记");
    }
}

public partial class MainForm {
    readonly Dictionary<string,List<LayerLiterature>> documentCache=new Dictionary<string,List<LayerLiterature>>();
    Project documentProject;
    Relations documentRelations;
    ContextMenuStrip activeSourceMenu;
    ListBox inspectorDocumentFiles;
    List<LayerLiterature> ObjectDocuments(string id){
        if(model!=documentProject||model.Links!=documentRelations){
            documentCache.Clear();documentProject=model;documentRelations=model.Links;
        }
        List<LayerLiterature> docs;
        if(!documentCache.TryGetValue(id,out docs))documentCache[id]=docs=LayerLiterature.Collect(model,id);
        return docs;
    }
    static string SourceLocation(EvidenceSource source){return String.IsNullOrWhiteSpace(source.location)?"来源原件":source.location;}
    void OpenCanvasDocument(string id,LayerLiterature doc,Point anchor){
        SelectItem(id,null,true);
        var index=ObjectDocuments(id).IndexOf(doc);
        if(index<0)return;
        inspectorDocumentFiles.SelectedIndex=index;
        if(doc.Path==null){SetStatus("原件缺失 · "+doc.FileName,true);return;}
        if(doc.Citations.Count<=1){ShowOriginal(doc.Path,doc.Citations.FirstOrDefault());return;}
        var menu=new WorkbenchTheme.Menu{ShowImageMargin=false,AccessibleName=doc.FileName+"的引用位置"};
        if(activeSourceMenu!=null)activeSourceMenu.Close();
        activeSourceMenu=menu;
        menu.Items.Add(new ToolStripMenuItem(doc.Label.Replace("&","&&")){Enabled=false});
        menu.Items.Add(new ToolStripSeparator());
        foreach(var c in doc.Citations){
            var citation=c;menu.Items.Add(SourceLocation(c).Replace("&","&&"),null,(s,e)=>Guard(()=>ShowOriginal(doc.Path,citation)));
        }
        menu.Items.Add("文档开头",null,(s,e)=>Guard(()=>ShowOriginal(doc.Path,null)));
        menu.Closed+=(s,e)=>{
            if(activeSourceMenu==menu)activeSourceMenu=null;
            if(IsHandleCreated&&!Disposing)BeginInvoke(new Action(menu.Dispose));else menu.Dispose();
        };
        menu.Show(canvas,anchor);
    }
    void AddObjectLiterature(string id){
        var docs=ObjectDocuments(id);InfoText("对象文献  ·  "+docs.Count,29,true);
        if(docs.Count==0)return;
        var files=new WorkbenchTheme.Rows{Width=Px(210),Height=Px(Math.Min(110,25+20*(docs.Count-1))),IntegralHeight=false,HorizontalScrollbar=true,AccessibleName="对象文献"};
        inspectorDocumentFiles=files;
        foreach(var doc in docs)files.Items.Add(doc.Label+(doc.Path==null?"（缺失）":""));
        var locations=new WorkbenchTheme.Choices{Width=Px(210),DropDownStyle=ComboBoxStyle.DropDownList,AccessibleName="原文位置"};
        var open=Btn("打开原文",()=>{
            if(files.SelectedIndex<0)return;
            var doc=docs[files.SelectedIndex];int n=locations.SelectedIndex;
            if(doc.Path!=null)Guard(()=>ShowOriginal(doc.Path,n>=0&&n<doc.Citations.Count?doc.Citations[n]:null));
        });
        var edit=Btn("修正资料…",()=>{
            if(files.SelectedIndex<0)return;var doc=docs[files.SelectedIndex];
            Guard(()=>EditSourceDocument(model,doc.Owner,doc.FileName));
        });
        var history=Btn("修订历史",()=>{
            if(files.SelectedIndex<0)return;var doc=docs[files.SelectedIndex];
            Guard(()=>ShowSourceHistory(model,doc.DocumentId));
        });
        files.SelectedIndexChanged+=(s,e)=>{
            locations.Items.Clear();int i=files.SelectedIndex;
            if(i<0){open.Enabled=edit.Enabled=history.Enabled=false;return;}
            var doc=docs[i];
            foreach(var c in doc.Citations)locations.Items.Add(SourceLocation(c));
            locations.Items.Add("文档开头");locations.SelectedIndex=0;
            open.Enabled=edit.Enabled=doc.Path!=null;history.Enabled=doc.RevisionId!=null;
            tips.SetToolTip(files,doc.Path==null?"原件缺失":doc.Label+(doc.RevisionId==null?"":" · 当前修订 #"+Project.ShortId(doc.RevisionId)));
        };
        files.DoubleClick+=(s,e)=>open.PerformClick();
        info.Controls.Add(files);info.Controls.Add(locations);info.Controls.Add(open);info.Controls.Add(edit);info.Controls.Add(history);files.SelectedIndex=0;
    }
    void ShowOriginal(string path,EvidenceSource citation){
        ShowOriginalNamed(path,citation,null);
    }
    void ShowOriginalNamed(string path,EvidenceSource citation,string name){
        if(SourceDocument.Supports(path)||SourceDocument.IsImage(path)||(SourceDocument.HasSourceLines(path)&&(citation!=null||!new[]{".svg",".dxf"}.Contains(Path.GetExtension(path).ToLowerInvariant())))){
            string title=name??(citation==null?null:citation.file);
            if(title==null){
                try{var current=model.CurrentSourceDocuments().FirstOrDefault(d=>Project.Eq(d.path,path));if(current!=null)title=current.file;}
                catch(IOException){}catch(InvalidDataException){}
            }
            string caption=Path.GetFileName(title??path);
            ShowPage(PageKey("原文",path,citation==null?"":Project.Json(citation)),()=>new OriginalReader(path,citation){Text=caption});
        }else if(new[]{".doc",".docx",".xls",".xlsx",".ppt",".pptx",".svg",".dxf",".step",".stp"}.Contains(Path.GetExtension(path).ToLowerInvariant()))
            Process.Start(new ProcessStartInfo(path){UseShellExecute=true});
        else OpenFile(path);
    }
    void OpenEdgeSource(EdgeReview review){
        var refs=review.sources.Where(r=>r!=null).ToList();if(refs.Count==0)return;
        var origin=model;
        Action<int> open=i=>{
            var source=refs[i];string path=LayerLiterature.Resolve(origin,source);
            Project.Check(path!=null,"无法在工程中定位引用的来源文件“"+source.file+"”。请核对文件位置、读取权限以及是否有多份匹配的文件。");ShowOriginal(path,source);
        };
        if(refs.Count>1){
            var keys=Enumerable.Range(0,refs.Count).Select(n=>n.ToString()).ToList();
            Pick(PageKey(origin.Root,edgeId),"打开引用原文","选择引用位置",refs.Select(r=>r.file+" · "+r.location).ToArray(),keys,answer=>open(int.Parse(answer)));
        }else open(0);
    }
}
}

