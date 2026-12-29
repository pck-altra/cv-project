const $ = id => document.getElementById(id)
const video = $('video')
const canvas = $('view')
const ctx = canvas.getContext('2d')
const palette = ['#6effc8','#ffd760','#8ee2ff','#f8a9f8','#ffab74','#c4fa6e']
const color = id => palette[(id-1)%palette.length]
const records = []
let version=0, state={}, keys=[], recent=[], current=null, target=null
let count=0, kept=0, url='', busy=false, pending=null, online=false

async function post(endpoint, data) {
  const response=await fetch(endpoint, {method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify(data),signal:AbortSignal.timeout(endpoint==='/detect'?12000:210000)})
  const result=await response.json()
  if(!response.ok) throw Error(result.error || '请求失败')
  return result
}
function textElement(tag, text) {
  const node=document.createElement(tag)
  node.textContent=text
  return node
}
function button(text, action){
  const b=textElement('button',text)
  b.type='button'
  b.onclick=action
  return b
}
function imageCanvas(w,h){
  const c=document.createElement('canvas')
  c.width=w
  c.height=h
  return c
}
function drawBox(c,o,withTag=true) {
  const {width:w,height:h}=c.canvas
  const [x,y,a,b]=o.box
  const left=(x-a/2)*w, top=(y-b/2)*h
  c.strokeStyle=color(o.id)
  c.lineWidth=o.id===target?4:2
  c.strokeRect(left,top,a*w,b*h)
  if(!withTag) return
  c.font='bold 13px sans-serif'
  const tag='#'+o.id
  const tagY=Math.max(0,top-19)
  c.fillStyle=color(o.id)
  c.fillRect(left,tagY,c.measureText(tag).width+9,19)
  c.fillStyle='#0e2325'
  c.fillText(tag,left+4,tagY+14)
}
function draw(){
  if(!current) return
  ctx.drawImage(current.pic,0,0)
  if(!$('overlay').checked) return
  for(const obj of current.objects){
    ctx.globalAlpha=target && obj.id!==target ? .36 : 1
    ctx.strokeStyle=color(obj.id)
    ctx.lineWidth=2
    ctx.beginPath()
    obj.trail.forEach(([t,x,y],i)=>{
      if(!i || t-obj.trail[i-1][0]>.5) ctx.moveTo(x*canvas.width,y*canvas.height)
      else ctx.lineTo(x*canvas.width,y*canvas.height)
    })
    ctx.stroke()
    drawBox(ctx,obj)
  }
  ctx.globalAlpha=1
}
function frameData(f,id){
  const scale=Math.min(1,640/Math.max(f.pic.width,f.pic.height))
  const pic=imageCanvas(Math.round(f.pic.width*scale),Math.round(f.pic.height*scale))
  const c=pic.getContext('2d')
  c.drawImage(f.pic,0,0,pic.width,pic.height)
  const obj=f.objects.find(o=>o.id===id)
  if(obj) drawBox(c,obj,false)
  return {image:pic.toDataURL('image/jpeg',.86),t:f.t,objects:f.objects}
}
function gallery(el,frames){
  el.replaceChildren(...frames.map(f=>{
    const figure=document.createElement('figure')
    const img=new Image()
    img.src=f.image || f.preview
    img.alt=f.t+' 秒画面'
    figure.append(img,textElement('figcaption',f.t.toFixed(2)+' s'))
    return figure
  }))
}
function suggestions(){
  $('focus').textContent=target?'目标 #'+target:'全画面'
  const questions=target?['它在哪里？','它往哪个方向移动？','描述这个目标的外观。']:
    ['现在有几名行人？','画面里有没有自行车？','这里发生了什么？']
  $('suggestions').replaceChildren(...questions.map(q=>button(q,()=>{
    $('question').value=q
    $('question').focus()
  })))
}
function select(id){
  target=id
  suggestions()
  showTargets()
  draw()
}
function showTargets(){
  const objects=current?.objects || []
  const all=button('全画面',()=>select(null))
  if(!target) all.className='active'
  const chips=[all]
  for(const o of [...objects].sort((a,b)=>a.id-b.id)){
    const b=button(o.label+' #'+o.id,()=>select(o.id))
    b.title='检测置信度 '+Math.round(100*o.conf)+'%'
    const dot=document.createElement('b')
    dot.style.background=color(o.id)
    b.prepend(dot)
    if(o.id===target) b.className='active'
    chips.push(b)
  }
  $('targets').replaceChildren(...chips)
  $('total').textContent='当前检出 '+objects.length+' 个'
  $('hint').textContent=target && !objects.some(o=>o.id===target)?
    '当前未检出 #'+target+'，可选择其他目标或切回全画面。':'点击框或编号选中目标。编号仅在当前连续片段内有效。'
}
canvas.onclick=e=>{
  if(!current || busy) return
  const r=canvas.getBoundingClientRect()
  const scale=Math.min(r.width/canvas.width,r.height/canvas.height)
  const x=(e.clientX-r.left-r.width/2)/(scale*canvas.width)+.5
  const y=(e.clientY-r.top-r.height/2)/(scale*canvas.height)+.5
  const hit=current.objects.filter(({box:[u,v,w,h]})=>Math.abs(x-u)<w/2 && Math.abs(y-v)<h/2)
    .sort((a,b)=>a.box[2]*a.box[3]-b.box[2]*b.box[3])[0]
  select(hit?.id || null)
}
function sampleReason(f){
  const last=keys.at(-1)
  if(!last) return '首帧'
  const dt=f.t-last.t
  if($('policy').selectedIndex===1) return dt>=.49?'固定间隔':''
  if(dt<.24) return ''
  const ids=new Map(last.objects.map(o=>[o.id,o]))
  if(ids.size!==f.objects.length || f.objects.some(o=>!ids.has(o.id))) return '目标进出或检测变化'
  for(const o of f.objects){
    const [x,y]=ids.get(o.id).box
    if(Math.hypot(o.box[0]-x,o.box[1]-y)>.055) return '#'+o.id+' 发生位移'
  }
  return dt>=.98?'定期保留':''
}
function controls(){
  $('play').textContent=video.paused?'▶ 播放':'Ⅱ 暂停'
  $('play').disabled=busy || !current
  $('ask').disabled=busy || !current || !online
  $('ask').textContent=busy?'正在读取关键帧并核验…':'暂停并提问 →'
  for(const id of ['example','reset','policy','file','seek','question']) $(id).disabled=busy
  $('targets').inert=busy
  $('suggestions').inert=busy
  $('records').inert=busy
}
function message(text){
  $('loading').hidden=!text
  $('loading').textContent=text
}
async function analyze(generation){
  const t=+video.currentTime.toFixed(3)
  const pic=imageCanvas(canvas.width,canvas.height)
  pic.getContext('2d').drawImage(video,0,0,pic.width,pic.height)
  const jpeg=pic.toDataURL('image/jpeg',.85)
  const result=await post('/detect',{jpeg,time:t,state})
  if(generation!==version) return
  state=result
  current={t,pic,objects:state.tracks.filter(o=>o.t===t)}
  recent=[...recent.slice(-2),current]
  count++
  const why=sampleReason(current)
  if(why){
    current.preview=jpeg
    keys=[...keys.slice(-4),current]
    kept++
    gallery($('strip'),keys)
    $('reason').textContent='最近选帧 · '+why+'，保留最近 5 张供问答选择'
  }
  $('stats').textContent='保留 '+kept+' / '+count+' 帧'
  $('time').textContent=t.toFixed(1)+' / '+video.duration.toFixed(1)+' s'
  $('seek').value=t
  message('')
  draw()
  showTargets()
  controls()
}
function tick(force=false){
  if(pending || busy || video.readyState<2 || video.seeking) return
  if(current && video.currentTime-current.t<(force ? .025 : .12)) return
  const generation=version
  pending=analyze(generation).catch(err=>{
    if(generation===version){
      video.pause()
      message('检测失败，请重试。'+err.message)
    }
  }).finally(()=>{if(generation===version) pending=null})
}
setInterval(()=>{if(!video.paused) tick()},55)
function clearStream(){
  video.pause()
  version++
  pending=null
  state={}
  current=target=null
  recent=[]
  keys=[]
  count=kept=0
  ctx.clearRect(0,0,canvas.width,canvas.height)
  $('strip').replaceChildren()
  $('stats').textContent=$('reason').textContent=''
  $('reply').textContent='回答会保留模型原文，并显示核验所用的画面与轨迹。'
  showTargets()
  suggestions()
  controls()
  message('正在读取画面…')
}
function load(file){
  clearStream()
  if(url) URL.revokeObjectURL(url)
  url=file?URL.createObjectURL(file):''
  $('name').textContent=file?file.name:'街景 · 行人与车辆'
  video.src=url || 'plaza.mp4'
}
video.onloadeddata=()=>{
  const scale=Math.min(960/video.videoWidth,720/video.videoHeight,1)
  canvas.width=Math.round(video.videoWidth*scale)
  canvas.height=Math.round(video.videoHeight*scale)
  $('seek').max=video.duration
  tick(true)
}
video.onerror=()=>message('无法解码，请换用 H.264 MP4 视频。')
video.onseeked=()=>tick(true)
video.onplay=video.onpause=controls
video.onended=()=>tick(true)
function seekTo(t){
  clearStream()
  video.currentTime=t
  tick(true)
}
$('play').onclick=async()=>{
  if(!video.paused){video.pause();tick(true);return}
  if(video.ended) seekTo(0)
  try{await video.play()}catch{message('无法播放该视频')}
}
$('seek').onchange=e=>seekTo(Number(e.target.value))
$('seek').onpointerdown=()=>video.pause()
$('reset').onclick=()=>seekTo(0)
$('overlay').onchange=draw
$('policy').onchange=()=>seekTo(0)
$('file').onchange=e=>{if(e.target.files[0]) load(e.target.files[0]);e.target.value=''}
$('example').onclick=()=>load(null)

function review(r){
  const title=textElement('h3',r.status)
  if(/冲突|不足|待复核/.test(r.status)) title.className='warning'
  const box=$('reply')
  box.replaceChildren(textElement('small',r.name+(r.target?' · #'+r.target:'')+' · '+r.time.toFixed(2)+' s · '+r.ms+' ms'),
    textElement('h3',r.question),textElement('p','模型原答\n'+r.raw),title,
    textElement('div',r.answer),textElement('p',r.evidence))
  for(const [label,frames] of [['模型输入',r.keys],['核验观测',r.recent]]){
    const images=document.createElement('div')
    images.className='evidence'
    gallery(images,frames)
    box.append(textElement('small',label),images)
  }
}
$('form').onsubmit=async e=>{
  e.preventDefault()
  const question=$('question').value.trim()
  if(!question || busy || !current) return
  video.pause()
  busy=true
  controls()
  $('reply').textContent='正在分析已到达的画面…'
  try{
    if(pending) await pending
    if(video.currentTime-current.t>.04) await analyze(version)
    const id=Number(question.match(/#\s*(\d+)/)?.[1]) || target
    // Always include the question frame. Choose earlier observations within
    // the same tracking interval so the model and motion check agree on time.
    const past=keys.filter(f=>f.t<current.t && current.t-f.t<=3 &&
      (!id || f.objects.some(o=>o.id===id)))
    const inputs=[current]
    if(past.length) inputs.unshift(past[0])
    if(past.length>1) inputs.splice(1,0,past[Math.floor(past.length/2)])
    const request={question,target:id,keys:inputs.map(f=>frameData(f,id)),recent:recent.map(f=>frameData(f,id))}
    const result=await post('/ask',request)
    const record={...request,...result,name:$('name').textContent,time:current.t,
      policy:$('policy').value,kept,count}
    records.unshift(record)
    const row=button((id?'#'+id+'　':'')+record.time.toFixed(2)+' s　'+record.status+'　'+question,()=>{
      review(record)
      $('reply').scrollIntoView({block:'center'})
    })
    $('records').prepend(row)
    if(records.length>40){
      records.pop()
      $('records').lastChild.remove()
    }
    $('export').disabled=false
    review(record)
  }catch(err){$('reply').textContent='问答未完成，请检查本地模型后重试。'+err.message}
  finally{busy=false;controls()}
}
$('question').onkeydown=e=>{
  if(e.key==='Enter' && !e.shiftKey && !e.isComposing){
    e.preventDefault()
    $('form').requestSubmit()
  }
}
$('export').onclick=()=>{
  const data=JSON.stringify(records,(key,value)=>key==='image'?undefined:value,2)
  const a=document.createElement('a')
  a.download='循迹问答.json'
  a.href=URL.createObjectURL(new Blob([data],{type:'application/json'}))
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
async function health(){
  try{online=(await (await fetch('/health')).json()).model}catch{online=false}
  $('health').textContent=online?'● Qwen3-VL · 本地运行':'等待模型服务…'
  controls()
}
load(null)
health()
setInterval(health,5000)

