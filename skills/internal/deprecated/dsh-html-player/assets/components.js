// ed-component-runtime-v1: archived inside extra.js for durable reproduction.
(()=>{
  for(const edTrace of document.querySelectorAll('.ed-trace')){
    const edEvents=[...edTrace.querySelectorAll('.ed-trace-events > li')];
    if(!edEvents.length)continue;
    let edCursor=0;
    const edControls=document.createElement('div');edControls.className='ed-trace-controls';edControls.dataset.copyIgnore='';
    const edButtons=['Previous event','Next event','Reset'].map(label=>{const b=document.createElement('button');b.type='button';b.textContent=label;edControls.append(b);return b});
    const edCount=document.createElement('span');edCount.className='ed-trace-count';edCount.setAttribute('aria-live','polite');edControls.append(edCount);
    const edStates=document.createElement('div');edStates.className='ed-trace-states';edStates.dataset.copyIgnore='';
    edTrace.prepend(edControls);edTrace.append(edStates);
    function edPaint(){
      const event=edEvents[edCursor];
      edEvents.forEach((item,i)=>{if(i===edCursor)item.setAttribute('aria-current','step');else item.removeAttribute('aria-current');item.querySelector('p').hidden=i!==edCursor;});
      edCount.textContent=`Event ${edCursor+1} of ${edEvents.length}`;edButtons[0].disabled=edCursor===0;edButtons[1].disabled=edCursor===edEvents.length-1;
      const state=[`Published: ${event.dataset.published}`,`Worktree: ${event.dataset.worktree}`,`Lease: ${event.dataset.lease}`];
      edStates.replaceChildren(...state.map(label=>{const span=document.createElement('span');span.textContent=label;return span}));
      // Export includes the complete event list and current state, excluding duplicate UI text.
      edTrace.dataset.markdown=edEvents.map((item,i)=>`${i+1}. ${item.querySelector('h3').textContent}: ${item.querySelector('p').textContent}`).join('\n')+'\nCurrent event: '+(edCursor+1)+'. '+state.join('; ');
    }
    edButtons.forEach((button,i)=>button.addEventListener('click',()=>{stopSpeech();edCursor=i===2?0:Math.max(0,Math.min(edEvents.length-1,edCursor+(i===0?-1:1)));edPaint();prepare()}));
    edPaint();
  }
  prepare();
})();
