using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

// Consume only Alice's local usage ledger, not IPC credentials or chat logs.
// Alice reports completed requests, so never label a historic rate as a live one.
internal sealed class Reading {
    public long Stamp;
    public double Speed = -1;
    public long First = -1, Duration = -1, Output = -1;
    public string TimeLabel(DateTime now){
        if(Stamp<=0)return "时间未知";
        DateTime at=LocalMeter.LocalTime(Stamp);
        return at.ToString(at.Date==now.Date?"HH:mm:ss":"MM-dd HH:mm",CultureInfo.InvariantCulture);
    }
}
internal sealed class Meter {
    public readonly List<Reading> Recent=new List<Reading>();
    public Reading Latest { get {return Recent.Count>0?Recent[Recent.Count-1]:null;} }
    public long Input=-1,Output=-1,Requests=-1;
    public string Date="";
    public string Error="";
    public long ForDay(long n,DateTime today){
        if(n<0||Date.Length==0)return -1;
        return Date==today.ToString("yyyy-MM-dd",CultureInfo.InvariantCulture)?n:0;
    }
    public double PerMinute(long epochMs){
        if(Recent.Count==0||Latest.Stamp<=0||Latest.Stamp>epochMs+5000)return -1;
        double n=0;
        for(int k=Recent.Count-1;k>=0;k--){
            var r=Recent[k];if(r.Stamp<=epochMs-60000)break;
            if(r.Output<0)return -1;
            n+=r.Output;
        }
        // A full history tail may not cover the whole minute.
        if(Recent.Count>=100&&Recent[0].Stamp>epochMs-60000)return -1;
        return n/60;
    }
}
internal sealed class LocalMeter {
    static readonly DateTime origin=new DateTime(1970,1,1,0,0,0,DateTimeKind.Utc);
    public static DateTime LocalTime(long ms){return origin.AddMilliseconds(ms).ToLocalTime();}
    public static long Milliseconds(DateTime at){return (long)(at.ToUniversalTime()-origin).TotalMilliseconds;}
    public static string DefaultPath {get{return Path.Combine(PetPaths.LocalDir,"com.thzh.alice","state","alice-stats.json");}}
    public readonly string FileName;
    public Meter Current=new Meter();
    long length=-1;
    DateTime stamp=DateTime.MinValue;
    double checkedAt=-100,lastSuccess=-100;
    public LocalMeter(string path){FileName=path;}
    static long Number(IDictionary<string,object> d,string key,long missing=-1){
        double value=Rate(d,key);
        return value>=0?(long)value:missing;
    }
    static double Rate(IDictionary<string,object> d,string key){
        object item;
        double n;
        if(d!=null&&d.TryGetValue(key,out item)&&item!=null&&double.TryParse(Convert.ToString(item,CultureInfo.InvariantCulture),NumberStyles.Float,CultureInfo.InvariantCulture,out n)&&n>=0&&n<=1000000000000000)return n;
        return -1;
    }
    static IDictionary<string,object> Group(IDictionary<string,object> d,string key){
        object item;
        return d!=null&&d.TryGetValue(key,out item)?item as IDictionary<string,object>:null;
    }
    static Reading Make(IDictionary<string,object> d){
        if(d==null)return null;
        long at=Number(d,"at",0);
        if(at<0||at>253402214400000L)at=0;
        double rate=Rate(d,"streamTps");
        if(rate<=0)rate=Rate(d,"tps");
        if(rate>9999999)rate=-1;
        var r=new Reading{Stamp=at,Speed=rate,First=Number(d,"ttftMs"),Duration=Number(d,"elapsedMs"),Output=Number(d,"output")};
        return r.Speed<0&&r.Output<0?null:r;
    }
    internal static Meter Parse(string body){
        var m=new Meter();
        var reader=new JavaScriptSerializer{RecursionLimit=40,MaxJsonLength=3*1024*1024};
        var d=reader.DeserializeObject(body) as IDictionary<string,object>;
        if(d==null)throw new InvalidDataException();
        object value;
        if(d.TryGetValue("date",out value)&&value is string){
            DateTime day;
            if(DateTime.TryParseExact((string)value,"yyyy-MM-dd",CultureInfo.InvariantCulture,DateTimeStyles.None,out day))m.Date=(string)value;
        }
        var today=Group(d,"today");
        m.Requests=Number(today,"requests");m.Input=Number(today,"input");m.Output=Number(today,"output");
        if(d.TryGetValue("history",out value)&&value is object[]){
            foreach(var row in (object[])value){
                var r=Make(row as IDictionary<string,object>);
                if(r!=null&&r.Stamp>0)m.Recent.Add(r);
            }
            m.Recent.Sort((a,b)=>a.Stamp.CompareTo(b.Stamp));
        }
        var last=Make(Group(d,"last"));
        if(last!=null){
            if(m.Latest==null||last.Stamp>m.Latest.Stamp)m.Recent.Add(last);
            else if(last.Stamp==m.Latest.Stamp&&last.Speed>=0)m.Recent[m.Recent.Count-1]=last;
        }
        return m;
    }
    public bool Refresh(double t,bool force=false){
        if(!force&&t-checkedAt<1)return false;
        checkedAt=t;
        try{
            var info=new FileInfo(FileName);
            if(!info.Exists){Current=new Meter{Error="暂未找到 Alice 统计"};length=-1;return true;}
            if(info.Length<=0||info.Length>3*1024*1024)throw new InvalidDataException();
            if(length==info.Length&&stamp==info.LastWriteTimeUtc&&Current.Error.Length==0){lastSuccess=t;return true;}
            string text;
            using(var stream=new FileStream(FileName,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete)){
                if(stream.Length>3*1024*1024)throw new InvalidDataException();
                using(var reader=new StreamReader(stream,Encoding.UTF8,true)){
                    text=reader.ReadToEnd();
                }
            }
            Current=Parse(text);
            length=info.Length; stamp=info.LastWriteTimeUtc;lastSuccess=t;
        }catch(Exception){
            if(t-lastSuccess>5)Current=new Meter{Error="暂时无法读取统计"};
            else Current.Error="正在更新统计";
            length=-1;
        }
        return true;
    }
}
