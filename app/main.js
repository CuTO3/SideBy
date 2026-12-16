const {app,BrowserWindow,session,desktopCapturer,ipcMain,clipboard}=require('electron')
const path=require('path'),dial=require('./link')
const fs=require('fs'),{safeStorage}=require('electron')
let socket=null
const profile=()=>path.join(app.getPath('userData'),'relay-v2.json')
function saved(){
 try{return JSON.parse(fs.readFileSync(profile(),'utf8'))}catch{return null}
}
let win,auth,source
function reset(){socket?.destroy();socket=null;auth=false;source=null}
function event(s,d){
 if(s!==socket||win.isDestroyed())return
 if(Buffer.isBuffer(d))return win.webContents.send('event','V',d)
 if(d[0]==='room')auth=true
 if(d[0]==='left')auth=false
 if(d[0]==='disconnect')reset()
 win.webContents.send('event','control',d)
}
const sources=()=>desktopCapturer.getSources({types:['screen'],thumbnailSize:{width:0,height:0}})
app.whenReady().then(()=>{
 win=new BrowserWindow({width:1000,height:760,minWidth:820,minHeight:630,backgroundColor:'#101621',autoHideMenuBar:true,webPreferences:{backgroundThrottling:false,preload:path.join(__dirname,'preload.js'),contextIsolation:true,sandbox:true}})
 win.setMenu(null);win.webContents.setWindowOpenHandler(()=>({action:'deny'}))
 win.webContents.on('will-navigate',e=>e.preventDefault())
 win.webContents.on('did-start-navigation',reset)
 session.defaultSession.setDisplayMediaRequestHandler(async(req,cb)=>{
 let id=source;source=null
 if(!id||!auth||req.frame!==win.webContents.mainFrame)return cb({})
 try{let video=(await sources()).find(x=>x.id===id);cb(video?{video,audio:'loopback'}:{})}catch{cb({})}
 })
 session.defaultSession.setPermissionRequestHandler((wc,p,cb,d)=>cb(wc===win.webContents&&(p==='display-capture'||(p==='media'&&d.mediaTypes?.every(x=>x==='audio')))))
 win.loadFile(path.join(__dirname,'index.html'))
})
app.on('window-all-closed',()=>{reset();app.quit()})
ipcMain.handle('call',async(e,k,...args)=>{
 if(e.senderFrame!==win.webContents.mainFrame)throw Error('禁止访问')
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
 socket=nextSocket;return address
 }catch(err){nextSocket.destroy();throw err}
 }
 if(k==='logout'){reset();return}
 if(!socket)throw Error('请连接服务器')
 if(k==='command'){socket.command(...args);return}
 if(!auth)throw Error('请先加入房间')
 if(k==='screens')return (await sources()).map(x=>[x.id,x.name])
 if(k==='select'){source=args[0];return}
 if(k==='copy'){clipboard.writeText(args[0]);return}
})
ipcMain.on('packet',(e,data)=>{
 if(socket&&auth&&e.senderFrame===win.webContents.mainFrame)socket.frame(data)
})
