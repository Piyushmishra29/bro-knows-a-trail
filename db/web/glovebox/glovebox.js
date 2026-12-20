// Glovebox: the downloads page. Everything comes from files.json; adding a PDF means adding one entry
// (db/glovebox_add.py does that, with the cover and page count).
(function(){
  const KINDS=[
    {id:'trail',name:'Trail guides',one:'Trail guide',hint:'Route, climb, water and camps on one sheet'},
    {id:'wildlife',name:'Wildlife editions',one:'Wildlife edition',hint:'Reserves, species and the best months'},
    {id:'surf',name:'Surf editions',one:'Surf edition',hint:'Breaks, tides, swell and seasons'},
    {id:'offroad',name:'4x4 roadbooks',one:'4x4 roadbook',hint:'Tracks, fuel stops and river crossings'},
    {id:'camp',name:'Campsites',one:'Campsite guide',hint:'Where to pitch, water and access'},
    {id:'poster',name:'Map posters',one:'Map poster',hint:'A3 and A2 prints for the wall'}];
  const K=Object.fromEntries(KINDS.map(k=>[k.id,k]));
  const $=s=>document.querySelector(s);
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt=n=>Number(n).toLocaleString('en-IN');
  const mb=b=>b>=1048576?(b/1048576).toFixed(b>=10485760?0:1)+' MB':Math.max(1,Math.round(b/1024))+' KB';
  const DL='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11m0 0-4.5-4.5M12 15l4.5-4.5M5 19h14"/></svg>';
  const CH=d=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d?'m9 5 7 7-7 7':'m15 5-7 7 7 7'}"/></svg>`;
  const st={kind:'',q:'',country:'',sort:'new'};
  let all=[];

  $('#theme').onclick=()=>{const t=document.documentElement.dataset.theme==='dark'?'light':'dark';document.documentElement.dataset.theme=t;try{localStorage.setItem('bkat.theme',t)}catch(e){}};

  function readHash(){const p=new URLSearchParams(location.hash.slice(1));st.kind=K[p.get('kind')]?p.get('kind'):'';st.q=p.get('q')||'';st.country=p.get('country')||'';st.sort=p.get('sort')||'new'}
  function writeHash(){const p=new URLSearchParams();if(st.kind)p.set('kind',st.kind);if(st.q)p.set('q',st.q);if(st.country)p.set('country',st.country);if(st.sort!=='new')p.set('sort',st.sort);const h=p.toString();history.replaceState(null,'',h?'#'+h:location.pathname)}

  const newest=(a,b)=>String(b.added||'').localeCompare(String(a.added||''));
  function filtered(){
    const q=st.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    let v=all.filter(f=>(!st.kind||f.kind===st.kind)&&(!st.country||f.country===st.country)&&q.every(w=>f._h.includes(w)));
    if(st.sort==='az')v.sort((a,b)=>a.title.localeCompare(b.title));else if(st.sort==='pages')v.sort((a,b)=>(b.pages||0)-(a.pages||0));else v.sort(newest);
    return v;
  }

  function book(f){
    const k=K[f.kind]||{one:'Guide'},href=esc(f.file);
    return `<article class="book" style="--k:var(--${esc(f.kind)})">
      <a class="cover" href="${href}" download aria-label="Download ${esc(f.title)}, ${esc(k.one)}, PDF">${f.cover?`<img src="${esc(f.cover)}" alt="" loading="lazy" width="600" height="800">`:''}<span class="get">${DL}</span></a>
      <span class="tag">${esc(k.one)}</span>
      <h3><a href="${href}" download>${esc(f.title)}</a></h3>
      <p class="where">${esc([f.region,f.country].filter(Boolean).join(', '))}</p>
      <p class="meta">${[f.pages?`${fmt(f.pages)} ${f.pages===1?'page':'pages'}`:'',f.paper||'',f.bytes?mb(f.bytes):''].filter(Boolean).join(' · ')}</p>
    </article>`;
  }

  function hero(){
    const f=all.slice().sort(newest)[0];
    const pages=all.reduce((s,x)=>s+(x.pages||0),0),cs=new Set(all.map(x=>x.country).filter(Boolean)).size;
    const stats=all.length?`<dl class="hero-stats"><div><dt>free downloads</dt><dd>${fmt(all.length)}</dd></div><div><dt>pages to print</dt><dd>${fmt(pages)}</dd></div><div><dt>${cs===1?'country':'countries'}</dt><dd>${fmt(cs)}</dd></div></dl>`:'';
    if(!f){
      $('#hero').innerHTML=`<div class="hero-bg" style="background-image:url('../photos/hero.jpg')"></div><div class="hero-in"><div>
        <p class="kick"><i></i>Glovebox by Bro Knows A Spot</p>
        <h1>Free guides to print and take with you.</h1>
        <p class="sub">Trail guides, wildlife and surf editions, 4x4 roadbooks, campsite guides and map posters. The first ones are being laid out now.</p>
        <div class="cta" style="margin-top:1.6rem"><a class="btn solid" href="https://trails.broknowsaspot.online/">Explore the trail map</a></div></div></div>`;
      return;
    }
    const k=K[f.kind]||{one:'Guide'},href=esc(f.file);
    $('#hero').style.setProperty('--k',`var(--${f.kind})`);
    $('#hero').innerHTML=`<div class="hero-bg" style="background-image:url('${esc(f.cover||'../photos/hero.jpg')}')"></div><div class="hero-in"><div>
      <p class="kick"><i></i>New in the glovebox · ${esc(k.one)}</p>
      <h1>${esc(f.title)}</h1>
      ${f.blurb?`<p class="sub">${esc(f.blurb)}</p>`:''}
      <p class="meta">${f.region||f.country?`<span><b>${esc([f.region,f.country].filter(Boolean).join(', '))}</b></span>`:''}${f.pages?`<span>${fmt(f.pages)} pages</span>`:''}${f.paper?`<span>${esc(f.paper)}</span>`:''}${f.bytes?`<span>${mb(f.bytes)} PDF</span>`:''}</p>
      <div class="cta"><a class="btn solid" href="${href}" download>${DL}Download free</a>${f.url?`<a class="btn line" href="${esc(f.url)}">See it on the map</a>`:''}</div>
      ${stats}</div>
      <a class="hero-cover" href="${href}" download aria-label="Download ${esc(f.title)}">${f.cover?`<img src="${esc(f.cover)}" alt="Cover of ${esc(f.title)}">`:''}</a></div>`;
  }

  function kinds(){
    const n=k=>all.filter(f=>!k||f.kind===k).length;
    $('#kinds').innerHTML=[{id:'',name:'Everything'}].concat(KINDS).map(k=>`<button type="button" aria-pressed="${st.kind===k.id}" data-k="${k.id}" style="--k:var(--${k.id||'ink'})">${k.id?'<i></i>':''}${esc(k.name)}${all.length?` <small>${fmt(n(k.id))}</small>`:''}</button>`).join('');
    $('#kinds').querySelectorAll('button').forEach(b=>b.onclick=()=>{st.kind=b.dataset.k;draw();$('#kinds').scrollIntoView({block:'start',behavior:'smooth'})});
  }

  function shelves(){
    const have=KINDS.filter(k=>all.some(f=>f.kind===k.id)),later=KINDS.filter(k=>!all.some(f=>f.kind===k.id));
    let h=have.map(k=>{const items=all.filter(f=>f.kind===k.id).sort(newest);
      return `<section class="shelf" style="--k:var(--${k.id})" aria-labelledby="sh-${k.id}"><div class="shelf-h"><h2 id="sh-${k.id}">${esc(k.name)}</h2><p>${esc(k.hint)}</p>${items.length>4?`<button type="button" class="all" data-k="${k.id}">See all ${fmt(items.length)}</button>`:''}</div>
        <div class="rail-wrap"><button type="button" class="arrow l" aria-label="Scroll back">${CH(0)}</button><div class="rail">${items.map(book).join('')}</div><button type="button" class="arrow r" aria-label="Scroll on">${CH(1)}</button></div></section>`}).join('');
    if(later.length)h+=`<section class="shelf" aria-labelledby="sh-soon"><div class="shelf-h"><h2 id="sh-soon" style="--k:var(--dim)">${have.length?'On the way':'Coming to the glovebox'}</h2><p>Being laid out now, free like everything here.</p></div>
      <div class="soon">${later.map(k=>`<div class="book" style="--k:var(--${k.id})"><div class="cover"><em>Soon</em><b>${esc(k.name)}</b><small>${esc(k.hint)}</small></div></div>`).join('')}</div></section>`;
    $('#shelves').innerHTML=h;
    $('#shelves').querySelectorAll('.all').forEach(b=>b.onclick=()=>{st.kind=b.dataset.k;draw();$('#kinds').scrollIntoView({block:'start',behavior:'smooth'})});
    $('#shelves').querySelectorAll('.rail-wrap').forEach(w=>{const r=w.querySelector('.rail'),l=w.querySelector('.arrow.l'),rt=w.querySelector('.arrow.r');
      const upd=()=>{l.hidden=r.scrollLeft<8;rt.hidden=r.scrollLeft+r.clientWidth>=r.scrollWidth-8};
      l.onclick=()=>r.scrollBy({left:-r.clientWidth*.8,behavior:'smooth'});rt.onclick=()=>r.scrollBy({left:r.clientWidth*.8,behavior:'smooth'});
      r.addEventListener('scroll',upd,{passive:true});upd();});
  }

  function results(){
    const v=filtered(),k=K[st.kind];
    const cs=[...new Set(all.filter(f=>!st.kind||f.kind===st.kind).map(f=>f.country).filter(Boolean))].sort();
    const title=st.q?`Results for “${esc(st.q)}”`:esc(k?k.name:'Everything');
    $('#shelves').innerHTML=`<section class="results" style="--k:var(--${st.kind||'ink'})"><div class="results-h"><h2>${title}</h2>
      ${cs.length>1?`<label><span class="vh">Country</span><select id="country"><option value="">Every country</option>${cs.map(c=>`<option${c===st.country?' selected':''}>${esc(c)}</option>`).join('')}</select></label>`:''}
      <label><span class="vh">Sort</span><select id="sort"><option value="new">Newest first</option><option value="az"${st.sort==='az'?' selected':''}>A to Z</option><option value="pages"${st.sort==='pages'?' selected':''}>Most pages</option></select></label></div>
      ${v.length?`<div class="grid">${v.map(book).join('')}</div>`:`<p class="none">${k&&!all.some(f=>f.kind===k.id)?`${esc(k.name)} are on the way. They'll appear here as free PDFs as soon as they're ready.`:'Nothing matches that. Try a shorter search or another country.'}</p>`}</section>`;
    const c=$('#country');if(c)c.onchange=e=>{st.country=e.target.value;draw()};
    $('#sort').onchange=e=>{st.sort=e.target.value;draw()};
  }

  function draw(){writeHash();kinds();(st.kind||st.q||st.country)?results():shelves()}

  function ld(){
    if(!all.length)return;
    const s=document.createElement('script');s.type='application/ld+json';
    s.textContent=JSON.stringify({'@context':'https://schema.org','@type':'ItemList',name:'Glovebox downloads',itemListElement:all.slice(0,100).map((f,i)=>({'@type':'ListItem',position:i+1,item:{'@type':'DigitalDocument',name:f.title,encodingFormat:'application/pdf',url:new URL(f.file,location.href).href,isAccessibleForFree:true,...(f.cover?{image:new URL(f.cover,location.href).href}:{})}}))});
    document.head.appendChild(s);
  }

  readHash();$('#q').value=st.q;
  let t;$('#q').oninput=e=>{clearTimeout(t);t=setTimeout(()=>{st.q=e.target.value;draw()},140)};
  fetch('files.json',{cache:'no-cache'}).then(r=>r.ok?r.json():[]).catch(()=>[]).then(list=>{
    all=(Array.isArray(list)?list:[]).filter(f=>f&&f.title&&f.file).map(f=>({...f,_h:[f.title,f.region,f.country,f.blurb,(f.tags||[]).join(' '),K[f.kind]?.one].join(' ').toLowerCase()}));
    hero();draw();ld();
  });
})();
