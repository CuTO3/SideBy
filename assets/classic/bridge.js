// 每个页面只与宿主的本地 WebChannel 交换消息，不开放 HTTP 监听端口。
(()=>{
 let next=0,receive
 const requests=new Map()
 const ready=new Promise(resolve=>new QWebChannel(qt.webChannelTransport,channel=>{
   const host=channel.objects.native
   host.response.connect((id,text)=>{
     const pending=requests.get(id)
     if(!pending)return
     requests.delete(id)
     const [value,error]=JSON.parse(text)
     if(error)pending.reject(new Error(error))
     else pending.resolve(value)
   })
   host.streamEvent.connect((kind,text)=>{
     if(!receive)return
     if(kind==='control')return receive(kind,JSON.parse(text))
     const bytes=atob(text),data=new Uint8Array(bytes.length)
     for(let i=0;i<data.length;i++)data[i]=bytes.charCodeAt(i)
     receive(kind,data)
   })
   resolve(host)
 }))
 function call(...args){
   return ready.then(host=>new Promise((resolve,reject)=>{
     const id=++next
     requests.set(id,{resolve,reject})
     host.invoke(id,JSON.stringify(args))
   }))
 }
 window.live={call,listen:fn=>receive=fn,packet:async data=>{
   const host=await ready
   let str=''
   for(let i=0;i<data.length;i+=16384)str+=String.fromCharCode(...data.subarray(i,i+16384))
   host.packet(btoa(str))
 }}
 document.addEventListener('keydown',e=>{
   if(e.key==='Escape'&&document.body.classList.contains('floating')){
     e.preventDefault();e.stopImmediatePropagation();call('mini',false)
   }
 },true)
 const region=el=>el.closest('header,#floatbar')&&!el.closest('button,input,select,video,.caption')
 function edges(e){
   if(document.body.classList.contains('cinema'))return 0
   return (e.clientY<5?1:e.clientY>innerHeight-6?8:0)|(e.clientX<5?2:e.clientX>innerWidth-6?4:0)
 }
 document.addEventListener('mousedown',e=>{
   if(e.button!==0||e.target.closest('button,select,input,label,dialog,.choices'))return
   const edge=edges(e)
   if(edge)call('size',edge)
   else if(region(e.target))call(e.detail===2?'max':'drag')
 })
 document.addEventListener('mousemove',e=>{
   const n=edges(e)
   document.documentElement.style.cursor=({1:'n',8:'s',2:'w',4:'e',3:'nw',5:'ne',10:'sw',12:'se'})[n]?.concat('-resize')||''
 })
})()
