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
 $('landing').hidden=id==='lobby';$('directory').hidden=id!=='lobby'
 $('mute').hidden=true;document.body.dataset.page=id

 $('welcome').hidden=id==='desk';for(const n of ['login','lobby','desk'])$(n).hidden=n!==id
 for(const n of ['copy','exit'])$(n).hidden=id!=='desk'
 $('logout').hidden=id!=='lobby'
 if(id!=='desk'){$('room').textContent=$('who').textContent=''}
}
on('logout',()=>show('login'))
for(const action of ['create','join'])on(action,async()=>{
 const n=$('nick').value.trim(),id=$('number').value.trim()
 if(!n||n==='本机回放')throw Error('请更换昵称')
 if(action==='join'&&!/^\d{6}$/.test(id))throw Error('请输入六位房间号')
 await send(action,n,id,$('password').value,$('titleRoom').value.trim())
})
on('copy',async()=>{await call('copy',$('room').textContent);msg('已复制房间号，密码请另行告知')})
on('exit',async()=>{closeAudio();stop();if(offline)return location.reload();leave();await send('leave')})
async function control([op,a,b,c,title]){
 net(op,a)
 if(op==='fullscreen')return setFull(a)
 if(op==='mini'){document.body.classList.toggle('floating',a);return}
 if(op==='overlayOff'){setLayer(false);return}
 if(op==='zoom'){$('max').title=a?'还原':'最大化';$('max').classList.toggle('restore',a);return}
 if(op==='back')return back()
 if(op==='error')return msg(a)
 if(op==='disconnect'){location.reload();return}
 if(op==='left'){$('people').replaceChildren();waiting='';show('lobby');directory();$('number').value='';msg('');return}
 if(op==='room'){
 if(lost){restore();return}
 $('mic').disabled=false;audioBus();$('room').title=title||'';user=b;$('room').textContent=a;$('who').textContent=user;$('password').value='';show('desk');msg('')
 $('exit').lastChild.textContent=' 退出房间';tab(true);state()
 }
 if(op==='people'){
 let names=Object.keys(a),old=$('pick').value
 refreshMembers(a,c||{})
 viewers=b;if(!b){haltRecord();$('throughput').textContent=''};$('count').textContent='本机编码'
 const liveNames=names.filter(n=>n!==user&&a[n])
 $('pick').replaceChildren(...liveNames.map(n=>new Option(n,n)))
 if(liveNames.includes(old))$('pick').value=old
 if(waiting&&liveNames.includes(waiting)){watching=true;watchTarget=waiting;waiting='';$('pick').value=watchTarget;$('pick').disabled=true;$('watch').textContent='停止回放';syncVideo()}
 if(!liveNames.length)$('pick').add(new Option('未开始测试',''))
 }
 if(op==='ended'){leave();tab(true);msg('本机测试已结束')}
 if(op==='refresh'){viewers=Math.max(1,viewers);record()}
}

let offline=false,kind='window',chosen,feed,seq=0,listSeq=0,items=[],timer
const pv=$('preview')
function tab(local){
 $('local').hidden=$('localBar').hidden=!local
 $('remote').hidden=$('remoteBar').hidden=local
 $('mine').classList.toggle('active',local);$('other').classList.toggle('active',!local)
}
on('mine',()=>tab(true));on('other',()=>tab(false))
function state(){
 queueMicrotask(()=>window.updateTools?.())
 const busy=!!stream
 for(let id of ['choose','sound'])$(id).disabled=busy||(offline&&id==='mic')
 $('start').disabled=!feed||lost&&!busy;$('start').className=busy?'danger':'primary'
 $('start').textContent=busy?'停止测试':'开始测试'
 $('status').textContent=busy?'● 本机测试中':feed?'● 仅自己可见':'未采集'
 $('status').classList.toggle('live',busy)
 $('share').hidden=!busy;$('endPreview').disabled=!feed||busy;$('full').disabled=!feed
 $('blank').hidden=!!feed;pv.hidden=!feed
 $('selected').textContent=chosen?.[1]||'选择窗口或屏幕'
 $('selected').title=chosen?.[1]||''
 $('note').textContent=chosen?.[0].startsWith('window:')?'仅采集所选窗口。系统声音包含所有应用，回放默认静音。':'整个屏幕会包含通知。系统声音包含所有应用的声音。'
}
function discard(){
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
 mode=selectMode()
 const [h,f]=mode
 $('status').textContent='正在获取画面…'
 try{
 if(src!=='demo')await call('select',src)
 const s=src==="demo"?demoStream(h,f):await navigator.mediaDevices.getDisplayMedia({video:{height:{ideal:h,max:h},width:{ideal:Math.round(h*16/9),max:Math.round(h*16/9)},frameRate:{ideal:f,max:f}},audio:$('sound').checked})
 if(seq!==id){s.getTracks().forEach(t=>t.stop());return}
 feed=s;chosen=item
 const vt=s.getVideoTracks()[0]
 vt.onended=()=>{if(feed===s){stop();msg('画面来源已关闭，采集已停止')}}
 if($('sound').checked&&!s.getAudioTracks().length){$('sound').checked=false;msg('系统声音不可用，当前仅预览画面')}
 pv.srcObject=new MediaStream([vt]);state();tab(true);await pv.play()
 }catch(e){if(seq===id){stop();msg('无法采集，请还原窗口或重新选择来源。'+error(e))}}
}
function render(){
 const text=$('filter').value.toLowerCase()
 const cards=items.filter(x=>x[1].toLowerCase().includes(text)).map(([id,n,url])=>{
 const b=document.createElement('button'),img=document.createElement(url?'img':'span')
 if(url)img.src=url;else {img.className='placeholder';img.textContent=n.slice(0,1)}
 b.dataset.source=id;b.append(img,document.createTextNode(n));b.title=n;b.onclick=()=>{
 $('picker').close();$('sound').checked=id.startsWith('screen:');capture([id,n])
 }
 return b})
 $('sources').replaceChildren(...cards)
 if(!cards.length)$('sources').textContent='没有匹配的来源，请打开或还原窗口后刷新。'
}
async function openPicker(t){
 if(stream)return
 if(!$('picker').open)$('picker').showModal()
 kind=t;const id=++listSeq
 $('apps').classList.toggle('active',t==='window');$('monitors').classList.toggle('active',t==='screen')
 $('filter').value='';$('filter').hidden=t==='screen'
 items=[];$('sources').textContent='正在读取…'
 try{
 const quick=await call('sources',t,false)
 if(id!==listSeq)return
 items=quick;render()
 const found=await call('sources',t,true)
 if(id!==listSeq)return
 const map=new Map(found.map(([id,n,url])=>[id,url]))
 for(const x of items)x[2]=map.get(x[0])||''
 const buttons=$('sources').querySelectorAll('button')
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
for(let k of ['sound'])$(k).onchange=()=>{if(chosen&&!stream)capture(chosen)}
on('start',async()=>{
 if(stream)return finishTest()
 if(!feed||offline||lost)return
 const v=++version,original=feed
 try{
 const mixed=new MediaStream(feed.getTracks())
 if(v!==version||!feed||mixed.getVideoTracks()[0].readyState!=='live')return
 stream=mixed;state();await call('command','start')
 if(v===version){watching=true;watchTarget='本机回放';$('pick').disabled=true;await send('watch',watchTarget);tab(false)}
 }catch(e){stop();throw e}
})

function record(){
 if(!stream||lost||!viewers||window.hold)return
 if(rec&&rec.state!=='inactive')rec.stop()
 let first=true
 const rate=rateNow=throughput()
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
 q=[];sb=null;mse=null;primed=false;player.playbackRate=1;player.pause();player.removeAttribute('src');player.load()
 if(url)URL.revokeObjectURL(url);url=null
}
function leave(){
 if(fullscreen)call('fullscreen',false)
 watching=false;waiting=watchTarget='';send('watch','');$('pick').disabled=false;clear();player.hidden=true;$('empty').hidden=false;$('empty').textContent='先选择画面并开始本机测试';$('watch').textContent='开始回放'
}
on('watch',async()=>{
 if(watching)return leave()
 const code=$('pick').value
 if(!code)throw Error('请先选择画面并开始测试')
 waiting='';watchTarget=code;watching=true
 try{$('pick').disabled=true;await send('watch',code);$('watch').textContent='停止回放';$('empty').textContent='正在缓冲…'}
 catch(e){leave();throw e}
})
let primed=false,withAudio=false,lastSeek=0,bufferTime=0
function pace(){
 if(!sb||sb.updating||!sb.buffered.length)return
 const end=sb.buffered.end(sb.buffered.length-1),goal=Number($('buffer').value)
 bufferTime=end-player.currentTime
 if(!primed){
 if(bufferTime>=goal){primed=true;player.play().catch(()=>{})}
 return
 }
 if(player.paused)return
 if(bufferTime>goal+2.5&&performance.now()-lastSeek>5000){player.currentTime=end-goal;lastSeek=performance.now();return}
 const speed=bufferTime>goal+.36?1.045:bufferTime<goal*.55?.965:1
 if(player.playbackRate!==speed)player.playbackRate=speed
}
function pump(){
 pace()
 if(!sb||sb.updating||!q.length)return
 try{
 if(sb.buffered.length){
 let end=sb.buffered.end(sb.buffered.length-1)
 
 if(player.currentTime-sb.buffered.start(0)>20){sb.remove(0,player.currentTime-6);return}
 }
 const packet=q.shift()
 if(packet.reset&&sb.buffered.length){
 const end=sb.buffered.end(sb.buffered.length-1)
 sb.abort();sb.timestampOffset=end
 }
 sb.appendBuffer(packet.bytes)
 }catch(e){syncVideo()}
}
live.listen((k,d)=>{
 if(k==='audio')return voicePacket(d)
 if(k==='control')return control(d)
 if(watching){
 if(!mse&&!d[0])return
 if(d==='close'){leave();msg('直播已结束或连接断开');return}
 const reset=d[0]&&sb&&mse?.readyState==='open'&&withAudio===!!d[1]
 if(d[0]&&!reset){
 clear();withAudio=!!d[1];let m=mse=new MediaSource();player.src=url=URL.createObjectURL(m);player.hidden=false;$('empty').hidden=true
 m.onsourceopen=()=>{
 if(m!==mse||sb)return
 sb=m.addSourceBuffer('video/webm; codecs="vp8'+(d[1]?',opus':'')+'"')
 sb.onupdateend=pump;sb.onerror=()=>{if(m===mse){syncVideo()}}
 pump()
 }
 }
 if(q.length>60){syncVideo();return}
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
 if(!rows.length){box.textContent='还没有房间，创建一个邀请朋友吧。';return}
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
function refreshMembers(members,mics){
 const box=$('people');box.replaceChildren()
 for(const name of Object.keys(members).filter(n=>n!=='本机回放'&&n!==user)){
 const el=document.createElement('span');el.dataset.user=name
 el.textContent=name+(name===user?' (我)':'')+(members[name]?' · 共享':'')
 box.append(el)
 }
 for(const [name,s] of speakers)if(!Object.hasOwn(members,name)){if(s.dec.state!=='closed')s.dec.close();speakers.delete(name)}
}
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
 if(stream&&!lost&&adaptive<mode[2]&&Date.now()-lastSlow>25000){
 adaptive=Math.min(mode[2],Math.round(adaptive*1.16));adjust()
 }
},15000)
function syncVideo(){
 if(!watching||lost||window.hold)return
 clear();player.hidden=true;$('empty').hidden=false;$('empty').textContent='正在重新同步…'
 send('watch',watchTarget)
}
function net(op,a){
 if(op==='rooms')renderRooms(a)
 if(op==='latency')$('network').textContent=a+' ms'
 if(op==='limit'){limit=a;adjust()}
 if(op==='slow'&&stream&&Date.now()-lastSlow>3000){
 lastSlow=Date.now();adaptive=Math.max(180,Math.round(throughput()*.68));adjust();msg('网络拥堵，已降低发送码率')
 }
 if(op==='offline'){viewers=0;$('mic').disabled=!micStream;
 lost=true;haltRecord();clear()
 $('status').textContent='连接中断 · 暂停发送';$('network').textContent='掉线'
 $('start').disabled=!stream;msg('连接中断 · '+a)
 }
 if(op==='retry')$('network').textContent='重连中 · '+a+' 秒'
 if(op==='back'){lost=false;$('network').textContent='已连接';directory()}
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
function selectMode(){
 return ['quality','fps','rate'].map(id=>Number($(id).value))
}
async function changeQuality(){
 if(!feed)return
 const [h,f,rate]=selectMode()
 if(chosen?.[0]==='demo'){
 if(mode[0]!==h||mode[1]!==f){
 clearTimeout(demoTimer);const prev=feed
 feed=demoStream(h,f);window.updateTools?.();pv.srcObject=feed;prev.getTracks().forEach(t=>t.stop())
 if(stream)stream=new MediaStream(feed.getTracks())
 }
 mode=[h,f,rate];if(stream)record();return
 }
 try{
 await feed.getVideoTracks()[0].applyConstraints({height:{max:h,ideal:h},width:{max:Math.round(h*16/9),ideal:Math.round(h*16/9)},frameRate:{ideal:f,max:f}})
 mode=[h,f,rate];adaptive=Infinity
 if(stream)record()
 }catch{msg('来源不支持此画质，请重新选择画面')}
}

let voiceCtx,encoder,inputNode,micStream,micEpoch=0,worklet,clock=0,muted=false
const speakers=new Map(),talking=new Map()
function audioBus(){
 if(!voiceCtx){voiceCtx=new AudioContext({sampleRate:48000,latencyHint:'interactive'});worklet=null}
 if(voiceCtx.state==='suspended')voiceCtx.resume()
 return voiceCtx
}
function setTalk(name,active){
 if(!active)return
 talking.set(name,Date.now()+420)
}
setInterval(()=>{
 for(const el of $('people').children)el.classList.toggle('talking',(talking.get(el.dataset.user)||0)>Date.now())
},150)
function micOff(signal=true){
 micEpoch++
 if(encoder&&encoder.state!=='closed')encoder.close()
 encoder=null;inputNode?.disconnect();inputNode=null
 micStream?.getTracks().forEach(t=>t.stop());micStream=null
 $('mic').checked=false;$('micLabel').textContent='麦克风'
 if(signal&&!lost)send('mic','off')
}
function closeAudio(){
 micOff(false)
 for(const s of speakers.values())if(s.dec.state!=='closed')s.dec.close()
 speakers.clear();voiceCtx?.close();voiceCtx=null;worklet=null
}
$('mic').onchange=async()=>{
 if(!$('mic').checked)return micOff()
 const id=++micEpoch
 try{
 const ac=audioBus()
 await (worklet??=ac.audioWorklet.addModule('mic.js'))
 if(id!==micEpoch)return
 const s=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1}})
 if(id!==micEpoch){s.getTracks().forEach(t=>t.stop());return}
 micStream=s;s.getAudioTracks()[0].onended=()=>{if(micStream===s)micOff()}
 encoder=new AudioEncoder({output:chunk=>{
 if(id!==micEpoch||lost)return
 const data=new Uint8Array(chunk.byteLength+2);data[0]=2;data[1]=(talking.get(user)||0)>Date.now()?1:0
 chunk.copyTo(data.subarray(2));live.packet(data)
 },error:()=>{if(id===micEpoch){micOff();msg('语音编码失败')}}})
 encoder.configure({codec:'opus',numberOfChannels:1,sampleRate:48000,bitrate:24000,opus:{frameDuration:40000}})
 const node=inputNode=new AudioWorkletNode(ac,'room-mic',{channelCount:1,channelCountMode:'explicit'})
 node.port.onmessage=({data})=>{
 if(id!==micEpoch||lost||!encoder||encoder.encodeQueueSize>4)return
 let sum=0;for(const x of data)sum+=x*x
 setTalk(user,sum/data.length>.00012)
 const frame=new AudioData({format:'f32',sampleRate:48000,numberOfFrames:data.length,numberOfChannels:1,timestamp:clock+=40000,data})
 encoder.encode(frame);frame.close()
 }
 ac.createMediaStreamSource(s).connect(node);node.connect(ac.destination)
 $('micLabel').textContent='麦克风已开启';send('mic','on')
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
 state={time:0,ts:0}
 state.dec=new AudioDecoder({output:frame=>{
 try{
 if(ac.state!=='running'||muted)return
 const b=ac.createBuffer(1,frame.numberOfFrames,frame.sampleRate)
 frame.copyTo(b.getChannelData(0),{planeIndex:0,format:'f32-planar'})
 const src=ac.createBufferSource();src.buffer=b;src.connect(ac.destination)
 if(state.time<ac.currentTime||state.time>ac.currentTime+.36)state.time=ac.currentTime+.075
 src.start(state.time);state.time+=b.duration
 }finally{frame.close()}
 },error:()=>speakers.delete(name)})
 state.dec.configure({codec:'opus',sampleRate:48000,numberOfChannels:1})
 speakers.set(name,state)
 }
 state.dec.decode(new EncodedAudioChunk({type:'key',timestamp:state.ts+=40000,data:d.subarray(n+3)}))
}
on('mute',()=>{muted=!muted;$('mute').textContent=muted?'恢复语音':'静音他人';if(!muted)audioBus()})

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
 if($('picker').open)return $('picker').close()
 if(fullscreen)return call('fullscreen',false)
 if(!$('login').hidden){$('password').value='';show('lobby');directory();return}
 if(!$('desk').hidden)return $('exit').click()
 if(!$('lobby').hidden)return enterStudio()
}
on('back',back)
document.addEventListener('keydown',e=>{
 if(e.repeat)return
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
on('demo',()=>{show('lobby');directory()})
on('returnStudio',enterStudio)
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
 if(above){call('line',text,$('tone').value);$('say').value='';if(fullscreen)$('say').blur();return}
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
 $('say').value='';if(fullscreen){$('say').blur();reveal()}
}
document.addEventListener('keydown',e=>{
 if(e.isComposing||$('desk').hidden||$('picker').open)return
 if(e.key==='Enter'&&e.target!==$('say')&&(fullscreen||!['INPUT','BUTTON','SELECT'].includes(e.target.tagName))){e.preventDefault();reveal();$('say').focus()}
})
$('say').addEventListener('focus',reveal)
new MutationObserver(()=>{if($('desk').hidden){cleanDan();disableLayer()}}).observe($('desk'),{attributes:true,attributeFilter:['hidden']})
