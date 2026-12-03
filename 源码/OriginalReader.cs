using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace LayerDesk {
internal static partial class PdfPages {
    [DllImport(Native)]static extern float FPDF_GetPageWidthF(IntPtr page);
    [DllImport(Native)]static extern float FPDF_GetPageHeightF(IntPtr page);
    [DllImport(Native)]static extern IntPtr FPDFBitmap_CreateEx(int w,int h,int format,IntPtr data,int stride);
    [DllImport(Native)]static extern void FPDFBitmap_Destroy(IntPtr bitmap);
    [DllImport(Native)]static extern void FPDF_RenderPageBitmap(IntPtr bitmap,IntPtr page,int x,int y,int w,int h,int rotation,int flags);
    public static Bitmap Render(byte[] bytes,int number,int width,out int count){
        lock(Gate){
            if(!ready){FPDF_InitLibrary();ready=true;}
            var pin=GCHandle.Alloc(bytes,GCHandleType.Pinned);
            try{
                var doc=FPDF_LoadMemDocument64(pin.AddrOfPinnedObject(),new UIntPtr((uint)bytes.Length),IntPtr.Zero);
                Project.Check(doc!=IntPtr.Zero,"无法读取原件。");
                try{
                    count=FPDF_GetPageCount(doc);Project.Check(number>=1&&number<=count,"引用页超出原件范围。");
                    var page=FPDF_LoadPage(doc,number-1);Project.Check(page!=IntPtr.Zero,"原件页面无法读取。");
                    try{
                        float w=FPDF_GetPageWidthF(page),h=FPDF_GetPageHeightF(page);Project.Check(w>0&&h>0,"原件页面尺寸无效。");
                        float scale=Math.Min(width/w,4096f/Math.Max(w,h));
                        var image=new Bitmap(Math.Max(1,(int)(w*scale)),Math.Max(1,(int)(h*scale)),PixelFormat.Format32bppArgb);
                        try{
                            using(var g=Graphics.FromImage(image))g.Clear(Color.White);
                            var data=image.LockBits(new Rectangle(Point.Empty,image.Size),ImageLockMode.ReadWrite,PixelFormat.Format32bppArgb);
                            try{
                                var surface=FPDFBitmap_CreateEx(image.Width,image.Height,4,data.Scan0,data.Stride);
                                Project.Check(surface!=IntPtr.Zero,"无法创建原文页面。");
                                try{FPDF_RenderPageBitmap(surface,page,0,0,image.Width,image.Height,0,1);}
                                finally{FPDFBitmap_Destroy(surface);}
                            }finally{image.UnlockBits(data);}
                            return image;
                        }catch{image.Dispose();throw;}
                    }finally{FPDF_ClosePage(page);}
                }finally{FPDF_CloseDocument(doc);}
            }finally{pin.Free();}
        }
    }
}
internal sealed class OriginalReader:WorkbenchForm {
    byte[] bytes;event EventHandler SnapshotReady;int renderRequest;readonly NumericUpDown number=new NumericUpDown{Minimum=1,Maximum=int.MaxValue,Width=65};
    readonly Label pages=new Label{AutoSize=true,Padding=new Padding(2,7,4,0)};
    readonly PictureBox picture=new PictureBox{SizeMode=PictureBoxSizeMode.AutoSize};
    readonly Panel scroll=new Panel{AutoScroll=true,Dock=DockStyle.Fill};
    readonly System.Threading.CancellationTokenSource cancel=new System.Threading.CancellationTokenSource();
    bool drawing;float zoom=1;
    int[] region;int regionPage;
    internal static RectangleF RegionBounds(int[] area,Size page){
        return RectangleF.FromLTRB(page.Width*area[0]/1000f,page.Height*area[1]/1000f,page.Width*area[2]/1000f,page.Height*area[3]/1000f);
    }
    internal static void SelectLines(RichTextBox box,int start,int end){
        int a=box.GetFirstCharIndexFromLine(start-1),b=box.GetFirstCharIndexFromLine(end);
        if(a<0)return;
        box.Select(a,(b<0?box.TextLength:b)-a);box.ScrollToCaret();
    }
    internal static int[] ParseLocator(string location,bool pdf){
        if(String.IsNullOrWhiteSpace(location))return new[]{1,1};
        var match=Regex.Match(location,pdf?@"(?:第\s*(?<first>\d+)(?:\s*[-–—至]\s*\d+)?\s*页|\b(?:pages?|pp?\.)\s*(?<first>\d+)|^\s*(?<first>\d+)\s*$)":@"^\s*(?:第\s*|lines?\s*)?(?<first>\d+)(?:\s*[-–—至]\s*(?<last>\d+))?\s*(?:行|$|[,;])",RegexOptions.IgnoreCase);
        int a,b;if(!match.Success||!int.TryParse(match.Groups["first"].Value,out a)||a<1)return new[]{1,1};
        b=a;if(match.Groups["last"].Success)int.TryParse(match.Groups["last"].Value,out b);
        return new[]{a,Math.Max(a,b)};
    }
    public OriginalReader(string file,EvidenceSource citation){
        Text=Path.GetFileName(file);Width=970;Height=760;MinimumSize=new Size(420,330);StartPosition=FormStartPosition.CenterParent;
        AutoScaleMode=AutoScaleMode.Dpi;Font=new Font("Microsoft YaHei UI",9);
        var loading=new Label{Text="正在读取原件…",Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleCenter};Controls.Add(loading);
        Shown+=async(s,e)=>{
            try{
                var snapshot=await Task.Run(()=>{
                    var data=SourceDocument.ReadSnapshot(file,cancel.Token);
                    bool current=true;
                    if(citation!=null&&!String.IsNullOrEmpty(citation.sha256))using(var input=new MemoryStream(data))
                        current=String.Equals(SourceDocument.Hash(input),citation.sha256,StringComparison.OrdinalIgnoreCase);
                    return Tuple.Create(data,current);
                },cancel.Token);
                if(IsDisposed||Disposing)return;
                bytes=snapshot.Item1;
                BuildContent(file,snapshot.Item2?citation:null,!snapshot.Item2?"原件版本已变更，已打开文档开头。":citation==null?"":citation.location);
                Controls.Remove(loading);loading.Dispose();
                if(SnapshotReady!=null)SnapshotReady(this,EventArgs.Empty);
            }catch(Exception ex){if(!IsDisposed&&!Disposing){loading.Text=ex.GetBaseException().Message;loading.BringToFront();}}
        };
    }
    void BuildContent(string file,EvidenceSource citation,string status){
        bool pdf=Path.GetExtension(file).Equals(".pdf",StringComparison.OrdinalIgnoreCase);
        bool slides=SourceDocument.IsPresentation(file);
        bool raster=SourceDocument.IsImage(file);
        var at=ParseLocator(citation==null?null:citation.location,pdf||slides||raster);
        region=citation==null?null:citation.region;regionPage=at[0];
        if(region!=null&&region.Length==4)picture.Paint+=(s,e)=>{
            if(picture.Image==null||(int)number.Value!=regionPage)return;
            var rect=RegionBounds(region,picture.Image.Size);
            using(var pen=new Pen(Color.DarkOrange,Math.Max(2,DeviceDpi/48f))){pen.Alignment=System.Drawing.Drawing2D.PenAlignment.Inset;e.Graphics.DrawRectangle(pen,rect.X,rect.Y,rect.Width,rect.Height);}
        };
        var bar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=39,Padding=new Padding(6,3,0,0),WrapContents=false};
        if(pdf){
            scroll.Controls.Add(picture);Controls.Add(scroll);bar.Controls.Add(new Label{Text="第",AutoSize=true,Padding=new Padding(2,7,0,0)});
            bar.Controls.Add(number);bar.Controls.Add(pages);
            var smaller=new Button{Text="缩小",AutoSize=true};var larger=new Button{Text="放大",AutoSize=true};
            Action<float> scale=step=>{zoom=Math.Max(.5f,Math.Min(4,zoom*step));Render();smaller.Enabled=zoom>.5f;larger.Enabled=zoom<4;};
            smaller.Click+=(s,e)=>scale(.8f);larger.Click+=(s,e)=>scale(1.25f);bar.Controls.Add(smaller);bar.Controls.Add(larger);
            number.Value=at[0];number.ValueChanged+=(s,e)=>Render();SnapshotReady+=(s,e)=>Render();ResizeEnd+=(s,e)=>Render();
        }else if(raster){
            scroll.Controls.Add(picture);Controls.Add(scroll);bar.Controls.Add(pages);
            var smaller=new Button{Text="缩小",AutoSize=true};var larger=new Button{Text="放大",AutoSize=true};
            bar.Controls.Add(smaller);bar.Controls.Add(larger);Bitmap original=null;
            Action show=()=>{if(original==null)return;float scale=Math.Min(1f,PageWidth()/(original.Width*zoom))*zoom;
                var bmp=new Bitmap(original,new Size(Math.Max(1,(int)(original.Width*scale)),Math.Max(1,(int)(original.Height*scale))));
                var old=picture.Image;picture.Image=bmp;if(old!=null)old.Dispose();};
            smaller.Click+=(s,e)=>{zoom=Math.Max(.5f,zoom*.8f);show();};larger.Click+=(s,e)=>{zoom=Math.Min(4f,zoom*1.25f);show();};
            SnapshotReady+=async(s,e)=>{try{var png=await Task.Run(()=>SourceDocument.ImagePage(bytes,false,cancel.Token));if(IsDisposed||Disposing)return;
                using(var source=new MemoryStream(png))using(var image=Image.FromStream(source))original=new Bitmap(image);show();pages.Text="第 1 页";
            }catch(Exception ex){if(!IsDisposed)pages.Text=ex.GetBaseException().Message;}};
            ResizeEnd+=(s,e)=>show();Disposed+=(s,e)=>{if(original!=null)original.Dispose();};
        }else if(slides){
            BuildSlides(bar,at[0],citation!=null&&citation.region==null);
        }else if(SourceDocument.IsEasyEda(file)){
            var text=new RichTextBox{Dock=DockStyle.Fill,ReadOnly=true,WordWrap=false,DetectUrls=false,BackColor=Color.White,Font=Font};
            Controls.Add(text);bar.Controls.Add(new Label{Text="从记录行",AutoSize=true});bar.Controls.Add(number);bar.Controls.Add(pages);
            var next=new Button{Text="下 160 行",AutoSize=true};bar.Controls.Add(next);next.Enabled=number.Enabled=false;
            pages.Text="正在读取嘉立创工程…";
            SnapshotReady+=async(s,e)=>{
                try{
                    var lines=await Task.Run(()=>SourceDocument.DesignLines(bytes,cancel.Token));if(IsDisposed)return;
                    number.Maximum=lines.Length;number.Value=Math.Min(at[0],lines.Length);
                    Action show=()=>{int first=(int)number.Value-1;
                        text.Text=String.Join(Environment.NewLine,lines.Skip(first).Take(160).Select((line,i)=>(first+i+1)+"   "+line));
                        next.Enabled=first+160<lines.Length;if(citation!=null&&first==at[0]-1)SelectLines(text,1,Math.Min(160,at[1]-first));};
                    number.Enabled=true;number.ValueChanged+=(sender,args)=>show();
                    next.Click+=(sender,args)=>number.Value=Math.Min(number.Maximum,number.Value+160);
                    pages.Text="/ "+lines.Length+" 行";show();
                }catch(Exception ex){if(!IsDisposed)pages.Text=ex.GetBaseException().Message;}
            };
        }else{
            var text=new RichTextBox{Dock=DockStyle.Fill,ReadOnly=true,WordWrap=false,DetectUrls=false,BackColor=Color.White,Font=Font};
            text.Text=Regex.Replace(SourceDocument.DecodeText(bytes),@"\r\n|[\r\n\v\f\x1C-\x1E\x85\u2028\u2029]","\n");
            Controls.Add(text);SnapshotReady+=(s,e)=>{
                int start=text.GetFirstCharIndexFromLine(at[0]-1);if(start<0){pages.Text="引用行超出原件范围";return;}
                if(citation!=null)SelectLines(text,at[0],at[1]);text.Focus();
            };bar.Controls.Add(pages);
        }
        bar.Controls.Add(new Label{Text=status,AutoSize=true,Padding=new Padding(4,7,0,0)});Controls.Add(bar);
    }
    void BuildSlides(FlowLayoutPanel bar,int first,bool preferText){
        var text=new RichTextBox{Dock=DockStyle.Fill,ReadOnly=true,DetectUrls=false,AccessibleName="本页正文"};
        var toggle=new Button{AutoSize=true,Text="查看图面",Enabled=false};
        var larger=new Button{AutoSize=true,Text="放大",Enabled=false};var smaller=new Button{AutoSize=true,Text="缩小",Enabled=false};
        scroll.Controls.Add(picture);Controls.Add(scroll);Controls.Add(text);text.BringToFront();
        number.Enabled=false;bar.Controls.Add(number);bar.Controls.Add(pages);bar.Controls.Add(toggle);
        bar.Controls.Add(larger);bar.Controls.Add(smaller);
        string[] content=null;byte[] rendered=null;bool showImage=false;
        string renderStatus="正在读取原件…",warning="";
        Action show=()=>{
            if(content==null)return;
            int page=(int)number.Value;
            text.Text=String.IsNullOrWhiteSpace(content[page-1])?"本页没有可检索的正文。":content[page-1];
            if(showImage&&rendered!=null){
                try{
                    int count;var bmp=PdfPages.Render(rendered,page,PageWidth(),out count);
                    if(count!=content.Length){bmp.Dispose();throw new InvalidDataException("渲染页序与原件不一致。");}
                    var old=picture.Image;picture.Image=bmp;if(old!=null)old.Dispose();scroll.AutoScrollPosition=Point.Empty;
                }catch(Exception ex){showImage=false;renderStatus=ex.Message;}
            }
            scroll.Visible=showImage;text.Visible=!showImage;
            larger.Enabled=showImage&&zoom<4;smaller.Enabled=showImage&&zoom>.5f;
            if(showImage)scroll.BringToFront();else text.BringToFront();
            pages.Text="/ "+content.Length+" 页  "+renderStatus;
            toggle.Text=showImage?"查看正文":"查看图面";
        };
        pages.Text=renderStatus;scroll.Visible=false;
        Func<Task> openImage=async()=>{
            toggle.Enabled=false;renderStatus=warning+"正在准备图面…";show();
            try{
                if(rendered==null)rendered=await Task.Run(()=>SourceDocument.SlidePdf(bytes,cancel.Token));
                if(IsDisposed||Disposing)return;
                showImage=true;renderStatus=warning;
            }catch(Exception ex){showImage=false;renderStatus=ex.GetBaseException().Message;}
            if(!IsDisposed&&!Disposing){toggle.Enabled=true;show();}
        };
        number.ValueChanged+=(s,e)=>show();
        toggle.Click+=async(s,e)=>{if(showImage){showImage=false;show();}else await openImage();};
        larger.Click+=(s,e)=>{zoom=Math.Min(4f,zoom*1.25f);show();};smaller.Click+=(s,e)=>{zoom=Math.Max(.5f,zoom*.8f);show();};
        ResizeEnd+=(s,e)=>{if(showImage)show();};
        SnapshotReady+=async(s,e)=>{
            try{
                content=await Task.Run(()=>SourceDocument.SlideText(bytes,cancel.Token));if(IsDisposed||Disposing)return;
                number.Maximum=content.Length;number.Value=first<=content.Length?first:1;number.Enabled=true;
                warning=first>content.Length?"引文页码超出原件范围，显示首页。":"";
                renderStatus=warning;toggle.Enabled=true;show();
                if(!preferText)await openImage();
            }catch(Exception ex){if(!IsDisposed&&!Disposing){renderStatus=ex.GetBaseException().Message;if(content==null)pages.Text=renderStatus;else show();}}
        };
    }
    // The host has its final width even before the hidden slide panel is first laid out.
    int PageWidth(){return Math.Max(150,(int)((scroll.Parent.DisplayRectangle.Width-SystemInformation.VerticalScrollBarWidth-8)*zoom));}
    async void Render(){
        renderRequest++;if(drawing||IsDisposed)return;drawing=true;
        try{
            while(!IsDisposed&&!Disposing){
                int version=renderRequest,page=(int)number.Value,width=PageWidth(),count=0;
                var image=await Task.Run(()=>PdfPages.Render(bytes,page,width,out count),cancel.Token);
                if(IsDisposed||Disposing){image.Dispose();return;}
                if(version!=renderRequest){image.Dispose();continue;}
                var old=picture.Image;picture.Image=image;if(old!=null)old.Dispose();
                number.Maximum=count;pages.Text="/ "+count+" 页";scroll.AutoScrollPosition=Point.Empty;
                if(version==renderRequest)break;
            }
        }catch(Exception ex){if(!IsDisposed&&!Disposing)pages.Text=ex.GetBaseException().Message;}
        finally{drawing=false;}
    }
    protected override void Dispose(bool disposing){if(disposing)cancel.Cancel();if(disposing&&picture.Image!=null){picture.Image.Dispose();picture.Image=null;}base.Dispose(disposing);}
}
}
