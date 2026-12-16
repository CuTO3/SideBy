// Local synthetic test. No media files or remote assets.
function landscape(){
 let seed=173,rnd=()=>((seed=seed*16807%2147483647)/2147483647)
 const layers=[]
 function layer(w){let c=document.createElement('canvas');c.width=w;c.height=720;layers.push(c);return c.getContext('2d')}
 let x=layer(1280)
 function fade(y,h,stops){
  const g=x.createLinearGradient(0,y,0,h)
  stops.forEach(([p,c])=>g.addColorStop(p,c));return g
 }
 function poly(points,color){
 x.beginPath();for(let i=0;i<points.length;i+=2)x.lineTo(points[i],points[i+1]);x.closePath();x.fillStyle=color;x.fill()
 }
 function dot(a,b,r,c){x.fillStyle=c;x.beginPath();x.arc(a,b,r,0,7);x.fill()}
 x.fillStyle=fade(0,620,[[0,'#151742'],[.31,'#49449d'],[.58,'#b578c0'],[.76,'#ffab94'],[1,'#fde6ac']]);x.fillRect(0,0,1280,720)
 for(let j=0;j<260;j++)dot(rnd()*1280,rnd()*340,rnd()*1.6,'#ffffffe0')
 const sun=x.createRadialGradient(916,304,60,916,304,345)
 sun.addColorStop(0,'#ffd9a9d8');sun.addColorStop(1,'#ff8a5200')
 dot(916,304,345,sun)
 dot(916,304,107,fade(190,420,[[0,'#fff9d7'],[1,'#ffbb88']]))
 x.strokeStyle='#ffeed15c';x.lineWidth=1.5
 for(const n of [128,160]){x.beginPath();x.arc(916,304,n,0,7);x.stroke()}
 for(let j=0;j<38;j++){
 const a=rnd()*1280,b=255+rnd()*170,w=rnd()*200+40
 poly([a,b,a+.48*w,b-2,a+.69*w,b-6,a+w,b-7,a+w*.73,b-2], '#ffdec76b')
 }
 function pine(a,b,h,color){
 x.fillStyle=color;x.fillRect(a-h*.019,b-h*.71,h*.038,h*.73)
 for(let i=0;i<7;i++){let y=b-h+i*h*.102,w=h*(.042+i*.017)
 poly([a,y,a-w,y+h*.22,a,y+h*.185,a+w,y+h*.22],color)}
 }
 for(let i=0;i<5;i++){
 x=layer(1920)
 let h=[380,435,475,556,655][i],col=['#976498','#675399','#393b79','#20295a','#0c142e'][i]
 const at=a=>h+Math.sin(a*Math.PI/480+i*3.7)*46+Math.sin(a*Math.PI/160+i)*18+Math.sin(a*Math.PI/80)*7
 for(let a=0;a<1920;a+=4){
 let y=at(a)+rnd()*5
 x.fillStyle=col;x.fillRect(a,y,4,720-y)
 if(i<2&&a%160===0){
 let peak=y-55-rnd()*106
 poly([a-145,y+60,a-43,peak+44,a,peak,a+50,peak+65,a+79,peak+74,a+164,y+80],col)
 poly([a-104,peak+94,a,peak,a-28,peak+52,a-42,peak+49,a-57,peak+71],i?'#b87eb2':'#e298b2')
 }
 if(i>1&&rnd()>.37)pine(a,y+12,rnd()*[0,0,34,73,158][i]+12,col)
 }
 if(i<4){x.fillStyle=fade(h-50,h+140,[[0,'#9399ed00'],[1,'#9d90fb67']]);x.fillRect(0,h-50,1920,300)}
 }
 return (c,t)=>{
 const g=c.getContext('2d',{alpha:false});g.setTransform(c.width/1280,0,0,c.height/720,0,0)
 g.drawImage(layers[0],0,0)
 for(let i=1;i<layers.length;i++){
 const a=t*[0,9,24,62,175,470][i]%1920
 g.drawImage(layers[i],-a,0);g.drawImage(layers[i],1920-a,0)
 }
 for(let i=0;i<48;i++){
 const a=1280-((i*237+t*(98+i*15))%1300),b=500+Math.sin(t*1.2+i)*41+(i*43%190)
 g.fillStyle='#ffcb86';g.fillRect(a,b,i%6+1,2)
 }
 }
}
const paint=landscape()
let demoTimer
function demoStream(h,f){
 const canvas=document.createElement('canvas')
 canvas.width=Math.round(h*16/9);canvas.height=h
 paint(canvas,0)
 const result=canvas.captureStream(0),track=result.getVideoTracks()[0],start=performance.now()
 let next=start
 function draw(){
 const t=performance.now();paint(canvas,(t-start)/1000);track.requestFrame()
 next=Math.max(next+1000/f,t)
 demoTimer=setTimeout(draw,Math.max(0,next-performance.now()))
 }
 draw();return result
}

