using System;
using System.Drawing;
using System.IO;
using System.Text;
using System.Collections.Generic;

internal sealed partial class ArisPet {
    internal static void Check(bool result,string name){
        if(!result)throw new InvalidOperationException(name);
    }
    internal void Exercise(List<string> record,string folder){
        if(!preview)throw new InvalidOperationException("checks must use offscreen windows");
        active.Area=active.Bounds=new Rectangle(-13800,-12800,1920,1080);
        active.Edit=new Rectangle(-13450,-11920,780,145);active.Scale=1;active.Agent="codex";
        Size size=new Size(120,80);
        var at=Docking.Place(active.Bounds,active.Area,active.Edit,size,Point.Empty,1);
        PositionAt(at,size);
        Check(LastArea.Bottom+4==active.Edit.Value.Top,"docking above input");
        var pt=new Point(at.X+52,at.Y+47);
        PressAt(pt);ReleaseAt(pt);
        Check(panel.Open&&feedback.Clicks==1,"single click opens exactly one toolbar");
        double t=Now+.3;
        panel.TickUi(t,LastArea,active.Area,1,false,pt,false);
        Check(!LastArea.IntersectsWith(panel.LastArea),"non-overlap");
        Check(panel.LastArea.Bottom<active.Edit.Value.Top+12,"keeps controls above composer");
        Check(board.Items.Count==1&&board.Items[0].Label=="军师爱丽丝","only registered feature");
        feedback.PaintUi(t,LastArea,true,false,false,false,true);
        Check(panel.Live&&feedback.Live&&Live,"native alpha layers");
        record.Add("PASS click, 3 native layers, protected input and single entry");
        PressAt(pt);ReleaseAt(pt);
        Check(!panel.Open,"second click closes");
        var to=new Point(pt.X-73,pt.Y-52);
        PressAt(pt);MoveAt(to);ReleaseAt(to);
        Check(options.Offset==new Point(-73,-52)&&!panel.Open,"drag suppression");
        PressAt(to);ReleaseAt(to);
        panel.TickUi(t+.7,LastArea,active.Area,1,false,to,false);
        Check(panel.Open&&feedback.Clicks==3,"new click after drag");
        var pin=new PointF(Board.W-56,22);
        panel.Exercise(pin,true);panel.Exercise(pin,false);
        Check(board.Pinned,"pin button");
        var fold=new PointF(76,board.StatsTop+12);
        panel.Exercise(fold,true);panel.Exercise(fold,false);
        panel.TickUi(t+12,LastArea,active.Area,1,false,new Point(12,12),false);
        Check(!board.Expanded&&panel.Open&&panel.LastArea.Height==board.H+20,"compact pinned layout");
        panel.Exercise(fold,true);panel.Exercise(fold,false);
        Check(board.Expanded,"expand");
        var item=new PointF(90,Board.Header+15);
        panel.Exercise(item,true);panel.Exercise(new PointF(100,1),false);
        Check(panel.Open,"release outside button cancels");
        panel.Exercise(item,true);panel.Exercise(item,false);
        Check(!panel.Open,"feature invoked");
        panel.Begin(t+12,0,true);
        panel.TickUi(t+12.2,LastArea,active.Area,1,false,pt,false);
        panel.Exercise(new PointF(Board.W-24,20),true);panel.Exercise(new PointF(Board.W-24,20),false);
        Check(!panel.Open&&!board.Pinned,"unpin on explicit close");
        panel.Begin(t+13,0,true);
        panel.TickUi(t+23,LastArea,active.Area,1,true,new Point(20,30),false);
        Check(!panel.Open,"auto-dismiss on inactivity");
        record.Add("PASS drag, toggle, pin, expiry, compact view, explicit launch and cancel");
    }
    internal static class Diagnostics {
        public static int Verify(string report){
            var lines=new List<string>();
            try{
                if(!Path.IsPathRooted(report))return 10;
                string location=Path.GetDirectoryName(report);
                var calls=new List<string>();
                var live=new LocalMeter(LocalMeter.DefaultPath);live.Refresh(0,true);
                using(var pet=new ArisPet(true,s=>calls.Add(s),live)){
                    pet.Exercise(lines,location);
                    Check(calls.Count==1&&calls[0]=="codex","exactly one explicit launch");
                }
                Check(Docking.Agent("Weixin")==null&&Docking.Agent("ChatGPT")=="codex"&&Docking.Agent("Antigravity")=="agy","foreground routing");
                var sample=LocalMeter.Parse(@"{""date"":""2026-12-18"",""today"":{""requests"":3,""output"":720},""history"":[{""at"":100000,""tps"":20,""output"":60},{""at"":142000,""tps"":16,""streamTps"":37.5,""output"":600}],""last"":{""at"":142000,""tps"":16,""streamTps"":37.5,""output"":600}}");
                Check(sample.Recent.Count==2&&sample.Latest.Speed==37.5&&sample.Recent[0].Speed==20,"Alice speed priority and history");
                Check(sample.PerMinute(150000)==11&&sample.PerMinute(162000)==10&&sample.PerMinute(220000)==0,"rolling window");
                Check(sample.ForDay(sample.Requests,new DateTime(2026,12,18))==3&&sample.ForDay(sample.Requests,new DateTime(2026,12,19))==0,"day change");
                Check(LocalMeter.Parse("{}").Latest==null,"empty meter");
                lines.Add("PASS speed fallback, rolling window, daily rollover and empty meter");
                int layouts=0;
                foreach(float dpi in new float[]{1,1.25f,1.5f,2,2.5f}){
                    foreach(int w in new int[]{96,120,150}){
                        foreach(int edge in new int[]{-1920,0,2560}){
                            var area=new Rectangle(edge,0,1920,1080);
                            foreach(int ox in new int[]{0,620,1880}){
                                var brush=new Size(Motion.I(w*dpi),Motion.I(w*dpi*2/3));
                                var pt=Motion.OnScreen(new Point(edge+ox,790),brush,area);
                                var anchor=new Rectangle(pt,brush);
                                bool side,above;
                                var boardSize=new Size(Motion.I((Board.W+20)*dpi),Motion.I(279*dpi));
                                var p=Launcher.Locate(anchor,boardSize,area,dpi,out side,out above);
                                var bounds=new Rectangle(p,boardSize);
                                Check(area.Contains(anchor)&&area.Contains(bounds)&&!anchor.IntersectsWith(bounds),"multi-monitor size");
                                layouts++;
                            }
                        }
                    }
                }
                lines.Add("PASS "+layouts+" size, scaling and multi-monitor combinations");
                lines.Add("Alice usage file readable = "+(live.Current.Latest!=null));
                lines.Add("Plugin launch paths present = "+(File.Exists(PetPaths.MainPy)&&File.Exists(PetPaths.Python)));
                var top=Docking.GetForegroundWindow();
                var agent=Docking.Agent(Docking.AppName(top));
                if(agent!=null){
                    var rect=Docking.Bounds(top);
                    var composer=Docking.Composer(top,rect);
                    lines.Add("Agent = "+agent+", composer detected = "+composer.HasValue);
                }
                lines.Add("PASS native desktop checks. Launch callback simulated. No conversation opened.");
                File.WriteAllLines(report,lines,Encoding.UTF8);return 0;
            }catch(Exception e){
                lines.Add("FAIL "+e.GetType().Name+" "+e.Message);
                File.WriteAllLines(report,lines,Encoding.UTF8);return 5;
            }
        }
    }
}
