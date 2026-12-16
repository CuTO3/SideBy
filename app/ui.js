const $=id=>document.getElementById(id),call=live.call,player=$('player')
let user,rank,rec,ctx,tracks=[],stream,mse,url,q=[],sb,watching=false,mode,version=0
const msg=s=>$('msg').textContent=s
function error(e){return e.message.replace(/^.*Error: /,'')}
function on(id,fn){$(id).onclick=async()=>{
 $(id).disabled=true;msg('')
 try{await fn()}catch(e){($('modal').open?$('notice'):$('msg')).textContent=error(e)}
 finally{$(id).disabled=false}
}}
$('form').onsubmit=async e=>{
 e.preventDefault();$('signin').disabled=true
 try{
 user=$('user').value.trim();rank=await call('login',user,$('pass').value)
 $('pass').value='';$('who').textContent=user+'  ·  '+rank
 $('screen').replaceChildren(...(await call('screens')).map(([id,n])=>new Option(n,id)))
 $('manage').hidden=rank==='host';$('login').hidden=true;$('logout').hidden=$('desk').hidden=false;msg('')
 }catch(e){msg(error(e))}finally{$('signin').disabled=false}
}
on('logout',async()=>{stop();leave();await call('logout');location.reload()})
async function list(){
 const data=JSON.parse(await call('accounts','list'))
 $('list').replaceChildren()
 for(const [n,r] of data){
 let row=document.createElement('div'),t=document.createElement('span'),edit=document.createElement('button')
 row.className='row';t.className='fill';t.textContent=n+' · '+r;edit.textContent='编辑'
 edit.onclick=()=>{$('name').value=n;$('role').value=r;$('pwd').focus()}
 row.append(t,edit)
 if(r!=='root'){
 let del=document.createElement('button');del.className='danger';del.textContent='删除'
 del.onclick=async()=>{if(confirm('删除账号 '+n+' 并断开其连接？'))try{
 let result=await call('accounts','delete',n,r,'')
 if(result!=='DONE')throw Error(result)
 await list()
 }catch(e){$('notice').textContent=error(e)}}
 row.append(del)
 }
 $('list').append(row)
 }
}
on('manage',async()=>{
 $('role').replaceChildren(...(rank==='root'?['host','admin','root']:['host']).map(x=>new Option(x,x)))
 $('notice').textContent='修改已有账号会重置其密码并断开正在进行的共享。'
 await list();$('modal').showModal()
})
on('close',()=>{$('pwd').value='';$('modal').close()})
on('save',async()=>{
 const n=$('name').value.trim(),r=$('role').value,p=$('pwd').value
 if(!/^[\w-]{2,32}$/.test(n)||p.length<12||p.length>128)throw Error('请检查账号和密码长度')
 if((r==='root')!==(n==='root'))throw Error('root 只能修改自己的密码，不能创建其他 root')
 if(!confirm('确定保存 '+n+' 的权限和新密码？'))return
 const res=await call('accounts','save',n,r,p)
 if(res!=='DONE')throw Error(res)
 $('pwd').value='';$('notice').textContent='已保存'
 if(n===user){$('modal').close();$('logout').click()}else await list()
})
function stop(){
 version++;let old=rec;rec=null
 if(old&&old.state!=='inactive')old.stop()
 tracks.forEach(t=>t.stop());tracks=[];stream=null;ctx?.close();ctx=null
 call('stop','H');$('share').hidden=true;$('start').textContent='开始共享';$('start').className='primary'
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
 const code=await call('invite')
 await call('H',code)
 if(v!==version)throw Error('共享已取消')
 stream=mixed;record()
 $('invite').value=code;$('share').hidden=false;$('count').textContent='直播中 · 0 人观看'
 $('start').textContent='停止共享';$('start').className='danger'
 for(let id of ['screen','mic','sound','quality'])$(id).disabled=true
 }catch(e){stop();throw e}
})
on('copy',async()=>{await call('copy',$('invite').value);msg('邀请码已复制，发给已授权的朋友即可')})
function clear(){
 q=[];sb=null;mse=null;player.pause();player.removeAttribute('src');player.load()
 if(url)URL.revokeObjectURL(url);url=null
}
function leave(){
 watching=false;call('stop','V');clear();player.hidden=true;$('empty').hidden=false;$('empty').textContent='等待加入直播';$('watch').textContent='加入观看'
}
on('watch',async()=>{
 if(watching)return leave()
 const code=$('code').value.trim()
 if(!/^[a-f0-9]{20}$/.test(code))throw Error('请输入正确的邀请码')
 watching=true
 try{await call('V',code);$('watch').textContent='退出观看';$('empty').textContent='正在缓冲…'}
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
 if(k==='H'){
 if(d==='close'){stop();msg('直播连接已断开');return}
 $('count').textContent='直播中 · '+d.split(' ')[1]+' 人观看'
 if(d.startsWith('JOIN'))record()
 }else if(watching){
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
