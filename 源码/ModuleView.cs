using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace LayerDesk {
public partial class MainForm {
    Button back;
    readonly TableLayoutPanel moduleBody=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=2,Margin=Padding.Empty};
    readonly TabControl moduleTabs=new TabControl{Dock=DockStyle.Fill,Margin=Padding.Empty};
    readonly TabPage filesPage=new TabPage(),connectionsPage=new TabPage();
    readonly ListView moduleFiles=new ListView(),externalEdges=new ListView();
    readonly TextBox preview=new TextBox{Dock=DockStyle.Fill,ReadOnly=true,Multiline=true,ScrollBars=ScrollBars.Vertical,BackColor=Color.White,BorderStyle=BorderStyle.None};
    bool updatingPane;
    Control BuildModuleBody(){
        moduleBody.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        moduleBody.RowStyles.Add(new RowStyle(SizeType.Percent,100));moduleBody.RowStyles.Add(new RowStyle(SizeType.Absolute,0));
        canvas.Dock=DockStyle.Fill;canvas.Margin=Padding.Empty;
        moduleBody.Controls.Add(canvas,0,0);moduleBody.Controls.Add(moduleTabs,0,1);
        foreach(var list in new[]{moduleFiles,externalEdges}){
            list.Dock=DockStyle.Fill;list.View=View.Details;list.FullRowSelect=true;list.HideSelection=false;list.MultiSelect=false;
        }
        moduleFiles.Columns.Add("文件");moduleFiles.Columns.Add("标签");
        externalEdges.ShowItemToolTips=true;
        externalEdges.Columns.Add("连接");externalEdges.Columns.Add("本对象内的端口");externalEdges.Columns.Add("本对象外的端口");
        moduleFiles.Resize+=(s,e)=>SizeColumns(moduleFiles,new[]{65,35});
        externalEdges.Resize+=(s,e)=>SizeColumns(externalEdges,new[]{25,36,39});
        filesPage.Padding=new Padding(6);filesPage.Controls.Add(preview);filesPage.Controls.Add(moduleFiles);
        connectionsPage.Controls.Add(externalEdges);
        moduleFiles.SelectedIndexChanged+=(s,e)=>{
            if(updatingPane||moduleFiles.SelectedItems.Count==0)return;
            var file=(string)moduleFiles.SelectedItems[0].Tag;
            SetSelection(canvas.Scope,null,true,file);ReadPreview(file);
        };
        moduleFiles.ItemActivate+=(s,e)=>{if(moduleFiles.SelectedItems.Count>0)Guard(()=>OpenEntry((string)moduleFiles.SelectedItems[0].Tag));};
        externalEdges.SelectedIndexChanged+=(s,e)=>{if(!updatingPane&&externalEdges.SelectedItems.Count>0)SelectItem(null,((Edge)externalEdges.SelectedItems[0].Tag).id,true);};
        externalEdges.ItemActivate+=(s,e)=>{
            if(externalEdges.SelectedItems.Count==0)return;var edge=(Edge)externalEdges.SelectedItems[0].Tag;
            FollowEdge(edge,model.Below(edge.from.node,canvas.Scope)?edge.to:edge.from);
        };
        Disposed+=(s,e)=>{filesPage.Dispose();connectionsPage.Dispose();};
        return moduleBody;
    }
    static void SizeColumns(ListView list,int[] weights){
        int width=Math.Max(80,list.ClientSize.Width-SystemInformation.VerticalScrollBarWidth-3);
        for(int i=0;i<weights.Length;i++)list.Columns[i].Width=width*weights[i]/100;
    }
    void GoUp(){
        string parent=model.Items[canvas.Scope].Parent;if(parent!=null)Navigate(parent,null,true);
    }
    void OpenTreeRow(TreeNode node){
        var e=(Entry)node.Tag;
        var preferred=model.Items[e.Id].Part.preferredDimension;
        if(!dimensionChosen&&canvas.Mode!="示意图"&&e.Id!=canvas.Scope&&model.Dimension(preferred)&&preferred!=canvas.Mode){canvas.SetMode(preferred);SetModeButtons();}
        Navigate(e.Id,e.Folder?null:e.File,false);
    }
    void FollowEdge(Edge edge,End end){
        Navigate(end.node,null,true);SelectItem(null,edge.id,true);
    }
    void Navigate(string id,string file,bool sync){
        bool changed=id!=canvas.Scope;canvas.SetScope(id);
        SetSelection(id,null,sync,file);
        if(changed||file!=null)UpdateModulePane();
    }
    string ModulePath(string id){
        var trail=new Stack<string>();for(string k=id;k!=null;k=model.Items[k].Parent)trail.Push(model.Items[k].Part.name);
        return String.Join("  ›  ",trail);
    }
    void ReadPreview(string file){
        if(!preview.Visible)return;
        string ext=Path.GetExtension(file).ToLowerInvariant();
        if(ext!=".txt"&&ext!=".md"){preview.Text=UsesOriginalReader(file)||OpensFile(file)?"双击文件可打开查看。":"双击可在文件夹中找到这个文件。";return;}
        try{
            using(var reader=File.OpenText(file)){
                var buffer=new char[16000];int count=reader.ReadBlock(buffer,0,buffer.Length);
                preview.Text=new string(buffer,0,count).Replace("\r\n","\n").Replace("\n","\r\n")+
                    (reader.Peek()<0?"":"\r\n\r\n这里只显示部分内容。双击文件可阅读全文。");
                preview.Select(0,0);preview.ScrollToCaret();
            }
        }catch(IOException ex){preview.Text=ex.Message;}catch(UnauthorizedAccessException ex){preview.Text=ex.Message;}
    }
    void UpdateModulePane(){
        string id=canvas.Scope;var item=model.Items[id];bool local=id!=model.RootId;
        UpdateLayerCanvas();
        modeTitle.Text=local?ModeName+"  /  "+item.Part.name:ModeName+"拓扑";
        tips.SetToolTip(modeTitle,ModulePath(id));back.Visible=local;
        var previousTab=moduleTabs.SelectedTab;
        updatingPane=true;moduleBody.SuspendLayout();moduleFiles.BeginUpdate();externalEdges.BeginUpdate();
        string first=null;bool full=false;
        try{
            moduleFiles.Items.Clear();externalEdges.Items.Clear();moduleTabs.TabPages.Clear();preview.Clear();
            if(local){
                var literature=new HashSet<string>(ObjectDocuments(id).Where(d=>d.Owner==id).Select(d=>d.FileName),StringComparer.OrdinalIgnoreCase);
                foreach(string path in item.Files.Where(f=>!literature.Contains(Project.DocumentKey(item,f)))){
                    string key=Project.DocumentKey(item,path);string[] tags;
                    string label=item.Part.documentTags!=null&&item.Part.documentTags.TryGetValue(key,out tags)&&tags!=null?String.Join(" · ",tags):"";
                    moduleFiles.Items.Add(new ListViewItem(new[]{key,label}){Tag=path});
                }
                foreach(var edge in model.Links.edges.Where(x=>x.dimension==canvas.Mode)){
                    if(edge.MatchesReview()&&!Project.InContext(edge.review.condition,canvas.Model.viewContext))continue;
                    bool fromHere=model.Below(edge.from.node,id),toHere=model.Below(edge.to.node,id);
                    if(fromHere==toHere)continue;
                    var inside=fromHere?edge.from:edge.to;var outside=fromHere?edge.to:edge.from;
                    var connection=new ListViewItem(new[]{edge.name,EndLabel(inside),EndLabel(outside)}){Tag=edge};
                    connection.ToolTipText=ModulePath(inside.node)+" / "+EndpointPort(inside)+"  ↔  "+ModulePath(outside.node)+" / "+EndpointPort(outside);
                    externalEdges.Items.Add(connection);
                }
            }
            if(moduleFiles.Items.Count>0){filesPage.Text="其他资料 ("+moduleFiles.Items.Count+")";moduleTabs.TabPages.Add(filesPage);}
            if(externalEdges.Items.Count>0){connectionsPage.Text="对外连接 ("+externalEdges.Items.Count+")";moduleTabs.TabPages.Add(connectionsPage);}
            if(selectedFile!=null&&moduleFiles.Items.Count>0)moduleTabs.SelectedTab=filesPage;
            else if(previousTab==connectionsPage&&moduleTabs.TabPages.Contains(previousTab))moduleTabs.SelectedTab=previousTab;
            var row=moduleBody.RowStyles[1];
            full=canvas.Model==model&&local&&ObjectDocuments(id).Count==0&&moduleFiles.Items.Count>0&&model.Children(id).Count==0&&!item.Part.ports.Any(p=>p.dimension==canvas.Mode);
            moduleBody.RowStyles[0].SizeType=full?SizeType.Absolute:SizeType.Percent;moduleBody.RowStyles[0].Height=full?0:100;
            row.SizeType=full?SizeType.Percent:SizeType.Absolute;row.Height=full?100:(moduleTabs.TabCount>0?Px(126):0);
            canvas.Visible=!full;moduleTabs.Visible=moduleTabs.TabCount>0;
            if(full&&selectedFile==null&&item.Part.documentTags!=null&&item.Part.documentTags.Values.Any(t=>t!=null&&t.Contains("自动选页"))&&moduleTabs.TabPages.Contains(filesPage))moduleTabs.SelectedTab=filesPage;
            moduleFiles.Dock=full?DockStyle.Top:DockStyle.Fill;
            if(full)moduleFiles.Height=Px(Math.Min(150,34+moduleFiles.Items.Count*25));
            preview.Visible=full;
            if(moduleFiles.Items.Count>0){
                var entries=moduleFiles.Items.Cast<ListViewItem>();
                var initial=entries.FirstOrDefault(x=>(string)x.Tag==selectedFile)
                    ??entries.FirstOrDefault(x=>{
                        string[] tags;return item.Part.documentTags!=null&&item.Part.documentTags.TryGetValue(x.Text,out tags)&&tags!=null&&tags.Contains("自动选页");
                    })
                    ??entries.FirstOrDefault(x=>Path.GetExtension((string)x.Tag).Equals(".txt",StringComparison.OrdinalIgnoreCase))
                    ??moduleFiles.Items[0];
                initial.Selected=true;first=(string)initial.Tag;
            }
        }finally{externalEdges.EndUpdate();moduleFiles.EndUpdate();moduleBody.ResumeLayout(true);updatingPane=false;}
        if(full&&first!=null)ReadPreview(first);
    }
}
}
