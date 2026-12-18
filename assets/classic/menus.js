// 保留 select 数据绑定，在当前窗口绘制菜单，避免 Qt 原生弹出窗口拖影。
;(()=>{
 const menu=document.createElement('div')
 menu.className='choices';menu.hidden=true;menu.setAttribute('role','listbox')
 document.body.append(menu)
 let owner=null
 function close(){
   owner?.setAttribute('aria-expanded','false')
   menu.hidden=true;owner=null
 }
 function open(select){
   if(owner===select)return close()
   close();owner=select
   select.focus({preventScroll:true})
   select.setAttribute('aria-expanded','true')
   menu.replaceChildren()
   for(const option of select.options){
     const row=document.createElement('button')
     row.type='button';row.disabled=option.disabled
     row.setAttribute('role','option');row.setAttribute('aria-selected',option.selected)
     if(select.id==='tone'){
       const dot=document.createElement('i')
       dot.style.background=option.value
       row.append(dot)
     }
     row.append(option.textContent)
     row.onclick=()=>{
       const changed=select.selectedIndex!==option.index
       select.selectedIndex=option.index
       close();select.focus({preventScroll:true})
       if(changed)for(const name of ['input','change'])select.dispatchEvent(new Event(name,{bubbles:true}))
     }
     menu.append(row)
   }
   const r=select.getBoundingClientRect()
   menu.style.minWidth=Math.max(108,r.width)+'px'
   menu.hidden=false
   const w=menu.offsetWidth,h=menu.offsetHeight
   menu.style.left=Math.max(6,Math.min(innerWidth-w-6,r.left))+'px'
   menu.style.top=Math.max(6,r.bottom+6+h<=innerHeight?r.bottom+5:r.top-h-5)+'px'
   const selected=menu.querySelector('[aria-selected=true]')
   if(selected)menu.scrollTop=Math.max(0,selected.offsetTop-(menu.clientHeight-selected.offsetHeight)/2)
 }
 for(const select of document.querySelectorAll('select')){
   select.setAttribute('aria-expanded','false')
   select.onmousedown=e=>{
     if(e.button!==0)return
     e.preventDefault();e.stopPropagation();open(select)
   }
   select.onclick=e=>e.preventDefault()
 }
 document.addEventListener('pointerdown',e=>{
   if(!menu.contains(e.target)&&e.target!==owner)close()
 },true)
 document.addEventListener('keydown',e=>{
   const select=e.target.closest('select')
   if(!owner&&select&&['Enter',' ','ArrowDown','ArrowUp','F4'].includes(e.key)){
     e.preventDefault();e.stopImmediatePropagation();open(select)
   }else if(owner){
     if(e.key==='Tab'){close();return}
     if(!['Escape','ArrowDown','ArrowUp','Enter',' '].includes(e.key))return
     e.preventDefault();e.stopImmediatePropagation()
     if(e.key==='Escape'){owner.focus({preventScroll:true});close();return}
     const rows=[...menu.querySelectorAll('button:not(:disabled)')]
     let i=rows.indexOf(document.activeElement)
     if(i<0)i=rows.findIndex(row=>row.getAttribute('aria-selected')==='true')
     if(e.key==='ArrowDown'||e.key==='ArrowUp')rows[(i+(e.key==='ArrowDown'?1:-1)+rows.length)%rows.length]?.focus()
     else rows[i]?.click()
   }
 },true)
 window.addEventListener('blur',close)
 window.addEventListener('resize',close)
 document.addEventListener('scroll',e=>{if(e.target!==menu)close()},true)
})()
