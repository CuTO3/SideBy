let remoteID='',previousPage='desk',editingId='',pending=false
const $=id=>document.getElementById(id),call=live.call,player=$('player')
let user,rec,ctx,tracks=[],stream,mse,url,q=[],sb,watching=false,mode,version=0
const msg=s=>{clearTimeout(timer);$('msg').textContent=s;timer=setTimeout(()=>$('msg').textContent='',4800)}
const send=(...args)=>call('command',...args).catch(e=>msg(error(e)))
function error(e){return e.message.replace(/^.*Error: /,'')}
function on(id,fn){$(id).onclick=async()=>{
 $(id).disabled=true;msg('')
 try{await fn()}catch(e){msg(error(e))}
 finally{$(id).disabled=false}
}}
function show(id){
 document.body.classList.toggle('inRoom',id==='desk'&&!!$('room').textContent)
 $('landing').hidden=id==='lobby';$('directory').hidden=id!=='lobby'
 $('mute').hidden=!remoteID;document.body.dataset.page=id

 $('welcome').hidden=id==='desk';for(const n of ['login','lobby','desk'])$(n).hidden=n!==id
 for(const n of ['copy','exit'])$(n).hidden=id!=='desk'
 $('logout').hidden=id!=='lobby'
 if(id!=='desk'){$('room').textContent=$('who').textContent=''}
}

for(const action of ['create','join'])on(action,async()=>{
 const n=$('nick').value.trim(),id=$('number').value.trim()
 if(!n||n==='本机回放')throw Error('请更换昵称')
 if(action==='join'&&!/^\d{6}$/.test(id))throw Error('请输入六位房间号')
 await send(action,n,id,$('password').value,$('titleRoom').value.trim())
})
on('copy',async()=>{await call('copy',$('room').textContent);msg('已复制房间号，密码请另行告知')})
on('exit',async()=>{closeAudio();stop();if(offline)return location.reload();leave();await send('leave')})
async function control([op,a,b,c,title,...rest]){
 if(op==='captureError'){stop();return msg('采集停止 · '+a)}
 if(op==='micReady'){
   if(a!==micEpoch||!$('mic').checked)return
   micStream=true;refreshControls();send('mic','on');return
 }
 if(op==='micError'){micOff();return msg('开麦失败 · '+a)}
 if(op==='chat'){if(a!==user&&enabled)drawLine(a+'  '+b);return}
 statsControl(op,a,b,c,title,...rest)
 net(op,a)
 if(op==='fullscreen')return setFull(a)
 if(op==='mini'){document.body.classList.toggle('floating',a);return}
 if(op==='overlayOff'){setLayer(false);return}
 if(op==='zoom'){$('max').title=a?'还原':'最大化';$('max').classList.toggle('restore',a);return}
 if(op==='back')return back()
 if(op==='error')return msg(a)
 if(op==='disconnect'){location.reload();return}
 if(op==='left'){document.body.classList.remove('viewingPeer');$('people').replaceChildren();waiting='';show('lobby');directory();$('number').value='';msg('');return}
 if(op==='room'){
 if(lost){restore();return}
 $('mic').disabled=false;audioBus();$('room').title=title||'';user=b;$('room').textContent=a;$('who').textContent=user;$('password').value='';show('desk');msg('')
 $('exit').lastChild.textContent=' 退出房间';tab(true);state()
 }
 if(op==='people'){
 let names=Object.keys(a),old=$('pick').value
 refreshMembers(a,c||{})
 viewers=b;if(!b){haltRecord();$('throughput').textContent=''};$('count').textContent=remoteID?b+' 人观看':'本机编码'
 const liveNames=names.filter(n=>n!==user&&a[n])
 $('pick').replaceChildren(...liveNames.map(n=>new Option(n,n)))
 if(liveNames.includes(old))$('pick').value=old
 if(waiting&&liveNames.includes(waiting)){watching=true;applyMediaVolume();$('watch').classList.add('stopBtn');watchTarget=waiting;waiting='';$('pick').value=watchTarget;$('pick').disabled=true;$('watch').textContent=remoteID?'停止观看':'停止回放';syncVideo()}
 if(waiting&&!names.includes(waiting)){leave();tab(true)}
 if(!liveNames.length)$('pick').add(new Option(remoteID?'暂无其他共享':'未开始测试',''))
 }
 if(op==='ended'){let prev=watchTarget;leave();if(remoteID&&prev){waitForPeer(prev)}else{tab(true);msg('本机测试已结束')}}
 if(op==='refresh'){viewers=Math.max(1,viewers);if(remoteID)setTimeout(()=>{if(stream&&viewers&&!lost){const [h,f]=resolveMode();if(h!==mode[0]||f!==mode[1])changeQuality();else record()}},90);else record()}
}

let offline=false,kind='window',chosen,feed,seq=0,listSeq=0,items=[],timer
const pv=$('preview')
function tab(local){
 document.body.classList.toggle('viewingPeer',!!remoteID&&!local);window.refreshControls?.()
 $('watch').classList.toggle('stopBtn',!!remoteID&&watching)
 $('local').hidden=$('localBar').hidden=!local
 $('remote').hidden=$('remoteBar').hidden=local
 $('mine').classList.toggle('active',local);$('other').classList.toggle('active',!local);markView()
}
on('mine',()=>tab(true));on('other',()=>tab(false))
function state(){
 queueMicrotask(()=>window.updateTools?.())
 const busy=!!stream
 $('choose').disabled=busy&&!window.nativeReady?.()
 $('start').disabled=!feed||lost&&!busy;$('start').className=busy?'danger':'primary'
 $('start').textContent=remoteID?(busy?'停止共享':'开始共享'):(busy?'停止测试':'开始测试')
 $('status').textContent=busy?(remoteID?'● 正在共享':'● 本机测试中'):feed?'● 仅自己可见':''
 $('status').classList.toggle('live',busy)
 $('share').hidden=!busy;$('endPreview').disabled=!feed||busy;$('full').disabled=!feed
 $('blank').hidden=!!feed;pv.hidden=!feed
 $('selected').textContent=chosen?.[1]||'选择窗口或屏幕'
 $('selected').title=chosen?.[1]||''
 $('note').textContent=String(chosen?.[0]).startsWith('window:')?'只采集所选窗口。可单独勾选应用声音。':'整个屏幕会包含通知。系统声音包含所有应用的声音。'
}
function discard(){
 nativeStop()
 if(window.updateTools)monitor(null);
 clearTimeout(demoTimer);if(document.body.classList.contains("floating"))call("mini",false);
 seq++;if(feed)feed.getTracks().forEach(t=>t.stop())
 feed=null;chosen=null;pv.srcObject=null;$('dimensions').textContent='本机预览静音';state()
}
function stop(){
 version++;const old=rec;rec=null
 if(old&&old.state!=='inactive')old.stop()
 adaptive=Infinity;limit=0;rateNow=0;viewers=0;$('throughput').textContent=''
 window.hold=false;if(fullscreen)call('fullscreen',false);if(stream)send('stop')
 stream=null;discard()
}
on('endPreview',stop)

pv.onresize=()=>{if(feed&&pv.videoWidth)$('dimensions').textContent=pv.videoWidth+' × '+pv.videoHeight+'  ·  本机预览静音'}
async function capture(item){
 if(stream)return
 discard();let id=++seq
 const [src]=item
 mode=resolveMode()
 const [h,f]=mode
 $('status').textContent='正在获取画面…'
 try{
 const s=src==="demo"?demoStream(h,f):await nativePreview(src,h,f,mode[2],audioSelection(src))
 if(seq!==id){s.getTracks().forEach(t=>t.stop());return}
 feed=s;chosen=item
 const vt=s.getVideoTracks()[0]
 vt.onended=()=>{if(feed===s){stop();msg('画面来源已关闭，采集已停止')}}
 if(src==='demo'&&$('sound').checked&&!s.getAudioTracks().length){$('sound').checked=false;msg('系统声音不可用，当前仅预览画面')}
 pv.srcObject=new MediaStream([vt]);state();if(!isViewer())tab(true);pv.play().catch(()=>{})
 }catch(e){if(seq===id){stop();msg('无法采集，请还原窗口或重新选择来源。'+error(e))}}
}
function render(){
 const text=$('filter').value.toLowerCase()
 const cards=items.filter(x=>x[1].toLowerCase().includes(text)).map(([id,n,url])=>{
 const img=document.createElement(url?'img':'span')
 if(url)img.src=url;else {img.className='placeholder';img.textContent=n.slice(0,1)}
 return sourceCard(id,n,img)})
 $('sources').replaceChildren(...cards)
 if(!cards.length)$('sources').textContent='没有匹配的来源，请打开或还原窗口后刷新。'
}
async function openPicker(t){
 if(stream&&!nativeFeed)return
 selection.clear();audioKeys.clear();pickerState(t)
 if(!$('picker').open)$('picker').showModal()
 kind=t;const id=++listSeq
 $('apps').classList.toggle('active',t==='window');$('monitors').classList.toggle('active',t==='screen')
 $('filter').value='';$('filter').hidden=t==='screen'
 items=[];$('sources').textContent='正在读取…'
 try{
 const quick=await call('sources',t,false)
 if(id!==listSeq)return
 items=quick
 const active=new Set([chosen?.[0]].flat())
 for(const [key,name] of items){
   if(active.has(key))selection.set(key,name)
   if(sharedAudio.includes(key)&&$('sound').checked)audioKeys.add(key)
 }
 pickerState(t);render()
 const found=await call('sources',t,true)
 if(id!==listSeq)return
 const map=new Map(found.map(([id,n,url])=>[id,url]))
 for(const x of items)x[2]=map.get(x[0])||''
 const buttons=$('sources').querySelectorAll('[data-source]')
 for(const b of buttons){
 const url=map.get(b.dataset.source)
 if(url){const img=new Image();img.src=url;b.firstChild.replaceWith(img)}
 }
 }
 catch(e){$('sources').textContent=error(e)}
}
$('picker').onclose=()=>{listSeq++;items=[];$('sources').replaceChildren()}
$('filter').oninput=render
for(let k of ['apps','windows'])on(k,()=>openPicker('window'))
for(let k of ['monitors','displays'])on(k,()=>openPicker('screen'))
for(let k of ['refresh','choose'])on(k,()=>openPicker(kind))
on('close',()=>$('picker').close())
for(let id of ['quality','fps','rate'])$(id).onchange=changeQuality
$('sound').onchange=()=>changeSound()
on('start',async()=>{
 if(stream)return finishTest()
 if(!feed||offline||lost)return
 const v=++version,original=feed
 try{
 const mixed=new MediaStream(feed.getTracks())
 if(v!==version||!feed||mixed.getVideoTracks()[0].readyState!=='live')return
 stream=mixed;state();await call('command','start')
 if(v===version&&!remoteID){watching=true;watchTarget='本机回放';$('pick').disabled=true;await send('watch',watchTarget);tab(false)}
 }catch(e){stop();throw e}
})

function record(){
 if(!stream||lost||!viewers||window.hold)return
 if(rec&&rec.state!=='inactive')rec.stop()
 let first=true
 const rate=rateNow=throughput()
 if(nativeFeed){
   call('encode',true,mode[0],mode[1],rate)
   rec={state:'recording',stop(){this.state='inactive';call('encode',false)}}
   return
 }
 const audio=stream.getAudioTracks().length
 const mimeType='video/webm;codecs=vp8'+(audio?',opus':'')
 const m=rec=new MediaRecorder(stream,{mimeType,videoBitsPerSecond:rate*1000,audioBitsPerSecond:96000})
 m.ondataavailable=async e=>{
 if(!e.data.size)return
 const buf=new Uint8Array(await e.data.arrayBuffer())
 if(m!==rec)return
 let data=new Uint8Array(buf.length+2);data[0]=first?1:0;data[1]=audio;first=false;data.set(buf,2)
 window.sent=(window.sent||0)+buf.length;live.packet(data)
 }
 m.onerror=()=>{if(rec===m){stop();msg('编码失败，请降低画质')}}
 m.start(80)
}
function clear(){
 clearTimeout(syncTimer);syncTimer=null
 if(sb)sb.onupdateend=sb.onerror=null
 if(mse)mse.onsourceopen=null
 bufferTime=0;lastSeek=-Infinity
 q=[];sb=null;mse=null;primed=false;player.playbackRate=1;player.pause();player.removeAttribute('src');player.load()
 if(url)URL.revokeObjectURL(url);url=null
}
function leave(){
 if(fullscreen)call('fullscreen',false)
 $('watch').classList.remove('stopBtn');watching=false;waiting=watchTarget='';send('watch','');$('pick').disabled=false;clear();player.hidden=true;$('empty').hidden=false;$('empty').textContent=remoteID?'等待朋友开始共享':'先选择画面并开始本机测试';$('watch').textContent=remoteID?'观看':'开始回放'
}
on('watch',async()=>{
 if(watching){leave();tab(true);return}
 const code=$('pick').value
 if(!code)throw Error(remoteID?'请等待其他成员开播':'请先选择画面并开始测试')
 waiting='';watchTarget=code;watching=true
 try{$('pick').disabled=true;await send('watch',code);$('watch').textContent=remoteID?'停止观看':'停止回放';$('empty').textContent='正在缓冲…'}
 catch(e){leave();throw e}
})
let primed=false,trackKind=0,lastSeek=0,bufferTime=0
let syncTimer=null,lastSync=-Infinity
function pace(){
 if(!sb||sb.updating||!sb.buffered.length)return
 const ranges=sb.buffered,last=ranges.length-1,start=ranges.start(last),end=ranges.end(last)
 const goal=Number($('buffer').value),now=performance.now()
 bufferTime=Math.max(0,end-player.currentTime)
 if(!primed){
   if(end-start<goal)return
   if(bufferTime>goal+.12||start>player.currentTime+.03)player.currentTime=Math.max(start,end-goal)
   primed=true
   const active=mse
   player.play().catch(e=>{if(active===mse&&e.name!=='AbortError')msg('无法自动播放，请点击播放')})
   return
 }
 if(player.paused||player.seeking)return
 // 跨过分段断点，积压明显时直接追到直播边缘。小幅波动仅轻微调速。
 if((start>player.currentTime+.05||bufferTime>goal+.65)&&now-lastSeek>1200){
   player.currentTime=Math.max(start,end-goal)
   lastSeek=now
   return
 }
 const speed=bufferTime>goal+.15?1.06:bufferTime<goal*.48?.975:1
 if(player.playbackRate!==speed)player.playbackRate=speed
}
function pump(){
 if(!sb||sb.updating||mse?.readyState!=='open')return
 try{
   pace()
   if(!q.length)return
   if(sb.buffered.length&&player.currentTime-sb.buffered.start(0)>20){
     sb.remove(0,player.currentTime-6)
     return
   }
   const packet=q.shift()
   if(packet.reset){
     const end=sb.buffered.length?sb.buffered.end(sb.buffered.length-1):0
     sb.abort();sb.timestampOffset=end
   }
   sb.appendBuffer(packet.bytes)
 }catch(e){syncVideo(e.name)}
}
live.listen((k,d)=>{
 if(k==='audio')return voicePacket(d)
 if(k==='control')return control(d)
 if(watching){
 if(!mse&&!d[0])return
 rxBytes+=d.byteLength;if(d[0])rxStarted=performance.now()
 if(d==='close'){leave();msg('直播已结束或连接断开');return}
 const nextKind=d[0]&&d[1]&&new TextDecoder().decode(d.subarray(2,1026)).includes('SidebyAudioOnly')?2:d[1]
 const reset=d[0]&&sb&&mse?.readyState==='open'&&trackKind===nextKind
 if(d[0]&&!reset){
 clear();trackKind=nextKind;let m=mse=new MediaSource();player.src=url=URL.createObjectURL(m);player.hidden=trackKind===2;$('empty').hidden=!player.hidden;if(player.hidden)$('empty').textContent='正在收听应用声音'
 m.onsourceopen=()=>{
 if(m!==mse||sb)return
 sb=m.addSourceBuffer(trackKind===2?'audio/webm; codecs="opus"':'video/webm; codecs="vp8'+(d[1]?',opus':'')+'"')
 sb.onupdateend=pump;sb.onerror=()=>{if(m===mse)syncVideo(player.error?.message||'append')}
 pump()
 }
 }
 if(q.length>60){syncVideo('queue');return}
 q.push({bytes:d.slice(2),reset});pump()
 }
})

let lastFrame=null
setInterval(()=>{
 const stat=$('stats')
 if(!watching||!player.videoWidth||player.paused){stat.textContent='';lastFrame=null;return}
 const {totalVideoFrames:total,droppedVideoFrames:lost}=player.getVideoPlaybackQuality()
 const now=performance.now(),shown=total-lost
 if(lastFrame&&lastFrame.src===player.currentSrc&&shown>=lastFrame.shown){
 stat.textContent=player.videoWidth+' × '+player.videoHeight+' · '+Math.round((shown-lastFrame.shown)*1000/(now-lastFrame.now))+' FPS · '+Math.max(0,Math.round(bufferTime*1000))+' ms 缓冲'
 }
 lastFrame={now,shown,src:player.currentSrc}
},2000)

let lost=false,watchTarget='',waiting='',limit=0,adaptive=Infinity,rateNow=0,lastSlow=0,viewers=0,wasWatching=false
function directory(){if(!$('lobby').hidden&&!lost)send('list')}
setInterval(directory,4000)
on('reloadRooms',directory)
function renderRooms(rows){
 $('roomCount').textContent=rows.length+' 个房间'
 const box=$('rooms');box.replaceChildren()
 if(!rows.length){box.innerHTML='<div class="emptyList">还没有房间<small>创建房间，邀请朋友一起看。</small></div>';return}
 for(const [id,title,size,num,locked] of rows.sort((a,b)=>b[3]-a[3]||a[0].localeCompare(b[0]))){
 const btn=document.createElement('button'),l=document.createElement('span'),tag=document.createElement('small')
 l.textContent=title;l.title=title;tag.textContent=id+'  ·  '+size+'/8 人  ·  '+(num?num+' 路共享':'空闲')+(locked?'  ·  需密码':'')
 btn.append(l,tag);btn.onclick=()=>{
 $('number').value=id
 if(!$('nick').value.trim()){$('nick').focus();return msg('请填写昵称后加入')}
 if(locked){$('password').focus();return msg('输入房间密码后点击加入房间')}
 $('password').value='';$('join').click()
 };box.append(btn)
 }
}
function markView(){
 $('nowViewing').textContent=$('local').hidden&&watchTarget?'正在看 · '+watchTarget:'我的画面'
 const current=$('local').hidden?watchTarget:user
 for(const btn of $('people').querySelectorAll('.person'))btn.classList.toggle('viewing',btn.dataset.user===current)
}
function refreshMembers(members,mics){
 const box=$('people'),names=Object.keys(members).filter(n=>remoteID||n!=='本机回放')
 const scroll=box.scrollTop
 box.replaceChildren()
 names.sort((a,b)=>a===user?-1:b===user?1:Number(members[b])-Number(members[a]))
 $('memberCount').textContent=names.length
 for(const name of names){
 const self=name===user,live=members[name]
 const btn=document.createElement('button'),avatar=document.createElement('b'),meta=document.createElement('div'),nick=document.createElement('div'),state=document.createElement('small')
 btn.dataset.user=name;btn.className='person';btn.classList.toggle('broadcast',live);btn.classList.toggle('openMic',!!mics[name])
 const label=self?(live?'我的共享':'本机预览'):live?'正在共享':'未共享'
 btn.title=name+' · '+label;btn.setAttribute('aria-label',btn.title)
 avatar.textContent=Array.from(name)[0]?.toUpperCase()||'?'
 const hue=Array.from(name).reduce((v,c)=>(v*31+c.codePointAt(0))%360,211)
 avatar.style.background='linear-gradient(145deg,hsl('+hue+' 65% 63%),hsl('+(hue+30)+' 58% 40%))'
 nick.textContent=name+(self&&name!=='我'?' · 我':'');state.textContent=label
 meta.append(nick,state);btn.append(avatar,meta)
 btn.onclick=async()=>{
 if(self){if(watching||waiting)leave();waiting='';tab(true);return}
 if(!live){waitForPeer(name);return}
 if(watching&&watchTarget===name){tab(false);return}
 if(lost)return msg('正在重新连接')
 waiting='';watchTarget=name;watching=true;clear();applyMediaVolume()
 $('pick').value=name;$('pick').disabled=true;$('watch').textContent='停止观看'
 player.hidden=true;$('empty').hidden=false;$('empty').textContent='正在加载 '+name+' 的画面…'
 tab(false);await send('watch',name)
 }
 const wrap=document.createElement('div');wrap.className='memberRow';wrap.append(btn)
 if(!self&&remoteID)wrap.append(volumeControl(name),mediaControl(name))
 box.append(wrap)
 }
 box.scrollTop=scroll;markView()
 for(const [name,s] of speakers)if(!Object.hasOwn(members,name)){if(s.dec.state!=='closed')s.dec.close();s.gain?.disconnect();speakers.delete(name)}
}
function fold(v){
 document.body.classList.toggle('compact',v)
 $('fold').title=v?'展开成员栏':'折叠成员栏'
 $('fold').setAttribute('aria-expanded',String(!v))
 localStorage.setItem('sideby-fold',v?'1':'0')
}
$('fold').onclick=()=>fold(!document.body.classList.contains('compact'))
fold(localStorage.getItem('sideby-fold')==='1')


function haltRecord(){
 const m=rec;rec=null
 if(m&&m.state!=='inactive')m.stop()
}
function throughput(){
 if(!stream)return
 const cap=limit||Infinity
 const rate=Math.round(Math.min(mode[2],adaptive,cap))
 $('throughput').textContent=(rate/1000).toFixed(2)+' Mbps'+(rate<mode[2]?' · 已降码率':'')
 return rate
}
let rateTimer
function adjust(){
 clearTimeout(rateTimer)
 if(stream&&rateNow!==throughput())rateTimer=setTimeout(()=>{if(stream&&rateNow!==throughput())record()},400)
}
setInterval(()=>{
 if(stream&&!lost&&adaptive<Math.min(mode[2],limit||Infinity)&&Date.now()-lastSlow>25000){
 adaptive=Math.min(mode[2],Math.round(adaptive*1.22));updateBudget()
 }
},15000)
function syncVideo(reason){
 if(!watching||lost||(!remoteID&&window.hold))return
 clear();player.hidden=true;$('empty').hidden=false;$('empty').textContent='正在重新同步…'
 const target=watchTarget
 const resubscribe=()=>{
   syncTimer=null
   if(!watching||lost||(!remoteID&&window.hold)||target!==watchTarget||mse)return
   lastSync=performance.now()
   send('watch',target)
 }
 if(reason){
   console.warn('MSE',reason)
   syncTimer=setTimeout(resubscribe,Math.max(0,lastSync+1800-performance.now()))
 }else resubscribe()
}
function net(op,a){
 if(op==='rooms')renderRooms(a)
 if(op==='latency')$('network').textContent=a+' ms'
 if(op==='limit'){limit=a;updateBudget()}
 if(op==='slow'&&stream&&Date.now()-lastSlow>3000){
 lastSlow=Date.now();adaptive=Math.max(180,Math.round(throughput()*.68));updateBudget();msg('网络拥堵，已降低发送码率')
 }
 if(op==='offline'){viewers=0;$('mic').disabled=!micStream;
 lost=true;haltRecord();clear()
 $('status').textContent='连接中断 · 暂停发送';$('network').textContent='掉线'
 $('start').disabled=!stream;msg('连接中断 · '+a)
 }
 if(op==='retry')$('network').textContent='重连中 · '+a+' 秒'
 if(op==='backOnline'){lost=false;$('network').textContent='已连接';directory()}
 if(op==='failed'){document.body.classList.remove('inRoom');setMode('');profiles()}
 if(op==='failed'||op==='expired'){clear();$('pick').disabled=false;$('watch').textContent='观看';player.hidden=true;$('empty').hidden=false;
 closeAudio();stop();watching=false;watchTarget=waiting='';lost=false
 $('network').textContent='';show(op==='failed'?'login':'lobby');directory()
 msg('未能恢复原房间，请重新加入')
 }
}
function restore(){
 lost=false;$('mic').disabled=false;$('network').textContent='已恢复';state()
 if(stream)send('start')
 if(micStream)send('mic','on')
 if(watching)syncVideo()
 msg('已重新连接原房间')
}
function resolveMode(){
 const h=+$('quality').value,f=+$('fps').value,manual=+$('rate').value
 const ceiling=manual||Math.min(26000,Math.max(600,Math.round(7600*(h/1080)**1.4*(f/60)**.68)))
 const rate=Math.min(ceiling,limit||Infinity,adaptive)
 let size=h,fps=f
 const smooth=h===540&&f===120,detail=h===1080&&f===30
 if(!manual&&rate<ceiling){
 const sizes=[2160,1440,1080,900,720,540,480,360].filter(x=>x<=h)
 const frames=[120,90,60,50,45,30,24,15].filter(x=>x<=f)
 const cost=(x,y)=>3000*(x/1080)**1.65*(y/30)**.8
 let best=-Infinity
 for(const x of sizes)for(const y of frames){
 if(cost(x,y)>rate&&!(x===360&&y===15))continue
 const score=Math.log(x/h)*(detail?9:smooth?1:1.6)+Math.log(y/f)*(smooth?9:detail?1:1.3)
 if(score>best){best=score;size=x;fps=y}
 }
 }
 return [size,fps,ceiling]
}
function updateBudget(){
 clearTimeout(rateTimer)
 rateTimer=setTimeout(()=>{
 if(!stream||lost)return
 const [h,f]=resolveMode()
 if(h!==mode[0]||f!==mode[1])changeQuality()
 else if(rateNow!==throughput())record()
 },380)
}


function selectMode(){
 return ['quality','fps','rate'].map(id=>Number($(id).value))
}
async function changeQuality(){
 if(!feed)return
 const [h,f,rate]=resolveMode()
 if(chosen?.[0]==='demo'){
 if(mode[0]!==h||mode[1]!==f){
 clearTimeout(demoTimer);const prev=feed
 feed=demoStream(h,f);window.updateTools?.();pv.srcObject=feed;prev.getTracks().forEach(t=>t.stop())
 if(stream)stream=new MediaStream(feed.getTracks())
 }
 mode=[h,f,rate];if(stream)record();return
 }
 try{
 if(nativeFeed){mode=[h,f,rate];if(stream&&viewers&&!window.hold)record();else await call('quality',h,f);return}else await feed.getVideoTracks()[0].applyConstraints({height:{max:h,ideal:h},width:{max:Math.round(h*16/9),ideal:Math.round(h*16/9)},frameRate:{ideal:f,max:f}})
 mode=[h,f,rate]
 if(stream)record()
 }catch{msg('来源不支持此画质，请重新选择画面')}
}

let voiceCtx,micStream,micEpoch=0,muted=false
const speakers=new Map(),talking=new Map(),volumes=new Map()
function setVoiceGain(name){
 const state=speakers.get(name)
 if(state?.gain)state.gain.gain.setTargetAtTime(muted?0:(volumes.get(name)??100)/100,state.gain.context.currentTime,.012)
}
function volumeControl(name){
 const row=document.createElement('div'),slider=document.createElement('input'),readout=document.createElement('output')
 row.className='level';row.append('麦');slider.type='range';slider.min=0;slider.max=200;slider.step=5
 slider.value=volumes.get(name)??100
 slider.setAttribute('aria-label',name+' 的语音音量')
 function show(){
 const v=Number(slider.value)
 readout.textContent=v===0?'静音':v+'%'
 slider.title=name+' · '+readout.textContent+'，双击恢复 100%'
 slider.setAttribute('aria-valuetext',readout.textContent)
 slider.style.setProperty('--level',v/2+'%')
 }
 slider.oninput=()=>{volumes.set(name,Number(slider.value));setVoiceGain(name);show()}
 slider.ondblclick=()=>{slider.value=100;slider.oninput()}
 show();row.append(slider,readout);return row
}
function audioBus(){
 if(!voiceCtx){voiceCtx=new AudioContext({sampleRate:48000,latencyHint:'interactive'})}
 if(voiceCtx.state==='suspended')voiceCtx.resume()
 return voiceCtx
}
function setTalk(name,active){
 if(!active)return
 talking.set(name,Date.now()+420)
}
setInterval(()=>{
 for(const el of $('people').querySelectorAll('.person'))el.classList.toggle('talking',(talking.get(el.dataset.user)||0)>Date.now())
},150)
function micOff(signal=true){
 micEpoch++;micStream=null;call('mic',false)
 $('mic').checked=false;refreshControls()
 if(signal&&!lost)send('mic','off')
}
function closeAudio(){
 micOff(false)
 for(const s of speakers.values())if(s.dec.state!=='closed')s.dec.close()
 muted=false;$('mute').textContent='静音他人';mediaVolumes.clear();volumes.clear();talking.clear();speakers.clear();voiceCtx?.close();voiceCtx=null
}
$('mic').onchange=async()=>{
 if(!$('mic').checked)return micOff()
 const id=++micEpoch
 try{
   refreshControls()
   await call('mic',true,id)
 }catch(e){if(id===micEpoch){micOff();msg('开麦失败 · '+error(e))}}
}
function voicePacket(d){
 if(!voiceCtx||lost||d.length<4)return
 const n=d[1],name=new TextDecoder().decode(d.subarray(2,2+n))
 setTalk(name,d[n+2]===1)
 if(muted)return
 let state=speakers.get(name)
 if(!state){
 const ac=voiceCtx
 const gain=ac.createGain();gain.gain.value=muted?0:(volumes.get(name)??100)/100;gain.connect(ac.destination)
 state={time:0,ts:0,gain}
 state.dec=new AudioDecoder({output:frame=>{
 try{
 if(ac.state!=='running'||muted)return
 const b=ac.createBuffer(1,frame.numberOfFrames,frame.sampleRate)
 frame.copyTo(b.getChannelData(0),{planeIndex:0,format:'f32-planar'})
 const src=ac.createBufferSource();src.buffer=b;src.connect(state.gain)
 if(state.time<ac.currentTime||state.time>ac.currentTime+.36)state.time=ac.currentTime+.075
 src.start(state.time);state.time+=b.duration
 }finally{frame.close()}
 },error:()=>{gain.disconnect();if(speakers.get(name)===state)speakers.delete(name)}})
 state.dec.configure({codec:'opus',sampleRate:48000,numberOfChannels:1})
 speakers.set(name,state)
 }
 state.dec.decode(new EncodedAudioChunk({type:'key',timestamp:state.ts+=40000,data:d.subarray(n+3)}))
}
on('mute',()=>{muted=!muted;applyMediaVolume();for(const n of speakers.keys())setVoiceGain(n);$('mute').textContent=muted?'取消静音':'静音他人';if(!muted)audioBus()})

let fullscreen=false
function toggleFull(){
 if(fullscreen)return call('fullscreen',false)
 if($('desk').hidden||$('picker').open||$('help').open)return
 if($('local').hidden?player.hidden:pv.hidden)return msg('请先选择一个窗口或屏幕')
 return call('fullscreen',true)
}
function setFull(v){
 if(v)document.activeElement?.blur()
 fullscreen=v;document.body.classList.toggle('cinema',v)
 document.body.classList.remove('quiet')
 if(v)reveal()
}
let hideTimer
function reveal(){
 if(!fullscreen)return
 document.body.classList.remove('quiet');clearTimeout(hideTimer)
 hideTimer=setTimeout(()=>document.body.classList.add('quiet'),1900)
}
window.addEventListener('mousemove',reveal)
on('full',toggleFull);on('big',toggleFull);on('shrink',()=>call('fullscreen',false))
for(const v of [pv,player])v.ondblclick=e=>{e.preventDefault();toggleFull()}
on('min',()=>call('min'));on('max',()=>call('max'));on('quit',()=>call('quit'))
function back(){
 if($('removeProfile').open)return $('removeProfile').close();if($('editor').open)return $('editor').close();if($('picker').open)return $('picker').close()
 if(fullscreen)return call('fullscreen',false)
 if(!$('login').hidden)return returnPage()
 if(!$('desk').hidden)return $('exit').click()
 if(!$('lobby').hidden){if(remoteID)return manageServers();return enterStudio()}
}
on('back',back)
document.addEventListener('keydown',e=>{
 if(e.repeat||$('editor').open||$('removeProfile').open)return
 if(e.key==='F11'){e.preventDefault();toggleFull()}
 else if((e.altKey&&e.key==='ArrowLeft')||e.key==='Escape'&&(fullscreen||!$('login').hidden)){
 e.preventDefault();back()
 }
})
function enterStudio(){
 offline=false;user=$('nick').value.trim()||'我'
 $('room').textContent='';$('who').textContent='';$('copy').hidden=true
 show('desk');$('copy').hidden=true;$('exit').lastChild.textContent=' 房间列表';$('network').textContent='离线测试'
 $('mic').disabled=false;tab(true);state()
}


$('headline').textContent='本地房间 · 仅本次运行有效'
$('nick').value='我'
enterStudio()


let enabled=true,laneEnd=Array(6).fill(0)
function cleanDan(){
 $('dan').replaceChildren();$('say').value='';laneEnd.fill(0)
}
function toggleDan(value){
 enabled=value
 $('dan').hidden=!enabled
 $('danToggle').setAttribute('aria-pressed',String(value))
 $('danToggle').title=enabled?'隐藏弹幕':'显示弹幕'
 if(!enabled){cleanDan();disableLayer()}
}
$('danToggle').onclick=()=>toggleDan(!enabled)
$('chat').onsubmit=e=>{
 e.preventDefault()
 const text=$('say').value.trim()
 if(!text)return
 if(!enabled)toggleDan(true)
 if(remoteID)send('chat',text)
 drawLine(text)
 $('say').value='';if(fullscreen){$('say').blur();reveal()}
}
function drawLine(text){
 if(above){call('line',text,$('tone').value);return}
 const now=performance.now()
 const w=$('stage').clientWidth,h=$('stage').clientHeight
 const count=Math.max(1,Math.min(6,Math.floor(h*.56/38)))
 let lane=0
 for(let i=1;i<count;i++)if(laneEnd[i]<laneEnd[lane])lane=i
 if(laneEnd[lane]>now+3500){msg('弹幕较多，请稍后再发');return}
 const el=document.createElement('span');el.textContent=text;el.style.color=$('tone').value
 el.style.top=(18+lane*38)+'px';$('dan').append(el)
 const width=el.offsetWidth,delay=Math.max(0,laneEnd[lane]-now)
 const speed=Math.max(.14,w/6500)
 laneEnd[lane]=now+delay+(width+45)/speed
 const anim=el.animate([{transform:'translateX('+w+'px)'},{transform:'translateX(-'+(width+4)+'px)'}],{duration:(w+width+4)/speed,delay,fill:'both'})
 anim.onfinish=()=>el.remove()
}
document.addEventListener('keydown',e=>{
 if(e.isComposing||$('desk').hidden||$('picker').open)return
 if(e.key==='Enter'&&e.target!==$('say')&&(fullscreen||!['INPUT','BUTTON','SELECT'].includes(e.target.tagName))){e.preventDefault();reveal();$('say').focus()}
})
$('say').addEventListener('focus',reveal)
new MutationObserver(()=>{if($('desk').hidden){cleanDan();disableLayer()}}).observe($('desk'),{attributes:true,attributeFilter:['hidden']})

const feedback=new Map()
let pingMs=null,rxBytes=0,rxStarted=0,watchSample=null
function statsControl(op,a,b,c,d,e){
 if(op==='latency')pingMs=Number(a)
 if(['left','room','offline','expired','failed'].includes(op)){feedback.clear();pingMs=null;rxBytes=0;watchSample=null}
 if(op==='people'){
 for(const name of feedback.keys())if(!Object.hasOwn(a,name)||!b)feedback.delete(name)
 }
 if(op==='viewer'&&remoteID&&stream&&typeof a==='string'&&[b,c,d,e].every(Number.isFinite)){
 feedback.set(a,{fps:b,rate:c,buffer:d,ping:e,time:performance.now()})
 }
}
function metricTick(now,dt,inFps,output,rate){
 let received=Math.round(rxBytes*8/1000/dt);rxBytes=0
 let playing=watching&&player.videoWidth&&url===prevURL&&!player.paused&&now-rxStarted>1200
 if(remoteID&&playing&&!lost&&watchTarget&&watchSample===watchTarget){
 const fps=Math.max(0,Math.min(360,Math.round((output-prevRate)/dt)))
 send('viewer',watchTarget,String(fps),String(received),String(Math.max(0,Math.min(60000,Math.round(bufferTime*1000)))),String(pingMs??-1))
 }
 watchSample=watchTarget
 const map=new Map()
 for(const [name,x] of feedback){
 if(now-x.time>3600||!stream||!viewers||window.hold){feedback.delete(name);continue}
 map.set(name,x)
 }
 for(const btn of $('people').querySelectorAll('.person')){
 const sample=map.get(btn.dataset.user)
 let label=btn.querySelector('em')
 if(!sample){label?.remove();continue}
 if(!label){label=document.createElement('em');btn.querySelector('div').append(label)}
 label.textContent=sample.fps+' fps · '+(sample.rate/1000).toFixed(2)+' Mbps'
 btn.title=btn.dataset.user+' 正在观看 · '+label.textContent
 }
 const fpsEl=$('outFPS'),delayEl=$('loss'),bpsEl=$('bps')
 const use=(el,value,hint)=>{el.textContent=value;el.title=hint}
 use(bpsEl,stream&&rec?rate.toFixed(2)+' Mbps':'—','本机过去一秒实际生成的音视频数据量')
 let fps=null,delay=null,label=''
 if(isViewer()){viewerStats(playing,output,received,dt);return}
 setMetricLabels(['采集帧率','预计帧率','预计延迟'])
 const idle=remoteID&&stream&&!viewers&&!watching&&!lost
 $('metrics').classList.toggle('idle',!!idle)
 $('idleMsg').textContent=window.hold?'编码已手动暂停':'暂无观众 · 有人观看后自动开始编码'
 if(idle)use(bpsEl,'0 Mbps','当前未发送视频，语音仍可独立使用')
 if(stream&&rec&&!window.hold&&viewers){
 const samples=[...map.values()]
 const avg=k=>samples.reduce((sum,x)=>sum+x[k],0)/samples.length
 if(samples.length){
 fps=Math.round(avg('fps'))
 label=samples.length+' 位观众回传的实际播放帧率均值，接收码率均值 '+(avg('rate')/1000).toFixed(2)+' Mbps'
 if(pingMs!==null&&samples.every(x=>x.ping>=0))delay=Math.round(40+1000/Math.max(1,mode[1])+avg('buffer')+(pingMs+avg('ping'))/2)
 }else if(!remoteID&&playing){
 fps=Math.max(0,Math.round((output-prevRate)/dt))
 delay=Math.round(Math.max(0,bufferTime)*1000+40+1000/mode[1])
 label='本机编码回放测试，不包含网络'
 }else if(remoteID&&Number.isFinite(inFps)&&rate>0){
 fps=Math.min(mode[1],inFps)
 label='没有观众回传，按采集帧率和当前编码上限估计，未计入观众丢帧'
 if(pingMs!==null)delay=Math.round(450+40+1000/mode[1]+pingMs)
 }
 }else if(remoteID&&(!stream||!viewers)&&playing){
 fps=Math.max(0,Math.round((output-prevRate)/dt))
 if(pingMs!==null)delay=Math.round(Math.max(bufferTime,0)*1000+40+pingMs+1000/Math.max(1,fps))
 label='本机作为观众的播放帧率'
 use(bpsEl,(received/1000).toFixed(2)+' Mbps','本机实际接收的音视频码率')
 }
 $('rateTitle').textContent=remoteID&&(!stream||!viewers)&&watching?'接收码率':'编码速率'
 use(fpsEl,fps===null?'—':(map.size||!remoteID||!stream?'':'≈ ')+fps+' fps',label||'开始测试或有观众观看后显示')
 use(delayEl,delay===null?'—':'≈ '+delay+' ms',delay===null?'等待数据':label+'。延迟按封包、帧间隔、缓冲和网络往返时间估计，无回传时假定双方网络相似、缓冲 450 ms。')
}
