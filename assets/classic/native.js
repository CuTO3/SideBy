// 本地预览走限速的画布，发给观众的 WebM 直接来自 Python 编码线程。
let nativeFeed=null,levels=[0,0,0,0],levelPending=false
async function nativePreview(src,h,f,kbps,sound){
 await call('select',src,h,f,kbps,sound)
 const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d')
 canvas.width=Math.round(h*16/9);canvas.height=h
 const s=nativeFeed=canvas.captureStream(0),track=s.getVideoTracks()[0]
 const step=async()=>{
   if(nativeFeed!==s)return
   try{
     if(!$('local').hidden&&!audioOnly()){
       const data=await call('preview')
       if(data&&nativeFeed===s){
         const img=new Image()
         img.src='data:image/jpeg;base64,'+data
         await img.decode()
         if(nativeFeed!==s)return
         if(img.width!==canvas.width||img.height!==canvas.height){
           canvas.width=img.width;canvas.height=img.height
         }
         ctx.drawImage(img,0,0);track.requestFrame()
       }
     }
   }catch(e){if(nativeFeed===s){stop();msg('预览中断，请重新选择来源')}return}
   setTimeout(step,33)
 }
 step()
 return s
}
function nativeStop(){
 if(!nativeFeed)return
 nativeFeed=null
 call('release')
 levels[2]=levels[3]=0
}
window.addEventListener("DOMContentLoaded",()=>setInterval(async()=>{
 if(levelPending||(!nativeFeed&&!micStream))return
 levelPending=true
 try{
   const values=await call('levels')
   if(nativeFeed&&rec)window.sent+=Math.max(0,values[3]-levels[3])
   levels=values
   if(micStream&&levels[0]>.02)setTalk(user,true)
 }finally{levelPending=false}
},90))
