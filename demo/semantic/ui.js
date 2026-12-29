const $ = id => document.getElementById(id)
const video = $('video')
let bank=[],scene, scenes, objectURL, busy=false, sampling=false, epoch=0, trace=[], archived=false
let lastTime=-1, online=false
const stamp=t=>Number(t).toFixed(2)+' s'
const node=(tag,text='',cls='')=>{
  const e=document.createElement(tag)
  e.textContent=text
  e.className=cls
  return e
}
function notice(text){$('notice').textContent=text}
function lock(value){
  busy=value
  $('scenes').inert=value
  for(const id of ['policy','file','deep','question']) $(id).disabled=value
  $('full').disabled=$('now').disabled=value || !online || !video.duration
  $('reproduce').disabled=value || !scene?.category || !video.duration
  $('export').disabled=value || !trace.some(e=>e.stage==='final')
  $('sampleQuestion').disabled=value || !video.duration
  $('review').disabled=value || !video.duration || !$('sampleQuestion').value
  video.controls=!value
}
function clear(){
  epoch++
  lastTime=-1
  archived=false
  trace=[]
  $('mode').textContent=''
  $('bars').replaceChildren()
  $('counter').textContent=''
  $('frames').replaceChildren()
  $('groups').replaceChildren()
  $('score').textContent='播放时逐步选帧，点击柱形可查看各项得分。'
  $('trace').replaceChildren(node('p','提问后，这里会依次显示输入画面、初始回答、原子事实、独立核验和回看结论。','empty'))
  notice('')
  lock(false)
}
function load(item,file){
  video.pause()
  clear()
  if(objectURL) URL.revokeObjectURL(objectURL)
  scene=item
  objectURL=file?URL.createObjectURL(file):null
  $('title').textContent=item.title
  $('examples').hidden=!item.category
  $('sampleQuestion').replaceChildren(new Option('选择实验题与提问时刻',''))
  for(const q of bank.filter(x=>x.scene===item.id)){
    $('sampleQuestion').add(new Option(q.id+' · '+q.end+'s · '+q.question,q.id))
  }
  $('question').value=item.question
  for(const el of $('scenes').children) el.classList.toggle('active',el.dataset.id===item.id)
  video.src=objectURL || 'clips/'+item.id+'.mp4'
  lock(false)
}
function gallery(box,frames){
  box.replaceChildren()
  for(const f of frames){
    const fig=node('figure')
    const img=new Image()
    img.src=f.image
    const text=stamp(f.t)+(f.crop?' · 局部':f.reason?' · '+f.reason:'')
    img.alt=text
    img.tabIndex=0
    img.onclick=()=>{
      $('large').src=f.image
      $('caption').textContent=text+(f.crop?'　裁剪区域 [x, y, 宽, 高] = '+f.crop.join(', '):'')
      $('dialog').showModal()
    }
    img.onkeydown=e=>{if(e.key==='Enter') img.click()}
    fig.append(img,node('figcaption',text))
    box.append(fig)
  }
}
$('close').onclick=()=>$('dialog').close()
function showMemory(m){
  const chosen=m.rows.filter(r=>r.reason)
  $('counter').textContent=chosen.length+' / '+m.rows.length+' 帧 · '+m.events.length+' 段'
  $('bars').replaceChildren()
  const items=document.createDocumentFragment()
  function highlight(r,b){
    $('bars').querySelector('.selected')?.classList.remove('selected')
    b.classList.add('selected')
    $('score').textContent=stamp(r.t)+' · '+(r.reason||'跳过')+'　综合 '+r.score.toFixed(2)+'　'+
      r.parts.map((x,i)=>['语义 ','新颖 ','局部 ','时间 '][i]+x.toFixed(2)).join('　')
  }
  for(const r of m.rows){
    const b=node('button','',r.reason?'key':'')
    b.title=stamp(r.t)+' · '+(r.reason||'跳过')
    b.setAttribute('aria-label',b.title)
    const fill=node('i')
    fill.style.height=(r.score*100)+'%'
    b.append(fill)
    b.onclick=()=>highlight(r,b)
    items.append(b)
  }
  $('bars').append(items)
  highlight(m.rows.at(-1),$('bars').lastChild)
  gallery($('frames'),chosen)
  $('groups').replaceChildren(node('p','原始视频可回看至 '+stamp(m.t)+'　·　'+chosen.length+' 张关键帧　·　'+m.events.length+' 个视觉片段'))
  for(const [k,event] of m.events.entries()){
    const line=node('p','片段 '+(k+1)+'　'+stamp(event.start)+' – '+stamp(event.end)+'　'+event.ids.length+' 帧')
    $('groups').append(line)
  }
}
async function post(path,data){
  const r=await fetch('/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
  if(!r.ok) throw Error((await r.json()).error||'本地服务不可用')
  return r
}
async function sample(){
  if(busy || sampling || archived || !scene || !video.duration) return
  if(Math.abs(lastTime-video.currentTime)<.37 && video.currentTime>=lastTime && !video.ended) return
  const ticket=epoch
  const t=video.currentTime
  sampling=true
  try{
    const m=await (await post('sample',{id:scene.id,time:t,policy:$('policy').value})).json()
    if(ticket===epoch && !busy && !archived){
      lastTime=t
      showMemory(m)
    }
  }catch(err){if(ticket===epoch) notice(err.message)}
  finally{sampling=false}
}
video.onloadeddata=()=>{lock(busy);sample()}
video.onerror=()=>notice('浏览器无法解码这个文件，请使用 H.264 MP4。')
video.ontimeupdate=()=>{
  $('clock').textContent=stamp(video.currentTime)+' / '+stamp(video.duration||0)
  if(!video.paused) sample()
}
video.onplay=()=>{
  if(busy){video.pause();return}
  if(archived){clear();sample()}
}
video.onseeked=()=>{
  if(!busy && archived && Math.abs((trace[0]?.time||0)-video.currentTime)>.2) clear()
  sample()
}
video.onended=sample
$('policy').onchange=()=>{clear();sample()}
$('file').onchange=async e=>{
  const f=e.target.files[0]
  if(!f)return
  e.target.value=''
  video.pause()
  lock(true)
  notice('正在把视频放入本机临时缓存…')
  try{
    const r=await fetch('/upload',{method:'POST',body:f})
    const data=await r.json()
    if(!r.ok) throw Error(data.error)
    load({id:data.id,title:f.name,question:'这段视频里发生了什么？'},f)
  }catch(err){notice(err.message);lock(false)}
}
function pictures(container,frames){
  const list=node('div','','frames')
  gallery(list,frames)
  container.append(list)
}
function check(box,v,label){
  box.append(node('p',label+' · '+v.status,'pill '+(v.status==='支持'?'':'warn')),
    node('p',v.observation),node('p',v.reason,'note'))
}
function render(event){
  const out=$('trace')
  const step=node('div','','step')
  const fact=$('fact'+event.index)
  switch(event.stage){
    case 'start':
      out.replaceChildren()
      out.append(node('p',event.question+'　·　截至 '+stamp(event.time),'note'))
      notice('正在分析视频前缀…')
      break
    case 'memory':
      showMemory(event)
      notice('按问题检索视觉片段…')
      break
    case 'retrieval':
      step.append(node('h3','问题检索与输入帧'),node('p',event.query,'note'))
      for(const r of event.routes||[]){
        const scope=node('div','','scope')
        scope.append(node('b',r.reason),node('p','检索区间 '+stamp(r.start)+' – '+stamp(r.end)+'　输入 '+r.times.map(stamp).join(' / '),'note'))
        if(event.routes.length>1) scope.prepend(node('p',r.question))
        step.append(scope)
      }
      pictures(step,event.images)
      out.append(step)
      notice('正在生成初始回答…')
      break
    case 'draft':
      step.append(node('h3','初始回答'),node('p',event.text))
      out.append(step)
      notice('正在拆分可核验的陈述…')
      break
    case 'claims':
      step.append(node('h3','待核验陈述 · '+event.facts.length+' 条'))
      event.facts.forEach((f,i)=>{
        const details=node('details','','fact')
        details.id='fact'+i
        details.open=true
        details.append(node('summary',f.claim),node('p',f.protected?'保护原答 · 不新增断言':f.kind+'　·　独立提问：'+f.probe,'note'))
        step.append(details)
      })
      out.append(step)
      break
    case 'evidence':
      fact.append(node('p','检索词 · '+event.query,'note'))
      pictures(fact,event.images)
      notice('正在独立核验第 '+(event.index+1)+' 条事实…')
      break
    case 'check':
      check(fact,event.first,'初次核验')
      fact.append(node('h3',event.action),node('p',event.why,'note'))
      notice('事实 '+(event.index+1)+' · '+event.action)
      break
    case 'replay':
      pictures(fact,event.images)
      notice('正在用补充画面重新核验…')
      break
    case 'recheck':
      check(fact,event.second,'回看后')
      if(event.joint)fact.append(node('p','联合核验 · 原证据与补充画面 '+event.joint.map(stamp).join(' / '),'note'))
      break
    case 'final':
      step.className='result'
      step.append(node('h3','核验后回答'),node('p',event.text))
      for(const [i,decision] of (event.decisions||[]).entries()){
        $('fact'+i).append(node('p','结论 · '+decision.reason,'decision'))
      }
      out.insertBefore(step,out.children[1]||null)
      notice('已完成 · '+(event.ms/1000).toFixed(1)+' 秒 · '+trace.filter(r=>r.stage==='replay' && r.images.length).length+' 次补充取证')
      break
    case 'error':throw Error(event.error)
  }
}
function add(event){
  trace.push(event)
  render(event)
}
async function run(full){
  if(busy || !$('question').value.trim()) return
  const t=full?video.duration:video.currentTime
  video.pause()
  epoch++
  archived=true
  lock(true)
  trace=[]
  $('trace').replaceChildren()
  $('mode').textContent='本次实时推理'
  if(full) video.currentTime=Math.max(0,t-.001)
  notice('正在启动分析…')
  try{
    const r=await post('ask',{id:scene.id,time:t,question:$('question').value,
      policy:$('policy').value,thorough:$('deep').checked})
    const reader=r.body.pipeThrough(new TextDecoderStream()).getReader()
    let rest=''
    while(true){
      const {value,done}=await reader.read()
      if(done) break
      const lines=(rest+value).split('\n')
      rest=lines.pop()
      for(const line of lines) if(line) add(JSON.parse(line))
    }
    if(trace.at(-1)?.stage!=='final') throw Error('连接中断，保留已完成步骤。请重试。')
  }catch(err){notice('处理未完成 · '+err.message)}
  finally{lock(false)}
}
$('form').onsubmit=e=>{e.preventDefault();run(true)}
$('now').onclick=()=>run(false)
$('reproduce').onclick=async()=>{
  video.pause()
  epoch++
  lock(true)
  try{
    const r=await fetch('runs/'+scene.id+'.json')
    if(!r.ok) throw Error('本场景尚无实测记录')
    const data=await r.json()
    trace=[]
    archived=true
    $('mode').textContent='实测回放 · 非现场推理'
    $('question').value=data.scene.question
    $('policy').value='active'
    $('deep').checked=false
    video.currentTime=Math.max(0,video.duration-.001)
    add({stage:'start',time:video.duration,question:data.scene.question})
    for(const event of data.events) add(event)
    notice('实测回放 · '+$('notice').textContent)
  }catch(err){notice(err.message)}
  finally{lock(false)}
}
$('export').onclick=()=>{
  const data={scene,mode:$('mode').textContent,events:trace}
  const url=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}))
  const a=node('a')
  a.href=url
  a.download=scene.title+'-完整核验.json'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(url),1500)
}
async function health(){
  try{online=(await (await fetch('/health')).json()).ready}catch{online=false}
  $('health').textContent=online?'● 本地模型就绪':'模型启动中…'
  lock(busy)
}
async function init(){
  bank=await fetch('questions.json').then(r=>r.json()).catch(()=>[])
  scenes=await (await fetch('/scenes')).json()
  scenes.forEach(item=>{
    const b=node('button',item.category)
    const img=new Image()
    img.src='clips/'+item.id+'.jpg'
    img.alt=''
    b.prepend(img)
    b.dataset.id=item.id
    b.onclick=()=>load(item)
    $('scenes').append(b)
  })
  load(scenes[0])
  health()
  setInterval(health,6000)
}
init().catch(err=>notice(err.message))


const selectedCase=()=>bank.find(q=>q.id===$('sampleQuestion').value)
$('sampleQuestion').onchange=()=>{
  const q=selectedCase()
  video.pause()
  clear()
  $('question').value=q?.question||scene.question
  video.currentTime=Math.min(video.duration-.001,Number(q?.end||0))
  if(q)notice('已定位到 '+stamp(q.end)+'，可点“问到此刻”现场运行，或查看实测对照。')
  lock(false)
}
$('review').onclick=async()=>{
  const q=selectedCase()
  if(!q||busy)return
  const policy=$('policy').value
  video.pause()
  clear()
  lock(true)
  try{
    const response=await fetch('cases/'+q.id+'-'+policy+'.json')
    if(!response.ok)throw Error('尚未生成实验记录')
    const data=await response.json()
    archived=true
    $('mode').textContent='版本对照 · 实测回放'
    $('question').value=q.question
    $('deep').checked=false
    video.currentTime=Math.min(video.duration-.001,Number(q.end))
    for(const e of data.events)add(e)
    const past=node('details','','past')
    past.open=true
    past.append(node('summary','旧版对照 · '+(policy==='active'?'主动':'等间隔')+'采样'),
      node('p','初答　'+data.before.draft),node('p','核验后　'+data.before.final),
      node('p','参考依据　'+q.reference,'note'),node('p','新版判分说明　'+q.note,'note'))
    $('trace').querySelector('.result').after(past)
    notice('实测回放 · '+q.id+' · 未请求现场推理')
  }catch(err){notice(err.message)}
  finally{lock(false)}
}

if(window.parent!==window){
  window.addEventListener('message',e=>{
    if(e.source===window.parent && e.origin===location.origin && e.data==='pause')video.pause()
  })
  window.addEventListener('keydown',e=>{
    if(e.ctrlKey||e.altKey||e.metaKey||e.target.matches('input,textarea,select,video,[contenteditable]')||$('dialog').open)return
    if(['ArrowLeft','ArrowRight','f','F'].includes(e.key)){
      e.preventDefault()
      window.parent.postMessage(e.key,location.origin)
    }
  })
}
