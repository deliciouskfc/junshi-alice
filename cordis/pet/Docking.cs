using System;
using System.Diagnostics;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;

internal static class Docking {
    [StructLayout(LayoutKind.Sequential)] struct Rect {public int L,T,R,B;}
    [DllImport("user32.dll")] internal static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out int p);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out Rect r);
    [DllImport("user32.dll")] internal static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] internal static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    public static string Agent(string name){
        switch(name.ToLowerInvariant()){
            case "chatgpt":case "codex":return "codex";
            case "antigravity":return "agy";
            case "claude":case "cursor":case "code":return "wechat";
            default:return null;
        }
    }
    public static string AppName(IntPtr h){
        int id;GetWindowThreadProcessId(h,out id);
        if(id<=0)return "";
        try{using(Process p=Process.GetProcessById(id))return p.ProcessName;}
        catch(ArgumentException){return "";}catch(InvalidOperationException){return "";}
    }
    public static Rectangle Bounds(IntPtr h){
        Rect r;
        if(h==IntPtr.Zero||IsIconic(h)||!GetWindowRect(h,out r))return Rectangle.Empty;
        return Rectangle.FromLTRB(r.L,r.T,r.R,r.B);
    }
    public static float Scale(IntPtr h){
        uint x=GetDpiForWindow(h);return x<72?1:Math.Min(4,x/96f);
    }
    public static Rectangle? Pick(Rectangle win,Rectangle? best,Rectangle field) {
        if(field.Width<Math.Min(274,Math.Max(136,win.Width*.2))||field.Height<12||field.Height>win.Height*.57||
            field.Bottom<win.Top+win.Height*.53||!win.IntersectsWith(field))return best;
        if(field.Left<win.Left-6||field.Right>win.Right+6||field.Bottom>win.Bottom+6)return best;
        if(!best.HasValue||field.Bottom+Math.Min(field.Width,850)*.3>best.Value.Bottom+Math.Min(best.Value.Width,850)*.3)return field;
        return best;
    }
    // Only visual bounds of visible, non-password edits. Do not request
    // text, value, selection, accessibility names, or window titles.
    public static Rectangle? Composer(IntPtr h,Rectangle win) {
        var a=AutomationElement.FromHandle(h);
        var cond=new AndCondition(
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Edit),
            new PropertyCondition(AutomationElement.IsOffscreenProperty,false),
            new PropertyCondition(AutomationElement.IsPasswordProperty,false));
        var fields=a.FindAll(TreeScope.Descendants,cond);
        Rectangle? best=null;
        foreach(AutomationElement field in fields){
            var r=field.Current.BoundingRectangle;
            if(!r.IsEmpty)best=Pick(win,best,new Rectangle((int)r.X,(int)r.Y,(int)r.Width,(int)r.Height));
        }
        return best;
    }
    public static Point Place(Rectangle win,Rectangle area,Rectangle? edit,Size pet,Point offset,float scale){
        int x=win.Right-pet.Width-Motion.I(182*scale),y=win.Top-pet.Height+Motion.I(25*scale);
        if(edit.HasValue){
            x=edit.Value.Right-pet.Width-Motion.I(16*scale);
            y=edit.Value.Top-pet.Height-Motion.I(4*scale);
        }else if(y<area.Top+Motion.I(3*scale))y=win.Top+Motion.I(30*scale);
        var pt=new Point(x+Motion.I(offset.X*scale),y+Motion.I(offset.Y*scale));
        return Motion.OnScreen(pt,pet,area);
    }
}
internal sealed class AgentWindow {
    public IntPtr Window;
    public Rectangle Bounds,Area;
    public float Scale=1;
    public Rectangle? Edit;
    public string Agent="wechat";
    public bool Ready;
    bool detecting;
    int misses;
    double nextCheck,nextName,firstCheck;
    public void Reset(){
        Edit=null;nextCheck=-1;misses=0;
    }
    public void Clear(){
        Window=IntPtr.Zero;Ready=false;Reset();
    }
    public bool Select(Control owner,IntPtr h,double now,bool dock){
        if(h==IntPtr.Zero||Docking.IsIconic(h)){Clear();return false;}
        if(Window!=h||now>=nextName){
            var name=Docking.AppName(h);
            string choice=Docking.Agent(name);
            if(choice==null){Clear();return false;}
            Agent=choice;nextName=now+3;
        }
        Rectangle b=Docking.Bounds(h);
        if(b.Width<340||b.Height<220){Clear();return false;}
        if(Window!=h){
            Reset();Window=h;firstCheck=now;Ready=false;
        }else if(b!=Bounds){
            if(Edit.HasValue){
                Rectangle r=Edit.Value;
                r.Offset(b.Left-Bounds.Left+(b.Width-Bounds.Width)/2,b.Bottom-Bounds.Bottom);
                Edit=r;
            }
            nextCheck=0;
        }
        Bounds=b;Area=Screen.FromHandle(h).WorkingArea;Scale=Docking.Scale(h);
        if(!dock){Edit=null;Ready=true;}
        if(dock&&!detecting&&now>=nextCheck){
            nextCheck=now+(Edit.HasValue?2.25:1.2);detecting=true;
            ThreadPool.QueueUserWorkItem(delegate{
                Rectangle? found=null;
                try{found=Docking.Composer(h,b);}catch(Exception){}
                try{
                    owner.BeginInvoke((Action)delegate{
                        detecting=false;
                        if(h!=Window||b!=Bounds)return;
                        if(found.HasValue){Edit=found;misses=0;}
                        else if(++misses>=2)Edit=null;
                        Ready=true;
                    });
                }catch(InvalidOperationException){detecting=false;}
            });
        }
        if(now-firstCheck>.36)Ready=true;
        return Ready;
    }
}
