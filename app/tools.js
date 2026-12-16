paint($('cover'),0)
window.hold=false;window.sent=0
let begin=0,pausedAt=0,historyRates=[],targetMic,targetSys,micMeter,sysMeter
const presets=[...document.querySelectorAll('[data-p]')]
const storageKey='studio-display-7'
function remember(){
 const v=selectMode().join(',')
 presets.forEach(b=>b.classList.toggle('picked',b.dataset.p===v))
 $('policy').textContent=({'1080,60,0':'帧率优先 · 最高 1080p / 60 fps','900,60,0':'均衡 · 最高 900p / 60 fps','1080,30,0':'细节优先 · 最高 1080p / 30 fps'})[v]||($('rate').value==='0'?'自动调整分辨率和帧率':'手动设置 · 受服务器带宽限制')
 localStorage.setItem(storageKey,v)
}
function setPreset(v){
 const a=v.split(',')
 ;['quality','fps','rate'].forEach((id,i)=>{if([...$(id).options].some(o=>o.value===a[i]))$(id).value=a[i]})
 remember();changeQuality()
}
presets.forEach(b=>b.onclick=()=>setPreset(b.dataset.p))
for(const id of ['quality','fps','rate'])$(id).addEventListener('change',remember)
setPreset(localStorage.getItem(storageKey)||'900,60,0')
on('motion',async()=>{$('sound').checked=false;await capture(['demo','雪山飞行 · 动态样片'])})
function finishTest(){
 window.hold=false;haltRecord();stream=null;viewers=0;adaptive=Infinity;limit=0
 if(fullscreen)call('fullscreen',false)
 send('stop');if(!remoteID){clear();tab(true)};state()
}
function updateTools(){
 monitor(feed?.getVideoTracks()[0]);const test=!!stream,demo=chosen?.[0]==='demo'
 if(test&&!begin){begin=performance.now();historyRates=[]}
 if(!test){begin=0;pausedAt=0;window.hold=false}
 $('sound').disabled=test||demo
 if(remoteID)$('note').textContent='点击开始共享后房间成员可观看。麦克风独立发送，系统声音可能回传语音。';else if(demo)$('note').textContent='样片仅含画面。麦克风仅作输入检测。'
 $('pause').disabled=!test
 $('pause').innerHTML=window.hold?'<span>继续</span>':pauseIcon
 $('mini').disabled=!feed;$('remoteMini').disabled=!remoteID&&!test
 if(window.hold){$('status').textContent='● 编码暂停';$('status').classList.remove('live')}
 $('other').disabled=!remoteID&&!test
 $('clock').hidden=!test
 document.body.classList.toggle('testing',test)
 document.body.classList.toggle('held',window.hold)
}
const pauseIcon=$('pause').innerHTML
window.updateTools=updateTools
$('pause').onclick=()=>{
 if(!stream)return
 if(!window.hold){
 pausedAt=performance.now();window.hold=true;haltRecord();player.pause()
 }else{
 begin+=performance.now()-pausedAt;pausedAt=0;window.hold=false
 clear();record()
 }
 state()
}
function small(){
 if(fullscreen||(!feed&&player.hidden&&!document.body.classList.contains('floating')))return
 if($('local').hidden&&player.hidden)tab(true)
 call('mini',!document.body.classList.contains('floating'))
}
for(const id of ['mini','remoteMini','restore'])on(id,small)
const shortcuts=[['开始 / 停止测试','Ctrl + Enter'],['暂停 / 恢复编码','P'],['置顶小窗','M'],['麦克风检测','V'],['全屏','F11'],['返回','Alt + ←'],['退出全屏或小窗','Esc'],['弹幕输入 / 发送','Enter'],['快捷键','?']]
for(const [name,key] of shortcuts){
 const row=document.createElement('div'),k=document.createElement('kbd');row.textContent=name;k.textContent=key;row.append(k);$('shortcuts').append(row)
}
on('keys',()=>$('help').showModal());on('helpClose',()=>$('help').close())
window.addEventListener('keydown',e=>{
 if($('editor').open||e.repeat||e.isComposing||$('picker').open||$('help').open||['INPUT','TEXTAREA','SELECT'].includes(e.target.tagName))return
 if(e.key==='?')return $('keys').click()
 if($('desk').hidden)return
 if(e.ctrlKey&&e.key==='Enter'){e.preventDefault();e.stopImmediatePropagation();$('start').click()}
 if(e.altKey||e.ctrlKey||e.metaKey)return
 if(e.code==='KeyM')small()
 if(e.code==='KeyP')$('pause').click()
 if(e.code==='KeyV')$('mic').click()
},true)
function meter(s){
 if(!s?.getAudioTracks().length)return
 const ac=audioBus(),src=ac.createMediaStreamSource(s),node=ac.createAnalyser()
 node.fftSize=1024;src.connect(node)
 const data=new Float32Array(1024)
 return {src,read(){
 node.getFloatTimeDomainData(data)
 let peak=0;for(const v of data)peak=Math.max(peak,Math.abs(v))
 return Math.max(0,Math.min(1,1+20*Math.log10(peak||1e-6)/60))
 }}
}
setInterval(()=>{
 if(targetMic!==micStream){micMeter?.src.disconnect();targetMic=micStream;micMeter=meter(micStream)}
 if(targetSys!==feed){sysMeter?.src.disconnect();targetSys=feed;sysMeter=meter(feed)}
 for(const [id,m] of [['micMeter',micMeter],['sysMeter',sysMeter]]){
 const peak=m?.read()||0;$(id).style.width=(peak*100)+'%';$(id).parentNode.title=peak?Math.round(60*peak-60)+' dBFS':'无输入'
 }
},80)
let measuredTrack,probe,inputCount=0
async function monitor(track){
 if(track===measuredTrack)return
 measuredTrack=track;const old=probe;probe=null;inputCount=0
 if(old){old.reader.cancel().catch(()=>{});old.clone.stop()}
 if(!track||typeof MediaStreamTrackProcessor==='undefined')return
 try{
 const clone=track.clone(),reader=new MediaStreamTrackProcessor({track:clone,maxBufferSize:1}).readable.getReader()
 const self=probe={clone,reader}
 while(probe===self){
 const {done,value}=await reader.read()
 if(done)break
 value.close();if(probe===self)inputCount++
 }
 clone.stop()
 }catch{probe=null}
}
let previousTime=performance.now(),prevRate=0,prevFrame=0,prevFeed,prevURL
function frames(v){const stat=v.getVideoPlaybackQuality();return stat.totalVideoFrames-stat.droppedVideoFrames}
setInterval(()=>{
 const now=performance.now(),dt=(now-previousTime)/1000
 previousTime=now
 const input=probe?inputCount:frames(pv),output=frames(player)
 const rate=window.sent*8/1e6/dt;window.sent=0
 $('inFPS').textContent=feed&&prevFeed===feed?Math.max(0,Math.round((input-prevFrame)/dt))+' fps':'—'
 metricTick(now,dt,parseInt($('inFPS').textContent),output,rate)
 prevFeed=feed;prevURL=url;prevFrame=input;prevRate=output
 if(stream){
 let seconds=Math.floor(((pausedAt||now)-begin)/1000)
 $('clock').textContent=[Math.floor(seconds/60),seconds%60].map(x=>String(x).padStart(2,'0')).join(':')
 }
 historyRates.push(stream&&viewers?rate:remoteID&&watching?parseFloat($('bps').textContent)||0:0)
 if(historyRates.length>30)historyRates.shift()
 const g=$('trend').getContext('2d'),max=Math.max(1,...historyRates)*1.12
 g.clearRect(0,0,240,64);g.beginPath()
 g.moveTo(0,60);historyRates.forEach((v,i)=>g.lineTo(240-(historyRates.length-1-i)*8,60-v*56/max))
 g.strokeStyle=stream||watching?'#51dfbf':'#434961';g.lineWidth=3;g.stroke()
 g.lineTo(240,64);g.lineTo(0,64);g.fillStyle='#5ce0c01c';g.fill()
},1000)
updateTools()


$('cDan').onclick=()=>toggleDan(!enabled)
$('cTab').onclick=()=>tab($('local').hidden)
$('cPause').onclick=()=>$('pause').click()
function labels(){
 $('cPause').textContent=window.hold?'继续编码':'暂停编码'
 $('cDan').textContent=enabled?'隐藏弹幕':'显示弹幕'
 $('cTab').textContent=$('local').hidden?'看原画':'看回放'
}
new MutationObserver(labels).observe($('local'),{attributes:true,attributeFilter:['hidden']})
new MutationObserver(labels).observe($('dan'),{attributes:true,attributeFilter:['hidden']})
new MutationObserver(labels).observe(document.body,{attributes:true,attributeFilter:['class']})
labels()

let above=false
function setLayer(v){
 above=v;$('overlay').setAttribute('aria-pressed',String(v));$('overlay').textContent=v?'上层已开':'游戏上层'
}
function disableLayer(){setLayer(false);call('layer',false)}
on('overlay',async()=>{
 const v=await call('layer',!above)
 if($('desk').hidden)return disableLayer()
 setLayer(v)
 if(v){
 toggleDan(true);cleanDan()
 await call('line','游戏上层弹幕已开启','#80ffdd')
 msg('当前显示器顶部显示弹幕 · 再点一次关闭')
 }
})
