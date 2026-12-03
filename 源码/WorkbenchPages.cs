using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

namespace LayerDesk {
public partial class WorkbenchForm {
    readonly Dictionary<string,WorkbenchForm> pagesByKey=new Dictionary<string,WorkbenchForm>(StringComparer.Ordinal);
    readonly Dictionary<string,PickerWindow> pickers=new Dictionary<string,PickerWindow>();
    bool ending;
    internal static string PageKey(params string[] parts){return String.Join("\0",parts);}
    internal static void PostIfOpen(Control control,Action action){
        if(control.IsDisposed||control.Disposing||!control.IsHandleCreated)return;
        try{control.BeginInvoke(new Action(()=>{if(!control.IsDisposed&&!control.Disposing)action();}));}
        catch(InvalidOperationException){if(!control.IsDisposed&&!control.Disposing&&control.IsHandleCreated)throw;}
    }
    internal void Complete(DialogResult result){DialogResult=result;if(!Modal)Close();}
    internal void ShowPage(string key,WorkbenchForm page){
        if(pagesByKey.ContainsKey(key))page.Dispose();
        ShowPage(key,()=>page);
    }
    internal WorkbenchForm ShowPage(string key,Func<WorkbenchForm> create,Action<WorkbenchForm> accepted=null){
        WorkbenchForm existing;
        if(pagesByKey.TryGetValue(key,out existing)){
            PostIfOpen(existing,()=>{
                if(existing.IsDisposed)return;
                if(existing.WindowState==FormWindowState.Minimized)SendMessage(existing.Handle,0x112,(IntPtr)0xf120,IntPtr.Zero);
                existing.Activate();existing.BringToFront();
            });return existing;
        }
        var page=create();
        try{
            page.StartPosition=FormStartPosition.Manual;var area=Screen.FromControl(this).WorkingArea;
            page.Location=new Point(Math.Max(area.Left,Math.Min(area.Right-page.Width,Left+(Width-page.Width)/2)),
                Math.Max(area.Top,Math.Min(area.Bottom-page.Height,Top+(Height-page.Height)/2)));
            page.ShowInTaskbar=true;
            pagesByKey.Add(key,page);
            page.FormClosed+=(s,e)=>{
                pagesByKey.Remove(key);
                if(!ending&&page.DialogResult==DialogResult.OK&&accepted!=null){
                    try{accepted(page);}catch(Exception ex){WorkbenchNotice.Show(this,ex.Message,WorkbenchBrand.Name);}
                }
            };
            // An independent top-level window can go behind the workbench as well as in front of it.
            page.Show();return page;
        }catch{pagesByKey.Remove(key);page.Dispose();throw;}
    }
    internal void Browse(string key,Func<CommonDialog> create,Action<string> selected){
        PickerWindow existing;
        if(pickers.TryGetValue(key,out existing)){existing.Activate();return;}
        var picker=new PickerWindow();pickers.Add(key,picker);
        picker.Start(this,create,(path,error)=>{
            pickers.Remove(key);
            if(ending)return;
            try{if(error!=null)throw error;if(path!=null)selected(path);}
            catch(Exception ex){WorkbenchNotice.Show(this,ex.Message,WorkbenchBrand.Name);}
        });
    }
    void ClosePages(){
        if(ending)return;ending=true;
        foreach(var picker in pickers.Values)picker.Cancel();
        foreach(var page in pagesByKey.Values.ToArray())if(!page.IsDisposed){
            page.Close();
            if(!page.IsDisposed)page.Dispose();
        }
    }
    protected override void OnFormClosed(FormClosedEventArgs e){ClosePages();base.OnFormClosed(e);}
    protected override void Dispose(bool disposing){if(disposing)ClosePages();base.Dispose(disposing);}

    // The shell runs a modal loop for its own dialog. Give it a separate STA
    // and a private handle so it never disables windows on the workbench UI thread.
    sealed class PickerWindow {
        IntPtr owner;
        volatile bool cancelled;
        delegate bool EnumWindow(IntPtr window,IntPtr data);
        [DllImport("user32.dll")] static extern IntPtr GetLastActivePopup(IntPtr window);
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window,IntPtr process);
        [DllImport("user32.dll")] static extern bool EnumThreadWindows(uint thread,EnumWindow each,IntPtr data);
        [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr window,StringBuilder value,int size);
        [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);
        [DllImport("user32.dll")] static extern bool PostMessage(IntPtr window,int msg,IntPtr w,IntPtr l);
        IntPtr Popup(){
            var handle=Interlocked.CompareExchange(ref owner,IntPtr.Zero,IntPtr.Zero);
            if(handle==IntPtr.Zero)return IntPtr.Zero;
            uint thread=GetWindowThreadProcessId(handle,IntPtr.Zero);if(thread==0)return IntPtr.Zero;
            var popup=GetLastActivePopup(handle);
            if(popup!=handle&&IsWindowVisible(popup)&&GetWindowThreadProcessId(popup,IntPtr.Zero)==thread)return popup;
            // Some shell pickers never register as the hidden owner's last active popup.
            IntPtr found=IntPtr.Zero;
            EnumThreadWindows(thread,(h,data)=>{
                if(!IsWindowVisible(h))return true;
                var name=new StringBuilder(32);GetClassName(h,name,name.Capacity);
                if(name.ToString()!="#32770")return true;found=h;return false;
            },IntPtr.Zero);
            return found;
        }
        public void Activate(){var popup=Popup();if(popup!=IntPtr.Zero)SetForegroundWindow(popup);}
        public void Cancel(){cancelled=true;var popup=Popup();if(popup!=IntPtr.Zero)PostMessage(popup,0x10,IntPtr.Zero,IntPtr.Zero);}
        public void Start(Form window,Func<CommonDialog> create,Action<string,Exception> finish){
            var center=window.PointToScreen(new Point(window.ClientSize.Width/2,window.ClientSize.Height/2));
            var thread=new Thread(()=>{
                string path=null;Exception error=null;
                try{
                    using(var proxy=new Form{ShowInTaskbar=false,StartPosition=FormStartPosition.Manual,Location=center,Size=new Size(1,1)})
                    using(var dialog=create())
                    using(var timer=new System.Windows.Forms.Timer{Interval=120}){
                        Interlocked.Exchange(ref owner,proxy.Handle);
                        var file=dialog as FileDialog;if(file!=null)file.RestoreDirectory=true;
                        timer.Tick+=(s,e)=>{if(cancelled)Cancel();};timer.Start();
                        if(!cancelled&&dialog.ShowDialog(proxy)==DialogResult.OK){
                            path=file!=null?file.FileName:((FolderBrowserDialog)dialog).SelectedPath;
                        }
                    }
                }catch(Exception ex){error=ex;}
                finally{Interlocked.Exchange(ref owner,IntPtr.Zero);}
                if(cancelled)return;
                try{window.BeginInvoke(new Action(()=>{if(!window.IsDisposed&&!window.Disposing)finish(path,error);}));}
                catch(InvalidOperationException){}
            });
            thread.IsBackground=true;thread.SetApartmentState(ApartmentState.STA);thread.Start();
        }
    }
}
}
