"""Import one explicitly selected conversation from an existing plaintext SQLite export.
No key handling, client inspection, network connections, or writes to the source.
"""
import hashlib, re, sqlite3, xml.etree.ElementTree as ET
from pathlib import Path

def readonly(path):
    if not path.is_file():
        raise ValueError('请选择已有的联系人和消息 SQLite 导出副本。')
    with path.open('rb') as f:
        if f.read(16) != b'SQLite format 3\0':
            raise ValueError('此文件不是可直接读取的 SQLite 副本。请使用已导出的单聊记录。')
    if any(side.is_file() and side.stat().st_size > 0
           for side in (Path(str(path)+suffix) for suffix in ('-wal','-journal'))):
        raise ValueError('此副本还有未合并的日志。请选用已完整保存的静态副本。')
    db=sqlite3.connect(path.resolve().as_uri()+'?immutable=1&mode=ro',uri=True)
    db.execute('pragma trusted_schema=off')
    db.execute('pragma query_only=1')
    return db

def opaque(text):
    return hashlib.sha256(text.encode()).hexdigest()[:24]

def load(folder, display, owner=''):
    from contextlib import closing
    d=Path(folder)
    if not display:
        raise ValueError('请指定准确的备注或微信标识。')
    with closing(readonly(d/'contact__contact.db')) as db:
        found=db.execute("SELECT username, remark, nick_name FROM contact WHERE username=? OR remark=? OR (coalesce(remark,'')='' AND nick_name=?)",
                         (display,display,display)).fetchall()
    if len(found)!=1 or not found[0][0] or '@chatroom' in found[0][0]:
        raise ValueError('未能唯一匹配到单聊，请使用该副本中的准确联系人标识。')
    user,remark,nick=found[0]
    tab='Msg_'+hashlib.md5(user.encode()).hexdigest()
    shards=sorted(p for p in d.glob('message__message_*.db') if re.fullmatch(r'message__message_\d+\.db',p.name))
    if not shards: raise ValueError('未找到导出的消息分片。')
    rows=[]; counts={'source_rows':0,'excluded_system':0,'shards':0}
    labels={3:('image','[图片]'),34:('voice','[语音]'),42:('card','[名片]'),43:('video','[视频]'),
            47:('emoji','[动画表情]'),48:('location','[位置]'),49:('link','[分享]'),50:('call','[通话]')}
    def unpack(v):
        if isinstance(v,bytes):
            if v[:4]==b'\x28\xb5\x2f\xfd':
                try: import zstandard
                except ImportError as e: raise ValueError('该导出需在 Python 环境中安装 zstandard。') from e
                with zstandard.ZstdDecompressor().stream_reader(v) as reader:
                    v=reader.read(8_388_609)
                if len(v)>8_388_608:raise ValueError('单条记录超出读取上限。')
            return v.decode('utf-8','replace')
        return str(v or '')
    for sh in shards:
        with closing(readonly(sh)) as db:
            if not db.execute("select 1 from sqlite_master where type='table' and name=?",(tab,)).fetchone():continue
            counts['shards']+=1
            sql=f'''SELECT m.local_id,m.server_id,m.local_type,m.create_time,m.message_content,n.user_name
                    FROM [{tab}] m LEFT JOIN Name2Id n ON m.real_sender_id=n.rowid ORDER BY m.sort_seq,m.local_id'''
            for seq,sid,kind,ts,content,sender in db.execute(sql):
                counts['source_rows']+=1
                raw=int(kind); low=raw & 0xffffffff
                if low in (10000,10002):
                    counts['excluded_system']+=1
                    continue
                if sender==user:role='them'
                elif sender and ((owner and owner==sender) or (not owner and (d.name==sender or d.name.startswith(sender+'_')))):
                    owner=sender; role='me'
                else:raise ValueError('发现无法确认的发送者。请提供该导出对应的本人标识，避免搞反双方。')
                typename,text=labels.get(low,('other','[其他消息]'))
                if low==1:typename,text='text',unpack(content)
                elif low==49 and raw>>32==57:
                    xml=unpack(content)
                    if '<!DOCTYPE' not in xml:
                        try:
                            title=ET.fromstring(xml).findtext('.//appmsg/title')
                            if title:typename,text='text',title
                        except ET.ParseError:pass
                native=str(sid) if sid else f'{sh.stem}/{seq}'
                rows.append({'sender':role,'timestamp':ts,'type':typename,'content':text,
                             'local_id':seq,'source_message_id':opaque(user+'|'+native)})
    if not rows:raise ValueError('该单聊没有可分析的记录。')
    return {'contact_display':remark or nick or display,'contact_username':opaque(user),
            'account_id':opaque(owner or d.name),'source':'sqlite-export','messages':rows,'snapshot':counts}
