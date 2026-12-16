const tls=require('tls'),crypto=require('crypto')
module.exports=function dial({host,port,token},event){
 if(!/^[A-Za-z0-9_-]{43}\.[A-Za-z0-9_-]{43}$/.test(token))throw Error('请粘贴完整的服务器 Token')
 const [pin,key]=token.split('.')
 return new Promise((resolve,reject)=>{
 let reason="网络连接中断",lastPing=0,skipping=false,ready=false,buf=Buffer.alloc(0),timer
 const s=tls.connect({host,port,minVersion:'TLSv1.3',rejectUnauthorized:false},()=>{
 if(crypto.createHash('sha256').update(s.getPeerCertificate().raw).digest('base64url')!==pin)return s.destroy(Error('证书与 Token 不匹配'))
 s.frame(Buffer.from(key))
 })
 s.frame=b=>{
 if(s.destroyed)return
 if(b[0]<2){
 if(skipping||s.writableLength>420000||b.length>2097152){
 if(!skipping){
 skipping=true;event(s,['slow'])
 const resume=()=>{if(s.destroyed)return;if(s.writableLength>65000)return setTimeout(resume,120);skipping=false;event(s,['refresh'])}
 setTimeout(resume,400)
 }
 return
 }
 }
 if(b[0]===2&&s.writableLength>160000)return
 if(b.length>2097152)return
 let h=Buffer.alloc(4);h.writeUInt32BE(b.length);s.write(Buffer.concat([h,b]))
 }
 s.command=(...args)=>s.frame(Buffer.from(JSON.stringify(args)))
 s.setNoDelay(true);s.setTimeout(10000,()=>s.destroy(Error('服务器超时')))
 s.on('error',e=>{reason=e.code||e.message;reject(e)})
 s.on('close',()=>{clearInterval(timer);if(ready)event(s,['disconnect',reason]);else reject(Error('Token 无效或服务器已断开'))})
 s.on('data',data=>{
 buf=Buffer.concat([buf,data])
 while(buf.length>=4){
 let n=buf.readUInt32BE()
 if(!n||n>2097152)return s.destroy()
 if(buf.length<4+n)return
 let b=buf.subarray(4,n+4);buf=buf.subarray(4+n)
 if(ready&&b[0]<=2){event(s,b);continue}
 let msg;try{msg=JSON.parse(b.toString())}catch{return s.destroy()}
 if(!Array.isArray(msg))return s.destroy()
 if(!ready){
 if(msg[0]!=='ready')return s.destroy()
 ready=true;s.setTimeout(0);let last=Date.now();s.on('data',()=>last=Date.now());timer=setInterval(()=>{if(Date.now()-last>18000)return s.destroy(Error('心跳超时'));lastPing=Date.now();s.command('ping')},4000);resolve(s)
 }else if(msg[0]==='pong')event(s,['latency',Date.now()-lastPing]);else event(s,msg)
 }
 })
 })
}
