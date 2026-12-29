// trackDemo: a 10 Hz causal stream, with a two-second replay buffer.
const $ = id => document.getElementById(id)
const video = $('video')
const screenCtx = $('screen').getContext('2d')
function canvas(width, height) {
  const c = document.createElement('canvas')
  c.width = width
  c.height = height
  return c
}
const frame = canvas(768,432)
const ctx = frame.getContext('2d')
const small = canvas(128,72).getContext('2d',{willReadFrequently:true})
const names = {left:'左侧',right:'右侧',unknown:'证据不足'}
let historyFrames = [], keys = [], rows = []
let running = false, imported = false, busy = false
let total = 0, kept = 0, t = 0, start = 0, fileURL
const duration = 12

// Ground truth comes from the scripted positions, never from the detector.
function position(s) {
  if(s<2) return .18
  if(s<4) return .18 + .32*(s-2)
  if(s<7) return .82
  if(s<9) return .82 - .32*(s-7)
  return .18
}
function sample(s) {
  const background = ctx.createLinearGradient(0,0,0,432)
  background.addColorStop(0,'#c2d0dc')
  background.addColorStop(1,'#faf4e6')
  ctx.fillStyle=background
  ctx.fillRect(0,0,768,432)
  ctx.fillStyle='#abbabb'
  ctx.fillRect(0,299,768,133)
  ctx.fillStyle='#24364a33'
  ctx.fillRect(383,0,2,432)
  const x=768*position(s)
  ctx.fillStyle='#2636414a'
  ctx.beginPath()
  ctx.ellipse(x+6,326,60,10,0,0,Math.PI*2)
  ctx.fill()
  const ball=ctx.createRadialGradient(x-20,246,3,x,270,56)
  ball.addColorStop(0,'#ffaaa0')
  ball.addColorStop(.4,'#f23b32')
  ball.addColorStop(1,'#991124')
  ctx.fillStyle=ball
  ctx.beginPath()
  ctx.arc(x,270,56,0,Math.PI*2)
  ctx.fill()
  if(s>=5 && s<6.5){
    ctx.fillStyle='#3c536a'
    ctx.fillRect(504,96,245,272)
  }
}
function detect(image, scale=1) {
  const scan = scale===1 ? small : canvas(128*scale,72*scale).getContext('2d')
  const w=scan.canvas.width, h=scan.canvas.height
  scan.drawImage(image,0,0,w,h)
  const pixels=scan.getImageData(0,0,w,h).data
  let n=0,x=0,y=0
  for(let i=0;i<pixels.length;i+=4){
    const r=pixels[i],g=pixels[i+1],b=pixels[i+2]
    if(r>110 && r>1.55*g && r>1.45*b){
      n++
      x+=i/4%w
      y+=Math.floor(i/4/w)
    }
  }
  if(n<w*h*.003 || n>w*h*.35) return null
  return {x:(x/n+.5)/w,y:(y/n+.5)/h}
}
function side(point) {
  if(!point || Math.abs(point.x-.5)<.065) return 'unknown'
  return point.x<.5?'left':'right'
}
function showFrames(id,frames) {
  $(id).replaceChildren(...frames.map(f=>{
    const figure=document.createElement('figure')
    const img=new Image()
    img.src=f.url || f.image.toDataURL('image/jpeg',.85)
    const cap=document.createElement('figcaption')
    cap.textContent=f.t.toFixed(1)+' s'
    figure.append(img,cap)
    return figure
  }))
}
function capture(s, draw=true) {
  t=s
  if(imported){
    const factor=Math.min(768/video.videoWidth,432/video.videoHeight)
    const w=video.videoWidth*factor,h=video.videoHeight*factor
    ctx.fillStyle='#111'
    ctx.fillRect(0,0,768,432)
    ctx.drawImage(video,(768-w)/2,(432-h)/2,w,h)
  } else sample(s)
  const image=canvas(512,288)
  image.getContext('2d').drawImage(frame,0,0,512,288)
  const point=detect(image)
  const f={image,point,t}
  historyFrames.push(f)
  historyFrames=historyFrames.filter(a=>s-a.t<=2).slice(-21)
  total++
  const last=keys.at(-1)
  const changed=last && (Boolean(point)!==Boolean(last.point) ||
    (point && last.point && Math.hypot(point.x-last.point.x,point.y-last.point.y)>.12))
  const uniform=$('policy').selectedIndex===1
  if(!last || s-last.t >= (uniform ? .499 : .999) || (!uniform && changed)){
    keys.push(f)
    keys=keys.slice(-5)
    kept++
    if(draw) showFrames('strip',keys)
  }
  if(!draw) return
  screenCtx.drawImage(frame,0,0)
  screenCtx.strokeStyle='#006852'
  screenCtx.lineWidth=4
  screenCtx.beginPath()
  let connected=false
  for(const a of historyFrames){
    if(a.point){
      const x=a.point.x*768,y=a.point.y*432
      if(connected) screenCtx.lineTo(x,y)
      else screenCtx.moveTo(x,y)
    }
    connected=Boolean(a.point)
  }
  screenCtx.stroke()
  if(point){
    screenCtx.beginPath()
    screenCtx.arc(point.x*768,point.y*432,9,0,2*Math.PI)
    screenCtx.strokeStyle='#faffed'
    screenCtx.stroke()
  }
  $('time').textContent=s.toFixed(1)+' / '+(imported?video.duration:duration).toFixed(1)+' s'
  $('pos').textContent=point?'横坐标 '+Math.round(point.x*100)+'%':'未检出红色目标'
  $('ratio').textContent=kept+' / '+total+' 帧'
}
function pause(){
  running=false
  video.pause()
  $('play').textContent='▶ 播放'
}
function clearStream(){
  historyFrames=[]
  keys=[]
  total=kept=t=0
  $('strip').replaceChildren()
  $('evidence').replaceChildren()
  $('result').textContent='点击核验，将使用最近一次选中的关键帧作答。'
}
function reset(){
  pause()
  clearStream()
  if(imported){
    if(video.currentTime>.001){
      video.currentTime=0
      return
    }
  }
  capture(0)
}
video.onseeked=()=>{if(imported && !total) capture(video.currentTime)}
video.onloadeddata=()=>{if(imported && !total) capture(video.currentTime)}
video.onerror=()=>{
  imported=false
  reset()
  $('name').textContent='视频解码失败，已恢复合成样例'
}
$('file').onchange=e=>{
  const file=e.target.files[0]
  if(!file) return
  pause()
  clearStream()
  if(fileURL) URL.revokeObjectURL(fileURL)
  imported=true
  $('name').textContent=file.name
  fileURL=URL.createObjectURL(file)
  video.src=fileURL
  e.target.value=''
}
$('sample').onclick=()=>{
  imported=false
  $('name').textContent='合成样例 · 红球与遮挡'
  reset()
}
$('policy').onchange=$('reset').onclick=reset
$('play').onclick=async()=>{
  if(running) return pause()
  if(imported && video.readyState<2) return
  if(t>=duration && !imported || imported && video.ended) reset()
  if(imported) await video.play()
  start=performance.now()-t*1000
  running=true
  $('play').textContent='Ⅱ 暂停'
}
setInterval(()=>{
  if(!running) return
  const s=imported?video.currentTime:Math.min(duration,(performance.now()-start)/1000)
  if(s-t>.06) capture(s)
  if(imported?video.ended:s>=duration) pause()
},100)

async function askModel(image) {
  const content=[
    {type:'image_url',image_url:{url:image.toDataURL('image/jpeg',.92)}},
    {type:'text',text:'Is the red object on the left or right side of this image? Answer with one word: left, right, or unknown.'}
  ]
  const response=await fetch('/v1/chat/completions',{method:'POST',
    headers:{'Content-Type':'application/json'},signal:AbortSignal.timeout(30000),
    body:JSON.stringify({messages:[{role:'user',content}],temperature:0,cache_prompt:false,max_tokens:16})})
  if(!response.ok) throw Error('模型请求失败 '+response.status)
  return (await response.json()).choices[0].message.content.trim()
}
function parse(raw){
  const words=new Set(raw.toLowerCase().match(/\b(left|right|unknown)\b/g))
  return words.size===1?[...words][0]:'unknown'
}
async function verify(source,truth=null){
  const begin=performance.now()
  const key=keys.at(-1)
  const raw=source==='model'?await askModel(key.image):source
  const claim=parse(raw)
  const recent=historyFrames.slice(-3)
  const consistent=claim!=='unknown' && recent.length===3 && recent.every(f=>side(f.point)===claim)
  let answer=claim, reason='连续三帧支持原答'
  if(!consistent){
    const votes=recent.map(f=>side(detect(f.image,3)))
    answer=votes.at(-1)
    // Require a visible endpoint and two supporting observations. A crossing
    // can place the earliest frame inside the central uncertainty band.
    if(recent.length<3 || votes.filter(v=>v===answer).length<2) answer='unknown'
    reason=answer==='unknown'?'回看后证据不足，暂缓判断':answer===claim?'回看支持原答':'依据回看修正'
  }
  const record={video:$('name').textContent,policy:$('policy').value,time:+t.toFixed(2),
    source,raw,claim,answer,reason,truth,kept,total,keyTime:key.t,
    recentX:recent.map(f=>f.point?.x??null),replay:consistent?0:recent.length,
    ms:Math.round(performance.now()-begin)}
  rows.push(record)
  const thumbnails=recent.map(f=>({t:f.t,url:f.image.toDataURL('image/jpeg',.8)}))
  const keyURL=key.image.toDataURL('image/jpeg',.8)
  function review(){
    $('result').textContent=(source==='model'?'模型原答':'手动断言')+' · '+raw+'  @ '+record.keyTime.toFixed(1)+' s\n'+
      '核验时刻 '+record.time.toFixed(1)+' s　耗时 '+record.ms+' ms\n'+reason
    const strong=document.createElement('strong')
    strong.textContent='最终判断　'+names[answer]
    $('result').append(strong)
    const preview=new Image()
    preview.src=keyURL
    preview.alt='被选中的模型输入帧'
    const note=document.createElement('small')
    note.textContent='上图为所选关键帧，下方为核验时的最近观测'
    $('result').append(preview,note)
    showFrames('evidence',thumbnails)
  }
  review()
  const line=document.createElement('button')
  line.onclick=()=>{if(!busy){pause();review();$('result').scrollIntoView({block:'center'})}}
  line.textContent=record.video+'　'+t.toFixed(1)+' s　'+(source==='model'?'模型':'手动')+'　'+raw+' → '+names[answer]+'　'+reason+'　'+record.ms+' ms'
  $('log').prepend(line)
  if($('log').children.length>60) $('log').lastChild.remove()
  return record
}
async function locked(action){
  if(busy) return
  pause()
  busy=true
  const controls=document.querySelectorAll('button,select,input')
  controls.forEach(el=>el.disabled=true)
  try{await action()}catch(e){
    $('result').textContent='核验未完成，请检查本地模型服务。'+e.message
    $('summary').textContent='已完成的记录仍可导出。'
  }finally{
    busy=false
    controls.forEach(el=>el.disabled=false)
  }
}
$('ask').onclick=()=>locked(async()=>{
  if(!keys.length) return
  $('result').textContent='正在核验…'
  await verify($('source').value)
})
$('bench').onclick=()=>locked(async()=>{
  imported=false
  $('source').value='model'
  $('name').textContent='合成样例 · 红球与遮挡'
  clearStream()
  const batch=[]
  let i=0
  for(const end of [15,28,34,45,57,72,100]){
    $('summary').textContent='本地推理中　'+(batch.length+1)+' / 7'
    for(;i<=end;i++) capture(i/10,i===end)
    showFrames('strip',keys)
    const truth=end===57?'unknown':position(end/10)<.5?'left':'right'
    batch.push(await verify('model',truth))
  }
  const visible=batch.filter(r=>r.truth!=='unknown')
  const correct=field=>visible.filter(r=>r[field]===r.truth).length
  const last=batch.at(-1)
  $('summary').textContent=last.policy+' · 合成可见点 6 个，原答正确 '+correct('claim')+' 个，核验后正确 '+correct('answer')+
    ' 个。遮挡点输出'+names[batch[4].answer]+'。保留 '+kept+'/'+total+' 帧。'
})
$('save').onclick=()=>{
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([JSON.stringify(rows,null,2)],{type:'application/json'}))
  a.download='核验记录.json'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
reset()
fetch('/health').then(r=>{$('status').textContent=r.ok?'● 本地模型已连接':'模型未连接'})
  .catch(()=>{$('status').textContent='离线 · 可手动测试'})

