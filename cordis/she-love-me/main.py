"""Local-only command runner and short-lived UI for the Cordis plugin."""
import os, sys, json, secrets, threading, time, webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))
import analysis as engine
from progress import Jobs

def run(o,raw=None,local=False):
    try:
        if not isinstance(o,dict):raise ValueError('请求格式不正确。')
        return {'ok':True,**engine.dispatch(o,raw,local)}
    except (UnicodeError,json.JSONDecodeError):
        return {'ok':False,'error':'文件不是有效的 UTF-8 文本或 JSON。'}
    except ValueError as exc:
        return {'ok':False,'error':str(exc)[:240]}
    except (KeyError,TypeError,AttributeError,IndexError,OverflowError):
        return {'ok':False,'error':'字段不完整或格式不支持，请检查导出文件。'}
    except OSError:
        return {'ok':False,'error':'文件无法访问。请检查可用空间、文件是否存在和目录权限。'}
    except Exception as exc:
        return {'ok':False,'error':f'处理未完成（{type(exc).__name__}）。请核对本机运行环境和数据格式。'}

class LocalServer(ThreadingHTTPServer):
    daemon_threads=False
    request_queue_size=10
    allow_reuse_address=False
    def __init__(self,*args,**kwargs):
        self.jobs=Jobs(engine.WORK)
        super().__init__(*args,**kwargs)

class Ui(BaseHTTPRequestHandler):
    server_version='LocalPanel'
    sys_version=''
    def log_message(self,*args):pass
    def setup(self):
        super().setup()
        self.connection.settimeout(60)
    def response(self,body,mime='application/json; charset=utf-8',status=200):
        if isinstance(body,dict):
            body=json.dumps(body,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-src 'self' blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        items={'/':('panel.html','text/html; charset=utf-8'),'/panel.js':('panel.js','text/javascript; charset=utf-8'),'/panel.css':('panel.css','text/css; charset=utf-8')}
        for asset in ('aris-hero.png','aris-moods.png','aris-sunset.png','aris-pet.png','aris-pixel.png'):
            items['/'+asset]=(asset,'image/png')
        if self.headers.get('Host')!=self.server.host or self.path not in items:
            return self.response({},status=404)
        file,typ=items[self.path]
        content=(BASE/file).read_bytes()
        self.response(content,typ)
    def do_POST(self):
        if (self.headers.get('Host')!=self.server.host or self.headers.get('Origin')!=self.server.origin
            or self.path not in ['/api','/import'] or not secrets.compare_digest(self.headers.get('X-Panel','').encode(),self.server.nonce.encode())):
            return self.response({'ok':False,'error':'工作台已失效，请从 Alice 重新打开。'},status=403)
        try:
            n=int(self.headers.get('Content-Length','-1'))
            if n<0 or n>(engine.LIMIT if self.path=='/import' else 2*1024**2):
                return self.response({'ok':False,'error':'文件过大。聊天文件上限为 128 MiB，分析文件上限为 2 MiB。'},status=413)
            data=self.rfile.read(n)
            if self.path=='/import':
                params=json.loads(unquote(self.headers.get('X-Options','{}')))
                params['op']='import'
            else:
                params=json.loads(data)
                data=None
            if not isinstance(params,dict):raise TypeError
        except (TypeError,ValueError,UnicodeError):
            return self.response({'ok':False,'error':'无法读取请求内容。'},status=400)
        self.server.touched=time.monotonic()
        if params.get('op') in ('analysis-start','analysis-status'):
            try:
                if params['op']=='analysis-start':
                    overview=self.server.jobs.submit(self.server,params,run)
                else:
                    overview=self.server.jobs.status(params.get('ticket',''),run)
                return self.response({'ok':True,**overview})
            except ValueError as exc:
                return self.response({'ok':False,'error':str(exc)[:240]},status=409)
        if params.get('op')=='close':
            self.server.closing.set();return self.response({'ok':True})
        if not self.server.gate.acquire(False):
            return self.response({'ok':False,'error':'有任务正在进行，请稍等。'},status=409)
        try:
            reply=run(params,data)
            self.response(reply)
        finally:
            self.server.touched=time.monotonic()
            self.server.gate.release()

def panel(parented):
    with LocalServer(('127.0.0.1',0),Ui) as srv:
        srv.host='127.0.0.1:'+str(srv.server_port)
        srv.origin='http://'+srv.host
        srv.nonce=secrets.token_urlsafe(32)
        srv.closing=threading.Event()
        srv.gate=threading.Lock()
        srv.timeout=.35
        url=srv.origin+'/#'+srv.nonce
        def show():
            srv.touched=time.monotonic()
            test=os.environ.get('SLM_TEST')
            if test and Path(test).is_absolute():
                # Only test fixtures request a marker, never the private capability.
                Path(test,'panel-ready').write_text('ok',encoding='ascii')
            elif os.name=='nt':os.startfile(url)
            else:webbrowser.open(url)
        def stdin():
            try:
                for msg in sys.stdin:
                    if msg.strip()=='wechat':
                        os.environ['SLM_VIEW']='wechat'
                        show()
                    if msg.strip()=='open':show()
                    if msg.strip()=='close':break
            finally:srv.closing.set()
        show()
        if parented:threading.Thread(target=stdin,daemon=True).start()
        while not srv.closing.is_set() and time.monotonic()-srv.touched<1800:
            srv.handle_request()
            srv.jobs.pulse(run)
        srv.jobs.clear()
        if os.environ.get('SLM_JOB'):
            from agent_bridge import jobdir
            (jobdir(os.environ['SLM_JOB'])/'closed').touch()

if __name__=='__main__':
    mode=sys.argv[1] if len(sys.argv)>1 else 'standalone'
    if mode=='rpc':
        try:request=json.loads(sys.stdin.buffer.read().decode('utf-8-sig'))
        except Exception:request={}
        result=run(request,local=True)
        print(json.dumps(result,ensure_ascii=False,allow_nan=False))
        sys.exit(0 if result['ok'] else 1)
    elif mode in ('panel','standalone','wechat','pet'):
        if mode in ('wechat','pet'):
            os.environ['SLM_VIEW']='wechat'
        panel(mode=='panel')
    elif mode=='health':print(json.dumps({'ok':True,'runtime':sys.version.split()[0],'engine':'2.2'}))
    else:sys.exit(2)
