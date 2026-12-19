"""One local UI task per panel. Only timings and counters leave this module."""
from __future__ import annotations
from contextvars import ContextVar
import json, math, os, re, secrets, statistics, threading, time
from pathlib import Path
from wechat_local import page_count

_current=ContextVar('alice_analysis_progress',default=None)
def mark(stage,**metrics):
    run=_current.get()
    if run is not None:run.mark(stage,**metrics)

PHASES={
    'connect':('read','正在核对微信联系人'),
    'pages':('read','正在读取微信记录'),
    'merge':('read','正在核对身份与重复记录'),
    'prepare':('stats','正在核对日期与消息范围'),
    'statistics':('stats','正在统计互动与回复节奏'),
    'sample':('stats','正在抽取对话片段'),
    'base':('stats','正在保存本机统计'),
    'packet':('ai','正在整理分析样本'),
    'model':('ai','正在等待分析结果'),
    'review':('report','正在核对 AI 引用与评分'),
    'check':('report','正在校验统计与引用'),
    'publish':('report','正在生成离线报告'),
}
LABELS={'read':'读取微信','stats':'本机统计','ai':'AI 评分','report':'生成报告'}
METHODS={'local':'仅本机统计','codex':'Codex','agy':'Gemini','current':'当前 Agent'}
# Starting budgets in seconds. AI baselines were measured with synthetic dialogs.
MODEL_SECONDS={'local':0,'codex':64,'agy':200,'current':120}
def bounded(v,low,high):
    return min(high,max(low,v))

def write_json(path,obj):
    # Timing hints are optional. A locked directory must not block analysis.
    temp=path.with_name('.'+secrets.token_hex(12)+'.tmp')
    try:
        path.parent.mkdir(exist_ok=True,parents=True)
        temp.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':')),'utf-8')
        os.replace(temp,path)
    except OSError:
        try:temp.unlink(missing_ok=True)
        except OSError:pass

class Timeline:
    def __init__(self,work,ticket,sync,method,attach=False,clock=time.monotonic,*,score=False):
        self.work=Path(work)
        self.ticket=ticket
        self.method=method
        self.with_ai=method!='local'
        self.sync=sync
        self.attach=attach
        self.score=score
        self.clock=clock
        self.guard=threading.RLock()
        self.state='active'
        self.result=None
        self.fallback=None
        self.error=''
        self.start=self.since=self.clock()
        self.last_batch=self.start
        self.rows=self.read=self.expected=self.samples=self.batches=0
        self.peak=0
        self.retry=False
        self.learned={}
        self.observed={}
        self.phase=''
        self.plan=(['connect','pages','merge'] if sync else [])+(['prepare','statistics','sample','base'] if not (attach or score) else [])+(['packet','model','review'] if self.with_ai else [])+['check','publish']
        if not self.with_ai and not attach:self.plan.remove('base')
        self.phases=list(dict.fromkeys(PHASES[k][0] for k in self.plan))
        self.timings=self.work/'analysis-timing-v1.json'
        try:
            if self.timings.stat().st_size<=24000:
                raw=json.loads(self.timings.read_text('utf8'))
                self.learned={k:[float(n) for n in row[-7:] if type(n) in (float,int) and .025<=n<=15]
                    for k,row in raw.items() if isinstance(row,list) and k in set(PHASES)|set(METHODS)}
        except (OSError,ValueError,AttributeError,TypeError):pass
        self.mark(self.plan[0])

    def unit(self,stage):
        # Separate page counts from full archive size: an incremental read can be
        # a single page even when the statistics cover years of messages.
        n=(self.rows or self.expected or self.read or 5000)/10000
        pages=page_count(self.expected) if self.expected else max(2,self.batches+1)
        return {'connect':2.0,'pages':pages*3.75,'merge':.28+(.80*(self.read or 5000)/10000),
            'prepare':.18+.26*n,'statistics':.23+.26*n,'sample':.22+.21*n,'base':.18+.14*n,
            'packet':.35+.39*n,'model':MODEL_SECONDS[self.method]*(1+min(.55,max(0,self.samples-80)/820)),
            'review':.25,'check':(.58+.87*n if self.with_ai or self.attach else .08+.14*n),
            'publish':.14+.02*n}[stage]

    def key(self,k):return self.method if k=='model' else k
    def estimate(self,k):
        unit=self.unit(k)
        previous=self.learned.get(self.key(k),[])
        factor=statistics.median(previous) if previous else 1.0
        if k=='pages' and self.batches:
            rate=(self.last_batch-self.since)/self.batches if self.phase=='pages' else 0
            if rate>0:factor=bounded(.30*factor+.70*rate/3.75,.18,4)
        return max(.12,unit*factor)
    def record(self,t):
        k=self.phase
        elapsed=t-self.since
        if not k or elapsed<.025 or k=='model' and (self.retry or elapsed<3):return
        unit=max(.05,self.unit(k))
        if k=='pages':unit=3.75*max(1,self.batches)
        self.observed[self.key(k)]=round(bounded(elapsed/unit,.10,9),4)
    def commit(self):
        if not self.observed:return
        for key,value in self.observed.items():
            self.learned[key]=(self.learned.get(key,[])+[value])[-7:]
        write_json(self.timings,self.learned)

    def mark(self,stage,**m):
        with self.guard:
            if stage=='local-check':stage='base' if self.with_ai else 'check'
            if stage=='local-publish':stage='base' if self.with_ai else 'publish'
            if stage not in self.plan:return
            t=self.clock()
            if stage!=self.phase or m.get('restart'):
                self.record(t)
                self.phase=stage
                self.since=t
                if stage=='pages':self.last_batch=t
            if stage=='pages' and m.get('batches',0)>self.batches:self.last_batch=t
            for k in ('read','rows','samples','expected','batches'):
                if k in m:setattr(self,k,max(0,int(m[k] or 0)))
            if m.get('retry'):self.retry=True

    def terminal(self,ok,reply=None,error=''):
        with self.guard:
            if self.state in ('done','failed'):return
            if ok:
                self.record(self.clock());self.commit()
                self.result=reply;self.state='done';self.peak=100
            else:
                self.error=error or '本次分析没有完成。'
                self.state='failed'

    def status(self):
        with self.guard:
            stage=self.phase; section,title=PHASES[stage]
            if stage=='model':
                title=('正在重试 · ' if self.retry else '')+METHODS[self.method]+' 正在分析对话'
            now=self.clock()
            passed=max(0,now-self.since)
            index=self.plan.index(stage)
            times=[self.estimate(s) for s in self.plan]
            cost=times[index]
            # Never present elapsed time as a count of tokens or pretend an
            # operation finished. Confirmed checkpoints drive the lower bound.
            ratio=min(.89,1-math.exp(-1.5*passed/max(.08,cost)))
            if stage=='pages' and self.expected:
                # A previous full import is a reference, not an exact total.
                ratio=min(.96,self.read/self.expected)
            predicted=100*(sum(times[:index])+cost*ratio)/sum(times)
            self.peak=max(self.peak,min(98,int(predicted)))
            remaining=max(0,cost-passed)+sum(times[index+1:])
            # A long wait must not look like a frozen two-second countdown.
            # An opaque model may exceed the median. Only extend its ETA when
            # a slower, measured sample exists, otherwise signal the overrun.
            slow=passed>=max(cost,1.5)
            if stage=='model' and slow:
                tail=[n*self.unit(stage) for n in self.learned.get(self.method,[]) if n*self.unit(stage)>passed]
                if tail:
                    remaining=statistics.median(tail)-passed+sum(times[index+1:])
                    slow=False
            if stage=='pages':
                since_page=max(0,now-self.last_batch)
                planned=page_count(self.expected)
                per=(self.last_batch-self.since)/self.batches if self.batches else cost/(planned or 2)
                per=max(.1,per)
                slow=since_page>max(8,per*2.5)
                if self.batches:
                    left=max(1,planned-self.batches)
                    remaining=sum(times[index+1:])+max(.5,per*left-since_page)
            done=self.state=='done'
            if done:
                section='report';title='报告已完成'
            if self.state=='failed':title='本次分析未完成'
            summary={'state':self.state,'percent':self.peak,
                'seconds':0 if self.state in ('done','failed') else max(2,int(math.ceil(remaining))),
                'slow':bool(slow and self.state in ('active','waiting')),'phase':stage,'title':title,
                'step':self.phases.index(section),'steps':[LABELS[v] for v in self.phases],
                'rows':self.rows,'read':self.read,'samples':self.samples,'batches':self.batches,
                'expected':self.expected,'method':self.method,'retry':self.retry,
                'trained':bool(self.learned.get(self.key(stage))),'sync':self.sync}
            if done:summary['report']=self.result
            if self.state=='waiting' or self.state=='failed':summary['report']=self.fallback
            if self.error:summary['error']=self.error
            return summary

# Keep the original CLI and Cordis request routes intact. The browser alone
# uses the guarded job interface, so page reloads can follow a long request.
class Jobs:
    def __init__(self,work):
        self.work=Path(work)
        self.lock=threading.RLock()
        self.current=None
        self.worker=None
        self.next_emit=0
        self.hint=self.work/'pet-tasks'/(secrets.token_hex(10)+'.json')
        self.finished=None
    def submit(self,srv,args,run):
        method=args.get('method','local')
        ticket=args.get('ticket','')
        mode=args.get('mode','archive')
        if not isinstance(ticket,str) or not re.fullmatch('[a-f0-9]{32}',ticket):raise ValueError('任务编号无效。')
        if mode not in ('archive','wechat','attach','score') or not isinstance(method,str) or method not in METHODS:raise ValueError('分析方式无效。')
        if mode=='score' and method not in ('codex','agy'):raise ValueError('请确认重试使用的 Agent。')
        if method!='local' and (mode=='attach' or args.get('approved') is not True):raise ValueError('请先确认把统计和样本交给所选 Agent。')
        if method=='current' and not os.environ.get('SLM_JOB'):raise ValueError('请从对话发起当前 Agent 任务。')
        with self.lock:
            if self.current and self.current.ticket==ticket:return self.current.status()
            if self.current and self.current.state in ('active','waiting'):raise ValueError('已有分析在进行，请等它完成。')
            if not srv.gate.acquire(False):raise ValueError('工作台正在处理其他任务，请稍后重试。')
            try:
                job=Timeline(self.work,ticket,mode=='wechat',method,mode=='attach',score=mode=='score')
                # Seed the first ETA from the local summary without opening a
                # message file. Counts are replaced by scoped totals in analyze().
                spec=args.get('spec')
                if isinstance(spec,dict) and spec.get('id'):
                    import analysis
                    summary=analysis.read(analysis.folder(spec['id'])/'summary.json')
                    job.rows=int(summary['total'])
                    if job.sync and spec.get('full'):job.expected=job.rows
                self.current=job;self.next_emit=0;self.finished=None
                self.worker=threading.Thread(name='analysis-task',target=self.execute,args=(srv,job,args,run),daemon=False)
                self.worker.start()
            except (OSError,ValueError,KeyError,TypeError):
                self.current=None;srv.gate.release();raise ValueError('档案已更改，请重新选择联系人。') from None
            except Exception:
                self.current=None;srv.gate.release();raise
            return job.status()
    def execute(self,srv,job,args,run):
        def send(op,**kw):
            r=run(dict(op=op,**kw))
            if not r.get('ok'):raise ValueError(r.get('error','操作未完成。'))
            return r
        def result(r):
            return {k:r[k] for k in ('id','rid','total','start','end')}
        token=_current.set(job)
        error='';output=None;waiting=False
        try:
            spec=args.get('spec') or {}
            if not isinstance(spec,dict):raise ValueError('分析范围格式无效。')
            if job.sync:
                r=send('wx-sync',**{k:spec[k] for k in ('id','keyword','key','full') if k in spec})
                spec=dict(id=r['item']['id'],digest=r['item']['digest'])
            if job.score:
                # The server verifies the persisted scope. Never invoke WeChat
                # or create a second statistics report when retrying AI.
                import analysis
                base=analysis.saved_statistics(spec)
                job.mark('packet',rows=base['total'])
            elif job.attach:
                base=send('attach',**{k:spec[k] for k in ('id','rid','analysis') if k in spec})
            else:
                base=send('analyze',**{k:spec[k] for k in ('id','digest','since','until') if k in spec})
            job.fallback=result(base)
            if os.environ.get('SLM_JOB') and job.method!='current' and args.get('fromSkill') is True:
                send('agent-cancel')
            if job.with_ai:
                answer=send('agent-start',id=base['id'],rid=base['rid'],agent=job.method,approved=True,singleAttempt=job.score)
                waiting=bool(answer.get('waiting'))
                if not waiting:output=result(answer)
            else:output=result(base)
        except ValueError as e:error=str(e)[:260]
        except Exception:error='分析遇到问题，请重试。已完成的报告仍会保留。'
        finally:
            _current.reset(token)
            with job.guard:
                srv.touched=time.monotonic()
                srv.gate.release()
                if waiting:job.state='waiting'
                else:job.terminal(output is not None,output,error)
    def check_current(self,job,run):
        if job.state!='waiting':return
        with job.guard:
            if job.state!='waiting':return
            reply=run({'op':'agent-status'})
            if not reply.get('ok'):job.terminal(False,error=reply.get('error'))
            elif reply.get('ready'):
                job.mark('publish')
                job.terminal(True,{k:reply[k] for k in ('id','rid','total','start','end')})
            elif reply.get('stage')=='review':job.mark('review')
            elif job.clock()-job.start>7200:job.terminal(False,error='当前对话已超过两小时，请重新发起。统计报告已保留。')
    def status(self,ticket,run):
        with self.lock:
            item=self.current
            if not item or item.ticket!=ticket:raise ValueError('未找到任务，请从历史报告查看已完成的分析。')
            self.check_current(item,run)
            return item.status()
    def pulse(self,run):
        # The optional desktop view receives only a phase code and timings.
        # No task capability, archive ID, contact, text or model reply is written.
        now=time.monotonic()
        if not self.current or now<self.next_emit:return
        self.next_emit=now+1
        with self.lock:
            job=self.current
            if job.state in ('done','failed'):
                if self.finished:
                    if now-self.finished>5 and self.finished>0:
                        self.clear();self.finished=-1
                    return
                self.finished=now
            self.check_current(job,run)
            state=job.status()
            write_json(self.hint,{'state':state['state'],'phase':state['phase'],'percent':state['percent'],
                           'seconds':state['seconds'],'slow':state['slow'],'updated':round(time.time()*1000)})
    def clear(self):
        try:self.hint.unlink(missing_ok=True)
        except OSError:pass
