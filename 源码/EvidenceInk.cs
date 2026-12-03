using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace LayerDesk {
internal sealed class SourceFormat {
    internal readonly string Letter,Label;
    SourceFormat(string letter,string label){Letter=letter;Label=label;}
    static readonly SourceFormat Other=new SourceFormat("O","其他格式");
    static readonly Dictionary<string,SourceFormat> extensions=Build();
    static Dictionary<string,SourceFormat> Build(){
        var map=new Dictionary<string,SourceFormat>(StringComparer.OrdinalIgnoreCase);
        Action<string,string,string> add=(letter,label,list)=>{
            var format=new SourceFormat(letter,label);
            foreach(string ext in list.Split(' '))map.Add(ext,format);
        };
        add("P","PDF 文档",".pdf");add("H","头文件",".h .hh .hpp .hxx");
        add("C","源代码",".c .cc .cpp .cxx .cs .py .rs .js .ts .java .v .sv .vhd .vhdl");
        add("T","纯文本",".txt");add("M","Markdown 文档",".md .markdown");
        add("I","图像",".png .jpg .jpeg .webp .gif .bmp .tif .tiff");add("V","矢量图",".svg");
        add("S","表格",".csv .tsv .xls .xlsx .ods");add("W","文字文档",".doc .docx .odt");
        add("J","JSON 数据",".json .jsonl");add("Y","YAML 数据",".yaml .yml");add("X","XML 文档",".xml");
        add("F","配置文件",".ini .cfg .toml");add("L","日志",".log");add("N","网表",".net");
        add("K","KiCad 图纸",".kicad_sch .kicad_pcb");add("G","几何图纸",".dxf .dwg .stp .step");
        add("E","嘉立创电路工程",".epro .epro2");
        add("R","演示文稿",".pptx");
        return map;
    }
    internal static SourceFormat FromFile(string file){
        int dot=file==null?-1:file.LastIndexOf('.');
        SourceFormat format;return dot>=0&&extensions.TryGetValue(file.Substring(dot),out format)?format:Other;
    }
}
internal sealed class SourceInk {
    // GitHub Primer light palette, level 5. Keep the document code legible without hue.
    static readonly Color[] palette={Color.FromArgb(9,105,218),Color.FromArgb(188,76,0),Color.FromArgb(26,127,55),Color.FromArgb(130,80,223),Color.FromArgb(191,57,137),Color.FromArgb(154,103,0)};
    internal int Number;
    internal EvidenceSource Source;
    internal string Breakout;
    internal SourceFormat Format;
    internal string Code{get{return Format.Letter+Number.ToString(CultureInfo.InvariantCulture);}}
    internal Color Color{get{return palette[(Number-1)%palette.Length];}}
    internal bool Striped{get{return Number>palette.Length;}}
    internal Color Stripe{get{return palette[((Number-1)%palette.Length+1+((Number-1)/palette.Length-1)%(palette.Length-1))%palette.Length];}}
    internal static Color[] BandsFor(SourceInk[] inks){
        var bands=new List<Color>(inks.Length);
        foreach(var ink in inks){
            bands.Add(ink.Color);
            if(ink.Striped)bands.Add(ink.Stripe);
        }
        return bands.ToArray();
    }
    internal static void DrawBand(Graphics g,GraphicsPath path,Pen pen,int index,int count){
        // GDI+ splits the width of one stroke; its centreline, joins and dash phase stay shared.
        if(count>1)pen.CompoundArray=new[]{(float)index/count,(float)(index+1)/count};
        g.DrawPath(pen,path);
    }
    internal void Sample(Graphics g,float x,float y,float width){
        using(var path=new GraphicsPath())
        using(var pen=new Pen(Color,Striped?4f:3f)){
            path.AddLine(x,y,x+width,y);
            DrawBand(g,path,pen,0,Striped?2:1);
            if(Striped){pen.Color=Stripe;DrawBand(g,path,pen,1,2);}
        }
    }
}
internal sealed class SourceKey {
    readonly Dictionary<string,SourceInk> docs=new Dictionary<string,SourceInk>(StringComparer.OrdinalIgnoreCase);
    readonly Dictionary<object,SourceInk[]> used=new Dictionary<object,SourceInk[]>();
    internal static readonly SourceInk[] Empty=new SourceInk[0];
    internal readonly Project Project;
    internal readonly Relations LinksAtBuild;
    static string Key(EvidenceSource s){return s.owner+"\n"+s.file.Replace('\\','/');}
    internal SourceInk[] For(object item){SourceInk[] value;return item!=null&&used.TryGetValue(item,out value)?value:Empty;}
    internal SourceKey(Project project,SourceKey previous,IList<RefinementRow> preview=null){
        Project=project;LinksAtBuild=project.Links;var refs=new Dictionary<object,List<EvidenceSource>>();
        var hints=new Dictionary<string,int>(StringComparer.OrdinalIgnoreCase);
        Action<object,List<EvidenceSource>,string> add=(item,sources,name)=>{
            if(sources==null)return;
            var valid=sources.Where(s=>s!=null&&!String.IsNullOrEmpty(s.owner)&&!String.IsNullOrEmpty(s.file)&&
                (!String.IsNullOrWhiteSpace(s.excerpt)||s.region!=null&&!String.IsNullOrWhiteSpace(s.observation))).ToList();
            if(valid.Count==0)return;
            refs[item]=valid;
            var legacy=GraphNames.Prefix.Match(name??"");
            bool oneFile=valid.Select(Key).Distinct(StringComparer.OrdinalIgnoreCase).Count()==1;
            foreach(var s in valid){
                string key=Key(s);SourceInk ink;
                if(!docs.TryGetValue(key,out ink))docs.Add(key,ink=new SourceInk{Source=s,Format=SourceFormat.FromFile(s.file)});
                var prefix=legacy.Groups["doc"].Value;
                string code=s.sourceId??(oneFile&&(prefix.StartsWith("D",StringComparison.Ordinal)||legacy.Groups["unit"].Success)?prefix:"");
                bool oldDeck=SourceDocument.IsPresentation(s.file)&&code.StartsWith("O",StringComparison.Ordinal);
                int n;if(code.Length>1&&(code[0]=='D'||oldDeck||code[0]==ink.Format.Letter[0])&&int.TryParse(code.Substring(1),NumberStyles.None,CultureInfo.InvariantCulture,out n)&&n>0&&!hints.ContainsKey(key))hints[key]=n;
            }
        };
        foreach(var it in project.Items.Values){
            var part=it.Part;
            var naming=part.nameSources;
            if(naming==null&&part.literature!=null&&part.id!=project.RootId){
                string label=GraphNames.Caption(part.name,part.literature,part.preferredDimension,null);
                naming=part.literature.Where(s=>s!=null&&label!="—"&&GraphNames.InQuote(label,s.excerpt)).ToList();
            }
            add(part,naming,part.name);
            foreach(var port in it.Part.ports)add(port,port.sources,port.name);
        }
        foreach(var e in project.Links.edges)if(e.MatchesReview())add(e,e.review.sources,e.review.carrier);
        foreach(var r in (project.Links.layerSketches??new List<RefinementRow>()).Concat(preview??new List<RefinementRow>()))
            if(r.evidence!=null)add(r,r.evidence.Select(p=>p.Citation()).ToList(),r.name);
        var sorted=docs.Keys.OrderBy(k=>k,StringComparer.OrdinalIgnoreCase).ToList();var taken=new HashSet<int>();
        var bindings=new Dictionary<string,int>(StringComparer.OrdinalIgnoreCase);
        foreach(var saved in project.Layout.sourceCodes??new Dictionary<string,int>()){
            if(saved.Value<=0||bindings.ContainsKey(saved.Key)||!taken.Add(saved.Value))continue;
            bindings[saved.Key]=saved.Value;
            SourceInk ink;if(docs.TryGetValue(saved.Key,out ink))ink.Number=saved.Value;
        }
        if(previous!=null&&String.Equals(project.Root,previous.Project.Root,StringComparison.OrdinalIgnoreCase))
            foreach(var k in sorted){SourceInk old;if(docs[k].Number==0&&previous.docs.TryGetValue(k,out old)&&taken.Add(old.Number))docs[k].Number=old.Number;}
        foreach(var k in sorted){int n;if(docs[k].Number==0&&hints.TryGetValue(k,out n)&&taken.Add(n))docs[k].Number=n;}
        int next=1;
        foreach(var k in sorted)if(docs[k].Number==0){while(taken.Contains(next))next++;docs[k].Number=next;taken.Add(next++);}
        foreach(var k in sorted)bindings[k]=docs[k].Number;
        if(preview==null)project.RememberCodes(bindings);
        foreach(var group in docs.Values.GroupBy(d=>Path.GetFileName(d.Source.file),StringComparer.OrdinalIgnoreCase)){
            foreach(var d in group)d.Breakout=group.Count()==1?group.Key:d.Source.owner+" / "+d.Source.file;
        }
        foreach(var pair in refs)used[pair.Key]=pair.Value.Select(s=>docs[Key(s)]).Distinct().OrderBy(d=>d.Number).ToArray();
    }
}
internal sealed class SourceLegend : Control, IMessageFilter {
    const int EntriesPerPage=2;
    SourceInk[] sources=new SourceInk[0];
    string last,hover;
    int page,wheelDelta;
    readonly ToolTip tip=new ToolTip();
    readonly Font legendFont=new Font("Microsoft YaHei UI",12f,FontStyle.Regular,GraphicsUnit.Point);
    internal SourceLegend(){
        Font=legendFont;Dock=DockStyle.Bottom;Height=60;BackColor=Color.White;ForeColor=WorkbenchTheme.Ink;
        SetStyle(ControlStyles.Selectable|ControlStyles.ResizeRedraw,true);DoubleBuffered=true;TabStop=true;
        AccessibleName="当前视图引用的资料";
    }
    protected override void Dispose(bool disposing){if(disposing)tip.Dispose();base.Dispose(disposing);if(disposing)legendFont.Dispose();}
    internal void ShowSources(IEnumerable<SourceInk> items){
        var list=items.Distinct().OrderBy(s=>s.Number).ToArray();
        string signature=String.Join("\n",list.Select(x=>x.Code+" "+x.Source.owner+" "+x.Source.file+" "+x.Breakout));
        if(signature==last)return;last=signature;sources=list;page=0;wheelDelta=0;UpdatePage();
    }
    int Pages{get{return Math.Max(1,(sources.Length+EntriesPerPage-1)/EntriesPerPage);}}
    int Gutter{get{return TextRenderer.MeasureText("引用资料",Font).Width+Px(24);}}
    int Px(int units){return (int)Math.Round(units*DeviceDpi/96f);}
    int RowHeight{get{return Math.Max(1,ClientSize.Height/EntriesPerPage);}}
    void UpdatePage(){
        hover=null;tip.SetToolTip(this,null);
        AccessibleDescription=(page+1)+" / "+Pages+"　"+String.Join("；",sources.Skip(page*EntriesPerPage).Take(EntriesPerPage).Select(d=>d.Code+" "+d.Breakout));
        Invalidate();
    }
    void Turn(int target){int next=Math.Max(0,Math.Min(Pages-1,target));if(page!=next){page=next;UpdatePage();}}
    void Wheel(int delta){
        wheelDelta+=delta;int steps=wheelDelta/SystemInformation.MouseWheelScrollDelta;
        wheelDelta%=SystemInformation.MouseWheelScrollDelta;
        if(steps!=0)Turn(page-steps);
    }
    protected override void OnHandleCreated(EventArgs e){base.OnHandleCreated(e);Application.AddMessageFilter(this);}
    protected override void OnHandleDestroyed(EventArgs e){Application.RemoveMessageFilter(this);base.OnHandleDestroyed(e);}
    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern IntPtr WindowFromPoint(Point p);
    public bool PreFilterMessage(ref Message m){
        if(m.Msg!=0x20a||!Visible)return false;
        long loc=m.LParam.ToInt64();var p=new Point((short)loc,(short)(loc>>16));
        if(!RectangleToScreen(ClientRectangle).Contains(p)||WindowFromPoint(p)!=Handle)return false;
        Wheel((short)(m.WParam.ToInt64()>>16));return true;
    }
    protected override void OnMouseWheel(MouseEventArgs e){Wheel(e.Delta);base.OnMouseWheel(e);}
    protected override bool IsInputKey(Keys keyData){
        return keyData==Keys.PageDown||keyData==Keys.PageUp||keyData==Keys.Up||keyData==Keys.Down||base.IsInputKey(keyData);
    }
    protected override void OnKeyDown(KeyEventArgs e){
        if(e.KeyCode==Keys.PageDown||e.KeyCode==Keys.Down)Turn(page+1);
        else if(e.KeyCode==Keys.PageUp||e.KeyCode==Keys.Up)Turn(page-1);
        else{base.OnKeyDown(e);return;}e.Handled=true;
    }
    protected override void OnMouseDown(MouseEventArgs e){base.OnMouseDown(e);if(e.Button==MouseButtons.Left)Focus();}
    protected override void OnMouseMove(MouseEventArgs e){
        base.OnMouseMove(e);int index=page*EntriesPerPage+Math.Min(1,e.Y/RowHeight);
        string value=e.X>=Gutter&&index<sources.Length?sources[index].Source.owner+" / "+sources[index].Source.file:Pages>1?"滚轮上下翻页":null;
        if(value!=hover){hover=value;tip.SetToolTip(this,value);}
    }
    protected override void OnPaint(PaintEventArgs e){
        base.OnPaint(e);var g=e.Graphics;int left=Px(11),start=Gutter,row=RowHeight;
        var flags=TextFormatFlags.VerticalCenter|TextFormatFlags.SingleLine|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPrefix;
        TextRenderer.DrawText(g,"引用资料",Font,new Rectangle(left,0,start-left,Pages==1?Height:row),ForeColor,flags);
        if(Pages>1)TextRenderer.DrawText(g,(page+1)+" / "+Pages,Font,new Rectangle(left,row,start-left,row),WorkbenchTheme.Muted,flags);
        if(sources.Length==0)TextRenderer.DrawText(g,"当前视图暂无引用",Font,new Rectangle(start,0,Math.Max(0,Width-start),Height),ForeColor,flags);
        for(int i=0;i<EntriesPerPage&&page*EntriesPerPage+i<sources.Length;i++){
            var d=sources[page*EntriesPerPage+i];int y=sources.Length==1?0:i*row,h=sources.Length==1?Height:row;
            d.Sample(g,start,y+h/2,Px(27));int x=start+Px(35);
            TextRenderer.DrawText(g,d.Code+"  "+d.Breakout+" · "+d.Format.Label,Font,new Rectangle(x,y,Math.Max(0,Width-x-left),h),ForeColor,flags);
        }
        if(Focused&&ShowFocusCues)ControlPaint.DrawFocusRectangle(g,ClientRectangle);
    }
}
}
