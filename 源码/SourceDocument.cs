using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Threading;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace LayerDesk {
public sealed class SourceDocument {
    public string FileName, Digest;
    public string[] Pages;
    public string Locator {get{return IsPresentation(FileName)||Path.GetExtension(FileName).Equals(".pdf",StringComparison.OrdinalIgnoreCase)?"页":"段";}}
    internal static bool IsPresentation(string file){return String.Equals(Path.GetExtension(file),".pptx",StringComparison.OrdinalIgnoreCase);}
    internal static bool IsImage(string file){return new[]{".png",".jpg",".jpeg",".webp"}.Contains(Path.GetExtension(file).ToLowerInvariant());}
    internal static byte[] ImagePage(byte[] bytes,bool check=false,CancellationToken cancel=default(CancellationToken)){return ReadNative("image_page.py",check?"check":"render",bytes,cancel);}
    public static bool Supports(string path){return IsPresentation(path)||new[]{".pdf",".txt",".md"}.Contains(Path.GetExtension(path).ToLowerInvariant());}
    internal static bool IsEasyEda(string path){
        string ext=Path.GetExtension(path);return String.Equals(ext,".epro",StringComparison.OrdinalIgnoreCase)||String.Equals(ext,".epro2",StringComparison.OrdinalIgnoreCase);
    }
    internal static string PythonRuntime(){
        string runtime=Environment.GetEnvironmentVariable("LAYERDESK_PYTHON");
        if(!String.IsNullOrWhiteSpace(runtime)){Project.Check(File.Exists(runtime),"LAYERDESK_PYTHON 指定的解释器不存在："+runtime+"。请修正路径或运行 环境检查.ps1。");return runtime;}
        var bundled=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),@".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe");
        return File.Exists(bundled)?bundled:"python.exe";
    }
    internal static string[] DesignLines(byte[] archive,CancellationToken cancel=default(CancellationToken)){
        return Encoding.UTF8.GetString(ReadNative("easyeda.py","",archive,cancel)).TrimEnd('\n').Split('\n');
    }
    internal static string KnowledgeDesignWindow(byte[] archive,int start,int end){
        string mode=String.Format(System.Globalization.CultureInfo.InvariantCulture,"--knowledge-window {0} {1}",start,end);
        var result=(System.Collections.Generic.Dictionary<string,object>)NativeFactJson.Read(
            ReadNative("easyeda.py",mode,archive,CancellationToken.None));
        KnowledgeData.Require(result.ContainsKey("text"),"knowledge.locator","Native design window is out of range or exceeds its budget.","locator");
        return KnowledgeData.Text(result,"text");
    }
    internal static NativeDesignSnapshot DesignSnapshot(byte[] archive){
        return new NativeDesignSnapshot(Encoding.UTF8.GetString(ReadNative("easyeda.py","--scoped",archive,CancellationToken.None)));
    }
    internal static string[] SlideText(byte[] bytes,CancellationToken cancel=default(CancellationToken)){
        return Project.Decode<string[]>(Encoding.UTF8.GetString(ReadNative("slides.py","text",bytes,cancel)));
    }
    internal static void ValidateSlidePackage(byte[] data){ReadNative("slides.py","validate",data,CancellationToken.None);}
    internal static byte[] SlidePdf(byte[] bytes,CancellationToken cancel=default(CancellationToken)){
        cancel.ThrowIfCancellationRequested();
        string marker=Path.Combine(Path.GetTempPath(),"nrts-slide-cancel-"+Guid.NewGuid().ToString("N"));
        ManagedProject.RequireUnmanagedDestination(marker);
        using(var deadline=new CancellationTokenSource())
        using(cancel.Register(()=>{
            try{File.WriteAllText(marker,"cancel");}catch(IOException){}
            // Give the automation worker time to close only its own document.
            deadline.CancelAfter(12000);
        })){
            try{return ReadNative("slides.py","render",bytes,deadline.Token,marker);}
            finally{if(File.Exists(marker))File.Delete(marker);cancel.ThrowIfCancellationRequested();}
        }
    }
    static byte[] ReadNative(string script,string mode,byte[] bytes,CancellationToken cancel,string cancelMarker=null){
        var path=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"智能体",script);
        var start=new System.Diagnostics.ProcessStartInfo(PythonRuntime(),"-B "+TopologyTask.Quote(path)+" "+mode){
            UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,
            StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
        start.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";
        if(cancelMarker!=null)start.EnvironmentVariables["NRTS_SLIDE_CANCEL"]=cancelMarker;
        try{return OwnedProcess.Run(start,bytes,cancel,180000);}
        catch(IOException ex){throw new IOException("未能完成来源文件处理。请根据以下错误检查文件及读取环境，再重试。"+Environment.NewLine+ex.Message,ex);}
    }
    static readonly HashSet<string> lineExtensions=new HashSet<string>(StringComparer.OrdinalIgnoreCase){
        ".txt",".md",".csv",".tsv",".svg",".dxf",".net",".kicad_sch",".c",".h",".cpp",".hpp",".cs",".py",".rs",".js",".ts",
        ".json",".jsonl",".yaml",".yml",".toml",".ini",".cfg",".xml",".log"};
    public static bool HasSourceLines(string path){return IsEasyEda(path)||lineExtensions.Contains(Path.GetExtension(path));}
    public static string Hash(Stream stream){using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();}
    public static SourceDocument Open(string file){return Open(file,CancellationToken.None);}
    internal static SourceDocument Open(string file,CancellationToken cancel){
        cancel.ThrowIfCancellationRequested();
        Project.Check(Supports(file),"此格式暂不支持参数提取。请选择 PowerPoint 演示文稿（.pptx）、含文字的 PDF、Markdown（.md）或纯文本（.txt）文件。");
        byte[] data=ReadSnapshot(file,cancel);string[] pages;
        if(IsPresentation(file))pages=SlideText(data,cancel);
        else if(Path.GetExtension(file).Equals(".pdf",StringComparison.OrdinalIgnoreCase))pages=PdfPages.Read(data,cancel);
        else pages=TextSections(DecodeText(data)).ToArray();
        Project.Check(pages.Any(s=>!String.IsNullOrWhiteSpace(s)),"未能从这份资料中提取到文字。请检查文件内容；如果是扫描件或以图片为主的文档，请先在外部完成文字识别，再导入处理后的文件。");
        using(var stream=new MemoryStream(data))return new SourceDocument{FileName=Path.GetFileName(file),Digest=Hash(stream),Pages=pages};
    }
    internal static string DecodeText(byte[] data){
        if(data.Length>=2&&data[0]==0xff&&data[1]==0xfe)return new UnicodeEncoding(false,true,true).GetString(data,2,data.Length-2);
        if(data.Length>=2&&data[0]==0xfe&&data[1]==0xff)return new UnicodeEncoding(true,true,true).GetString(data,2,data.Length-2);
        int offset=data.Length>=3&&data[0]==0xef&&data[1]==0xbb&&data[2]==0xbf?3:0;
        try{var text=new UTF8Encoding(false,true).GetString(data,offset,data.Length-offset);
            if(text.IndexOf((char)0)>=0)throw new DecoderFallbackException();return text;
        }catch(DecoderFallbackException){throw new InvalidDataException("无法识别文本编码，请转换为 UTF-8 或带字节顺序标记的 UTF-16。");}
    }
    internal static byte[] ReadSnapshot(string file,CancellationToken cancel){
        byte[] data;
        using(var stream=File.OpenRead(file))using(var buffer=new MemoryStream()){
            Project.Check(stream.Length<=64L*1024*1024,"单份原文超过 64 MiB，请按章节拆分后提取。");var chunk=new byte[81920];int n;
            while((n=stream.Read(chunk,0,chunk.Length))>0){cancel.ThrowIfCancellationRequested();buffer.Write(chunk,0,n);}data=buffer.ToArray();
        }return data;
    }
    static IEnumerable<string> TextSections(string text){
        foreach(string part in text.Split('\f')){
            for(int offset=0;offset<part.Length;){
                int end=Math.Min(part.Length,offset+7000);
                if(end<part.Length){int line=part.LastIndexOf('\n',end-1,end-offset);if(line>offset+3000)end=line+1;}
                yield return part.Substring(offset,end-offset);offset=end;
            }
        }
    }
    public SortedDictionary<int,string> Excerpts(string range,string question){
        var selected=new SortedSet<int>();
        if(String.IsNullOrWhiteSpace(range)){
            selected.Add(1);
            var terms=Regex.Matches(question??"",@"[A-Za-z][A-Za-z0-9-]{2,}|[\u4e00-\u9fff]{2,}").Cast<Match>().Select(m=>m.Value).Distinct().ToList();
            string[] concepts={"供电|电压:supply,operating voltage","温度:temperature","尺寸|封装:dimensions,package size","电阻:resistance","闪存:flash","采样率:data rate","订阅|总线:subscribe,software bus"};
            foreach(var concept in concepts){var pair=concept.Split(':');if(Regex.IsMatch(question??"",pair[0]))terms.AddRange(pair[1].Split(','));}
            var hints=new[]{"recommended operating conditions","electrical characteristics","specifications","mechanical dimensions","operating temperature","推荐工作","电气特性","安装尺寸"};
            var ranked=Enumerable.Range(1,Pages.Length).Select(i=>new{Page=i,Score=terms.Count(t=>Pages[i-1].IndexOf(t,StringComparison.OrdinalIgnoreCase)>=0)*4+
                hints.Count(t=>Pages[i-1].IndexOf(t,StringComparison.OrdinalIgnoreCase)>=0)});
            foreach(var x in ranked.Where(x=>x.Score>0).OrderByDescending(x=>x.Score).ThenBy(x=>x.Page).Take(7))selected.Add(x.Page);
            for(int i=2;selected.Count<Math.Min(4,Pages.Length)&&i<=Pages.Length;i++)selected.Add(i);
        }else{
            foreach(string token in range.Replace('，',',').Split(',')){
                var m=Regex.Match(token,@"^\s*(\d+)\s*(?:-\s*(\d+)\s*)?$");int a=0,b=0;
                Project.Check(m.Success&&int.TryParse(m.Groups[1].Value,out a)&&(!m.Groups[2].Success||int.TryParse(m.Groups[2].Value,out b)),"范围格式无法识别。请输入"+Locator+"序号，例如 1,3-5，表示第 1 "+Locator+"及第 3–5 "+Locator+"。");
                if(!m.Groups[2].Success)b=a;
                Project.Check(a>=1&&b>=a&&b<=Pages.Length&&b-a<12,"请输入 1–"+Pages.Length+" 之间的"+Locator+"序号，每次最多选择 12 "+Locator+"。范围的起始序号不能大于结束序号。");
                for(int i=a;i<=b;i++)selected.Add(i);
            }Project.Check(selected.Count<=12,"一次最多选择 12 "+Locator+"。请缩小范围后重试。");
        }
        var pages=new SortedDictionary<int,string>();foreach(int i in selected){string s=Pages[i-1];
            if(!String.IsNullOrWhiteSpace(s))pages.Add(i,s);}
        Project.Check(pages.Count>0,"所选"+Locator+"中没有可提取的文字。请换一个范围；如果内容在图片中，请先完成文字识别。");return pages;
    }
}
internal static partial class PdfPages {
    const string Native="pdfium.dll";
    [DllImport(Native)]static extern void FPDF_InitLibrary();
    [DllImport(Native)]static extern IntPtr FPDF_LoadMemDocument64(IntPtr data,UIntPtr size,IntPtr password);
    [DllImport(Native)]static extern void FPDF_CloseDocument(IntPtr doc);
    [DllImport(Native)]static extern int FPDF_GetPageCount(IntPtr doc);
    [DllImport(Native)]static extern IntPtr FPDF_LoadPage(IntPtr doc,int index);
    [DllImport(Native)]static extern void FPDF_ClosePage(IntPtr page);
    [DllImport(Native)]static extern IntPtr FPDFText_LoadPage(IntPtr page);
    [DllImport(Native)]static extern void FPDFText_ClosePage(IntPtr text);
    [StructLayout(LayoutKind.Sequential)]struct PageBox {public float left,top,right,bottom;}
    [DllImport(Native)]static extern int FPDF_GetPageBoundingBox(IntPtr page,out PageBox box);
    [DllImport(Native)]static extern int FPDFText_GetBoundedText(IntPtr text,double left,double top,double right,double bottom,[Out] ushort[] buffer,int size);
    static readonly object Gate=new object();static bool ready;
    public static string[] Read(byte[] bytes,CancellationToken cancel=default(CancellationToken)){
        lock(Gate){
            if(!ready){FPDF_InitLibrary();ready=true;}
            var pin=GCHandle.Alloc(bytes,GCHandleType.Pinned);
            try{var doc=FPDF_LoadMemDocument64(pin.AddrOfPinnedObject(),new UIntPtr((uint)bytes.Length),IntPtr.Zero);
                Project.Check(doc!=IntPtr.Zero,"无法读取这份 PDF。文件可能已损坏、受密码保护，或使用了当前读取组件不支持的格式。请先用 PDF 阅读器确认文件可打开，再提供可读取的文件。");
                try{return Enumerable.Range(0,FPDF_GetPageCount(doc)).Select(i=>{cancel.ThrowIfCancellationRequested();return ReadPage(doc,i);}).ToArray();}
                finally{FPDF_CloseDocument(doc);}
            }finally{pin.Free();}
        }
    }
    static string ReadPage(IntPtr doc,int index){
        var page=FPDF_LoadPage(doc,index);Project.Check(page!=IntPtr.Zero,"无法读取第 "+(index+1)+" 页。");
        try{var text=FPDFText_LoadPage(page);if(text==IntPtr.Zero)return "";
            try{PageBox box;Project.Check(FPDF_GetPageBoundingBox(page,out box)!=0,"无法读取页面可见范围。");
                int count=FPDFText_GetBoundedText(text,box.left,box.top,box.right,box.bottom,null,0);
                if(count<=0)return "";
                var buffer=new ushort[count];
                int n=FPDFText_GetBoundedText(text,box.left,box.top,box.right,box.bottom,buffer,count);
                return new string(Array.ConvertAll(buffer,u=>(char)u),0,Math.Min(count,Math.Max(0,n)));
            }finally{FPDFText_ClosePage(text);}
        }finally{FPDF_ClosePage(page);}
    }
}
}
