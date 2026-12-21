// Glovebox: the library. Everything comes from files.json; adding a PDF means adding one entry
// (db/glovebox_add.py does that, with the cover and page count). Books are shelved by series.
(function(){
  const KINDS=[
    {id:'trail',one:'Trail guide'},
    {id:'wildlife',one:'Wildlife edition',name:'Wildlife editions'},
    {id:'surf',one:'Surf edition',name:'Surf editions'},
    {id:'offroad',one:'4x4 roadbook',name:'4x4 roadbooks'},
    {id:'camp',one:'Campsite guide',name:'Campsite guides'},
    {id:'poster',one:'Map poster',name:'Map posters'}];
  const K=Object.fromEntries(KINDS.map(k=>[k.id,k]));
  const tag=f=>(f.tags||[])[0]||'';
  // the bookcases, in the order they stand in the room
  const CASES=[
    {id:'states',name:'India, state by state',hint:'One issue for every state and territory, from Kashmir to the Andamans.',m:f=>f.kind==='trail'&&tag(f)==='State issue',az:1},
    {id:'high',name:'High altitude',hint:'The big Himalayan treks: passes, lakes and peaks above 4,000 m.',m:f=>f.kind==='trail'&&tag(f)==='High Altitude'},
    {id:'city',name:'Weekends from the city',hint:'Hikes within a long drive of Delhi, Mumbai, Pune and Bengaluru.',m:f=>f.kind==='trail'&&tag(f)==='From the City'},
    {id:'regional',name:'Regions of India',hint:'Closer looks at the Ghats, the Deccan and the hill ranges.',m:f=>f.kind==='trail'&&tag(f)==='Regional'},
    {id:'nepal',name:'Nepal',hint:'Everest, Annapurna, Manaslu, Mustang and the far west.',m:f=>f.kind==='trail'&&f.country==='Nepal'},
    {id:'asia',name:'Across Asia',hint:'Sri Lanka to Kyrgyzstan, Japan to Indonesia.',m:f=>f.kind==='trail'&&f.country&&f.country!=='India'&&f.country!=='Nepal'},
    {id:'trail',name:'More trail guides',hint:'',m:f=>f.kind==='trail'},
    ...KINDS.filter(k=>k.id!=='trail').map(k=>({id:k.id,name:k.name,hint:'',m:f=>f.kind===k.id}))];
  const SOON=[
    {k:'wildlife',t:'Wildlife editions'},{k:'surf',t:'Surf editions'},{k:'offroad',t:'4x4 roadbooks'},{k:'camp',t:'Campsite guides'},{k:'poster',t:'Map posters'}];
  const $=s=>document.querySelector(s);
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt=n=>Number(n).toLocaleString('en-IN');
  const mb=b=>b>=1048576?(b/1048576).toFixed(b>=10485760?0:1)+' MB':Math.max(1,Math.round(b/1024))+' KB';
  const DL='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11m0 0-4.5-4.5M12 15l4.5-4.5M5 19h14"/></svg>';
  const st={q:'',b:'',shelf:''};
  let all=[],cases=[];

  $('#theme').onclick=()=>{const t=document.documentElement.dataset.theme==='dark'?'light':'dark';document.documentElement.dataset.theme=t;try{localStorage.setItem('bkat.theme',t)}catch(e){}};

  function readHash(){const p=new URLSearchParams(location.hash.slice(1));st.q=p.get('q')||'';st.b=p.get('b')||''}
  function writeHash(){const p=new URLSearchParams();if(st.q)p.set('q',st.q);if(st.b)p.set('b',st.b);const h=p.toString();history.replaceState(null,'',h?'#'+h:location.pathname)}

  function shelve(){
    const left=new Set(all);
    cases=CASES.map(c=>{const items=[...left].filter(c.m);items.forEach(f=>left.delete(f));if(c.az)items.sort((a,b)=>a.title.localeCompare(b.title));return {...c,items}}).filter(c=>c.items.length);
    cases.forEach(c=>c.items.forEach(f=>f._case=c));
  }

  function head(){
    const pages=all.reduce((s,x)=>s+(x.pages||0),0),cs=new Set(all.map(x=>x.country).filter(Boolean)).size;
    $('#hero').innerHTML=`<div><h1>The library.</h1>
      <p>${all.length?`${fmt(all.length)} free guides to print, shelved by where they take you. Tap a cover for the details, then download the PDF.`:'Free guides to print and take with you. The first ones are being shelved now.'}</p></div>
      ${all.length?`<dl class="lib-stats"><div><dt>guides</dt><dd>${fmt(all.length)}</dd></div><div><dt>pages to print</dt><dd>${fmt(pages)}</dd></div><div><dt>${cs===1?'country':'countries'}</dt><dd>${fmt(cs)}</dd></div></dl>`:''}`;
  }

  function chips(){
    $('#kinds').innerHTML=[{id:'',name:'All shelves',items:all}].concat(cases).map(c=>`<button type="button" data-c="${c.id}" aria-pressed="${st.shelf===c.id}">${esc(c.name)}<small>${fmt(c.items.length)}</small></button>`).join('');
    $('#kinds').querySelectorAll('button').forEach(b=>b.onclick=()=>{
      st.shelf=b.dataset.c;$('#kinds').querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));
      const t=st.shelf?document.getElementById('case-'+st.shelf):$('#hero');if(t)t.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth',block:'start'})});
  }

  const vol=f=>`<div class="vol"><button type="button" class="cov" data-id="${esc(f.id)}" aria-label="${esc(f.title)}: details and download">${f.cover?`<img src="${esc(f.cover)}" alt="" loading="lazy" decoding="async" width="600" height="800">`:''}</button><span class="plank" aria-hidden="true"></span><p class="lbl">${esc(f.title.replace(/ trail guide$/,''))}${f.pages?`<small>${fmt(f.pages)} pages</small>`:''}</p></div>`;

  function library(){
    const q=st.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const hit=f=>q.every(w=>f._h.includes(w));
    let h=cases.map(c=>{const v=c.items.filter(hit);if(!v.length)return '';
      return `<section class="case" id="case-${c.id}" aria-labelledby="ch-${c.id}"><div class="case-h"><h2 id="ch-${c.id}">${esc(c.name)}</h2><span>${fmt(v.length)}${v.length!==c.items.length?` of ${fmt(c.items.length)}`:''} ${c.items.length===1?'book':'books'}</span>${c.hint?`<p>${esc(c.hint)}</p>`:''}</div>
        <div class="bay"><div class="row">${v.map(vol).join('')}</div></div></section>`}).join('');
    if(!h&&q.length)h=`<p class="none">No guide matches “${esc(st.q)}”. Try a state, a country or a peak.</p>`;
    const soon=SOON.filter(s=>!all.some(f=>f.kind===s.k));
    if(soon.length&&!q.length)h+=`<section class="case" aria-labelledby="ch-soon"><div class="case-h"><h2 id="ch-soon">On the way</h2><p>Being laid out now, free like everything here.</p></div>
      <div class="bay"><div class="row soonrow">${soon.map(s=>`<div class="vol" style="--k:var(--${s.k})"><div class="cov"><em>SOON</em><b>${esc(s.t)}</b></div><span class="plank" aria-hidden="true"></span><p class="lbl">${esc(s.t)}</p></div>`).join('')}</div></div></section>`;
    $('#shelves').innerHTML=h;fill();
  }

  // pad each shelf's last row with empty slots so the plank runs the full width
  function fill(){
    document.querySelectorAll('#shelves .row').forEach(r=>{
      r.querySelectorAll('.fill').forEach(x=>x.remove());
      const cols=getComputedStyle(r).gridTemplateColumns.split(' ').length,n=r.children.length,rem=(cols-n%cols)%cols;
      r.insertAdjacentHTML('beforeend','<div class="vol fill" aria-hidden="true"><span class="cov"></span><span class="plank"></span></div>'.repeat(rem));
    });
  }
  let rz;addEventListener('resize',()=>{clearTimeout(rz);rz=setTimeout(fill,120)});

  function open(id,push){
    const f=all.find(x=>x.id===id),d=$('#sheet');if(!f){st.b='';writeHash();return}
    const k=K[f.kind]||{one:'Guide'},href=esc(f.file);
    d.innerHTML=`<div class="sheet-in">${f.cover?`<img src="${esc(f.cover)}" alt="Cover of ${esc(f.title)}">`:'<span></span>'}<div>
      <p class="shelf-of">${esc(k.one)}${f._case?` · ${esc(f._case.name)}`:''}</p>
      <h2 id="sheet-h">${esc(f.title)}</h2>
      ${f.blurb?`<p class="blurb">${esc(f.blurb)}</p>`:''}
      <dl>${f.region||f.country?`<dt>Where</dt><dd>${esc([f.region,f.country].filter((x,i,a)=>x&&a.indexOf(x)===i).join(', '))}</dd>`:''}${f.pages?`<dt>Pages</dt><dd>${fmt(f.pages)}</dd>`:''}${f.paper?`<dt>Paper</dt><dd>${esc(f.paper)}, print at 100%</dd>`:''}${f.bytes?`<dt>File</dt><dd>${mb(f.bytes)} PDF</dd>`:''}</dl>
      <div class="acts"><a class="btn solid" href="${href}" download>${DL}Download free</a><a class="btn line" href="${href}" target="_blank" rel="noopener">Read online</a>${f.url?`<a class="btn line" href="${esc(f.url)}">Trail map</a>`:''}</div></div></div>
      <button type="button" class="x" aria-label="Close">×</button>`;
    d.querySelector('.x').onclick=()=>d.close();
    if(!d.open)d.showModal();
    st.b=id;writeHash();
  }

  $('#sheet').addEventListener('close',()=>{st.b='';writeHash()});
  $('#sheet').addEventListener('click',e=>{if(e.target===e.currentTarget)e.currentTarget.close()});
  $('#shelves').addEventListener('click',e=>{const b=e.target.closest('button.cov');if(b)open(b.dataset.id)});

  function ld(){
    if(!all.length)return;
    const s=document.createElement('script');s.type='application/ld+json';
    s.textContent=JSON.stringify({'@context':'https://schema.org','@type':'ItemList',name:'Glovebox library',itemListElement:all.slice(0,100).map((f,i)=>({'@type':'ListItem',position:i+1,item:{'@type':'DigitalDocument',name:f.title,encodingFormat:'application/pdf',url:new URL(f.file,location.href).href,isAccessibleForFree:true,...(f.cover?{image:new URL(f.cover,location.href).href}:{})}}))});
    document.head.appendChild(s);
  }

  readHash();$('#q').value=st.q;
  let t;$('#q').oninput=e=>{clearTimeout(t);t=setTimeout(()=>{st.q=e.target.value;writeHash();library()},140)};
  fetch('files.json',{cache:'no-cache'}).then(r=>r.ok?r.json():[]).catch(()=>[]).then(list=>{
    all=(Array.isArray(list)?list:[]).filter(f=>f&&f.title&&f.file).map(f=>({...f,_h:[f.title,f.region,f.country,f.blurb,(f.tags||[]).join(' '),K[f.kind]?.one].join(' ').toLowerCase()}));
    shelve();head();chips();library();ld();
    if(st.b)open(st.b);
  });
})();
