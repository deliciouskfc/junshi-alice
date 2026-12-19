"""Read selected chats through the already configured WeFlow CLI 1.34 public interface.
No initialization, credentials, client manipulation, UI automation or background sync.
"""
import hashlib, json, os, re, subprocess, tempfile, time, collections
from pathlib import Path
from datetime import datetime

PAGE=5000
OVERLAP=16
SOURCE='wechat-local'
def page_count(rows):
    if rows<=0:return 0
    return 1+(max(0,rows-PAGE)+PAGE-OVERLAP-1)//(PAGE-OVERLAP)

def tag(value):
    return hashlib.sha256(value.encode('utf8')).hexdigest()[:24]

def program(cfg):
    node=Path(cfg.get('node',''))
    cli=Path(cfg.get('weflow',''))
    if not (node.is_absolute() and node.is_file() and cli.is_absolute() and cli.is_file()):
        raise ValueError('未找到本机 WeFlow CLI 或 Node。请检查插件的运行路径，或使用文件导入。')
    return str(node),str(cli)

def invoke(cfg,work,args):
    node,cli=program(cfg)
    with tempfile.TemporaryDirectory(prefix='wx-read-',dir=work) as tmp:
        env={k:os.environ[k] for k in ('SystemRoot','WINDIR','COMSPEC','USERPROFILE','LOCALAPPDATA','APPDATA','PATH','PATHEXT','PROGRAMFILES','PROGRAMFILES(X86)','SystemDrive','HOMEDRIVE','HOMEPATH','LANG') if k in os.environ}
        env.update(TEMP=tmp,TMP=tmp,TMPDIR=tmp,WEFLOW_OUTPUT_DIR=str(Path(tmp)/'out'),
                   XDG_CACHE_HOME=str(Path(tmp)/'cache'),PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',
                   PYTHONIOENCODING='utf-8',NO_COLOR='1',NODE_COMPILE_CACHE=str(Path(work)/'weflow-node-cache'))
        # Node only writes scratch files to the designated local work directory.
        cmd=[node,'--permission','--allow-fs-read=*','--allow-fs-write='+str(work)+os.sep+'*',
             '--allow-child-process',cli,*args,'--json']
        try:
            p=subprocess.run(cmd,cwd=tmp,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL,shell=False,timeout=85,
                             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            result=json.loads(p.stdout.decode('utf-8-sig'))
        except subprocess.TimeoutExpired:
            raise ValueError('本机微信读取超时，请稍后重试。') from None
        except (OSError,UnicodeError,ValueError):
            raise ValueError('WeFlow 未返回可读取的数据。请检查本机的连接和运行环境。') from None
        if not isinstance(result,dict) or p.returncode or not result.get('success'):
            if isinstance(result,dict) and result.get('code')=='NOT_INITIALIZED':
                raise ValueError('WeFlow 还没有可用的本机数据源。可改用导入聊天。')
            raise ValueError('WeFlow 未能读取此账号的数据。请确认选择的是本机已配置的微信账号。')
        return result

def private_user(user):
    return isinstance(user,str) and re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.-]{1,126}',user) and not user.startswith('gh_') and user not in ('filehelper','fmessage','weixin','newsapp','medianote','floatbottle','weibo','qmessage','qqmail','tmessage')

def candidates(call,keyword=''):
    word=str(keyword or '').strip()
    if len(word)>80 or any(ord(c)<32 for c in word):
        raise ValueError('搜索内容过长或格式不正确。')
    kind='contacts' if word else 'sessions'
    items=call([kind,*(['--keyword='+word] if word else []),'--limit','80']).get(kind,[])
    seen=set()
    for row in items:
        user=row.get('username')
        if not private_user(user) or user in seen:continue
        display=str(row.get('displayName') or '').strip()
        if not display or display==user:display='微信联系人 · '+tag(user)[:6]
        seen.add(user)
        yield dict(name=display[:80],key=tag(user),user=user)
        if len(seen)>=80:return

def search(call,keyword):
    return {'contacts':[{'name':r['name'],'key':r['key']} for r in candidates(call,keyword)]}

def choose(call,keyword,key):
    if not re.fullmatch('[a-f0-9]{24}',str(key)):raise ValueError('请先从列表选择一个联系人。')
    for c in candidates(call,keyword):
        if c['key']==key:return c
    raise ValueError('联系人已变化或已切换账号，请重新搜索。')

def _ts(m):
    return int(m['createTime'])

def _key(m):
    sid=str(m.get('serverId') or '0')
    if sid!='0':return 's'+sid
    return 'l'+str(m.get('localId'))+'|'+str(_ts(m))+'|'+str(m.get('isSend'))+'|'+str(m.get('localType'))

def pages(call,user,after=0,progress=None):
    # The CLI page order is newest first. A boundary overlap and the initial
    # head are checked before publishing. No incomplete download is committed.
    rows={}
    offset=0
    first=None
    prev=None
    batch=PAGE
    while True:
        if offset>1_000_000:raise ValueError('超过本机接口的分页上限，已保留原档案。')
        if progress:progress(len(rows))
        def read(n,pos):
            reply=call(['messages',user,'--limit',str(n),'--offset',str(pos),'--non-interactive'])
            if reply.get('talker')!=user or not isinstance(reply.get('messages'),list):
                raise ValueError('WeFlow 返回的会话与选中联系人不一致。')
            return reply['messages']
        page=read(batch,offset)
        if not page:raise ValueError('没有找到聊天，或上次同步后数据已经变化。请重新选择。')
        if not all(isinstance(r,dict) and r.get('createTime') and 'localType' in r for r in page):
            raise ValueError('微信返回的消息缺少必要字段，未导入。')
        page.sort(key=_ts,reverse=True)
        if first is None:first=(_ts(page[0]),{_key(m) for m in page[:64]})
        if prev is not None and not prev.intersection(_key(m) for m in page[:64]):
            raise ValueError('正在收发新消息，分页边界已变化。请稍后重试，原档案已保留。')
        before=len(rows)
        for row in page:
            key=_key(row)
            if key in rows:
                old=rows[key]
                if any(row.get(k)!=old.get(k) for k in ('createTime','localType','isSend','senderUsername','rawContent','parsedContent')):
                    raise ValueError('微信返回的同一条消息有多个版本，已停止合并。')
            else:rows[key]=row
        if len(page)<batch or (after and _ts(page[-1])<after):break
        if len(rows)==before:raise ValueError('微信分页没有继续推进，未保存不完整的结果。')
        prev={_key(m) for m in page[-32:]}
        offset+=len(page)-OVERLAP
    if offset:
        head=read(12,0)
        if not head or max(map(_ts,head))!=first[0] or not all(_key(m) in first[1] for m in head):
            raise ValueError('同步期间微信记录发生变化，未覆盖原档案。请再点一次同步。')
    if progress:progress(len(rows))
    return list(rows.values())

LABEL={3:('image','[图片]'),34:('voice','[语音]'),42:('card','[名片]'),43:('video','[视频]'),
       47:('emoji','[动画表情]'),48:('location','[位置]'),49:('link','[分享]'),50:('call','[通话]')}

def convert(contact,raw,expected_owner=''):
    user=contact['user']
    if not private_user(user) or tag(user)!=contact['key']:raise ValueError('联系人未通过核对。')
    mine=set()
    msgs=[]
    systems=set()
    for m in raw:
        code=int(m['localType'])
        typ=code&0xffffffff
        if typ in (10000,10002):
            systems.add(tag(user+'|'+_key(m)))
            continue
        who=str(m.get('senderUsername') or '')
        if m.get('isSend') in (1,'1') and who and who!=user:
            role='me'
            mine.add(tag(who))
        elif m.get('isSend') in (0,'0') and who==user:
            role='them'
        else:
            raise ValueError('发现其他发送者或无法确认方向。只支持双方身份明确的单聊。')
        kind,text=LABEL.get(typ,('other','[其他消息]'))
        if typ==1:
            kind='text'
            text=str(m.get('parsedContent') or m.get('content') or m.get('rawContent') or '[空文本]')
        elif typ==49 and code>>32==57:
            body=str(m.get('parsedContent') or '').strip()
            if body and not body.startswith('<'):kind,text='text',body
        elif typ==49 and code>>32==6:kind,text='file','[文件]'
        msgs.append(dict(type=kind,content=text,timestamp=_ts(m),sender=role,local_id=m.get('localId'),
                         source_message_id=tag(user+'|'+_key(m))))
    if not msgs:raise ValueError('这段会话中没有可分析的双方消息。')
    if len(mine)!=1 or (expected_owner and expected_owner not in mine):
        raise ValueError('未能确认同一个本机微信账号。请核对账号和联系人后再试。')
    return dict(source=SOURCE,account_id=mine.pop(),contact_username=tag(user),contact_display=contact['name'],
                messages=msgs,system_tags=sorted(systems),snapshot=dict(source_rows=len(raw),excluded_system=len(systems),
                read_at=datetime.now().isoformat(timespec='seconds')))
