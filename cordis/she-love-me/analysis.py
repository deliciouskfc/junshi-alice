"""Cordis file adapter. All directories are server-owned and keyed by opaque IDs."""
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, date, timedelta
import hashlib, json, os, re, secrets, subprocess, sys, tempfile, shutil
from contextlib import contextmanager
from progress import mark

BASE = Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/'engine'))
from bundle_store import atomic_json, update_bundle
from message_normalizer import normalize_payload, analytical_text, digest
from query_chat_context import query_context
from analysis_evidence import validate_evidence
from convert_markdown import parse_markdown, LINE_PATTERNS
from convert_ciphertalk import convert_payload as cipher
from convert_weflow_cli import convert_payload as wecli
from convert_weflow import convert_payload as weflow
from stats_analyzer import detect_conversations

LIMIT=128*1024**2
# The offline example and tests use two explicit, isolated directories.
if not (BASE/'runtime.json').is_file() and os.environ.get('SLM_DATA') and os.environ.get('SLM_WORK'):
    CONFIG={'data':os.environ['SLM_DATA'],'work':os.environ['SLM_WORK'],'python':sys.executable,
            'model':'offline','alice_port':50100,'pet':'','codex':'','agy':'','node':'','weflow':''}
else:
    CONFIG=json.loads((BASE/'runtime.json').read_text('utf-8-sig'))
DATA=Path(os.environ.get('SLM_DATA',CONFIG['data'])).resolve()
WORK=Path(os.environ.get('SLM_WORK',CONFIG['work'])).resolve()
for p in (DATA,WORK):p.mkdir(parents=True,exist_ok=True)
for k in ['TEMP','TMP','TMPDIR']:os.environ[k]=str(WORK)
tempfile.tempdir=str(WORK)

def read(path):
    return json.loads(path.read_text('utf-8-sig'))

def folder(ident):
    if not re.fullmatch('[0-9a-f]{20}',str(ident)):raise ValueError('请先选择联系人。')
    p=(DATA/ident).resolve()
    if p.parent!=DATA:raise ValueError('档案目录无效。')
    return p

def reportdir(d,rid):
    if not re.fullmatch('[0-9a-f]{16}',str(rid)):raise ValueError('请先生成报告。')
    p=(d/'reports'/rid).resolve()
    if not p.is_relative_to(d):raise ValueError('报告目录无效。')
    return p

def label(s):
    return str(s or '').strip()[:80]

def qq_chat(rows,name,me,cid):
    roles=set()
    if not me:raise ValueError('QQ Chat Exporter 记录需要填写你的 QQ 号或本人 UID。')
    messages=[];owner='';peer=''
    typemap={'audio':'voice','sticker':'emoji','face':'emoji','mixed':'text'}
    for i,m in enumerate(rows,1):
        actor=m.get('sender') or {}
        typ=str(m.get('type','text')).lower()
        if typ in ('system','unknown') or m.get('recalled'):
            messages.append({'type':'system'})
            continue
        if not isinstance(actor,dict):raise ValueError('该文件缺少 QQ 发送者信息。')
        uid=label(actor.get('uid'));uin=label(actor.get('uin'))
        if not (uid or uin):raise ValueError('无法识别 QQ 发送者。')
        roles.add(uid or uin)
        mine=me in (uid,uin)
        if mine: owner=uid or uin
        else:peer=uid or uin
        part=m.get('content') or {}
        if not isinstance(part,dict):part={'text':str(part)}
        typ=typemap.get(typ,typ)
        content=label(part.get('description')) if typ not in ('text','link') else str(part.get('text',''))
        messages.append({'source_message_id':m.get('messageId') or m.get('msgId') or m.get('id'),
                         'local_id':i,'timestamp':m.get('timestamp') or m.get('msgTime') or m.get('sendTime'),
                         'sender':'me' if mine else 'them','type':typ,'content':content,
                         'transcript':(part.get('transcript') or part.get('text')) if typ=='voice' else None})
    if not owner or len(roles)>2:raise ValueError('请检查本人 QQ 号，并确认选择的是单聊导出。')
    return dict(source='qq',contact_display=name,contact_username=cid or peer or name,
                account_id=owner,messages=messages)

def load_chat(raw, options):
    text=raw.decode('utf-8-sig')
    name=label(options.get('name')); me=label(options.get('me'))
    cid=label(options.get('contactId'))
    fmt=options.get('format','auto')
    if fmt in ('md','txt') or (fmt=='auto' and not re.match(r'^\s*(?:\{|\[\s*[\]{])',text)):
        if not me:raise ValueError('请填写记录里代表你的发送者名称，例如「我」。')
        authors=set()
        for line in text.splitlines():
            for match in LINE_PATTERNS:
                m=match.match(line)
                if m:authors.add(m['sender'].strip());break
        if len(authors)>2:raise ValueError('检测到超过两位发送者，请使用一对一聊天。')
        if not authors:raise ValueError('未识别到时间和发送者。例：[2026-08-12 20:10] 我: 你好')
        if me not in authors:raise ValueError('找不到你填写的本人名称，请与记录中发送者的写法保持一致。')
        name=name or next(iter(authors-{me}),None)
        if not name:raise ValueError('请填写联系人的显示名。')
        return dict(source='markdown',contact_username=cid or name,contact_display=name,
                    account_id=me,messages=parse_markdown(text,me))
    data=json.loads(text)
    meta=data if isinstance(data,dict) else {}
    rows=meta.get('messages') if isinstance(data,dict) else data
    if not isinstance(rows,list) or not rows or not all(isinstance(m,dict) for m in rows):
        raise ValueError('请选择单聊消息数组，或含 messages 数组的 JSON 文件。')
    session=meta.get('session') or {}
    if not isinstance(session,dict):session={}
    md=meta.get('meta') or {}
    if not isinstance(md,dict):md={}
    cid=cid or label(meta.get('contact_username') or session.get('wxid') or md.get('sessionId'))
    existing=label(meta.get('contact_display') or session.get('remark') or session.get('nickname') or md.get('name'))
    name=name or existing or cid
    if not name:raise ValueError('这份文件未注明联系人，请填写一个称呼。')
    if '@chatroom' in cid or md.get('isGroup') or session.get('isGroup'):
        raise ValueError('当前只支持单聊。')
    if fmt=='auto':
        first=rows[0]
        if any(isinstance(m.get('sender'),dict) for m in rows[:16]):fmt='qq'
        elif str(first.get('sender','')).lower() in ('me','them','mine','self','other','我','对方','ta') and 'isSend' not in first:
            fmt='standard'
        elif 'direction' in first or md.get('ownerId'):fmt='cipher'
        elif session and isinstance(first.get('type'),str) and '消息' in first['type']:fmt='weflow'
        elif 'isSend' in first or 'senderUsername' in first:fmt='wecli'
        elif 'sender' in first and me:fmt='named'
        else:raise ValueError('无法区分双方。请指定文件格式，并核对本人发送者名称。')
    actors={m.get('senderUsername') for m in rows if m.get('senderUsername') and str(m.get('localType',''))!='10000'}
    if len(actors)>2:raise ValueError('该文件含有多位发送者，无法按单聊分析。')
    if fmt=='qq':return qq_chat(rows,name,me,cid)
    if fmt=='standard':
        out={'source':label(meta.get('source')) or 'normalized','contact_display':name,
             'contact_username':cid or existing or name,'account_id':label(meta.get('account_id') or meta.get('own_wxid') or me) or 'unknown','messages':rows}
    elif fmt=='named':
        authors={str(row.get('sender','')) for row in rows}
        if not me or me not in authors or len(authors)>2 or '' in authors:raise ValueError('请核对本人名称和单聊发送者。')
        out=dict(source='named',account_id=me,contact_display=name,contact_username=cid or name,
                 messages=[{**row,'sender':'me' if str(row['sender'])==me else 'them','content':row.get('content',row.get('text',''))} for row in rows])
    elif fmt=='cipher':out=cipher(data,name,cid)
    elif fmt=='wecli':out=wecli(data,name,cid,me or None)
    elif fmt=='weflow':
        if not all(m.get('isSend') in (True,False,0,1,'1','0') for m in rows):
            raise ValueError('旧版 WeFlow 缺少发送方向，无法准确统计。')
        out=weflow(data,me or None,name,cid or name)[0]
        if len(rows)!=len(out['messages']):raise ValueError('部分 WeFlow 消息缺少有效时间。请核对导出文件。')
    else:raise ValueError('文件格式不支持。')
    if any(not isinstance(m,dict) or m.get('sender')=='unknown' for m in out['messages']):
        raise ValueError('部分记录无法区分双方，请补充本人 ID 或使用带发送方向的单聊导出。')
    return out

def localday(m):
    return datetime.fromtimestamp(m['timestamp']).date().isoformat()

@contextmanager
def locked(d):
    d.mkdir(parents=True,exist_ok=True)
    f=(d/'.working')
    try: fd=os.open(f,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    except FileExistsError:raise ValueError('该档案正在处理，请稍后再试。')
    os.close(fd)
    try:yield
    finally:f.unlink(missing_ok=True)

def store(payload):
    for m in payload['messages']:
        if not isinstance(m,dict):raise ValueError('消息结构不正确。')
    counts=payload.get('snapshot',{})
    prior=len(payload['messages'])
    payload['messages']=[{k:v for k,v in m.items() if k in {
        'local_id','localId','timestamp','createTime','create_time','time','sendTime','msgTime','sender',
        'source_message_id','type','content','voice_transcript','transcript'}} for m in payload['messages']
        if str(m.get('type','')).lower() not in ('system','revoke','10000','10002')]
    if not payload['messages']:raise ValueError('没有双方发送的有效消息。')
    if prior>len(payload['messages']):
        counts={'source_rows':prior,'excluded_system':prior-len(payload['messages'])}
        payload['snapshot']=counts
    try:check=normalize_payload(payload)
    except (TypeError,ValueError,OverflowError) as ex:raise ValueError('存在不正确的时间戳、发送者或消息格式。请核对导出文件。') from ex
    ident=digest(check['identity_namespace'])[:20]
    byid={}
    for m in check['messages']:
        key=m['message_id']
        if key in byid and any(m.get(k)!=byid[key].get(k) for k in ('sender','timestamp','type','content','transcript')):
            raise ValueError('同一个消息 ID 对应多条不同的内容，请检查文件。')
        byid[key]=m
    del check,byid
    d=folder(ident)
    with locked(d):
        bundle=update_bundle(payload,d/'messages.json')
        msgs=bundle['messages']
        summary={'id':ident,'name':label(bundle['contact_display']),'source':bundle['source'],
                 'total':len(msgs),'start':localday(msgs[0]),'end':localday(msgs[-1]),
                 'endTime':datetime.fromtimestamp(msgs[-1]['timestamp']).strftime('%Y-%m-%d %H:%M'),
                 'digest':bundle['messages_digest'],'quality':bundle.get('snapshot',{}),
                 'updated':datetime.now().isoformat(timespec='seconds')}
        if bundle['source']=='wechat-local':
            summary['wxPeer']=bundle['contact_username']
            summary['readTime']=datetime.now().strftime('%Y-%m-%d %H:%M')
        atomic_json(d/'summary.json',summary)
        return {'item':summary,'import':{k:bundle['last_import'].get(k,0) for k in ['status','added','updated','duplicates','dropped']}}

def listing():
    items=[]
    for f in DATA.glob('*/summary.json'):
        if not re.fullmatch('[0-9a-f]{20}',f.parent.name) or f.is_symlink():continue
        try:
            d=folder(f.parent.name); entry=read(f); history=[]
            for rf in (d/'reports').glob('*/summary.json'):
                if not re.fullmatch('[0-9a-f]{16}',rf.parent.name) or rf.is_symlink():continue
                if not (rf.parent/'report.html').is_file():continue
                note=read(rf)
                history.append({k:note[k] for k in ('rid','start','end','total','created','agent','parentDigest')})
            entry['history']=sorted(history,key=lambda v:v['created'],reverse=True)
            items.append(entry)
        except (OSError,KeyError,ValueError):continue
    return {'items':sorted(items,key=lambda e:e['updated'],reverse=True),
            'entry':os.environ.get('SLM_VIEW','panel'),
            'agents':[k for k in ('codex','agy') if Path(CONFIG.get(k,'')).is_file()]}

def wechat(o):
    import wechat_local as wx
    call=lambda args:wx.invoke(CONFIG,WORK,args)
    word=o.get('keyword','')
    if o['op']=='wx-list':return wx.search(call,word)
    existing=None
    if o.get('id'):
        base=folder(o['id'])
        existing=read(base/'summary.json')
        if existing.get('source') not in (wx.SOURCE,'sqlite-export'):
            raise ValueError('请选择一份微信直读档案，或者重新搜索联系人。')
        prior=read(base/'messages.json')
        key=prior['contact_username']
        word=existing['name']
    else:
        key=o.get('key','')
    contact=wx.choose(call,word,key)
    if not existing:
        # Only bind a previous profile if the selected peer is unambiguous.
        # The sender identity will be checked again after reading the messages.
        choices=[]
        for rec in listing()['items']:
            if rec['source']==wx.SOURCE and rec.get('wxPeer')==key:choices.append(rec)
        if len(choices)==1:
            existing=choices[0]
            prior=read(folder(existing['id'])/'messages.json')
    owner=prior['account_id'] if existing else ''
    incremental=bool(existing and existing['source']==wx.SOURCE and not o.get('full'))
    cutoff=prior['messages'][-1]['timestamp']-86400 if incremental else 0
    expected=(existing.get('quality',{}).get('source_rows') or existing['total']) if existing and not incremental else 0
    mark('pages',expected=expected,rows=existing['total'] if existing else 0)
    def tick(n):
        mark('pages',read=n,batches=wx.page_count(n))
    rows=wx.pages(call,contact['user'],cutoff,tick)
    if incremental and not any(row.get('isSend') in (1,'1') for row in rows):
        mark('pages',restart=True,expected=existing['total'],read=0,batches=0)
        rows=wx.pages(call,contact['user'],0,tick)
        incremental=False
    mark('merge',read=len(rows))
    pack=wx.convert(contact,rows,owner)
    if existing and existing['source']==wx.SOURCE:
        seen={m['source_message_id'] for m in prior['messages']}
        new={m['source_message_id'] for m in pack['messages']}
        if not seen.intersection(new):
            raise ValueError('未能核对同步边界，请重新选择联系人并读取全部记录。')
        if not incremental and not seen.issubset(new):
            raise ValueError('本机返回的完整历史少于现有存档，已保留旧记录。')
        if incremental:
            if 'system_tags' in prior:
                pack['system_tags']=sorted(set(prior['system_tags'])|set(pack['system_tags']))
                pack['snapshot']['excluded_system']=len(pack['system_tags'])
                pack['snapshot']['source_rows']=len(seen|new)+len(pack['system_tags'])
            else:
                pack['snapshot']=dict(prior.get('snapshot',{}))
                pack['snapshot']['source_rows']=len(seen|new)+int(pack['snapshot'].get('excluded_system') or 0)
            pack['snapshot']['incremental']=True
        if new<=seen:
            with locked(folder(existing['id'])):
                saved=folder(existing['id'])/'summary.json'
                record=read(saved)
                if record['digest']!=existing['digest']:raise ValueError('记录在读取过程中发生变化，请重新核对。')
                if not incremental:
                    record['quality']=pack['snapshot']
                    prior['snapshot']=pack['snapshot']
                    prior['system_tags']=pack['system_tags']
                    atomic_json(saved.parent/'messages.json',prior)
                record['readTime']=datetime.now().strftime('%Y-%m-%d %H:%M')
                atomic_json(saved,record)
            return {'item':record,'batch':len(rows),'import':dict(added=0,updated=0,duplicates=len(new),status='already_imported')}
    result=store(pack)
    result['batch']=len(rows)
    return result

def saved_statistics(spec):
    """Only use a verified, unmodified local report for a score-only retry."""
    d=folder(spec.get('id',''))
    rd=reportdir(d,spec.get('rid',''))
    try:
        meta=read(rd/'summary.json')
        current=read(d/'summary.json')
        if meta['parentDigest']!=current['digest'] or spec.get('digest')!=current['digest']:
            raise ValueError('聊天档案已更新，请重新选择日期并生成统计。')
        if (meta['id']!=d.name or meta['rid']!=rd.name or meta['agent'] is not False
                or meta['start']!=spec.get('since') or meta['end']!=spec.get('until')):
            raise ValueError('报告和选择的范围不一致，请重新选择本机统计。')
        manifest=read(rd/'manifest.json')
        stats=read(rd/'stats.json')
        if not (manifest['digest']==meta['digest']==stats['messages_digest']
                and manifest['stats_sha256']==digest(stats) and manifest['scope']==[meta['start'],meta['end']]):
            raise ValueError('原统计或范围校验未通过，请重新生成统计。')
    except (OSError,KeyError,TypeError,json.JSONDecodeError):
        raise ValueError('原统计报告不完整，请重新生成统计。') from None
    return {k:meta[k] for k in ('id','rid','total','start','end')}

def data_for(d,o):
    source=read(d/'messages.json')
    if o.get('digest') and o['digest']!=source['messages_digest']:raise ValueError('记录已更新，请重新选择。')
    since=o.get('since') or '2000-01-01';until=o.get('until') or '2100-01-01'
    try:start=date.fromisoformat(since);end=date.fromisoformat(until)
    except (TypeError,ValueError):raise ValueError('请填写正确的日期。') from None
    if start>end:raise ValueError('开始日期不能晚于结束日期。')
    msgs=[m for m in source['messages'] if since<=localday(m)<=until]
    if not msgs:raise ValueError('所选日期没有消息。')
    return normalize_payload({**{k:source[k] for k in ('source','contact_username','account_id','own_wxid','contact_display') if k in source},
                              'messages':msgs}),source['messages_digest']

def run_script(name,*args):
    p=subprocess.run([sys.executable,'-E','-s','-B','-X','utf8',str(BASE/'engine'/name),*map(str,args)],
                     cwd=BASE/'engine',stdin=subprocess.DEVNULL,capture_output=True,timeout=420,
                     creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if p.returncode!=0:raise ValueError('统计或采样没有完成，请检查导入记录和磁盘空间。')
    return json.loads(p.stdout.decode('utf-8'))

def analyze(d,o):
    from offline import render
    with locked(d):
        attached=o.get('analysis') is not None
        mark('check' if attached else 'prepare',rows=read(d/'summary.json')['total'])
        data,parent=data_for(d,o)
        msgs=data['messages']
        mark('check' if attached else 'prepare',rows=len(msgs))
        rid=secrets.token_hex(8)
        out=reportdir(d,rid)
        with tempfile.TemporaryDirectory(dir=WORK,prefix='analysis-') as tmp:
            temp=Path(tmp)
            atomic_json(temp/'messages.json',data)
            if not attached:mark('statistics')
            run_script('stats_analyzer.py','--input',temp/'messages.json','--output',temp/'stats.json')
            if not attached:mark('sample')
            windows=run_script('build_chat_history.py','--input',temp/'messages.json','--output',temp/'chat_history.txt')
            if not attached:mark('local-check')
            stats=read(temp/'stats.json')
            if stats.get('messages_digest')!=data['messages_digest'] or windows.get('scope_total')!=len(msgs):
                raise ValueError('统计或采样与选中的消息范围不一致。')
            analysis=o.get('analysis')
            if analysis is not None:
                if not isinstance(analysis,dict) or analysis.get('schema_version')!='2.1':
                    raise ValueError('需提交带证据的 2.1 版分析 JSON。')
                if not analysis.get('key_findings') and not analysis.get('danger_warnings'):
                    raise ValueError('分析文件缺少关键发现和证据。')
            else:
                analysis={'schema_version':'2.1','mode':'local-statistics','messages_digest':data['messages_digest'],
                          'key_findings':[],'danger_warnings':[]}
            try: validate_evidence(stats,analysis,data)
            except ValueError as e:raise ValueError('证据未通过校验。'+str(e)) from None
            start=localday(msgs[0]);end=localday(msgs[-1])
            days=defaultdict(lambda:[0,0]); hours=[[0,0] for _ in range(24)]
            for m in msgs:
                i=0 if m['sender']=='me' else 1
                days[localday(m)][i]+=1;hours[datetime.fromtimestamp(m['timestamp']).hour][i]+=1
            info=read(d/'summary.json')
            report=dict(id=d.name,rid=rid,name=info['name'],start=start,end=end,total=len(msgs),
                        parentDigest=parent,digest=data['messages_digest'],quality=info['quality'],
                        created=datetime.now().isoformat(timespec='microseconds'),days=days,hours=hours,
                        agent='analysis' in o and o['analysis'] is not None, text=windows['text_count'],
                        archiveTotal=info['total'],archiveEnd=info['endTime'],source=info['source'],
                        coverage=stats['balance_calibration']['coverage'])
            report['panels']=windows['windows']
            mark('publish' if attached else 'local-publish')
            html=render(report,stats,analysis,data)
            (temp/'report.html').write_text(html,encoding='utf-8',newline='\n')
            atomic_json(temp/'analysis.json',analysis)
            atomic_json(temp/'manifest.json',dict(version='1.0.0',statsVersion=stats['stats_version'],
                        digest=report['digest'],created=report['created'],scope=[start,end],total=len(msgs),
                        html_sha256=hashlib.sha256(html.encode()).hexdigest(),analysis_sha256=digest(analysis),stats_sha256=digest(stats)))
            atomic_json(temp/'summary.json',report)
            out.parent.mkdir(parents=True,exist_ok=True)
            # Publish summary last so interrupted builds never replace a good report.
            out.mkdir()
            for fn in ('stats.json','chat_history.txt','analysis.json','manifest.json','report.html','summary.json'):
                os.replace(temp/fn,out/fn)
        return {'rid':rid,'id':d.name,'path':str(out/'report.html'),'folder':str(out),
                'total':len(msgs),'digest':report['digest'],'start':start,'end':end}

def dispatch(o,raw=None,local=False):
    op=o.get('op')
    if op in ('wx-list','wx-sync'):return wechat(o)
    if op=='pet':
        target=Path(CONFIG['pet'])
        if not target.is_file():raise ValueError('未找到桌面小爱丽丝。')
        subprocess.Popen([str(target)],cwd=WORK,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return {}
    if op in ('agent-start','agent-result','agent-status','agent-cancel'):
        import agent_bridge
        return agent_bridge.dispatch(o,local)
    if op=='list':return listing()
    if op=='import':
        if local and raw is None:
            src=Path(o['file'])
            if src.suffix.lower() not in ('.json','.txt','.md','.markdown') or not src.is_file():raise ValueError('需指定聊天导出文件。')
            if src.stat().st_size>LIMIT:raise ValueError('聊天文件超出 128 MiB。')
            raw=src.read_bytes()
        if not raw:raise ValueError('请先选择非空文件。')
        return store(load_chat(raw,o))
    if op=='snapshot' and local:
        from snapshot import load
        return store(load(o['folder'],label(o['name']),label(o.get('owner'))))
    d=folder(o.get('id',''))
    if not (d/'summary.json').is_file():raise ValueError('未找到该档案。')
    if op=='analyze':return analyze(d,o)
    if op=='query':
        scoped,_=data_for(d,o)
        q=query_context(scoped,keyword=o.get('keyword'),message_ids=o.get('ids'),
                        before=3,after=3,max_matches=5,max_messages=35,max_chars=20000,expected_digest=o.get('expected'))
        anchors=set(q['returned_anchor_ids'])
        messages=[{'sender':m['sender'],'time':datetime.fromtimestamp(m['timestamp']).strftime('%Y-%m-%d %H:%M:%S'),
            'text':analytical_text(m) or m.get('content',''),'anchor':m['message_id'] in anchors,'id':m['message_id']} for m in q['messages']]
        return {'messages':messages,'matches':q['matched_count'],'truncated':q['truncated'],'digest':q['messages_digest']}
    rd=reportdir(d,o.get('rid',''))
    if op=='attach':
        if not isinstance(o.get('analysis'),dict):raise ValueError('请选择有效的分析 JSON。')
        if o['analysis'].get('mode')=='agent-evidence' and not local:
            raise ValueError('请通过 AI 评分入口生成自动解读，手动解读可使用标准 2.1 格式。')
        src=read(rd/'summary.json')
        return analyze(d,dict(since=src['start'],until=src['end'],digest=src['parentDigest'],
                              analysis=o['analysis']))
    if op=='report':
        text=(rd/'report.html').read_text('utf-8')
        if hashlib.sha256(text.encode()).hexdigest()!=read(rd/'manifest.json')['html_sha256']:
            raise ValueError('报告文件已改变，请重新生成。')
        return {'html':text,'folder':str(rd)}
    if op=='folder' and os.name=='nt' and (rd/'summary.json').is_file():
        os.startfile(str(rd))
        return {}
    raise ValueError('没有这个操作。')
