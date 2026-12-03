using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.Linq;
using System.Windows.Forms;

namespace LayerDesk {
public partial class MainForm {
    readonly ComboBox dimensionPick=new WorkbenchTheme.Choices{DropDownStyle=ComboBoxStyle.DropDownList,Width=118,Margin=new Padding(0,6,5,0),AccessibleName="当前图类型"};
    readonly LinkLabel dimensionHelp=new LinkLabel{Dock=DockStyle.Bottom,Height=28,AutoEllipsis=true,TextAlign=ContentAlignment.MiddleLeft,Padding=new Padding(10,0,0,0)};
    bool fillingDimensions,dimensionChosen;
    string ModeName {get{return model.DimensionName(canvas.Mode);}}
    void BuildDimensionPicker(FlowLayoutPanel toolbar){
        toolbar.Controls.Add(dimensionPick);
        dimensionPick.SelectedIndexChanged+=(s,e)=>{
            if(!fillingDimensions&&dimensionPick.SelectedItem!=null){dimensionChosen=true;Mode(((KeyValuePair<string,DimensionDefinition>)dimensionPick.SelectedItem).Key);}
        };
        var menu=new WorkbenchTheme.Menu();var manage=Btn("图类型设置 ▾",()=>{});
        manage.Click+=(s,e)=>menu.Show(manage,new Point(0,manage.Height));
        menu.Items.Add("新建图类型…",null,(s,e)=>Guard(()=>EditDimension(null)));
        menu.Items.Add("编辑当前图类型…",null,(s,e)=>Guard(()=>EditDimension(canvas.Mode)));
        menu.Items.Add("预览当前图类型的默认规则…",null,(s,e)=>Guard(()=>{
            RequireFormalEdit();string id=canvas.Mode;var original=model;var value=model.CurrentDefault(id);
            Project.Check(value!=null,"这个自定义图类型没有随软件发布的默认规则。");
            var dialog=Dialog("预览并采用默认规则",660,510);
            var body=new TextBox{Dock=DockStyle.Fill,Multiline=true,ReadOnly=true,ScrollBars=ScrollBars.Vertical,Text=
                "工程当前规则\r\n"+Describe(model.Registry.dimensions[id])+"\r\n\r\n软件默认规则\r\n"+Describe(value)+
                "\r\n\r\n采用后记录变更。已采纳关系保留，可按新规则复核。"};
            dialog.Controls.Add(body);
            DialogButtons(dialog,"采用此规则",()=>{RequireFormalEdit();original.SaveDimension(id,value,"采用软件默认规则");RefreshAfter(original,"已保存规则决定");});
            ShowPage(PageKey("规则预览",original.Root,id),dialog);
        }));
        menu.Items.Add("图类型修改记录…",null,(s,e)=>ShowDimensionHistory());
        toolbar.Controls.Add(manage);Disposed+=(s,e)=>menu.Dispose();
    }
    void SetModeButtons(){
        fillingDimensions=true;
        try{
            dimensionPick.Items.Clear();
            dimensionPick.DisplayMember="Value";
            foreach(var pair in model.Registry.dimensions){
                var index=dimensionPick.Items.Add(pair);
                if(pair.Key==canvas.Mode)dimensionPick.SelectedIndex=index;
            }
        }finally{fillingDimensions=false;}
        var d=model.Registry.dimensions[canvas.Mode];
        dimensionHelp.Text=ModeName+" · "+(String.IsNullOrWhiteSpace(d.question)?"还未填写生成要求":d.question);
        tips.SetToolTip(dimensionHelp,"查看端点说明、关系类型和可用依据");
    }
    Control BuildDimensionHelp(){
        dimensionHelp.LinkColor=TextInk;dimensionHelp.ActiveLinkColor=Sub;dimensionHelp.LinkBehavior=LinkBehavior.HoverUnderline;
        dimensionHelp.LinkClicked+=(s,e)=>TextDialog(ModeName+" · 生成规则",Describe(model.Registry.dimensions[canvas.Mode]),false,null);
        return dimensionHelp;
    }
    static string Describe(DimensionDefinition d){
        return String.Join("\r\n",new[]{"图类型名称　"+d.name,"生成要求　"+d.question,"端点说明　"+d.endpoints,
            "关系类型　"+String.Join("、",d.types??new string[0]),"依据类型　"+String.Join("、",d.basis??new string[0]),"不包含的内容　"+d.exclude});
    }
    void ShowDimensionHistory(){
        var lines=new List<string>();
        foreach(var h in model.Registry.history.AsEnumerable().Reverse()){
            DateTimeOffset time;
            var stamp=DateTimeOffset.TryParse(h.utc,out time)?time.ToLocalTime().ToString("yyyy-MM-dd HH:mm:ss"):h.utc;
            lines.Add(stamp+"  ·  "+(h.decision??(h.before==null?"新建":"编辑"))+"  ·  "+h.after.name+" · 适用关系 "+h.affectedRelations);
            if(h.before!=null)lines.Add("修改前\r\n"+Describe(h.before));
            lines.Add((h.before==null?"":"修改后\r\n")+Describe(h.after));
            lines.Add("");
        }
        TextDialog("图类型修改记录",lines.Count>0?String.Join("\r\n",lines):"这个工程还没有图类型修改记录。",false,null);
    }
    void EditDimension(string id){RequireFormalEdit();
        var original=model;var d=id==null?new DimensionDefinition():original.Registry.dimensions[id];string saved=null;
        var f=Dialog(id==null?"新建图类型":"编辑图类型 · "+d.name,620,510);
            f.FormBorderStyle=FormBorderStyle.Sizable;f.MaximizeBox=true;f.MinimumSize=new Size(420,320);
            var table=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=7,AutoScroll=true,Padding=new Padding(4)};
            table.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,112));table.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
            var labels=new[]{"图类型名称","生成要求","端点说明","关系类型","依据类型","不包含的内容"};
            var values=new[]{d.name,d.question,d.endpoints,String.Join("、",d.types??new string[0]),String.Join("、",d.basis??new string[0]),d.exclude};
            var fields=new List<TextBox>();
            for(int i=0;i<labels.Length;i++){
                table.RowStyles.Add(new RowStyle(SizeType.Absolute,i==0?38:56));
                table.Controls.Add(new Label{Text=labels[i],AutoSize=true,Anchor=AnchorStyles.Left},0,i);
                var box=new TextBox{Text=values[i]??"",Dock=DockStyle.Fill,Multiline=i!=0,ScrollBars=i==0?ScrollBars.None:ScrollBars.Vertical};
                fields.Add(box);table.Controls.Add(box,1,i);
            }
            var hint=new Label{Text="可先只填名称并保存。要用来生成建议，还需填写生成要求、端点说明、关系类型和依据类型。多个类型可用顿号或换行分隔。",AutoSize=true,ForeColor=Sub,Dock=DockStyle.Top};
            table.Controls.Add(hint,0,6);table.SetColumnSpan(hint,2);f.Controls.Add(table);
            Func<string,string[]> split=t=>t.Split(new[]{'、','，',',','\r','\n'},StringSplitOptions.RemoveEmptyEntries);
            string openedMode=canvas.Mode;
            DialogButtons(f,"保存",()=>{RequireFormalEdit();saved=original.SaveDimension(id,new DimensionDefinition{name=fields[0].Text,question=fields[1].Text,endpoints=fields[2].Text,types=split(fields[3].Text),basis=split(fields[4].Text),exclude=fields[5].Text});
                if(IsCurrent(original)){bool follow=canvas.Mode==openedMode;Reload(false);if(follow)Mode(saved);SetStatus("图类型设置与修改记录已保存");}});
            ShowPage(PageKey("维度",original.Root,id),f);
    }
}
}
