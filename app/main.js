const {app,BrowserWindow,session,desktopCapturer,ipcMain,clipboard}=require('electron')
const path=require('path'),connect=require('./link')
let win,auth,source,streams={},epoch=0
function stop(k){let s=streams[k];delete streams[k];s?.destroy()}
function reset(){epoch++;auth=null;source=null;stop('V');stop('H')}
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
 if(k==='logout'){reset();return}
 if(k==='login'){reset();let id=epoch,role=await connect(args);if(id!==epoch)throw Error('已退出');auth=args;return role}
 if(!auth)throw Error('请登录')
 if(k==='screens')return (await sources()).map(x=>[x.id,x.name])
 if(k==='select'){source=args[0];return}
 if(k==='copy'){clipboard.writeText(args[0]);return}
 if(k==='stop'){stop(args[0]);return}
 if(k==='invite')return require('crypto').randomBytes(10).toString('hex')
 if(k==='accounts')return connect(auth,args)
 if(k==='H'||k==='V'){
 stop(k);let id=epoch
 const s=await connect(auth,[k,args[0]],(data,sock)=>{
 if(sock!==streams[k]||win.isDestroyed())return
 if(data==='close')delete streams[k]
 win.webContents.send('event',k,data)
 })
 if(id!==epoch){s.destroy();throw Error('已注销')}
 streams[k]=s
 }
})
ipcMain.on('packet',(e,data)=>{
 const s=streams.H
 if(!s||e.senderFrame!==win.webContents.mainFrame)return
 if(s.writableLength>1500000)return s.destroy()
 const b=Buffer.alloc(4);b.writeUInt32BE(data.length);s.write(Buffer.concat([b,data]))
})


