using System;
using System.Drawing;
using System.Windows.Forms;

namespace LayerDesk {
internal sealed class ProjectTree:TreeView {
    TreeNode hover,drop,pressed;Point origin;bool invalidDrop,dragActive;
    public Func<TreeNode,bool> MayDrag;
    public Func<TreeNode,TreeNode,bool> MayDrop;
    public Action<TreeNode,TreeNode> MoveEntry;
    public Action<TreeNode> RowClick;
    public bool PointerSelecting {get{return pressed!=null;}}
    public Action<string> Status;
    readonly Timer travel=new Timer{Interval=90};
    DateTime targetSince;
    public bool DragActive {get{return dragActive;}}
    public ProjectTree(){
        DrawMode=TreeViewDrawMode.OwnerDrawAll;ShowLines=false;ShowRootLines=true;ShowPlusMinus=true;
        FullRowSelect=true;HideSelection=false;AllowDrop=true;ShowNodeToolTips=true;
        travel.Tick+=(s,e)=>ScrollAndExpand();
    }
    int Px(int x){return (int)Math.Round(x*DeviceDpi/96.0);}
    void SizeRows(){ItemHeight=Px(29);Indent=Px(16);}
    protected override void OnHandleCreated(EventArgs e){base.OnHandleCreated(e);SizeRows();}
    protected override void OnDpiChangedAfterParent(EventArgs e){base.OnDpiChangedAfterParent(e);SizeRows();Invalidate();}
    int ArrowX(TreeNode n){return n.Bounds.Left-(ImageList==null?0:ImageList.ImageSize.Width)-Indent/2;}
    public TreeNode RowAt(Point p){
        if(!ClientRectangle.Contains(p))return null;
        for(var n=TopNode;n!=null;n=n.NextVisibleNode){var r=n.Bounds;if(r.Top>p.Y)break;if(r.Height>0&&p.Y<r.Bottom)return n;}
        return null;
    }
    void Repaint(TreeNode n){if(n!=null&&n.TreeView==this){var b=n.Bounds;Invalidate(new Rectangle(0,b.Y,ClientSize.Width,b.Height));}}
    void Hover(TreeNode n){if(n==hover)return;Repaint(hover);hover=n;Repaint(n);}
    void DropTarget(TreeNode n,bool invalid){
        if(n==drop&&invalid==invalidDrop)return;Repaint(drop);drop=n;invalidDrop=invalid;targetSince=DateTime.UtcNow;Repaint(drop);
        if(n!=null&&Status!=null)Status(invalid?"不能移动到这里，请选择其他位置。":"松开鼠标，移入「"+n.Text+"」");
    }
    protected override void OnDrawNode(DrawTreeNodeEventArgs e){
        var n=e.Node;var b=n.Bounds;if(b.Height<1)return;
        var row=new Rectangle(0,b.Y,ClientSize.Width,b.Height);bool target=dragActive&&n==drop,sel=n==SelectedNode,hot=!dragActive&&n==hover;
        var bg=target?(invalidDrop?Color.FromArgb(250,234,230):WorkbenchTheme.Selected):sel?WorkbenchTheme.Selected:hot?WorkbenchTheme.Paper:BackColor;
        using(var brush=new SolidBrush(bg))e.Graphics.FillRectangle(brush,row);
        if(sel||target){using(var accent=new SolidBrush(target&&invalidDrop?Color.IndianRed:WorkbenchTheme.Amber))e.Graphics.FillRectangle(accent,0,b.Y,Px(4),b.Height);}
        if(target){using(var border=new Pen(invalidDrop?Color.IndianRed:WorkbenchTheme.Muted))e.Graphics.DrawRectangle(border,1,b.Top,Math.Max(1,Width-4),b.Height-1);}
        int x=b.Left,mid=b.Top+b.Height/2;
        if(n.Nodes.Count>0){int cx=ArrowX(n);using(var pen=new Pen(WorkbenchTheme.Muted,Math.Max(1,Px(1)))){
            var pts=n.IsExpanded?new[]{new Point(cx-Px(4),mid-Px(2)),new Point(cx,mid+Px(2)),new Point(cx+Px(4),mid-Px(2))}:new[]{new Point(cx-Px(2),mid-Px(4)),new Point(cx+Px(2),mid),new Point(cx-Px(2),mid+Px(4))};
            e.Graphics.DrawLines(pen,pts);
        }}
        int iconX=x-Px(15);using(var pen=new Pen(WorkbenchTheme.Muted,Math.Max(1,Px(1)))){
            if(n.ImageIndex==1){e.Graphics.DrawRectangle(pen,iconX+Px(3),mid-Px(7),Px(9),Px(13));e.Graphics.DrawLine(pen,iconX+Px(5),mid,iconX+Px(10),mid);}
            else{e.Graphics.DrawRectangle(pen,iconX,mid-Px(5),Px(14),Px(10));e.Graphics.DrawLine(pen,iconX,mid-Px(2),iconX+Px(14),mid-Px(2));}
        }
        TextRenderer.DrawText(e.Graphics,n.Text,Font,new Rectangle(x+Px(3),b.Top,Math.Max(1,ClientSize.Width-x-Px(6)),b.Height),
            n.ForeColor.IsEmpty?ForeColor:n.ForeColor,TextFormatFlags.NoPrefix|TextFormatFlags.EndEllipsis|TextFormatFlags.VerticalCenter|TextFormatFlags.SingleLine|TextFormatFlags.NoPadding);
    }
    // Keep ownership of the press gesture over both the native label and the empty row area.
    protected override void WndProc(ref Message m){
        const int down=0x201,up=0x202,twice=0x203;
        if(m.Msg==down||m.Msg==up||m.Msg==twice){
            int xy=unchecked((int)m.LParam.ToInt64());var p=new Point((short)xy,(short)(xy>>16));var n=RowAt(p);
            var e=new MouseEventArgs(MouseButtons.Left,m.Msg==twice?2:1,p.X,p.Y,0);
            if(m.Msg==down)OnMouseDown(e);
            else if(m.Msg==up)OnMouseUp(e);
            else if(n!=null&&(n.Nodes.Count==0||Math.Abs(p.X-ArrowX(n))>Indent/2)){
                SelectedNode=n;if(n.Nodes.Count>0)n.Toggle();
                OnNodeMouseDoubleClick(new TreeNodeMouseClickEventArgs(n,MouseButtons.Left,2,p.X,p.Y));
            }
            m.Result=IntPtr.Zero;return;
        }
        base.WndProc(ref m);
    }
    protected override void OnMouseDown(MouseEventArgs e){
        var n=RowAt(e.Location);base.OnMouseDown(e);if(e.Button!=MouseButtons.Left||n==null)return;
        Focus();if(n.Nodes.Count>0&&Math.Abs(e.X-ArrowX(n))<=Indent/2){n.Toggle();return;}
        pressed=n;SelectedNode=n;origin=e.Location;Capture=true;
    }
    protected override void OnMouseMove(MouseEventArgs e){
        base.OnMouseMove(e);Hover(RowAt(e.Location));
        if(e.Button!=MouseButtons.Left||pressed==null||dragActive)return;
        var threshold=SystemInformation.DragSize;
        if(Math.Abs(e.X-origin.X)<Math.Max(Px(5),threshold.Width/2)&&Math.Abs(e.Y-origin.Y)<Math.Max(Px(5),threshold.Height/2))return;
        StartDrag(pressed);
    }
    protected override void OnItemDrag(ItemDragEventArgs e){base.OnItemDrag(e);if(e.Button==MouseButtons.Left)StartDrag(e.Item as TreeNode);}
    void StartDrag(TreeNode source){
        pressed=null;Capture=false;if(dragActive||source==null||MayDrag==null||!MayDrag(source))return;
        SelectedNode=source;
        try{dragActive=true;travel.Start();var result=DoDragDrop(new DataObject("LayerDesk.Entry",source.Name),DragDropEffects.Move);
            if(result==DragDropEffects.None&&Status!=null)Status("拖动已取消");}
        finally{travel.Stop();dragActive=false;DropTarget(null,false);Hover(null);Invalidate();}
    }
    protected override void OnMouseUp(MouseEventArgs e){
        var row=pressed;pressed=null;Capture=false;base.OnMouseUp(e);
        if(e.Button==MouseButtons.Left&&row!=null&&row==RowAt(e.Location)&&RowClick!=null)RowClick(row);
    }
    protected override void OnMouseCaptureChanged(EventArgs e){if(!Capture)pressed=null;base.OnMouseCaptureChanged(e);}
    protected override void OnMouseLeave(EventArgs e){Hover(null);base.OnMouseLeave(e);}
    protected override void OnDragEnter(DragEventArgs e){base.OnDragEnter(e);DragFeedback(e);}
    protected override void OnDragOver(DragEventArgs e){base.OnDragOver(e);DragFeedback(e);}
    TreeNode SourceNode(DragEventArgs e){
        if(!dragActive||!e.Data.GetDataPresent("LayerDesk.Entry"))return null;
        return SelectedNode!=null&&SelectedNode.Name==(e.Data.GetData("LayerDesk.Entry") as string)?SelectedNode:null;
    }
    void DragFeedback(DragEventArgs e){
        var src=SourceNode(e);var dest=RowAt(PointToClient(new Point(e.X,e.Y)));
        bool valid=src!=null&&dest!=null&&MayDrop!=null&&MayDrop(src,dest);
        e.Effect=valid?DragDropEffects.Move:DragDropEffects.None;DropTarget(dest,!valid);
    }
    void ScrollAndExpand(){
        var p=PointToClient(MousePosition);if(!ClientRectangle.Contains(p))return;
        if(drop!=null&&!invalidDrop&&!drop.IsExpanded&&drop.Nodes.Count>0&&(DateTime.UtcNow-targetSince).TotalMilliseconds>650)drop.Expand();
        if(TopNode==null)return;
        if(p.Y<Px(20)&&TopNode.PrevVisibleNode!=null)TopNode=TopNode.PrevVisibleNode;
        if(p.Y>Height-Px(20)){var bottom=RowAt(new Point(p.X,Height-2));if(bottom!=null&&bottom.NextVisibleNode!=null)bottom.NextVisibleNode.EnsureVisible();}
    }
    protected override void OnDragLeave(EventArgs e){DropTarget(null,false);base.OnDragLeave(e);}
    protected override void OnDragDrop(DragEventArgs e){base.OnDragDrop(e);var src=SourceNode(e);var dest=RowAt(PointToClient(new Point(e.X,e.Y)));
        bool valid=src!=null&&dest!=null&&MayDrop(src,dest);e.Effect=valid?DragDropEffects.Move:DragDropEffects.None;if(valid)MoveEntry(src,dest);}
    protected override void Dispose(bool disposing){if(disposing)travel.Dispose();base.Dispose(disposing);}
}
}
