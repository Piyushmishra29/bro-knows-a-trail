// Glovebox: a streaming-style library of free printable guides. Everything comes from files.json
// (db/glovebox_add.py adds an entry with its cover and page count). Books are shelved by series.
(function(){
  const KINDS=[
    {id:'trail',one:'Trail guide'},
    {id:'wildlife',one:'Wildlife edition',name:'Wild India',hint:'Field guides to the national parks and tiger reserves'},
    {id:'surf',one:'Surf edition',name:'Surf and beaches',hint:'Breaks, seasons and beaches, coast by coast'},
    {id:'offroad',one:'4x4 roadbook',name:'4x4 roadbooks'},
    {id:'camp',one:'Campsite guide',name:'Campsite guides'},
    {id:'poster',one:'Map poster',name:'Map posters'}];
  const MAPLAB={wildlife:'Park page',surf:'Surf forecast'};
  const K=Object.fromEntries(KINDS.map(k=>[k.id,k]));
  const tag=f=>(f.tags||[])[0]||'';
  const CASES=[
    {id:'states',name:'India, state by state',hint:'One issue for every state and territory',m:f=>f.kind==='trail'&&tag(f)==='State issue',az:1},
    {id:'high',name:'High altitude',hint:'Passes, lakes and peaks above 4,000 m',m:f=>f.kind==='trail'&&tag(f)==='High Altitude'},
    {id:'valleys',name:'Himalayan valleys',hint:'Side valleys of Himachal, Kashmir, Ladakh and Kumaon',m:f=>f.kind==='trail'&&tag(f)==='Himalayan Valleys'},
    {id:'nepal',name:'Nepal',hint:'Everest, Annapurna, Mustang and the far west',m:f=>f.kind==='trail'&&f.country==='Nepal'},
    {id:'city',name:'Weekends from the city',hint:'Delhi, Mumbai, Pune and Bengaluru',m:f=>f.kind==='trail'&&tag(f)==='From the City'},
    {id:'asia',name:'Across Asia',hint:'Sri Lanka to Kyrgyzstan, Japan to Indonesia',m:f=>f.kind==='trail'&&f.country&&f.country!=='India'&&f.country!=='Nepal'},
    {id:'regional',name:'Regions of India',hint:'The Ghats, the Deccan and the hill ranges',m:f=>f.kind==='trail'&&tag(f)==='Regional'},
    {id:'places',name:'Places',hint:'One town, its sights, walks and beaches',m:f=>f.kind==='trail'&&tag(f)==='Places'},
    {id:'special',name:'Special editions',hint:'One-off issues on a single theme',m:f=>tag(f)==='Special edition'},
    {id:'trail',name:'More trail guides',hint:'',m:f=>f.kind==='trail'},
    ...KINDS.filter(k=>k.id!=='trail').map(k=>({id:k.id,name:k.name,hint:k.hint||'',m:f=>f.kind===k.id}))];
  // spotlight picks, in order; anything missing is skipped
  const PICKS=['high-ladakh','nepal-everest','jammu-and-kashmir','sri-lanka','japan-alps','nepal-mustang','karnataka','georgia-svaneti'];
  const SOON=[{k:'wildlife',t:'Wildlife editions'},{k:'surf',t:'Surf editions'},{k:'offroad',t:'4x4 roadbooks'},{k:'camp',t:'Campsite guides'},{k:'poster',t:'Map posters'}];
  const $=s=>document.querySelector(s);
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt=n=>Number(n).toLocaleString('en-IN');
  const mb=b=>b>=1048576?(b/1048576).toFixed(b>=10485760?0:1)+' MB':Math.max(1,Math.round(b/1024))+' KB';
  const DL='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11m0 0-4.5-4.5M12 15l4.5-4.5M5 19h14"/></svg>';
  const GRID='<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="6.5" height="6.5" rx="1"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1"/></svg>';
  const INFO='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/></svg>';
  const CH=d=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d?'m9 5 7 7-7 7':'m15 5-7 7 7 7'}"/></svg>`;
  const short=t=>t.replace(/ trail guide$/,'');
  const where=f=>[f.region,f.country].filter((x,i,a)=>x&&a.indexOf(x)===i).join(', ');
  const SHARE='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15V4m0 0L7.5 8.5M12 4l4.5 4.5M5 13v6h14v-6"/></svg>';
  const EYE='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
  const ZIP='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16v13H4zM4 7l2-3h12l2 3M12 10v6m-3-3 3 3 3-3"/></svg>';
  // a cover drawn as a book: spine cut from the cover's left edge, page block as thick as the page count
  const thick=(f,k=1)=>Math.round(k*Math.min(15,Math.max(6,3+(+f.pages||30)*.24)));
  const book=(f,inner='',k=1,lazy=true)=>`<span class="bk" style="--t:${thick(f,k)}px;--cv:url('${esc(f.cover)}')"><span class="bk-f"><img src="${esc(f.cover)}" alt="" ${lazy?'loading="lazy" ':''}decoding="async" width="600" height="800">${inner}</span><i class="bk-s"></i><i class="bk-p"></i><i class="bk-b"></i></span>`;
  const st={q:'',b:'',shelf:''};
  let ZIPS={};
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
  function writeHash(){const p=new URLSearchParams();if(st.shelf)p.set('shelf',st.shelf);if(st.q)p.set('q',st.q);if(st.b)p.set('b',st.b);const h=p.toString();history.replaceState(null,'',st.b&&!st.shelf&&!st.q?'/book/'+encodeURIComponent(st.b)+'/':'/'+(h?'#'+h:''))}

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
    const map=(f.look||[]).find(p=>p.what==='map'),pg=(f.look||[]).find(p=>p.what==='trail2')||(f.look||[])[1];
    $('#hero').innerHTML=`<div class="spot-bg${map?' map':''}" style="background-image:url('${esc(map?map.src:f.cover)}')"></div>
      <div class="spot-in pad"><div>
        <p class="of">${esc(f._case?f._case.name:(K[f.kind]||{}).one||'Guide')}</p>
        <h1>${esc(short(f.title))}</h1>
        ${f.blurb?`<p class="blurb">${esc(f.blurb)}</p>`:''}
        <ul class="facts">${f.country?`<li>${esc(f.country)}</li>`:''}${f.pages?`<li>${fmt(f.pages)} pages</li>`:''}${f.paper?`<li>${esc(f.paper)}</li>`:''}${f.bytes?`<li>${mb(f.bytes)} PDF</li>`:''}<li>Free</li></ul>
        <div class="acts"><a class="btn solid" href="${esc(f.file)}" download>${DL}Download</a>${f.look&&f.look.length?`<button type="button" class="btn ghost" data-look="${esc(f.id)}" data-n="0">${EYE}Look inside</button>`:''}<span class="split"><button type="button" class="btn ghost" data-open="${esc(f.id)}">${INFO}Details</button>${f._case?`<button type="button" class="btn ghost" data-c="${esc(f._case.id)}">${GRID}View all ${fmt(f._case.items.length)}</button>`:''}</span></div>
        <div class="picks" role="group" aria-label="Spotlight picks">${picks.map((p,i)=>`<button type="button" data-spot="${i}" aria-current="${i===spot}" aria-label="Show ${esc(short(p.title))}"><img src="${esc(p.cover)}" alt="" width="120" height="160"></button>`).join('')}</div>
      </div>
      <div class="spot-stack">${pg?`<button type="button" class="spot-pg" data-look="${esc(f.id)}" data-n="${f.look.indexOf(pg)}" aria-label="Look inside ${esc(short(f.title))}"><img src="${esc(pg.src)}" alt="" width="900" height="1273"></button>`:''}<button type="button" class="spot-book" data-open="${esc(f.id)}" aria-label="${esc(f.title)}: details">${book(f,'',1.7,false)}</button></div></div>`;
  }

  function chips(){
    $('#kinds').innerHTML=[{id:'',name:'Home',items:all}].concat(cases).map(c=>`<button type="button" data-c="${c.id}" aria-pressed="${st.shelf===c.id}">${esc(c.name)}${c.id?`<small>${fmt(c.items.length)}</small>`:''}</button>`).join('');
  }

  const card=f=>`<div class="card"><button type="button" class="cov" data-open="${esc(f.id)}" aria-label="${esc(f.title)}: details and download">${book(f,`<span class="hov"><b>${esc(short(f.title))}</b>${[f.pages?fmt(f.pages)+' pages':'',f.bytes?mb(f.bytes):''].filter(Boolean).join(' · ')}</span>`)}</button><p class="cap">${esc(short(f.title))}<small>${f.pages?fmt(f.pages)+' pages':''}${f.pages&&f.country&&f.country!=='India'&&!(f._case&&f._case.id==='nepal')?' · '+esc(f.country):''}</small></p></div>`;
  const rail=(items,cls='')=>`<div class="railw"><button type="button" class="arr l" aria-label="Scroll back" hidden>${CH(0)}</button><div class="rail pad ${cls}">${items}</div><button type="button" class="arr r" aria-label="Scroll on" hidden>${CH(1)}</button></div>`;

  function home(){
    let h=cases.map((c,i)=>`<section class="rowx" id="row-${c.id}" aria-labelledby="rh-${c.id}"><div class="rowx-h pad"><h2 id="rh-${c.id}">${esc(c.name)}</h2><span>${esc(c.hint)}</span>${ZIPS[c.id]?`<a class="more zipl" href="${esc(ZIPS[c.id].file)}" download title="All ${fmt(c.items.length)} as one ZIP, ${mb(ZIPS[c.id].bytes)}">${ZIP}<span>Download all</span></a>`:''}<button type="button" class="more" data-c="${c.id}">See all ${fmt(c.items.length)}</button></div>${rail(c.items.map(card).join(''))}</section>`+(i===1?MAPSEC:'')).join('');
    const soon=SOON.filter(s=>!all.some(f=>f.kind===s.k));
    if(soon.length)h+=`<section class="rowx soon" aria-labelledby="rh-soon"><div class="rowx-h pad"><h2 id="rh-soon">Coming soon</h2><span>Being laid out now, free like everything here</span></div>${rail(soon.map(s=>`<div class="card" style="--k:var(--${s.k})"><div class="cov"><em>SOON</em><b>${esc(s.t)}</b></div></div>`).join(''))}</section>`;
    if(cases.length<2)h+=MAPSEC;
    dropMap();$('#shelves').innerHTML=h;wire();watchMap();
  }

  function grid(){
    const c=cases.find(x=>x.id===st.shelf);
    const q=st.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const v=(c?c.items:all).filter(f=>q.every(w=>f._h.includes(w)));
    const title=q.length?`Results for “${esc(st.q)}”`:esc(c?c.name:'Everything');
    dropMap();$('#shelves').innerHTML=`<section class="gridv pad"><button type="button" class="back" data-c="">${CH(0).replace('<svg','<svg style="width:.9rem;height:.9rem;vertical-align:-.1rem;fill:none;stroke:currentColor;stroke-width:2.6"')} All shelves</button>
      <div class="gv-h"><div><h2>${title}</h2><p class="sub">${fmt(v.length)} ${v.length===1?'guide':'guides'}${c&&c.hint&&!q.length?` · ${esc(c.hint)}`:''}</p></div>${c&&!q.length&&ZIPS[c.id]?`<a class="btn solid zipb" href="${esc(ZIPS[c.id].file)}" download>${ZIP}Download all ${fmt(ZIPS[c.id].count)}<small>${mb(ZIPS[c.id].bytes)} ZIP</small></a>`:''}</div>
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
    d.innerHTML=`<div class="sh-top"><div class="spot-bg" style="background-image:url('${esc(f.cover)}')"></div><div class="sh-book" role="img" aria-label="Cover of ${esc(f.title)}">${book(f,'',1.2,false)}</div><div>
        <p class="of">${esc((K[f.kind]||{one:'Guide'}).one)}${f._case?` · ${esc(f._case.name)}`:''}</p>
        <h2 id="sheet-h">${esc(short(f.title))}</h2>
        <div class="acts"><a class="btn solid" href="${esc(f.file)}" download>${DL}Download free</a>${f.look&&f.look.length?`<button type="button" class="btn ghost" data-look="${esc(f.id)}" data-n="0">${EYE}Look inside</button>`:''}<a class="btn ghost" href="${esc(f.file)}" target="_blank" rel="noopener">Read online</a><button type="button" class="btn ghost" data-share="${esc(f.id)}">${SHARE}<span>Share</span></button>${f.url?`<a class="btn ghost" href="${esc(f.url)}">${MAPLAB[f.kind]||'Trail map'}</a>`:''}</div></div></div>
      <div class="sh-body">${f.blurb?`<p class="blurb">${esc(f.blurb)}</p>`:''}
        ${f.look&&f.look.length?`<h3>Look inside</h3><div class="peek">${f.look.map((p,i)=>`<button type="button" data-look="${esc(f.id)}" data-n="${i}" aria-label="Page ${p.page}, larger"><img src="${esc(p.src)}" alt="" loading="lazy" width="900" height="1273"><span>p. ${p.page}</span></button>`).join('')}</div>`:''}
        <dl>${where(f)?`<div><dt>Where</dt><dd>${esc(where(f))}</dd></div>`:''}${f.pages?`<div><dt>Pages</dt><dd>${fmt(f.pages)}</dd></div>`:''}${f.paper?`<div><dt>Paper</dt><dd>${esc(f.paper)}, print at 100%</dd></div>`:''}${f.bytes?`<div><dt>File</dt><dd>${mb(f.bytes)} PDF</dd></div>`:''}</dl>
        ${more.length?`<h3>More from ${esc(f._case.name)}</h3><div class="rail">${more.map(card).join('')}</div>`:''}</div>
      <button type="button" class="x" aria-label="Close">×</button>`;
    d.querySelector('.x').onclick=()=>d.close();
    if(!d.open)d.showModal();
    d.scrollTop=0;st.b=id;writeHash();
  }

  // the share page (book/<id>/) carries the book's own link-preview card
  async function shareBook(btn){
    const f=all.find(x=>x.id===btn.dataset.share);if(!f)return;
    const url=location.origin+'/book/'+encodeURIComponent(f.id)+'/',lab=btn.querySelector('span');
    if(navigator.share){try{await navigator.share({title:f.title,text:f.title+': free printable guide',url});return}catch(e){if(e.name==='AbortError')return}}
    try{await navigator.clipboard.writeText(url);lab.textContent='Link copied'}catch(e){prompt('Copy this link',url);return}
    setTimeout(()=>{lab.textContent='Share'},2000);
  }
  $('#sheet').addEventListener('close',()=>{st.b='';writeHash()});
  $('#sheet').addEventListener('click',e=>{if(e.target===e.currentTarget)return e.currentTarget.close();const sb=e.target.closest('[data-share]');if(sb){shareBook(sb);return}const lk=e.target.closest('[data-look]');if(lk){viewer(lk.dataset.look,+lk.dataset.n||0);return}const b=e.target.closest('[data-open]');if(b)open(b.dataset.open)});
  document.addEventListener('click',e=>{
    if(e.target.closest('#sheet,#viewer'))return;
    const o=e.target.closest('[data-open]');if(o){open(o.dataset.open);return}
    const lk=e.target.closest('[data-look]');if(lk){viewer(lk.dataset.look,+lk.dataset.n||0);return}
    const s=e.target.closest('[data-spot]');if(s){spot=+s.dataset.spot;hero();return}
    const c=e.target.closest('[data-c]');if(c){st.shelf=c.dataset.c;st.q='';$('#q').value='';draw();(st.shelf?$('#shelves'):$('#hero')).scrollIntoView({block:'start'});}
  });

  // look inside: full-screen pages, swipe or arrow through them
  function viewer(id,n){
    const f=all.find(x=>x.id===id);if(!f||!f.look||!f.look.length)return;
    let v=$('#viewer');
    if(!v){v=document.createElement('dialog');v.id='viewer';v.className='viewer';v.setAttribute('aria-label','Look inside');document.body.appendChild(v);
      v.addEventListener('click',e=>{if(e.target.closest('.vw-x'))v.close();else if(e.target.closest('.vw-arr'))go(e.target.closest('.vw-arr').classList.contains('r')?1:-1)});
      v.addEventListener('keydown',e=>{if(e.key==='ArrowRight'){e.preventDefault();go(1)}else if(e.key==='ArrowLeft'){e.preventDefault();go(-1)}});}
    const go=d=>{const t=v.querySelector('.vw-track'),w=t.firstElementChild.offsetWidth;t.scrollBy({left:d*w,behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'})};
    v.innerHTML=`<div class="vw-h"><div><b>${esc(short(f.title))}</b><span class="vw-n" aria-live="polite"></span></div><a class="btn solid" href="${esc(f.file)}" download>${DL}<span>Download</span></a><button type="button" class="ibtn vw-x" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button></div>
      <div class="vw-track" tabindex="0">${f.look.map(p=>`<figure><img src="${esc(p.src)}" alt="Page ${p.page} of ${esc(f.title)}" width="900" height="1273"></figure>`).join('')}</div>
      <button type="button" class="vw-arr l" aria-label="Previous page">${CH(0)}</button><button type="button" class="vw-arr r" aria-label="Next page">${CH(1)}</button>`;
    const t=v.querySelector('.vw-track'),cnt=v.querySelector('.vw-n');
    const upd=()=>{const w=t.firstElementChild.offsetWidth,per=Math.max(1,Math.round(t.clientWidth/w)),i=Math.round(t.scrollLeft/w);
      const j=Math.min(i+per,f.look.length),shown=f.look.slice(i,j).map(p=>p.page);cnt.textContent=`${shown.length>1?'Pages '+shown.join(' and '):'Page '+shown[0]} · ${j>i+1?(i+1)+'–'+j:i+1} of ${f.look.length}`;
      v.querySelector('.vw-arr.l').hidden=i<=0;v.querySelector('.vw-arr.r').hidden=i+per>=f.look.length};
    t.addEventListener('scroll',()=>requestAnimationFrame(upd),{passive:true});
    if(!v.open)v.showModal();
    requestAnimationFrame(()=>{t.scrollLeft=n*t.firstElementChild.offsetWidth;upd();t.focus({preventScroll:true})});
  }

  // browse by map: one pin per guide, loaded only when the section comes into view
  const MAPSEC=`<section class="rowx mapx" id="map" aria-labelledby="rh-map"><div class="rowx-h pad"><h2 id="rh-map">On the map</h2><span>Every guide, pinned where its trails are</span></div><div class="pad"><div class="gbmap" id="gbmap"><p class="gbmap-wait">Loading the map…</p></div><ul class="legend" id="gblegend"></ul></div></section>`;
  const HUE={states:'#6CCB93',high:'#ABAFEA',valleys:'#B9DC6E',nepal:'#EDB25A',city:'#F0906A',asia:'#7FCBC9',regional:'#D8C084',places:'#F2D06B',special:'#E59AC0',wildlife:'#E0A03A',surf:'#5DB2E8',trail:'#C9C4B5'};
  let gmap=null,mio=null;
  function dropMap(){if(mio){mio.disconnect();mio=null}if(gmap){gmap.remove();gmap=null}}
  function watchMap(){const el=$('#gbmap');if(!el)return;
    $('#gblegend').innerHTML=cases.filter(c=>c.items.some(f=>f.at)).map(c=>`<li><i style="background:${HUE[c.id]||HUE.trail}"></i>${esc(c.name)}</li>`).join('');
    mio=new IntersectionObserver(es=>{if(es.some(e=>e.isIntersecting)){mio.disconnect();mio=null;loadLib().then(drawMap).catch(()=>{el.innerHTML='<p class="gbmap-wait">The map could not load. Every guide is still in the rows above.</p>'})}},{rootMargin:'400px'});mio.observe(el)}
  let libP=null;
  function loadLib(){return libP||(libP=new Promise((ok,no)=>{if(window.maplibregl)return ok();
    const l=document.createElement('link');l.rel='stylesheet';l.href='../vendor/maplibre-gl.css';document.head.appendChild(l);
    const s=document.createElement('script');s.src='../vendor/maplibre-gl.js';s.onload=ok;s.onerror=()=>{libP=null;no()};document.head.appendChild(s)}))}
  function drawMap(){
    const el=$('#gbmap');if(!el||gmap)return;el.innerHTML='';
    const pts=all.filter(f=>Array.isArray(f.at));if(!pts.length)return;
    const fc={type:'FeatureCollection',features:pts.map(f=>({type:'Feature',geometry:{type:'Point',coordinates:f.at},properties:{id:f.id,t:short(f.title),p:f.pages||0,c:HUE[f._case&&f._case.id]||HUE.trail,cv:f.cover}}))};
    const name=['coalesce',['get','name:en'],['get','name']];
    gmap=new maplibregl.Map({container:el,attributionControl:{compact:true},cooperativeGestures:true,dragRotate:false,pitchWithRotate:false,
      style:{version:8,glyphs:'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
        sources:{omt:{type:'vector',url:'https://tiles.openfreemap.org/planet',attribution:'© <a href="https://openfreemap.org">OpenFreeMap</a> © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'},
          g:{type:'geojson',data:fc,cluster:true,clusterRadius:34,clusterMaxZoom:6}},
        layers:[{id:'bg',type:'background',paint:{'background-color':'#1B201C'}},
          {id:'water',type:'fill',source:'omt','source-layer':'water',paint:{'fill-color':'#0C1416'}},
          {id:'b2',type:'line',source:'omt','source-layer':'boundary',filter:['all',['==',['get','admin_level'],2],['!=',['get','maritime'],1]],paint:{'line-color':'rgba(241,239,230,.28)','line-width':.9}},
          {id:'b4',type:'line',source:'omt','source-layer':'boundary',minzoom:3.5,filter:['all',['==',['get','admin_level'],4],['!=',['get','maritime'],1]],paint:{'line-color':'rgba(241,239,230,.13)','line-width':.7,'line-dasharray':[2,2]}},
          {id:'cty',type:'symbol',source:'omt','source-layer':'place',filter:['==',['get','class'],'country'],layout:{'text-field':name,'text-font':['Noto Sans Regular'],'text-size':11,'text-letter-spacing':.08},paint:{'text-color':'rgba(241,239,230,.42)'}},
          {id:'st',type:'symbol',source:'omt','source-layer':'place',minzoom:4.5,filter:['==',['get','class'],'state'],layout:{'text-field':name,'text-font':['Noto Sans Regular'],'text-size':10},paint:{'text-color':'rgba(241,239,230,.3)'}},
          {id:'cl',type:'circle',source:'g',filter:['has','point_count'],paint:{'circle-color':'#F1EFE6','circle-radius':['step',['get','point_count'],14,5,17,12,21],'circle-stroke-color':'#1B201C','circle-stroke-width':2}},
          {id:'cln',type:'symbol',source:'g',filter:['has','point_count'],layout:{'text-field':['get','point_count_abbreviated'],'text-font':['Noto Sans Bold'],'text-size':12,'text-allow-overlap':true},paint:{'text-color':'#141712'}},
          {id:'pt',type:'circle',source:'g',filter:['!',['has','point_count']],paint:{'circle-color':['get','c'],'circle-radius':['interpolate',['linear'],['zoom'],2,6,7,9],'circle-stroke-color':'#1B201C','circle-stroke-width':2}},
          {id:'ptl',type:'symbol',source:'g',minzoom:4.2,filter:['!',['has','point_count']],layout:{'text-field':['get','t'],'text-font':['Noto Sans Regular'],'text-size':11,'text-offset':[0,1.1],'text-anchor':'top','text-max-width':9},paint:{'text-color':'#F1EFE6','text-halo-color':'#1B201C','text-halo-width':1.4}}]}});
    const b=pts.reduce((b,f)=>b.extend(f.at),new maplibregl.LngLatBounds(pts[0].at,pts[0].at));
    gmap.fitBounds(b,{padding:40,duration:0,maxZoom:5});
    const tip=new maplibregl.Popup({closeButton:false,closeOnClick:false,offset:12,className:'gbtip'});
    gmap.on('mouseenter','pt',e=>{gmap.getCanvas().style.cursor='pointer';const p=e.features[0].properties;tip.setLngLat(e.features[0].geometry.coordinates).setHTML(`<img src="${esc(p.cv)}" alt=""><span><b>${esc(p.t)}</b><small>${p.p?fmt(p.p)+' pages · ':''}open for details</small></span>`).addTo(gmap)});
    gmap.on('mouseleave','pt',()=>{gmap.getCanvas().style.cursor='';tip.remove()});
    gmap.on('mouseenter','cl',()=>gmap.getCanvas().style.cursor='pointer');gmap.on('mouseleave','cl',()=>gmap.getCanvas().style.cursor='');
    gmap.on('click','pt',e=>{tip.remove();open(e.features[0].properties.id)});
    gmap.on('click','cl',e=>{const f=e.features[0];gmap.getSource('g').getClusterExpansionZoom(f.properties.cluster_id).then(z=>gmap.easeTo({center:f.geometry.coordinates,zoom:z+.3}))});
    gmap.addControl(new maplibregl.NavigationControl({showCompass:false}),'top-right');
  }

  function ld(){
    if(!all.length)return;
    const s=document.createElement('script');s.type='application/ld+json';
    s.textContent=JSON.stringify({'@context':'https://schema.org','@type':'ItemList',name:'Glovebox library',itemListElement:all.slice(0,100).map((f,i)=>({'@type':'ListItem',position:i+1,item:{'@type':'DigitalDocument',name:f.title,encodingFormat:'application/pdf',url:new URL(f.file,location.href).href,isAccessibleForFree:true,...(f.cover?{image:new URL(f.cover,location.href).href}:{})}}))});
    document.head.appendChild(s);
  }

  readHash();$('#q').value=st.q;
  let t;$('#q').oninput=e=>{clearTimeout(t);t=setTimeout(()=>{st.q=e.target.value;draw()},140)};
  Promise.all([fetch('files.json',{cache:'no-cache'}).then(r=>r.ok?r.json():[]).catch(()=>[]),fetch('zips.json',{cache:'no-cache'}).then(r=>r.ok?r.json():{}).catch(()=>({}))]).then(([list,z])=>{ZIPS=z&&typeof z==='object'?z:{};
    all=(Array.isArray(list)?list:[]).filter(f=>f&&f.title&&f.file).map(f=>({...f,_h:[f.title,f.region,f.country,f.blurb,(f.tags||[]).join(' '),K[f.kind]?.one].join(' ').toLowerCase()}));
    shelve();hero();draw();footer();ld();
    if(st.b)open(st.b);
  });
})();
