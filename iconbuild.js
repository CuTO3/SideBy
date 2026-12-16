const {app,BrowserWindow}=require('electron'),fs=require('fs')
app.whenReady().then(async()=>{
const w=new BrowserWindow({show:false})
await w.loadURL('about:blank');const src='data:image/svg+xml;base64,'+fs.readFileSync('offline/resources/app/logo.svg').toString('base64')
let sizes=[16,20,24,32,40,48,64,128,256]
let images=await w.webContents.executeJavaScript(`(async()=>{let im=new Image();im.src='${src}';await im.decode();return [${sizes}].map(d=>{let c=document.createElement('canvas');c.width=c.height=d;let ctx=c.getContext('2d');ctx.imageSmoothingQuality='high';ctx.drawImage(im,0,0,d,d);return c.toDataURL()})})()`)
let head=Buffer.alloc(6+16*sizes.length),pos=head.length
head.writeUInt16LE(1,2);head.writeUInt16LE(sizes.length,4)
const entries=images.map((url,i)=>{
let b=Buffer.from(url.split(',')[1],'base64'),k=6+i*16;head[k]=head[k+1]=sizes[i]%256
head.writeUInt16LE(1,k+4);head.writeUInt16LE(32,k+6);head.writeUInt32LE(b.length,k+8);head.writeUInt32LE(pos,k+12);pos+=b.length;return b
})
fs.writeFileSync('offline/resources/app/icon.ico',Buffer.concat([head,...entries]));app.quit()
})

