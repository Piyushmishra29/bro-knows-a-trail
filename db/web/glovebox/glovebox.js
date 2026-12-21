// Glovebox: a streaming-style library of free printable guides. Everything comes from files.json
// (db/glovebox_add.py adds an entry with its cover and page count). Books are shelved by series.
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
  const CASES=[
    {id:'states',name:'India, state by state',hint:'One issue for every state and territory',m:f=>f.kind==='trail'&&tag(f)==='State issue',az:1},
    {id:'high',name:'High altitude',hint:'Passes, lakes and peaks above 4,000 m',m:f=>f.kind==='trail'&&tag(f)==='High Altitude'},
    {id:'nepal',name:'Nepal',hint:'Everest, Annapurna, Mustang and the far west',m:f=>f.kind==='trail'&&f.country==='Nepal'},
    {id:'city',name:'Weekends from the city',hint:'Delhi, Mumbai, Pune and Bengaluru',m:f=>f.kind==='trail'&&tag(f)==='From the City'},
    {id:'asia',name:'Across Asia',hint:'Sri Lanka to Kyrgyzstan, Japan to Indonesia',m:f=>f.kind==='trail'&&f.country&&f.country!=='India'&&f.country!=='Nepal'},
    {id:'regional',name:'Regions of India',hint:'The Ghats, the Deccan and the hill ranges',m:f=>f.kind==='trail'&&tag(f)==='Regional'},
    {id:'trail',name:'More trail guides',hint:'',m:f=>f.kind==='trail'},
    ...KINDS.filter(k=>k.id!=='trail').map(k=>({id:k.id,name:k.name,hint:'',m:f=>f.kind===k.id}))];
  // spotlight picks, in order; anything missing is skipped
  const PICKS=['high-ladakh','nepal-everest','jammu-and-kashmir','sri-lanka','japan-alps','nepal-mustang','karnataka','georgia-svaneti'];
  const SOON=[{k:'wildlife',t:'Wildlife editions'},{k:'surf',t:'Surf editions'},{k:'offroad',t:'4x4 roadbooks'},{k:'camp',t:'Campsite guides'},{k:'poster',t:'Map posters'}];
  const $=s=>document.querySelector(s);
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt=n=>Number(n).toLocaleString('en-IN');
  const mb=b=>b>=1048576?(b/1048576).toFixed(b>=10485760?0:1)+' MB':Math.max(1,Math.round(b/1024))+' KB';
  const DL='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11m0 0-4.5-4.5M12 15l4.5-4.5M5 19h14"/></svg>';
  const INFO='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/></svg>';
  const CH=d=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d?'m9 5 7 7-7 7':'m15 5-7 7 7 7'}"/></svg>`;
  const short=t=>t.replace(/ trail guide$/,'');
  const where=f=>[f.region,f.country].filter((x,i,a)=>x&&a.indexOf(x)===i).join(', ');
  const st={q:'',b:'',shelf:''};
  let all=[],cases=[],picks=[],spot=0;

  // day/night: header button and the one in the menu
  const themeLabel=()=>{const l=$('#m-theme span');if(l)l.textContent=document.documentElement.dataset.theme==='dark'?'Switch to day mode':'Switch to night mode'};
  const flip=()=>{const t=document.documentElement.dataset.theme==='dark'?'light':'dark';document.documentElement.dataset.theme=t;try{localStorage.setItem('bkat.theme',t)}catch(e){}themeLabel()};
  $('#theme').onclick=flip;$('#m-theme').onclick=flip;themeLabel();

  // header: its real height drives the sticky shelf bar; a hairline once the page scrolls
  const top=$('#top'),root=document.documentElement;
  const hh=()=>root.style.setProperty('--hh',top.offsetHeight+'px');
  if(window.ResizeObserver)new ResizeObserver(hh).observe(top);hh();
  const stuck=()=>top.classList.toggle('stuck',scrollY>8);addEventListener('scroll',stuck,{passive:true});stuck();
  // "/" jumps to search
  addEventListener('keydown',e=>{if(e.key==='/'&&!e.metaKey&&!e.ctrlKey&&!/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)&&!document.querySelector('dialog[open]')){e.preventDefault();$('#q').focus()}});

  // menu
  const menu=$('#menu'),burger=$('#burger');
  const shut=()=>{if(menu.open)menu.close()};
  burger.onclick=()=>{menuList();menu.showModal();burger.setAttribute('aria-expanded','true')};
  menu.addEventListener('close',()=>{burger.setAttribute('aria-expanded','false');burger.focus({preventScroll:true})});
  $('#menu-x').onclick=shut;
  menu.addEventListener('click',e=>{if(e.target===menu||e.target.closest('[data-close],[data-c]'))shut()});
  function menuList(){$('#m-shelf-list').innerHTML=[{id:'',name:'Home',items:all}].concat(cases).map(c=>`<li><button type="button" data-c="${c.id}" aria-current="${st.shelf===c.id&&!st.q}">${esc(c.name)}<small>${fmt(c.items.length)}</small></button></li>`).join('')}
  function footer(){
    $('#f-shelf-list').innerHTML=cases.map(c=>`<li><button type="button" data-c="${c.id}">${esc(c.name)}<small>${fmt(c.items.length)}</small></button></li>`).join('');
    const pages=all.reduce((n,f)=>n+(+f.pages||0),0),lands=new Set(all.map(f=>f.country).filter(Boolean)).size;
    $('#fstats').innerHTML=[[fmt(all.length),'free guides'],[fmt(pages),'pages to print'],[fmt(lands),lands===1?'country':'countries']].map(([v,k])=>`<div><dt>${k}</dt><dd>${v}</dd></div>`).join('');
  }

  function readHash(){const p=new URLSearchParams(location.hash.slice(1));st.q=p.get('q')||'';st.b=p.get('b')||'';st.shelf=p.get('shelf')||''}
  function writeHash(){const p=new URLSearchParams();if(st.shelf)p.set('shelf',st.shelf);if(st.q)p.set('q',st.q);if(st.b)p.set('b',st.b);const h=p.toString();history.replaceState(null,'',h?'#'+h:location.pathname)}

  function shelve(){
    const left=new Set(all);
    cases=CASES.map(c=>{const items=[...left].filter(c.m);items.forEach(f=>left.delete(f));if(c.az)items.sort((a,b)=>a.title.localeCompare(b.title));return {...c,items}}).filter(c=>c.items.length);
    cases.forEach(c=>c.items.forEach(f=>f._case=c));
    picks=PICKS.map(id=>all.find(f=>f.id===id)).filter(Boolean);
    if(!picks.length)picks=all.slice(0,6);
  }

  function hero(){
    const f=picks[spot];
    if(!f){$('#hero').innerHTML=`<div class="spot-bg" style="background-image:url('../photos/hero.jpg')"></div><div class="spot-in pad"><div><h1>Free guides to print and take with you.</h1><p class="blurb">The first ones are being laid out now.</p></div></div>`;return}
    $('#hero').innerHTML=`<div class="spot-bg" style="background-image:url('${esc(f.cover)}')"></div>
      <div class="spot-in pad"><div>
        <p class="of">${esc(f._case?f._case.name:(K[f.kind]||{}).one||'Guide')}</p>
        <h1>${esc(short(f.title))}</h1>
        ${f.blurb?`<p class="blurb">${esc(f.blurb)}</p>`:''}
        <ul class="facts">${f.country?`<li>${esc(f.country)}</li>`:''}${f.pages?`<li>${fmt(f.pages)} pages</li>`:''}${f.paper?`<li>${esc(f.paper)}</li>`:''}${f.bytes?`<li>${mb(f.bytes)} PDF</li>`:''}<li>Free</li></ul>
        <div class="acts"><a class="btn solid" href="${esc(f.file)}" download>${DL}Download</a><button type="button" class="btn ghost" data-open="${esc(f.id)}">${INFO}Details</button></div>
        <div class="picks" role="group" aria-label="Spotlight picks">${picks.map((p,i)=>`<button type="button" data-spot="${i}" aria-current="${i===spot}" aria-label="Show ${esc(short(p.title))}"><img src="${esc(p.cover)}" alt="" width="120" height="160"></button>`).join('')}</div>
      </div>
      <button type="button" class="spot-cover" data-open="${esc(f.id)}" aria-label="${esc(f.title)}: details"><img src="${esc(f.cover)}" alt="" width="600" height="800"></button></div>`;
  }

  function chips(){
    $('#kinds').innerHTML=[{id:'',name:'Home',items:all}].concat(cases).map(c=>`<button type="button" data-c="${c.id}" aria-pressed="${st.shelf===c.id}">${esc(c.name)}${c.id?`<small>${fmt(c.items.length)}</small>`:''}</button>`).join('');
  }

  const card=f=>`<div class="card"><button type="button" class="cov" data-open="${esc(f.id)}" aria-label="${esc(f.title)}: details and download"><img src="${esc(f.cover)}" alt="" loading="lazy" decoding="async" width="600" height="800"><span class="hov"><b>${esc(short(f.title))}</b>${[f.pages?fmt(f.pages)+' pages':'',f.bytes?mb(f.bytes):''].filter(Boolean).join(' · ')}</span></button><p class="cap">${esc(short(f.title))}<small>${f.pages?fmt(f.pages)+' pages':''}${f.pages&&f.country&&f.country!=='India'&&!(f._case&&f._case.id==='nepal')?' · '+esc(f.country):''}</small></p></div>`;
  const rail=(items,cls='')=>`<div class="railw"><button type="button" class="arr l" aria-label="Scroll back" hidden>${CH(0)}</button><div class="rail pad ${cls}">${items}</div><button type="button" class="arr r" aria-label="Scroll on" hidden>${CH(1)}</button></div>`;

  function home(){
    let h=cases.map(c=>`<section class="rowx" id="row-${c.id}" aria-labelledby="rh-${c.id}"><div class="rowx-h pad"><h2 id="rh-${c.id}">${esc(c.name)}</h2><span>${esc(c.hint)}</span><button type="button" class="more" data-c="${c.id}">See all ${fmt(c.items.length)}</button></div>${rail(c.items.map(card).join(''))}</section>`).join('');
    const soon=SOON.filter(s=>!all.some(f=>f.kind===s.k));
    if(soon.length)h+=`<section class="rowx soon" aria-labelledby="rh-soon"><div class="rowx-h pad"><h2 id="rh-soon">Coming soon</h2><span>Being laid out now, free like everything here</span></div>${rail(soon.map(s=>`<div class="card" style="--k:var(--${s.k})"><div class="cov"><em>SOON</em><b>${esc(s.t)}</b></div></div>`).join(''))}</section>`;
    $('#shelves').innerHTML=h;wire();
  }

  function grid(){
    const c=cases.find(x=>x.id===st.shelf);
    const q=st.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const v=(c?c.items:all).filter(f=>q.every(w=>f._h.includes(w)));
    const title=q.length?`Results for “${esc(st.q)}”`:esc(c?c.name:'Everything');
    $('#shelves').innerHTML=`<section class="gridv pad"><button type="button" class="back" data-c="">${CH(0).replace('<svg','<svg style="width:.9rem;height:.9rem;vertical-align:-.1rem;fill:none;stroke:currentColor;stroke-width:2.6"')} All shelves</button>
      <h2>${title}</h2><p class="sub">${fmt(v.length)} ${v.length===1?'guide':'guides'}${c&&c.hint&&!q.length?` · ${esc(c.hint)}`:''}</p>
      ${v.length?`<div class="grid">${v.map(card).join('')}</div>`:`<p class="none">No guide matches that. Try a state, a country or a peak.</p>`}</section>`;
  }

  function draw(){writeHash();chips();(st.shelf||st.q)?grid():home()}

  function wire(){
    document.querySelectorAll('#shelves .railw').forEach(w=>{const r=w.querySelector('.rail'),l=w.querySelector('.arr.l'),rt=w.querySelector('.arr.r');
      const upd=()=>{l.hidden=r.scrollLeft<8;rt.hidden=r.scrollLeft+r.clientWidth>=r.scrollWidth-8};
      l.onclick=()=>r.scrollBy({left:-r.clientWidth*.85,behavior:'smooth'});rt.onclick=()=>r.scrollBy({left:r.clientWidth*.85,behavior:'smooth'});
      r.addEventListener('scroll',upd,{passive:true});upd();});
  }

  function open(id){
    const f=all.find(x=>x.id===id),d=$('#sheet');if(!f){st.b='';writeHash();return}
    const more=(f._case?f._case.items:[]).filter(x=>x!==f);
    d.innerHTML=`<div class="sh-top"><div class="spot-bg" style="background-image:url('${esc(f.cover)}')"></div><img src="${esc(f.cover)}" alt="Cover of ${esc(f.title)}"><div>
        <p class="of">${esc((K[f.kind]||{one:'Guide'}).one)}${f._case?` · ${esc(f._case.name)}`:''}</p>
        <h2 id="sheet-h">${esc(short(f.title))}</h2>
        <div class="acts"><a class="btn solid" href="${esc(f.file)}" download>${DL}Download free</a><a class="btn ghost" href="${esc(f.file)}" target="_blank" rel="noopener">Read online</a>${f.url?`<a class="btn ghost" href="${esc(f.url)}">Trail map</a>`:''}</div></div></div>
      <div class="sh-body">${f.blurb?`<p class="blurb">${esc(f.blurb)}</p>`:''}
        <dl>${where(f)?`<div><dt>Where</dt><dd>${esc(where(f))}</dd></div>`:''}${f.pages?`<div><dt>Pages</dt><dd>${fmt(f.pages)}</dd></div>`:''}${f.paper?`<div><dt>Paper</dt><dd>${esc(f.paper)}, print at 100%</dd></div>`:''}${f.bytes?`<div><dt>File</dt><dd>${mb(f.bytes)} PDF</dd></div>`:''}</dl>
        ${more.length?`<h3>More from ${esc(f._case.name)}</h3><div class="rail">${more.map(card).join('')}</div>`:''}</div>
      <button type="button" class="x" aria-label="Close">×</button>`;
    d.querySelector('.x').onclick=()=>d.close();
    if(!d.open)d.showModal();
    d.scrollTop=0;st.b=id;writeHash();
  }

  $('#sheet').addEventListener('close',()=>{st.b='';writeHash()});
  $('#sheet').addEventListener('click',e=>{if(e.target===e.currentTarget)return e.currentTarget.close();const b=e.target.closest('[data-open]');if(b)open(b.dataset.open)});
  document.addEventListener('click',e=>{
    if(e.target.closest('#sheet'))return;
    const o=e.target.closest('[data-open]');if(o){open(o.dataset.open);return}
    const s=e.target.closest('[data-spot]');if(s){spot=+s.dataset.spot;hero();return}
    const c=e.target.closest('[data-c]');if(c){st.shelf=c.dataset.c;st.q='';$('#q').value='';draw();(st.shelf?$('#shelves'):$('#hero')).scrollIntoView({block:'start'});}
  });

  function ld(){
    if(!all.length)return;
    const s=document.createElement('script');s.type='application/ld+json';
    s.textContent=JSON.stringify({'@context':'https://schema.org','@type':'ItemList',name:'Glovebox library',itemListElement:all.slice(0,100).map((f,i)=>({'@type':'ListItem',position:i+1,item:{'@type':'DigitalDocument',name:f.title,encodingFormat:'application/pdf',url:new URL(f.file,location.href).href,isAccessibleForFree:true,...(f.cover?{image:new URL(f.cover,location.href).href}:{})}}))});
    document.head.appendChild(s);
  }

  readHash();$('#q').value=st.q;
  let t;$('#q').oninput=e=>{clearTimeout(t);t=setTimeout(()=>{st.q=e.target.value;draw()},140)};
  fetch('files.json',{cache:'no-cache'}).then(r=>r.ok?r.json():[]).catch(()=>[]).then(list=>{
    all=(Array.isArray(list)?list:[]).filter(f=>f&&f.title&&f.file).map(f=>({...f,_h:[f.title,f.region,f.country,f.blurb,(f.tags||[]).join(' '),K[f.kind]?.one].join(' ').toLowerCase()}));
    shelve();hero();draw();footer();ld();
    if(st.b)open(st.b);
  });
})();
