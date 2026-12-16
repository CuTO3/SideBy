const {ipcRenderer:i,contextBridge}=require('electron')
contextBridge.exposeInMainWorld('live',{call:(...a)=>i.invoke('call',...a),packet:b=>i.send('packet',b),listen:f=>i.on('event',(_,k,d)=>f(k,d))})
