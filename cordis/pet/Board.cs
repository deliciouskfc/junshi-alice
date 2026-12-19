using System;
using System.Collections.Generic;
using System.Globalization;
using System.Drawing;
using System.Drawing.Drawing2D;

internal sealed class ToolItem {
    internal readonly string Label,Caption;
    internal readonly Action Run;
    internal readonly Action<Ink,float,float> Icon;
    internal ToolItem(string label,string caption,Action<Ink,float,float> icon,Action run){
        Label=label;Caption=caption;Run=run;Icon=icon;
    }
}

// One registry drives tile count, placement, painting, hit testing and dispatch.
// Add future features here. A click never executes a command obtained from data.
internal sealed class Board {
    public const int Pin=-2,Close=-3,MeterToggle=-4,Graph=-5,Empty=-1;
    public const int W=308,Header=45,Step=60;
    public readonly List<ToolItem> Items=new List<ToolItem>();
    public bool Pinned,Expanded=true;
    public int Hot=Empty,Down=Empty;
    public float PointerX;
    public int Greeting=0;
    public TaskHint Task;
    public int StatsTop{get{return Header+Items.Count*Step+2+(Task==null?0:46);}}
    public int H{get{return StatsTop+(Expanded?152:43);}}
    public static readonly string[] Greetings={"邦邦咔邦！Sensei","勇者小队，集合！","Sensei，出发吧！"};
    public Board(Action openWeChat){
        Items.Add(new ToolItem("军师爱丽丝","微信分析",ChatIcon,openWeChat));
    }
    internal const string Dark="192C51",Blue="1165BA",Muted="5A6F8A",Light="E8F5FF",Bright="00BEE8";
    internal static void Pixels(Ink i,string[] rows,float x,float y,float block,string color){
        for(int n=0;n<rows.Length;n++){
            string line=rows[n];
            for(int j=0;j<line.Length;){
                if(line[j]!='#'){j++;continue;}
                int a=j;
                while(j<line.Length&&line[j]=='#')j++;
                i.G.FillRectangle(i.B(color),x+a*block,y+n*block,(j-a)*block+.04f,block+.04f);
            }
        }
    }
    static readonly string[] heart={"..##.##..",".#######.","#########","#########",".#######.","..#####..","...###...","....#...."};
    static readonly string[] gleam={"...#...","...#...","..###..","#######","..###..","...#...","...#..."};
    internal static void PixelStar(Ink i,float x,float y,float block,string color){
        Pixels(i,gleam,x-3.5f*block,y-3.5f*block,block,color);
    }
    internal static void PixelHeart(Ink i,float x,float y,float block,string color){
        Pixels(i,heart,x-4.5f*block,y-4*block,block,color);
        i.G.FillRectangle(i.B("F5FFEB"),x-2.6f*block,y-2.7f*block,1.5f*block,1.2f*block);
    }
    static void ChatIcon(Ink i,float x,float y){
        var t=i.At(x,y);
        i.Fill("M-13 -12 L12 -12 L12 -9 L15 -9 L15 7 L12 7 L12 10 L-3 10 L-3 13 L-7 13 L-7 16 L-11 16 L-11 10 L-14 10 L-14 7 L-17 7 L-17 -9 L-13 -9Z","10234E");
        i.Fill("M-13 -14 L12 -14 L12 -11 L15 -11 L15 5 L12 5 L12 8 L-3 8 L-3 11 L-7 11 L-7 14 L-11 14 L-11 8 L-14 8 L-14 5 L-17 5 L-17 -11 L-13 -11Z","F0FCFF");
        PixelHeart(i,-.8f,-2,1.79f,"FF6582");
        i.Pop(t);
    }
    public bool CanClick(int id){return id==Close||id==Pin||id==MeterToggle||(id>=0&&id<Items.Count);}
    public void ClearInput(){Down=Hot=Empty;PointerX=-1;}
    public int Hit(float x,float y){
        if(x<0||y<0||x>=W||y>=H)return Empty;
        if(y<42){
            if(x>W-40)return Close;
            if(x>W-72)return Pin;
        }
        if(y>=Header&&y<StatsTop&&x>=14&&x<W-14){
            int id=(int)(y-Header)/Step;
            if(id<Items.Count&&y-Header-id*Step<Step-7)return id;
        }
        if(y>=StatsTop&&y<StatsTop+32)return MeterToggle;
        if(Expanded&&x>=151&&x<=W-12&&y>=StatsTop+32&&y<StatsTop+90)return Graph;
        return Empty;
    }
    public int Hover(float x,float y){
        PointerX=x;return Hot=Hit(x,y);
    }
    public void Press(float x,float y){Down=Hover(x,y);}
    public int Release(float x,float y){
        int id=Hover(x,y);
        bool same=id==Down;Down=Empty;
        if(!same||!CanClick(id))return Empty;
        if(id==Pin)Pinned=!Pinned;
        if(id==MeterToggle)Expanded=!Expanded;
        if(id>=0)Items[id].Run();
        return id;
    }
    public static string N(double n){
        if(n<0)return "—";
        if(n>=1000000000)return (n/1000000000).ToString("0.#",CultureInfo.InvariantCulture)+"B";
        if(n>=1000000)return (n/1000000).ToString("0.#",CultureInfo.InvariantCulture)+"M";
        if(n>=10000)return (n/1000).ToString("0.#",CultureInfo.InvariantCulture)+"k";
        if(n>0&&n<.05)return "<0.1";
        return n.ToString("#,##0.#",CultureInfo.InvariantCulture);
    }
    static string Ms(long v){return v<0?"—":v>=1000?(v/1000d).ToString("0.##",CultureInfo.InvariantCulture)+" s":v+" ms";}
    public void Paint(Ink i,Meter meter,DateTime localNow){
        var frame=new RectangleF(.95f,.95f,W-2,H-2);
        for(int n=6;n>0;n--)i.Card(new RectangleF(1-n,3.4f-n,W-2+2*n,H+2*n-1),16+n,i.B(n==1?"19233A71":"09243A61"));
        i.Card(frame,16,i.Gradient("F2FBFF","FFFFFF",-10,154),"293D66",1.65f);
        i.Card(new RectangleF(2.6f,2.6f,W-5.2f,H-5.2f),14.8f,null,"FFFFFF",2);
        // Small squares echo the pixel portrait without covering the controls.
        PixelStar(i,24,23,2.52f,"04AEDA");PixelStar(i,34,14,1.08f,"F4BC53");
        i.Text(Greetings[Greeting%Greetings.Length],43,22.5f,14.1f,Dark,true);
        if(Pinned||Hot==Pin)i.Card(new RectangleF(W-71,8,29,28),8,i.B(Pinned?"D4F5FC":"DDEBF5"));
        if(Hot==Close)i.Card(new RectangleF(W-40,8,29,28),8,i.B("FFE8EB"));
        var pin=i.At(W-56.5f,22,Pinned?0:28);
        const string pinShape="M-5 -6 L5 -6 L3.5 -5 L3.5 .5 L6 3 L-6 3 L-3.5 .5 L-3.5 -5Z";
        i.Put(pinShape,Pinned?i.B("00A9CA"):null,Pinned?"02769D":Muted,1.55f);
        i.Line(0,3,0,7,Pinned?"02769D":Muted,1.75f);i.Pop(pin);
        string xColor=Hot==Close?"C03E60":Muted;
        i.Line(W-30,17.5f,W-21,26.5f,xColor,1.8f);i.Line(W-30,26.5f,W-21,17.5f,xColor,1.8f);
        for(int n=0;n<Items.Count;++n)Tile(i,n,Items[n]);
        if(Task!=null)Task.Draw(i,StatsTop-46);
        var lower=i.At(0,StatsTop);DrawUsage(i,meter,localNow);i.Pop(lower);
    }
    void Tile(Ink i,int n,ToolItem tool){
        bool focus=Hot==n,pressed=focus&&Down==n;
        var tr=i.At(14,Header+n*Step+(pressed?1.5f:0));
        int w=W-28;
        var r=new RectangleF(0,0,w,Step-7);
        i.Card(new RectangleF(0,2,w,Step-7),11,i.B("CEE4F1"));
        using(var grad=new LinearGradientBrush(r,Ink.C(pressed?"153463":focus?"23558E":"233860"),Ink.C(focus?"197EA7":"205E89"),3f)){
            i.Card(r,11,grad);
        }
        i.Fill("M195 0 L235 0 L202 53 L162 53Z","0C8AF3FF");
        i.Fill("M241 0 L249 0 L215 53 L207 53Z","1692F6FF");
        PixelStar(i,227,35,1.55f,"7782ECFB");PixelStar(i,215,14,1.12f,"AAE2FFFF");
        tool.Icon(i,31,27);
        i.Text(tool.Label,57,26.2f,16.3f,"FFFFFF",true);
        i.Text(tool.Caption,138,26.7f,12,"A7F3FF",true);
        int arrow=focus?262:259;
        i.Line(arrow-5,21,arrow+.5f,26.5f,"E4FDFF",2.4f);
        i.Line(arrow+.5f,26.5f,arrow-5,32,"E4FDFF",2.4f);
        i.Pop(tr);
    }
    int Chart(Ink i,Meter meter){
        int n=Math.Min(16,meter.Recent.Count),first=meter.Recent.Count-n;
        if(n==0)return -1;
        const float x=159,y=38,width=128,height=33;
        int cursor=n-1;
        if(Hot==Graph&&n>1)cursor=(int)Math.Round(Motion.Clamp((PointerX-x)/width)*(n-1));
        double peak=1;
        for(int j=0;j<n;j++)peak=Math.Max(peak,meter.Recent[first+j].Speed);
        PointF[] pts=new PointF[n];
        for(int j=0;j<n;j++){
            pts[j]=new PointF(x+width*(n==1?1:j/(float)(n-1)),y+height*(1-Math.Max(0,(float)(meter.Recent[first+j].Speed/peak))));
        }
        i.Line(x,y+height,x+width,y+height,"DDECF2",1.25f);
        if(n>1){
            using(var g=new GraphicsPath()){
                g.AddLines(pts);g.AddLine(pts[n-1].X,pts[n-1].Y,x+width,y+height+1);
                g.AddLine(x+width,y+height+1,x,y+height+1);g.CloseFigure();
                i.G.FillPath(i.Gradient("7240DDE7","063DE0ED",y-1,y+height+2),g);
            }
            i.G.DrawLines(i.P("059FC1",2),pts);
        }
        var p=pts[cursor];
        if(Hot==Graph)i.Line(p.X,y-3,p.X,y+height,"736884A6",1.55f);
        i.Ellipse(p.X,p.Y,4.1f,4.1f,Hot==Graph?"F6708A":"007FA4","FFFFFF",1.6f);
        return first+cursor;
    }
    void DrawUsage(Ink i,Meter meter,DateTime now){
        if(Hot==MeterToggle)i.Card(new RectangleF(10,1,W-20,29),7,i.B("E2F2FC"));
        i.Line(19,18,23,18,Blue,1.8f);i.Line(23,18,26,10,Blue,1.8f);
        i.Line(26,10,30,22,Blue,1.8f);i.Line(30,22,33,15,Blue,1.8f);i.Line(33,15,37,15,Blue,1.8f);
        i.Text("Alice 用量",43,15.8f,12.2f,Dark,true);
        float d=Expanded?-1:1;
        i.Line(W-29,16-1.9f*d,W-25,16+1.9f*d,Muted,1.6f);
        i.Line(W-25,16+1.9f*d,W-21,16-1.9f*d,Muted,1.6f);
        Reading last=meter.Latest;
        bool have=last!=null;
        if(!Expanded){
            i.Text(meter.Error.Length!=0?meter.Error:have?"最近一次  "+N(last.Speed)+" tok/s":"暂无记录",W-42,15.4f,11.75f,Muted,false,false,1);
            return;
        }
        bool inspect=Hot==Graph&&have;
        int index=Chart(i,meter);
        Reading active=inspect?meter.Recent[index]:last;
        string time=have?(inspect?"选中  ":"最近一次  ")+active.TimeLabel(now):"暂无记录";
        i.Text(meter.Error.Length>0?meter.Error:time,W-41,15.3f,11.4f,meter.Error.Length>0?"98541C":Muted,false,false,1);
        string value=have?N(active.Speed):"—";
        float sz=value.Length>=7?22.5f:(value.Length>5?25:31);
        float tw=i.Text(value,17,52,sz,Dark,true,true);
        i.Text("tok/s",22+tw,57,12.5f,Muted,true,true);
        if(!have){
            i.Text("等待 Alice 完成请求",W-18,54,11.6f,Muted,false,false,1);
        }
        double avg=meter.PerMinute(LocalMeter.Milliseconds(now));
        i.Text(inspect?"本次 "+N(active.Output)+" tokens":"近 60 秒  "+N(avg)+" tok/s",18,84.8f,11.2f,Muted);
        i.Text(inspect?"用时 "+Ms(active.Duration):have?"最近 "+Math.Min(16,meter.Recent.Count)+" 次输出":"请求完成后更新",
               W-18,84.8f,11.2f,Muted,false,false,1);
        i.Line(18,100,W-18,100,"DEEBF4",1);
        var columns=new string[]{"首字耗时","今日输出","今日请求"};
        var numbers=new string[]{have?Ms(active.First):"—",N(meter.ForDay(meter.Output,now)),N(meter.ForDay(meter.Requests,now))};
        for(int k=0;k<3;k++){
            float center=60+94*k;
            if(k>0)i.Line(center-47,111,center-47,135,"DFEBF4",1.1f);
            i.Text(columns[k],center,115,11,Muted,false,false,.5f);
            i.Text(numbers[k],center,132,13.65f,Dark,true,true,.5f);
        }
    }
}
