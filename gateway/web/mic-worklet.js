class NrlMicCapture extends AudioWorkletProcessor {
  constructor(){super();this.out=[];this.sum=0;this.weight=0;this.ratio=sampleRate/8000;}
  process(inputs){
    const input=inputs[0]?.[0];if(!input)return true;
    // Area-average resampling with fractional carry; no discontinuity between blocks.
    for(const sample of input){
      let remaining=1;
      while(remaining>1e-9){
        const take=Math.min(remaining,this.ratio-this.weight);
        this.sum+=sample*take;this.weight+=take;remaining-=take;
        if(this.weight>=this.ratio-1e-9){
          this.out.push(this.sum/this.ratio);this.sum=0;this.weight=0;
          if(this.out.length===320){this.port.postMessage(new Float32Array(this.out));this.out=[];}
        }
      }
    }
    return true;
  }
}
registerProcessor('nrl-mic-capture',NrlMicCapture);
