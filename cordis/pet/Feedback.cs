using System;
using System.Drawing;
using System.Drawing.Drawing2D;

// UI chrome only. The portrait lives in its own window and is never painted
// into these frames. The click-through surface never receives mouse input.
internal sealed class Feedback : Glass {
    readonly bool preview;
    double pressedAt=-100,releasedAt=-100,previous=-100,enteredAt=-100;
    bool lastOver,lastDown;
    int clicks;
    public int Clicks{get{return clicks;}}
    internal Feedback(bool check):base(true){preview=check;Text="小爱丽丝 · 点击反馈";}
    internal void Down(double t){pressedAt=t;}
    internal void Up(double t){releasedAt=t;clicks=clicks>=1000?1:clicks+1;}
    public bool Busy(double t){return t-releasedAt<1.1||t-pressedAt<.35||t-enteredAt<.4;}
    public void PaintUi(double t,Rectangle anchor,bool over,bool down,bool dragging,bool calm,bool hasPanel){
        if(calm){if(Visible)Hide();return;}
        if(over&&!lastOver)enteredAt=t;
        if((t-previous<(Busy(t)||dragging?.025:.074))&&lastDown==down&&lastOver==over&&Visible)return;
        previous=t;lastOver=over;lastDown=down;
        float scale=anchor.Width/120f;
        Size size=new Size(Motion.I(216*scale),Motion.I(164*scale));
        Point at=new Point(anchor.Left-Motion.I(48*scale),anchor.Bottom-size.Height+Motion.I(8*scale));
        var g=StartFrame(size);
        g.ScaleTransform(scale,scale);
        Draw(PaintKit,t,releasedAt,enteredAt,clicks,over,down,dragging,hasPanel);
        ShowFrame(at,255,!preview);
    }
    static float S(double n){return (float)Math.Sin(n);}
    static float C(double n){return (float)Math.Cos(n);}
    static void Star(Ink i,float x,float y,float s,string color) {
        if(s<=.21f)return;
        Board.PixelStar(i,Motion.I(x),Motion.I(y),s*1.31f,"DAFFFFFF");
        Board.PixelStar(i,Motion.I(x),Motion.I(y),s,color);
    }
    static void Dots(Ink i,float x,float y,float size,double t,bool dragging){
        var state=i.At(x,y,0,size,size);
        const string label="M-12 -7 L11 -7 L11 -5 L14 -5 L14 5 L11 5 L11 7 L-5 7 L-8 10 L-8 7 L-12 7 L-12 5 L-14 5 L-14 -5 L-12 -5Z";
        i.Fill(label,"F3FCFF","254376",1.7f);
        if(dragging){
            i.Line(-6,-3,6,-3,"41689B",1.65f);
            i.Line(-6,0,3,0,"41689B",1.65f);
            i.Line(-6,3,6,3,"41689B",1.65f);
        }else{
            for(int k=0;k<3;k++){
                float phase=Math.Max(0,S((t-k*.11)*8));
                i.G.FillRectangle(i.B(phase>.57?"00BFE9":"31568A"),-7.4f+k*6,-.7f-2.8f*phase,3.2f,3.2f);
            }
        }
        i.Pop(state);
    }
    internal static void Draw(Ink i,double t,double released,double entered,int clicks,bool over,bool down,bool dragging,bool hasPanel){
        double age=t-released;
        float pulse=.5f+.5f*S(t*3.25);
        float rise=4*S(t*2.06);
        Star(i,59+2*C(t*2.2),99+rise,.78f+.91f*pulse,"FFB927");
        Star(i,50+1.5f*S(t*2),108+rise,.45f+.62f*(1-pulse),"FEB632");
        if(down&&!dragging){
            for(int k=0;k<4;k++){
                float x=k%2==0?44:171,y=k<2?89:152,h=k%2==0?1:-1,v=k<2?1:-1;
                i.Line(x,y,x+h*7,y,"0E9ED5",2.5f);i.Line(x,y,x,y+v*7,"0E9ED5",2.5f);
            }
        }
        if(dragging||over&&!hasPanel){
            Dots(i,167,96+2*C(5*t),.8f+.2f*Motion.Ease((float)((t-entered)/.14)),t,dragging);
        }else{
            float p=.75f+.45f*pulse;
            Board.PixelHeart(i,164+2*C(t*1.9),109+3*S(t*2.9),p*1.38f,"DCFFFFFF");
            Board.PixelHeart(i,164+2*C(t*1.9),109+3*S(t*2.9),p,"FF6285");
        }
        if(age>=0&&age<1.15){
            for(int k=0;k<12;k++){
                float u=(float)((age-.039*(k%4))/(.72+.093*(k%3)));
                if(u<=0||u>=1)continue;
                float s=k%2==0?1:-1;
                float push=(1-(1-u)*(1-u));
                float x=108+s*(27+8.1f*(k%4)+(40+3.3f*(k%3))*push+3.3f*S(4.4*u+k+clicks));
                float y=92+(k%3)*17-(190+7*(k%4))*u+112*u*u;
                if(k==3||k==8){x=108+s*(14+3*C(5*u));y=91-91*u+4*u*u;}
                float w=(1-Motion.Clamp((u-.56f)/.44f))*Motion.Ease(u*5)*(1.28f+(k%3)*.27f);
                if(w<.19f)continue;
                if((k+clicks)%3==0||k==3||k==8){
                    Board.PixelHeart(i,x,y,w*1.26f,"F9FFFFFF");
                    Board.PixelHeart(i,x,y,w,k%2==0?"FF627F":"FF8EA1");
                }else Star(i,x,y,w,k%3==0?"8A87FE":k%2==0?"06CCEF":"FFBD30");
            }
        }
    }
}
