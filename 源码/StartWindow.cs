using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows.Forms;
using System.Drawing;
namespace LayerDesk {
internal sealed class StartWindow:WorkbenchForm {
    internal sealed class PackageInfo {public Dictionary<string,string> files;}
    internal static string[] Missing(string root){
        var manifest=Path.Combine(root,"发行清单.json");
        if(!File.Exists(manifest))return new[]{"发行清单.json"};
        var data=Project.Decode<PackageInfo>(File.ReadAllText(manifest));Project.Check(data!=null&&data.files!=null,"发行清单无法读取。");
        return data.files.Keys.Where(k=>!File.Exists(Path.Combine(root,k))).OrderBy(k=>k).ToArray();
    }
    readonly Label hint=new Label{Dock=DockStyle.Fill,AutoEllipsis=true};
    internal string SelectedProject;
    internal StartWindow(string message){
        Text=WorkbenchBrand.Title;StartPosition=FormStartPosition.CenterScreen;ClientSize=new Size(570,245);Font=SystemFonts.MessageBoxFont;
        var panel=new TableLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(24),RowCount=3,ColumnCount=1};
        panel.RowStyles.Add(new RowStyle(SizeType.Absolute,40));panel.RowStyles.Add(new RowStyle(SizeType.Percent,100));panel.RowStyles.Add(new RowStyle(SizeType.Absolute,45));
        panel.Controls.Add(new Label{Text="NRTS  /  工程工作台",Dock=DockStyle.Fill,Font=new Font(Font.FontFamily,17,FontStyle.Bold)},0,0);
        hint.Text=message??"选择工程目录，或新建一个工程开始整理资料。";panel.Controls.Add(hint,0,1);
        var row=new FlowLayoutPanel{Dock=DockStyle.Fill};
        var open=new Button{Text="打开工程",AutoSize=true};var create=new Button{Text="新建工程",AutoSize=true};
        WorkbenchTheme.Primary(open);row.Controls.Add(open);row.Controls.Add(create);
        open.Click+=(s,e)=>Browse("打开",()=>new FolderBrowserDialog{Description="选择含 对象.json 的工程目录"},SelectProject);
        create.Click+=(s,e)=>Browse("新建",()=>new SaveFileDialog{Title="选择父目录并填写新工程文件夹名称",FileName="新工程",AddExtension=false},
            path=>SelectProject(Project.Create(Path.GetDirectoryName(path),Path.GetFileName(path))));
        panel.Controls.Add(row,0,2);Controls.Add(panel);
    }
    void SelectProject(string path){try{Project.Check(File.Exists(Path.Combine(path,Project.ObjectFile)),"所选目录缺少 对象.json。");new Project(path);SelectedProject=path;Close();}catch(Exception ex){hint.Text=ex.Message;}}
}
}
