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
 $('welcome').hidden=id==='desk';for(const n of ['login','lobby','desk'])$(n).hidden=n!==id
 for(const n of ['copy','exit'])$(n).hidden=id!=='desk'
 $('logout').hidden=id!=='lobby'
 if(id!=='desk'){$('room').textContent=$('who').textContent=''}
}
async function saved(){
 const a=await call('saved')
 $('address').value=a;$('forget').hidden=!a
 $('token').placeholder=a?'已记住此服务器，如需更新请粘贴新 Token':'粘贴完整 Token'
}
saved()
on('forget',async()=>{await call('forget');$('token').value='';await saved()})
$('form').onsubmit=async e=>{
 e.preventDefault();$('signin').disabled=true
 try{
 $('headline').textContent=await call('server',$('address').value,$('token').value.trim(),$('remember').checked)
 $('token').value='';show('lobby');$('nick').focus();msg('')
 }catch(e){msg(error(e))}finally{$('signin').disabled=false}
}
on('logout',async()=>{await call('logout');location.reload()})
for(const action of ['create','join'])on(action,async()=>{
 const n=$('nick').value.trim(),id=$('number').value.trim()
 if(!n)throw Error('请填写昵称')
 if(action==='join'&&!/^\d{6}$/.test(id))throw Error('请输入六位房间号')
 await send(action,n,id,$('password').value)
})
on('copy',async()=>{await call('copy',$('room').textContent);msg('已复制房间号，密码请另行告知')})
on('exit',async()=>{stop();if(offline)return location.reload();leave();await send('leave')})
async function control([op,a,b]){
 if(op==='error')return msg(a)
 if(op==='disconnect'){location.reload();return}
 if(op==='left'){show('lobby');$('number').value='';msg('');return}
 if(op==='room'){
 user=b;$('room').textContent=a;$('who').textContent=user;$('password').value='';show('desk');msg('')
 tab(true);state()
 }
 if(op==='people'){
 let names=Object.keys(a),old=$('pick').value
 $('other').lastChild.textContent=' 观看朋友 · '+names.filter(n=>n!==user&&a[n]).length; $('people').textContent='房间成员 · '+names.map(n=>n+(a[n]?'（共享中）':'')).join('、')
 $('count').textContent='直播中 · '+b+' 人观看'
 const liveNames=names.filter(n=>n!==user&&a[n])
 $('pick').replaceChildren(...liveNames.map(n=>new Option(n,n)))
 if(liveNames.includes(old))$('pick').value=old
 if(!liveNames.length)$('pick').add(new Option('暂无其他共享',''))
 }
 if(op==='ended'){leave();msg('对方已停止共享')}
 if(op==='refresh')record()
}

let offline=false,kind='window',chosen,feed,seq=0,listSeq=0,items=[],timer
const pv=$('preview')
function tab(local){
 $('local').hidden=$('localBar').hidden=!local
 $('remote').hidden=$('remoteBar').hidden=local
 $('mine').classList.toggle('active',local);$('other').classList.toggle('active',!local)
}
on('mine',()=>tab(true));on('other',()=>tab(false))
on('offline',()=>{
 offline=true;show('desk');$('copy').hidden=$('other').hidden=$('people').hidden=$('start').hidden=true
 $('exit').textContent='返回连接';$('mic').disabled=true;$('who').textContent='离线预览'
 $('blank').querySelector('p').textContent='画面只在本机显示，无需连接服务器。'
})
function state(){
 const busy=!!stream
 for(let id of ['choose','quality','sound','mic'])$(id).disabled=busy||(offline&&id==='mic')
 $('start').disabled=!feed;$('start').className=busy?'danger':'primary'
 $('start').textContent=busy?'停止共享':'开始共享'
 $('status').textContent=busy?'● 正在共享':feed?'● 仅自己可见':'未采集'
 $('status').classList.toggle('live',busy)
 $('share').hidden=!busy;$('endPreview').disabled=!feed||busy;$('full').disabled=!feed
 $('blank').hidden=!!feed;pv.hidden=!feed
 $('selected').textContent=chosen?.[1]||'选择窗口或屏幕'
 $('selected').title=chosen?.[1]||''
 $('note').textContent=chosen?.[0].startsWith('window:')?'只分享所选窗口。开启系统声音会传出所有应用的声音。':'整个屏幕会包含通知。系统声音包含所有应用的声音。'
}
function discard(){
 seq++;if(feed)feed.getTracks().forEach(t=>t.stop())
 feed=null;chosen=null;pv.srcObject=null;$('dimensions').textContent='本机预览静音';state()
}
function stop(){
 version++;const old=rec;rec=null
 if(old&&old.state!=='inactive')old.stop()
 tracks.forEach(t=>t.stop());tracks=[];ctx?.close();ctx=null
 if(stream)send('stop')
 stream=null;discard()
}
on('endPreview',stop)
on('full',()=>pv.requestFullscreen())
pv.ondblclick=()=>pv.requestFullscreen()
pv.onresize=()=>{if(feed&&pv.videoWidth)$('dimensions').textContent=pv.videoWidth+' × '+pv.videoHeight+'  ·  本机预览静音'}
async function capture(item){
 if(stream)return
 discard();let id=++seq
 const [src]=item
 mode=$('quality').value.split(',').map(Number)
 const [h,f]=mode
 $('status').textContent='正在获取画面…'
 try{
 await call('select',src)
 const s=await navigator.mediaDevices.getDisplayMedia({video:{height:{ideal:h,max:h},width:{ideal:Math.round(h*16/9),max:Math.round(h*16/9)},frameRate:{ideal:f,max:f}},audio:$('sound').checked})
 if(seq!==id){s.getTracks().forEach(t=>t.stop());return}
 feed=s;chosen=item
 const vt=s.getVideoTracks()[0]
 vt.onended=()=>{if(feed===s){stop();msg('画面来源已关闭，共享已停止')}}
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
for(let k of ['quality','sound'])$(k).onchange=()=>{if(chosen&&!stream)capture(chosen)}
on('start',async()=>{
 if(stream)return stop()
 if(!feed||offline)return
 const v=++version,original=feed
 try{
 const mixed=new MediaStream(feed.getTracks())
 if($('mic').checked){
 const mic=await navigator.mediaDevices.getUserMedia({audio:true})
 if(v!==version||original!==feed){mic.getTracks().forEach(t=>t.stop());return}
 tracks=mic.getTracks();ctx=new AudioContext();await ctx.resume()
 if(v!==version)return
 const dest=ctx.createMediaStreamDestination()
 for(const t of [...mixed.getAudioTracks(),...tracks]){ctx.createMediaStreamSource(new MediaStream([t])).connect(dest);mixed.removeTrack(t)}
 mixed.addTrack(dest.stream.getAudioTracks()[0])
 }
 if(v!==version||!feed||mixed.getVideoTracks()[0].readyState!=='live')return
 stream=mixed;state();await call('command','start')
 if(v===version)record()
 }catch(e){stop();throw e}
})

function record(){
 if(!stream)return
 if(rec&&rec.state!=='inactive')rec.stop()
 let first=true
 const [height,fps,rate]=mode
 const audio=stream.getAudioTracks().length
 const mimeType='video/webm;codecs=vp8'+(audio?',opus':'')
 const m=rec=new MediaRecorder(stream,{mimeType,videoBitsPerSecond:rate*1000,audioBitsPerSecond:96000})
 m.ondataavailable=async e=>{
 if(!e.data.size)return
 const buf=new Uint8Array(await e.data.arrayBuffer())
 if(m!==rec)return
 let data=new Uint8Array(buf.length+2);data[0]=first?1:0;data[1]=audio;first=false;data.set(buf,2)
 live.packet(data)
 }
 m.onerror=()=>{if(rec===m){stop();msg('编码失败，请降低画质')}}
 m.start(120)
}
function clear(){
 q=[];sb=null;mse=null;player.pause();player.removeAttribute('src');player.load()
 if(url)URL.revokeObjectURL(url);url=null
}
function leave(){
 watching=false;send('watch','');$('pick').disabled=false;clear();player.hidden=true;$('empty').hidden=false;$('empty').textContent='等待房间成员共享屏幕';$('watch').textContent='加入观看'
}
on('watch',async()=>{
 if(watching)return leave()
 const code=$('pick').value
 if(!code)throw Error('等待其他成员开始共享')
 watching=true
 try{$('pick').disabled=true;await send('watch',code);$('watch').textContent='退出观看';$('empty').textContent='正在缓冲…'}
 catch(e){leave();throw e}
})
function pump(){
 if(!sb||sb.updating||!q.length)return
 try{
 if(sb.buffered.length){
 let end=sb.buffered.end(sb.buffered.length-1)
 if(end-player.currentTime>1.3)player.currentTime=Math.max(0,end-.35)
 if(player.currentTime-sb.buffered.start(0)>20){sb.remove(0,player.currentTime-6);return}
 }
 sb.appendBuffer(q.shift())
 }catch(e){leave();msg('播放中断，请重新加入')}
}
live.listen((k,d)=>{
 if(k==='control')return control(d)
 if(watching){
 if(d==='close'){leave();msg('直播已结束或连接断开');return}
 if(d[0]){
 clear();let m=mse=new MediaSource();player.src=url=URL.createObjectURL(m);player.hidden=false;$('empty').hidden=true
 m.onsourceopen=()=>{
 if(m!==mse||sb)return
 sb=m.addSourceBuffer('video/webm; codecs="vp8'+(d[1]?',opus':'')+'"')
 sb.onupdateend=pump;sb.onerror=()=>{if(m===mse){leave();msg('解码失败，请重新加入')}}
 pump();player.play().catch(()=>{})
 }
 }
 if(q.length>60){leave();msg('网络拥堵，请重新加入');return}
 q.push(d.slice(2));pump()
 }
})

let lastFrame=null
setInterval(()=>{
 const stat=$('stats')
 if(!watching||!player.videoWidth||player.paused){stat.textContent='';lastFrame=null;return}
 const {totalVideoFrames:total,droppedVideoFrames:lost}=player.getVideoPlaybackQuality()
 const now=performance.now(),shown=total-lost
 if(lastFrame&&lastFrame.src===player.currentSrc&&shown>=lastFrame.shown){
 stat.textContent=player.videoWidth+' × '+player.videoHeight+' · '+Math.round((shown-lastFrame.shown)*1000/(now-lastFrame.now))+' FPS · '
 }
 lastFrame={now,shown,src:player.currentSrc}
},2000)
