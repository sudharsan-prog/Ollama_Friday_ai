const $ = (selector, root=document) => root.querySelector(selector);
const $$ = (selector, root=document) => [...root.querySelectorAll(selector)];
let reactorState = "IDLE";
let reactorProgress = 0;

const sectionTitles = {
  command:"FRIDAY COMMAND CENTRE", research:"Web Research", documents:"Document Intelligence",
  property:"Property Intelligence", desktop:"Desktop Control", image:"AI Image Studio",
  code:"Code Intelligence", memory:"Memory & Sessions", settings:"Settings", chat:"FRIDAY Chat"
};

$$('.nav-button[data-section]').forEach(button => button.addEventListener('click', () => {
  $$('.nav-button').forEach(item => item.classList.toggle('active', item === button));
  $$('.content-section').forEach(section => section.classList.toggle('active', section.id === `${button.dataset.section}-section`));
  $('#section-title').textContent = sectionTitles[button.dataset.section] || button.dataset.section;
  if (button.dataset.section === 'documents') refreshDocuments();
}));

function setReactor(state, progress=0, agent="FRIDAY STANDBY") {
  reactorState = state;
  reactorProgress = Math.max(0, Math.min(100, progress));
  $('#reactor-status').textContent = state;
  $('#reactor-progress').textContent = `${reactorProgress}%`;
  $('#reactor-agent').textContent = agent;
  document.body.dataset.reactor = state.toLowerCase().replaceAll(' ', '-');
}

function drawReactor() {
  const canvas = $('#reactor-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const cx=280, cy=280;
  const now=performance.now()/1000;
  ctx.clearRect(0,0,560,560);
  ctx.save();
  ctx.translate(cx,cy);
  const intensity = reactorState === 'THINKING' || reactorState === 'SEARCHING' || reactorState === 'EXECUTING' ? 1.5 : 1;
  for (let ring=0; ring<5; ring++) {
    ctx.save(); ctx.rotate(now*(ring%2 ? -0.12 : 0.15)*(ring+1)/2);
    ctx.strokeStyle = ring === 4 ? 'rgba(125,255,201,.8)' : 'rgba(37,196,255,.42)';
    ctx.lineWidth = ring === 4 ? 3 : 1.4;
    ctx.setLineDash(ring % 2 ? [8,12] : [48,18]);
    ctx.beginPath(); ctx.arc(0,0,92+ring*34,0,Math.PI*2); ctx.stroke(); ctx.restore();
  }
  ctx.rotate(-now*.08);
  ctx.strokeStyle='rgba(99,220,255,.28)'; ctx.lineWidth=1;
  for(let i=0;i<24;i++){const a=i*Math.PI*2/24; ctx.beginPath();ctx.moveTo(Math.cos(a)*210,Math.sin(a)*210);ctx.lineTo(Math.cos(a)*228,Math.sin(a)*228);ctx.stroke();}
  ctx.rotate(now*.08);
  const pulse=9*Math.sin(now*3*intensity);
  const gradient=ctx.createRadialGradient(0,0,8,0,0,72+pulse);
  gradient.addColorStop(0,'rgba(220,255,248,1)'); gradient.addColorStop(.18,'rgba(92,255,180,.98)'); gradient.addColorStop(.55,'rgba(22,196,181,.42)'); gradient.addColorStop(1,'rgba(0,90,120,0)');
  ctx.fillStyle=gradient; ctx.beginPath();ctx.arc(0,0,72+pulse,0,Math.PI*2);ctx.fill();
  ctx.strokeStyle='rgba(145,255,213,.9)';ctx.lineWidth=3;ctx.beginPath();ctx.arc(0,0,52+pulse*.4,0,Math.PI*2);ctx.stroke();
  ctx.restore();
  requestAnimationFrame(drawReactor);
}
requestAnimationFrame(drawReactor);

async function api(path, options={}) {
  const response=await fetch(path,options);
  const data=await response.json().catch(()=>({}));
  if(!response.ok) throw new Error(data.error||'Request failed');
  return data;
}

async function executeCommand(text) {
  if(!text.trim()) return;
  setReactor('THINKING',10,'CLASSIFYING REQUEST');
  try {
    const data=await api('/api/agent/execute',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:text,language:$('#language-select')?.value||'auto',formats:['markdown'],screenshot:false})});
    if(data.data?.pending_action_id || data.requires_approval) setReactor('WAITING FOR APPROVAL',70,'APPROVAL REQUIRED');
    else if(data.success) setReactor('COMPLETED',100,data.classification?.agent||'FRIDAY');
    else setReactor('ERROR',100,'EXECUTION FAILED');
    appendChat('user',text);
    appendChat('assistant',data.response||data.error||data.message||'No response');
  } catch(error) { setReactor('ERROR',100,'EXECUTION FAILED'); appendChat('assistant',error.message); }
}

function appendChat(role,text) {
  const messages=$('#messages'); if(!messages) return;
  const article=document.createElement('article'); article.className=`message ${role}`;
  const avatar=document.createElement('div'); avatar.className='avatar'; avatar.textContent=role==='user'?'Y':'F';
  const bubble=document.createElement('div'); bubble.className='bubble'; bubble.textContent=text;
  article.append(avatar,bubble); messages.append(article); messages.scrollTop=messages.scrollHeight;
}

$('#command-form')?.addEventListener('submit',event=>{event.preventDefault();const input=$('#command-input');executeCommand(input.value);input.value='';});
$('#chat-form')?.addEventListener('submit',event=>{event.preventDefault();const input=$('#chat-input');executeCommand(input.value);input.value='';});

$('#command-mic')?.addEventListener('click',async()=>{
  setReactor('LISTENING',30,'MICROPHONE ACTIVE');
  try { const data=await api('/api/voice/listen',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:true,seconds:8})}); setReactor('THINKING',45,'TRANSCRIBING'); if(data.text){$('#command-input').value=data.text;executeCommand(data.text);} }
  catch(error){setReactor('ERROR',100,error.message);}
});

async function refreshStatus() {
  try {
    const data=await api('/api/status');
    $('#model-name').textContent=data.model||'No model';
    updateSystem(data.system||{}); updateAgentMonitor(data); updateMemory(data); updateSettings(data);
  } catch(error){console.warn(error);}
}

function updateSystem(system) {
  const target=$('#system-metrics'); if(!target)return;
  const metrics=[['CPU',system.cpu_percent!=null?`${system.cpu_percent}%`:'N/A'],['RAM',system.ram_percent!=null?`${system.ram_percent}%`:'N/A'],['DISK',system.disk_percent!=null?`${system.disk_percent}%`:'N/A'],['GPU',system.gpu?`${system.gpu.utilization_percent}%`:'N/A'],['INTERNET',system.internet?'CONNECTED':'OFFLINE'],['FLASK','ONLINE'],['OLLAMA','CHECKED']];
  target.innerHTML=metrics.map(([name,value])=>`<div class="metric"><span>${name}</span><strong>${value}</strong></div>`).join('');
}

function updateAgentMonitor(status) {
  const target=$('#agent-monitor'); if(!target)return;
  const agents=[['Core Intelligence','active'],['Web Research',status.research?.active?'running':'standby'],['Document Intelligence',status.documents?'standby':'offline'],['TNREGINET','standby'],['Desktop Control','standby'],['Coding Assistant','disabled'],['Image Generation','disabled'],['Voice Assistant','standby']];
  target.innerHTML=agents.map(([name,state])=>`<div class="agent-node ${state}"><i></i><div><strong>${name}</strong><span>${state.toUpperCase()}</span></div></div>`).join('');
}

async function refreshApprovals() {
  try {
    const data=await api('/api/permissions/pending');
    const target=$('#approval-centre'); const pending=data.pending||[];
    $('#approval-count').textContent=`${pending.length} PENDING`;
    target.innerHTML=pending.length?'':'<div class="empty-state">NO PENDING APPROVALS</div>';
    pending.forEach(item=>{
      const card=document.createElement('div'); card.className='approval-card';
      card.innerHTML=`<strong>${item.action}</strong><span>${item.reason||'Approval requested'}</span><small>Target: ${JSON.stringify(item.payload)}</small><div><button data-operation="approve">APPROVE</button><button data-operation="reject">REJECT</button></div>`;
      card.querySelector('[data-operation="approve"]').addEventListener('click',()=>resolveApproval(item.id,'approve'));
      card.querySelector('[data-operation="reject"]').addEventListener('click',()=>resolveApproval(item.id,'reject'));
      target.append(card);
    });
  } catch(error){console.warn(error);}
}

async function resolveApproval(id,operation) {
  try { const data=await api(`/api/permissions/${id}/${operation}`,{method:'POST'}); appendChat('assistant',data.success?`Action ${operation}d successfully.`:data.error||'Approval update failed'); refreshApprovals(); }
  catch(error){appendChat('assistant',error.message);}
}

const eventSource=new EventSource('/api/events');
eventSource.onmessage=event=>{
  const item=JSON.parse(event.data); const target=$('#event-stream'); if(!target)return;
  const row=document.createElement('div'); row.className='event-row'; row.innerHTML=`<span>${item.timestamp}</span><strong>${item.event_type}</strong><b>${item.status}</b><p>${item.message}</p>`; target.prepend(row); while(target.children.length>20)target.lastChild.remove();
  if(item.status==='running')setReactor(item.event_type==='agent_selected'?'EXECUTING':'THINKING',item.progress||0,item.agent_id||'FRIDAY');
  if(item.status==='waiting_approval')setReactor('WAITING FOR APPROVAL',item.progress||70,item.agent_id||'FRIDAY');
  if(item.status==='completed')setReactor('COMPLETED',100,item.agent_id||'FRIDAY');
  if(item.status==='failed')setReactor('ERROR',100,item.agent_id||'FRIDAY');
  if(item.status==='cancelled')setReactor('COMPLETED',100,'TASK CANCELLED');
  refreshApprovals();
};

$('#research-form')?.addEventListener('submit',async event=>{event.preventDefault();const query=$('#research-query').value.trim();if(!query)return;setReactor('SEARCHING',25,'WEB RESEARCH');try{const data=await api('/api/agent/execute',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:`Search ${query}`,formats:['markdown']})});$('#research-results').textContent=data.response||data.error||'No research response';setReactor(data.success?'COMPLETED':'ERROR',100,'WEB RESEARCH');}catch(error){$('#research-results').textContent=error.message;setReactor('ERROR',100,'WEB RESEARCH');}});

$('#property-form')?.addEventListener('submit',async event=>{event.preventEvent?.();event.preventDefault();const query=$('#property-query').value.trim();if(!query)return;setReactor('SEARCHING',25,'TNREGINET');try{const data=await api('/api/agent/execute',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:query})});$('#property-results').textContent=data.response||data.error||'No property response';setReactor(data.success?'COMPLETED':'ERROR',100,'TNREGINET');}catch(error){$('#property-results').textContent=error.message;setReactor('ERROR',100,'TNREGINET');}});

$$('.desktop-action').forEach(button=>button.addEventListener('click',async()=>{
  const action=button.dataset.action; const payload={};
  if(action==='open_app')payload.app=button.dataset.app;
  if(action==='capture_screenshot')payload.path='data/screenshots';
  try {await api('/api/desktop/request',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action, payload, reason:action==='capture_screenshot'?'Capture the current screen.':'Open a registered application.'})});refreshApprovals();setReactor('WAITING FOR APPROVAL',70,'DESKTOP CONTROL');}catch(error){appendChat('assistant',error.message);} 
}));

$('#folder-search-form')?.addEventListener('submit',async event=>{event.preventDefault();try{const data=await api('/api/desktop/search',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({path:$('#folder-search-path').value,pattern:$('#folder-search-pattern').value,limit:100})});appendChat('assistant',data.matches?.join('\n')||'No matching files found.');}catch(error){appendChat('assistant',error.message);}});

function updateMemory(status) {
  const target=$('#memory-content'); if(!target)return;
  target.innerHTML=`<div class="memory-card"><strong>Conversation History</strong><p>Local chat is available in this session.</p></div><div class="memory-card"><strong>Task History</strong><p>${(status.tasks||[]).length} stored tasks</p></div><div class="memory-card"><strong>Research History</strong><p>Saved sessions and reports remain under data/reports.</p></div><div class="memory-card"><strong>Execution History</strong><p>${status.agent_trace_count||0} recorded metadata traces</p></div>`;
}

function updateSettings(status) {
  const target=$('#settings-content'); if(!target)return;
  target.innerHTML=`<div class="setting-card"><strong>Ollama Endpoint</strong><input value="${status.hybrid?.ollama_host||'http://127.0.0.1:11434'}" readonly></div><div class="setting-card"><strong>Active Model</strong><input value="${status.model||''}" readonly></div><div class="setting-card"><strong>Search Provider</strong><input value="${status.hybrid?.search_provider||'configured provider'}" readonly></div><div class="setting-card"><strong>Voice Engine</strong><input value="Browser STT + FRIDAY TTS" readonly></div><div class="setting-card"><strong>Ambient Mode</strong><label><input type="checkbox"> Consent required</label></div>`;
}

async function refreshDocuments() {
  try { const data=await api('/api/documents'); const target=$('#document-library'); if(!target)return; target.innerHTML=(data.documents||[]).map(doc=>`<div class="document-row"><strong>${doc.filename}</strong><small>${doc.file_type} · ${doc.indexed?'Indexed':'Not indexed'}</small></div>`).join('')||'No documents uploaded.'; }
  catch(error){if($('#document-library'))$('#document-library').textContent=error.message;}
}

refreshStatus(); refreshApprovals(); refreshDocuments();
setInterval(refreshStatus,5000); setInterval(refreshApprovals,5000);
