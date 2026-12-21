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
  // seven shelves, matched in this order (a book sits on the first one it fits); keep in step with shelves() in db/glovebox_look.py
  // Indian guides set in the mountains: the western Himalaya (Ladakh to Kumaon) or the eastern hills (Darjeeling,
  // Sikkim, Arunachal), by the book's pin. State issues keep their own shelf, city weekend books stay with the weekends (#163)
  const HILLS=f=>{const a=f.at||[0,0];return f.country==='India'&&!['State issue','Special edition'].includes(tag(f))&&!/^from-/.test(f.id)&&((a[1]>=29.3&&a[0]>73.3&&a[0]<81.5)||(a[1]>=27&&a[0]>=87.9))};
  const HIMAL=f=>['High Altitude','Himalayan Valleys'].includes(tag(f))||['Nepal','Bhutan'].includes(f.country)||/himalaya/.test(f.id)||HILLS(f);
  const CASES=[
    {id:'himalaya',name:'Himalaya',hint:'Nepal, Bhutan, the high passes and the side valleys',m:f=>f.kind==='trail'&&HIMAL(f)},
    {id:'states',name:'India, state by state',hint:'One issue for every state and territory',m:f=>f.kind==='trail'&&tag(f)==='State issue',az:1},
    {id:'wildlife',name:'Wild India',hint:'Field guides to the national parks and sanctuaries',m:f=>f.kind==='wildlife'},
    {id:'india',name:'Weekends and regions',hint:'Trips from the cities, the hill ranges and single towns',m:f=>f.kind==='trail'&&tag(f)!=='Special edition'&&(!f.country||f.country==='India')},
    {id:'world',name:'Across the world',hint:'Trail guides from Sri Lanka to Japan and beyond',m:f=>f.kind==='trail'&&tag(f)!=='Special edition'},
    {id:'surf',name:'Surf and beaches',hint:'Breaks, seasons and beaches, coast by coast',m:f=>f.kind==='surf'},
    {id:'special',name:'Special editions',hint:'One theme each: caves, forts, rivers and more',m:()=>true}];
  // shelf ids from before #152, so old links still open the shelf those books moved to
  const OLD={high:'himalaya',valleys:'himalaya',nepal:'himalaya',city:'india',regional:'india',places:'india',asia:'world',trail:'india'};
  const shuffle=a=>{for(let i=a.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[a[i],a[j]]=[a[j],a[i]]}return a};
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
  const DICE='<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="3"/><circle cx="9" cy="9" r=".6"/><circle cx="15" cy="15" r=".6"/><circle cx="15" cy="9" r=".6"/><circle cx="9" cy="15" r=".6"/><circle cx="12" cy="12" r=".6"/></svg>';
  const PIN='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.3"/></svg>';
  const ZIP='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16v13H4zM4 7l2-3h12l2 3M12 10v6m-3-3 3 3 3-3"/></svg>';
  // a cover drawn as a book: spine cut from the cover's left edge, page block as thick as the page count
  const thick=(f,k=1)=>Math.round(k*Math.min(15,Math.max(6,3+(+f.pages||30)*.24)));
  // shelves get the 360 px cover and paint the spine only once that image is in, because CSS backgrounds
  // ignore loading=lazy; the book sheet (lazy=false) gets the full cover straight away (#160)
  const book=(f,inner='',k=1,lazy=true)=>`<span class="bk${lazy?'':' on'}" style="--t:${thick(f,k)}px;--cv:url('${esc(lazy?(f.thumb||f.mid||f.cover):f.cover)}')"><span class="bk-f"><img src="${esc(lazy?(f.mid||f.cover):f.cover)}" alt="" ${lazy?'loading="lazy" ':''}decoding="async" width="600" height="800">${inner}</span><i class="bk-s"></i><i class="bk-p"></i><i class="bk-b"></i></span>`;
  const st={q:'',b:'',shelf:''};
  let ZIPS={};
  let all=[],cases=[];
  const FIND=$('.find');

  // day/night: header button and the one in the menu
  const themeLabel=()=>{const l=$('#m-theme span');if(l)l.textContent=document.documentElement.dataset.theme==='dark'?'Switch to day mode':'Switch to night mode'};
  const flip=()=>{const t=document.documentElement.dataset.theme==='dark'?'light':'dark';document.documentElement.dataset.theme=t;try{localStorage.setItem('bkat.theme',t)}catch(e){}themeLabel()};
  $('#theme').onclick=flip;$('#m-theme').onclick=flip;themeLabel();

  // header: its real height drives the sticky shelf bar; a hairline once the page scrolls
  const top=$('#top'),root=document.documentElement;
  const hh=()=>root.style.setProperty('--hh',top.offsetHeight+'px');
  if(window.ResizeObserver)new ResizeObserver(hh).observe(top);hh();
  const stuck=()=>top.classList.toggle('stuck',scrollY>8);addEventListener('scroll',stuck,{passive:true});stuck();
  // keep the search box near the top of the screen so the results under it are visible
  const toFind=()=>{const r=FIND.getBoundingClientRect(),h=$('#top').offsetHeight;if(r.top>h+innerHeight*.25||r.top<h)scrollBy({top:r.top-h-12,behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'})};
  // "/" jumps to search
  // count PDF and ZIP downloads as events, so Pulse can list the most downloaded guides (#164); cookie-free, like page views
  document.addEventListener('click',e=>{const a=e.target.closest&&e.target.closest('a[download]');if(!a||!window.goatcounter||!goatcounter.count)return;
    const file=(a.getAttribute('href')||'').split('?')[0].split('/').pop();if(!file)return;
    const f=all.find(x=>(x.file||'').split('?')[0].endsWith('/'+file));
    const z=f?null:Object.keys(ZIPS).find(k=>(ZIPS[k].file||'').endsWith(file)),c=z&&cases.find(x=>x.id===z);
    goatcounter.count({path:location.host+'/download/'+file,title:f?f.title:'Whole shelf: '+(c?c.name:file),event:true})},true);
  // a shelf book's spine waits for its cover image (see book())
  document.addEventListener('load',e=>{const b=e.target.tagName==='IMG'&&e.target.closest('.bk');if(b)b.classList.add('on')},true);
  addEventListener('keydown',e=>{if(e.key==='/'&&!e.metaKey&&!e.ctrlKey&&!/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)&&!document.querySelector('dialog[open]')){e.preventDefault();$('#q').focus();toFind()}});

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

  function readHash(){const p=new URLSearchParams(location.hash.slice(1));st.q=p.get('q')||'';st.b=p.get('b')||'';st.shelf=p.get('shelf')||'';st.shelf=OLD[st.shelf]||st.shelf}
  function writeHash(){const p=new URLSearchParams();if(st.shelf)p.set('shelf',st.shelf);if(st.q)p.set('q',st.q);if(st.b)p.set('b',st.b);const h=p.toString();history.replaceState(null,'',st.b&&!st.shelf&&!st.q?'/book/'+encodeURIComponent(st.b)+'/':'/'+(h?'#'+h:''))}

  function shelve(){
    // a different order on every visit: each shelf is shuffled, so the rows and the cover wall change
    const left=new Set(shuffle([...all]));
    cases=CASES.map(c=>{const items=[...left].filter(c.m);items.forEach(f=>left.delete(f));return {...c,items}}).filter(c=>c.items.length);
    cases.forEach(c=>c.items.forEach(f=>f._case=c));
    shuffle(cases);  // and the shelves themselves come in a new order each visit (#162)
  }

  // hero: the whole library as a wall of covers, dealt in turn from every shelf so each visit shows the full range (#154)
  function hero(){
    if(!all.length){$('#hero').innerHTML=`<div class="spot-in pad"><div><h1>Free guides to print and take with you.</h1><p class="blurb">The first ones are being laid out now.</p></div></div>`;return}
    // every book, dealt in turn from each shelf so neighbours differ; columns run sideways and the wall is dragged or swiped through
    const q=cases.map(c=>[...c.items]),wall=[];
    while(wall.length<all.length)for(const c of q)if(c.length)wall.push(c.shift());
    const lands=new Set(all.map(f=>f.country).filter(Boolean)).size;
    const W=`<div class="wall" aria-hidden="true"><div class="wall-in"><div class="wall-g">${wall.map((f,i)=>`<button type="button" class="wt" tabindex="-1" data-open="${esc(f.id)}" style="--i:${Math.min(i,60)}"><img src="${esc(f.thumb||f.cover)}" alt="" width="240" height="339" decoding="async"${i>59?' loading="lazy"':''}><span>${esc(short(f.title))}</span></button>`).join('')}</div></div></div>`;
    // the headline is already in the page (#165): keep it, so it paints once, and only fill in the wall and live counts
    const T=$('#hero .hero-t');
    if(T){$('#hero .wall')?.remove();$('#hero').insertAdjacentHTML('afterbegin',W);
      T.querySelector('.sum').textContent=`${fmt(all.length)} free guides from ${fmt(lands)} countries`;
      const va=T.querySelector('[data-all]');va.lastChild.nodeValue=`View all ${fmt(all.length)}`;}
    else $('#hero').innerHTML=W+`<div class="spot-in pad"><div class="hero-t">
        <h1>Print it. Keep it in the glovebox.</h1>
        <p class="sum">${fmt(all.length)} free guides from ${fmt(lands)} countries</p>
        <div class="acts"><button type="button" class="btn solid" data-rand>${DICE}Surprise me</button><button type="button" class="btn ghost" data-all>${GRID}View all ${fmt(all.length)}</button><button type="button" class="btn ghost" data-map>${PIN}Browse the map</button></div>
      </div></div>`;
    // the search box lives at the foot of the hero, where the results appear right under it (#162)
    FIND.querySelector('input').placeholder=`Search ${fmt(all.length)} guides and places`;
    $('#hero .hero-t').appendChild(FIND);
    pan($('#hero .wall'));
  }

  // drag, swipe or sideways-scroll the cover wall; a short tap still opens the book
  function pan(wall){
    const g=wall.querySelector('.wall-g'),A=-13*Math.PI/180,calm=matchMedia('(prefers-reduced-motion:reduce)').matches;
    let x=0,v=0,down=null,moved=0,raf=0,lastT=0;
    const span=()=>Math.max(0,g.scrollWidth-wall.querySelector('.wall-in').clientWidth*.55);
    const set=n=>{x=Math.max(-span(),Math.min(0,n));g.style.transform=`translate3d(${x}px,0,0)`};
    const glide=()=>{cancelAnimationFrame(raf);if(calm)return;const step=()=>{v*=.94;if(Math.abs(v)<.2)return;const before=x;set(x+v);if(x===before)return;raf=requestAnimationFrame(step)};raf=requestAnimationFrame(step)};
    // along the tilted rows: sideways movement on screen, plus a little of the vertical for mouse drags
    const along=(dx,dy)=>dx*Math.cos(A)-dy*Math.sin(A);
    wall.addEventListener('pointerdown',e=>{if(e.button)return;cancelAnimationFrame(raf);down={x:e.clientX,y:e.clientY,id:e.pointerId,touch:e.pointerType!=='mouse'};moved=0;v=0;lastT=e.timeStamp});
    wall.addEventListener('pointermove',e=>{if(!down||e.pointerId!==down.id)return;
      const dx=e.clientX-down.x,dy=down.touch?0:e.clientY-down.y;
      if(!moved&&Math.hypot(dx,down.touch?0:dy)<6)return;
      if(!moved){wall.setPointerCapture(e.pointerId);wall.classList.add('drag')}
      const d=along(dx,dy),dt=Math.max(1,e.timeStamp-lastT);moved+=Math.abs(d);v=Math.max(-45,Math.min(45,d*16/dt));lastT=e.timeStamp;set(x+d);down.x=e.clientX;down.y=e.clientY});
    const up=e=>{if(!down||e.pointerId!==down.id)return;down=null;wall.classList.remove('drag');if(moved)glide()};
    wall.addEventListener('pointerup',up);wall.addEventListener('pointercancel',e=>{if(down&&e.pointerId===down.id&&!moved)down=null;else up(e)});
    wall.addEventListener('click',e=>{if(moved>6){e.stopPropagation();e.preventDefault();moved=0}},true);
    wall.addEventListener('wheel',e=>{if(Math.abs(e.deltaX)>Math.abs(e.deltaY)){e.preventDefault();cancelAnimationFrame(raf);set(x-e.deltaX)}},{passive:false});
    // one hint on arrival: the wall slides in from the right, so it reads as something that moves
    if(!calm){x=-Math.min(span(),220);set(x);v=0;setTimeout(()=>{g.classList.add('ease');set(0);setTimeout(()=>g.classList.remove('ease'),900)},250)}
  }

  // View all: every cover on one field that pans in any direction; a tap glides a cover to the
  // middle and locks on it, a second tap (or Open) opens the book (#162)
  let gal=null;
  function gallery(){
    if(!gal){gal=document.createElement('dialog');gal.className='gal';gal.setAttribute('aria-label','Every guide');document.body.appendChild(gal)}
    const list=shuffle([...all]),cols=Math.ceil(Math.sqrt(list.length*1.3));
    gal.innerHTML=`<div class="gal-v"><div class="gal-f" style="--cols:${cols}">${list.map(f=>`<button type="button" class="gt" data-id="${esc(f.id)}" aria-label="${esc(f.title)}"><img src="${esc(f.thumb||f.mid||f.cover)}" alt="" loading="lazy" decoding="async" width="240" height="339"></button>`).join('')}</div></div>
      <div class="gal-top"><p><b>${fmt(list.length)} guides</b><span>Drag to look around, pinch to zoom, tap a cover.</span></p><div class="gal-z"><button type="button" data-z="out" aria-label="Zoom out">−</button><button type="button" data-z="in" aria-label="Zoom in">+</button></div><button type="button" class="gal-x" aria-label="Close">×</button></div>
      <div class="gal-lock" hidden></div>`;
    gal.querySelector('.gal-x').onclick=()=>gal.close();
    gal.showModal();galPan();
  }
  function galPan(){
    const v=gal.querySelector('.gal-v'),fd=gal.querySelector('.gal-f'),lock=gal.querySelector('.gal-lock'),calm=matchMedia('(prefers-reduced-motion:reduce)').matches;
    // x,y: where the field's top-left sits on screen; z: zoom. Pinch, Ctrl+wheel (trackpad pinch) and the +/- buttons change z (#163)
    let x=0,y=0,z=1,vx=0,vy=0,moved=0,raf=0,lastT=0,cur=null,pinch=null;const pts=new Map(),ZMIN=.3,ZMAX=3;
    const W=()=>fd.offsetWidth*z,Hh=()=>fd.offsetHeight*z;
    // a field smaller than the screen sits in the middle; a larger one can't be dragged past its edges
    const fit=(n,size,view)=>size<=view?(view-size)/2:Math.max(view-size,Math.min(0,n));
    const set=(nx,ny)=>{x=fit(nx,W(),v.clientWidth);y=fit(ny,Hh(),v.clientHeight);fd.style.transform=`translate3d(${x}px,${y}px,0) scale(${z})`};
    // zoom about a point on screen, keeping what is under it in place
    const zoomAt=(nz,px,py)=>{nz=Math.max(ZMIN,Math.min(ZMAX,nz));const k=nz/z;z=nz;set(px-(px-x)*k,py-(py-y)*k);sharpen()};
    const ease=()=>{if(calm)return;fd.classList.add('ease');clearTimeout(ease.t);ease.t=setTimeout(()=>fd.classList.remove('ease'),550)};
    const glide=()=>{cancelAnimationFrame(raf);if(calm)return;const step=()=>{vx*=.94;vy*=.94;if(Math.hypot(vx,vy)<.3)return;const bx=x,by=y;set(x+vx,y+vy);if(x===bx&&y===by)return;raf=requestAnimationFrame(step)};raf=requestAnimationFrame(step)};
    // zoomed in, the 240 px covers go soft: swap in the 360 px ones for the covers on screen
    const sharpen=()=>{clearTimeout(sharpen.t);sharpen.t=setTimeout(()=>{if(z<1.25)return;const r=v.getBoundingClientRect();
      for(const b of fd.children){const im=b.firstElementChild;if(im.dataset.up)continue;const q=b.getBoundingClientRect();
        if(q.right<r.left||q.left>r.right||q.bottom<r.top||q.top>r.bottom)continue;const f=byId[b.dataset.id];if(f&&f.mid){im.dataset.up=1;im.src=f.mid}}},180)};
    const byId=Object.fromEntries(all.map(f=>[f.id,f]));
    const unlock=()=>{if(!cur)return;cur.classList.remove('lk');fd.classList.remove('has-lk');cur=null;lock.hidden=true};
    const lockOn=b=>{
      if(cur===b){open(b.dataset.id);return}
      if(cur)cur.classList.remove('lk');cur=b;b.classList.add('lk');fd.classList.add('has-lk');
      const f=byId[b.dataset.id],im=b.querySelector('img');if(f&&f.mid&&!im.dataset.up){im.dataset.up=1;im.src=f.mid}
      cancelAnimationFrame(raf);ease();set(v.clientWidth/2-(b.offsetLeft+b.offsetWidth/2)*z,v.clientHeight/2-(b.offsetTop+b.offsetHeight/2)*z);
      lock.innerHTML=`<div><h3>${esc(short(f.title))}</h3><small>${[f.pages?fmt(f.pages)+' pages':'',f.country||'',f.bytes?mb(f.bytes):''].filter(Boolean).join(' · ')}</small></div><div class="acts"><button type="button" class="btn solid" data-open="${esc(f.id)}">Open</button><a class="btn ghost" href="${esc(f.file)}" download>${DL}<span>PDF</span></a></div>`;
      lock.hidden=false};
    const mid=()=>{const [a,b]=[...pts.values()];return {x:(a.x+b.x)/2,y:(a.y+b.y)/2,d:Math.hypot(a.x-b.x,a.y-b.y)}};
    v.addEventListener('pointerdown',e=>{if(e.button)return;cancelAnimationFrame(raf);pts.set(e.pointerId,{x:e.clientX,y:e.clientY});
      if(pts.size===1){moved=0;vx=vy=0;lastT=e.timeStamp}
      if(pts.size===2){pinch={...mid(),z};moved=99;v.classList.add('drag')}});
    v.addEventListener('pointermove',e=>{const p=pts.get(e.pointerId);if(!p)return;
      if(pts.size>=2){p.x=e.clientX;p.y=e.clientY;if(!pinch)return;const m=mid();
        // zoom about the fingers' midpoint and follow it as the fingers move
        const nz=Math.max(ZMIN,Math.min(ZMAX,pinch.z*m.d/Math.max(1,pinch.d))),k=nz/z;z=nz;set(m.x-(pinch.x-x)*k,m.y-(pinch.y-y)*k);pinch.x=m.x;pinch.y=m.y;return}
      const dx=e.clientX-p.x,dy=e.clientY-p.y;
      if(!moved&&Math.hypot(dx,dy)<6)return;
      if(!moved){try{v.setPointerCapture(e.pointerId)}catch(_){}v.classList.add('drag')}
      const dt=Math.max(1,e.timeStamp-lastT);moved+=Math.hypot(dx,dy);vx=Math.max(-50,Math.min(50,dx*16/dt));vy=Math.max(-50,Math.min(50,dy*16/dt));lastT=e.timeStamp;set(x+dx,y+dy);p.x=e.clientX;p.y=e.clientY});
    const up=e=>{if(!pts.has(e.pointerId))return;pts.delete(e.pointerId);
      if(pinch){if(pts.size<2){pinch=null;vx=vy=0;sharpen()}
        if(pts.size===1)lastT=e.timeStamp;  // the finger left behind carries on panning
        if(!pts.size)v.classList.remove('drag');return}
      if(!pts.size){v.classList.remove('drag');if(moved&&moved<99)glide();sharpen()}};
    v.addEventListener('pointerup',up);v.addEventListener('pointercancel',up);
    v.addEventListener('click',e=>{if(moved>6){moved=0;return}const b=e.target.closest('.gt');b?lockOn(b):unlock()});
    v.addEventListener('wheel',e=>{e.preventDefault();cancelAnimationFrame(raf);
      if(e.ctrlKey){zoomAt(z*Math.exp(-e.deltaY*.01),e.clientX,e.clientY);return}  // trackpad pinch arrives as Ctrl+wheel
      set(x-e.deltaX,y-e.deltaY);sharpen()},{passive:false});
    // Safari trackpad pinch
    let gz=1;v.addEventListener('gesturestart',e=>{e.preventDefault();gz=z});v.addEventListener('gesturechange',e=>{e.preventDefault();zoomAt(gz*e.scale,e.clientX,e.clientY)});
    const zb=d=>{ease();zoomAt(z*d,v.clientWidth/2,v.clientHeight/2)};
    gal.querySelector('[data-z="in"]').onclick=()=>zb(1.4);gal.querySelector('[data-z="out"]').onclick=()=>zb(1/1.4);
    gal.onkeydown=e=>{const k={ArrowLeft:[160,0],ArrowRight:[-160,0],ArrowUp:[0,160],ArrowDown:[0,-160]}[e.key];if(k){e.preventDefault();ease();set(x+k[0],y+k[1]);sharpen();return}
      if(e.key==='+'||e.key==='='){e.preventDefault();zb(1.4)}else if(e.key==='-'){e.preventDefault();zb(1/1.4)}};
    // start in the middle of the field
    set((v.clientWidth-fd.offsetWidth)/2,(v.clientHeight-fd.offsetHeight)/2);
  }

  function chips(){
    $('#kinds').innerHTML=[{id:'',name:'Home',items:all}].concat(cases).map(c=>`<button type="button" data-c="${c.id}" aria-pressed="${st.shelf===c.id}">${esc(c.name)}${c.id?`<small>${fmt(c.items.length)}</small>`:''}</button>`).join('');
  }

  const card=f=>`<div class="card"><button type="button" class="cov" data-open="${esc(f.id)}" aria-label="${esc(f.title)}: details and download">${book(f,`<span class="hov"><b>${esc(short(f.title))}</b>${[f.pages?fmt(f.pages)+' pages':'',f.bytes?mb(f.bytes):''].filter(Boolean).join(' · ')}</span>`)}</button><p class="cap">${esc(short(f.title))}<small>${f.pages?fmt(f.pages)+' pages':''}${f.pages&&f.country&&f.country!=='India'&&!(f._case&&f._case.id==='himalaya'&&f.country==='Nepal')?' · '+esc(f.country):''}</small></p></div>`;
  const rail=(items,cls='')=>`<div class="railw"><button type="button" class="arr l" aria-label="Scroll back" hidden>${CH(0)}</button><div class="rail pad ${cls}">${items}</div><button type="button" class="arr r" aria-label="Scroll on" hidden>${CH(1)}</button></div>`;

  function home(){
    let h=cases.map((c,i)=>`<section class="rowx" id="row-${c.id}" aria-labelledby="rh-${c.id}"><div class="rowx-h pad"><h2 id="rh-${c.id}">${esc(c.name)}</h2><span>${esc(c.hint)}</span>${ZIPS[c.id]?`<a class="more zipl" href="${esc(ZIPS[c.id].file)}" download title="All ${fmt(c.items.length)} as one ZIP, ${mb(ZIPS[c.id].bytes)}">${ZIP}<span>Download all</span></a>`:''}<button type="button" class="more" data-c="${c.id}">See all ${fmt(c.items.length)}</button></div>${rail(c.items.map(card).join(''))}</section>`+(i===1?MAPSEC:'')).join('');
    if(cases.length<2)h+=MAPSEC;
    dropMap();$('#shelves').innerHTML=h;wire();watchMap();
  }

  function grid(){
    const c=cases.find(x=>x.id===st.shelf);
    const q=st.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const v=(c?c.items:all).filter(f=>q.every(w=>f._h.includes(w)));if(c&&c.az)v.sort((a,b)=>a.title.localeCompare(b.title));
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
      r.addEventListener('scroll',upd,{passive:true});upd();
      w.closest('.rowx')?.addEventListener('contentvisibilityautostatechange',upd);});
  }

  function open(id){
    const f=all.find(x=>x.id===id),d=$('#sheet');if(!f){st.b='';writeHash();return}
    const more=(f._case?f._case.items:[]).filter(x=>x!==f);
    d.innerHTML=`<div class="sh-top"><div class="spot-bg" style="background-image:url('${esc(f.mid||f.cover)}')"></div><div class="sh-book" role="img" aria-label="Cover of ${esc(f.title)}">${book(f,'',1.2,false)}</div><div>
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
    if(e.target.closest('[data-rand]')){const f=all[Math.floor(Math.random()*all.length)];if(f)open(f.id);return}
    if(e.target.closest('[data-all]')){gallery();return}
    if(e.target.closest('[data-map]')){if(st.shelf||st.q){st.shelf='';st.q='';$('#q').value='';draw()}const m=$('#map');if(m)m.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'});return}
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
  const HUE={himalaya:'#ABAFEA',states:'#6CCB93',wildlife:'#E0A03A',india:'#F0906A',world:'#7FCBC9',surf:'#5DB2E8',special:'#E59AC0',trail:'#C9C4B5'};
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
  let t;$('#q').oninput=e=>{clearTimeout(t);t=setTimeout(()=>{st.q=e.target.value;draw();if(st.q)toFind()},140)};
  Promise.all([(window.GBF||fetch('files.json',{cache:'no-cache'})).then(r=>r.ok?r.json():[]).catch(()=>[]),fetch('zips.json',{cache:'no-cache'}).then(r=>r.ok?r.json():{}).catch(()=>({}))]).then(([list,z])=>{ZIPS=z&&typeof z==='object'?z:{};
    all=(Array.isArray(list)?list:[]).filter(f=>f&&f.title&&f.file).map(f=>({...f,_h:[f.title,f.region,f.country,f.blurb,(f.tags||[]).join(' '),K[f.kind]?.one].join(' ').toLowerCase()}));
    shelve();hero();draw();footer();ld();
    if(st.b)open(st.b);
  });
})();
