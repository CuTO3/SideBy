const {ipcRenderer,contextBridge}=require('electron')
contextBridge.exposeInMainWorld('layer',{on:f=>ipcRenderer.on('line',(_,text,color)=>f(text,color))})
