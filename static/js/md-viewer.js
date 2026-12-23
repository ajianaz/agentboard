// // ── Markdown reader: local .md files referenced by a task ──
// Table parsing and rendering are shared with md() in base.js.

function mdvEsc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')}
function mdvSlug(text,seen){
  let s=String(text).toLowerCase().replace(/<[^>]+>/g,'').replace(/&[a-z]+;/g,'').replace(/[^\p{L}\p{N}]+/gu,'-').replace(/^-+|-+$/g,'')||'section';
  const n=seen[s]=(seen[s]||0)+1;
  return 'mdv-'+(n>1?s+'-'+n:s);
}
function mdvLinkOpen(url){
  // url is already HTML-escaped. Only web / mail / in-page links are clickable.
  if(/^(https?:|mailto:)/i.test(url))return`<a href="${url}" target="_blank" rel="noopener noreferrer">`;
  if(url.startsWith('#'))return`<a href="#mdv-${url.slice(1).toLowerCase()}" class="mdv-anchor">`;
  return null;
}
function mdvInline(src,embedImages=true){
  const stash=[];
  const keep=h=>{stash.push(h);return'\u0000'+(stash.length-1)+'\u0000'};
  let s=String(src).replace(/\u0000/g,'').replace(/<!--[\s\S]*?-->/g,'');
  s=s.replace(/(`+)([\s\S]*?[^`])\1(?!`)/g,(m,t,c)=>keep('<code>'+mdvEsc(c.trim())+'</code>'));
  s=s.replace(/\\([\\`*_{}\[\]()#+\-.!|~>])/g,(m,c)=>keep(mdvEsc(c)));
  s=mdvEsc(s);
  s=s.replace(/&lt;br\s*\/?&gt;/gi,'<br>');
  // images: remote ones render, local ones become a labelled chip
  s=s.replace(/!\[([^\]]*)\]\(((?:[^()\s]|\([^()\s]*\))+)(?:\s+&quot;[^)]*&quot;)?\)/g,(m,alt,url)=>
    embedImages&&/^https?:/i.test(url)
      ?keep(`<img src="${url}" alt="${alt}" loading="lazy">`)
      :keep(`<span class="mdv-file" title="${url}">🖼 ${alt||url.split('/').pop()}</span>`));
  s=s.replace(/\[([^\]]+)\]\(((?:[^()\s]|\([^()\s]*\))+)(?:\s+&quot;[^)]*&quot;)?\)/g,(m,txt,url)=>{
    const open=mdvLinkOpen(url);
    if(open)return keep(open)+txt+keep('</a>');
    if(/^(javascript|data|vbscript):/i.test(url))return txt;
    return keep(`<span class="mdv-file" title="${url.replace(/^file:\/\//i,'')}">`)+txt+keep('</span>');
  });
  s=s.replace(/&lt;(https?:\/\/[^\s&]+)&gt;/g,(m,u)=>keep(`<a href="${u}" target="_blank" rel="noopener noreferrer">${u}</a>`));
  s=s.replace(/(^|[\s(])(https?:\/\/[^\s<\u0000]*[^\s<\u0000.,;:!?)\]'"])/g,(m,p,u)=>p+keep(`<a href="${u}" target="_blank" rel="noopener noreferrer">${u}</a>`));
  s=s.replace(/\*\*\*(?!\s)(.+?)\*\*\*/g,'<strong><em>$1</em></strong>');
  s=s.replace(/\*\*(?!\s)(.+?)\*\*/g,'<strong>$1</strong>');
  s=s.replace(/(^|[^\w_])__(?!\s)(.+?)__(?!\w)/g,'$1<strong>$2</strong>');
  s=s.replace(/(^|[^\w*])\*(?!\s)([^*\n]+?)\*(?!\w)/g,'$1<em>$2</em>');
  s=s.replace(/(^|[^\w_])_(?!\s)([^_\n]+?)_(?!\w)/g,'$1<em>$2</em>');
  s=s.replace(/~~(?!\s)(.+?)~~/g,'<del>$1</del>');
  s=s.replace(/(?: {2,}|\\)\n/g,'<br>').replace(/\n/g,'<br>');
  while(/\u0000\d+\u0000/.test(s))s=s.replace(/\u0000(\d+)\u0000/g,(m,i)=>stash[+i]);
  return s;
}

const MDV_LIST_RE=/^( *)([-*+]|\d{1,9}[.)])( +)(.*)$/;
const MDV_FENCE_RE=/^ {0,3}(`{3,}|~{3,})\s*([\w+#.-]*)/;
function mdvFenceEnd(marker){
  return new RegExp('^ {0,3}'+marker[0]+'{'+marker.length+',}\\s*$');
}
const MDV_HEAD_RE=/^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$/;
const MDV_HR_RE=/^ {0,3}([-*_])( *\1){2,} *$/;
const MDV_QUOTE_RE=/^ {0,3}>/;
const MDV_TDELIM_RE=/^ {0,3}\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;
function mdvCells(line){
  let s=line.trim();
  if(s.startsWith('|'))s=s.slice(1);
  if(s.endsWith('|')&&!s.endsWith('\\|'))s=s.slice(0,-1);
  // keep pipes inside `code spans` and escaped \| in the cell
  const cells=[];let cur='',code=false;
  for(let i=0;i<s.length;i++){
    const ch=s[i];
    if(ch==='\\'&&s[i+1]==='|'){cur+='|';i++;continue}
    if(ch==='`')code=!code;
    if(ch==='|'&&!code){cells.push(cur.trim());cur='';continue}
    cur+=ch;
  }
  cells.push(cur.trim());
  return cells;
}
function mdvIsTableStart(lines,i){
  return lines[i].includes('|')&&i+1<lines.length&&lines[i+1].includes('-')&&MDV_TDELIM_RE.test(lines[i+1])
    &&mdvCells(lines[i]).length===mdvCells(lines[i+1]).length;
}
function mdvStartsBlock(lines,i){
  const l=lines[i];
  if(MDV_FENCE_RE.test(l)||MDV_HEAD_RE.test(l)||MDV_HR_RE.test(l)||MDV_QUOTE_RE.test(l))return true;
  const m=l.match(MDV_LIST_RE);
  if(m&&m[4].trim()&&(!/\d/.test(m[2])||parseInt(m[2])===1))return true;
  return mdvIsTableStart(lines,i);
}
function mdvList(lines,i,ctx){
  const first=lines[i].match(MDV_LIST_RE);
  const ind=first[1].length,ordered=/\d/.test(first[2]);
  const items=[];let loose=false;
  while(i<lines.length){
    const m=lines[i].match(MDV_LIST_RE);
    if(!m||m[1].length!==ind||/\d/.test(m[2])!==ordered||MDV_HR_RE.test(lines[i]))break;
    const cind=ind+m[2].length+(m[3].length>4?1:m[3].length);
    const buf=[m[4]];i++;
    while(i<lines.length){
      const l=lines[i];
      if(!l.trim()){
        let j=i;while(j<lines.length&&!lines[j].trim())j++;
        if(j>=lines.length)break;
        const nind=lines[j].match(/^ */)[0].length,nm=lines[j].match(MDV_LIST_RE);
        if(nind>=cind||(nm&&nind>ind)){for(;i<j;i++)buf.push('');loose=true;continue}
        if(nm&&nind===ind&&/\d/.test(nm[2])===ordered&&!MDV_HR_RE.test(lines[j])){loose=true;i=j}
        break;
      }
      const lind=l.match(/^ */)[0].length,lm=l.match(MDV_LIST_RE);
      if(lm&&lind<=ind)break;                       // sibling or outer item
      if(lind>=cind||lm){buf.push(l.slice(Math.min(lind,cind)));i++;continue}
      if(lind<ind||mdvStartsBlock(lines,i)||!buf[buf.length-1].trim())break;
      buf.push(l.trim());i++;                       // lazy continuation
    }
    items.push(buf);
  }
  let h='';
  for(const buf of items){
    let cls='',box='';
    const t=buf[0].match(/^\[([ xX])\]\s+(.*)$/);
    if(t){cls=' class="mdv-task"';box=`<input type="checkbox" disabled${t[1]===' '?'':' checked'}> `;buf[0]=t[2]}
    let body=mdvBlocks(buf,ctx);
    if(!loose)body=body.replace(/^<p>([\s\S]*?)<\/p>/,'$1');
    else if(box)body=body.replace(/^<p>/,'<p>'+box),box='';
    h+=`<li${cls}>${box}${body}</li>`;
  }
  const start=ordered?parseInt(first[2]):1;
  const tag=ordered?'ol':'ul';
  return{html:`<${tag}${ordered&&start!==1?` start="${start}"`:''}${loose?' class="mdv-loose"':''}>${h}</${tag}>`,next:i};
}
function mdvTable(lines,i,embedImages=true){
  const head=mdvCells(lines[i]);
  const align=mdvCells(lines[i+1]).map(c=>{
    const l=c.startsWith(':'),r=c.endsWith(':');
    return l&&r?'center':r?'right':l?'left':'';
  });
  const at=k=>align[k]?` style="text-align:${align[k]}"`:'';
  let h='<div class="mdv-table"><table><thead><tr>'+head.map((c,k)=>`<th${at(k)}>${mdvInline(c,embedImages)}</th>`).join('')+'</tr></thead><tbody>';
  i+=2;
  while(i<lines.length&&lines[i].trim()&&lines[i].includes('|')){
    const row=mdvCells(lines[i]);
    h+='<tr>'+head.map((_,k)=>`<td${at(k)}>${mdvInline(row[k]||'',embedImages)}</td>`).join('')+'</tr>';
    i++;
  }
  return{html:h+'</tbody></table></div>',next:i};
}
function mdvBlocks(lines,ctx){
  let out='',i=0;
  while(i<lines.length){
    const line=lines[i];
    if(!line.trim()){i++;continue}
    let m=line.match(MDV_FENCE_RE);
    if(m){
      const end=mdvFenceEnd(m[1]),buf=[];
      i++;
      while(i<lines.length&&!end.test(lines[i])){buf.push(lines[i]);i++}
      i++;
      out+=`<pre${m[2]?` data-lang="${mdvEsc(m[2])}"`:''}><code>${mdvEsc(buf.join('\n'))}</code></pre>`;
      continue;
    }
    m=line.match(MDV_HEAD_RE);
    if(m){
      const lv=m[1].length,inner=mdvInline(m[2]);
      out+=`<h${lv} id="${mdvSlug(inner,ctx.seen)}">${inner}</h${lv}>`;i++;continue;
    }
    if(MDV_HR_RE.test(line)){out+='<hr>';i++;continue}
    if(MDV_QUOTE_RE.test(line)){
      const buf=[];
      while(i<lines.length&&lines[i].trim()&&(MDV_QUOTE_RE.test(lines[i])||!mdvStartsBlock(lines,i))){buf.push(lines[i].replace(/^ {0,3}> ?/,''));i++}
      // GitHub-style callouts: > [!NOTE]
      const c=buf[0].match(/^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$/i);
      if(c)buf.shift();
      out+=`<blockquote${c?` class="mdv-callout mdv-${c[1].toLowerCase()}"`:''}>${c?`<div class="mdv-callout-t">${c[1].toUpperCase()}</div>`:''}${mdvBlocks(buf,ctx)}</blockquote>`;
      continue;
    }
    if(mdvIsTableStart(lines,i)){const r=mdvTable(lines,i);out+=r.html;i=r.next;continue}
    if(MDV_LIST_RE.test(line)){const r=mdvList(lines,i,ctx);out+=r.html;i=r.next;continue}
    const buf=[line.trim()];i++;
    let setext=0;
    while(i<lines.length&&lines[i].trim()){
      // setext headings only for a single title line; "---" under prose stays a rule
      if(buf.length===1&&/^ {0,3}=+\s*$/.test(lines[i])){setext=1;i++;break}
      if(buf.length===1&&/^ {0,3}-{2,}\s*$/.test(lines[i])){setext=2;i++;break}
      if(mdvStartsBlock(lines,i))break;
      buf.push(lines[i].trim());i++;
    }
    const inner=mdvInline(buf.join('\n'));
    out+=setext?`<h${setext} id="${mdvSlug(inner,ctx.seen)}">${inner}</h${setext}>`:`<p>${inner}</p>`;
  }
  return out;
}
function mdDoc(text){
  const lines=String(text||'').replace(/^﻿/,'').replace(/\r\n?/g,'\n').replace(/\t/g,'    ').split('\n');
  let front='';
  if(lines[0]&&lines[0].trim()==='---'){
    const end=lines.findIndex((l,k)=>k>0&&/^(---|\.\.\.)\s*$/.test(l));
    if(end>0){
      const rows=lines.slice(1,end).filter(l=>l.trim()).map(l=>{
        const k=l.match(/^([\w .-]+):\s*(.*)$/);
        return k?`<div><dt>${mdvEsc(k[1])}</dt><dd>${mdvEsc(k[2])||'—'}</dd></div>`:`<div><dd>${mdvEsc(l)}</dd></div>`;
      });
      if(rows.length)front=`<dl class="mdv-front">${rows.join('')}</dl>`;
      lines.splice(0,end+1);
    }
  }
  return front+mdvBlocks(lines,{seen:{}});
}

// // ── Reader overlay ──
function mdvSize(n){return n<1024?n+' B':n<1048576?(n/1024).toFixed(1)+' KB':(n/1048576).toFixed(1)+' MB'}
let _mdvClose=null;
async function openDocViewer(taskId,path){
  const data=await api('GET','/api/tasks/'+encodeURIComponent(taskId)+'/doc?path='+encodeURIComponent(path));
  if(!data)return false;
  if(_mdvClose)_mdvClose();
  const authed=isAuthenticated();
  const isMac=/Mac/i.test(navigator.platform||navigator.userAgent||'');
  const box=document.createElement('div');
  box.className='mdv';box.setAttribute('role','dialog');box.setAttribute('aria-modal','true');box.setAttribute('aria-label',data.name);
  box.innerHTML=`<header class="mdv-bar">
      <div class="mdv-title"><strong>📄 ${mdvEsc(data.name)}</strong><span title="${mdvEsc(data.path)}">${mdvEsc(data.path)}</span></div>
      <span class="mdv-meta">${mdvSize(data.size)} · updated ${mdvEsc(fmtTime(data.modified))}</span>
      <button type="button" class="btn btn-s btn-sm" data-act="raw" title="Toggle markdown source">Source</button>
      <button type="button" class="btn btn-s btn-sm" data-act="copy" title="Copy file path">Copy path</button>
      ${authed?`<button type="button" class="btn btn-s btn-sm" data-act="reveal">${isMac?'Finder':'Folder'}</button>`:''}
      <button type="button" class="btn-icon" data-act="close" title="Close (Esc)">✕</button>
    </header>
    <div class="mdv-scroll" tabindex="-1"><div class="mdv-wrap"><nav class="mdv-toc" aria-label="Contents"></nav><article class="mdv-doc"></article></div></div>`;
  const doc=box.querySelector('.mdv-doc'),toc=box.querySelector('.mdv-toc'),scroll=box.querySelector('.mdv-scroll');
  const rendered=data.content.trim()?mdDoc(data.content):'<p class="tp-muted">This file is empty.</p>';
  doc.innerHTML=rendered;
  const heads=[...doc.querySelectorAll('h1,h2,h3')].filter(h=>!h.closest('blockquote,li'));
  if(heads.length>=3){
    const top=Math.min(...heads.map(h=>+h.tagName[1]));
    toc.innerHTML='<div class="mdv-toc-t">Contents</div>'+heads.map(h=>`<a href="#${h.id}" class="mdv-anchor l${+h.tagName[1]-top}">${mdvEsc(h.textContent)}</a>`).join('');
  }else box.classList.add('no-toc');
  let raw=false;
  const close=()=>{box.remove();document.removeEventListener('keydown',onKey,true);_mdvClose=null};
  const onKey=ev=>{if(ev.key==='Escape'){ev.stopPropagation();ev.preventDefault();close()}};
  box.addEventListener('click',async ev=>{
    const a=ev.target.closest('a.mdv-anchor');
    if(a){
      ev.preventDefault();
      const t=doc.querySelector('#'+CSS.escape(a.getAttribute('href').slice(1)));
      if(t)t.scrollIntoView({behavior:'smooth',block:'start'});
      return;
    }
    const act=ev.target.closest('[data-act]')?.dataset.act;
    if(act==='close')close();
    else if(act==='raw'){
      raw=!raw;
      ev.target.closest('button').classList.toggle('on',raw);
      box.classList.toggle('raw',raw);
      doc.innerHTML=raw?`<pre class="mdv-raw"><code>${mdvEsc(data.content)}</code></pre>`:rendered;
      scroll.scrollTop=0;
    }
    else if(act==='copy'){
      try{await navigator.clipboard.writeText(data.path);toast('Path copied','ok')}catch(e){toast('Could not copy path','err')}
    }
    else if(act==='reveal'){
      const r=await api('POST','/api/tasks/'+encodeURIComponent(taskId)+'/media/reveal',{path});
      if(r)toast((isMac?'Opened in Finder: ':'Opened folder: ')+data.name,'ok');
    }
  });
  document.addEventListener('keydown',onKey,true);
  _mdvClose=close;
  document.body.appendChild(box);
  scroll.focus({preventScroll:true});
  return true;
}
