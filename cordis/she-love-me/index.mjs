/**
 * 军师爱丽丝 • THZH Alice 22 / AL-1S Cordis
 * 没有代理拦截器。只有用户明确打开面板或调用服务时才启动 Python。
 */
import { spawn } from 'node:child_process'
import { readFileSync, existsSync, mkdirSync } from 'node:fs'
import { dirname, join, isAbsolute } from 'node:path'
import { fileURLToPath } from 'node:url'

const base = dirname(fileURLToPath(import.meta.url))
const name = 'she-love-me'
const version = '1.3.3'

export function runtime() {
  const file = join(base, 'runtime.json')
  const config = JSON.parse(readFileSync(file, 'utf8').replace(/^\uFEFF/, ''))
  for (const k of ['python','data','work']) {
    if (!config[k] || !isAbsolute(config[k])) throw Error('请先配置 runtime.json 中的 ' + k)
  }
  if (!existsSync(config.python)) throw Error('未找到 Python，请检查 runtime.json 中的安装路径')
  // The isolated integration harness never points at a live archive.
  const test = process.env.SHE_LOVE_ME_TEST_ROOT
  if (test && isAbsolute(test)) {
    config.data = join(test, 'data')
    config.work = join(test, 'work')
  }
  return config
}

export function makeService(cfg = runtime()) {
  let disposed = false, panel = null
  const tasks = new Set()
  function start(mode,view='panel') {
    if (disposed) throw Error('插件已停用')
    mkdirSync(cfg.work, { recursive: true })
    const env = {}
    for (const k of ['SystemRoot','SYSTEMROOT','WINDIR','COMSPEC','USERPROFILE','LOCALAPPDATA','APPDATA','PATH','PATHEXT','PROGRAMFILES','PROGRAMFILES(X86)','LANG','SystemDrive','HOMEDRIVE','HOMEPATH']) {
      if (process.env[k]) env[k]=process.env[k]
    }
    for (const k of ['HTTP_PROXY','HTTPS_PROXY','NO_PROXY','ALL_PROXY','SSL_CERT_DIR','SSL_CERT_FILE','USERDOMAIN',
      'USERNAME','COMPUTERNAME','ProgramData','PUBLIC','OS','NUMBER_OF_PROCESSORS','PROCESSOR_ARCHITECTURE']) {
      if(process.env[k])env[k]=process.env[k]
    }
    Object.assign(env, { TEMP: cfg.work, TMP: cfg.work, TMPDIR: cfg.work,
      XDG_CACHE_HOME: join(cfg.work, 'cache'), PYTHONIOENCODING: 'utf-8',
      SLM_DATA:cfg.data, SLM_WORK:cfg.work, SLM_VIEW:view==='wechat'?'wechat':'panel' })
    if (process.env.SHE_LOVE_ME_TEST_ROOT && process.env.SHE_LOVE_ME_SUPPRESS_BROWSER==='1') {
      env.SLM_TEST=process.env.SHE_LOVE_ME_TEST_ROOT
    }
    const p=spawn(cfg.python, ['-I','-B','-X','utf8',join(base,'main.py'),mode],
      {cwd:base,env,windowsHide:true,shell:false,stdio:['pipe','pipe','pipe']})
    tasks.add(p)
    p.once('close',()=>{tasks.delete(p); if (panel===p) panel=null})
    p.stdin.on('error',()=>{})
    p.stderr.resume()  // never forward private messages or tracebacks into Alice logs
    return p
  }
  function rpc(op, args={}) {
    return new Promise((resolve,reject)=>{
      const p=start('rpc')
      let raw=''
      const deadline=setTimeout(()=>{p.kill();reject(Error('处理超时，请检查记录大小'))},600000)
      deadline.unref?.()
      p.stdout.setEncoding('utf8')
      p.stdout.on('data',chunk=>{raw+=chunk})
      p.once('error',e=>{clearTimeout(deadline);reject(e)})
      p.once('close',()=>{
        clearTimeout(deadline)
        let reply
        try { reply=JSON.parse(raw.trim()) } catch {reject(Error('分析进程未能正常返回'));return}
        if(reply.ok) resolve(reply)
        else reject(Error(reply.error||'分析失败'))
      })
      p.stdin.end(JSON.stringify({...args,op})+'\n','utf8')
    })
  }
  function open(view='panel'){
    if(disposed) throw Error('插件已停用')
    if(panel && !panel.killed && panel.exitCode===null) {
      panel.stdin.write(view==='wechat'?'wechat\n':'open\n')
      return
    }
    panel=start('panel',view)
    panel.once('error',()=>{panel=null})
    panel.stdout.resume()
  }
  function dispose(){
    disposed=true
    for (const p of tasks) {
      if(p===panel) p.stdin.end('close\n')
      else if(!p.stdin.writableEnded) p.stdin.end()
    }
    // An in-progress atomic import or report is allowed to finish.
    panel=null
  }
  const service=Object.freeze({
    list:()=>rpc('list'), importFile:args=>rpc('import',args), importSnapshot:args=>rpc('snapshot',args),
    wechatContacts:(keyword='')=>rpc('wx-list',{keyword}),
    wechatSync:args=>rpc('wx-sync',args),
    command:cmd=>{if(cmd==='/alice-chat'){open('wechat');return true}return false},
    analyze:args=>rpc('analyze',args), query:args=>rpc('query',args),
    attach:args=>rpc('attach',args), open, version,
  })
  return {service,dispose}
}

export function apply(ctx) {
  const {service,dispose}=makeService()
  ctx.onDispose(dispose)
  ctx.provide('sheLoveMe',service)
  const ui=ctx.ui || ctx.get?.('ui')
  ctx.effect(()=>ui.registerCard({
    owner:name,id:name+'.panel',title:'军师爱丽丝 · 聊天分析',order:7,
    subtitle:'选一段微信单聊，读取本机记录，生成统计或带引用和评分的 AI 报告。也支持导入聊天文件。',
    badge:'本机处理',badgeTone:'ok',
    fields:[
      {label:'支持的记录',value:'本机微信直读 · 微信 / QQ 导出文件'},
      {label:'统计和报告',value:'全量或按日期 · 原文回查 · 离线 HTML',tone:'accent'}
    ],
    actions:[{id:'open',label:'打开分析工作台',method:'POST',endpoint:'/__alice/plugins/'+name+'/reload'}]
  }))
  if (ui.registerCommand) ctx.effect(()=>ui.registerCommand({
    id:name+'.armory',owner:name,title:'军师爱丽丝 · 聊天分析',subtitle:'在插件中心打开分析工作台',tab:'armory'
  }))
  // Alice 22 declarative cards can only invoke host endpoints. The post-reload
  // event occurs after the new fiber is bound. No proxy middleware or route patch.
  ctx.on('kernel:changed', e=>{
    if(e?.reason==='plugin:reload:'+name) service.open()
  })
}
export default {
  name,displayName:'军师爱丽丝',version,category:'external',
  description:'分析本地单聊记录，生成可回查的互动报告。下方「打开分析工作台」或热重载均可启动。',
  inject:['ui'],provides:['sheLoveMe'],apply
}
