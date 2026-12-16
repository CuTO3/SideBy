const {app,BrowserWindow,session,desktopCapturer,ipcMain,clipboard}=require('electron')
const path=require('path')
app.setAppUserModelId('Sideby.Desktop')
app.commandLine.appendSwitch('disable-background-networking')
let previous,win,source,room,name,active=false,watching=false,mic=false
const {safeStorage}=require('electron'),dial=require('./link'),fs=require('fs')
let auth,socket
let target,ticket,generation=0,retrying=false
function reset(){
 generation++;target=ticket=null;retrying=false;socket?.destroy();socket=null;auth=false;source=null
}
function notify(...args){if(!win.isDestroyed())win.webContents.send('event','control',args)}
async function recover(){
 const gen=generation
 if(!target)return
 retrying=true
 for(const delay of [600,1200,2000,3000,5000,7000,8000,9000,10000]){
 if(gen!==generation)return
 notify('retry',Math.ceil(delay/1000))
 await new Promise(r=>setTimeout(r,delay))
 if(gen!==generation)return
 try{
 const s=await dial(target,event)
 if(gen!==generation){s.destroy();return}
 socket=s;retrying=false
 if(ticket)s.command('resume',...ticket)
 else notify('backOnline')
 return
 }catch{}
 }
 if(gen===generation){reset();activeId='';notify('failed')}
}
function event(s,d){
 if(s!==socket||win.isDestroyed())return
 if(Buffer.isBuffer(d))return win.webContents.send('event',d[0]===2?'audio':'V',d)
 if(d[0]==='room'){auth=true;ticket=d[3]?[d[1],d[2],d[3]]:null;s.command('voice');d[3]=null}
 if(['left','expired'].includes(d[0])){auth=false;ticket=null}
 if(d[0]==='disconnect'){socket=null;auth=false;source=null;notify('offline',d[1]);recover();return}
 notify(...d)
}


const dbPath=()=>path.join(app.getPath('userData'),'servers.json')
function entries(){try{return JSON.parse(fs.readFileSync(dbPath(),'utf8'))}catch(e){if(e.code==='ENOENT')return [];throw Error('服务器配置读取失败')}}
function storeProfiles(rows){
 fs.writeFileSync(dbPath()+'.new',JSON.stringify(rows))
 fs.renameSync(dbPath()+'.new',dbPath())
}
let activeId='',opening=false
function local(){
 if(opening)throw Error('正在连接，请稍候')
 reset();activeId='';active=watching=mic=false;room=null
}
async function profile(action,id,info){
 const all=entries(),row=all.find(x=>x.id===id)
 if(action==='list')return all.map(({id,title,host,port})=>({id,title,host,port}))
 if(opening)throw Error('正在连接，请稍候')
 if(action==='local'){local();return}
 if(action==='save'){
 const title=info.title.trim(),host=info.host.trim().toLowerCase().replace(/^\[|\]$/g,''),port=Number(info.port)
 if(!title||title.length>48)throw Error('请填写服务器名称')
 if(!require('net').isIP(host)&&(!/^[a-z0-9.-]{1,253}$/.test(host)||/^[.0-9]+$/.test(host)||host.split('.').some(q=>!q||q.length>63||q.startsWith('-')||q.endsWith('-'))))throw Error('请填写有效的 IP 或域名，端口单独填写')
 if(!Number.isInteger(port)||port<1||port>65535)throw Error('端口范围 1–65535')
 if(all.some(x=>x.id!==id&&x.host===host&&x.port===port))throw Error('地址和端口已保存，请编辑原条目')
 if(id&&id===activeId)throw Error('请先切换至本地模式')
 let sealed=row?.sealed
 if(info.token.trim()){
 if(!/^[A-Za-z0-9_-]{43}\.[A-Za-z0-9_-]{43}$/.test(info.token.trim()))throw Error('Token 格式不正确，请完整复制 Token 文件中的一行')
 if(!safeStorage.isEncryptionAvailable())throw Error('无法使用系统加密存储')
 sealed=safeStorage.encryptString(info.token.trim()).toString('base64')
 }else if(!sealed||row.host!==host||row.port!==port)throw Error('新地址需要输入对应的 Token')
 const data={id:row?.id||require('crypto').randomUUID(),title,host,port,sealed}
 if(row)Object.assign(row,data);else all.push(data)
 storeProfiles(all);return
 }
 if(!row)throw Error('未找到该服务器')
 if(action==='delete'){
 if(activeId===id)throw Error('请先切换至本地模式')
 storeProfiles(all.filter(x=>x!==row));return
 }
 if(action==='connect'){
 if(auth||room||active||retrying)throw Error('请先退出房间或回到本地模式')
 opening=true
 try{
 const next={host:row.host,port:row.port,token:safeStorage.decryptString(Buffer.from(row.sealed,'base64'))}
 const s=await dial(next,event)
 reset();socket=s;target=next;activeId=id;return row.title
 }finally{opening=false}
 }
}

const rooms=new Map()
const emit=(...d)=>win.webContents.send('event','control',d)
function list(){emit('rooms',Array.from(rooms,([id,r])=>[id,r.title,0,0,!!r.pass]))}
function people(){emit('people',{[name]:active,'本机回放':active},watching?1:0,{[name]:mic})}
function command(op,...args){
 switch(op){
 case 'list':return list()
 case 'create':
 case 'join':{
 let [n,id,pass,title]=args
 if(op==='create'){
 do{id=String(require('crypto').randomInt(100000,1000000))}while(rooms.has(id))
 rooms.set(id,{title:title||n+' 的房间',pass})
 }
 if(!rooms.has(id)||rooms.get(id).pass!==pass)return emit('error','本地房间号或密码不正确')
 room=id;name=n;active=mic=watching=false;emit('room',id,n,null,rooms.get(id).title);people();return
 }
 case 'leave':active=mic=watching=false;room=null;emit('left');return
 case 'start':active=true;people();return
 case 'stop':active=false;if(watching)emit('ended');watching=false;people();return
 case 'mic':mic=args[0]==='on';people();return
 case 'watch':watching=!!args[0]&&active;if(watching)emit('refresh');people();return
 }
}
function mini(value){
 if(value&&!previous){
 previous={bounds:win.getNormalBounds(),max:win.isMaximized()}
 if(previous.max)win.unmaximize()
 const a=require('electron').screen.getDisplayMatching(previous.bounds).workArea
 win.setMinimumSize(320,180);win.setBounds({x:a.x+a.width-504,y:a.y+a.height-294,width:480,height:270})
 win.setAlwaysOnTop(true,'floating')
 }else if(!value&&previous){
 win.setAlwaysOnTop(false);win.setMinimumSize(920,680);win.setBounds(previous.bounds)
 if(previous.max)win.maximize()
 previous=null
 }
 emit('mini',!!previous)
}
let layer=null
function shutdown(){
 const old=layer;layer=null
 if(old&&!old.isDestroyed())old.destroy()
}
async function overlay(value){
 shutdown()
 if(!value)return false
 const {screen}=require('electron')
 const display=screen.getDisplayMatching(win.getBounds())
 const b=display.bounds
 const w=layer=new BrowserWindow({x:b.x,y:b.y,width:b.width,height:Math.max(200,Math.round(b.height*.25)),show:false,frame:false,transparent:true,backgroundColor:'#00000000',focusable:false,hasShadow:false,skipTaskbar:true,resizable:false,webPreferences:{contextIsolation:true,sandbox:true,backgroundThrottling:false,preload:path.join(__dirname,'layer-preload.js')}})
 w.setIgnoreMouseEvents(true,{forward:true})
 w.setAlwaysOnTop(true,'screen-saver')
 w.setContentProtection(true)
 w.on('closed',()=>{if(layer===w){layer=null;if(!win.isDestroyed())emit('overlayOff')}})
 await w.loadFile(path.join(__dirname,'layer.html'))
 if(layer!==w)return false
 w.showInactive()
 return true
}

function full(value){
 if(previous)mini(false)
 win.setFullScreen(value)
 emit('fullscreen',value)
}

const sources=(type,thumb=false)=>desktopCapturer.getSources({types:[type],thumbnailSize:thumb?{width:360,height:202}:{width:0,height:0}})
app.whenReady().then(()=>{
 win=new BrowserWindow({frame:false,icon:path.join(__dirname,"icon.ico"),width:1190,height:780,minWidth:920,minHeight:680,backgroundColor:'#101621',autoHideMenuBar:true,webPreferences:{backgroundThrottling:false,preload:path.join(__dirname,'preload.js'),contextIsolation:true,sandbox:true}})
 win.setMenu(null);win.webContents.setWindowOpenHandler(()=>({action:'deny'}))
 win.webContents.on('will-navigate',e=>e.preventDefault())
 session.defaultSession.webRequest.onBeforeRequest({urls:['http://*/*','https://*/*','ws://*/*','wss://*/*']},(_,cb)=>cb({cancel:true}))
 win.on('enter-full-screen',()=>emit('fullscreen',true));win.on('leave-full-screen',()=>emit('fullscreen',false))
 win.on('maximize',()=>emit('zoom',true));win.on('unmaximize',()=>emit('zoom',false))
 win.webContents.on('before-input-event',(e,i)=>{if(i.type==='keyDown'&&i.key==='Escape'&&(win.isFullScreen()||previous)){e.preventDefault();if(previous)mini(false);else full(false)}})
 win.on('app-command',(_,cmd)=>{if(cmd==='browser-backward')emit('back')})
 session.defaultSession.setDisplayMediaRequestHandler(async(req,cb)=>{
 let id=source;source=null
 if(!id||req.frame!==win.webContents.mainFrame)return cb({})
 try{let video=(await sources(id.split(':')[0])).find(x=>x.id===id);cb(video?(req.audioRequested?{video,audio:'loopback'}:{video}):{})}catch{cb({})}
 })
 session.defaultSession.setPermissionRequestHandler((wc,p,cb,d)=>cb(wc===win.webContents&&(p==='display-capture'||(p==='media'&&d.mediaTypes?.every(x=>x==='audio')))))
 win.on('close',reset);win.webContents.on('did-start-navigation',()=>{reset();activeId='' });win.on('close',shutdown);win.webContents.on('did-start-navigation',shutdown);win.webContents.on('render-process-gone',shutdown);win.loadFile(path.join(__dirname,'index.html'))
})
app.on('window-all-closed',()=>{app.quit()})
ipcMain.handle('call',async(e,k,...args)=>{
 if(e.senderFrame!==win.webContents.mainFrame)throw Error('禁止访问')
 if(k==='sources'){
 const type=args[0]==='window'?'window':'screen'
 return (await sources(type,!!args[1])).filter(x=>x.id!==win.getMediaSourceId()).map(x=>[x.id,x.name,!args[1]||x.thumbnail.isEmpty()?'':x.thumbnail.toDataURL()])
 }
 if(k==='select'){if(!/^(screen|window):/.test(args[0]))throw Error('请选择来源');source=args[0];return}

 if(k==='layer')return overlay(!!args[0])
 if(k==='line'){
 if(layer&&!layer.isDestroyed()&&typeof args[0]==='string'&&/^#[a-fA-F0-9]{6}$/.test(args[1]))layer.webContents.send('line',args[0].slice(0,60),args[1])
 return
 }
 if(k==='profile')return profile(...args)
 if(k==='command'){
 if(!activeId)return command(...args)
 if(!socket){if(args[0]==='leave'){local();notify('failed')}return}
 if(args[0]==='leave')ticket=null
 socket.command(...args);return
 }
 if(k==='fullscreen')return full(!!args[0])
 if(k==='mini'){mini(args[0]);return}
 if(k==='min'){win.minimize();return}
 if(k==='max'){win.isMaximized()?win.unmaximize():win.maximize();return}
 if(k==='quit'){win.close();return}
 if(k==='copy')clipboard.writeText(args[0])
})
ipcMain.on('packet',(e,b)=>{
 if(activeId){if(auth&&socket&&e.senderFrame===win.webContents.mainFrame)socket.frame(b);return}
 if(active&&watching&&b[0]<2&&e.senderFrame===win.webContents.mainFrame)win.webContents.send('event','V',b)
})