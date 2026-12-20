// Glovebox: the downloads page. Everything comes from files.json; adding a PDF means adding one entry
// (db/glovebox_add.py does that, with the cover and page count).
(function(){
  const KINDS=[
    {id:'trail',name:'Trail guides',one:'Trail guide',hint:'Route, profile, water and camps'},
    {id:'wildlife',name:'Wildlife editions',one:'Wildlife edition',hint:'Reserves, species and seasons'},
    {id:'surf',name:'Surf editions',one:'Surf edition',hint:'Breaks, tides and best months'},
    {id:'offroad',name:'4x4 roadbooks',one:'4x4 roadbook',hint:'Tracks, fuel and river crossings'},
    {id:'camp',name:'Campsites',one:'Campsite guide',hint:'Where to pitch, water and access'},
    {id:'poster',name:'Map posters',one:'Map poster',hint:'A3 and A2 prints for the wall'}];
  const K=Object.fromEntries(KINDS.map(k=>[k.id,k]));
  const $=s=>document.querySelector(s);
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt=n=>Number(n).toLocaleString('en-IN');
  const mb=b=>b>=1048576?(b/1048576).toFixed(b>=10485760?0:1)+' MB':Math.max(1,Math.round(b/1024))+' KB';
  const DL='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11m0 0-4.5-4.5M12 15l4.5-4.5M5 19h14"/></svg>';
  const st={kind:'',q:'',country:'',sort:'new'};
  let all=[];

  // the theme switch shares its setting with the other sites
  $('#theme').onclick=()=>{const t=document.documentElement.dataset.theme==='dark'?'light':'dark';document.documentElement.dataset.theme=t;try{localStorage.setItem('bkat.theme',t)}catch(e){}};

  // keep the filters in the address so a filtered view can be shared
  function readHash(){const p=new URLSearchParams(location.hash.slice(1));st.kind=K[p.get('kind')]?p.get('kind'):'';st.q=p.get('q')||'';st.country=p.get('country')||'';st.sort=p.get('sort')||'new'}
  function writeHash(){const p=new URLSearchParams();if(st.kind)p.set('kind',st.kind);if(st.q)p.set('q',st.q);if(st.country)p.set('country',st.country);if(st.sort!=='new')p.set('sort',st.sort);const h=p.toString();history.replaceState(null,'',h?'#'+h:location.pathname)}

  function hay(f){return [f.title,f.region,f.country,f.blurb,(f.tags||[]).join(' '),K[f.kind]?.one].join(' ').toLowerCase()}
  function view(){
    const q=st.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    let v=all.filter(f=>(!st.kind||f.kind===st.kind)&&(!st.country||f.country===st.country)&&q.every(w=>f._h.includes(w)));
    if(st.sort==='az')v.sort((a,b)=>a.title.localeCompare(b.title));
    else if(st.sort==='pages')v.sort((a,b)=>(b.pages||0)-(a.pages||0));
    else v.sort((a,b)=>String(b.added||'').localeCompare(String(a.added||'')));
    return v;
  }

  function drawKinds(){
    const n=k=>all.filter(f=>!k||f.kind===k).length;
    $('#kinds').innerHTML=[{id:'',name:'Everything'}].concat(KINDS).map(k=>`<button type="button" role="tab" aria-selected="${st.kind===k.id}" data-k="${k.id}" style="--k:var(--${k.id||'ink'})">${k.id?'<i></i>':''}${esc(k.name)} <small>${fmt(n(k.id))}</small></button>`).join('');
    $('#kinds').querySelectorAll('button').forEach(b=>b.onclick=()=>{st.kind=b.dataset.k;drawKinds();draw()});
  }

  function card(f){
    const k=K[f.kind]||{one:'Guide'};
    const href=esc(f.file);
    return `<article class="item" style="--k:var(--${esc(f.kind)})">
      <a class="cover" href="${href}" download aria-label="Download ${esc(f.title)} (PDF)">${f.cover?`<img src="${esc(f.cover)}" alt="" loading="lazy" width="600" height="800">`:''}<span class="kind">${esc(k.one)}</span></a>
      <h3><a href="${href}" download>${esc(f.title)}</a></h3>
      <p class="where">${esc([f.region,f.country].filter(Boolean).join(', '))}</p>
      ${f.blurb?`<p class="blurb">${esc(f.blurb)}</p>`:''}
      <p class="meta">${f.pages?`<span>${fmt(f.pages)} ${f.pages===1?'page':'pages'}</span>`:''}${f.paper?`<span>${esc(f.paper)}</span>`:''}${f.bytes?`<span>${mb(f.bytes)}</span>`:''}</p>
      <div class="acts"><a class="dl" href="${href}" download>${DL}Download PDF</a>${f.url?`<a class="live" href="${esc(f.url)}">Live page</a>`:''}</div>
    </article>`;
  }

  function empty(){
    const k=K[st.kind];
    if(!all.length||(k&&!all.some(f=>f.kind===k.id)))
      return `<div class="empty"><h3>${k?`${esc(k.name)} are on the way.`:'The first guides are on the way.'}</h3><p>${k?`We're laying out the first ${esc(k.name.toLowerCase())} now. They'll appear here as free PDFs as soon as they're ready.`:"We're laying out the first trail guides now. Wildlife and surf editions, 4x4 roadbooks, campsite guides and map posters follow. Everything here is a free PDF."}</p>
      <div class="soon">${KINDS.filter(x=>!k||x.id===k.id).map(x=>`<div style="--k:var(--${x.id})"><b>${esc(x.name)}</b><small>${esc(x.hint)}</small></div>`).join('')}</div></div>`;
    return `<div class="empty"><h3>Nothing matches that.</h3><p>Try a shorter search, or pick "Every country".</p></div>`;
  }

  function draw(){
    writeHash();
    const v=view();
    $('#count').textContent=all.length?`${fmt(v.length)} of ${fmt(all.length)} downloads`:'';
    $('#grid').innerHTML=v.length?v.map(card).join(''):empty();
  }

  function hero(){
    const pages=all.reduce((s,f)=>s+(f.pages||0),0),places=new Set(all.map(f=>f.country).filter(Boolean)).size;
    $('#tally').innerHTML=all.length?`<div><dt>free downloads</dt><dd>${fmt(all.length)}</dd></div><div><dt>printable pages</dt><dd>${fmt(pages)}</dd></div><div><dt>${places===1?'country':'countries'}</dt><dd>${fmt(places)}</dd></div>`:'';
    const covers=all.filter(f=>f.cover).slice(0,3);
    $('#stack').innerHTML=[0,1,2].map(i=>covers[i]?`<div class="sheet s${i}" style="background-image:url('${esc(covers[i].cover)}')"><span>${esc(covers[i].title)}</span></div>`:`<div class="sheet s${i} blank"><span>${esc(['Trail guide','Wildlife edition','Surf edition'][i])}</span></div>`).join('');
  }

  function ld(){
    if(!all.length)return;
    const s=document.createElement('script');s.type='application/ld+json';
    s.textContent=JSON.stringify({'@context':'https://schema.org','@type':'ItemList',name:'Glovebox downloads',itemListElement:all.slice(0,100).map((f,i)=>({'@type':'ListItem',position:i+1,item:{'@type':'DigitalDocument',name:f.title,encodingFormat:'application/pdf',url:new URL(f.file,location.href).href,isAccessibleForFree:true,...(f.cover?{image:new URL(f.cover,location.href).href}:{})}}))});
    document.head.appendChild(s);
  }

  readHash();
  $('#q').value=st.q;$('#sort').value=st.sort;
  let t;$('#q').oninput=e=>{clearTimeout(t);t=setTimeout(()=>{st.q=e.target.value;draw()},120)};
  $('#country').onchange=e=>{st.country=e.target.value;draw()};
  $('#sort').onchange=e=>{st.sort=e.target.value;draw()};

  fetch('files.json',{cache:'no-cache'}).then(r=>r.ok?r.json():[]).catch(()=>[]).then(list=>{
    all=(Array.isArray(list)?list:[]).filter(f=>f&&f.title&&f.file).map(f=>({...f,_h:hay(f)}));
    const cs=[...new Set(all.map(f=>f.country).filter(Boolean))].sort();
    $('#country').insertAdjacentHTML('beforeend',cs.map(c=>`<option>${esc(c)}</option>`).join(''));
    $('#country').value=cs.includes(st.country)?st.country:'';st.country=$('#country').value;
    $('#country').closest('.pick').hidden=cs.length<2;
    hero();drawKinds();draw();ld();
  });
})();
