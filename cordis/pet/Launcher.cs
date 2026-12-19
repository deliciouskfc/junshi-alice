using System;
using System.Drawing;
using System.Windows.Forms;

internal sealed class Launcher : Glass {
    internal readonly Board Model;
    readonly LocalMeter meter;
    readonly Action changed;
    readonly Func<double> clock;
    readonly bool preview;
    bool wanted,dirty,left,above;
    double transition,away,previous=-1,finish=-1;
    double nextHint;
    float scale=1;
    const int Pad=10;
    Point destination;
    Size dimensions;
    internal bool Open {get{return wanted;}}
    internal bool Moving(double now){return wanted&&now-transition<.21||finish>now;}
    public Launcher(Board model,LocalMeter telemetry,Action save,Func<double> readClock,bool check){
        Model=model;meter=telemetry;clock=readClock;changed=save;preview=check;
        Text="小爱丽丝 · 功能栏";
    }
    public static Point Locate(Rectangle pet,Size size,Rectangle area,float dpi,out bool leftSide,out bool onTop){
        int gap=Motion.I(4*dpi);
        bool fitsLeft=pet.Left-size.Width>=area.Left+gap;
        bool fitsRight=pet.Right+gap+size.Width<=area.Right;
        leftSide=fitsLeft||(!fitsRight&&(pet.Left-area.Left>=area.Right-pet.Right));
        onTop=!fitsLeft&&!fitsRight;
        int x=leftSide?pet.Left-size.Width-gap:pet.Right+gap;
        int y=pet.Bottom-size.Height+Motion.I(Pad*dpi);
        if(onTop){
            x=pet.Left+(pet.Width-size.Width)/2;
            y=pet.Top-size.Height;
            if(y<area.Top)y=pet.Bottom+gap;
        }
        return Motion.OnScreen(new Point(x,y),size,area);
    }
    public void Begin(double now,int style,bool calm=false){
        wanted=true;finish=-1;transition=calm?now-.5:now;away=now;
        Model.Greeting=Math.Abs(style%Board.Greetings.Length);
        Model.ClearInput();meter.Refresh(now,true);nextHint=0;dirty=true;
    }
    public void Dismiss(bool savePin,bool now=false){
        if(!wanted&&!Visible)return;
        if(savePin&&Model.Pinned){Model.Pinned=false;changed();}
        wanted=false;
        Model.ClearInput();
        if(now){finish=-1;if(Visible)Hide();}
        else finish=clock()+.12;
    }
    public void Suspend(){
        wanted=false;finish=-1;Model.ClearInput();
        if(Visible)Hide();
    }
    public void TickUi(double now,Rectangle pet,Rectangle work,float dpi,bool calm,Point pointer,bool menu){
        if(!wanted&&finish<=0)return;
        if(!wanted&&(now>=finish||calm)){finish=-1;if(Visible)Hide();return;}
        if(now-previous<.008)return;
        previous=now;
        if(wanted&&now>=nextHint&&!Capture){
            nextHint=now+1;
            var item=TaskHint.Read(PetPaths.Work,DateTime.Now);
            if(Model.Task!=null||item!=null)dirty=true;
            Model.Task=item;
        }
        float d=Math.Max(.7f,Math.Min(dpi,Math.Min((float)work.Width/(Board.W+Pad*2),(float)work.Height/(Model.H+Pad*2))));
        var size=new Size(Motion.I((Board.W+2*Pad)*d),Motion.I((Model.H+2*Pad)*d));
        var at=Locate(pet,size,work,d,out left,out above);
        if(dimensions!=size||scale!=d||destination!=at)dirty=true;
        scale=d;destination=at;dimensions=size;
        if(wanted&&(Motion.Near(pet,pointer,12)||Motion.Near(new Rectangle(at,size),pointer,16)||menu||Capture))away=now;
        if(wanted&&!Model.Pinned&&now-away>=9)Dismiss(false,calm);
        if(!wanted&&finish<=0)return;
        bool redraw=dirty;
        if(wanted&&meter.Refresh(now))redraw=true;
        float f=calm?1:(wanted?Motion.Ease((float)((now-transition)/.18)):Motion.Clamp((float)((finish-now)/.12)));
        int t=Motion.I(11*(1-f)*d);
        if(above)at.Y+=t;
        else at.X+=left?t:-t;
        if(!redraw&&f>=1&&Visible&&LastArea.Location==at&&finish<=0)return;
        if(redraw||!Live){
            Graphics g=StartFrame(size);g.ScaleTransform(d,d);g.TranslateTransform(Pad,Pad);
            Model.Paint(PaintKit,meter.Current,DateTime.Now);
            dirty=false;
        }
        ShowFrame(at,(byte)Motion.I(255*f),!preview);
        if(f<1)dirty=true;
    }
    protected override bool ContainsHit(int x,int y){
        float u=x/scale-Pad,v=y/scale-Pad;
        return wanted&&u>=0&&v>=0&&u<Board.W&&v<Model.H;
    }
    protected override void OnMouseMove(MouseEventArgs e) {
        if(!wanted)return;
        int last=Model.Hot;int hot=Model.Hover(e.X/scale-Pad,e.Y/scale-Pad);
        if(hot!=last||hot==Board.Graph)dirty=true;
        Cursor=Model.CanClick(hot)?Cursors.Hand:hot==Board.Graph?Cursors.Cross:Cursors.Default;
        away=clock();
    }
    protected override void OnMouseLeave(EventArgs e){
        if(Model.Hot!=Board.Empty){Model.Hot=Board.Empty;dirty=true;}
    }
    protected override void OnMouseDown(MouseEventArgs e){
        if(!wanted||e.Button!=MouseButtons.Left)return;
        Capture=true;Model.Press(e.X/scale-Pad,e.Y/scale-Pad);
        away=clock();dirty=true;
    }
    protected override void OnMouseUp(MouseEventArgs e){
        if(e.Button!=MouseButtons.Left||!wanted)return;
        int id=Model.Release(e.X/scale-Pad,e.Y/scale-Pad);
        Capture=false;dirty=true;away=clock();
        if(id==Board.Close)Dismiss(true);
        if(id==Board.Pin||id==Board.MeterToggle)changed();
        if(id>=0)Dismiss(false,true);
    }
    protected override void OnMouseCaptureChanged(EventArgs e){
        if(!Capture&&Model.Down!=Board.Empty){Model.Down=Board.Empty;dirty=true;}
        base.OnMouseCaptureChanged(e);
    }
    internal void Exercise(PointF logical,bool down){
        if(!preview)throw new InvalidOperationException();
        var e=new MouseEventArgs(MouseButtons.Left,1,Motion.I((Pad+logical.X)*scale),Motion.I((Pad+logical.Y)*scale),0);
        if(down)OnMouseDown(e);else OnMouseUp(e);
    }
}
