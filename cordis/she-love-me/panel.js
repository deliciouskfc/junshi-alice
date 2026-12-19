'use strict'
const $=id=>document.getElementById(id)
const text=(id,v)=>$(id).textContent=v
const visible=(id,v)=>$(id).hidden=!v
const node=(tag,value,cls='')=>{const el=document.createElement(tag);el.textContent=value;el.className=cls;return el}
const fmt=n=>Number(n).toLocaleString('zh-CN')
const source={'sqlite-export':'微信历史副本',markdown:'文本',normalized:'标准 JSON','weflow-cli':'WeFlow CLI',ciphertalk:'CipherTalk',named:'双人 JSON',weflow:'WeFlow',qq:'QQ'}
let items=[],current=null,pending=false,toastTimer,chosen
source['wechat-local']='微信直读'
let wxMode='',wxPerson=null,wxTerm='',agents=[],entryMode='',agentPoll,scoreSpec=null
const key=location.protocol==='file:'?'':location.hash.slice(1)||sessionStorage.getItem('panel-key')||''
if(key){sessionStorage.setItem('panel-key',key);history.replaceState(null,'','/')}
function notify(s,error=false){
  clearTimeout(toastTimer)
  $('toast').classList.toggle('warning',error)
  text('toast',s);visible('toast',true)
  toastTimer=setTimeout(()=>visible('toast',false),6000)
}
async function request(o,file){
  let r,reply
  try{
    const headers={'X-Panel':key}
    if(file) headers['X-Options']=encodeURIComponent(JSON.stringify(o))
    else headers['Content-Type']='application/json'
    const signal=o.op==='analysis-status'&&typeof AbortSignal.timeout==='function'?AbortSignal.timeout(8000):undefined
    r=await fetch(file?'/import':'/api',{method:'POST',headers,body:file||JSON.stringify(o),cache:'no-store',credentials:'omit',signal})
    reply=await r.json()
  }catch{const e=Error('无法连接本机工作台，请尝试刷新。');e.network=true;throw e}
  if(!reply.ok&&reply.error==='没有这个操作。'&&['analysis-start','analysis-status'].includes(o.op)){
    throw Error('这是更新前打开的工作台。请从桌宠或 Alice 重新打开一次。')
  }
  if(!reply.ok)throw Error(reply.error||'操作未完成')
  return reply
}
async function work(label,fn){
  if(pending)return
  pending=true
  visible('toast',false)
  document.querySelector('#busy span').textContent=label
  visible('busy',true)
  document.querySelector('main').inert=true
  text('error','')
  $('submit').disabled=true
  text('submit','正在导入…')
  try{await fn()}catch(e){if($('dialog').open)text('error',e.message);else notify(e.message,true)}
  finally{
    document.querySelector('main').inert=false
    visible('busy',false);pending=false;$('submit').disabled=false;text('submit','导入并核对记录')
  }
}
function emptySearch(){
  $('messages').replaceChildren()
  text('matches','查找所选日期内的关键词。展示前 5 处匹配及前后各 3 条消息。')
}
function tab(report){
  visible('reportPanel',report);visible('searchPanel',!report)
  $('reports').classList.toggle('on',report);$('lookup').classList.toggle('on',!report)
  $('reports').setAttribute('aria-pressed',String(report))
  $('lookup').setAttribute('aria-pressed',String(!report))
  text('guide',report?(current?.history.length?'日记已经翻开啦！想找回那天的话，就点「原文回查」吧。':'存档读取成功！要把这段冒险写进报告里吗？'):'爱丽丝装备了放大镜！Sensei，还记得那天说过的哪个词吗？')
}
function timeRange(n){
  const last=new Date(current.end+'T00:00:00Z')
  if(n)last.setUTCDate(last.getUTCDate()-n+1)
  const date=last.toISOString().slice(0,10)
  $('since').value=n&&date>current.start?date:current.start
  $('until').value=current.end
  for(const b of $('ranges').children)b.classList.toggle('on',Number(b.dataset.days)===n)
  emptySearch()
}
function scope(){
  const since=$('since').value,until=$('until').value
  if(!since||!until||since>until)throw Error('请检查起止日期。')
  if(since<current.start||until>current.end)throw Error('所选日期超出了本地记录范围。')
  return {id:current.id,digest:current.digest,since,until}
}
async function view(){
  const rid=$('history').value
  $('preview').removeAttribute('srcdoc')
  $('openReport').disabled=true
  if(!rid)return
  const h=current.history.find(x=>x.rid===rid)
  const r=await request({op:'report',id:current.id,rid})
  $('preview').srcdoc=r.html
  $('openReport').disabled=false
  text('versionHint',(h.parentDigest!==current.digest?'旧版 · ':'')+fmt(h.total)+' 条')
  $('versionHint').title='生成于 '+h.created.slice(0,19).replace('T',' ')
}
async function select(item,rid){
  current=item
  for(const btn of $('list').children)btn.classList.toggle('on',btn.dataset.id===item.id)
  text('origin',source[item.source]||'本地导出')
  text('name',item.name)
  text('total',fmt(item.total)+' 条')
  text('coverage',item.start+' 至 '+item.endTime)
  $('coverage').title=(item.source==='wechat-local'?'本机微信 · 上次读取 '+item.readTime:item.source==='sqlite-export'?'仅含此副本保存的聊天。':'仅含已导入的聊天。')+(item.quality?.excluded_system?'已排除 '+fmt(item.quality.excluded_system)+' 条系统记录。':'')
  visible('syncWx',['wechat-local','sqlite-export'].includes(item.source))
  text('syncWx',item.source==='wechat-local'?'同步此人':'读取最新')
  for(const id of ['since','until']){$(id).min=item.start;$(id).max=item.end}
  timeRange(0);tab(true);$('keyword').value=''
  const hist=$('history')
  hist.replaceChildren()
  visible('noReport',!item.history.length)
  visible('results',item.history.length>0)
  for(const h of item.history){
    const o=node('option',(h.agent?'解读':'统计')+' '+h.start.slice(5)+' 至 '+h.end.slice(5)+' · '+h.created.slice(11,19))
    o.title=h.start+' 至 '+h.end+'，生成于 '+h.created.slice(0,19).replace('T',' ')
    o.value=h.rid;hist.append(o)
  }
  if(rid&&item.history.some(h=>h.rid===rid))hist.value=rid
  if(item.history.length)await view()
}
async function refresh(id,rid){
  const listing=await request({op:'list'})
  items=listing.items;agents=listing.agents||[];entryMode=listing.entry
  $('list').replaceChildren();text('count',items.length+' 人')
  for(const item of items){
    const b=node('button','')
    b.dataset.id=item.id
    const variant=items.filter(x=>x.name===item.name).length>1?' #'+item.id.slice(0,5):''
    b.append(node('b',item.name+variant),node('span',fmt(item.total)+' 条  ·  '+item.end),node('span',source[item.source]||'本地导出'))
    b.title=item.name+' · '+(source[item.source]||'本地导出')+variant
    b.onclick=()=>work('读取档案',()=>select(item))
    $('list').append(b)
  }
  visible('onboard',!items.length);visible('workspace',items.length>0)
  if(items.length)await select(items.find(it=>it.id===id)||items[0],rid)
}
function startImport(){
  $('upload').reset();chosen=null;text('filename','点击选择或拖入聊天文件');text('error','')
  $('dialog').showModal()
}
function choose(file){
  if(!file)return
  chosen=file;text('filename',file.name);text('error','')
  $('format').value=/\.(md|markdown|txt)$/i.test(file.name)?'md':'auto'
}
$('new').onclick=$('first').onclick=startImport
$('file').onchange=()=>choose($('file').files[0])
$('cancel').onclick=()=>{if(!pending)$('dialog').close()}
$('dialog').oncancel=e=>{if(pending)e.preventDefault()}
$('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('over')}
$('drop').ondragleave=()=>$('drop').classList.remove('over')
$('drop').ondrop=e=>{e.preventDefault();$('drop').classList.remove('over');choose(e.dataTransfer.files[0])}
$('upload').onsubmit=e=>{
  e.preventDefault()
  work('导入并核对记录',async()=>{
    if(!chosen)throw Error('请选择一个聊天文件。')
    if(!/\.(md|markdown|txt|json)$/i.test(chosen.name))throw Error('支持 JSON、Markdown 和 TXT。')
    if(chosen.size>128*1024**2)throw Error('文件大于 128 MiB。')
    const v=await request({format:$('format').value,name:$('contact').value,me:$('me').value,contactId:$('cid').value},chosen)
    $('dialog').close();chosen=null
    await refresh(v.item.id)
    notify('新增 '+fmt(v.import.added)+' 条，重复 '+fmt(v.import.duplicates)+' 条，补充转写 '+fmt(v.import.updated)+' 条。')
  })
}
for(const b of $('ranges').children)b.onclick=()=>timeRange(Number(b.dataset.days))
for(const id of ['since','until'])$(id).onchange=()=>{for(const b of $('ranges').children)b.classList.remove('on');emptySearch()}
$('reports').onclick=()=>tab(true)
$('lookup').onclick=()=>{tab(false);$('keyword').focus()}
$('analyze').onclick=()=>work('正在统计消息、校验范围并生成报告…',async()=>{
  const s=scope(),v=await trackAnalysis({mode:'archive',method:'local',spec:s})
  await refresh(current.id,v.rid)
  $('since').value=s.since;$('until').value=s.until
  if(s.since!==current.start||s.until!==current.end)for(const b of $('ranges').children)b.classList.remove('on')
  notify('邦邦咔邦！Sensei，'+fmt(v.total)+' 条消息整理好啦！')
  $('reportPanel').scrollIntoView({block:'start',behavior:'smooth'})
})
$('history').onchange=()=>work('读取历史报告',view)
$('openReport').onclick=()=>{
  const html=$('preview').srcdoc
  if(!html)return
  const reportURL=URL.createObjectURL(new Blob([html],{type:'text/html;charset=utf-8'}))
  window.open(reportURL,'_blank','noopener,noreferrer')
  setTimeout(()=>URL.revokeObjectURL(reportURL),60000)
}
$('directory').onclick=()=>work('打开报告目录',()=>request({op:'folder',id:current.id,rid:$('history').value}))
$('attach').onclick=()=>$('analysisFile').click()
$('analysisFile').onchange=()=>work('正在校验引用和数据摘要…',async()=>{
  const file=$('analysisFile').files[0];$('analysisFile').value=''
  if(!file)return
  if(file.size>2*1024**2)throw Error('解读文件需小于 2 MiB。')
  let analysis
  try{analysis=JSON.parse(await file.text())}catch{throw Error('请选择合规的 analysis.json 文件。')}
  if(analysis?.schema_version!=='2.1')throw Error('需要带证据的 2.1 版 analysis.json。')
  const v=await trackAnalysis({mode:'attach',spec:{id:current.id,rid:$('history').value,analysis}})
  await refresh(current.id,v.rid);notify('引用已核对，已生成带解读的新报告。')
})
$('search').onsubmit=e=>{
  e.preventDefault()
  work('正在检索所选日期内的原话…',async()=>{
    const keyword=$('keyword').value.trim()
    if(!keyword)throw Error('请输入关键词。')
    emptySearch()
    const v=await request({op:'query',...scope(),keyword})
    text('matches','匹配 '+fmt(v.matches)+' 条，显示 '+v.messages.filter(m=>m.anchor).length+' 处及相邻消息。'+(v.truncated?'结果已按长度和条数限制截取。':''))
    let prev=''
    for(const msg of v.messages){
      if(prev&&msg.time.slice(0,10)!==prev)$('messages').append(node('hr',''))
      const row=node('article','',msg.sender+(msg.anchor?' hit':''))
      row.append(node('small',(msg.sender==='me'?'我':'对方')+'　'+msg.time),document.createTextNode(msg.text))
      $('messages').append(row);prev=msg.time.slice(0,10)
    }
  })
}
function wxMessage(t,error=false){
  text('wxStatus',t);$('wxStatus').classList.toggle('failed',error)
}
function wxSelect(row,button){
  wxPerson=row
  for(const b of $('wxNames').children){b.setAttribute('aria-pressed',String(button===b))}
  text('wxPerson',row.name)
  text('wxScope',wxMode==='agent'?$('since').value+' 至 '+$('until').value:'本机单聊 · 全部可读记录')
  $('wxGo').disabled=false
  wxMessage('')
}
function wxLabel(){
  const a=$('wxAgent').value
  const labels={codex:'Codex CLI · Alice 模型服务',agy:'Gemini · agy CLI',current:'发起本次任务的 Agent'}
  const using=labels[a]
  if(wxMode==='retry'){
    text('dataHint','只使用上次统计和最多 640 条样本，不重新读取微信。点击后会再次交给'+using+'，可能由云端处理。')
    text('wxGo','只重试 AI 评分')
    return
  }
  text('dataHint',using?'选中后将把统计和最多 640 条抽样对话交给'+using+'，可能由云端处理。样本可能包含隐私，报告内可展开原话。':'全程本机处理。只读微信，不会发送消息。原始档案和统计报告保存在本机数据目录。')
  text('wxGo',wxMode==='agent'?'交给 Agent 分析':using?'读取并交给 Agent 分析':'读取并生成统计报告')
}
function lockPicker(state){
  for(const sel of ['#wxAgent','#wxClose','#wxStats','#wxGo','#wxKeyword','#wxFind button','#wxFull','#wxNames button']){
    for(const b of document.querySelectorAll(sel))b.disabled=state
  }
  $('wxGo').disabled=state||!wxPerson
}
async function wxSearch(){
  if(pending)return
  pending=true;wxPerson=null;wxTerm=$('wxKeyword').value.trim()
  $('wxNames').replaceChildren();text('wxPerson','等待选择');text('wxNumber','')
  lockPicker(true);wxMessage('正在读取本机联系人…')
  try{
    const {contacts}=await request({op:'wx-list',keyword:wxTerm})
    text('wxCaption',wxTerm?'搜索结果':'最近单聊');text('wxNumber',contacts.length+' 人')
    for(const c of contacts){
      const b=node('button','');b.type='button'
      b.append(node('span',Array.from(c.name)[0]||'☆'),node('b',c.name),node('small','· '+c.key.slice(0,5)))
      b.title=c.name+' · 本地编号 '+c.key.slice(0,5)
      b.onclick=()=>wxSelect(c,b);$('wxNames').append(b)
    }
    wxMessage(contacts.length?'':'没有匹配的单聊。请尝试备注或昵称。')
  }catch(e){wxMessage(e.message,true)}
  finally{pending=false;lockPicker(false)}
}
function wxOpen(mode){
  if(pending)return
  wxMode=mode;wxPerson=null;wxTerm='';wxMessage('')
  scoreSpec=null;visible('wxStats',false);$('wxPicker').classList.remove('retry')
  $('wxKeyword').value='';$('wxFull').checked=false
  $('wxPicker').classList.toggle('compact',mode!=='choose')
  visible('chooseContact',mode==='choose')
  visible('wxReread',mode!=='agent')
  text('wxTitle',mode==='choose'?'Sensei，今天想分析谁？':mode==='sync'?'读取最新的微信记录':'爱丽丝的 AI 分析')
  const names={local:'仅本机统计',codex:'Codex · 由 Alice 接入',agy:'Gemini 4 Neon · agy',current:'当前对话里的 Agent'}
  const methods=[...(entryMode==='skill'?['current']:[]),...(mode==='agent'?[]:['local']),...agents]
  if(!methods.length){
    notify('还没有配置 Agent。可在 runtime.json 中配置 Codex 或 agy，或先点「生成报告」查看本机统计。',true)
    wxMode=''
    return
  }
  $('wxAgent').replaceChildren(...methods.map(m=>{const x=node('option',names[m]);x.value=m;return x}))
  if(mode==='choose'&&['codex','agy'].includes(entryMode)&&agents.includes(entryMode))$('wxAgent').value=entryMode
  $('wxGo').disabled=true;wxLabel()
  if(mode!=='choose')wxSelect(current)
  $('wxPicker').showModal()
  if(mode==='choose')wxSearch()
}
function offerRetry(error){
  const r=error.report
  if(!r||!current||r.id!==current.id||!['codex','agy'].includes(error.method)||!agents.includes(error.method))return false
  const h=current.history.find(item=>item.rid===r.rid&&!item.agent)
  if(!h||h.parentDigest!==current.digest||r.start!==h.start||r.end!==h.end)return false
  scoreSpec={id:r.id,rid:r.rid,digest:h.parentDigest,since:h.start,until:h.end}
  wxMode='retry';wxPerson=current
  const picker=$('wxPicker')
  picker.classList.add('compact','retry')
  visible('chooseContact',false);visible('wxReread',false);visible('wxStats',true)
  text('wxTitle','AI 评分未完成')
  text('wxPerson',current.name)
  text('wxScope',h.start+' 至 '+h.end+' · 已保存 '+fmt(h.total)+' 条')
  $('wxAgent').replaceChildren(...agents.map(method=>{
    const opt=node('option',method==='codex'?'Codex · 由 Alice 接入':'Gemini 4 Neon · agy')
    opt.value=method;return opt
  }))
  $('wxAgent').value=error.method
  wxLabel();wxMessage(error.message,true)
  if(!picker.open)picker.showModal()
  picker.scrollTop=0
  return true
}
const runKey='alice-report-task'
const normalTitle=document.title
let completedInBackground=false
document.addEventListener('visibilitychange',()=>{
  if(!document.hidden&&completedInBackground){
    completedInBackground=false
    document.title=normalTitle
  }
})
const sleepUntilStatus=ms=>new Promise(resolve=>setTimeout(resolve,ms))
function remainingTime(seconds){
  let n=Math.max(1,Math.ceil(Number(seconds)||1))
  if(n<5)return '不到 5 秒'
  if(n<60)return n+' 秒'
  if(n>=120)n=Math.ceil(n/5)*5
  return Math.floor(n/60)+' 分'+(n%60?' '+n%60+' 秒':'')
}
function showTracking(host){
  completedInBackground=false
  document.title='准备分析 · 军师爱丽丝'
  const card=$('runCard')
  card.classList.remove('docked','folded')
  visible('runFold',false)
  host.classList.add('tracking')
  host.append(card);card.hidden=false
  host.scrollTop=0
  text('runTag','AL-1S　/　分析任务')
  text('runTitle','爱丽丝正在准备分析')
  text('runEstimateLabel','预计还需');text('runEta','估算中…')
  text('runPct','0%');$('runBar').setAttribute('aria-valuenow','0')
  $('runBar').setAttribute('aria-valuetext','准备分析')
  $('runFill').style.width='0%';$('runSteps').replaceChildren()
  text('runCount','正在核对记录范围');text('runFinish','')
  text('runNotice','已完成的步骤会在这里打勾。')
}
function hideTracking(){
  if(!completedInBackground)document.title=normalTitle
  visible('runCard',false)
  for(const el of [$('wxPicker'),$('busy')])el.classList.remove('tracking')
  $('runCard').classList.remove('docked','folded')
  document.body.append($('runCard'))
  visible('runFold',false)
}
function displayProgress(s){
  const done=s.state==='done'
  const pct=done?100:Math.min(99,Math.max(0,s.percent))
  const first=s.phase==='pages'&&!s.expected
  const title=s.title
  if($('runTitle').textContent!==title)text('runTitle',title)
  text('runTag','AL-1S　/　'+(done?'报告完成':'第 '+(s.step+1)+' 步 · 共 '+s.steps.length+' 步'))
  const eta=remainingTime(s.seconds)
  text('runEstimateLabel',done?'任务状态':s.slow?'超出预估':'预计还需')
  text('runEta',done?'完成':s.slow?'重新估算中':eta)
  completedInBackground=done&&document.hidden
  document.title=done?'报告已完成 · 军师爱丽丝':pct+'% · '+(s.slow?'超出预估':(s.seconds<5?'':'约 ')+eta)+' · 军师爱丽丝'
  text('runPct',pct+'%')
  $('runBar').setAttribute('aria-valuenow',String(pct))
  $('runBar').setAttribute('aria-valuetext',title+'，预估进度 '+pct+'%')
  $('runFill').style.width=pct+'%'
  const cells=s.steps.map((v,n)=>{
    const el=node('span','',n<s.step||done?'done':n===s.step?'here':'')
    el.append(node('i',n<s.step||done?'✓':String(n+1)),document.createTextNode(v))
    if(n===s.step&&!done)el.setAttribute('aria-current','step')
    return el
  })
  $('runSteps').replaceChildren(...cells)
  let count='正在核对记录范围'
  if(s.read&&['pages','merge'].includes(s.phase)){
    count='已读取 '+fmt(s.read)+' 条'+(s.batches?' · '+fmt(s.batches)+' 批':'')
  }else if(s.rows)count='共 '+fmt(s.rows)+' 条消息'
  if(s.samples)count+=' · 抽样 '+fmt(s.samples)+' 条'
  text('runCount',count)
  const end=new Date(Date.now()+1000*s.seconds)
  const at=end.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})
  text('runFinish',done?'正在打开报告':s.slow?'任务仍在继续':'约 '+at+' 完成')
  let info=s.trained?'按本机以往处理速度估算，完成时间会随任务调整。':'进度和用时为估算值，会随处理速度调整。'
  if(first)info='微信未提供总条数，读到下一批时会更新预估。'
  if(s.phase==='pages'&&s.expected)info='按上次的 '+fmt(s.expected)+' 条记录和本次读取速度估算。'
  if(s.phase==='model')info=s.retry?'上次结果未通过证据校验，正在请同一 Agent 重试。':'模型响应时间会有波动，收到回答后还会核对原话。'
  if(s.state==='waiting')info='本机统计已完成，等待当前对话里的 Agent 返回评分。'
  if(s.slow)info=s.phase==='model'?'正在等 Agent 返回结果，收到后会自动核对原话。':'正在等待当前步骤返回，完成后会更新剩余时间。'
  if(done)info='邦邦咔邦！Sensei，报告已经保存好啦。'
  text('runNotice',info)
}
function dockTracking(){
  const card=$('runCard')
  document.body.append(card)
  for(const el of [$('wxPicker'),$('busy')])el.classList.remove('tracking')
  card.classList.add('docked','folded');visible('runFold',true)
  text('runFold','详情');$('runFold').setAttribute('aria-expanded','false')
}
$('runFold').onclick=()=>{
  const small=$('runCard').classList.toggle('folded')
  $('runFold').setAttribute('aria-expanded',String(!small));text('runFold',small?'详情':'收起')
}
async function statusFor(ticket){
  let result
  for(let attempt=0;attempt<4;attempt++){
    try{return await request({op:'analysis-status',ticket})}
    catch(e){
      if(!e.network)throw e
      result=e;text('runNotice','正在重新连接本机工作台…')
      text('runEstimateLabel','任务状态');text('runEta','重新连接中')
      text('runFinish','进度暂未更新');document.title='正在重新连接 · 军师爱丽丝'
      await sleepUntilStatus(750*(attempt+1))
    }
  }
  throw result
}
function waitForConversation(ticket){
  agentPoll=ticket
  const repeat=async()=>{
    if(agentPoll!==ticket)return
    if(pending)return setTimeout(repeat,900)
    try{
      const s=await statusFor(ticket)
      if(s.state==='failed')throw Error(s.error)
      displayProgress(s)
      if(s.state!=='done')return setTimeout(repeat,1450)
      await sleepUntilStatus(340)
      agentPoll=null;sessionStorage.removeItem(runKey);hideTracking()
      await work('加载 Agent 报告…',()=>refresh(s.report.id,s.report.rid))
      notify('邦邦咔邦！Sensei，Agent 的评分和原话都核对好啦！')
    }catch(e){
      agentPoll=null
      if(!e.network)sessionStorage.removeItem(runKey)
      hideTracking();notify(e.message,true)
    }
  }
  setTimeout(repeat,1100)
}
async function trackAnalysis(payload,host=$('busy'),resume=''){
  if(agentPoll)throw Error('当前 Agent 仍在完成报告，请等待右下角任务结束。')
  const ticket=resume||Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('')
  let keep=false
  sessionStorage.setItem(runKey,ticket)
  showTracking(host)
  try{
    let s
    if(!resume){
      try{s=await request({op:'analysis-start',ticket,...payload})}
      catch(e){if(!e.network)throw e}
    }
    if(!s)s=await statusFor(ticket)
    while(true){
      if(s.state==='failed'){
        const problem=Error(s.error);problem.report=s.report;problem.method=s.method;throw problem
      }
      displayProgress(s)
      if(s.state==='waiting'){
        keep=true;dockTracking();waitForConversation(ticket)
        return {...s.report,waiting:true}
      }
      if(s.state==='done'){
        await sleepUntilStatus(360)
        return s.report
      }
      await sleepUntilStatus(s.phase==='model'?930:s.seconds<=10?360:720)
      s=await statusFor(ticket)
    }
  }catch(e){
    if(e.network)keep='network'
    throw e
  }finally{
    if(!keep)sessionStorage.removeItem(runKey)
    if(keep!==true)hideTracking()
  }
}
$('wxGo').onclick=async()=>{
  if(!wxPerson||pending)return
  const method=$('wxAgent').value
  pending=true;lockPicker(true);wxMessage('')
  try{
    const mode=wxMode==='retry'?'score':wxMode==='agent'?'archive':'wechat'
    const spec=mode==='score'?scoreSpec:mode==='archive'?scope():{...(wxMode==='sync'?{id:current.id}:{keyword:wxTerm,key:wxPerson.key}),full:$('wxFull').checked}
    const report=await trackAnalysis({method,spec,mode,approved:method!=='local',fromSkill:entryMode==='skill'},$('wxPicker'))
    $('wxPicker').close()
    await refresh(report.id,report.rid)
    if(!report.waiting)notify('邦邦咔邦！Sensei，'+fmt(report.total)+' 条消息整理好啦！')
  }catch(e){
    if(e.report){
      try{await refresh(e.report.id,e.report.rid)}catch{wxMessage(e.message+' 可从历史报告查看统计。',true);return}
      if(!offerRetry(e))wxMessage(e.message+' 关闭此窗口即可查看统计。',true)
    }
    else wxMessage(e.message,true)
  }finally{pending=false;lockPicker(false)}
}
$('wxFind').onsubmit=e=>{e.preventDefault();wxSearch()}
$('wxAgent').onchange=wxLabel
function cancelChoice(){
  if(pending)return
  if(entryMode==='skill'){request({op:'agent-cancel'}).catch(()=>{});entryMode='panel'}
  $('wxPicker').close()
}
$('wxClose').onclick=cancelChoice
$('wxStats').onclick=cancelChoice
$('wxPicker').oncancel=e=>{e.preventDefault();cancelChoice()}
$('connectWx').onclick=()=>wxOpen('choose')
$('syncWx').onclick=()=>wxOpen('sync')
$('askAI').onclick=()=>wxOpen('agent')
$('pet').onclick=()=>work('召唤小爱丽丝',async()=>{await request({op:'pet'});notify('回到 Agent 窗口，单击小爱丽丝即可打开功能栏和用量面板。')})
$('quit').onclick=async()=>{
  try{await request({op:'close'})}catch{}
  sessionStorage.removeItem('panel-key')
  document.body.replaceChildren(node('div','工作台已关闭。你可以关闭此页，或从 Alice 再次打开。','paper'))
}
if(location.protocol==='file:'){
  visible('onboard',true)
  document.querySelector('#onboard h1').textContent='从 Alice 打开工作台'
  document.querySelector('.onboard-desc').textContent='在 THZH Alice 的插件中心重扫外部插件，然后点击「军师爱丽丝」卡片上的「打开分析工作台」。'
  document.querySelector('.sidebar').hidden=true
  document.querySelector('main').style.display='block'
  document.querySelector('.app-shell').style.gridTemplateColumns='minmax(0,1fr)'
  document.querySelector('.onboard-sample-col').hidden=true
  document.querySelector('.onboard-cta-row').hidden=true
  visible('quit',false);visible('first',false)
}else{
  const resume=sessionStorage.getItem(runKey)
  work('读取本机档案…',async()=>{
    if(!resume){await refresh();return}
    try{
      const report=await trackAnalysis(null,$('busy'),resume)
      await refresh(report.id,report.rid)
      if(!report.waiting)notify('报告已生成。')
    }catch(e){
      await refresh(e.report?.id,e.report?.rid).catch(()=>{})
      if(offerRetry(e)){lockPicker(false);return}
      throw e
    }
  }).then(()=>{if(!resume&&['wechat','skill','codex','agy'].includes(entryMode))wxOpen('choose')})
}
