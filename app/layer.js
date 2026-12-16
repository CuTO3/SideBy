const lanes=Array(5).fill(0)
window.layer.on((text,color)=>{
 const t=performance.now(),lane=lanes.indexOf(Math.min(...lanes)),wait=Math.max(lanes[lane]-t,0)
 if(wait>4000)return
 const el=document.createElement('span');el.textContent=text;el.style.color=color;el.style.top=10+lane*innerHeight/5+'px';document.body.append(el)
 const width=el.offsetWidth,speed=innerWidth/7800
 lanes[lane]=t+wait+(width+52)/speed
 const anim=el.animate([{transform:'translateX('+innerWidth+'px)'},{transform:'translateX(-'+(width+6)+'px)'}],{fill:'both',delay:wait,duration:(innerWidth+width+6)/speed})
 anim.onfinish=()=>el.remove()
})
