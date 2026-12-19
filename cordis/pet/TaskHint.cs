using System;
using System.Drawing;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

// Only counters live here. Never load a private transcript, report, job ID,
// CLI response or session token into a desktop layer.
internal sealed class TaskHint {
    public int Percent,Seconds;
    public long Updated;
    public bool Slow;
    public string Phase,State;
    bool InProgress { get { return State=="active"||State=="waiting"; } }
    static readonly Dictionary<string,string> captions=new Dictionary<string,string>{
        {"connect","核对联系人"},{"pages","读取微信"},{"merge","核对记录"},
        {"prepare","整理消息"},{"statistics","本机统计"},{"sample","抽取样本"},
        {"base","保存统计"},{"packet","准备样本"},{"model","AI 评分"},
        {"review","核对原话"},{"check","校验报告"},{"publish","生成报告"}
    };
    public string Label {
        get{
            if(State=="done")return "报告已完成";
            if(State=="failed")return "分析未完成";
            return captions[Phase];
        }
    }
    public string Remaining {
        get {
            if(State=="done"||State=="failed")return "请查看工作台";
            if(Slow)return "超出预估";
            if(Seconds<5)return "不到 5 秒";
            if(Seconds<60)return "约 "+Seconds+" 秒";
            var n=Seconds>=120?((Seconds+4)/5)*5:Seconds;
            return "约 "+(n/60)+" 分"+(n%60==0?"":" "+(n%60)+" 秒");
        }
    }
    public static TaskHint Read(string root,DateTime now) {
        var dir=new DirectoryInfo(Path.Combine(root,"pet-tasks"));
        TaskHint newest=null;
        try{
            if(!dir.Exists||(dir.Attributes&FileAttributes.ReparsePoint)!=0)return null;
            var reader=new JavaScriptSerializer{RecursionLimit=3,MaxJsonLength=1024};
            long current=LocalMeter.Milliseconds(now);
            foreach(var f in dir.EnumerateFiles("*.json")){
                try{
                    if(f.Length<2||f.Length>1024||(f.Attributes&FileAttributes.ReparsePoint)!=0||f.Name.Length!=25)continue;
                    double age=(now.ToUniversalTime()-f.LastWriteTimeUtc).TotalSeconds;
                    if(age< -2||age>8)continue;
                    Dictionary<string,object> m;
                    using(var file=new FileStream(f.FullName,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
                    using(var sr=new StreamReader(file,Encoding.UTF8)){
                        m=reader.DeserializeObject(sr.ReadToEnd()) as Dictionary<string,object>;
                    }
                    if(m==null||m.Count!=6)continue;
                    var hint=new TaskHint{State=(string)m["state"],Phase=(string)m["phase"],Percent=Convert.ToInt32(m["percent"]),
                        Seconds=Convert.ToInt32(m["seconds"]),Updated=Convert.ToInt64(m["updated"]),Slow=(bool)m["slow"]};
                    if(hint.State!="active"&&hint.State!="waiting"&&hint.State!="done"&&hint.State!="failed")continue;
                    if(!captions.ContainsKey(hint.Phase)||hint.Seconds<0||hint.Seconds>86400||hint.Percent<0||hint.Percent>100)continue;
                    if(hint.Updated>current+2000||hint.Updated<current-8000)continue;
                    if((hint.State=="done")!=(hint.Percent==100))continue;
                    if(newest==null || (hint.InProgress&&!newest.InProgress) ||
                       (hint.InProgress==newest.InProgress&&hint.Updated>newest.Updated))newest=hint;
                }catch(Exception){}
            }
        }catch(IOException){}catch(UnauthorizedAccessException){}
        return newest;
    }
    public void Draw(Ink ink,float y){
        var state=ink.At(16,y);
        bool fail=State=="failed";
        int w=Board.W-32;
        string accent=fail?"AA3A50":"037C97";
        ink.Text(Label,0,13,12.4f,Board.Dark,true);
        ink.Text(fail?"":Percent+"%",90,13,13.5f,accent,true,true);
        ink.Text(Remaining,w,13,12.1f,Board.Muted,false,false,1);
        ink.Card(new RectangleF(0,28,w,7),3.5f,ink.B("DCEBF1"));
        if(Percent>0)ink.Card(new RectangleF(0,28,Math.Max(4,w*.01f*Percent),7),3.5f,ink.B(fail?"CA6571":"09A9BC"));
        ink.Pop(state);
    }
}
