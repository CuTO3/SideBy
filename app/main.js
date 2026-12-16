const {app,BrowserWindow,session,desktopCapturer,ipcMain,clipboard}=require('electron')
const path=require('path'),dial=require('./link')
const fs=require('fs'),{safeStorage}=require('electron')
let socket=null
const profile=()=>path.join(app.getPath('userData'),'relay-v2.json')
function saved(){
 try{return JSON.parse(fs.readFileSync(profile(),'utf8'))}catch{return null}
}
let win,auth,source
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
 else notify('back')
 return
 }catch{}
 }
 if(gen===generation){reset();notify('failed')}
}
function event(s,d){
 if(s!==socket||win.isDestroyed())return
 if(Buffer.isBuffer(d))return win.webContents.send('event',d[0]===2?'audio':'V',d)
 if(d[0]==='room'){auth=true;ticket=d[3]?[d[1],d[2],d[3]]:null;s.command('voice');d[3]=null}
 if(['left','expired'].includes(d[0])){auth=false;ticket=null}
 if(d[0]==='disconnect'){socket=null;auth=false;source=null;notify('offline',d[1]);recover();return}
 notify(...d)
}

const sources=(type,thumb=false)=>desktopCapturer.getSources({types:[type],thumbnailSize:thumb?{width:360,height:202}:{width:0,height:0}})
app.whenReady().then(()=>{
 win=new BrowserWindow({width:1180,height:790,minWidth:920,minHeight:680,backgroundColor:'#101621',autoHideMenuBar:true,webPreferences:{backgroundThrottling:false,preload:path.join(__dirname,'preload.js'),contextIsolation:true,sandbox:true}})
 win.setMenu(null);win.webContents.setWindowOpenHandler(()=>({action:'deny'}))
 win.webContents.on('will-navigate',e=>e.preventDefault())
 win.webContents.on('did-start-navigation',reset)
 session.defaultSession.setDisplayMediaRequestHandler(async(req,cb)=>{
 let id=source;source=null
 if(!id||req.frame!==win.webContents.mainFrame)return cb({})
 try{let video=(await sources(id.split(':')[0])).find(x=>x.id===id);cb(video?(req.audioRequested?{video,audio:'loopback'}:{video}):{})}catch{cb({})}
 })
 session.defaultSession.setPermissionRequestHandler((wc,p,cb,d)=>cb(wc===win.webContents&&(p==='display-capture'||(p==='media'&&d.mediaTypes?.every(x=>x==='audio')))))
 win.loadFile(path.join(__dirname,'index.html'))
})
app.on('window-all-closed',()=>{reset();app.quit()})
ipcMain.handle('call',async(e,k,...args)=>{
 if(e.senderFrame!==win.webContents.mainFrame)throw Error('禁止访问')
 if(k==='sources'){
 const type=args[0]==='window'?'window':'screen'
 return (await sources(type,!!args[1])).filter(x=>x.id!==win.getMediaSourceId()).map(x=>[x.id,x.name,!args[1]||x.thumbnail.isEmpty()?'':x.thumbnail.toDataURL()])
 }
 if(k==='select'){if(!/^(screen|window):/.test(args[0]))throw Error('请选择来源');source=args[0];return}
 if(k==='saved')return saved()?.address||''
 if(k==='forget'){reset();fs.rmSync(profile(),{force:true});return}
 if(k==='server'){
 reset()
 let [address,token,remember]=args
 address=address.trim().toLowerCase()
 const match=/^(\[[0-9a-f:]+\]|[a-z0-9.-]+):(\d{1,5})$/.exec(address)
 if(!match||+match[2]<1||+match[2]>65535)throw Error('请输入地址和端口，例如 live.example.com:28600')
 const old=saved()
 if(!token&&old?.address===address)token=safeStorage.decryptString(Buffer.from(old.sealed,'base64'))
 if(!token)throw Error('首次连接需要服务器 Token')
 const next={host:match[1].replace(/^\[|\]$/g,''),port:+match[2],token}
 const nextSocket=await dial(next,event)
 try{
 if(remember){
 if(!safeStorage.isEncryptionAvailable())throw Error('系统加密不可用，请取消记住服务器')
 fs.writeFileSync(profile(),JSON.stringify({address,sealed:safeStorage.encryptString(token).toString('base64')}))
 }else if(old?.address===address)fs.rmSync(profile(),{force:true})
 target=next;socket=nextSocket;return address
 }catch(err){nextSocket.destroy();throw err}
 }
 if(k==='logout'){reset();return}
 if(!socket){if(k==='command'&&args[0]==='leave'){reset();notify('failed');return}
 if(retrying&&k==='command')return
 throw Error('请连接服务器')}
 if(k==='command'){if(args[0]==='leave')ticket=null;socket.command(...args);return}
 if(!auth)throw Error('请先加入房间')

 if(k==='copy'){clipboard.writeText(args[0]);return}
})
ipcMain.on('packet',(e,data)=>{
 if(socket&&auth&&e.senderFrame===win.webContents.mainFrame)socket.frame(data)
})
