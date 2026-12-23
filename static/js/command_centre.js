const $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>[...r.querySelectorAll(s)];
let reactor='STANDBY', progress=0, assistantAudio=null;

function clock(){const d=new Date();$('#clock-time').textContent=d.toLocaleTimeString('en-GB',{hour12:false});$('#clock-date').textContent=d.toLocaleDateString('en-US',{weekday:'long',day:'2-digit',month:'long',year:'numeric'}).toUpperCase();}
setInterval(clock,1000);clock();

$$('.top-tab').forEach(tab=>tab.addEventListener('click',()=>{
  $$('.top-tab').forEach(t=>t.classList.toggle('active',t===tab));
  $$('.view').forEach(v=>v.classList.remove('active'));
  $('#'+tab.dataset.view+'-view').classList.add('active');
  if(tab.dataset.view==='documents')refreshDocuments();
}));

function setReactor(state,agent='FRIDAY CORE',pct=0){reactor=state;progress=pct;$('#core-status').textContent=state;$('#reactor-status').textContent=state;$('#reactor-agent').textContent=agent;document.body.dataset.reactor=state.toLowerCase().replaceAll(' ','-');$$('.state-rail button').forEach(b=>b.classList.toggle('active',b.dataset.state===state));}

function drawReactor(){
 const c=$('#reactor-canvas');if(!c)return;const ctx=c.getContext('2d'),cx=360,cy=360,t=performance.now()/1000;ctx.clearRect(0,0,720,720);ctx.save();ctx.translate(cx,cy);
 const active=reactor==='THINKING'||reactor==='SEARCHING'||reactor==='EXECUTING';
 for(let r=0;r<8;r++){ctx.save();ctx.rotate(t*(r%2?-0.12:0.1)*(1+r*.08));ctx.setLineDash(r%3?[10,14]:[28,9]);ctx.strokeStyle=r===7?'rgba(126,255,203,.62)':'rgba(63,191,238,.38)';ctx.lineWidth=r===7?2:.8;ctx.beginPath();ctx.ellipse(0,0,118+r*30,118+r*30*.78,r*.15,0,Math.PI*2);ctx.stroke();ctx.restore();}
 ctx.rotate(t*.16);ctx.strokeStyle='rgba(99,210,255,.35)';ctx.lineWidth=1;ctx.setLineDash([3,8]);ctx.beginPath();ctx.arc(0,0,106,0,Math.PI*2);ctx.stroke();ctx.setLineDash([]);
 for(let i=0;i<18;i++){const a=i*Math.PI*2/18,r1=122,r2=144+Math.sin(t*2+i)*5;ctx.strokeStyle='rgba(98,220,255,.28)';ctx.beginPath();ctx.moveTo(Math.cos(a)*r1,Math.sin(a)*r1);ctx.lineTo(Math.cos(a)*r2,Math.sin(a)*r2);ctx.stroke();}
 const pulse=8+Math.sin(t*3)*(active?10:4);const g=ctx.createRadialGradient(0,0,6,0,0,88+pulse);g.addColorStop(0,'rgba(242,255,255,1)');g.addColorStop(.15,'rgba(121,255,213,.98)');g.addColorStop(.48,'rgba(44,194,210,.46)');g.addColorStop(.75,'rgba(39,123,205,.18)');g.addColorStop(1,'rgba(20,83,150,0)');ctx.fillStyle=g;ctx.beginPath();ctx.arc(0,0,88+pulse,0,Math.PI*2);ctx.fill();ctx.strokeStyle='rgba(137,255,224,.92)';ctx.lineWidth=3;ctx.beginPath();ctx.arc(0,0,58,0,Math.PI*2);ctx.stroke();ctx.restore();requestAnimationFrame(drawReactor);
}
requestAnimationFrame(drawReactor);

async function api(path,opt={}){const r=await fetch(path,opt),d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.error||'Request failed');return d}

async function status(){
  try{
    const d=await api('/api/status');
    $('#top-model').textContent=d.model||'qwen3:8b';
    updateSystem(d.system||{});
    updateModules(d);
    updateSettings(d);
    updateTaskHistory(d.tasks||[]);
  }catch(e){
    console.warn(e);
  }
}

async function speakResponse(text){
  const clean=String(text||'').replace(/```[^]*?```/g,' ').replace(/[`*_#>\[\]]/g,' ').replace(/https?:\/\/\S+/g,' ').replace(/\s+/g,' ').trim();
  if(!clean)return;
  try{
    if(assistantAudio){assistantAudio.pause();assistantAudio=null}
    const r=await fetch('/api/speak',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:clean,language:'en-IN'})});
    if(!r.ok){const d=await r.json().catch(()=>({}));throw new Error(d.error||'Speech synthesis failed')}
    const blob=await r.blob();
    const url=URL.createObjectURL(blob);assistantAudio=new Audio(url);
    assistantAudio.addEventListener('ended',()=>URL.revokeObjectURL(url),{once:true});
    await assistantAudio.play();
    pushEvent('voice_output','speaking','Assistant speech started');
  }catch(e){pushEvent('voice_output_error','failed',e.message);console.warn('Speech playback failed:',e)}
}

function updateSystem(s){const host=$('#system-metrics');const metrics=[['CPU',s.cpu_percent!=null?s.cpu_percent+'%':'N/A'],['RAM',s.ram_percent!=null?s.ram_percent+'%':'N/A'],['DISK',s.disk_percent!=null?s.disk_percent+'%':'N/A'],['GPU',s.gpu&&s.gpu.utilization_percent?s.gpu.utilization_percent+'%':'N/A']];host.innerHTML=metrics.map(([n,v])=>`<div class="ring-metric"><b>${v}</b><span>${n}</span></div>`).join('')}
function updateModules(d){const modules=[['Core Intelligence','ONLINE'],['Web Research','READY'],['Document Intelligence','LOCAL'],['TNREGINET','READY'],['Desktop Control','GUARD'],['Voice Assistant','READY'],['Coding Assistant','DISABLED'],['Image Studio','DISABLED']];$('#module-count').textContent=modules.filter(m=>m[1]!=='DISABLED').length+' ONLINE';$('#module-list').innerHTML=modules.map(([n,s])=>`<div class="module-row"><i class="${s==='DISABLED'?'disabled':''}"></i><strong>${n}</strong><small>${s}</small></div>`).join('')}
function updateSettings(d){const grid=$('#settings-grid');if(!grid)return;grid.innerHTML=`<div class="setting-card"><strong>OLLAMA ENDPOINT</strong><input readonly value="${d.hybrid?.ollama_host||'http://127.0.0.1:11434'}"></div><div class="setting-card"><strong>ACTIVE MODEL</strong><input readonly value="${d.model||''}"></div><div class="setting-card"><strong>SEARCH PROVIDER</strong><input readonly value="${d.hybrid?.search_provider||'Configured provider'}"></div><div class="setting-card"><strong>DOCUMENT STORAGE</strong><input readonly value="data/documents (local)"></div><div class="setting-card"><strong>VOICE ENGINE</strong><input readonly value="Whisper STT + Piper / Edge TTS"></div><div class="setting-card"><strong>PERMISSION MODE</strong><input readonly value="Approval required"></div><div class="setting-card setting-log"><strong>APPLICATION LOG</strong><pre id="application-log">Loading log…</pre></div>`;refreshLogs();}

async function approvals(){try{const d=await api('/api/permissions/pending'),pending=d.pending||[];$('#approval-count').textContent=pending.length+' PENDING';const box=$('#approval-list');if(!pending.length){box.innerHTML='<div class="empty">No pending approvals</div>';return}box.innerHTML=pending.map(a=>`<div class="approval-item"><strong>${escapeHTML(a.action)}</strong><small>${escapeHTML(a.reason||'Approval requested')}</small><small>Target: ${escapeHTML(JSON.stringify(a.payload).slice(0,90))}</small><div class="approval-actions"><button data-approve="${a.id}">APPROVE</button><button data-reject="${a.id}">REJECT</button></div></div>`).join('');$$('[data-approve]').forEach(b=>b.onclick=()=>resolve(b.dataset.approve,'approve'));$$('[data-reject]').forEach(b=>b.onclick=()=>resolve(b.dataset.reject,'reject'))}catch(e){console.warn(e)}}
function escapeHTML(s){const d=document.createElement('div');d.textContent=s||'';return d.innerHTML}
async function resolve(id,op){try{await api('/api/permissions/'+id+'/'+op,{method:'POST'});approvals();pushEvent(op==='approve'?'action_approved':'action_rejected',op==='approve'?'approved':'cancelled','Permission decision recorded');}catch(e){pushEvent('approval_error','failed',e.message)}}

function updateTaskHistory(tasks){const active=tasks.filter(t=>!['completed','failed','cancelled','rejected','interrupted'].includes(t.status));$('#task-count').textContent=active.length+' ACTIVE';const box=$('#task-list');if(!tasks.length){box.innerHTML='<div class="empty">No active tasks</div>';return}box.innerHTML=tasks.slice(0,8).map(t=>`<div class="task-item"><strong>${escapeHTML(t.safe_message||t.agent_id)}</strong><small>${escapeHTML(t.status.toUpperCase())} · ${t.progress}%</small><div class="bar"><i style="width:${t.progress}%"></i></div></div>`).join('')}

async function execute(text){
  if(!text.trim())return;
  setReactor('THINKING','CLASSIFYING REQUEST',10);
  try{
    const d=await api('/api/agent/execute',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:text,language:'en-IN',formats:['markdown']})});
    const response=d.output||d.response||d.data?.reply||d.error||d.message||'';
    if(d.data?.pending_action_id||d.requires_approval) setReactor('WAITING FOR APPROVAL','APPROVAL REQUIRED',70);
    else if(d.success) setReactor('COMPLETED',d.classification?.agent||'FRIDAY',100);
    else setReactor('ERROR','EXECUTION FAILED',100);
    pushOperation(text,response||'No response');
    
    if(d.success&&response)speakResponse(response);
  }catch(e){
    setReactor('ERROR','EXECUTION FAILED',100);
    pushOperation(text,e.message);
    pushEvent('execution_error','failed',e.message);
  }
}
function pushOperation(q,r){const txt=(typeof r==='string')?r:(r&&typeof r==='object'?(r.reply||r.response||r.spoken||r.message||r.summary||r.analysis||JSON.stringify(r)):String(r||''));const box=$('#operation-list');if(box.querySelector('.empty'))box.innerHTML='';const row=document.createElement('div');row.className='operation-item';row.innerHTML=`<strong>${escapeHTML(String(q||'').slice(0,55))}</strong><small>${escapeHTML(txt.slice(0,180))}</small>`;box.prepend(row)}
function updateOperations(taskId,q,r,status){pushOperation(q,r)}

$('#command-form').addEventListener('submit',e=>{e.preventDefault();const i=$('#command-input');execute(i.value);i.value=''});
async function listen(){setReactor('LISTENING','MICROPHONE ACTIVE',20);try{const d=await api('/api/voice/listen',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:true,seconds:8})});if(d.text){$('#command-input').value=d.text;execute(d.text)}}catch(e){setReactor('ERROR','MICROPHONE ERROR',100);pushEvent('voice_error','failed',e.message)}}
$('#voice-mic').addEventListener('click',listen);$('#bottom-mic').addEventListener('click',listen);

$('#research-form').addEventListener('submit',async e=>{e.preventDefault();const q=$('#research-query').value.trim();if(!q)return;setReactor('SEARCHING','WEB RESEARCH',25);try{const d=await api('/api/agent/execute',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:'Research '+q,formats:['markdown']})});const response=d.response||d.error||'No response';$('#research-output').textContent=response;setReactor(d.success?'COMPLETED':'ERROR','WEB RESEARCH',100);if(d.success)speakResponse(response)}catch(e){$('#research-output').textContent=e.message;setReactor('ERROR','WEB RESEARCH',100)}});

async function refreshDocuments(){try{const d=await api('/api/documents'),box=$('#document-list');box.innerHTML=d.documents?.length?d.documents.map(x=>`<div class="document-row"><strong>${escapeHTML(x.filename)}</strong><small>${escapeHTML(x.file_type)} · ${x.indexed?'Indexed':'Not indexed'}</small></div>`).join(''):'<div class="empty">No documents uploaded</div>'}catch(e){$('#document-list').textContent=e.message}}
$('#document-upload-form').addEventListener('submit',async e=>{e.preventEvent?.();e.preventDefault();const f=$('#document-file').files[0];if(!f)return;const fd=new FormData();fd.append('file',f);try{const d=await api('/api/documents/upload',{method:'POST',body:fd});$('#document-output').textContent=d.message||'Uploaded';refreshDocuments()}catch(x){$('#document-output').textContent=x.message}});
$('#document-question-form').addEventListener('submit',async e=>{e.preventDefault();const q=$('#document-question').value.trim();if(!q)return;try{const d=await api('/api/documents/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,language:'auto'})});$('#document-output').textContent=(d.answer||d.error||'No answer')+(d.sources?.length?'\n\nSources:\n'+d.sources.map(s=>s.filename+' · '+(s.page_number||s.page_label)).join('\n'):'')}catch(x){$('#document-output').textContent=x.message}});

async function refreshLogs(){try{const d=await api('/api/logs?limit=80');const box=$('#application-log');if(box)box.textContent=d.lines?.join('\n')||'No log entries.'}catch(e){const box=$('#application-log');if(box)box.textContent=e.message}}

function pushEvent(type,status,message){const box=$('#event-stream');if(box.querySelector('.empty'))box.innerHTML='';const r=document.createElement('div');r.className='event-item';r.innerHTML=`<span>${new Date().toLocaleTimeString()}</span><strong>${escapeHTML(type)}</strong><p>${escapeHTML(message)}</p>`;box.prepend(r)}
const es=new EventSource('/api/events');es.onmessage=e=>{const d=JSON.parse(e.data);pushEvent(d.event_type,d.status,d.message);if(d.status==='running')setReactor(d.event_type==='agent_selected'?'EXECUTING':'THINKING',d.agent_id||'FRIDAY',d.progress||0);if(d.status==='waiting_approval')setReactor('WAITING FOR APPROVAL',d.agent_id||'FRIDAY',d.progress||70);if(d.status==='completed')setReactor('COMPLETED',d.agent_id||'FRIDAY',100);if(d.status==='failed')setReactor('ERROR',d.agent_id||'FRIDAY',100);status();approvals()};es.onerror=()=>pushEvent('event_stream','offline','Live event connection unavailable');

status();approvals();refreshDocuments();refreshLogs();setInterval(status,5000);setInterval(approvals,5000);setInterval(refreshLogs,10000);
