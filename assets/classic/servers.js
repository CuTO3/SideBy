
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
 $('editor').showModal();$('serverName').focus()
}
async function profiles(){
 const rows=await call('profile','list')
 const box=$('profiles');box.replaceChildren()
 $('demo').querySelector('em').textContent=remoteID?'切回本地':'当前'
 for(const item of rows){
 const card=document.createElement('div'),desc=document.createElement('div'),title=document.createElement('b'),address=document.createElement('small')
 card.className='serverCard';desc.className='grow'
 title.textContent=item.title;address.textContent=(item.host.includes(':')?'['+item.host+']':item.host)+':'+item.port
 desc.append(title,address);card.append(desc)
 function button(text,fn){
 const b=document.createElement('button');b.textContent=text
 b.onclick=async()=>{if(pending)return;try{await fn(b)}catch(e){msg(error(e))}}
 card.append(b)
 }
 if(item.id===remoteID)button('已连接',()=>returnPage())
 else{
 button('编辑',()=>editProfile(item))
 button('删除',async()=>{if(confirm('删除 '+item.title+' 的本机配置？')){await call('profile','delete',item.id);await profiles()}})
 button('连接',async b=>{
 pending=true;b.textContent='连接中'
 try{
 const title=await call('profile','connect',item.id)
 setMode(item.id,title);show('lobby');directory();msg('已连接 '+title)
 }finally{pending=false;b.textContent='连接'}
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
