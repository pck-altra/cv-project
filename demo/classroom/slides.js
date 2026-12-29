const $=id=>document.getElementById(id),all=s=>[...document.querySelectorAll(s)]
const slides=all('main>section'),chapters=['课题缘起','项目框架','核心模块','现场演示','实验结果']
let pos=-1,local=location.protocol==='file:',base=local?'http://127.0.0.1:18645/':'./'
const button=(name,action)=>{let b=document.createElement('button');b.textContent=name;b.onclick=action;return b}
const go=i=>{if(i>=0&&i<slides.length)location.hash=slides[i].id}
const active=(items,fn)=>items.forEach((b,i)=>{b.classList.toggle('active',fn(b,i));b.setAttribute('aria-pressed',fn(b,i))})
chapters.forEach((name,i)=>$('nav').append(button(name,()=>go(slides.findIndex(x=>Number(x.dataset.c)===i)))))
slides.forEach((s,i)=>{let b=button('',()=>go(i));b.title=(i+1)+'　'+(s.querySelector('h2,h1')?.textContent||'现场演示');b.setAttribute('aria-label',b.title);$('rail').append(b)})
all('[data-go]').forEach(b=>b.onclick=()=>go(+b.dataset.go))
$('openwork').href=base+'workbench.html';$('compare').href=local&&D.comparison?URL.createObjectURL(new Blob([Uint8Array.from(atob(D.comparison),ch=>ch.charCodeAt(0))],{type:'text/html;charset=UTF-8'})):'comparison.html'
function enter(){
 const index=Math.max(0,slides.findIndex(x=>x.id===location.hash.slice(1)))
 if(pos===index)return
 pos=index
 if($('work').hasAttribute('src'))$('work').contentWindow.postMessage('pause',new URL(base,location.href).origin)
 slides.forEach((s,i)=>s.hidden=i!==pos)
 active(all('nav button'),(_,i)=>i===Number(slides[pos].dataset.c))
 active(all('#rail button'),(_,i)=>i===pos)
 all('#rail button').forEach((b,i)=>b.classList.toggle('done',i<pos))
 $('number').textContent=String(pos+1).padStart(2,'0')+' / '+slides.length
 $('prev').disabled=pos===0;$('next').textContent=pos===slides.length-1?'返回封面 ↺':'下一页　→'
 document.querySelector('main').scrollTop=0
 if(slides[pos].id==='demo'&&!$('work').hasAttribute('src')){
   if(local){$('work').hidden=true;$('off').hidden=false}
   else $('work').src='workbench.html?classroom=1'
 }
 const current=document.querySelector('nav .active')
 $('nav').scrollLeft=current.offsetLeft-$('nav').offsetLeft-15
}
window.addEventListener('hashchange',enter)
$('prev').onclick=()=>go(pos-1);$('next').onclick=()=>go((pos+1)%slides.length)
$('fs').onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}catch{alert('请使用浏览器的全屏菜单。')}}
const guidance=[
 '请同学比较盘子和思考气泡中的苹果数量。画面里只有一只，模型却凭空多看见一只。这幅插画用豆包的拟人形象解释视觉幻觉，项目实际使用的是 Qwen3-VL。',
 '用视频封面引出实时游戏指导场景。撤离和收益是课堂假设，不是对该视频中实际回答的复述。先让同学区分“进入撤离区”和“撤离成功”，再讨论玩家提问中隐藏的前提。',
 '沿绿色箭头讲主流程。红色虚线表示需要从历史画面补证的路径。模型与索引在本机运行，实验用视频文件模拟流式输入，不分析声音。',
 '先介绍四项评分如何兼顾去重和捕捉变化，再看电脑操作录屏。保持在 3.20 秒，切到等间隔再切回来。此帧分数只有 0.168，主动策略依靠静态界面局部突变保留了错误提示。说明预设阈值和通用语义特征各自的作用。',
 '先介绍四层记忆怎样保存信息，再解释如何按时间查找。用三页课件的录屏举例，先看旧版的三条竖线，它们完全避开了第二页。切换新版，强调页码由稳定画面切换估计，动画或快速翻页可能定位失败。',
 '先讲逐条核验与按需回看的分工，再用文件名案例看末段证据，虚假前提看拒答保护，动作顺序看跨段补帧。复验有支持且没有冲突时保留原文，只有不足或发生冲突时不确认。',
 '教学视频选 T1，点“查看前后对照”，再点“问到此刻”。街景选 P4 展示拒答保护。电脑操作选 S5 展示播放未完成时的等待。输入框聚焦时使用页脚按钮翻页。',
 '先区分三组实验。受控采样只测是否选中画面，原题用于定位已知问题，新题检查换个问法后能否保持表现。指向六段视频，说明每段视频有五道原题。',
 '先显示提交前的画面，再切换到提交后。请同学判断何时应该拒答。错误前提题即使没有编造颜色，若肯定发生了碰撞也计错。没有回应问题同样不算通过。',
 'V1、V2 是两套问答流程，两套都能切换主动与等间隔采样。比较版本时固定策略，比较核验时固定策略和版本。多个环节同时变化，不能据此归因某一个模块。',
 '先解释默认等间隔和同帧数对照。选择 0.4 秒观察短时事件，再选择 0.2 秒观察候选频率的限制。这里没有运行问答模型。',
 '按列读表。核验新增无依据断言指初答没有断言、核验后却出现断言的题数。再切换策略。版本整体变化与核验前后变化要分开解读。',
 '先比较新题的可答和不可答结果，再看课件右上角。X04 的错误出现在初答，核验未能纠正。六段视频都在开发阶段见过，尚需不同视频验证。'
]
$('notes').onclick=()=>{
 $('topic').textContent='第 '+(pos+1)+' 页　·　'+chapters[slides[pos].dataset.c]
 $('tip').textContent=guidance[pos]
 $('tips').showModal()
}
function key(k){
 if($('tips').open)return

 if(['ArrowRight','PageDown'].includes(k))go(pos+1)
 if(['ArrowLeft','PageUp'].includes(k))go(pos-1)
 if(k==='Home')go(0)
 if(k==='End')go(slides.length-1)
 if(k.toLowerCase()==='f')$('fs').click()
}
window.addEventListener('keydown',e=>{
 if(e.metaKey||e.ctrlKey||e.altKey||e.target.matches('input,select,textarea,video,[contenteditable]'))return
 if(['ArrowRight','PageDown','ArrowLeft','PageUp','Home','End','f','F'].includes(e.key)){e.preventDefault();key(e.key)}
})
window.addEventListener('message',e=>{if(e.source===$('work').contentWindow&&e.origin===location.origin&&typeof e.data==='string')key(e.data)})
const stamp=t=>Number(t).toFixed(2)+' s'
const gallery=images=>'<div class="strip">'+images.map(f=>'<div><img src="'+f.image+'" alt="证据帧">'+stamp(f.t)+'</div>').join('')+'</div>'
function switcher(id,fn,initial=0){
 const list=all('#'+id+' button')
 list.forEach((b,i)=>b.onclick=()=>{active(list,(_,j)=>j===i);fn(b,i)})
 list[initial].click()
}
let frameIndex=8,policy='active'
function sample(i){
 frameIndex=i
 const r=D.sampling[policy][i]
 active(all('#timeline button'),(_,j)=>j===i)
 $('terms').innerHTML=['Δ　语义变化','N　历史新颖度','L　局部变化','T　时间间隔'].map((term,j)=>'<dt>'+term+'</dt><dd>'+['相对上次保留帧','对比最近 64 张关键帧','变化最大的 8 个网格','间隔除以 2.4 秒'][j]+'　'+r.parts[j].toFixed(2)+'</dd>').join('')
 $('sampleimg').src=D.samplePics[i]
 $('reason').textContent=stamp(r.t)+'　'+(r.reason?'保留 · '+r.reason:'跳过')+(policy==='active'?'　综合分 '+r.score.toFixed(3):'　按固定间隔选取')
}
switcher('pol',b=>{
 policy=b.dataset.p
 const rows=D.sampling[policy]
 $('timeline').replaceChildren()
 rows.forEach((r,i)=>{
  const bar=button('',()=>sample(i))
  bar.className=r.reason?'kept':''
  bar.title=stamp(r.t)+' · '+(r.reason||'跳过')
  bar.setAttribute('aria-label',bar.title)
  bar.innerHTML='<i style="height:'+Math.max(12,100*r.score)+'%"></i>'
  $('timeline').append(bar)
 })
 $('count').textContent='保留 '+rows.filter(r=>r.reason).length+' / '+rows.length+' 张'
 sample(frameIndex)
})
$('pages').innerHTML=D.pagePics.map((p,i)=>'<img alt="第'+(i+1)+'页" src="'+p+'">').join('')
$('lastpage').src=D.pagePics[2]
switcher('ver',b=>{
 const old=b.dataset.v==='old',r=D.records.T1,ts=old?D.oldTimes:r.images.map(f=>f.t)
 $('marks').innerHTML=ts.map(t=>'<i style="left:'+t/12*100+'%" data-label="'+Number(t).toFixed(1)+'s"></i>').join('')
 $('retrieved').className='callout'+(old?' bad':'')
 $('retrieved').innerHTML='<b>'+(old?'旧版保留了第二页，却没把它送给模型':'新版先定位第二页，再从该时段取证')+'</b><p>核验后回答　'+(old?r.old:r.answer)+'</p>'
})
function trace(id,target){
 const r=D.records[id]
 const intro={S2:'用户先提交任务，修改表单后导出文件。完成提示在第 12 秒才出现。',P4:'路口监控拍到了行人和车辆，画面中没有出现碰撞。',K2:'厨房视频在第 5 秒切换场景，先展示砧板，再展示炒锅。'}
 $(target).innerHTML='<p>'+intro[id]+'</p><h3>'+r.q+'</h3>'+gallery(r.images)+'<div class="callout"><b>'+r.scope+'</b><p>初答　'+r.draft+'</p><p>初验　'+r.check.status+'　 /　'+r.action+'</p><p>'+r.why+'</p><b>核验后　'+r.answer+'</b></div>'
}
switcher('pick',b=>trace(b.dataset.id,'trace'))
switcher('offpick',b=>trace(b.textContent,'offtrace'))
const pct=(a,n)=>(100*a/n).toFixed(1)+'%'
switcher('examples',b=>{
 const x=D.questions[b.dataset.case]
 $('examplepic').src=x.pic
 $('examplepic').alt=x.caption
 $('exampletext').innerHTML='<p class="note">'+x.id+'　·　提问时刻 '+x.end+' 秒　·　'+x.caption+'</p><b>'+x.question+'</b><div class="callout">'+x.expected+'</div>'
})
for(const r of [...D.stress].reverse())$('dur').add(new Option(r.duration==='合计'?'全部时长':r.duration+' 秒',r.duration))
$('dur').onchange=()=>{
 const r=D.stress.find(s=>s.duration===$('dur').value)
 const delta=(100*(r.active-r.uniform)/r.n).toFixed(1)
 const compare=+delta===0?'与默认等间隔持平。':'比默认等间隔高 '+delta+' 个百分点。'
 $('captext').innerHTML='<b>主动采样命中 '+r.active+' / '+r.n+' 组，'+compare+'</b>　'+(r.duration==='0.2'?'一半事件没有进入候选帧，选帧阶段无法补回。':r.duration==='1.2'?'事件持续足够久时，默认间隔也能覆盖全部测试。':'在这些静态背景中，主动采样更容易捕捉短暂的画面变化。')
 $('barsPulse').innerHTML=[['候选帧可见上限','possible'],['默认等间隔','uniform'],['同帧数等间隔','matched'],['主动采样','active']].map(([name,k])=>'<div><div class="between">'+name+'<strong>'+pct(r[k],r.n)+'</strong></div><i><b style="width:'+pct(r[k],r.n)+'"></b></i></div>').join('')
}
$('dur').onchange()
switcher('policy',b=>{
 const rows=D.stats.filter(r=>r.policy===b.dataset.p)
 const [,old,draft,final]=rows
 $('metrics').innerHTML='<thead><tr>'+['回答阶段','无依据断言 ↓','正确拒答 ↑','可答正确 ↑','误拒答 ↓','通过 ↑'].map(s=>'<th>'+s+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+[r.version+(r.stage==='draft'?' 初答':' 核验后'),r.unsupported+'/18',r.safe+'/18',r.correct+'/12',r.refusal+'/12',r.passed+'/30'].map(t=>'<td>'+t+'</td>').join('')+'</tr>').join('')+'</tbody>'
 $('finding').innerHTML='<b>核验后通过率　'+pct(old.passed,30)+' → '+pct(final.passed,30)+'　　 核验新增无依据断言　'+old.introduced+' 题 → '+final.introduced+' 题</b><p>V2 初答已通过 '+draft.passed+' 题，核验后净增 '+(final.passed-draft.passed)+' 题。'+(b.dataset.p==='active'?'18 道不可答题中，6 道等待后续画面，12 道保留拒答。':'18 道不可答题中，6 道等待后续画面，11 道保留拒答，1 道进入视觉核验。')+'</p>'
})
const counts=(grade,answerable)=>['old','new'].map(k=>D.extra.filter(x=>(x.type==='可答')===answerable&&x[k+'_grade']===grade).length)
const correct=counts('C',true),safe=counts('R',false)
$('extraMetrics').innerHTML='<thead><tr><th>评价指标</th><th>V1</th><th>V2</th></tr></thead><tbody>'+[['可答正确',correct],['正确拒答',safe],['无依据断言',counts('H',false)],['总通过',correct.map((n,i)=>n+safe[i])]].map(([label,vals],i)=>'<tr><td>'+label+'</td>'+vals.map(n=>'<td>'+n+'/'+(i===3?12:6)+'</td>').join('')+'</tr>').join('')+'</tbody>'
$('sceneline').innerHTML=D.scenes.map(x=>'<figure><img alt="" src="'+x.pic+'"><figcaption>'+x.category+'</figcaption></figure>').join('')
enter()
