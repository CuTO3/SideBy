const {app,BrowserWindow,session,desktopCapturer,ipcMain,clipboard}=require('electron')
const path=require('path')
app.setAppUserModelId('CuCl.Live.Studio.Offline')
app.commandLine.appendSwitch('disable-background-networking')
let previous,win,source,room,name,active=false,watching=false,mic=false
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
 win.on('close',shutdown);win.webContents.on('did-start-navigation',shutdown);win.webContents.on('render-process-gone',shutdown);win.loadFile(path.join(__dirname,'index.html'))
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
 if(k==='command')return command(...args)
 if(k==='fullscreen')return full(!!args[0])
 if(k==='mini'){mini(args[0]);return}
 if(k==='min'){win.minimize();return}
 if(k==='max'){win.isMaximized()?win.unmaximize():win.maximize();return}
 if(k==='quit'){win.close();return}
 if(k==='copy')clipboard.writeText(args[0])
})
ipcMain.on('packet',(e,b)=>{
 if(active&&watching&&b[0]<2&&e.senderFrame===win.webContents.mainFrame)win.webContents.send('event','V',b)
})