using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace LayerDesk {
internal sealed class BoardProgress : Control {
    readonly HashSet<string> read = new HashSet<string>(StringComparer.Ordinal);
    int phase, available,workers,groups,finishedGroups;
    long lastLength=-1;
    bool failed;
    static readonly JavaScriptSerializer serializer = new JavaScriptSerializer();
    public int Completed { get { return phase + read.Count; } }
    public int Total { get { return 4 + (phase < 2 ? Math.Max(available,read.Count) : read.Count); } }

    public BoardProgress(){
        DoubleBuffered=true; Dock=DockStyle.Fill; AccessibleRole=AccessibleRole.ProgressBar;
        AccessibleName="一键建立进度"; Margin=new Padding(3,0,3,0); ResetRun();
    }
    public void ResetRun(){phase=available=workers=groups=finishedGroups=0;lastLength=-1;read.Clear();failed=false;UpdateCaption();}
    public void RefreshFrom(string directory){
        if(String.IsNullOrEmpty(directory))return;
        string file=Path.Combine(directory,"建立进度.jsonl");
        if(!File.Exists(file))return;
        // A run writes one short line per distinct original, plus three milestones.
        string journal;
        try{using(var stream=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete)){
            long length=stream.Length;if(length==lastLength)return;
            using(var reader=new StreamReader(stream,Encoding.UTF8))journal=reader.ReadToEnd();
            lastLength=length;
        }}catch(IOException){return;}catch(UnauthorizedAccessException){return;}
        int end=journal.LastIndexOf('\n'); if(end<0)return;
        foreach(string line in journal.Substring(0,end).Split('\n')){
            Dictionary<string,object> ev;
            try{ev=serializer.Deserialize<Dictionary<string,object>>(line);}
            catch(ArgumentException){continue;}catch(InvalidOperationException){continue;}
            object task,value;if(ev==null||!ev.TryGetValue("task",out task))continue;
            ev.TryGetValue("value",out value);
            switch(task as string){
                case "catalog":
                    if(value is int&&(int)value>=0){available=(int)value;phase=Math.Max(phase,1);}break;
                case "read": if(value is string)read.Add((string)value);break;
                case "parallel":
                    var settings=value as Dictionary<string,object>;
                    if(settings!=null){object w,g;
                        if(settings.TryGetValue("workers",out w)&&w is int)workers=(int)w;
                        if(settings.TryGetValue("groups",out g)&&g is int)groups=(int)g;}
                    break;
                case "batch": if(value is int)finishedGroups=Math.Max(finishedGroups,(int)value);break;
                case "proposal": phase=Math.Max(phase,2);break;
                case "validated": phase=Math.Max(phase,3);break;
            }
        }
        UpdateCaption();
    }
    public void Finish(bool success){if(success)phase=4;else failed=true;UpdateCaption();}
    void UpdateCaption(){
        string[] states={"正在读取工程信息","正在读取资料并生成建议","正在检查生成结果","正在载入建议","建议已载入，请查看并确认"};
        if(groups>0)states[1]=finishedGroups<groups?"正在分组读取资料（同时最多 "+workers+" 个任务） · 已结束 "+finishedGroups+"/"+groups+" 组":"正在汇总各份资料中的建议";
        string caption=failed?"生成未完成":states[phase];
        if(phase>0)caption+="   ·   已读取过 "+read.Count+"/"+available+" 份资料";
        if(phase>=2&&available>read.Count)caption+="（本次未读取 "+(available-read.Count)+" 份）";
        if(Text!=caption){Text=caption;AccessibleDescription=caption;Invalidate();}
    }
    protected override void OnPaint(PaintEventArgs e){
        int scale=Math.Max(1,(int)Math.Round(DeviceDpi/96.0*4));
        var track=new Rectangle(0,Height-scale-3,ClientSize.Width,scale);
        if(track.Width<=0||track.Top<0)return;
        TextRenderer.DrawText(e.Graphics,Text,Font,new Rectangle(0,0,Width,track.Top),WorkbenchTheme.Ink,
            TextFormatFlags.Left|TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPrefix);
        using(var baseBrush=new SolidBrush(WorkbenchTheme.Rule))e.Graphics.FillRectangle(baseBrush,track);
        track.Width=(int)((long)track.Width*Completed/Math.Max(1,Total));
        using(var ink=new SolidBrush(failed?Color.Firebrick:WorkbenchTheme.Amber))e.Graphics.FillRectangle(ink,track);
    }
}
}
