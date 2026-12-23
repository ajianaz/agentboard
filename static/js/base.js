// __preamble__

// // ── State ──
let S={projects:[],currentSlug:null,poll:null,taskPanelOpen:false};


// // ── Workflow stages (per-project statuses) ──
const DEFAULT_STAGES=[
  {key:'proposed',label:'Proposed',color:'#f59e0b',approval:true},
  {key:'todo',label:'To Do',color:'#6b7280',approval:false},
  {key:'in_progress',label:'In Progress',color:'#3b82f6',approval:false},
  {key:'review',label:'Review',color:'#8b5cf6',approval:true},
  {key:'done',label:'Done',color:'#22c55e',approval:false}
];
const SYSTEM_STAGE_INFO={proposed:{label:'Proposed',color:'#f59e0b'},rejected:{label:'Rejected',color:'#ef4444'},done:{label:'Done',color:'#22c55e'}};
function projectStages(project){
  const st=project?.statuses;
  return (Array.isArray(st)&&st.length?st:DEFAULT_STAGES).filter(s=>s&&s.key);
}
function stagesForProjectId(id){return projectStages(S.projects.find(p=>p.id===id))}
function stagesForSlug(slug){return projectStages(S.projects.find(p=>p.slug===slug))}
function isApprovalStage(s){return s.approval!==undefined?!!s.approval:(s.key==='proposed'||s.key==='review')}
function stageInfo(stages,key){
  const s=stages.find(x=>x.key===key);
  if(s)return{label:s.label||key,color:s.color||'#9ca3af'};
  return SYSTEM_STAGE_INFO[key]||{label:(key||'').replace(/_/g,' '),color:'#9ca3af'};
}
// Where Approve / Request changes / Reject move a task from an approval stage
function approvalTargets(stages,key){
  const i=stages.findIndex(s=>s.key===key);
  const next=stages.slice(i+1).find(s=>s.key!=='proposed');
  if(key==='proposed')return{approve:next?.key||'todo',back:'rejected',backLabel:'Reject'};
  const work=stages.find(s=>s.key==='in_progress');
  const prev=i>0?stages[i-1]:null;
  return{approve:next?.key||'done',back:work?.key||prev?.key||'todo',backLabel:'Request changes'};
}

// // ── Reject a proposed idea ──
// The optional reason is posted as a comment, so the agent that proposed it can read why.
function rejectTask(id){
  openModal(`<h3>✕ Reject idea</h3>
    <p id="rj-title" class="rj-title"></p>
    <div class="form-group"><label>Reason <span class="rj-hint">— optional, the agent sees it as a comment</span></label><textarea id="rj-reason" rows="3" placeholder="e.g. Overlaps with an idea we already made"></textarea></div>
    <div class="rj-actions"><button class="btn btn-s" onclick="closeModal()">Cancel</button><button class="btn btn-d" id="rj-go" onclick="confirmReject('${esc(id)}')">✕ Reject</button></div>`);
  const ta=document.getElementById('rj-reason');
  ta.focus();
  ta.onkeydown=e=>{if(e.key==='Enter'&&(e.metaKey||e.ctrlKey)){e.preventDefault();confirmReject(id)}};
  api('GET','/api/tasks/'+id).then(d=>{const t=d?.task||d;const el=document.getElementById('rj-title');if(el&&t?.title)el.textContent=t.title});
}
async function confirmReject(id){
  const btn=document.getElementById('rj-go');
  if(btn){if(btn.disabled)return;btn.disabled=true;btn.textContent='Rejecting…'}
  const reason=(document.getElementById('rj-reason')?.value||'').trim();
  const body={status:'rejected'};
  if(reason)body.comment='✕ Rejected: '+reason;
  const r=await api('PATCH','/api/tasks/'+id,body);
  if(!r){if(btn){btn.disabled=false;btn.textContent='✕ Reject'}return}
  closeModal();
  if(S.taskPanelOpen)closeTaskPanel();
  toast('Idea rejected','ok');
  setTimeout(()=>render(),300);
}
async function restoreTask(id){
  const r=await api('PATCH','/api/tasks/'+id,{status:'proposed'});
  if(!r)return;
  if(S.taskPanelOpen)closeTaskPanel();
  toast('Restored to Proposed','ok');
  setTimeout(()=>render(),300);
}


// // ── Auth helpers ──
function isAuthenticated(){
  return !!localStorage.getItem('ab_key');
}


// // ── API ──
async function api(m,p,b){
  const k=localStorage.getItem('ab_key');
  // GET requests work without auth (public read mode)
  // POST/PATCH/DELETE require auth — prompt setup if no key
  const isWrite=(m==='POST'||m==='PATCH'||m==='DELETE');
  if(isWrite&&!k){
    toast('Authentication required to modify data','err');
    showSetup();
    return null;
  }
  const o={method:m,headers:{'Content-Type':'application/json'}};
  if(k)o.headers['Authorization']='Bearer '+k;
  if(b)o.body=JSON.stringify(b);
  try{
    const r=await fetch(p,o);
    if(r.status===401){
      if(k){
        localStorage.removeItem('ab_key');
        toast('API key invalid — cleared','err');
        updateAuthBadge();
      }
      if(isWrite)showSetup();
      return null;
    }
    if(r.status===503){
      const d=await r.json();
      if(d.code==='MAINTENANCE'){
        toast('System is in maintenance mode — read-only','warn');
        showMaintenanceBanner();
      }
      return null;
    }
    const d=await r.json();
    if(!r.ok){toast(d.error||'Request failed','err');return null}
    return d;
  }catch(e){toast('Network error','err');return null}
}


// // ── Toast ──
function toast(msg,type='info'){
  const c=document.getElementById('toast-c');
  const t=document.createElement('div');
  t.className='toast toast-'+type;t.textContent=msg;
  c.appendChild(t);
  setTimeout(()=>t.remove(),3500);
}


// // ── Markdown ──
function md(t){
  if(!t)return'';
  if(!t.includes('|'))return mdText(t);
  // Split out tables before paragraph and line-break replacements.
  const lines=t.replace(/\r\n?/g,'\n').split('\n');
  let out='',start=0,fence=null;
  function prose(end){
    return mdText(lines.slice(start,end).join('\n').replace(/^\n+|\n+$/g,''));
  }
  for(let i=0;i<lines.length;i++){
    if(fence){
      if(fence.test(lines[i]))fence=null;
      continue;
    }
    const m=lines[i].match(MDV_FENCE_RE);
    if(m){
      fence=mdvFenceEnd(m[1]);
      continue;
    }
    if(!mdvIsTableStart(lines,i))continue;
    const table=mdvTable(lines,i,false);
    out+=prose(i)+table.html;
    start=table.next;
    i=start-1;
  }
  return start?out+prose(lines.length):mdText(t);
}
function mdText(t){
  if(!t)return'';
  let h=t.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  h=h.replace(/```(\w*)\n([\s\S]*?)```/g,'<pre><code>$2</code></pre>');
  h=h.replace(/`([^`]+)`/g,'<code>$1</code>');
  h=h.replace(/^### (.+)$/gm,'<h3>$1</h3>');
  h=h.replace(/^## (.+)$/gm,'<h2>$1</h2>');
  h=h.replace(/^# (.+)$/gm,'<h1>$1</h1>');
  h=h.replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>');
  h=h.replace(/\*(.+?)\*/g,'<em>$1</em>');
  h=h.replace(/\[([^\]]+)\]\(([^)]+)\)/g,'<a href="$2">$1</a>');
  h=h.replace(/^> (.+)$/gm,'<blockquote>$1</blockquote>');
  h=h.replace(/^---$/gm,'<hr>');
  h=h.replace(/^- (.+)$/gm,'<li>$1</li>');
  h=h.replace(/^(\d+)\. (.+)$/gm,'<li>$2</li>');
  h=h.replace(/<\/li>\n+(?=<li>)/g,'</li>');
  h=h.replace(/^(<li>.*<\/li>)$/gm,'<ul>$1</ul>');
  h=h.replace(/(<\/(?:h[1-3]|ul|pre|blockquote)>|<hr>)\n+/g,'$1');
  h=h.replace(/\n\n/g,'</p><p>');
  h=h.replace(/\n/g,'<br>');
  if(!h.startsWith('<'))h='<p>'+h+'</p>';
  return h;
}


// // ── Modal ──
function openModal(html){
  document.getElementById('modal').innerHTML=html;
  document.getElementById('modal-bg').classList.add('open');
}
function closeModal(){document.getElementById('modal-bg').classList.remove('open')}


// // ── Helpers ──
function esc(s){if(!s)return'';return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')}
// Server timestamps are UTC from SQLite datetime('now') ("2026-11-30 13:38:05", no zone).
// new Date() would read that as *local* time (7h off in WIB), so mark zone-less values as UTC.
function parseTs(t){
  if(!t)return null;
  if(t instanceof Date)return t;
  const s=String(t).trim();
  const d=/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(s)?new Date(s.replace(' ','T')+'Z'):new Date(s);
  return isNaN(d)?null:d;
}
function fmtTime(t){
  const d=parseTs(t);if(!d)return t?String(t):'';
  const diff=Math.floor((Date.now()-d)/1000);
  if(diff<60)return'just now';
  if(diff<3600)return Math.floor(diff/60)+'m ago';
  if(diff<86400)return Math.floor(diff/3600)+'h ago';
  if(diff<7*86400)return Math.floor(diff/86400)+'d ago';
  const p=n=>String(n).padStart(2,'0');
  return`${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())}`;
}
const timeAgo=fmtTime;
function writeBtn(html){return isAuthenticated()?html:''}


