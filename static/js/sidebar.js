// // ── Custom Sidebar SVG Icons ──
const SB_ICONS = {
  lockOk: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l7 3.2v5.3c0 4.6-3 8.6-7 9.8-4-1.2-7-5.2-7-9.8V6.2L12 3Z" fill="currentColor" fill-opacity="0.16"/><path d="M9.2 12.2l2 2 3.8-4"/></svg>`,
  keyIdle: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="8.5" cy="14.5" r="4.5" fill="currentColor" fill-opacity="0.14"/><path d="M11.8 11.2L20 3m-3 3l2.5 2.5M14.5 8.5L17 11"/></svg>`,
  eyeOff: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 19c-6 0-9.5-7-9.5-7a17.6 17.6 0 0 1 4.56-5.44M9.9 5.24A9.12 9.12 0 0 1 12 5c6 0 9.5 7 9.5 7a17.8 17.8 0 0 1-2.16 3.19"/><path d="M14.12 14.12a3 3 0 1 1-4.24-4.24"/><path d="M3 3l18 18"/></svg>`,
  plusCircle: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3.5" y="3.5" width="17" height="17" rx="5" stroke-dasharray="3 2.5" fill="currentColor" fill-opacity="0.06"/><path class="ic-plus-cross" d="M12 8.5v7M8.5 12h7"/></svg>`,
  projects: [
    // 0: Kanban board columns
    `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3.5" y="4" width="17" height="16" rx="3.2" fill="currentColor" fill-opacity="0.14"/><path d="M9.2 8v8M14.8 8v5"/></svg>`,
    // 1: Isometric cube
    `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3.2L20 7.7v8.6L12 20.8 4 16.3V7.7L12 3.2Z" fill="currentColor" fill-opacity="0.14"/><path d="M12 12l8-4.3M12 12v8.8M12 12L4 7.7"/></svg>`,
    // 2: Layered stack
    `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4L20 8.2 12 12.4 4 8.2 12 4Z" fill="currentColor" fill-opacity="0.18"/><path d="M4 12.2l8 4.2 8-4.2M4 16.2l8 4.2 8-4.2"/></svg>`,
    // 3: Code / terminal frame
    `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3.5" y="4.5" width="17" height="15" rx="3.2" fill="currentColor" fill-opacity="0.14"/><path d="M8 10l2.8 2.2L8 14.4M13 14.5h3.2"/></svg>`,
    // 4: Media / play prism
    `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3.5" y="4.5" width="17" height="15" rx="3.5" fill="currentColor" fill-opacity="0.14"/><path d="M10.2 9.2l5.2 2.8-5.2 2.8V9.2Z" fill="currentColor"/></svg>`,
    // 5: Spark / growth compass
    `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M13 3.5L5.5 13.5h6l-1 7 7.5-10h-6l1-7Z" fill="currentColor" fill-opacity="0.16"/></svg>`
  ]
};

function getProjectSvg(p, idx){
  const key = ((p.slug||'')+' '+(p.name||'')).toLowerCase();
  if(/video|media|audio|film|reel|tiktok|youtube|studio/.test(key)) return SB_ICONS.projects[4];
  if(/code|dev|api|sdk|app|bot|agent|backend|web/.test(key)) return SB_ICONS.projects[3];
  if(/market|growth|launch|content|brand|sales/.test(key)) return SB_ICONS.projects[5];
  if(/design|ui|ux|asset|kit/.test(key)) return SB_ICONS.projects[2];
  if(/core|infra|platform|system|ops/.test(key)) return SB_ICONS.projects[1];
  let h = idx;
  const s = p.slug || p.name || '';
  for(let i=0;i<s.length;i++) h = (h*31 + s.charCodeAt(i)) >>> 0;
  return SB_ICONS.projects[h % SB_ICONS.projects.length];
}

// // ── Setup ──
function showSetup(){
  document.getElementById('app').innerHTML=`<div class="setup"><div class="setup-card"><h1>Agent<span>Board</span></h1><p>Enter your API key (shown when server starts)</p><input id="s-key" type="password" placeholder="API Key"><button class="btn btn-p" style="width:100%" onclick="doSetup()">Connect</button><div class="err" id="s-err"></div></div></div>`;
  const inp=document.getElementById('s-key');
  if(inp)inp.addEventListener('keydown',e=>{if(e.key==='Enter')doSetup()});
}
async function validateKey(key){
  try{
    const r=await fetch('/api/agents',{headers:{'Authorization':'Bearer '+key}});
    return r.ok;
  }catch(e){return false}
}
async function doSetup(){
  const key=document.getElementById('s-key').value.trim();
  if(!key){document.getElementById('s-err').textContent='API key required';return}
  document.getElementById('s-err').textContent='Verifying…';
  const ok=await validateKey(key);
  if(!ok){document.getElementById('s-err').textContent='Invalid API key';localStorage.removeItem('ab_key');return}
  localStorage.setItem('ab_key',key);
  _editingAuthKey=false;
  toast('Connected','ok');
  updateAuthBadge();
  render();
}

let _editingAuthKey=false;
async function sidebarAuth(){
  const inp=document.getElementById('sb-key-input');
  const key=inp?inp.value.trim():'';
  if(!key){toast('Enter an API key','warn');return}
  inp.disabled=true;inp.placeholder='Verifying…';
  const ok=await validateKey(key);
  inp.disabled=false;inp.placeholder='Paste API key…';
  if(!ok){toast('Invalid API key','err');localStorage.removeItem('ab_key');_editingAuthKey=false;updateAuthBadge();return}
  localStorage.setItem('ab_key',key);
  _editingAuthKey=false;
  toast('Authenticated','ok');
  updateAuthBadge();
  render();
}
function sidebarLogout(){
  localStorage.removeItem('ab_key');
  _editingAuthKey=false;
  toast('API key removed','ok');
  updateAuthBadge();
  render();
}
function updateAuthBadge(){
  const icon=document.getElementById('sb-auth-icon');
  const statusEl=document.getElementById('sb-auth-status');
  const inp=document.getElementById('sb-key-input');
  const btn=document.getElementById('sb-key-btn');
  const out=document.getElementById('sb-key-logout');
  const secAdd=document.getElementById('sb-sec-add-proj');
  const authed=isAuthenticated();
  // Toggle visibility of auth-gated sidebar links
  ['sb-activity','sb-settings'].forEach(id=>{
    const el=document.getElementById(id);
    if(el)el.style.display=authed?'':'none';
  });
  if(secAdd)secAdd.style.display=authed?'':'none';
  if(!icon)return;
  if(authed){
    icon.innerHTML=SB_ICONS.lockOk;
    icon.classList.add('is-authed');
    icon.title=_editingAuthKey?'Cancel key change':'Authenticated — click to change API key';
    if(_editingAuthKey){
      if(statusEl)statusEl.style.display='none';
      if(inp){inp.style.display='';inp.placeholder='New API key…'}
      if(btn)btn.style.display='';
      if(out)out.style.display='none';
    }else{
      if(statusEl)statusEl.style.display='';
      if(inp){inp.style.display='none';inp.value=''}
      if(btn)btn.style.display='none';
      if(out)out.style.display='';
    }
  }else{
    icon.innerHTML=SB_ICONS.keyIdle;
    icon.classList.remove('is-authed');
    icon.title='Read-only mode — click to enter API key';
    if(statusEl)statusEl.style.display='none';
    if(inp){inp.style.display='';inp.placeholder='Paste API key…'}
    if(btn)btn.style.display='';
    if(out)out.style.display='none';
  }
  requestAnimationFrame(syncSidebarPills);
}

// // ── Maintenance banner ──
function showMaintenanceBanner(){
  let el=document.getElementById('maintenance-banner');
  if(el)return;
  el=document.createElement('div');
  el.id='maintenance-banner';
  el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;background:var(--err);color:#fff;text-align:center;padding:8px 16px;font-size:13px;font-weight:600;display:flex;align-items:center;justify-content:center;gap:8px';
  el.innerHTML='<span>Maintenance Mode — System is read-only</span><button onclick="this.parentElement.remove()" style="background:none;border:none;cursor:pointer;font-size:16px;color:#fff">✕</button>';
  document.body.prepend(el);
  document.body.style.paddingTop='36px';
  const sb=document.getElementById('sidebar');
  if(sb)sb.style.top='36px';
  el._cleanup=function(){
    document.body.style.paddingTop='';
    const s=document.getElementById('sidebar');
    if(s)s.style.top='';
  };
  const origRemove=el.remove.bind(el);
  el.remove=function(){if(el._cleanup)el._cleanup();origRemove();};
}

async function checkHealth(){
  try{
    const r=await fetch('/api/health');
    if(!r.ok)return;
    const d=await r.json();
    if(d.version){
      const el=document.getElementById('sb-ver');
      if(el)el.textContent='v'+d.version;
    }
    if(d.maintenance)showMaintenanceBanner();
    else{
      const el=document.getElementById('maintenance-banner');
      if(el)el.remove();
    }
  }catch(e){}
}

function openNewProjectModal(){
  openModal(`<h3>New Project</h3>
  <div class="form-group"><label>Name</label><input id="np-name" placeholder="Project name"></div>
  <div class="form-group"><label>Description</label><textarea id="np-desc" rows="2" placeholder="What is this project about?"></textarea></div>
  <div class="form-group"><div class="field-row"><div><label>Icon</label><input class="icon-inp" id="np-icon" value="📋"></div><div><label>Color</label><input class="color-inp" id="np-color" type="color" value="#3b82f6"></div></div></div>
  <div style="display:flex;gap:8px;justify-content:flex-end"><button class="btn btn-s" onclick="closeModal()">Cancel</button><button class="btn btn-p" onclick="createProject()">Create</button></div>`);
  setTimeout(()=>document.getElementById('np-name')?.focus(),50);
}

// // ── Sidebar ──
async function loadSidebar(){
  updateAuthBadge();
  const data=await api('GET','/api/projects');
  if(!data)return;
  S.projects=data.projects||[];
  const el=document.getElementById('sb-projects');
  el.innerHTML=S.projects.map((p,idx)=>{
    const c=esc(p.color||'#3b82f6');
    const hidBadge=(isAuthenticated()&&p.visibility==='hidden')?`<span class="sb-vis-hid" title="Hidden project">${SB_ICONS.eyeOff}</span>`:'';
    return`<a href="#project/${p.slug}/board" class="sb-item sb-proj-item" style="--pc:${c}" title="${esc(p.name)}"><span class="sb-ic sb-proj-ic">${getProjectSvg(p,idx)}</span><span class="sb-lbl">${esc(p.name)}</span>${hidBadge}<span class="sb-count">${p.task_count||0}</span></a>`;
  }).join('');
  const addProj=document.getElementById('sb-add-proj');
  addProj.innerHTML=isAuthenticated()?`<a href="#" class="sb-item sb-add" id="add-proj-btn" title="New Project"><span class="sb-ic">${SB_ICONS.plusCircle}</span><span class="sb-lbl">New Project</span></a>`:'';
  addProj.querySelector('#add-proj-btn')?.addEventListener('click',e=>{
    e.preventDefault();
    openNewProjectModal();
  });
  assignSidebarStagger();
  highlightSidebarLink();
}

function assignSidebarStagger(){
  let i=0;
  document.querySelectorAll('#sidebar .sb-item').forEach(item=>{
    if(item.style.display==='none')return;
    item.style.setProperty('--stagger',String(Math.min(i++,14)));
  });
}

function syncSidebarPills(){
  const scroll=document.getElementById('sb-scroll');
  const pill=document.getElementById('sb-active-pill');
  if(!scroll||!pill)return;
  const active=scroll.querySelector('a.sb-item.active');
  if(!active||active.offsetParent===null||active.style.display==='none'){
    pill.style.opacity='0';
    return;
  }
  const sRect=scroll.getBoundingClientRect();
  const aRect=active.getBoundingClientRect();
  const y=(aRect.top-sRect.top)+scroll.scrollTop;
  pill.style.height=aRect.height+'px';
  pill.style.transform=`translateY(${Math.round(y)}px)`;
  pill.style.opacity='1';
}

function highlightSidebarLink(){
  const hash=location.hash||'#overview';
  document.querySelectorAll('#sidebar a.sb-item').forEach(a=>{
    a.classList.remove('active');
    const href=a.getAttribute('href')||'';
    if(!href||href==='#')return;
    if(hash===href){a.classList.add('active')}
    if(href.startsWith('#project/')&&hash.startsWith(href.replace(/\/board$/,''))){a.classList.add('active')}
    if(href==='#docs'&&hash.startsWith('#docs')){a.classList.add('active')}
  });
  requestAnimationFrame(syncSidebarPills);
}

// // ── Collapsible Icon Rail + Sliding Hover Drawer ──
const SB_COLLAPSE_KEY='sb-collapsed';
let _peekTimer=null;
let _peekCloseTimer=null;
let _peekLocked=false;
let _lockUnlockTimer=null;

function openSidebarPeek(){
  if(!document.body.classList.contains('sb-collapsed')||_peekLocked)return;
  clearTimeout(_peekCloseTimer);
  const sb=document.getElementById('sidebar');
  if(sb&&!sb.classList.contains('sb-peek')){
    sb.classList.add('sb-peek');
    requestAnimationFrame(syncSidebarPills);
  }
}

function closeSidebarPeek(immediate=false){
  clearTimeout(_peekTimer);
  clearTimeout(_peekCloseTimer);
  const sb=document.getElementById('sidebar');
  if(!sb)return;
  const doClose=()=>{
    sb.classList.remove('sb-peek');
    requestAnimationFrame(syncSidebarPills);
  };
  if(immediate)doClose();
  else _peekCloseTimer=setTimeout(doClose,95);
}

function lockPeekUntilPointerExits(){
  _peekLocked=true;
  clearTimeout(_lockUnlockTimer);
  // Minimum 280ms lock so the rail finishes shrinking without re-triggering hover
  let minElapsed=false;
  _lockUnlockTimer=setTimeout(()=>{minElapsed=true},280);
  const onMove=e=>{
    if(!minElapsed)return;
    if(e.clientX>76){
      _peekLocked=false;
      document.removeEventListener('pointermove',onMove);
    }
  };
  document.addEventListener('pointermove',onMove,{passive:true});
  const sb=document.getElementById('sidebar');
  sb?.addEventListener('pointerleave',()=>{
    setTimeout(()=>{_peekLocked=false;document.removeEventListener('pointermove',onMove)},120);
  },{once:true});
}

function setSidebarCollapsed(on,save=true){
  const sb=document.getElementById('sidebar');
  clearTimeout(_peekTimer);
  clearTimeout(_peekCloseTimer);

  // Blur any focused control inside sidebar when collapsing so focus never traps it open
  if(on&&sb&&sb.contains(document.activeElement)){
    document.activeElement.blur?.();
  }

  document.body.classList.toggle('sb-collapsed',on);
  if(sb)sb.classList.remove('sb-peek');

  const b=document.getElementById('sb-collapse');
  if(b){
    const label=on?'Keep sidebar open ( [ )':'Collapse sidebar ( [ )';
    b.title=label;
    b.setAttribute('aria-label',label);
    b.setAttribute('aria-expanded',String(!on));
  }
  if(save){
    try{localStorage.setItem(SB_COLLAPSE_KEY,on?'1':'0')}catch(e){}
  }
  if(on&&save){
    lockPeekUntilPointerExits();
  }else{
    _peekLocked=false;
  }
  setTimeout(syncSidebarPills,60);
  setTimeout(syncSidebarPills,310);
}

function toggleSidebarCollapsed(e){
  if(e){e.preventDefault();e.stopPropagation()}
  // Mobile drawer: close the slide-over menu cleanly
  if(window.matchMedia('(max-width: 768px)').matches){
    document.getElementById('sidebar')?.classList.remove('open');
    document.getElementById('sidebar-overlay')?.classList.remove('open');
    return;
  }
  setSidebarCollapsed(!document.body.classList.contains('sb-collapsed'),true);
}

(function initSidebarSystem(){
  let savedCollapsed=false;
  try{savedCollapsed=localStorage.getItem(SB_COLLAPSE_KEY)==='1'}catch(e){}
  setSidebarCollapsed(savedCollapsed,false);

  const sb=document.getElementById('sidebar');
  const collapseBtn=document.getElementById('sb-collapse');
  const scroll=document.getElementById('sb-scroll');
  const hoverPill=document.getElementById('sb-hover-pill');
  const secAddBtn=document.getElementById('sb-sec-add-proj');
  const authIcon=document.getElementById('sb-auth-icon');

  collapseBtn?.addEventListener('click',toggleSidebarCollapsed);

  secAddBtn?.addEventListener('click',e=>{
    e.preventDefault();
    openNewProjectModal();
  });

  // Search button / container click -> open peek (if collapsed) & focus search input
  document.querySelector('.sb-search')?.addEventListener('click',e=>{
    const inp=document.getElementById('global-search');
    if(!inp)return;
    if(document.body.classList.contains('sb-collapsed')){
      _peekLocked=false;
      openSidebarPeek();
      setTimeout(()=>inp.focus(),80);
    }else if(e.target!==inp){
      inp.focus();
    }
  });

  // Auth icon click -> manage / focus API key
  authIcon?.addEventListener('click',()=>{
    if(document.body.classList.contains('sb-collapsed')&&!sb?.classList.contains('sb-peek')){
      _peekLocked=false;
      openSidebarPeek();
    }
    if(isAuthenticated()){
      _editingAuthKey=!_editingAuthKey;
      updateAuthBadge();
      if(_editingAuthKey)setTimeout(()=>document.getElementById('sb-key-input')?.focus(),60);
    }else{
      setTimeout(()=>document.getElementById('sb-key-input')?.focus(),60);
    }
  });

  // Hover sliding drawer on collapsed rail (desktop)
  if(sb){
    sb.addEventListener('pointerenter',e=>{
      if(e.pointerType==='touch')return;
      if(!document.body.classList.contains('sb-collapsed')||_peekLocked)return;
      clearTimeout(_peekCloseTimer);
      clearTimeout(_peekTimer);
      _peekTimer=setTimeout(()=>openSidebarPeek(),45);
    });

    sb.addEventListener('pointermove',e=>{
      if(e.pointerType==='touch')return;
      if(!document.body.classList.contains('sb-collapsed')||_peekLocked)return;
      if(!sb.classList.contains('sb-peek')&&!_peekTimer){
        _peekTimer=setTimeout(()=>openSidebarPeek(),45);
      }
    });

    sb.addEventListener('pointerleave',e=>{
      if(e.pointerType==='touch')return;
      clearTimeout(_peekTimer);
      _peekTimer=null;
      if(!document.body.classList.contains('sb-collapsed'))return;
      // Keep open if typing inside search or API key input
      const activeEl=document.activeElement;
      if(activeEl&&sb.contains(activeEl)&&activeEl.tagName==='INPUT'){
        const onBlur=()=>{
          if(!sb.matches(':hover'))closeSidebarPeek();
        };
        activeEl.addEventListener('blur',onBlur,{once:true});
        return;
      }
      closeSidebarPeek();
    });

    // Retract sliding peek smoothly when selecting a nav link
    sb.addEventListener('click',e=>{
      const link=e.target.closest('a.sb-item');
      if(!link)return;
      const href=link.getAttribute('href')||'';
      if(href&&href!=='#'&&document.body.classList.contains('sb-collapsed')&&sb.classList.contains('sb-peek')){
        setTimeout(()=>{
          closeSidebarPeek(true);
          lockPeekUntilPointerExits();
        },130);
      }
    });
  }

  // Hover spotlight pill tracking inside scroll area
  if(scroll&&hoverPill){
    scroll.addEventListener('pointerover',e=>{
      const item=e.target.closest('a.sb-item');
      if(!item||item.style.display==='none'){
        hoverPill.style.opacity='0';
        return;
      }
      const sRect=scroll.getBoundingClientRect();
      const iRect=item.getBoundingClientRect();
      const y=(iRect.top-sRect.top)+scroll.scrollTop;
      hoverPill.style.height=iRect.height+'px';
      hoverPill.style.transform=`translateY(${Math.round(y)}px)`;
      hoverPill.style.opacity=item.classList.contains('active')?'0':'1';
    });
    scroll.addEventListener('pointerleave',()=>{
      hoverPill.style.opacity='0';
    });
  }

  // Keyboard shortcut `[` to toggle sidebar, and Cmd/Ctrl+K expands peek if collapsed
  document.addEventListener('keydown',e=>{
    if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){
      if(document.body.classList.contains('sb-collapsed')){
        _peekLocked=false;
        openSidebarPeek();
      }
      return;
    }
    if(e.key!=='['||e.metaKey||e.ctrlKey||e.altKey)return;
    const t=e.target;
    if(t&&(t.isContentEditable||/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)))return;
    e.preventDefault();
    toggleSidebarCollapsed();
  });

  window.addEventListener('resize',()=>requestAnimationFrame(syncSidebarPills));
  assignSidebarStagger();
  requestAnimationFrame(syncSidebarPills);
})();
