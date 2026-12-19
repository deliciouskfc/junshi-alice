"""Offline report renderer. No remote assets, no executable content, no original chat by default."""
from collections import defaultdict
from datetime import date, timedelta
from html import escape
from pathlib import Path
from math import ceil
from calendar import monthrange
import base64
import re
from message_normalizer import analytical_text
from stats_analyzer import detect_conversations

def esc(s):
    return escape(str(s or ''),quote=True)

def report_css():
    """Inline each artwork once so the HTML works on its own, including in a sandboxed frame."""
    root=Path(__file__).resolve().parent
    css=(root/'report.css').read_text('utf-8')
    def asset(match):
        name=match[1]
        png=base64.b64encode((root/(name+'.png')).read_bytes()).decode('ascii')
        return f'url("data:image/png;base64,{png}")'
    # Avoid CSS custom property size limits with large embedded illustrations.
    return re.sub(r"""url\(\s*["']?(?:\./)?(aris-(?:sunset|moods|hero))\.png["']?\s*\)""",asset,css)

def ratio(a,b):
    return f'{a/b:.1%}' if b else '—'
def duration(s):
    if s is None:return '样本不足'
    if s<60:return f'{s:g} 秒'
    if s<3600:return f'{s/60:.1f} 分钟'
    return f'{s/3600:.1f} 小时'
def line(a,b):
    n=round(100*a/(a+b),2) if a+b else 0
    return f'<div class="track"><i style="width:{n}%"></i></div>' if a+b else '<div class="track blank"></div>'
def compare(label,a,b):
    return f'<div class="measure"><div><b>{a:,}</b><span>{label}</span><b>{b:,}</b></div>{line(a,b)}</div>'
def chart(bins):
    mx=max([sum(item[1]) for item in bins]+[1])
    gap=1000/len(bins)
    width=max(.65,gap*(.64 if gap>20 else .8))
    bars=[]
    for i,(day,(me,ta)) in enumerate(bins):
        x=gap*i+(gap-width)/2;h=me/mx*156;k=ta/mx*156
        bars.append(f'<g><title>{esc(day)}　我 {me:,} 条　对方 {ta:,} 条</title><rect x="{x:.2f}" y="{161-h:.2f}" width="{width:.2f}" height="{h:.2f}" fill="#086e65"/><rect x="{x:.2f}" y="{161-h-k:.2f}" width="{width:.2f}" height="{k:.2f}" fill="#e28363"/></g>')
    return f'<svg viewBox="0 0 1000 169" preserveAspectRatio="none" class="bars" aria-label="双方消息数量"><path d="M0 5 H1000 M0 83 H1000 M0 161 H1000" stroke="#dfe5e0" stroke-dasharray="5 5"/>{"".join(bars)}</svg>'
def intro(a,b,me,them,total):
    if not me or not them:return '咦？爱丽丝只找到了一个人的消息，还没法比较双方的互动。'
    if a+b<5 or total<20:return '这份存档还很短，和爱丽丝一起看看聊了些什么吧。'
    lead='你们先开口的次数很接近' if abs(a-b)/(a+b)<.1 else ('Sensei 更常先开口' if a>b else '对方更常先开口')
    msg='两个人的消息量相近' if abs(me-them)/total<.1 else ('Sensei 发的消息更多' if me>them else '对方发的消息更多')
    if abs(a-b)/(a+b)<.1 and abs(me-them)/total<.1:
        return '你们先开口的次数和发出的消息量都很接近呢！'
    return lead+'，'+msg+'。'

def aris_note(days):
    """Count only consecutive local calendar dates on which both people wrote."""
    last=first=None
    best=0
    for day,(me,them) in sorted(days.items()):
        if not me or not them:continue
        cur=date.fromisoformat(day)
        if last is None or (cur-last).days!=1:first=cur
        last=cur
        length=(cur-first).days+1
        if length>best:best,begin,end=length,first,cur
    if best<3:return ''
    return (f'<aside class="aris-note"><strong>爱丽丝的冒险笔记</strong>'
            f'<p>Sensei，爱丽丝想给这段存档取名叫「连续 {best} 天的双人任务」！'
            f'从 {begin} 到 {end}，你们每天都给彼此发过消息。这是这份记录里最长的一段。</p></aside>')

def compare_months(months,start,end):
    """Compare adjacent, fully covered calendar months only. No psychological labels."""
    valid={}
    for key,(me,them,_,mine,other) in sorted(months.items()):
        year,month=map(int,key.split('-'))
        first=date(year,month,1);last=date(year,month,monthrange(year,month)[1])
        count=mine+other
        if start<=first and end>=last and count>=10 and me and them:
            valid[first]=(other,count,me,them)
    shifts=[]
    for first,(b,n,me,them) in valid.items():
        prev=(first-timedelta(days=1)).replace(day=1)
        if prev not in valid:continue
        a,m,_,_=valid[prev]
        shifts.append((abs(a/m-b/n),prev,first,a,m,b,n,me,them))
    if not shifts:return ''
    delta,prev,cur,a,m,b,n,me,them=max(shifts)
    if delta<.1:return ''
    month1=f'{prev.month} 月' if prev.year==cur.year else f'{prev.year} 年 {prev.month} 月'
    month2=f'{cur.month} 月' if prev.year==cur.year else f'{cur.year} 年 {cur.month} 月'
    detail=''
    if (b/n>.60 and me>them) or (b/n<.40 and them>me):
        detail=f'这个月，{"对方" if b/n>.60 else "你"}更常开场，{"你" if me>them else "对方"}发出的消息却更多。'
    return (f'<aside class="shift"><strong>Sensei，爱丽丝在 {month1} 和 {month2} 之间画了一颗星！</strong>'
            f'<p>对方先开口的比例在这里变化最大。{month1}的 {m} 段对话里，有 {a} 段是对方先开口（{ratio(a,m)}）。'
            f'到了 {month2}，{n} 段里有 {b} 段（{ratio(b,n)}）。{detail}'
            '这里只比较在日期范围内完整覆盖、各有至少 10 段对话的相邻月份。</p></aside>')
def ai_card(analysis):
    if analysis.get('mode')!='agent-evidence':return ''
    return (f'<div class="brief"><div><b>爱丽丝的观察　·　AI 解读</b><h2>{esc(analysis.get("relationship_type"))}</h2>'
            f'<p>{esc(analysis.get("verdict"))}</p><p>{esc(analysis.get("relationship_trend"))}</p>'
            f'<small>{esc(analysis.get("model"))}　·　全量统计与 {esc(analysis.get("sample_count"))} 条文字样本　·　解读可能有误</small></div></div>')

def full_agent(analysis,data):
    from datetime import datetime
    lookup={m['message_id']:m for m in data['messages']}
    def refs(item):
        out=[]
        for mid in item.get('evidence_message_ids',[]):
            m=lookup[mid];stamp=datetime.fromtimestamp(m['timestamp']).strftime('%Y-%m-%d %H:%M')
            out.append(f'<p><b>{stamp}　{"我" if m["sender"]=="me" else "对方"}</b>　{esc(analytical_text(m) or m["content"])}</p>')
        return '<details class="quote"><summary>查看原话 · '+str(len(out))+' 条</summary>'+''.join(out)+'</details>' if out else ''
    def note(title,item):
        return f'<article><h3>{esc(title)}</h3><p>{esc(item.get("analysis"))}</p>{refs(item)}</article>'
    tri=analysis['sternberg']
    cards=[];details=[]
    for key,title in [('passion','激情'),('intimacy','亲密'),('commitment','承诺')]:
        n=tri.get(key)
        signals=tri.get(key+'_signals',[])
        value=f'{n} <small>/ 100</small>' if n is not None else '证据不足'
        cards.append(f'<div><b>{title}</b><strong>{value}</strong><span>{len(signals)} 个可回查信号</span></div>')
        if signals:
            lines=''.join(f'<article><p>{esc(s.get("analysis"))}</p>{refs(s)}</article>' for s in signals)
            details.append(f'<details class="signal"><summary>{title} · 展开 {len(signals)} 个信号</summary>{lines}</details>')
    portraits=analysis['personality_portrait']
    a=analysis['strategist']
    g=analysis['gottman']
    ratio_label=str(g['positive_negative_ratio'])+' ∶ 1' if g.get('positive_negative_ratio') is not None else '负向词为零，比例不可算'
    return ''.join([
        '<section class="ai"><h2>AI 评分 · 关系三角</h2><div class="tri">',''.join(cards),'</div>',
        '<p>爱丽丝按样本里能找到的事件计数。激情和亲密每 10 个信号对应 90 分，承诺每 6 个对应 90 分，按比例取整并封顶 100。没有可核对的证据就留空。分数反映样本中出现的信号，无法代表对方的心意。</p>',
        ''.join(details),'</section><section class="ai"><h2>这些对话值得再读一次</h2>',
        ''.join(note(i.get('title'),i) for i in analysis['key_findings']),
        '</section><section class="ai"><h2>两个人的沟通习惯</h2>',
        note('Sensei 的表达',portraits['user']),note('对方的表达',portraits['partner']),
        note('用词与话题',analysis['language_patterns']),note('投入与变化',analysis['emotional_asymmetry']),
        note('回应和修复 · 正负向词 '+ratio_label,g),
        f'<p>全量文字中正向词命中 {g["positive"]} 次，负向词命中 {g["negative"]} 次。这里保留词典原值，反语和具体语境另行说明。</p></section>',
        '<section class="ai"><h2>需要留意的地方</h2>',
        ''.join(note(i.get('title'),i) for i in analysis['danger_warnings']) or '<p>这次没有同时满足量化和文本证据条件的高亮提醒。未覆盖的对话仍可能改变判断。</p>',
        '</section><section class="ai"><h2>下一步，和爱丽丝商量一下</h2>',
        ''.join(f'<article><h3>{k}</h3><p>{esc(a[v])}</p></article>' for k,v in [('少做一点','stop'),('可以尝试','start'),('如果想开口','example'),('留出空间','boundary')]),
        f'<blockquote>{esc(analysis["patriarch_wisdom"]["closing"])}</blockquote></section>'])

def agent_section(analysis,data):
    if analysis.get('mode')=='local-statistics':return ''
    if analysis.get('mode')=='agent-evidence':return full_agent(analysis,data)
    lookup={m['message_id']:m for m in data['messages']}
    parts=[]
    from datetime import datetime
    for item in analysis.get('key_findings',[])+analysis.get('danger_warnings',[]):
        evidence=[]
        for mid in item['evidence_message_ids'][:6]:
            m=lookup[mid]
            who='我' if m['sender']=='me' else '对方'
            time=datetime.fromtimestamp(m['timestamp']).strftime('%Y-%m-%d %H:%M')
            evidence.append(f'<p><b>{time}　{who}</b>　{esc(analytical_text(m) or m["content"])}</p>')
        title=esc(item.get('title') or item.get('name') or '对话观察')
        text=esc(item.get('analysis') or item.get('description') or item.get('evidence') or item.get('reason'))
        parts.append(f'<article><h3>{title}</h3><p>{text}</p><details><summary>查看引用的原话</summary>{"".join(evidence)}</details></article>')
    return '<section><h2>对话解读</h2><p>来自你选用的分析文件。引用已核对，关系判断仍需结合实际情况。</p>'+''.join(parts)+'</section>' if parts else ''

def render(meta,st,analysis,data):
    name=esc(meta['name']);total=meta['total'];days=meta['days'];msgs=data['messages']
    start=date.fromisoformat(meta['start']);end=date.fromisoformat(meta['end']);span=(end-start).days+1
    me=st['basic']['my_messages'];them=total-me
    a=st['initiative']['my_starts'];b=st['initiative']['their_starts']
    rep=st['reply_speed'];gn=st['goodnight'];bal=st['balance_calibration'];sym=bal['symmetry_score']
    score=f'{sym:.1f}<small> / 10</small>' if sym is not None else '样本不足'
    t0=duration(rep['my_median_seconds']);t1=duration(rep['their_median_seconds'])
    peak=max(days,key=lambda d:sum(days[d]));busy=max(range(24),key=lambda h:sum(meta['hours'][h]))
    tstep=max(1,ceil(span/145));bins=[]
    months=defaultdict(lambda:[0,0,0,0,0])
    for i in range(0,span,tstep):
        cur=start+timedelta(days=i)
        v=[0,0]
        for j in range(min(tstep,span-i)):
            key=(cur+timedelta(days=j)).isoformat()
            if key in days:
                for n in (0,1):
                    v[n]+=days[key][n];months[key[:7]][n]+=days[key][n]
                months[key[:7]][2]+=1
        endd=cur+timedelta(days=min(tstep,span-i)-1)
        bins.append((cur.isoformat()+(' 至 '+endd.isoformat() if endd!=cur else ''),v))
    from datetime import datetime
    for block in detect_conversations(msgs):
        m=block[0];months[datetime.fromtimestamp(m['timestamp']).strftime('%Y-%m')][3+(m['sender']=='them')]+=1
    rows=''.join(f'<tr><td>{d}</td><td>{active}</td><td>{x+y:,}</td><td>{x:,} / {y:,}</td><td>{c} / {f}</td></tr>' for d,(x,y,active,c,f) in sorted(months.items()))
    names={'text':'文字','emoji':'表情','image':'图片','call':'通话','voice':'语音','video':'视频','link':'分享','file':'文件','location':'位置','card':'名片','quote':'引用','other':'其他'}
    types=sorted(st['message_types'].items(),key=lambda pair:-sum(pair[1].values()))
    media=''.join(f'<span>{esc(names.get(k,k))} <b>{sum(v.values()):,}</b></span>' for k,v in types[:12])
    archive=f'当前档案共 {meta["archiveTotal"]:,} 条双方消息，记录截至 {esc(meta["archiveEnd"])}。'
    quality=meta.get('quality',{})
    if quality.get('excluded_system'):archive+=f' 已排除 {int(quality["excluded_system"]):,} 条系统记录。'
    if meta['source']=='sqlite-export':archive+=' 来源为历史副本，未覆盖副本之后的聊天。'
    if meta['source']=='wechat-local':archive+=' 仅统计本机微信已保存的单聊。'
    if meta['agent']:archive+=' 此报告包含经核对的聊天引用，请谨慎分享。'
    cols={'initiative':'开场次数','messages':'消息条数','reply':'回复间隔','resumption':'中断后恢复'}
    lacks='、'.join(cols.get(k,k) for k,v in bal['dimensions'].items() if v['value'] is None)
    miss=('样本不足的维度包括'+lacks+'。') if lacks else '四个指标均达到最低样本量。'
    indicators=''.join(f'<div><b>{label}</b><strong>{int(st["scores"][field])} <small>/ 100</small></strong></div>'
                        for field,label in [('simp_index','主动投入指标'),('loved_index','回应信号指标'),('cold_index','冷淡候选指标')])
    css=report_css()
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{name} · 聊天报告</title><style>{css}</style></head>
<body><main><header><strong><i class="logo" aria-hidden="true"></i><em>邦邦咔邦！Sensei，<wbr>爱丽丝把你们的聊天记录整理好啦！</em></strong><span>军师爱丽丝　/　聊天报告 · {meta['created'][:10]}</span></header>
<div class="cover"><h1>{name}</h1><div class="kicker">{start} 至 {end} · {len(days):,} 天有聊天</div>
<div class="lead">{intro(a,b,me,them,total)}</div><p>{archive}</p></div>
<div class="nums"><div>消息总量<strong>{total:,}</strong><small>文字及转写 {meta['text']:,} 条</small></div>
<div>对话段数<strong>{a+b:,}</strong><small>间隔超过 3 小时分段</small></div>
<div>互动对称性<strong>{score}</strong><small>有效权重 {bal['coverage']:.0%}</small></div></div>
<section><h2>项目行为指标</h2><div class="tri">{indicators}</div>
<p>这些分数来自 she-love-me 的统计规则。爱丽丝提醒 Sensei，开场、消息量、回复间隔和词语命中只能描述聊天行为。简短回复也可能出现在轻松的闲聊中。这些数值不能换算成喜欢你的概率。</p></section>
{ai_card(analysis)}
<section><div class="head"><h2>谁更常主动开场</h2><div class="legend"><span>我</span><span>对方</span></div></div>
{compare('开场次数',a,b)}{compare('消息条数',me,them)}{compare('提到晚安的消息',gn['my_goodnight'],gn['their_goodnight'])}{compare('间隔至少一天后先开口',st['repair']['me_repair_count'],st['repair']['them_repair_count'])}
<p>爱丽丝把每段对话的第一条消息都标记出来了。{a+b:,} 段对话里，Sensei 先开口的有 {a:,} 段（{ratio(a,a+b)}），发出的消息占总数的 {ratio(me,total)}。第一段从所选范围的首条消息算起。停聊后再开口不一定代表发生过矛盾。</p>
{aris_note(days)}</section>
<section><div class="head"><h2>互动走势</h2><span>每柱 {tstep} 天 · 最高 {max(sum(v) for _,v in bins):,} 条</span></div>
{chart(bins)}<div class="axis"><span>{start}</span><span>{end}</span></div>
<p>爱丽丝翻到最热闹的那一页了！{peak}，你们一共发了 {sum(days[peak]):,} 条消息。把所有日期放在一起看，{busy:02d} 点至 {busy+1:02d} 点最活跃。</p>
<div class="scroll"><table><thead><tr><th>月份</th><th>聊天天数</th><th>合计</th><th>消息 · 我 / 对方</th><th>开场 · 我 / 对方</th></tr></thead><tbody>{rows}</tbody></table></div>
{compare_months(months,start,end)}
<p>首尾月份只统计所选日期内的消息。没有记录的日期无法区分是没有聊天还是记录缺失。</p></section>
<section><h2>你们通常隔多久回复</h2><div class="pair"><div>我<b>{t0}</b><small>{rep['my_sample_count']:,} 个间隔</small></div><div>对方<b>{t1}</b><small>{rep['their_sample_count']:,} 个间隔</small></div></div>
<p>爱丽丝能看到消息发出的时间，却看不到对方什么时候读到了它。这里取双方交替发消息时的间隔中位数，只保留 10 秒至 24 小时的记录。</p></section>
{agent_section(analysis,data)}
<section><h2>消息类型与统计口径</h2><div class="labels">{media}</div><p>对称性综合了开场次数、消息条数、回复间隔和间隔一天后的恢复次数。{miss}分数衡量可观察的聊天行为，不能当作爱意概率。图片和表情只计条数，语音有转写时才参与文字分析。</p></section>
<footer><div class="signoff">存档完成！Sensei，勇者也没有读取别人心意的魔法。<br>下一句想说的话，就由你自己选吧。<b>天童爱丽丝</b></div><small>THZH Alice　/　Cordis　·　统计引擎 2.2　·　本机时区　·　数据摘要 {meta['digest'][:12]}</small></footer></main></body></html>"""
