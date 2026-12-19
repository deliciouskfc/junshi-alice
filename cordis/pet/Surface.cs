using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Drawing.Drawing2D;
using System.Runtime.InteropServices;
using System.Windows.Forms;

// One 32-bit premultiplied DIB per visible layer. Reuse until dimensions change.
// Forms are tool windows, never activated and never take the text caret.
internal class Glass : Form {
    [StructLayout(LayoutKind.Sequential,Pack=1)]
    struct Blend { public byte op,flags,alpha,format; }
    [StructLayout(LayoutKind.Sequential)]
    struct BitmapInfo {
        public int bytes,width,height;
        public short planes,bits;
        public int compression,size,xppm,yppm,palette,important;
    }
    [DllImport("user32.dll")] static extern bool UpdateLayeredWindow(IntPtr window,IntPtr screen,ref Point dest,ref Size size,IntPtr dc,ref Point src,int key,ref Blend blend,int flags);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr window,IntPtr after,int x,int y,int w,int h,int flags);
    [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr hdc);
    [DllImport("gdi32.dll")] static extern IntPtr CreateDIBSection(IntPtr hdc,ref BitmapInfo info,uint color,out IntPtr bits,IntPtr section,uint offset);
    [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr hdc);
    [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr hdc,IntPtr obj);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr obj);
    readonly bool passive;
    Bitmap map;
    Graphics canvas;
    IntPtr buffer,previous,dc;
    internal readonly Ink PaintKit=new Ink();
    public bool Live {get{return map!=null;}}
    internal Rectangle LastArea {get; set;}
    internal Glass(bool ignoreMouse=false){
        passive=ignoreMouse;
        FormBorderStyle=FormBorderStyle.None;
        ShowInTaskbar=false;TopMost=true;
        AutoScaleMode=AutoScaleMode.None;
        StartPosition=FormStartPosition.Manual;
        Location=new Point(-15000,-15000);
        if(!ignoreMouse)Cursor=Cursors.Hand;
    }
    protected override CreateParams CreateParams{
        get{
            var p=base.CreateParams;
            p.ExStyle|=0x80000|0x8000000|0x80;
            if(passive)p.ExStyle|=0x20;
            return p;
        }
    }
    protected override bool ShowWithoutActivation{get{return true;}}
    protected virtual bool ContainsHit(int x,int y){return true;}
    protected override void WndProc(ref Message m){
        if(m.Msg==0x0021){m.Result=new IntPtr(3);return;}
        if(m.Msg==0x0084&&Live){
            long pair=m.LParam.ToInt64();
            int x=unchecked((short)pair)-LastArea.X,y=unchecked((short)(pair>>16))-LastArea.Y;
            if(passive||!ContainsHit(x,y)){m.Result=new IntPtr(-1);return;}
        }
        base.WndProc(ref m);
    }
    void ReleaseBuffer(){
        if(canvas!=null){canvas.Dispose();canvas=null;}
        if(map!=null){map.Dispose();map=null;}
        if(previous!=IntPtr.Zero&&previous!=new IntPtr(-1)){SelectObject(dc,previous);previous=IntPtr.Zero;}
        if(buffer!=IntPtr.Zero){DeleteObject(buffer);buffer=IntPtr.Zero;}
        if(dc!=IntPtr.Zero){DeleteDC(dc);dc=IntPtr.Zero;}
    }
    internal Graphics StartFrame(Size size){
        if(size.Width<=0||size.Height<=0||size.Width>4096||size.Height>4096)throw new ArgumentOutOfRangeException("size");
        if(!Live||map.Size!=size){
            ReleaseBuffer();
            var info=new BitmapInfo{bytes=Marshal.SizeOf(typeof(BitmapInfo)),width=size.Width,height=-size.Height,planes=1,bits=32};
            dc=CreateCompatibleDC(IntPtr.Zero);
            IntPtr ptr;
            buffer=CreateDIBSection(dc,ref info,0,out ptr,IntPtr.Zero,0);
            if(buffer==IntPtr.Zero||ptr==IntPtr.Zero||dc==IntPtr.Zero){ReleaseBuffer();throw new InvalidOperationException("No DIB");}
            previous=SelectObject(dc,buffer);
            if(previous==IntPtr.Zero||previous==new IntPtr(-1)){ReleaseBuffer();throw new InvalidOperationException("No bitmap");}
            map=new Bitmap(size.Width,size.Height,4*size.Width,PixelFormat.Format32bppPArgb,ptr);
            canvas=Graphics.FromImage(map);
        }
        canvas.ResetTransform();
        canvas.ResetClip();
        canvas.CompositingMode=CompositingMode.SourceOver;
        canvas.Clear(Color.Transparent);
        PaintKit.Use(canvas);
        return canvas;
    }
    internal void ShowFrame(Point location,byte opacity=255,bool show=true){
        if(!Live)throw new InvalidOperationException();
        canvas.Flush(FlushIntention.Sync);
        var blend=new Blend{alpha=opacity,format=1};
        Point zero=Point.Empty;Size s=map.Size;
        LastArea=new Rectangle(location,s);
        if(!UpdateLayeredWindow(Handle,IntPtr.Zero,ref location,ref s,dc,ref zero,0,ref blend,2))throw new InvalidOperationException("No layered window");
        if(show&&!Visible)Show();
    }
    internal void MoveOnly(Point location){
        if(!Visible||LastArea.Location!=location) {
            LastArea=new Rectangle(location,LastArea.Size);
            SetWindowPos(Handle,new IntPtr(-1),location.X,location.Y,0,0,1|16);
            if(!Visible)Show();
        }
    }
    internal void SaveCheck(string file){
        if(!Live)return;
        canvas.Flush(FlushIntention.Sync);map.Save(file,ImageFormat.Png);
    }
    protected override void Dispose(bool disposing){
        if(disposing){ReleaseBuffer();PaintKit.Dispose();}
        base.Dispose(disposing);
    }
}
