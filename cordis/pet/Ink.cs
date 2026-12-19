using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Collections.Generic;
using System.Globalization;
using System.Text.RegularExpressions;

// Cache the small, fixed set of paths and paints used by the toolbar.
internal sealed class Ink : IDisposable {
    public Graphics G;
    readonly Dictionary<string,GraphicsPath> paths=new Dictionary<string,GraphicsPath>();
    readonly Dictionary<string,SolidBrush> brushes=new Dictionary<string,SolidBrush>();
    readonly Dictionary<string,Pen> pens=new Dictionary<string,Pen>();
    readonly Dictionary<string,LinearGradientBrush> shades=new Dictionary<string,LinearGradientBrush>();
    readonly Dictionary<string,Font> fonts=new Dictionary<string,Font>();
    readonly StringFormat format=(StringFormat)StringFormat.GenericTypographic.Clone();
    static readonly Regex Token=new Regex(@"[MLZ]|-?(?:\d+(?:\.\d*)?|\.\d+)",RegexOptions.CultureInvariant);
    public void Use(Graphics g) {
        G=g;
        g.SmoothingMode=SmoothingMode.AntiAlias;
        g.CompositingQuality=CompositingQuality.HighSpeed;
        g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;
        g.PixelOffsetMode=PixelOffsetMode.HighQuality;
    }
    public static Color C(string color) {
        int v=int.Parse(color,NumberStyles.HexNumber,CultureInfo.InvariantCulture);
        return Color.FromArgb(color.Length>6?v:unchecked((int)0xff000000)|v);
    }
    public Brush B(string color) {
        SolidBrush v;
        if(!brushes.TryGetValue(color,out v))brushes[color]=v=new SolidBrush(C(color));
        return v;
    }
    public Pen P(string color,float w) {
        string key=color+w.ToString("0.###",CultureInfo.InvariantCulture);
        Pen v;
        if(!pens.TryGetValue(key,out v)){
            v=new Pen(C(color),w){StartCap=LineCap.Round,EndCap=LineCap.Round,LineJoin=LineJoin.Round};
            pens.Add(key,v);
        }
        return v;
    }
    public Brush Gradient(string color,string end,float y,float bottom) {
        string key=color+end+"_"+y+"_"+bottom;
        LinearGradientBrush v;
        if(!shades.TryGetValue(key,out v)){
            v=new LinearGradientBrush(new PointF(0,y),new PointF(0,bottom),C(color),C(end));
            v.WrapMode=WrapMode.TileFlipXY;
            shades.Add(key,v);
        }
        return v;
    }
    public static GraphicsPath Round(RectangleF r,float d){
        var p=new GraphicsPath();
        d=Math.Min(Math.Min(r.Width,r.Height),d*2);
        if(d<=0){p.AddRectangle(r);return p;}
        p.AddArc(r.Left,r.Top,d,d,180,90);p.AddArc(r.Right-d,r.Top,d,d,270,90);
        p.AddArc(r.Right-d,r.Bottom-d,d,d,0,90);p.AddArc(r.Left,r.Bottom-d,d,d,90,90);
        p.CloseFigure();return p;
    }
    public void Card(RectangleF r,float radius,Brush f,string edge=null,float stroke=1) {
        using(var p=Round(r,radius)){
            if(f!=null)G.FillPath(f,p);
            if(edge!=null)G.DrawPath(P(edge,stroke),p);
        }
    }
    public Font Face(float sz,bool bold,bool numeric=false) {
        string key=(bold?"b":"n")+(numeric?"u":"c")+sz;
        Font f;
        if(!fonts.TryGetValue(key,out f)){
            f=new Font(numeric?"Segoe UI":"Microsoft YaHei UI",sz,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel);
            fonts.Add(key,f);
        }
        return f;
    }
    public float Text(string txt,float x,float y,float size,string color,bool bold=false,bool numeric=false,float align=0){
        Font f=Face(size,bold,numeric);
        SizeF measure=G.MeasureString(txt,f,900,format);
        G.DrawString(txt,f,B(color),x-measure.Width*align,y-measure.Height*.5f,format);
        return measure.Width;
    }
    static PointF PointAt(MatchCollection v,ref int i){
        return new PointF(float.Parse(v[i++].Value,CultureInfo.InvariantCulture),float.Parse(v[i++].Value,CultureInfo.InvariantCulture));
    }
    public GraphicsPath Path(string s){
        GraphicsPath p;
        if(paths.TryGetValue(s,out p))return p;
        p=new GraphicsPath(FillMode.Winding);
        var tok=Token.Matches(s);
        int i=0;PointF a=PointF.Empty,first=a;
        while(i<tok.Count){
            string op=tok[i++].Value;
            switch(op){
            case "M":p.StartFigure();first=a=PointAt(tok,ref i);break;
            case "Z":p.CloseFigure();a=first;break;
            case "L":{PointF b=PointAt(tok,ref i);p.AddLine(a,b);a=b;break;}
            default:throw new FormatException("Unexpected path segment: "+op);
            }
        }
        paths.Add(s,p);return p;
    }
    public void Put(string shape,Brush fill,string line=null,float w=3.1f) {
        GraphicsPath p=Path(shape);
        if(fill!=null)G.FillPath(fill,p);
        if(line!=null&&w>0)G.DrawPath(P(line,w),p);
    }
    public void Fill(string s,string c,string edge=null,float w=3.1f){Put(s,B(c),edge,w);}
    public void Ellipse(float x,float y,float rx,float ry,string c,string line=null,float w=2.8f){
        if(rx<=0||ry<=0)return;
        if(c!=null)G.FillEllipse(B(c),x-rx,y-ry,rx*2,ry*2);
        if(line!=null)G.DrawEllipse(P(line,w),x-rx,y-ry,rx*2,ry*2);
    }
    public void Line(float x,float y,float xx,float yy,string color,float w) {G.DrawLine(P(color,w),x,y,xx,yy);}
    public GraphicsState At(float x,float y,float angle=0,float sx=1,float sy=1){
        GraphicsState state=G.Save();G.TranslateTransform(x,y);if(angle!=0)G.RotateTransform(angle);
        if(sx!=1||sy!=1)G.ScaleTransform(sx,sy);
        return state;
    }
    public void Pop(GraphicsState state){G.Restore(state);}
    public void Dispose(){
        foreach(var v in pens.Values)v.Dispose();foreach(var v in brushes.Values)v.Dispose();
        foreach(var v in paths.Values)v.Dispose();foreach(var v in shades.Values)v.Dispose();
        foreach(var v in fonts.Values)v.Dispose();format.Dispose();
    }
}
