using System;
using System.IO;
using System.Drawing;
using System.Globalization;
using System.Reflection;

[assembly:AssemblyTitle("小爱丽丝 · 像素桌宠")]
[assembly:AssemblyDescription("军师爱丽丝 · THZH Alice 功能栏")]
[assembly:AssemblyProduct("小爱丽丝")]
[assembly:AssemblyVersion("1.3.0.0")]
[assembly:AssemblyFileVersion("1.3.0.0")]

internal static class PetPaths {
    internal static readonly string Root=AppDomain.CurrentDomain.BaseDirectory;
    internal static readonly string LocalDir=FindLocal();
    internal static readonly string Module=ResolveModule();
    static string ResolveModule(){
        string beside=Path.GetFullPath(Path.Combine(Root,@"..\cordis\she-love-me"));
        if(File.Exists(Path.Combine(beside,"runtime.json"))) return beside;
        return Path.Combine(LocalDir,@"THZH Alice\plugins\she-love-me");
    }
    static string ReadPath(string key,string fallback){
        try{
            var parser=new System.Web.Script.Serialization.JavaScriptSerializer();
            var config=parser.Deserialize<System.Collections.Generic.Dictionary<string,object>>(
                File.ReadAllText(Path.Combine(Module,"runtime.json")));
            if(config.ContainsKey(key)) {
                var value=config[key] as string;
                if(!String.IsNullOrEmpty(value)&&Path.IsPathRooted(value))return value;
            }
        }catch(Exception){}
        return fallback;
    }
    internal static readonly string Work=ReadPath("work",Path.GetFullPath(Path.Combine(Root,@"..\work\cordis")));
    internal static readonly string Python=ReadPath("python","");
    internal static readonly string MainPy=Path.Combine(Module,"main.py");
    internal static readonly string Settings=Path.Combine(Work,"pet-ui-v2.txt");
    static string FindLocal(){
        string dir=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        if(Directory.Exists(Path.Combine(dir,"THZH Alice")))return dir;
        string standard=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),@"AppData\Local");
        return Directory.Exists(Path.Combine(standard,"THZH Alice"))?standard:dir;
    }
    public static Bitmap Asset(string name){
        using(Stream stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("Companion."+name)){
            if(stream==null)throw new FileNotFoundException(name);
            using(var image=new Bitmap(stream)){return new Bitmap(image);}
        }
    }
}
internal sealed class Options {
    internal bool Dock=true,Calm;
    internal int Width=120;
    internal Point Offset;
    public void Load(string path,Board board){
        try{
            var info=new FileInfo(path);
            if(!info.Exists||info.Length>800)return;
            foreach(string l in File.ReadAllLines(path)){
                var s=l.Split('=');
                if(s.Length!=2)continue;
                int v;if(!int.TryParse(s[1],NumberStyles.Integer,CultureInfo.InvariantCulture,out v))continue;
                switch(s[0]){
                case "size": if(v==96||v==120||v==150)Width=v;break;
                case "dock": Dock=v!=0;break;
                case "x": Offset.X=Math.Max(-8000,Math.Min(8000,v));break;
                case "y": Offset.Y=Math.Max(-8000,Math.Min(8000,v));break;
                case "calm": Calm=v!=0;break;
                case "details": board.Expanded=v!=0;break;
                case "pinned": board.Pinned=v!=0;break;
                }
            }
        }catch(IOException){}catch(UnauthorizedAccessException){}
    }
    public void Save(string path,Board board){
        try{
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            File.WriteAllLines(path,new string[]{"size="+Width,"dock="+(Dock?1:0),"x="+Offset.X,"y="+Offset.Y,
                     "calm="+(Calm?1:0),"details="+(board.Expanded?1:0),"pinned="+(board.Pinned?1:0)});
        }catch(IOException){}catch(UnauthorizedAccessException){}
    }
}
internal static class Motion {
    public static float Clamp(float value){return Math.Max(0,Math.Min(1,value));}
    public static float Ease(float v){float u=Clamp(v);return 1-(1-u)*(1-u)*(1-u);}
    public static int I(double n){return (int)Math.Round(n);}
    public static int Limit(int n,int a,int b){return Math.Max(a,Math.Min(n,b));}
    public static bool Near(Rectangle r,Point p,int margin=5){r.Inflate(margin,margin);return r.Contains(p);}
    public static Point OnScreen(Point p,Size s,Rectangle area){
        return new Point(Limit(p.X,area.Left,area.Right-s.Width),Limit(p.Y,area.Top,area.Bottom-s.Height));
    }
}
