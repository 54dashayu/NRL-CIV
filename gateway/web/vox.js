'use strict';
// Browser microphone detector only; does not enable the box's analog-input VOX.
class VoiceGate {
 constructor(){this.reset();}
 reset(){this.loud=0;this.quiet=0;}
 feed(samples,active,{openDb=-60,closeDb=openDb-8,attackMs=160,hangMs=50}={}){
  const rms=Math.sqrt(samples.reduce((s,v)=>s+v*v,0)/Math.max(1,samples.length));
  const db=rms?20*Math.log10(rms):-100,ms=samples.length/8;
  if(active){this.loud=0;this.quiet=db<closeDb?this.quiet+ms:0;if(this.quiet>=hangMs){this.reset();return 'stop';}}
  else{this.quiet=0;this.loud=db>=openDb?this.loud+ms:0;if(this.loud>=attackMs){this.reset();return 'start';}}
  return null;
 }
}
