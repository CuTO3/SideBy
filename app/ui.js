const $=id=>document.getElementById(id),call=live.call,player=$('player')
let user,rec,ctx,tracks=[],stream,mse,url,q=[],sb,watching=false,mode,version=0
const msg=s=>$('msg').textContent=s
const send=(...args)=>call('command',...args).catch(e=>msg(error(e)))
function error(e){return e.message.replace(/^.*Error: /,'')}
function on(id,fn){$(id).onclick=async()=>{
 $(id).disabled=true;msg('')
 try{await fn()}catch(e){msg(error(e))}
 finally{$(id).disabled=false}
}}
function show(id){
 for(const n of ['login','lobby','desk'])$(n).hidden=n!==id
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
on('exit',async()=>{stop();leave();await send('leave')})
async function control([op,a,b]){
 if(op==='error')return msg(a)
 if(op==='disconnect'){location.reload();return}
 if(op==='left'){show('lobby');$('number').value='';msg('');return}
 if(op==='room'){
 user=b;$('room').textContent=a;$('who').textContent=user;$('password').value='';show('desk');msg('')
 $('screen').replaceChildren(...(await call('screens')).map(([id,n])=>new Option(n,id)))
 }
 if(op==='people'){
 let names=Object.keys(a),old=$('pick').value
 $('people').textContent='房间成员 · '+names.map(n=>n+(a[n]?'（共享中）':'')).join('、')
 $('count').textContent='直播中 · '+b+' 人观看'
 const liveNames=names.filter(n=>n!==user&&a[n])
 $('pick').replaceChildren(...liveNames.map(n=>new Option(n,n)))
 if(liveNames.includes(old))$('pick').value=old
 if(!liveNames.length)$('pick').add(new Option('暂无其他共享',''))
 }
 if(op==='ended'){leave();msg('对方已停止共享')}
 if(op==='refresh')record()
}

function stop(){
 version++;let old=rec;rec=null
 if(old&&old.state!=='inactive')old.stop()
 tracks.forEach(t=>t.stop());tracks=[];stream=null;ctx?.close();ctx=null
 send('stop');$('share').hidden=true;$('start').textContent='开始共享';$('start').className='primary'
 for(let id of ['screen','mic','sound','quality'])$(id).disabled=false
}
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
on('start',async()=>{
 if(stream)return stop()
 let v=++version
 try{
 mode=$('quality').value.split(',').map(Number)
 const [h,f]=mode
 await call('select',$('screen').value)
 const screen=await navigator.mediaDevices.getDisplayMedia({video:{height:{ideal:h,max:h},width:{ideal:Math.round(h*16/9),max:Math.round(h*16/9)},frameRate:{ideal:f,max:f}},audio:$('sound').checked})
 tracks=screen.getTracks()
 if($('sound').checked&&!screen.getAudioTracks().length)throw Error('未获得系统声音，请检查默认输出设备')
 if($('mic').checked)tracks.push(...(await navigator.mediaDevices.getUserMedia({audio:true})).getAudioTracks())
 let video=screen.getVideoTracks()[0];video.onended=stop
 const mixed=new MediaStream([video]),audio=tracks.filter(t=>t.kind==='audio')
 if(audio.length){
 ctx=new AudioContext();await ctx.resume();let dest=ctx.createMediaStreamDestination()
 for(let t of audio)ctx.createMediaStreamSource(new MediaStream([t])).connect(dest)
 mixed.addTrack(dest.stream.getAudioTracks()[0])
 }
 await send('start')
 if(v!==version)throw Error('共享已取消')
 stream=mixed;record()
 $('share').hidden=false;$('count').textContent='直播中 · 0 人观看'
 $('start').textContent='停止共享';$('start').className='danger'
 for(let id of ['screen','mic','sound','quality'])$(id).disabled=true
 }catch(e){stop();throw e}
})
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
