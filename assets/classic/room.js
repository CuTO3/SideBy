// 观看对象和自己的发送状态相互独立。
const selection=new Map(),audioKeys=new Set(),mediaVolumes=new Map()
let sharedAudio=[]
window.nativeReady=()=>!!nativeFeed
function isViewer(){return !!remoteID&&$('local').hidden}
function renderSwitches(){
 for(const id of ['mic','interp','sound']){
   const input=$(id)
   input.nextElementSibling.classList.toggle('isOn',input.checked)
 }
 $('watchMic').setAttribute('aria-pressed',String($('mic').checked))
}
for(const id of ['mic','interp','sound'])$(id).addEventListener('input',renderSwitches)
function refreshControls(){
 renderSwitches()
 $('watchShare').textContent=stream?'停止我的共享':feed?'开始我的共享':'共享画面'
 $('soundName').textContent=audioOnly()||String(chosen?.[0]).startsWith('window:')?'应用声音':'系统声音'
 $('interp').disabled=audioOnly()||chosen?.[0]==='demo'
 $('audioPreview').hidden=!audioOnly()
 if(audioOnly()){
   pv.hidden=true;$('dimensions').textContent='仅分享应用声音'
   $('full').disabled=true
 }
 for(const el of document.querySelectorAll('#presets button,#quality,#fps,#rate'))el.disabled=audioOnly()
}
$('watchMic').onclick=()=>$('mic').click()
$('watchShare').onclick=()=>{if(feed)$('start').click();else openPicker('window')}
function waitForPeer(name){
 if(watching)leave()
 waiting=watchTarget=name
 player.hidden=true;$('empty').hidden=false
 $('empty').textContent='等待 '+name+' 开始共享'
 tab(false);applyMediaVolume()
}
function applyMediaVolume(){
 player.muted=muted||!remoteID
 player.volume=(mediaVolumes.get(watchTarget)??100)/100
}
function mediaControl(name){
 const row=document.createElement('div'),input=document.createElement('input'),out=document.createElement('output')
 row.className='level mediaLevel';input.type='range';input.max=100
 input.setAttribute('aria-label',name+' 的媒体音量')
 input.value=mediaVolumes.get(name)??100
 input.oninput=()=>{
   const v=Number(input.value)
   mediaVolumes.set(name,v);out.textContent=v?v+'%':'静音'
   input.style.setProperty('--level',v+'%')
   if(watchTarget===name)applyMediaVolume()
 }
 input.ondblclick=()=>{input.value=100;input.oninput()}
 row.append('媒体',input,out);input.oninput()
 return row
}
$('micGain').oninput=()=>{
 const v=Number($('micGain').value)
 $('gainValue').textContent=v+'%'
 call('gain',v/100)
}
$('interp').onchange=()=>call('interpolate',$('interp').checked)
function pickerState(type){
 const audio=type==='window'?audioKeys.size:0
 $('applySources').disabled=!selection.size&&!audio
 $('applySources').textContent=stream?'切换共享':isViewer()?'开始共享':'确认预览'
 $('pickHint').textContent=type==='screen'?'整个屏幕会包含通知':'画面 '+selection.size+'/4 · 声音 '+audio+'/4 · 同一进程合并收音'
}
function sourceCard(id,name,img){
 const card=document.createElement('div'),title=document.createElement('div')
 title.textContent=name;card.title=name;card.dataset.source=id
 card.append(img,title)
 const row=document.createElement('div')
 row.className='checks'
 function check(label,audio){
   const el=document.createElement('label'),box=document.createElement('input')
   const collection=audio?audioKeys:selection
   box.type='checkbox';box.checked=collection.has(id)
   box.onchange=()=>{
     if(kind==='screen'&&box.checked){
       selection.clear()
       for(const other of $('sources').querySelectorAll('input'))if(other!==box)other.checked=false
     }
     if(box.checked&&collection.size>=4){
       box.checked=false;$('pickHint').textContent=label+'最多选择四个窗口';return
     }
     if(!box.checked)collection.delete(id)
     else if(audio)audioKeys.add(id)
     else selection.set(id,name)
     pickerState(kind)
   }
   el.append(box,label);row.append(el)
   return box
 }
 const video=check('画面',false)
 if(kind==='window')check('声音',true)
 card.onclick=e=>{if(!e.target.closest('label,input'))video.click()}
 card.append(row)
 return card
}
function audioSelection(src){
 if(!$('sound').checked)return false
 if(String(src).startsWith('screen:'))return true
 return sharedAudio.length?[...sharedAudio]:false
}
function audioOnly(){return Array.isArray(chosen?.[0])&&!chosen[0].length}
let soundRevision=0
async function changeSound(){
 const revision=++soundRevision
 if(!nativeFeed)return
 if(audioOnly())return call('muteMedia',!$('sound').checked)
 if($('sound').checked&&!sharedAudio.length&&!String(chosen[0]).startsWith('screen:')){
   $('sound').checked=false;renderSwitches();return openPicker('window')
 }
 try{await call('switch',chosen[0],audioSelection(chosen[0]))}
 catch(e){if(revision!==soundRevision)return;$('sound').checked=!$('sound').checked;renderSwitches();msg(error(e))}
}
$('applySources').onclick=async()=>{
 const ids=[...selection.keys()]
 if(!ids.length&&!audioKeys.size)return
 const src=ids.length===1?ids[0]:ids
 const label=ids.length?[...selection.values()].join(' + '):'仅声音 · '+audioKeys.size+' 个窗口'
 const before=$('sound').checked,prev=sharedAudio
 soundRevision++;sharedAudio=[...audioKeys]
 $('sound').checked=kind==='screen'?before&&String(chosen?.[0]).startsWith('screen:'):!!sharedAudio.length
 $('applySources').disabled=true
 try{
   if(nativeFeed){
     await call('switch',src,audioSelection(src))
     chosen=[src,label];state()
   }else {const start=isViewer();await capture([src,label]);if(!feed)throw Error('无法打开来源，请重新选择');if(start&&!stream)$('start').click()}
   $('picker').close()
 }catch(e){sharedAudio=prev;$('sound').checked=before;renderSwitches();$('pickHint').textContent=error(e)}
 finally{if($('picker').open)$('applySources').disabled=false}
}
function setMetricLabels(labels){
 ;['inFPS','outFPS','loss'].forEach((id,i)=>{const n=$(id).parentNode.firstChild;if(n.nodeValue!==labels[i])n.nodeValue=labels[i]})
}
function viewerStats(playing,output,received,dt){
 $('metrics').classList.remove('idle')
 setMetricLabels(['画面尺寸','播放帧率','播放缓冲'])
 $('inFPS').textContent=watching&&trackKind===2?'仅声音':player.videoWidth&&!player.hidden?player.videoWidth+'×'+player.videoHeight:'—'
 $('outFPS').textContent=playing?Math.max(0,Math.round((output-prevRate)/dt))+' fps':'—'
 $('loss').textContent=playing?Math.max(0,Math.round(bufferTime*1000))+' ms':'—'
 $('rateTitle').textContent='接收速率'
 $('bps').textContent=watching?(received/1000).toFixed(2)+' Mbps':'—'
 for(const id of ['bps','inFPS','outFPS','loss'])$(id).removeAttribute('title')
}
function drawChart(values){
 const c=$('trend'),g=c.getContext('2d')
 const max=Math.max(1,Math.ceil(Math.max(...values)*1.06))
 c.title=(isViewer()?'接收':'编码')+'速率 · 最近 30 秒 · Mbps'
 c.width=Math.max(240,Math.round(c.clientWidth*2))
 c.height=108
 const w=c.width
 g.font='19px Segoe UI';g.fillStyle='#a8b6d0'
 g.fillText(max+' Mbps',3,19);g.fillText('0',4,79);g.fillText('−30 s',22,103);g.fillText('0 s',w-29,103)
 g.strokeStyle='#46546c';g.lineWidth=2
 g.beginPath();g.moveTo(21,24);g.lineTo(21,80);g.lineTo(w,80);g.stroke()
 g.beginPath();values.forEach((v,i)=>g.lineTo(w-2-(values.length-1-i)*(w-24)/29,77-v*51/max))
 g.strokeStyle='#54e2c5';g.lineWidth=3;g.stroke()
}
