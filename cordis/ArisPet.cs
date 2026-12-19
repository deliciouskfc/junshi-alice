using System;
using System.IO;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Windows.Forms;
using System.Threading;

// A non-activating desktop toolbar. The launcher, portrait and animated
// feedback use independent native surfaces and share no conversation state.
internal sealed partial class ArisPet : Glass {
    readonly Stopwatch watch=Stopwatch.StartNew();
    readonly System.Windows.Forms.Timer clock=new System.Windows.Forms.Timer();
    readonly ContextMenuStrip menu=new ContextMenuStrip();
    readonly AgentWindow active=new AgentWindow();
    readonly Bitmap portrait;
    readonly Options options=new Options();
    readonly Board board;
    readonly Launcher panel;
    readonly Feedback feedback;
    readonly bool preview;
    readonly Action<string> testLaunch;
    ToolStripMenuItem pinned,detail,reduce,byEdit,byWindow,sizeMenu;
    NotifyIcon tray;
    Icon icon;
    Point pressed,origin;
    bool holding,dragging,interacting,inTick,hasShown,exiting;
    double nextLocate,lastLaunch=-100,lastWarn=-100;
    int previousWidth;
    int previousHeight;
    int clickCount;
    double Now {get{return watch.Elapsed.TotalSeconds;}}
    internal ArisPet(bool test,Action<string> checkOpen=null,LocalMeter meter=null):base(){
        preview=test;testLaunch=checkOpen;
        Text="小爱丽丝 · 军师爱丽丝";
        portrait=PetPaths.Asset("aris-pixel.png");
        board=new Board(OpenWeChat);
        if(!test)options.Load(PetPaths.Settings,board);
        panel=new Launcher(board,meter??new LocalMeter(LocalMeter.DefaultPath),SaveUI,()=>Now,test);
        feedback=new Feedback(test);
        if(test)return;
        BuildMenu();
        icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        tray=new NotifyIcon{Icon=icon,Text="小爱丽丝 · 单击打开功能栏，右键设置",ContextMenuStrip=menu};
        tray.MouseClick+=delegate(object s,MouseEventArgs e){
            if(e.Button!=MouseButtons.Left)return;
            if(Visible)Toggle();
            else menu.Show(Cursor.Position);
        };
        tray.Visible=true;
        clock.Tick+=delegate{TickPet();};
        clock.Interval=55;
        clock.Start();
    }
    ToolStripMenuItem AddItem(string name,Action action){
        var entry=new ToolStripMenuItem(name);
        entry.Click+=delegate{action();};
        menu.Items.Add(entry);return entry;
    }
    void BuildMenu(){
        menu.Font=new Font("Microsoft YaHei UI",9.5f);
        AddItem("军师爱丽丝 · 微信分析",OpenWeChat);
        menu.Items.Add(new ToolStripSeparator());
        pinned=AddItem("固定功能栏",delegate{
            board.Pinned=!board.Pinned;SaveUI();
            if(board.Pinned)panel.Begin(Now,clickCount,options.Calm);
        });
        detail=AddItem("显示用量明细",delegate{
            board.Expanded=!board.Expanded;SaveUI();
            panel.Begin(Now,clickCount,options.Calm);
        });
        menu.Items.Add(new ToolStripSeparator());
        byEdit=AddItem("趴在输入框上方",()=>SetAnchor(true));
        byWindow=AddItem("靠在窗口上沿",()=>SetAnchor(false));
        sizeMenu=new ToolStripMenuItem("桌宠大小");
        foreach(int width in new int[]{96,120,150}){
            int chosen=width;
            var item=new ToolStripMenuItem((chosen==96?"小":chosen==120?"中":"大")+"    "+chosen);
            item.Tag=chosen;
            item.Click+=delegate{options.Width=chosen;SaveUI();nextLocate=0;};
            sizeMenu.DropDownItems.Add(item);
        }
        menu.Items.Add(sizeMenu);
        reduce=AddItem("减少动效",delegate{options.Calm=!options.Calm;SaveUI();});
        menu.Items.Add(new ToolStripSeparator());
        AddItem("退出小爱丽丝",delegate{exiting=true;clock.Stop();Application.ExitThread();});
        menu.Opening+=delegate{
            byEdit.Checked=options.Dock;byWindow.Checked=!options.Dock;
            reduce.Checked=options.Calm;pinned.Checked=board.Pinned;detail.Checked=board.Expanded;
            foreach(ToolStripMenuItem item in sizeMenu.DropDownItems)item.Checked=(int)item.Tag==options.Width;
        };
    }
    void SaveUI(){if(!preview)options.Save(PetPaths.Settings,board);}
    void SetAnchor(bool follow){options.Dock=follow;options.Offset=Point.Empty;active.Reset();nextLocate=0;SaveUI();}
    void OpenWeChat(){
        string mode=active.Agent??"wechat";
        if(preview){if(testLaunch!=null)testLaunch(mode);return;}
        if(Now-lastLaunch<1.35)return;
        lastLaunch=Now;
        try{
            if(!File.Exists(PetPaths.Python)||!File.Exists(PetPaths.MainPy))throw new IOException();
            Directory.CreateDirectory(PetPaths.Work);
            var si=new ProcessStartInfo(PetPaths.Python,"-I -B -X utf8 \""+PetPaths.MainPy+"\" standalone");
            si.UseShellExecute=false;si.CreateNoWindow=true;si.WorkingDirectory=PetPaths.Work;
            foreach(string k in new[]{"TEMP","TMP","TMPDIR"})si.EnvironmentVariables[k]=PetPaths.Work;
            foreach(string k in new[]{"SLM_JOB","SLM_DATA","SLM_WORK","SLM_TEST"})si.EnvironmentVariables.Remove(k);
            si.EnvironmentVariables["SLM_VIEW"]=mode;
            using(Process p=Process.Start(si)){}
        }catch(Exception){Notify("工作台暂时无法启动，请检查军师爱丽丝的安装目录和 Python 配置。");}
    }
    void Notify(string message){
        if(tray!=null&&Now-lastWarn>10){
            lastWarn=Now;
            tray.ShowBalloonTip(3600,"小爱丽丝",message,ToolTipIcon.Info);
        }
    }
    internal static void DrawPortrait(Graphics g,Image art,Rectangle rect){
        g.InterpolationMode=InterpolationMode.HighQualityBicubic;
        g.PixelOffsetMode=PixelOffsetMode.HighQuality;
        using(var attributes=new ImageAttributes()){
            attributes.SetWrapMode(WrapMode.TileFlipXY);
            g.DrawImage(art,rect,0,0,art.Width,art.Height,GraphicsUnit.Pixel,attributes);
        }
    }
    void PositionAt(Point at,Size size){
        if(!Live||previousWidth!=size.Width||previousHeight!=size.Height){
            Graphics g=StartFrame(size);DrawPortrait(g,portrait,new Rectangle(Point.Empty,size));
            ShowFrame(at,255,!preview);previousWidth=size.Width;previousHeight=size.Height;
        }else if(!preview)MoveOnly(at);
        else LastArea=new Rectangle(at,size);
    }
    void ClearDesktop(){
        if(Visible)Hide();
        if(feedback.Visible)feedback.Hide();
        panel.Suspend();hasShown=false;holding=dragging=interacting=false;
        if(Capture)Capture=false;
        clock.Interval=228;
    }
    void UpdateTarget(double now){
        if(holding||menu.Visible||panel.Capture)return;
        IntPtr h=Docking.GetForegroundWindow();
        if(h==Handle||panel.IsHandleCreated&&h==panel.Handle)return;
        if(h!=active.Window&&hasShown){panel.Suspend();hasShown=false;}
        if(!active.Select(this,h,now,options.Dock)){ClearDesktop();return;}
        int w=Motion.I(options.Width*active.Scale);
        var size=new Size(w,Motion.I(w*(double)portrait.Height/portrait.Width));
        Point at=Docking.Place(active.Bounds,active.Area,options.Dock?active.Edit:null,size,options.Offset,active.Scale);
        PositionAt(at,size);
        if(!hasShown&&board.Pinned)panel.Begin(now,clickCount,options.Calm);
        hasShown=true;
    }
    void TickPet(){
        if(inTick||exiting)return;
        inTick=true;
        try{
            double now=Now;
            if(!Visible||now>=nextLocate){
                UpdateTarget(now);nextLocate=now+.155;
            }
            if(!Visible)return;
            Point cursor=Cursor.Position;
            bool over=interacting||LastArea.Contains(cursor);
            feedback.PaintUi(now,LastArea,over,holding,dragging,options.Calm,panel.Open);
            panel.TickUi(now,LastArea,active.Area,active.Scale,options.Calm,cursor,menu.Visible);
            int delay=panel.Moving(now)?17:(holding||panel.Open&&Motion.Near(panel.LastArea,cursor,2)?29:
                      !options.Calm&&feedback.Busy(now)?27:options.Calm?141:78);
            if(clock.Interval!=delay)clock.Interval=delay;
        }catch(Exception){ClearDesktop();Notify("桌面位置变化，正在重新连接 Agent 窗口。");}
        finally{inTick=false;}
    }
    void Toggle(){
        if(panel.Open)panel.Dismiss(true,options.Calm);
        else panel.Begin(Now,clickCount++,options.Calm);
    }
    void PressAt(Point pt){
        holding=true;dragging=false;pressed=pt;origin=LastArea.Location;
        feedback.Down(Now);
        if(!preview){Capture=true;clock.Interval=22;TickPet();}
    }
    void MoveAt(Point pt){
        if(!holding)return;
        int dx=pt.X-pressed.X,dy=pt.Y-pressed.Y;
        if(!dragging&&dx*dx+dy*dy>=Math.Pow(5.5*active.Scale,2))dragging=true;
        if(!dragging)return;
        var p=Motion.OnScreen(new Point(origin.X+dx,origin.Y+dy),LastArea.Size,active.Area);
        if(!preview)MoveOnly(p);else LastArea=new Rectangle(p,LastArea.Size);
    }
    void ReleaseAt(Point pt){
        if(!holding)return;
        MoveAt(pt);
        holding=false;
        if(!preview)Capture=false;
        if(dragging){
            var b=Docking.Place(active.Bounds,active.Area,options.Dock?active.Edit:null,LastArea.Size,Point.Empty,active.Scale);
            options.Offset=new Point(Motion.I((LastArea.Left-b.X)/active.Scale),Motion.I((LastArea.Top-b.Y)/active.Scale));
            SaveUI();
        }else if(Motion.Near(LastArea,pt,1)){
            feedback.Up(Now);Toggle();
        }
        dragging=false;
        if(!preview){clock.Interval=16;TickPet();}
    }
    protected override void OnMouseDown(MouseEventArgs e){
        if(e.Button==MouseButtons.Right&&!preview){menu.Show(Cursor.Position);return;}
        if(e.Button==MouseButtons.Left)PressAt(Cursor.Position);
    }
    protected override void OnMouseEnter(EventArgs e){interacting=true;if(!preview)TickPet();}
    protected override void OnMouseLeave(EventArgs e){interacting=false;}
    protected override void OnMouseMove(MouseEventArgs e){if(holding)MoveAt(Cursor.Position);}
    protected override void OnMouseUp(MouseEventArgs e){if(e.Button==MouseButtons.Left)ReleaseAt(Cursor.Position);}
    protected override void OnMouseCaptureChanged(EventArgs e){
        if(holding&&!Capture){holding=false;dragging=false;}
        base.OnMouseCaptureChanged(e);
    }
    protected override void Dispose(bool disposing){
        if(disposing){
            exiting=true;clock.Dispose();
            if(tray!=null){tray.Visible=false;tray.Dispose();}
            if(icon!=null)icon.Dispose();
            panel.Dispose();feedback.Dispose();menu.Dispose();portrait.Dispose();
        }
        base.Dispose(disposing);
    }
    [STAThread] static int Main(string[] args){
        try{
            Docking.SetProcessDpiAwarenessContext(new IntPtr(-4));Application.EnableVisualStyles();
            if(args.Length==2&&args[0]=="--verify")return Diagnostics.Verify(args[1]);
            bool first;
            using(var only=new Mutex(true,@"Local\AliceChat.Pet.1",out first)){
                if(!first)return 0;
                using(var pet=new ArisPet(false)){var handle=pet.Handle;Application.Run();}
            }
            return 0;
        }catch(Exception){return 2;}
    }
}
