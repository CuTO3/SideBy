const tls=require('tls')
const pin=process.env.SIDEBY_CERT_PIN
module.exports=function connect(auth,cmd,event=()=>{}){
 return new Promise((resolve,reject)=>{
 const s=tls.connect({host:process.env.SIDEBY_HOST||'127.0.0.1',port:28600,rejectUnauthorized:false},()=>{
 if(s.getPeerCertificate().fingerprint256!==pin)return s.destroy(Error('证书不匹配'))
 s.write(JSON.stringify(auth)+'\n')
 })
 let b=Buffer.alloc(0),stage=0
 s.setNoDelay(true);s.setTimeout(12000,()=>s.destroy(Error('服务器超时')))
 s.on('error',e=>reject(e))
 s.on('close',()=>{reject(Error('连接已断开'));if(stage===2)event('close',s)})
 s.on('data',data=>{
 b=Buffer.concat([b,data])
 while(b.length){
 if(stage===2&&cmd[0]==='V'){
 if(b.length<4)return
 const n=b.readUInt32BE()
 if(n>2097152||!n)return s.destroy()
 if(b.length<n+4)return
 event(b.subarray(4,n+4),s);b=b.subarray(n+4);continue
 }
 let i=b.indexOf(10)
 if(i<0)return
 let line=b.subarray(0,i).toString();b=b.subarray(i+1)
 if(stage===0){
 if(!['root','admin','host'].includes(line)){reject(Error('账号或密码错误'));return s.destroy()}
 if(!cmd){resolve(line);return s.destroy()}
 stage=1;s.write(JSON.stringify(cmd)+'\n')
 }else if(stage===1){
 if(!['V','H'].includes(cmd[0])){resolve(line);return s.destroy()}
 if(line!=='OK'){reject(Error(({BUSY:'该账号已在直播',OFFLINE:'邀请码无效或已结束',LIMIT:'不能观看自己或房间已满'})[line]||line));return s.destroy()}
 stage=2;s.setTimeout(0);s.setKeepAlive(true,5000);resolve(s)
 }else event(line,s)
 }
 })
 })
}
