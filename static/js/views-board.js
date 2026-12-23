// // ── Kanban Board ──
async function renderBoard(app,slug){
  const[proj,tasksData]=await Promise.all([
    api('GET','/api/projects/'+slug),
    api('GET','/api/projects/'+slug+'/tasks')
  ]);
  if(!proj){app.innerHTML='<div class="empty"><h3>Project not found</h3></div>';return}
  const project=proj.project||proj;
  const tasks=tasksData?.tasks||[];
  // Build parent→children index for subtask badges
  const childMap={};
  tasks.forEach(t=>{if(t.parent_id){(childMap[t.parent_id]||(childMap[t.parent_id]=[])).push(t)}});
  // Read the current values after fetching so a live refresh keeps the latest input.
  const previous=_kbSlug===slug && app.querySelector('.kb-board-filters');
  const focused=previous && previous.contains(document.activeElement)?document.activeElement:null;
  if(_kbSlug!==slug){_kbSlug=slug;_kbShown={};_kbShowRejected=false}
  const statuses=projectStages(project);
  const authed=isAuthenticated();
  // Index all tasks, including those beyond the first page of each stage.
  const byStage=new Map();
  for(const task of tasks){
    if(!byStage.has(task.status))byStage.set(task.status,[]);
    const text=[task.title,task.description,task.tags,task.assignee].join(' ').toLowerCase();
    byStage.get(task.status).push({task,text,time:kbStageTime(task)});
  }
  const rejected=byStage.get('rejected')||[];
  if(!rejected.length)_kbShowRejected=false;
  // Rejected ideas aren't a stage; show them as a last column on demand so they can be restored.
  const columns=_kbShowRejected?[...statuses,{key:'rejected',...SYSTEM_STAGE_INFO.rejected}]:statuses;
  const proposedApprove=approvalTargets(statuses,'proposed').approve;
  const priorities={'critical':'#ef4444','high':'#f97316','medium':'#eab308','low':'#22c55e','none':'#6b7280'};
  const taskTypes={milestone:'🏁',feature:'✨',bugfix:'🐛',chore:'🔧',task:'📋',refactor:'🔧',design:'🎨',content:'✍️',copywriting:'📝',review:'👀',campaign:'📣',outreach:'🤝',analytics:'📊',planning:'📋',operations:'⚙️',research:'🔍',meeting:'🤝'};
  // Dynamic type filter: presets + any custom types from existing tasks
  const usedTypes=new Set(tasks.map(t=>t.type||'task'));
  const allFilterTypes=[...new Set([...Object.keys(taskTypes),...usedTypes])].sort();
  const assignees=[...new Set(tasks.map(t=>t.assignee).filter(Boolean))].sort();
  let h=`<div class="kb-project"><div class="kb-header">
    <h2>${project.icon||'📋'} ${esc(project.name)}</h2>
    ${authed?`<button class="btn btn-p btn-sm" onclick="showNewTask('${slug}')">+ New Task</button>`:''}
    <a href="#project/${slug}/docs" class="btn btn-s btn-sm">📄 Docs</a>
    <div class="view-toggle">
      <button class="active" onclick="location.hash='#project/${slug}/board'">📋 Board</button>
      <button onclick="location.hash='#project/${slug}/tree'">🌳 Tree</button>
      <button onclick="location.hash='#project/${slug}/plans'">📝 Plans</button>
    </div>
    ${authed?`<a href="#project/${slug}/settings" class="btn btn-s btn-sm">⚙️ Settings</a>`:''}
    <form class="kb-filters kb-board-filters" role="search" onsubmit="return false">
      <label class="kb-search">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/></svg>
        <input type="search" id="kb-search" name="query" placeholder="Search all stages…" aria-label="Search tasks across all stages" title="Search by title, description, tag, assignee or task ID" autocomplete="off">
      </label>
      <select id="kb-filter-assignee" name="assignee" aria-label="Assignee"><option value="">All assignees</option>${assignees.map(a=>`<option value="${esc(a)}">${esc(a)}</option>`).join('')}</select>
      <select id="kb-filter-priority" name="priority" aria-label="Priority"><option value="">All priorities</option>${Object.keys(priorities).map(k=>`<option>${k}</option>`).join('')}</select>
      <select id="kb-filter-type" name="type" aria-label="Task type"><option value="">All types</option>${allFilterTypes.map(k=>`<option value="${esc(k)}">${taskTypes[k]||'🏷️'} ${esc(k)}</option>`).join('')}</select>
      ${rejected.length?`<button type="button" class="btn btn-sm ${_kbShowRejected?'btn-d':'btn-s'}" title="${_kbShowRejected?'Hide':'Show'} rejected ideas" onclick="_kbShowRejected=!_kbShowRejected;render()"><span>✕ Rejected (<span id="kb-rejected-count"></span>)</span></button>`:''}
      <output aria-live="polite"></output>
      <button type="button" class="kb-clear" hidden>Clear filters</button>
    </form>
  </div><div class="kb-board">`;
  columns.forEach(s=>{
    h+=`<div class="kb-col${s.key==='rejected'?' kb-col-rejected':''}">
      <div class="kb-col-hdr"><div class="kb-col-dot" style="background:${s.color}"></div>${esc(s.label)}<span class="kb-col-count"></span></div>
      <div class="kb-col-body" data-status="${esc(s.key)}" ondragover="onDragOver(event)" ondrop="onDrop(event,'${s.key}','${slug}')" ondragleave="onDragLeave(event)"></div></div>`;
  });
  app.innerHTML=h+'</div></div>';
  const filters=app.querySelector('.kb-board-filters');
  const {query,assignee,priority,type}=filters.elements;
  const clear=filters.querySelector('.kb-clear');
  const board=app.querySelector('.kb-board');
  if(previous){
    for(const [name,value] of new FormData(previous)){
      const field=filters.elements[name];
      field.value=value;
      if(field.selectedIndex===-1)field.selectedIndex=0;
    }
    if(focused?.name){
      filters.elements[focused.name].focus({preventScroll:true});
      if(focused.name==='query')query.setSelectionRange(focused.selectionStart,focused.selectionEnd);
    }
  }
  // Sort once, then filter the full stage before slicing it into pages.
  const stages=columns.map((s,i)=>({
    stage:s, column:board.children[i],
    rows:(byStage.get(s.key)||[]).sort((a,b)=>b.time-a.time)
  }));
  function cardHtml(t,s){
    const cardClass=isApprovalStage(s)?'kb-card-gate':'';
    const tt=t.type||'task';
    const kids=childMap[t.id]||[];
    const doneKids=kids.filter(c=>c.status==='done').length;
    const subtaskBadge=kids.length?`<span class="kb-card-subtask" title="${doneKids}/${kids.length} subtasks done">📋 ${doneKids}/${kids.length}</span>`:'';
    let acts='';
    if(authed&&s.key==='proposed')acts=`<div class="kb-card-acts"><button class="kb-act kb-act-ok" title="Approve → ${esc(stageInfo(statuses,proposedApprove).label)}" onclick="event.stopPropagation();quickHitl('${t.id}','${proposedApprove}')">✓</button><button class="kb-act kb-act-no" title="Reject idea" onclick="event.stopPropagation();rejectTask('${t.id}')">✕</button></div>`;
    else if(authed&&s.key==='rejected')acts=`<div class="kb-card-acts"><button class="kb-act" title="Restore to Proposed" onclick="event.stopPropagation();restoreTask('${t.id}')">↺</button></div>`;
    return `<div class="kb-card ${cardClass}" style="--gate:${s.color}" draggable="true" data-id="${t.id}" ondragstart="onDragStart(event)" onclick="loadAndOpenTask('${t.id}')">
      ${acts}<div class="kb-card-title">${esc(t.title)}</div>
      <div class="kb-card-meta">
        <div class="kb-card-priority" style="background:${priorities[t.priority]||priorities.none}"></div>
        <span class="type-badge type-${esc(tt)}">${taskTypes[tt]||'📋'}</span>
        ${subtaskBadge}
        ${t.assignee?`<span class="kb-card-assignee">${esc(t.assignee)}</span>`:''}
        ${t.due_date?`<span class="kb-card-due">📅 ${t.due_date.slice(5)}</span>`:''}
      </div>
    </div>`;
  }
  function applyFilters(){
    const terms=query.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const assigned=assignee.value,pri=priority.value,kind=type.value;
    const active=terms.length || assigned || pri || kind;
    const matches=({task,text})=>
      (!assigned || task.assignee===assigned) &&
      (!pri || task.priority===pri) &&
      (!kind || (task.type||'task')===kind) &&
      terms.every(term=>text.includes(term) || task.id===term);
    let total=0,firstMatch=null;
    for(const {stage,column,rows} of stages){
      const results=active?rows.filter(matches):rows;
      const body=column.querySelector('.kb-col-body');
      column.querySelector('.kb-col-count').textContent=results.length;
      total+=results.length;
      if(results.length && !firstMatch)firstMatch=column;
      kbRenderPage(body,stage.key,results,row=>cardHtml(row.task,stage));
    }
    if(rejected.length)filters.querySelector('#kb-rejected-count').textContent=rejected.filter(matches).length;
    clear.hidden=!active;
    filters.querySelector('output').textContent=active?(total?`${total} ${total===1?'match':'matches'}`:'No matches'):'';
    // A match can be several columns off-screen. Only move the board horizontally.
    if(active && firstMatch){
      const col=firstMatch.getBoundingClientRect(),view=board.getBoundingClientRect();
      if(col.left<view.left || col.right>view.right)board.scrollLeft+=col.left-view.left-12;
    }else if(!active)board.scrollLeft=0;
  }
  filters.oninput=applyFilters;
  clear.onclick=()=>{filters.reset();applyFilters();query.focus()};
  applyFilters();
}

// Cards per column before "Load more"; how many each column shows survives live re-renders.
const KB_PAGE=6;
let _kbSlug=null,_kbShown={},_kbShowRejected=false;
function kbStageTime(t){const d=parseTs(t.status_changed_at)||parseTs(t.created_at);return d?d.getTime():0}
function kbRenderPage(body,key,rows,renderCard){
  let shown=0;
  const more=document.createElement('button');
  more.type='button';
  more.className='kb-more';
  function appendPage(limit){
    const page=rows.slice(shown,limit);
    shown+=page.length;
    more.insertAdjacentHTML('beforebegin',page.map(renderCard).join(''));
    if(shown===rows.length)more.remove();
    else more.innerHTML=`Load more <span>(${rows.length-shown} more)</span>`;
  }
  more.onclick=()=>{
    _kbShown[key]=shown+KB_PAGE;
    appendPage(_kbShown[key]);
  };
  body.replaceChildren(more);
  body.scrollTop=0;
  appendPage(_kbShown[key]||KB_PAGE);
}

// // ── Tree View ──
async function renderTree(app,slug){
  const typeFilter=new URLSearchParams(location.hash.split('?')[1]||'').get('type')||'';
  const priFilter=new URLSearchParams(location.hash.split('?')[1]||'').get('priority')||'';
  let taskUrl='/api/projects/'+slug+'/tasks';
  const qp=[];
  if(typeFilter)qp.push('type='+typeFilter);
  if(priFilter)qp.push('priority='+priFilter);
  if(qp.length)taskUrl+='?'+qp.join('&');
  const[proj,tasksData]=await Promise.all([
    api('GET','/api/projects/'+slug),
    api('GET',taskUrl)
  ]);
  if(!proj){app.innerHTML='<div class="empty"><h3>Project not found</h3></div>';return}
  const project=proj.project||proj;
  const tasks=tasksData?.tasks||[];
  const priorities={'critical':'#ef4444','high':'#f97316','medium':'#eab308','low':'#22c55e','none':'#6b7280'};
  const treeStages=projectStages(project);
  const statusColors=Object.fromEntries(treeStages.map(x=>[x.key,x.color]));
  const taskTypes={milestone:'🏁',feature:'✨',bugfix:'🐛',chore:'🔧',task:'📋',refactor:'🔧',design:'🎨',content:'✍️',copywriting:'📝',review:'👀',campaign:'📣',outreach:'🤝',analytics:'📊',planning:'📋',operations:'⚙️',research:'🔍',meeting:'🤝'};
  const usedTypes=new Set(tasks.map(t=>t.type||'task'));
  const allFilterTypes=[...new Set([...Object.keys(taskTypes),...usedTypes])].sort();

  // Build filter params helper
  function filterParams(extra=''){const p=new URLSearchParams();if(typeFilter)p.set('type',typeFilter);if(priFilter)p.set('priority',priFilter);const s=p.toString();return s?(s+(extra?'&'+extra:'')):(extra||'')}

  let h=`<div class="kb-header">
    <h2>${project.icon||'📋'} ${esc(project.name)}</h2>
    <div class="kb-filters">
      <select id="kb-filter-type" onchange="location.hash='#project/${slug}/tree?'+filterParams('type='+this.value)"><option value="">All types</option>${allFilterTypes.map(k=>`<option value="${k}" ${typeFilter===k?'selected':''}>${taskTypes[k]||'🏷️'} ${k}</option>`).join('')}</select>
      <select id="kb-filter-priority" onchange="location.hash='#project/${slug}/tree?'+filterParams('priority='+this.value)"><option value="">All priorities</option>${Object.keys(priorities).map(k=>`<option value="${k}" ${priFilter===k?'selected':''}>${k}</option>`).join('')}</select>
      ${isAuthenticated()?`<button class="btn btn-p btn-sm" onclick="showNewTask('${slug}')">+ New Task</button>`:''}
    </div>
    <a href="#project/${slug}/docs" class="btn btn-s btn-sm">📄 Docs</a>
    <div class="view-toggle">
      <button onclick="location.hash='#project/${slug}/board'">📋 Board</button>
      <button class="${true?'active':''}" onclick="location.hash='#project/${slug}/tree'">🌳 Tree</button>
      <button onclick="location.hash='#project/${slug}/plans'">📝 Plans</button>
    </div>
    ${isAuthenticated()?`<a href="#project/${slug}/settings" class="btn btn-s btn-sm">⚙️ Settings</a>`:''}
  </div>`;

  // Build tree structure from flat tasks
  const taskMap={};
  tasks.forEach(t=>{taskMap[t.id]=t; t._children=[]});
  const roots=[];
  tasks.forEach(t=>{
    if(t.parent_id&&taskMap[t.parent_id]){taskMap[t.parent_id]._children.push(t)}
    else{roots.push(t)}
  });
  // Sort: by priority weight desc, then by title
  const priWeight={critical:4,high:3,medium:2,low:1,none:0};
  function sortTasks(arr){arr.sort((a,b)=>{(priWeight[b.priority]||0)-(priWeight[a.priority]||0)||a.title.localeCompare(b.title)});arr.forEach(t=>sortTasks(t._children))}
  sortTasks(roots);

  // Track expanded state in sessionStorage
  const expanded=new Set(JSON.parse(sessionStorage.getItem('tree_expanded_'+slug)||'[]'));

  function treeHtml(nodes,depth=0){
    let r='';
    nodes.forEach(t=>{
      const hasKids=t._children.length>0;
      const isExp=expanded.has(t.id);
      const pri=priorities[t.priority]||priorities.none;
      const sc=statusColors[t.status]||stageInfo(treeStages,t.status).color;
      const tt=t.type||'task';
      r+=`<div class="tree-row" data-id="${t.id}" onclick="loadAndOpenTask('${t.id}')">
        <div class="tr-toggle" onclick="event.stopPropagation();toggleTreeNode('${slug}','${t.id}')">${hasKids?(isExp?'▾':'▸'):''}</div>
        <div style="width:${depth*20}px;flex-shrink:0"></div>
        <div style="width:4px;height:16px;border-radius:2px;background:${sc};flex-shrink:0"></div>
        <span class="tr-title">${esc(t.title)}</span>
        <span class="tr-type"><span class="type-badge type-${tt}">${taskTypes[tt]||'📋'}</span></span>
        <span class="tr-pri"><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${pri}"></span></span>
        ${t.assignee?`<span class="tr-assignee">${esc(t.assignee)}</span>`:'<span class="tr-assignee"></span>'}
        ${t.due_date?`<span class="tr-due">📅 ${t.due_date.slice(5)}</span>`:'<span class="tr-due"></span>'}
      </div>`;
      if(hasKids&&isExp){
        r+=`<div class="tree-children">${treeHtml(t._children,depth+1)}</div>`;
      }
    });
    return r;
  }

  h+=`<div class="tree-view">
    <div class="tree-header">
      <span></span><span>Title</span><span class="th-type">Type</span><span class="th-pri">Pri</span><span class="th-assignee">Assignee</span><span class="th-due">Due</span>
    </div>`;
  if(roots.length===0){
    h+=`<div class="tree-empty">No tasks yet. Click <strong>+ New Task</strong> to get started.</div>`;
  } else {
    h+=treeHtml(roots);
  }
  h+=`</div>`;
  app.innerHTML=h;
}

// Toggle tree node expansion
function toggleTreeNode(slug,id){
  const key='tree_expanded_'+slug;
  const arr=JSON.parse(sessionStorage.getItem(key)||'[]');
  const idx=arr.indexOf(id);
  if(idx>=0)arr.splice(idx,1);else arr.push(id);
  sessionStorage.setItem(key,JSON.stringify(arr));
  render();
}


// // Drag and drop
let dragId=null;
function onDragStart(e){if(!isAuthenticated())return;dragId=e.target.dataset.id;e.target.classList.add('dragging');e.dataTransfer.effectAllowed='move'}
function onDragOver(e){e.preventDefault();e.currentTarget.classList.add('drag-over')}
function onDragLeave(e){e.currentTarget.classList.remove('drag-over')}
async function onDrop(e,status,slug){
  e.preventDefault();e.currentTarget.classList.remove('drag-over');
  if(!dragId)return;
  await api('PATCH','/api/tasks/'+dragId,{status});
  dragId=null;
  toast('Task moved','ok');
  setTimeout(()=>render(),200);
}

function showNewTask(slug){
  const ntStatusOpts=stagesForSlug(slug).map(x=>`<option value="${esc(x.key)}">${esc(x.label||x.key)}</option>`).join('');
  openModal(`<h3>New Task</h3>
    <div class="form-group"><label>Title</label><input id="nt-title" placeholder="Task title"></div>
    <div class="form-group"><label>Description</label><textarea id="nt-desc" rows="3"></textarea></div>
    <div class="form-group"><div class="field-row"><div><label>Type</label><select id="nt-type" onchange="document.getElementById('nt-custom-type').style.display=this.value==='__custom'?'block':'none'"><option value="task">📋 Task</option><option value="feature">✨ Feature</option><option value="bugfix">🐛 Bugfix</option><option value="chore">🔧 Chore</option><option value="milestone">🏁 Milestone</option><option value="design">🎨 Design</option><option value="content">✍️ Content</option><option value="research">🔍 Research</option><option value="campaign">📣 Campaign</option><option value="analytics">📊 Analytics</option><option value="meeting">🤝 Meeting</option><option value="__custom">✏️ Custom…</option></select><input id="nt-custom-type" placeholder="custom-type" style="display:none;margin-top:4px;width:100%;font-size:12px;padding:4px 6px;border:1px solid var(--b1);border-radius:4px;background:var(--bg1);color:var(--t1)"></div><div><label>Priority</label><select id="nt-pri"><option value="none">None</option><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option><option value="critical">Critical</option></select></div><div><label>Status</label><select id="nt-status">${ntStatusOpts}</select></div></div></div>
    <div class="form-group"><label>Assignee</label><input id="nt-assignee" placeholder="Agent name"></div>
    <div style="display:flex;gap:8px;justify-content:flex-end"><button class="btn btn-s" onclick="closeModal()">Cancel</button><button class="btn btn-p" onclick="createTask('${slug}')">Create</button></div>`);
  tpMentionAttach(document.getElementById('nt-desc'));
}
async function createTask(slug){
  const title=document.getElementById('nt-title').value.trim();
  if(!title){toast('Title required','err');return}
  const body={
    title,
    description:document.getElementById('nt-desc').value,
    type:document.getElementById('nt-type').value==='__custom'?document.getElementById('nt-custom-type').value.trim():document.getElementById('nt-type').value,
    priority:document.getElementById('nt-pri').value,
    status:document.getElementById('nt-status').value,
    assignee:document.getElementById('nt-assignee').value.trim()
  };
  await api('POST','/api/projects/'+slug+'/tasks',body);
  closeModal();
  toast('Task created','ok');
  setTimeout(()=>render(),200);
}


