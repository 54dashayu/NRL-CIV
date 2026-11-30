 'use strict';
// Faceplate knobs are display-only; sliders and microphone keys control levels.
function paintKnobs(){
 document.querySelectorAll('[data-knob]').forEach(b=>{
  b.disabled=true;
  const name=b.dataset.knob,band=b.dataset.knobBand,v=simulation?demo[band]:real[band];
  b.title='仅显示；请使用滑块或手咪功能键调节';
  if(name!=='frequency')b.style.setProperty('--knob-angle',((v?.[name]??0)/255*270-135)+'deg');
 });
}
for(const band of ['A','B'])$('freq'+band).addEventListener('dblclick',()=>{
 if(band!==selected)return;
 const v=simulation?demo[band]:real[band];if(!v)return;
 $('micFrequency').value=(v.frequency/1e6).toFixed(3);$('micFrequency').focus();$('micFrequency').select();
 setText('micFeedback','编辑 '+band+' 段频率，按 ENT 提交。');
});
window.paintKnobs=paintKnobs;
paintKnobs();
