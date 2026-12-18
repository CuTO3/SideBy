// 观看对象和自己的发送状态相互独立。
const selection=new Map(),audioKeys=new Set(),mediaVolumes=new Map()
let sharedAudio=[]
window.nativeReady=()=>!!nativeFeed
function isViewer(){return !!remoteID&&$('local').hidden}
function refreshControls(){
 $('watchMic').textContent=micStream?'关闭麦克风':'开麦'
 $('watchShare').textContent=stream?'停止我的共享':feed?'开始我的共享':'共享画面'
 $('soundName').textContent=String(chosen?.[0]).startsWith('window:')?'应用声音':'系统声音'
 $('interp').disabled=chosen?.[0]==='demo'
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
 $('applySources').disabled=!selection.size
 $('applySources').textContent=stream?'切换共享':'确认预览'
 $('pickHint').textContent=type==='screen'?'选择一个屏幕。开启声音将包含所有应用。':'已选 '+selection.size+'/4 · 勾选要播放的应用声音，同一进程只混入一次'
 const list=$('audioSources');list.replaceChildren()
 if(type==='window')for(const [id,name] of selection){
   const line=document.createElement('label'),box=document.createElement('input')
   box.type='checkbox';box.checked=audioKeys.has(id)
   box.onchange=()=>box.checked?audioKeys.add(id):audioKeys.delete(id)
   line.append(box,document.createTextNode(name));line.title=name;list.append(line)
 }
}
function toggleSource(id,name,b){
 if(selection.has(id)){selection.delete(id);audioKeys.delete(id)}
 else{
   if(kind==='screen'){
     selection.clear()
     $('sources').querySelectorAll('.chosen').forEach(el=>el.classList.remove('chosen'))
   }
   if(selection.size>=4)return msg('最多可拼接四个窗口')
   selection.set(id,name)
 }
 b.classList.toggle('chosen',selection.has(id))
 pickerState(kind)
}
function audioSelection(src){
 if(!$('sound').checked)return false
 if(String(src).startsWith('screen:'))return true
 const keys=Array.isArray(src)?src:[src]
 const list=sharedAudio.filter(id=>keys.includes(id))
 return list.length?list:keys
}
async function changeSound(){
 if(!nativeFeed)return
 try{await call('switch',chosen[0],audioSelection(chosen[0]))}
 catch(e){$('sound').checked=!$('sound').checked;msg(error(e))}
}
$('applySources').onclick=async()=>{
 const ids=[...selection.keys()]
 if(!ids.length)return
 const src=ids.length===1?ids[0]:ids
 const label=[...selection.values()].join(' + ')
 const before=$('sound').checked,prev=sharedAudio
 sharedAudio=[...audioKeys]
 $('sound').checked=kind==='screen'?before&&String(chosen?.[0]).startsWith('screen:'):!!sharedAudio.length
 try{
   if(nativeFeed){
     await call('switch',src,audioSelection(src))
     chosen=[src,label];state()
   }else {const start=isViewer();await capture([src,label]);if(start&&feed&&!stream)$('start').click()}
   $('picker').close()
 }catch(e){sharedAudio=prev;$('sound').checked=before;$('pickHint').textContent=error(e)}
}
function setMetricLabels(labels){
 ;['inFPS','outFPS','loss'].forEach((id,i)=>{const n=$(id).parentNode.firstChild;if(n.nodeValue!==labels[i])n.nodeValue=labels[i]})
}
function viewerStats(playing,output,received,dt){
 $('metrics').classList.remove('idle')
 setMetricLabels(['画面尺寸','播放帧率','播放缓冲'])
 $('inFPS').textContent=player.videoWidth&&!player.hidden?player.videoWidth+'×'+player.videoHeight:'—'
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
