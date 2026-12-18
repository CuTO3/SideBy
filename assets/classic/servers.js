
paint($('horizon'),0)
let removal=null
$('cancelRemove').onclick=()=>$('removeProfile').close()
on('removeConfirm',async()=>{
 if(!removal)return
 await call('profile','delete',removal.id)
 $('removeProfile').close();await profiles()
})
$('removeProfile').onclose=()=>{removal=null}
function setMode(id,title){
 remoteID=id;lost=false
 document.body.classList.toggle('online',!!id)
 $('headline').textContent=title||'本地房间 · 仅本次运行有效'
 $('network').textContent=id?'已连接':'离线测试'
 $('roomHeading').textContent=id?'服务器房间':'本机房间'
 $('roomHint').textContent=id?'房间名称对服务器内的成员可见。':'房间只在本机模拟，不会通知其他人。'
 $('other').disabled=false; $('other').lastChild.textContent=id?' 观看朋友':' 编码回放'
 $('empty').textContent=id?'等待其他人共享画面':'先选择画面并开始本机测试'
 $('watch').textContent=id?'观看':'开始回放'
 $('say').placeholder=id?'房间弹幕 · Enter 发送':'仅本机弹幕 · Enter 发送'
 player.muted=!id
 $('password').value='';$('number').value='';$('rooms').replaceChildren()
}
function editProfile(row){
 editingId=row?.id||''
 $('editTitle').textContent=row?'编辑服务器':'添加服务器'
 $('serverName').value=row?.title||''
 $('serverHost').value=row?.host||''
 $('serverPort').value=row?.port||28600
 $('serverKey').value='';$('serverKey').placeholder=row?'留空保留原 Token':'粘贴完整 Token'
 $('editError').textContent=''
 $('serverKey').required=!row
 $('editor').showModal();$('serverName').focus()
}
async function profiles(){
 const rows=await call('profile','list')
 const box=$('profiles');box.replaceChildren()
 $('returnStudio').querySelector('span').textContent=previousPage==='desk'?'返回工作台':'返回房间大厅'
 $('serverCount').textContent=rows.length
 if(!rows.length){
   const empty=document.createElement('div')
   empty.className='emptyList';empty.textContent='还没有保存的服务器'
   const tip=document.createElement('small')
   tip.textContent='添加朋友提供的地址和 Token，即可进入房间大厅。'
   empty.append(tip);box.append(empty)
 }
 $('demo').querySelector('em').textContent=remoteID?'切回本地':'当前'
 for(const item of rows){
 const card=document.createElement('div'),desc=document.createElement('div'),title=document.createElement('b'),address=document.createElement('small')
 card.className='serverCard';desc.className='grow'
 title.textContent=item.title;address.textContent=(item.host.includes(':')?'['+item.host+']':item.host)+':'+item.port
 const icon=document.createElement('span');icon.className='serverGlyph'
 icon.innerHTML='<svg viewBox="0 0 24 24" stroke="currentColor" fill="none"><rect x="3" y="4" width="18" height="6" rx="2"/><rect x="3" y="14" width="18" height="6" rx="2"/><path d="M6 7h2m-2 10h2"/></svg>'
 address.title=address.textContent;title.title=item.title
 desc.append(title,address);card.append(icon,desc)
 function button(text,fn){
 const b=document.createElement('button');b.textContent=text
 const path={'编辑':'M4 16 16 4l4 4L8 20H4zM14 6l4 4','删除':'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7'}[text]
 if(path){
   b.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linejoin="round"><path d="'+path+'"/></svg>'
   b.title=text;b.setAttribute('aria-label',text+' '+item.title)
 }
 b.onclick=async()=>{if(pending)return;try{await fn(b)}catch(e){msg(error(e))}}
 card.append(b)
 }
 if(item.id===remoteID)button('已连接',()=>returnPage())
 else{
 button('编辑',()=>editProfile(item))
 button('删除',()=>{
   removal=item
   $('removeText').textContent='从本机移除「'+item.title+'」和已保存的 Token？服务器上的房间不受影响。'
   $('removeProfile').showModal()
 })
 button('连接',async b=>{
 pending=true;b.textContent='连接中';$('login').inert=true;b.setAttribute('aria-busy','true')
 try{
 const title=await call('profile','connect',item.id)
 setMode(item.id,title);show('lobby');directory();msg('已连接 '+title)
 }finally{pending=false;$('login').inert=false;b.removeAttribute('aria-busy');b.textContent='连接'}
 })
 }
 box.append(card)
 }
}
async function manageServers(){
 if(stream||feed||micStream){if(!confirm('打开服务器管理将停止当前本机预览和麦克风，是否继续？'))return;closeAudio();stop();leave();disableLayer()}
 if($('room').textContent)return msg('请先退出房间')
 previousPage=$('desk').hidden?'lobby':'desk'
 show('login');await profiles()
}
function returnPage(){
 if(pending)return
 if(previousPage==='desk'&&!remoteID)enterStudio()
 else{show('lobby');directory()}
}
on('addServer',()=>{if(!pending)editProfile()})
on('servers',manageServers);on('logout',manageServers)
on('demo',async()=>{if(pending)return;await call('profile','local');setMode('');show('lobby');directory()})
on('returnStudio',returnPage)
on('cancelEdit',()=>$('editor').close())
$('editor').onclose=()=>{$('serverKey').value=''}
$('profileForm').onsubmit=async e=>{
 e.preventDefault();$('saveProfile').disabled=true
 try{
 await call('profile','save',editingId,{title:$('serverName').value,host:$('serverHost').value,port:$('serverPort').value,token:$('serverKey').value})
 $('editor').close();await profiles();msg('已保存在本机，点击「连接」接入服务器')
 }catch(err){$('editError').textContent=error(err)}finally{$('saveProfile').disabled=false}
}
