// // ── Task Panel ──
const TP_TYPES={milestone:'🏁',feature:'✨',bugfix:'🐛',chore:'🔧',task:'📋',refactor:'🔧',design:'🎨',content:'✍️',copywriting:'📝',review:'👀',campaign:'📣',outreach:'🤝',analytics:'📊',planning:'📋',operations:'⚙️',research:'🔍',meeting:'🤝'};
const TP_PRIORITIES={critical:'#ef4444',high:'#f97316',medium:'#eab308',low:'#22c55e',none:'#6b7280'};
function tpChip(label,color){return`<span class="tp-chip" style="--c:${color}"><i></i>${esc(label)}</span>`}
function tpProp(label,value,cls=''){return`<div class="tp-prop ${cls}"><div class="tp-prop-lbl">${label}</div><div class="tp-prop-val">${value}</div></div>`}
function tpAvatar(name){return name?`<span class="tp-avatar">${esc(name[0].toUpperCase())}</span>${esc(name)}`:'<span class="tp-muted">Unassigned</span>'}
function tpWideBtn(){return`<button class="btn-icon tp-wide-btn" title="Toggle width" onclick="toggleTaskPanelWide()">⤢</button>`}
function toggleTaskPanelWide(){
  const p=document.getElementById('task-panel');
  p.classList.toggle('wide');
  try{localStorage.setItem('tp-wide',p.classList.contains('wide')?'1':'')}catch(e){}
}
function tpApplyWide(p){
  let w='';try{w=localStorage.getItem('tp-wide')||''}catch(e){}
  p.classList.toggle('wide',!!w);
}
function tpCommentsSection(taskId,authed){
  tpDraftOpen(taskId);
  const composer=authed
    ?`<div class="tp-composer" ondragover="tpDragOver(event)" ondragleave="this.classList.remove('drag')" ondrop="tpDrop(event)">
        <textarea id="tp-comment" rows="2" placeholder="Write a comment… (⌘/Ctrl + Enter to send)" oninput="tpDraftSet('${taskId}',this.value)" onpaste="tpOnPaste(event)" onkeydown="if((event.metaKey||event.ctrlKey)&&event.key==='Enter'){event.preventDefault();addComment('${taskId}')}"></textarea>
        <div id="tp-attach-preview" class="tp-attach-preview"></div>
        <div class="tp-compose-bar">
          <button type="button" class="btn btn-s btn-sm" onclick="document.getElementById('tp-file').click()" title="Attach images">🖼 Image</button>
          <input type="file" id="tp-file" accept="image/png,image/jpeg,image/gif,image/webp" multiple hidden onchange="tpAddFiles(this.files);this.value=''">
          <span class="tp-muted tp-hint">or paste / drop screenshots</span>
          <span style="flex:1"></span>
          <button type="button" id="tp-send" class="btn btn-p btn-sm" onclick="addComment('${taskId}')">Send</button>
        </div>
      </div>`
    :`<div class="tp-muted tp-locked">🔒 Authenticate to add comments</div>`;
  return`<section class="tp-section"><h4>Comments <span id="tp-comment-count" class="tp-count"></span></h4>${composer}<div id="tp-comments"></div></section>`;
}
function tpOpen(p,h,task){
  tpMentionClose();
  p.innerHTML=h;
  tpApplyWide(p);
  document.getElementById('panel-bg').classList.add('open');
  p.classList.add('open');
  p.querySelector('.panel-body').scrollTop=0;
  tpDraftRestore(task.id);
  p.querySelectorAll('#tp-comment,#tp-desc').forEach(tpMentionAttach);
  loadComments(task.id);
}
function openTaskPanel(task){
  S.taskPanelOpen=true;
  const p=document.getElementById('task-panel');
  const authed=isAuthenticated();
  const type=task.type||'task';
  const status=task.status||'todo';
  const prio=task.priority||'none';
  const stages=stagesForProjectId(task.project_id);
  const st=stageInfo(stages,status);
  let h=`<div class="panel-hdr">
    <div class="tp-hdr-top">
      <span class="tp-crumb">${TP_TYPES[type]||TP_TYPES.task} ${esc(type)} <span class="tp-dot">·</span> <span class="tp-id">#${esc(task.id.slice(0,8))}</span></span>
      <span style="flex:1"></span>
      ${authed?`<button class="btn btn-s btn-sm" onclick="editTask('${task.id}')">✏️ Edit</button>`:''}
      ${tpWideBtn()}
      <button class="btn-icon" title="Close" onclick="closeTaskPanel()">✕</button>
    </div>
    <h2 id="tp-title-text" class="tp-title">${esc(task.title)}</h2>
    <div class="tp-chips">${tpChip(st.label,st.color)}${tpChip(prio+' priority',TP_PRIORITIES[prio]||'#6b7280')}</div>
  </div>`;
  h+=`<div class="panel-body">`;
  const curStage=stages.find(x=>x.key===status);
  // A proposed idea can always be approved or rejected, even when the stage isn't flagged "Approval".
  if(authed&&(status==='proposed'||(curStage&&isApprovalStage(curStage)))){
    const tg=approvalTargets(stages,status);
    const nextLbl=stageInfo(stages,tg.approve).label;
    const backLbl=stageInfo(stages,tg.back).label;
    const msg=status==='proposed'?'⏳ Waiting for your approval':`👀 ${esc(st.label)} — needs approval`;
    const backBtn=tg.back==='rejected'
      ?`<button class="btn btn-d btn-sm" title="Reject this idea" onclick="rejectTask('${task.id}')">✕ ${tg.backLabel}</button>`
      :`<button class="btn btn-warn btn-sm" title="Move to ${esc(backLbl)}" onclick="hitlAction('${task.id}','${tg.back}')">↩ ${tg.backLabel}</button>`;
    h+=`<div class="tp-hitl" style="--c:${st.color}"><span>${msg}</span><div><button class="btn btn-ok btn-sm" title="Move to ${esc(nextLbl)}" onclick="hitlAction('${task.id}','${tg.approve}')">✓ Approve → ${esc(nextLbl)}</button>${backBtn}</div></div>`;
  }else if(authed&&status==='rejected'){
    h+=`<div class="tp-hitl" style="--c:${st.color}"><span>✕ Rejected — no one will work on this</span><div><button class="btn btn-s btn-sm" title="Move back to Proposed" onclick="restoreTask('${task.id}')">↺ Restore to Proposed</button></div></div>`;
  }
  const tags=(task.tags||[]).length?(task.tags||[]).map(t=>`<span class="tp-tag">${esc(t)}</span>`).join(''):'<span class="tp-muted">—</span>';
  h+=`<div class="tp-props">
    ${tpProp('Assignee',tpAvatar(task.assignee))}
    ${tpProp('Due date',task.due_date&&task.due_date!=='None'?esc(task.due_date):'<span class="tp-muted">—</span>')}
    ${tpProp('Created',`${esc(fmtTime(task.created_at))}${task.created_by?` <span class="tp-muted">by ${esc(task.created_by)}</span>`:''}`)}
    ${tpProp('Updated',esc(fmtTime(task.updated_at))||'<span class="tp-muted">—</span>')}
    ${tpProp('Tags',tags,'full')}
  </div>`;
  if(task.parent_id){
    h+=`<a href="#" class="tp-parent" onclick="event.preventDefault();loadAndOpenTask('${task.parent_id}')">⬆ Parent task <span class="tp-id">#${esc(task.parent_id.slice(0,8))}</span></a>`;
  }
  h+=`<section class="tp-section"><h4>Description</h4><div class="tp-desc md-body">${task.description?md(task.description):'<p class="tp-muted">No description</p>'}</div></section>`;
  h+=`<section id="tp-children" class="tp-section"></section>`;
  h+=tpCommentsSection(task.id,authed);
  h+=`</div>`;
  tpOpen(p,h,task);
  tpLinkMedia(p.querySelector('.tp-desc'),task.id);
  tpLinkMentions(p.querySelector('.tp-desc'));
  loadChildren(task.id, task.project_id);
}
async function loadChildren(taskId, projectId){
  const el=document.getElementById('tp-children');
  if(!el)return;
  const data=await api('GET','/api/tasks/'+taskId+'/children');
  const kids=data?.children||[];
  if(!kids.length){el.remove();return}
  const doneKids=kids.filter(c=>c.status==='done').length;
  const pct=Math.round(doneKids/kids.length*100);
  const kidStages=stagesForProjectId(projectId);
  el.innerHTML=`<h4>Subtasks <span class="tp-count">${doneKids}/${kids.length}</span></h4>
    <div class="tp-progress"><div style="width:${pct}%"></div></div>
    <div class="tp-children-list">${kids.map(c=>`<div class="tp-child-row ${c.status==='done'?'done':''}" onclick="loadAndOpenTask('${c.id}')"><i style="background:${stageInfo(kidStages,c.status).color}"></i><span>${esc(c.title)}</span><em>${esc(stageInfo(kidStages,c.status).label)}</em></div>`).join('')}</div>`;
}
function editTask(id){
  // Reload task data then show editable panel
  api('GET','/api/tasks/'+id).then(data=>{
    if(data)openTaskPanelEdit(data.task||data);
  });
}
function openTaskPanelEdit(task){
  S.taskPanelOpen=true;
  const p=document.getElementById('task-panel');
  const statuses=stagesForProjectId(task.project_id).map(x=>({key:x.key,label:x.label||x.key}));
  if(!statuses.some(x=>x.key==='rejected'))statuses.push({key:'rejected',label:'Rejected'});
  if(task.status&&!statuses.some(x=>x.key===task.status))statuses.unshift({key:task.status,label:stageInfo([],task.status).label});
  const presetTypes={milestone:'🏁 Milestone',feature:'✨ Feature',task:'📋 Task',bugfix:'🐛 Bugfix',chore:'🔧 Chore',refactor:'🔧 Refactor',design:'🎨 Design',content:'✍️ Content',copywriting:'📝 Copywriting',review:'👀 Review',campaign:'📣 Campaign',outreach:'🤝 Outreach',analytics:'📊 Analytics',planning:'📋 Planning',operations:'⚙️ Operations',research:'🔍 Research',meeting:'🤝 Meeting'};
  const curType=task.type||'task';
  const isPreset=curType in presetTypes;
  let typeOpts=Object.entries(presetTypes).map(([k,v])=>`<option value="${k}" ${curType===k?'selected':''}>${v}</option>`).join('');
  typeOpts+=`<option value="__custom" ${!isPreset?'selected':''}>✏️ Custom...</option>`;
  let h=`<div class="panel-hdr">
    <div class="tp-hdr-top">
      <span class="tp-crumb">✏️ Editing <span class="tp-dot">·</span> <span class="tp-id">#${esc(task.id.slice(0,8))}</span> <span class="tp-muted" id="tp-saved"></span></span>
      <span style="flex:1"></span>
      <button class="btn btn-s btn-sm" onclick="loadAndOpenTask('${task.id}')">Done</button>
      ${tpWideBtn()}
      <button class="btn-icon" title="Close" onclick="closeTaskPanel()">✕</button>
    </div>
    <input id="tp-title" class="tp-title-input" value="${esc(task.title)}">
  </div>`;
  h+=`<div class="panel-body">`;
  h+=`<div class="tp-props tp-props-edit">
    ${tpProp('Status',`<select id="tp-status">${statuses.map(x=>`<option value="${esc(x.key)}" ${task.status===x.key?'selected':''}>${esc(x.label)}</option>`).join('')}</select>`)}
    ${tpProp('Priority',`<select id="tp-priority">${Object.keys(TP_PRIORITIES).map(k=>`<option value="${k}" ${task.priority===k?'selected':''}>${k}</option>`).join('')}</select>`)}
    ${tpProp('Type',`<select id="tp-type" onchange="document.getElementById('tp-custom-type').style.display=this.value==='__custom'?'block':'none'">${typeOpts}</select><input id="tp-custom-type" placeholder="custom-type" value="${isPreset?'':esc(curType)}" style="display:${!isPreset?'block':'none'};margin-top:6px">`)}
    ${tpProp('Assignee',`<input id="tp-assignee" value="${esc(task.assignee||'')}" placeholder="agent id">`)}
    ${tpProp('Due date',`<input id="tp-due" type="date" value="${task.due_date&&task.due_date!=='None'?task.due_date:''}">`)}
    ${tpProp('Tags',`<input id="tp-tags" value="${esc((task.tags||[]).join(', '))}" placeholder="comma, separated">`)}
  </div>`;
  h+=`<section class="tp-section"><h4>Description <span class="tp-muted tp-hint">Markdown supported</span></h4><textarea id="tp-desc" class="tp-desc-input" rows="16">${esc(task.description||'')}</textarea></section>`;
  h+=tpCommentsSection(task.id,true);
  h+=`</div>`;
  tpOpen(p,h,task);
  p.querySelectorAll('#tp-title,#tp-status,#tp-type,#tp-custom-type,#tp-priority,#tp-assignee,#tp-due,#tp-tags').forEach(el=>{
    el.addEventListener('change',()=>saveTask(task.id));
  });
  document.getElementById('tp-desc').addEventListener('blur',()=>saveTask(task.id));
}
function closeTaskPanel(){
  S.taskPanelOpen=false;
  tpMentionClose();
  document.getElementById('task-panel').classList.remove('open');
  document.getElementById('panel-bg').classList.remove('open');
}
async function saveTask(id){
  const body={
    title:document.getElementById('tp-title').value,
    status:document.getElementById('tp-status').value,
    type:document.getElementById('tp-type').value==='__custom'?document.getElementById('tp-custom-type').value.trim():document.getElementById('tp-type').value,
    priority:document.getElementById('tp-priority').value,
    assignee:document.getElementById('tp-assignee').value,
    due_date:document.getElementById('tp-due').value||null,
    tags:document.getElementById('tp-tags').value.split(',').map(t=>t.trim()).filter(Boolean),
    description:document.getElementById('tp-desc').value
  };
  const r=await api('PATCH','/api/tasks/'+id,body);
  const sv=document.getElementById('tp-saved');
  if(sv&&r){sv.textContent='· saved';setTimeout(()=>{if(sv)sv.textContent=''},1500)}
  setTimeout(()=>render(),300);
}
async function hitlAction(id,status){
  await api('PATCH','/api/tasks/'+id,{status});
  closeTaskPanel();
  toast('Task updated','ok');
  setTimeout(()=>render(),300);
}
async function addComment(taskId){
  const input=document.getElementById('tp-comment');
  const btn=document.getElementById('tp-send');
  const content=input.value.trim();
  if(!content&&!_tpPending.length)return;
  if(btn){btn.disabled=true;btn.textContent=_tpPending.length?'Uploading…':'Sending…'}
  try{
    const ids=[];
    for(const it of _tpPending){
      const att=await tpUploadImage(taskId,it.file);
      if(!att){ids.forEach(id=>api('DELETE','/api/attachments/'+id));return}
      ids.push(att.id);
    }
    const body={content};
    if(ids.length)body.attachment_ids=ids;
    const r=await api('POST','/api/tasks/'+taskId+'/comments',body);
    if(!r){ids.forEach(id=>api('DELETE','/api/attachments/'+id));return}
    input.value='';input.style.height='';
    if(tpDraft().id===taskId){tpDraftSet(taskId,'');tpClearPending()}
    loadComments(taskId);
  }finally{
    if(btn){btn.disabled=false;btn.textContent='Send'}
  }
}

// // ── Comment draft: typed text and attached images survive closing the panel (and a page
// //    reload, for the text). The draft belongs to one task; opening another task drops it. ──
const TP_DRAFT_KEY='tp-comment-draft';
let _tpDraft=null;
function tpDraft(){
  if(_tpDraft)return _tpDraft;
  let d=null;
  try{d=JSON.parse(sessionStorage.getItem(TP_DRAFT_KEY)||'null')}catch(e){}
  return _tpDraft=d&&typeof d.id==='string'&&typeof d.text==='string'?d:{id:'',text:''};
}
function tpDraftSet(taskId,text){
  _tpDraft={id:taskId,text};
  try{
    if(text)sessionStorage.setItem(TP_DRAFT_KEY,JSON.stringify(_tpDraft));
    else sessionStorage.removeItem(TP_DRAFT_KEY);
  }catch(e){}
}
function tpDraftOpen(taskId){
  if(tpDraft().id===taskId)return;
  tpClearPending();
  tpDraftSet(taskId,'');
}
function tpDraftRestore(taskId){
  tpRenderPending();
  const input=document.getElementById('tp-comment');
  const d=tpDraft();
  if(!input||d.id!==taskId||!d.text)return;
  input.value=d.text;
  input.style.height=Math.min(input.scrollHeight+2,260)+'px';
}

// // ── Comment images: attach (button / paste / drop), upload, view ──
const TP_IMG_TYPES=['image/png','image/jpeg','image/gif','image/webp'];
const TP_IMG_MAX=7*1024*1024;
let _tpPending=[];
function tpClearPending(){
  _tpPending.forEach(it=>URL.revokeObjectURL(it.url));
  _tpPending=[];
  tpRenderPending();
}
function tpAddFiles(files){
  for(const f of files||[]){
    if(!TP_IMG_TYPES.includes(f.type)){toast(`${f.name||'File'}: only PNG, JPEG, GIF or WebP`,'err');continue}
    if(f.size>TP_IMG_MAX){toast(`${f.name||'Image'} is larger than 7 MB`,'err');continue}
    if(_tpPending.length>=10){toast('Max 10 images per comment','err');break}
    _tpPending.push({file:f,url:URL.createObjectURL(f)});
  }
  tpRenderPending();
}
function tpRenderPending(){
  const el=document.getElementById('tp-attach-preview');
  if(!el)return;
  el.innerHTML=_tpPending.map((it,i)=>`<div class="tp-attach-thumb" title="${esc(it.file.name||'image')}"><img src="${it.url}" alt=""><button type="button" onclick="tpRemovePending(${i})" title="Remove">✕</button></div>`).join('');
  el.classList.toggle('has',_tpPending.length>0);
}
function tpRemovePending(i){
  const [it]=_tpPending.splice(i,1);
  if(it)URL.revokeObjectURL(it.url);
  tpRenderPending();
}
function tpOnPaste(e){
  const files=[...(e.clipboardData?.items||[])].filter(it=>it.kind==='file'&&it.type.startsWith('image/')).map(it=>it.getAsFile()).filter(Boolean);
  if(!files.length)return;
  e.preventDefault();
  const stamp=new Date().toISOString().slice(0,19).replace(/[:T]/g,'-');
  tpAddFiles(files.map((f,i)=>f.name&&f.name!=='image.png'?f:new File([f],`screenshot-${stamp}${i?'-'+i:''}.${(f.type.split('/')[1]||'png').replace('jpeg','jpg')}`,{type:f.type})));
}
function tpDragOver(e){
  if(![...(e.dataTransfer?.types||[])].includes('Files'))return;
  e.preventDefault();e.currentTarget.classList.add('drag');
}
function tpDrop(e){
  e.currentTarget.classList.remove('drag');
  if(!e.dataTransfer?.files?.length)return;
  e.preventDefault();
  tpAddFiles(e.dataTransfer.files);
}
async function tpUploadImage(taskId,file){
  const k=localStorage.getItem('ab_key');
  try{
    const r=await fetch('/api/tasks/'+encodeURIComponent(taskId)+'/attachments?filename='+encodeURIComponent(file.name||'image'),{
      method:'POST',body:file,headers:{'Content-Type':file.type||'application/octet-stream',...(k?{'Authorization':'Bearer '+k}:{})}
    });
    const d=await r.json().catch(()=>({}));
    if(!r.ok){toast(`${file.name}: ${d.error||'upload failed'}`,'err');return null}
    return d.attachment;
  }catch(e){toast(`${file.name}: upload failed`,'err');return null}
}
function tpCommentImages(list){
  if(!list||!list.length)return'';
  return`<div class="comment-imgs ${list.length===1?'single':''}">${list.map(a=>`<a class="comment-img" href="${a.url}" target="_blank" rel="noopener" onclick="tpLightbox(event,this)" title="${esc(a.filename)}"><img src="${a.url}" alt="${esc(a.filename)}" loading="lazy" onerror="tpImgFallback(this)"></a>`).join('')}</div>`;
}
async function tpImgFallback(img){
  // Hidden project / public_read off: <img> can't send the API key, so fetch it with auth.
  if(img.dataset.retried)return;
  img.dataset.retried='1';
  const k=localStorage.getItem('ab_key');
  if(!k){img.closest('.comment-img')?.classList.add('broken');return}
  try{
    const r=await fetch(img.getAttribute('src'),{headers:{'Authorization':'Bearer '+k}});
    if(!r.ok)throw 0;
    const u=URL.createObjectURL(await r.blob());
    img.src=u;img.closest('a').dataset.blob=u;
  }catch(e){img.closest('.comment-img')?.classList.add('broken')}
}
function tpLightbox(e,a){
  if(e.metaKey||e.ctrlKey||e.shiftKey||e.button===1)return; // let new-tab clicks through
  e.preventDefault();
  tpLightboxOpen(a.dataset.blob||a.querySelector('img')?.currentSrc||a.href,a.title||'',a.href);
}
function tpLightboxOpen(src,title,href){
  const box=document.createElement('div');
  box.className='tp-lightbox';
  box.innerHTML=`<img src="${esc(src)}" alt=""><div class="tp-lightbox-bar"><span>${esc(title)}</span><a href="${esc(href)}" target="_blank" rel="noopener">Open original ↗</a><button type="button">✕</button></div>`;
  // public_read off / hidden project: <img> can't send the API key, so retry as a blob.
  const img=box.querySelector('img');
  img.addEventListener('error',async()=>{const u=await tpAuthBlob(href);if(u)img.src=u;else{box.remove();toast('Could not load '+(title.split('/').pop()||'image'),'err')}},{once:true});
  const close=()=>{box.remove();document.removeEventListener('keydown',onKey,true)};
  const onKey=ev=>{if(ev.key==='Escape'){ev.stopPropagation();close()}};
  box.addEventListener('click',ev=>{if(ev.target===box||ev.target.tagName==='BUTTON'||ev.target.tagName==='IMG')close()});
  document.addEventListener('keydown',onKey,true);
  document.body.appendChild(box);
}
async function loadComments(taskId){
  const data=await api('GET','/api/tasks/'+taskId+'/comments');
  const el=document.getElementById('tp-comments');
  if(!el)return;
  const list=data?.comments||[];
  const cnt=document.getElementById('tp-comment-count');
  if(cnt)cnt.textContent=list.length||'';
  if(!list.length){el.innerHTML='<div class="tp-muted tp-empty">No comments yet</div>';return}
  // Newest first, right under the composer.
  el.innerHTML=list.slice().reverse().map(c=>`<div class="comment"><span class="tp-avatar">${esc((c.author||'?')[0].toUpperCase())}</span><div class="comment-main"><div><span class="comment-author">${esc(c.author)}</span><span class="comment-time">${fmtTime(c.created_at)}</span></div>${c.content?`<div class="comment-text">${md(c.content)}</div>`:''}${tpCommentImages(c.attachments)}</div></div>`).join('');
  tpLinkMedia(el,taskId);
  tpLinkMentions(el);
}

// // ── @mentions: colour agent names in the description / comments, and suggest agents
// //    while typing "@" in a textarea. Purely visual — a mention sends no notification. ──
const TP_MENTION_COLORS=['#f97316','#22c55e','#a855f7','#06b6d4','#ec4899','#eab308','#14b8a6','#ef4444'];
const TP_AGENT_DEFAULT_COLOR='#3b82f6';
let _tpAgents=null,_tpAgentsAt=0;
function tpAgents(){
  // The agent list needs a key. Cached for a minute so typing doesn't refetch it.
  const k=localStorage.getItem('ab_key');
  if(!k)return Promise.resolve([]);
  if(_tpAgents&&Date.now()-_tpAgentsAt<60000)return _tpAgents;
  _tpAgentsAt=Date.now();
  return _tpAgents=fetch('/api/agents',{headers:{'Authorization':'Bearer '+k}})
    .then(r=>r.ok?r.json():null)
    .then(d=>{
      const list=((d&&d.agents)||[]).filter(a=>a&&a.id);
      // Agents left on the default colour get one from the palette, in the order they were
      // registered, so a new agent never changes the colour of an existing one.
      list.slice().sort((a,b)=>String(a.created_at||'').localeCompare(String(b.created_at||''))||a.id.localeCompare(b.id))
        .filter(a=>!a.color||a.color.toLowerCase()===TP_AGENT_DEFAULT_COLOR)
        .forEach((a,i)=>{a._c=TP_MENTION_COLORS[i%TP_MENTION_COLORS.length]});
      list.forEach(a=>{a._c=a._c||a.color});
      return list;
    }).catch(()=>[]);
}
function tpReEsc(s){return s.replace(/[.*+?^${}()|[\]\\\/]/g,'\\$&')}
async function tpLinkMentions(root){
  if(!root)return;
  const agents=await tpAgents();
  if(!agents.length||!root.isConnected)return;
  // "@id" or "@name", whichever the writer used; longest first so "@claude-code" wins over "@claude".
  const by={};
  agents.forEach(a=>{by[a.id.toLowerCase()]=a});
  agents.forEach(a=>{const n=(a.name||'').toLowerCase();if(n&&!by[n])by[n]=a});
  const alts=Object.keys(by).sort((a,b)=>b.length-a.length).map(tpReEsc).join('|');
  // Not inside an e-mail address or a URL (tiktok.com/@name), and only as a whole name.
  const re=new RegExp('(?<![\\w@\\/.-])@(?:'+alts+')(?![\\w-]|\\.\\w)','gi');
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT,{acceptNode(n){
    if(n.parentElement.closest('a,pre,code,.media-ref,.media-player,.mention'))return NodeFilter.FILTER_REJECT;
    re.lastIndex=0;
    return re.test(n.nodeValue)?NodeFilter.FILTER_ACCEPT:NodeFilter.FILTER_REJECT;
  }});
  const nodes=[];while(walker.nextNode())nodes.push(walker.currentNode);
  nodes.forEach(node=>{
    const text=node.nodeValue,frag=document.createDocumentFragment();
    let last=0;re.lastIndex=0;let m;
    while((m=re.exec(text))){
      if(m.index>last)frag.appendChild(document.createTextNode(text.slice(last,m.index)));
      const a=by[m[0].slice(1).toLowerCase()],el=document.createElement('span');
      el.className='mention';el.textContent=m[0];
      el.style.setProperty('--c',a._c);
      el.title=(a.name||a.id)+(a.role?' — '+a.role:'');
      frag.appendChild(el);
      last=m.index+m[0].length;
    }
    if(last<text.length)frag.appendChild(document.createTextNode(text.slice(last)));
    node.parentNode.replaceChild(frag,node);
  });
}

// Suggestion box: one at a time, anchored under the "@" being typed.
let _tpMention=null;
function tpMentionAttach(input){
  if(!input||input.dataset.mention)return;
  input.dataset.mention='1';
  input.addEventListener('input',()=>tpMentionUpdate(input));
  input.addEventListener('click',()=>tpMentionUpdate(input));
  input.addEventListener('keyup',e=>{if(/^(Arrow(Left|Right)|Home|End)$/.test(e.key))tpMentionUpdate(input)});
  input.addEventListener('keydown',tpMentionKey);
  input.addEventListener('blur',()=>setTimeout(()=>{if(_tpMention&&_tpMention.input===input)tpMentionClose()},120));
}
function tpMentionClose(){
  if(!_tpMention)return;
  _tpMention.box.remove();
  _tpMention=null;
}
async function tpMentionUpdate(input){
  const pos=input.selectionStart;
  const m=pos===input.selectionEnd?/(?<![\w@\/.-])@([\w.-]*)$/.exec(input.value.slice(0,pos)):null;
  if(!m)return tpMentionClose();
  const q=m[1].toLowerCase(),start=pos-m[0].length;
  const agents=await tpAgents();
  // The caret may have moved while the list loaded.
  if(document.activeElement!==input||input.selectionStart!==pos)return;
  const rank=a=>{
    const id=a.id.toLowerCase(),n=(a.name||'').toLowerCase();
    return id.startsWith(q)?0:n.startsWith(q)?1:id.includes(q)||n.includes(q)?2:9;
  };
  const items=agents.filter(a=>a.is_active!==0&&rank(a)<9).sort((a,b)=>rank(a)-rank(b));
  if(!items.length)return tpMentionClose();
  // Same text as before (a click, an arrow key): keep the highlighted row. New text: best match first.
  const prev=_tpMention&&_tpMention.input===input&&_tpMention.q===q?_tpMention.items[_tpMention.sel]:null;
  const box=(_tpMention&&_tpMention.box)||Object.assign(document.createElement('div'),{className:'tp-mention-box'});
  _tpMention={input,start,q,items,sel:Math.max(0,items.indexOf(prev)),box};
  box.innerHTML=items.map((a,i)=>`<div class="tp-mention-item" data-i="${i}"><span class="tp-avatar">${esc(a.id[0].toUpperCase())}</span><b>@${esc(a.id)}</b><em>${esc([a.name!==a.id?a.name:'',a.role].filter(Boolean).join(' · '))}</em></div>`).join('');
  box.querySelectorAll('.tp-mention-item').forEach((el,i)=>{
    el.style.setProperty('--c',items[i]._c);
    // mousedown, not click: keeps the focus (and the caret) in the textarea.
    el.addEventListener('mousedown',ev=>{ev.preventDefault();tpMentionPick(i)});
    el.addEventListener('mousemove',()=>{if(_tpMention&&_tpMention.sel!==i){_tpMention.sel=i;tpMentionMark()}});
  });
  if(!box.isConnected)document.body.appendChild(box);
  tpMentionMark();
  tpMentionPlace();
}
function tpMentionMark(){
  const s=_tpMention;
  s.box.querySelectorAll('.tp-mention-item').forEach((el,i)=>el.classList.toggle('sel',i===s.sel));
  s.box.children[s.sel]?.scrollIntoView({block:'nearest'});
}
function tpMentionPlace(){
  // Find where the "@" sits on screen by laying the same text out in a hidden copy of the textarea.
  const {input,start,box}=_tpMention,cs=getComputedStyle(input),mir=document.createElement('div');
  mir.style.cssText='position:fixed;top:0;left:0;visibility:hidden;pointer-events:none;white-space:pre-wrap;overflow-wrap:break-word;overflow:hidden';
  ['boxSizing','width','fontFamily','fontSize','fontWeight','fontStyle','letterSpacing','lineHeight','textTransform','wordSpacing','tabSize','textIndent',
   'paddingTop','paddingRight','paddingBottom','paddingLeft','borderTopWidth','borderRightWidth','borderBottomWidth','borderLeftWidth','borderStyle'].forEach(p=>{mir.style[p]=cs[p]});
  mir.textContent=input.value.slice(0,start);
  const mark=document.createElement('span');
  mark.textContent=input.value.slice(start)||'@';
  mir.appendChild(mark);
  document.body.appendChild(mir);
  const r=input.getBoundingClientRect(),lh=parseFloat(cs.lineHeight)||parseFloat(cs.fontSize)*1.5;
  const x=r.left+mark.offsetLeft-input.scrollLeft;
  const y=Math.min(Math.max(r.top+mark.offsetTop-input.scrollTop,r.top),r.bottom-lh);
  mir.remove();
  const bw=box.offsetWidth,bh=box.offsetHeight;
  box.style.left=Math.max(8,Math.min(x,innerWidth-bw-8))+'px';
  // Below the line when it fits, otherwise above it.
  box.style.top=(y+lh+4+bh<=innerHeight-8?y+lh+4:Math.max(8,y-bh-4))+'px';
}
function tpMentionKey(e){
  const s=_tpMention;
  if(!s||s.input!==e.currentTarget)return;
  if(e.metaKey||e.ctrlKey||e.altKey){tpMentionClose();return}
  const n=s.items.length;
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){
    e.preventDefault();
    s.sel=(s.sel+(e.key==='ArrowDown'?1:n-1))%n;
    tpMentionMark();
  }else if(e.key==='Enter'||e.key==='Tab'){
    e.preventDefault();
    tpMentionPick(s.sel);
  }else if(e.key==='Escape'){
    // Close the list only — not the task panel behind it.
    e.preventDefault();e.stopPropagation();
    tpMentionClose();
  }
}
function tpMentionPick(i){
  const s=_tpMention;
  if(!s||!s.items[i])return;
  const input=s.input,end=input.selectionStart;
  const spaced=/^\s/.test(input.value.slice(end));
  const text='@'+s.items[i].id+(spaced?'':' ');
  tpMentionClose();
  input.focus();
  input.setSelectionRange(s.start,end);
  // insertText keeps the browser's undo history; setRangeText is the fallback.
  if(!document.execCommand('insertText',false,text)){
    input.setRangeText(text,s.start,end,'end');
    input.dispatchEvent(new Event('input',{bubbles:true}));
  }
  if(spaced){const p=s.start+text.length+1;input.setSelectionRange(p,p)}
}
// The box is fixed on screen, so it would drift when the panel scrolls under it.
document.addEventListener('scroll',e=>{if(_tpMention&&e.target!==_tpMention.input&&!_tpMention.box.contains(e.target))tpMentionClose()},true);
window.addEventListener('resize',tpMentionClose);


// // ── Local files and folders in description / comments: play media, show images, read markdown, open in Finder / Explorer ──
const TP_MEDIA_RE=/(?<![\w:\/.~-])(?:~\/|\.\/|\/)?(?:[\w.\-]+\/)+[\w.\-]+\.(?:mp4|mov|m4v|webm|mkv|mp3|m4a|wav|aac|ogg|flac|png|jpe?g|gif|webp|avif|svg|md|markdown|mdx)(?![\w])/gi;
const TP_DOC_EXT_RE=/\.(md|markdown|mdx)$/i;
const TP_IMG_EXT_RE=/\.(png|jpe?g|gif|webp|avif|svg)$/i;
const TP_KIND={doc:['📄','Read document'],image:['🖼','Show image'],video:['▶','Play'],audio:['♪','Play']};
const TP_PLATFORM=navigator.platform||navigator.userAgent||'';
// Name of the file manager on this machine, for button labels.
const TP_FM=/Mac/i.test(TP_PLATFORM)?'Finder':/Win/i.test(TP_PLATFORM)?'Explorer':'Folder';
const TP_FM_IN=TP_FM==='Folder'?'folder':TP_FM;
function tpMediaUrl(taskId,path){return '/api/tasks/'+encodeURIComponent(taskId)+'/media?path='+encodeURIComponent(path)}
async function tpAuthBlob(url){
  // Fetch a file with the API key and hand back an object URL (null if that fails too).
  const k=localStorage.getItem('ab_key');
  if(!k)return null;
  try{
    const r=await fetch(url,{headers:{'Authorization':'Bearer '+k}});
    if(!r.ok)return null;
    return URL.createObjectURL(await r.blob());
  }catch(e){return null}
}
function tpLinkMedia(root,taskId){
  if(!root)return;
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT,{acceptNode(n){
    if(n.parentElement.closest('a,pre,.media-ref,.media-player'))return NodeFilter.FILTER_REJECT;
    TP_MEDIA_RE.lastIndex=0;
    return TP_MEDIA_RE.test(n.nodeValue)?NodeFilter.FILTER_ACCEPT:NodeFilter.FILTER_REJECT;
  }});
  const nodes=[];while(walker.nextNode())nodes.push(walker.currentNode);
  const authed=isAuthenticated();
  nodes.forEach(node=>{
    const text=node.nodeValue,frag=document.createDocumentFragment();
    let last=0;TP_MEDIA_RE.lastIndex=0;let m;
    while((m=TP_MEDIA_RE.exec(text))){
      if(m.index>last)frag.appendChild(document.createTextNode(text.slice(last,m.index)));
      const path=m[0],isDoc=TP_DOC_EXT_RE.test(path);
      const kind=isDoc?'doc':TP_IMG_EXT_RE.test(path)?'image':/\.(mp4|mov|m4v|webm|mkv)$/i.test(path)?'video':'audio';
      const [icon,label]=TP_KIND[kind];
      const chip=document.createElement('span');
      chip.className='media-ref'+(isDoc?' doc-ref':kind==='image'?' img-ref':'');chip.dataset.path=path;chip.dataset.task=taskId;chip.dataset.kind=kind;
      const open=isDoc?'tpDocOpen(this)':'tpMediaToggle(this)';
      chip.innerHTML=`<button type="button" class="media-play" onclick="${open}" title="${label}">${icon}</button><code class="media-path" onclick="${open}" title="${isDoc?'Read ':''}${esc(path)}">${esc(path)}</code>${authed?`<button type="button" class="media-finder" onclick="tpMediaReveal(this)" title="Show in ${TP_FM_IN}">${TP_FM}</button>`:''}`;
      frag.appendChild(chip);
      last=m.index+path.length;
    }
    if(last<text.length)frag.appendChild(document.createTextNode(text.slice(last)));
    node.parentNode.replaceChild(frag,node);
  });
  // Markdown links to a local file — [Detail](/Users/me/proj/ideas.md), [Board](/Users/me/out/board.jpg)
  // — open the reader / the image viewer too.
  root.querySelectorAll('a[href]').forEach(a=>{
    const href=a.getAttribute('href')||'';
    if(/^(https?:|mailto:|data:|blob:|#|\/api\/|\/uploads\/)/i.test(href)||a.dataset.doc||a.closest('.comment-imgs,.media-player'))return;
    const path=href.replace(/^file:\/\//i,''),isImg=TP_IMG_EXT_RE.test(path);
    if(!isImg&&!TP_DOC_EXT_RE.test(path))return;
    a.dataset.doc=path;a.classList.add('doc-link');a.title=(isImg?'Show ':'Read ')+path;
    a.addEventListener('click',ev=>{
      ev.preventDefault();
      if(isImg)tpLightboxOpen(tpMediaUrl(taskId,path),path,tpMediaUrl(taskId,path));
      else openDocViewer(taskId,path);
    });
  });
  // Folders can only be opened by a signed-in user, and only the server knows which
  // paths are folders — ask it, then turn those into chips as well.
  if(authed)tpFolders(taskId).then(list=>tpLinkFolders(root,taskId,list));
}
const tpFolderReq={};
function tpFolders(taskId){
  // One request serves the description and the comments when both render together.
  if(!tpFolderReq[taskId]){
    const k=localStorage.getItem('ab_key');
    tpFolderReq[taskId]=fetch('/api/tasks/'+encodeURIComponent(taskId)+'/media/folders',{headers:k?{'Authorization':'Bearer '+k}:{}})
      .then(r=>r.ok?r.json():null).then(d=>(d&&d.folders)||[]).catch(()=>[])
      .finally(()=>{delete tpFolderReq[taskId]});
  }
  return tpFolderReq[taskId];
}
function tpLinkFolders(root,taskId,folders){
  if(!root||!root.isConnected||!folders.length)return;
  const title='Open in '+TP_FM_IN;
  // Longest first, and only as a whole path: "/a/b" must not match inside "/a/b/c.txt".
  const alts=folders.slice().sort((a,b)=>b.length-a.length).map(f=>f.replace(/[.*+?^${}()|[\]\\\/]/g,'\\$&')).join('|');
  const re=new RegExp('(?<![\\w:\\/.~-])(?:'+alts+')(?![\\w\\/-]|\\.[\\w\\/])','g');
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT,{acceptNode(n){
    if(n.parentElement.closest('a,pre,.media-ref,.media-player'))return NodeFilter.FILTER_REJECT;
    re.lastIndex=0;
    return re.test(n.nodeValue)?NodeFilter.FILTER_ACCEPT:NodeFilter.FILTER_REJECT;
  }});
  const nodes=[];while(walker.nextNode())nodes.push(walker.currentNode);
  nodes.forEach(node=>{
    const text=node.nodeValue,frag=document.createDocumentFragment();
    let last=0;re.lastIndex=0;let m;
    while((m=re.exec(text))){
      if(m.index>last)frag.appendChild(document.createTextNode(text.slice(last,m.index)));
      const path=m[0],chip=document.createElement('span');
      chip.className='media-ref dir-ref';chip.dataset.path=path;chip.dataset.task=taskId;chip.dataset.kind='folder';
      chip.innerHTML=`<button type="button" class="media-play" onclick="tpMediaReveal(this)" title="${title}">📁</button><code class="media-path" onclick="tpMediaReveal(this)" title="${title}: ${esc(path)}">${esc(path)}</code><button type="button" class="media-finder" onclick="tpMediaReveal(this)" title="${title}">${TP_FM}</button>`;
      frag.appendChild(chip);
      last=m.index+path.length;
    }
    if(last<text.length)frag.appendChild(document.createTextNode(text.slice(last)));
    node.parentNode.replaceChild(frag,node);
  });
  // Markdown links to a folder — [Episode](/Users/me/proj/episodes/ep-12/)
  const set=new Set(folders);
  root.querySelectorAll('a[href]').forEach(a=>{
    const path=(a.getAttribute('href')||'').replace(/^file:\/\//i,'');
    if(a.dataset.doc||!set.has(path)||a.closest('.comment-imgs,.media-player'))return;
    a.dataset.doc=path;a.dataset.path=path;a.dataset.task=taskId;a.classList.add('doc-link');a.title=title+': '+path;
    a.addEventListener('click',ev=>{ev.preventDefault();tpMediaReveal(a)});
  });
}
async function tpDocOpen(el){
  const chip=el.closest('.media-ref');
  if(chip.classList.contains('busy'))return;
  chip.classList.add('busy');
  try{await openDocViewer(chip.dataset.task,chip.dataset.path)}finally{chip.classList.remove('busy')}
}
function tpMediaToggle(btn){
  const chip=btn.closest('.media-ref');
  const block=chip.closest('p,li,blockquote,h1,h2,h3,div')||chip.parentElement;
  const existing=block.nextElementSibling;
  if(existing&&existing.classList.contains('media-player')&&existing.dataset.path===chip.dataset.path){
    existing.querySelector('video,audio')?.pause();existing.remove();chip.classList.remove('on');return;
  }
  const path=chip.dataset.path,taskId=chip.dataset.task,kind=chip.dataset.kind;
  const name=path.split('/').pop(),url=tpMediaUrl(taskId,path);
  const box=document.createElement('div');
  box.className='media-player '+kind;box.dataset.path=path;
  const hdr=`<div class="media-player-hdr"><span title="${esc(path)}">${esc(name)}</span><em class="media-dim"></em><a href="${url}" target="_blank" rel="noopener" title="Open in new tab">↗</a><button type="button" title="Close">✕</button></div>`;
  if(kind==='image'){
    // Same card as the video player; click the picture for the full-size viewer.
    box.innerHTML=hdr+`<a class="media-img" href="${url}" target="_blank" rel="noopener" onclick="tpLightbox(event,this)" title="${esc(path)}"><img alt="${esc(name)}"></a>`;
    const img=box.querySelector('img');
    box.querySelector('.media-player-hdr button').onclick=()=>{box.remove();chip.classList.remove('on')};
    img.addEventListener('load',()=>{
      box.querySelector('.media-dim').textContent=img.naturalWidth+' × '+img.naturalHeight;
      if(img.naturalHeight>img.naturalWidth*1.2)box.classList.add('portrait');
    });
    img.addEventListener('error',()=>tpMediaFallback(box,img,taskId,path),{once:true});
    img.src=url;
  }else{
    box.innerHTML=hdr+`<${kind} controls autoplay preload="metadata" playsinline></${kind}>`;
    const media=box.querySelector(kind);
    box.querySelector('.media-player-hdr button').onclick=()=>{media.pause();box.remove();chip.classList.remove('on')};
    media.addEventListener('loadedmetadata',()=>{if(media.videoHeight>media.videoWidth)box.classList.add('portrait')},{once:true});
    media.addEventListener('error',()=>tpMediaFallback(box,media,taskId,path),{once:true});
    media.src=url;
  }
  block.after(box);chip.classList.add('on');
}
async function tpMediaFallback(box,media,taskId,path){
  // Ask the server why it failed (api() shows the error as a toast); if the file is
  // fine but GET needs auth (public_read off), stream it as a blob with the API key.
  const info=await api('GET','/api/tasks/'+encodeURIComponent(taskId)+'/media/info?path='+encodeURIComponent(path));
  if(!info){box.classList.add('err');box.querySelector('video,audio,.media-img').replaceWith(Object.assign(document.createElement('div'),{className:'media-err',textContent:'Could not load this file.'}));return}
  const u=await tpAuthBlob(tpMediaUrl(taskId,path));
  if(u){media.src=u;const a=media.closest('.media-img');if(a)a.dataset.blob=u}
  else{box.classList.add('err');toast('Could not '+(media.tagName==='IMG'?'show ':'play ')+path.split('/').pop(),'err')}
}
async function tpMediaReveal(btn){
  const chip=btn.closest('.media-ref')||btn;
  if(chip.classList.contains('busy'))return;
  chip.classList.add('busy');
  try{
    const r=await api('POST','/api/tasks/'+encodeURIComponent(chip.dataset.task)+'/media/reveal',{path:chip.dataset.path});
    if(r)toast((r.kind==='folder'?'Opened in ':'Shown in ')+TP_FM_IN+': '+r.revealed.split(/[\\/]/).pop(),'ok');
  }finally{chip.classList.remove('busy')}
}


// // ── Visibility helpers ──
function visBadge(visibility){
  if(visibility==='hidden')return`<span class="vis-badge hid" title="Hidden">🚫</span>`;
  return`<span class="vis-badge pub" title="Public">👁️</span>`;
}
async function toggleProjectVisibility(slug,currentVis){
  const next=currentVis==='hidden'?'public':'hidden';
  const ok=await api('PATCH','/api/projects/'+slug,{visibility:next});
  if(ok){
    toast(`Project visibility set to ${next}`,'ok');
    render();
  }
}
async function toggleDiscussionVisibility(id,currentVis){
  const next=currentVis==='hidden'?'public':'hidden';
  const ok=await api('PATCH','/api/discussions/'+id,{visibility:next});
  if(ok){
    toast(`Discussion visibility set to ${next}`,'ok');
    renderDiscussions(document.getElementById('app'));
  }
}

async function togglePageVisibility(pageId, currentVis, projSlug){
  const next = currentVis==='hidden'?'public':'hidden';
  const ok=await api('PATCH',`/api/pages/${pageId}`,{visibility:next});
  if(ok){
    toast(`Page visibility set to ${next}`,'ok');
    renderDocsHub(document.getElementById('app'), projSlug);
  }
}


