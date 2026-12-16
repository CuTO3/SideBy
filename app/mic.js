class Capture extends AudioWorkletProcessor{
 constructor(){super();this.data=new Float32Array(1920);this.pos=0}
 process(inputs){
 const a=inputs[0]?.[0]
 if(a)for(let v of a){
 this.data[this.pos++]=v
 if(this.pos===1920){this.port.postMessage(this.data,[this.data.buffer]);this.data=new Float32Array(1920);this.pos=0}
 }
 return true
 }
}
registerProcessor('room-mic',Capture)
