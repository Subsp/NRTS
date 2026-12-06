using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

namespace LayerDesk {
internal static class SlideExport {
    internal static void CheckCancelled(){
        string marker=Environment.GetEnvironmentVariable("NRTS_SLIDE_CANCEL");
        if(!String.IsNullOrEmpty(marker)&&File.Exists(marker))throw new OperationCanceledException("演示文稿转换已取消。");
    }
    static void Release(object item){if(item!=null&&Marshal.IsComObject(item))Marshal.ReleaseComObject(item);}
    internal static void WritePdf(string source,string output){
        ManagedProject.RequireUnmanagedDestination(output);
        CheckCancelled();
        source=Path.GetFullPath(source);output=Path.GetFullPath(output);
        Project.Check(SourceDocument.IsPresentation(source)&&!File.Exists(output),"需要 .pptx 来源及新的导出路径。");
        // Keep the validated bytes stable until PowerPoint opens the read-only, untitled copy.
        using(var input=new FileStream(source,FileMode.Open,FileAccess.Read,FileShare.Read)){
            Project.Check(input.Length<=64L*1024*1024,"演示原件超过读取上限。");
            using(var snapshot=new MemoryStream()){input.CopyTo(snapshot);SourceDocument.ValidateSlidePackage(snapshot.ToArray());}
            var type=Type.GetTypeFromProgID("PowerPoint.Application");
            if(type==null)throw new InvalidOperationException("无法调用 PowerPoint。请确认已安装桌面版 PowerPoint，并且可以正常打开。");
            dynamic office=null,documents=null,deck=null,slides=null;
            string stage=Path.Combine(Path.GetDirectoryName(output),".nrts-"+Project.Key()+".pdf");
            try{
                CheckCancelled();
                office=Activator.CreateInstance(type);documents=office.Presentations;
                // PowerPoint can return an existing user session. Work only on this deck:
                // no application-wide security changes, Quit, or enumerator held past export.
                deck=documents.Open(source,-1,-1,0);CheckCancelled();
                slides=deck.Slides;
                int count=slides.Count;
                for(int i=1;i<=count;i++){
                    CheckCancelled();dynamic slide=null,transition=null;
                    try{slide=slides.Item(i);transition=slide.SlideShowTransition;if(transition.Hidden==-1)transition.Hidden=0;}
                    finally{Release(transition);Release(slide);}
                }
#if NRTS_OFFICE_PROBE
                string barrier=Environment.GetEnvironmentVariable("NRTS_TEST_OFFICE_BARRIER");
                if(!String.IsNullOrEmpty(barrier)){
                    File.WriteAllText(barrier,"owned deck open");
                    while(!File.Exists(barrier+".release")){CheckCancelled();Thread.Sleep(25);}
                }
#endif
                CheckCancelled();deck.SaveAs(stage,32);CheckCancelled();File.Move(stage,output);
            }finally{
                Release(slides);
                try{if(deck!=null)try{deck.Saved=-1;deck.Close();}finally{Release(deck);}}
                finally{Release(documents);Release(office);if(File.Exists(stage))File.Delete(stage);}
            }
        }
    }
}
}
