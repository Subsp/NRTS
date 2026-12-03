using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Windows.Forms;

namespace LayerDesk {
public partial class MainForm {
    void ShowTopologyVersions(){
        var origin=model;var fresh=new Project(origin.Root);var versions=fresh.TopologyVersions();
        var page=Dialog("拓扑版本",700,410);
        var currentVersion=versions.FirstOrDefault(v=>v.isCurrent);
        var top=LabelOf(versions.Count==0?"应用图中建议后，会在这里记录拓扑版本。":fresh.CurrentSourcesDifferFromTopology()?"资料已有新修订，当前拓扑尚未更新。可回到主图点击“一键建立”。":
            currentVersion!=null&&!currentVersion.canUndo?"工程在这次应用后已有修改，请查看下方说明。":"主画布显示当前工程的拓扑。旧资料和历史记录会保留。",Sub,10);
        top.Dock=DockStyle.Top;top.Height=44;top.Padding=new Padding(10,6,6,0);
        var list=new WorkbenchTheme.Rows{Dock=DockStyle.Fill,HorizontalScrollbar=true};
        foreach(var version in versions){
            DateTime time;string when=DateTime.TryParse(version.createdUtc,out time)?time.ToLocalTime().ToString("yyyy-MM-dd HH:mm"):version.createdUtc;
            list.Items.Add((version.isCurrent?"当前 · ":"")+when+" · "+version.title+" · #"+Project.ShortId(version.id));
        }
        var bottom=new FlowLayoutPanel{Dock=DockStyle.Bottom,AutoSize=true,WrapContents=true,Padding=new Padding(8)};
        var reason=LabelOf("",Sub,9);reason.Width=650;reason.Height=38;
        var undoButton=Btn("撤销这次应用",()=>{});undoButton.Enabled=false;
        undoButton.Click+=(s,e)=>{
            if(list.SelectedIndex<0)return;var version=versions[list.SelectedIndex];
            WorkbenchNotice.Confirm(this,"将恢复到“"+version.title+"”应用前的拓扑。画布位置和资料历史保留。", "撤销这次拓扑应用", "撤销这次应用",()=>{
                var current=new Project(origin.Root);current.UndoLastTopologyApplication(version.id);
                var errors=new List<string>();
                foreach(var work in graphWorkspaces.Values.Where(w=>Project.Eq(w.Root,origin.Root)))foreach(var draft in work.Drafts.Values){
                    try{draft.OnTopologyUndone(version.id);}catch(Exception ex){errors.Add(ex.GetBaseException().Message);}
                }
                if(IsCurrent(origin)){try{Reload(false);RefreshGraphCanvas();}catch(Exception ex){errors.Add("工程刷新失败："+ex.GetBaseException().Message);}}
                SetStatus(errors.Count==0?"已撤销这次应用，相关建议需要重新检查。":"已撤销拓扑应用；部分建议未能刷新，请重新打开对应建议。"+String.Join("；",errors.Distinct()),errors.Count>0);
                page.Close();
            });
        };
        list.SelectedIndexChanged+=(s,e)=>{
            var selectedVersion=list.SelectedIndex<0?null:versions[list.SelectedIndex];
            undoButton.Enabled=selectedVersion!=null&&selectedVersion.canUndo;
            reason.Text=selectedVersion==null?"":selectedVersion.canUndo?"可撤销这次应用，恢复到应用前的完整拓扑。":selectedVersion.blockingReason;
        };
        bottom.Controls.Add(reason);bottom.SetFlowBreak(reason,true);bottom.Controls.Add(undoButton);bottom.Controls.Add(Btn("关闭",page.Close));
        page.Controls.Add(list);page.Controls.Add(bottom);page.Controls.Add(top);
        if(list.Items.Count>0)list.SelectedIndex=0;
        ShowPage(PageKey("拓扑版本",origin.Root),page);
    }
}
}
