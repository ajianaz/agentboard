// // ── SSE Client ──
// Real-time board updates via Server-Sent Events.
// Events are public (only IDs/titles/slugs — no sensitive data).
// Replaces polling for supported views.
let _sse=null,_sseRetry=null;
const SSE_EVENTS=['task_created','task_updated','task_deleted','plan_created','plan_updated','plan_deleted','plan_step_updated','project_created','project_updated','project_archived','project_restored'];
// Views each kind of event redraws. Only views that are safe to redraw in the background:
// docs, settings and the like hold unsaved input and are left alone.
const SSE_VIEWS={
  task:['board','overview','activity','agents'],
  plan:['plans','activity'],
  project:['board','overview','activity','agents','plans'],
};
// On every (re)connect the server replays its last 50 events. _sseSeen is the server
// timestamp of the newest event handled, so a replayed event is recognised and skipped.
let _sseSeen=0,_sseOpens=0,_sseOpenAt=0;

function connectSSE(){
  if(_sse)return;
  _sse=new EventSource('/api/events');
  _sse.onopen=()=>{_sseOpens++;_sseOpenAt=Date.now()};
  SSE_EVENTS.forEach(t=>_sse.addEventListener(t,_onEvent));
  _sse.onerror=()=>{
    _sse.close();_sse=null;
    if(_sseRetry)clearTimeout(_sseRetry);
    _sseRetry=setTimeout(connectSSE,5000);
  };
}

function disconnectSSE(){
  if(_sse){_sse.close();_sse=null}
  if(_sseRetry){clearTimeout(_sseRetry);_sseRetry=null}
}

function _onEvent(e){
  let d={};
  try{d=JSON.parse(e.data)||{}}catch(err){}
  const ts=Number(d.ts)||0;
  if(ts){
    if(ts<=_sseSeen)return;
    _sseSeen=ts;
  }
  // First connection: the replay is history the page has only just loaded.
  // After a reconnect, anything newer than _sseSeen was missed and is handled as usual.
  if(_sseOpens<=1&&Date.now()-_sseOpenAt<1500)return;
  const kind=e.type.split('_')[0];
  if(kind==='project')loadSidebar();
  const{view,slug}=getRoute();
  if(!(SSE_VIEWS[kind]||[]).includes(view))return;
  // A board shows one project; tasks of other projects don't change it.
  const project=(d.payload||{}).project;
  if(kind==='task'&&view==='board'&&slug&&project&&project!==slug)return;
  _scheduleRender();
}

// render() closes the task panel and rebuilds the view, so hold off while the user is
// in the middle of something: a task is open, a card is being dragged, a field has focus.
function _sseBusy(){
  if(S.taskPanelOpen)return true;
  if(document.querySelector('#app .dragging'))return true;
  const a=document.activeElement;
  return !!(a&&/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)&&a.closest('#app'));
}

let _renderTimer=null;
function _scheduleRender(ms=300){
  if(_renderTimer)clearTimeout(_renderTimer);
  _renderTimer=setTimeout(()=>{
    _renderTimer=null;
    // The user may have moved to a view that must not be redrawn (docs, settings).
    if(!SSE_VIEWS.project.includes(getRoute().view))return;
    // Busy: try again shortly, so the view catches up as soon as the task is closed.
    if(_sseBusy()){_scheduleRender(1500);return}
    render();
  },ms);
}

// Auto-connect on page load
connectSSE();
