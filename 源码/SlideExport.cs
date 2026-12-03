using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

namespace LayerDesk {
internal static class SlideExport {
    internal static void WritePdf(string source,string output){
        var type=Type.GetTypeFromProgID("PowerPoint.Application");
        if(type==null)throw new InvalidOperationException("当前电脑缺少 PowerPoint 图页渲染程序。");
        dynamic office=Activator.CreateInstance(type);
        dynamic deck=null,documents=null;
        try{
            documents=office.Presentations;
            using(var gate=new Mutex(false,@"Local\NRTS-PowerPoint-Open")){
                bool held=false;
                try{
                    try{held=gate.WaitOne(TimeSpan.FromSeconds(45));}catch(AbandonedMutexException){held=true;}
                    if(!held)throw new TimeoutException("PowerPoint 正在打开其他原件，请重试。");
                    int security=office.AutomationSecurity;
                    try{office.AutomationSecurity=3;deck=documents.Open(Path.GetFullPath(source),-1,-1,0);}
                    finally{office.AutomationSecurity=security;}
                }finally{if(held)gate.ReleaseMutex();}
            }
            // PDF export normally skips hidden slides. In this temporary copy, keep their original indices.
            foreach(dynamic slide in deck.Slides){
                try{if(slide.SlideShowTransition.Hidden==-1)slide.SlideShowTransition.Hidden=0;}
                finally{Marshal.ReleaseComObject(slide);}
            }
            deck.SaveAs(Path.GetFullPath(output),32);
        }finally{
            try{if(deck!=null){try{deck.Saved=-1;deck.Close();}finally{Marshal.ReleaseComObject(deck);}}}
            finally{if(documents!=null)Marshal.ReleaseComObject(documents);Marshal.ReleaseComObject(office);}
        }
    }
}
}
