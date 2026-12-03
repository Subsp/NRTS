using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Windows.Forms;
using LayerDesk;

namespace LayerDesk {
// Compiled only into the private-desktop probe. Inspect the paths used by normal painting and hit testing.
public partial class TopologyCanvas {
    static void Require(bool ok,string message){if(!ok)throw new Exception(message);}
    static void Routes(){
        var routed=new List<PointF[]>();bool resolved;
        var cases=new[]{
            new[]{new RectangleF(90,18,70,90)},
            new[]{new RectangleF(68,-30,80,55),new RectangleF(68,30,80,75)},
            new[]{new RectangleF(53,-40,30,95),new RectangleF(110,25,35,100),new RectangleF(164,-20,22,80)},
            new[]{new RectangleF(68,-12,170,120),new RectangleF(35,34,38,110)}
        };
        foreach(var obstacles in cases){
            var start=new PointF(5,26);var end=new PointF(275,82);
            var line=OrthogonalRouter.FindChecked(start,true,end,false,obstacles,routed,out resolved);
            Require(resolved&&obstacles.All(r=>!OrthogonalRouter.TouchesBody(line,r))&&line.First()==start&&line.Last()==end,"detour or narrow corridor");
            routed.Add(line);
        }
        var loop=OrthogonalRouter.FindChecked(new PointF(0,0),true,new PointF(0,45),true,new RectangleF[0],routed,out resolved);
        Require(resolved&&loop.Max(p=>p.X)>0,"return loop");
        var a=new[]{new PointF(0,20),new PointF(50,20),new PointF(50,60)};
        var common=new[]{new PointF(0,20),new PointF(75,20),new PointF(75,80)};
        var crossing=new[]{new PointF(25,0),new PointF(25,80)};
        Require(BranchPoint(a,common)==new PointF(50,20)&&!BranchPoint(a,crossing).HasValue,"junction at ordinary crossing");
    }
    void DrawFixture(int dpi){
        int monitorDpi=DeviceDpi;
        var state=typeof(Control).GetField("deviceDpi",BindingFlags.Instance|BindingFlags.NonPublic);
        var platform=typeof(Control).Assembly.GetType("System.Windows.Forms.DpiHelper").GetField("deviceDpi",BindingFlags.Static|BindingFlags.NonPublic);
        Require(state!=null&&platform!=null&&monitorDpi>0,"WinForms device DPI test hook unavailable");
        state.SetValue(this,dpi);platform.SetValue(null,Convert.ChangeType(dpi,platform.FieldType));
        Require(DeviceDpi==dpi,"DPI simulation");
        using(var bmp=new Bitmap(1200,740)){bmp.SetResolution(dpi,dpi);
            using(var g=Graphics.FromImage(bmp))using(var paint=new PaintEventArgs(g,new Rectangle(0,0,bmp.Width,bmp.Height)))OnPaint(paint);}
    }
    internal static object TestGeometry(Project project){
        Routes();var observations=new List<object>();
        using(var canvas=new TopologyCanvas()){
            canvas.Size=new Size(1200,740);canvas.CreateControl();
            canvas.DocumentsFor=id=>LayerLiterature.Collect(project,id);
            canvas.SetModel(project,true);
            var statuses=new List<string>();canvas.Message=statuses.Add;
            foreach(int dpi in new[]{96,144,192}){
                canvas.Fit();canvas.SetMode(Project.Electric);canvas.DrawFixture(dpi);
                var clear=canvas.traces.Values.Where(t=>!t.Unresolved).ToList();
                Require(clear.Count>=5,"basic board became unresolved: "+String.Join(",",canvas.traces.Values.Where(t=>t.Unresolved).Select(t=>t.Edge.id)));
                foreach(var t in clear)foreach(var box in canvas.visible.Where(b=>b.Id!=project.RootId&&b.Id!=t.Edge.from.node&&b.Id!=t.Edge.to.node))
                    Require(!OrthogonalRouter.TouchesBody(t.Line,box.R),"wire crosses "+box.Id);
                Require(clear.Count(t=>t.Local!=null)==3,"net labels");
                canvas.ScaleBy(.001f,new Point(20,50));canvas.DrawFixture(dpi);Require(canvas.Zoom<=.011f,"overview zoom");
                canvas.ScaleBy(500f,new Point(20,50));canvas.DrawFixture(dpi);Require(canvas.Zoom>=2.79f,"detail zoom");
                canvas.ToggleFullWires();canvas.DrawFixture(dpi);
                Require(canvas.traces.Values.All(t=>t.Local==null)&&canvas.uses[canvas.Locate(new End{node="root",port="GND"})]==3,"resolved net degrees");
                canvas.ToggleFullWires();
                canvas.SetMode("示意图");canvas.DrawFixture(dpi);
                Require(canvas.traces.Count==2&&canvas.traces.Values.All(t=>!t.Unresolved)&&canvas.junctions.Count==0,"bidirectional sketch or ungrounded junction");
                int original=canvas.boxes["a"].FileRows;canvas.expandedFiles.Add("a");canvas.routeDirty=true;canvas.DrawFixture(dpi);
                Require(canvas.boxes["a"].FileRows>original&&canvas.traces.Values.All(t=>!t.Unresolved),"document expansion");
                canvas.expandedFiles.Remove("a");
                observations.Add(new{simulatedDeviceDpi=dpi,electrical=clear.Count,overviewEdges=canvas.traces.Count,minimumZoom=.01,maximumZoom=2.8});
            }
            // Intentionally cover a source pin using a different module. Settled wires and their shared dots must disappear together.
            var positions=project.Layout.View("示意图","root",null,true).positions;
            positions["root/a"]=new[]{80,110};positions["root/b"]=new[]{150,110};positions["root/c"]=new[]{550,110};
            canvas.routeDirty=true;canvas.Fit();canvas.DrawFixture(192);
            var broken=canvas.traces.Values.Where(t=>t.Unresolved).ToList();
            Require(broken.Count>0&&statuses.Any(s=>s.Contains("待布线")),"covered pins missing unresolved status");
            Require(broken.All(t=>t.Summary==null&&canvas.paths[t.Edge.id].PointCount==4)&&canvas.junctions.Count==0,"false route or summary in blocked overview");
            observations.Add(new{blocked=broken.Count,status=statuses.Last()});
        }
        return observations;
    }
}
}

internal static class GeometryProbe {
    static IEnumerable<Control> Descendants(Control owner){
        foreach(Control child in owner.Controls){yield return child;foreach(var item in Descendants(child))yield return item;}
    }
    static void EndpointDialog(string parent){
        string root=Project.Create(parent,"工位测试");
        var p=new Project(root);string a=p.AddPart(p.RootId,"工位 A");p=new Project(root);string b=p.AddPart(p.RootId,"工位 B");
        p=new Project(root);string left=p.AddPart(a,"电机");p=new Project(root);string right=p.AddPart(b,"电机");
        p=new Project(root);p.AddPort(left,"供电","电子");p=new Project(root);p.AddPort(right,"供电","电子");
        using(var form=new MainForm(root)){
            form.Show();form.Update();
            var method=typeof(MainForm).GetMethod("LinkDialog",BindingFlags.Instance|BindingFlags.NonPublic);
            method.Invoke(form,new object[]{null});Application.DoEvents();
            var d=Application.OpenForms.Cast<Form>().Single(f=>f.Text=="创建连线");
            var choices=Descendants(d).OfType<ComboBox>().OrderBy(c=>c.Top).ToList();
            var search=Descendants(d).OfType<TextBox>().OrderBy(t=>t.Top).Skip(1).ToList();
            if(choices.Count!=2||search.Count!=2)throw new Exception("missing endpoint picker");
            search[0].Text="工位 B";search[1].Text="工位 A";Application.DoEvents();
            if(!choices[0].Text.Contains("工位 B")||!choices[1].Text.Contains("工位 A"))throw new Exception("ambiguous picker");
            var jump=Descendants(d).OfType<Button>().Where(c=>c.Text=="定位对象").OrderBy(c=>c.Top).First();
            jump.PerformClick();Application.DoEvents();
            ((Button)d.AcceptButton).PerformClick();Application.DoEvents();
            var edges=new Project(root).Links.edges;
            if(edges.Count!=1||edges[0].from.node!=right||edges[0].to.node!=left)throw new Exception("selected IDs changed after navigation");
            form.Close();
        }
    }
    [STAThread] static int Main(string[] args){
        try{
            EndpointDialog(Path.GetDirectoryName(args[0]));
            var report=TopologyCanvas.TestGeometry(new Project(args[0]));
            File.WriteAllText(args[1],Project.Json(new{endpointDialog="pass",routes=report}));return 0;
        }
        catch(Exception ex){File.WriteAllText(args[1],ex.ToString());return 1;}
    }
}
