"""Reproduce the public example with a fixed, openly labelled interpretation.
No chat client, local archive, network, CLI agent or subscription required.
"""
import sys,os,tempfile,shutil
from pathlib import Path
root=Path(__file__).resolve().parents[1]
base=root/'work'/'demo'
base.mkdir(parents=True,exist_ok=True)
sandbox=Path(tempfile.mkdtemp(prefix='run-',dir=base))
os.environ.update(SLM_DATA=str(sandbox/'data'),SLM_WORK=str(sandbox/'work'))
sys.path.insert(0,str(root/'cordis'/'she-love-me'))
import agent_bridge as agent
app=agent.app

def report():
    assert app.DATA==sandbox/'data' and app.WORK==sandbox/'work'
    item=app.dispatch(dict(op='import',file=str(root/'examples'/'long-way.md'),name='小夏 · 虚构示例',me='我'),local=True)['item']
    ident=item['id']
    saved=app.dispatch(dict(op='analyze',id=ident,digest=item['digest']))
    packet,ids,meta=agent.create_packet(ident,saved['rid'])
    if item['total']!=34 or len(ids)!=34:
        raise ValueError('This example requires the original 34 messages in examples/long-way.md.')
    assert '多走一会儿' in packet['sample'][23][3]
    def note(text,*refs):return dict(text=text,refs=list(refs))
    def signal(why,*refs):return dict(why=why,refs=list(refs))
    answer=dict(
        stage='从顺路，到特意多走一段',
        verdict='Sensei，小夏先说想多走一会儿，后来又在改约的周四提前到了桥下。这两件小事，比单看回复有多快更值得记住。',
        trend='八段对话里，你们各先开口四次。可以看出两个人都愿意花时间见面，彼此怎么定义这段关系，还要听你们自己说。',
        findings=[
            dict(title='一句「嗯」之后，还有下一句',**note('只看这一个字，很容易错过小夏随后说的那句「想和你多走一会儿」。把相邻几条放回一起，才读得出这次绕路的缘由。',22,23,24)),
            dict(title='改了时间，也真的来了',**note('小夏累了，主动提出改到周四。到了周四，她提前四分钟发来已经到桥下的消息。',28,29,30,31,32)),
            dict(title='先听一听，再问候',**note('方案被退回时，小夏先问你更需要什么。三天后，她又回来问起同一件事。',13,14,15,16,17))],
        portraits=dict(me=note('你能直接说出「听听就好」，对方也更容易知道怎么陪你。',13,15),
                       them=note('小夏会把想法变成具体安排。临时改约时，她也给了一个明确的新时间。',7,30)),
        balance=note('你们都提过见面。你提议去河边看晚霞，小夏则主动约过吃面。',7,20),
        language=note('纸巾和酸梅汤再一次出现时，两个人都还记得那次一起吃面的细节。',9,12,33,34),
        gottman=note('小夏想休息，你没有催她。之后你们一起确定了新的散步时间。',28,29,30,31),
        signals=dict(
            passion=[signal('小夏直接说出想延长这次散步的愿望。',22,24)],
            intimacy=[signal('你讲到工作受挫，她先问你希望得到怎样的支持。',13,14,15,16),
                      signal('三天后她记得继续问起方案，你向她道谢。',17,18),
                      signal('纸巾和酸梅汤让你们想起上次吃面的经历。',9,12,33,34)],
            commitment=[signal('双方约好周四七点在桥下见，之后有到达消息可核对。这个约定仅涉及一次见面。',30,31,32)]),
        warnings=[],
        strategy=dict(stop='别只截出一句短回复反复猜测。',start='下次散步时，可以说说你为什么喜欢和她一起走。',example='和你散步很开心。周末还想走河边那条路吗？',boundary='对方想休息时，给她留出调整的余地。'),
        closing='邦邦咔邦！Sensei，存档完成。下次见面，记得带上酸梅汤。')
    checked=agent.validated(answer,packet,ids,meta,'虚构演示 · 固定解读样例')
    result=agent.finish(ident,saved['rid'],checked)
    dest=base/'junshi-alice-demo.html'
    shutil.copyfile(result['path'],dest)
    assert app.dispatch(dict(op='query',id=ident,keyword='多走一会儿'))['matches']==1
    print('Entries:',item['total'],'Starts:',packet['stats']['initiative'],'Indicators:',packet['stats']['scores'])
    print('Verified sample:',dest)
    return dest
if __name__=='__main__':report()
