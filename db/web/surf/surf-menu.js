/* Bro Knows A Spot — Tide charts: detailed main menu.
   Self-attaching: swaps the plain header links for four panels and a phone drawer.
   Reads the page's own state (S.regions, S.stats) and drives its existing controls. */
(()=>{
  const top=document.getElementById('top'),old=top&&top.querySelector('.tlinks');
  if(!top||!old||typeof S==='undefined')return;
  const q=(s,r=document)=>r.querySelector(s),qa=(s,r=document)=>[...r.querySelectorAll(s)];
  const calm=()=>matchMedia('(prefers-reduced-motion:reduce)').matches;
  const NOW=new Date().getMonth(),MO=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  const SEA=['Off-season','Works','Peak now'];
  const P=[['breaks','Breaks'],['regions','Regions'],['plan','Plan a trip'],['schools','Schools']];
  const nav=document.createElement('nav');nav.className='snav';nav.id='snav';nav.setAttribute('aria-label','Main menu');
  nav.innerHTML=P.map(([k,l])=>`<button type="button" data-p="${k}" aria-expanded="false" aria-controls="smega">${l}</button>`).join('');
  old.replaceWith(nav);
  const burger=document.createElement('button');burger.type='button';burger.className='sm-burger';burger.id='sm-burger';burger.setAttribute('aria-expanded','false');burger.setAttribute('aria-controls','smega');burger.innerHTML='<i aria-hidden="true"></i><span>Menu</span>';
  top.appendChild(burger);
  const mega=document.createElement('div');mega.className='smega';mega.id='smega';mega.hidden=true;
  top.after(mega);
  const item=(a,label,meta='',pv='')=>`<button type="button" class="sm-i" data-a="${esc(a)}"${pv?` data-pv="${esc(pv)}"`:''}><span>${esc(label)}</span>${meta}</button>`;
  const prev=(k,title,text,stats='')=>`<div class="sm-prev" data-prev="${k}"><b>${esc(title)}</b><p>${esc(text)}</p><div class="sm-stats">${stats}</div></div>`;
  const stat=(n,l)=>`<span><strong>${fmtNum(n)}</strong> ${l}</span>`;
  let built=false;
  function build(){
    const st=S.stats||{},regs=S.regions||[];
    const conts=[...new Set(regs.map(r=>r.continent))];
    const peak=m=>regs.filter(r=>(r.seasons_m||[])[m]===2).length;
    const world=stat(st.spots,'breaks')+stat(st.countries,'countries')+stat(st.schools,'schools');
    const sec={
      breaks:prev('breaks','Every break, one ocean map','Filter by the kind of wave or by how long you have been surfing, or see what is working right now.',world)+
        `<div class="sm-body">
          <div class="sm-col"><h4>Surf now</h4>${item('dm:now','Best right now')}${item('dm:dawn','Tomorrow at dawn')}${item('dm:peak4d','Best window in 4 days')}${item('near','Breaks near me')}</div>
          <div class="sm-col"><h4>By kind of wave</h4>${Object.entries(TY).map(([k,l])=>item('type:'+k,l)).join('')}${item('type:','All breaks')}</div>
          <div class="sm-col"><h4>By level</h4>${Object.entries(LV).map(([k,l])=>item('lvl:'+k,l)).join('')}${item('go:explore','Open the ocean map')}${item('lineup','My saved lineup')}</div>
          ${(st.by_continent||[]).length?`<div class="sm-col"><h4>By part of the world</h4>${st.by_continent.map(c=>item('cont:'+c.continent,c.continent,`<small>${fmtNum(c.spots)}</small>`)).join('')}</div>`:''}
        </div>`,
      regions:prev('regions','30 surf regions','Each region has its season, water temperature, history and the breaks worth the trip. Hover one to preview it.',stat(regs.length,'regions')+stat(regs.filter(r=>(r.seasons_m||[])[NOW]===2).length,'at peak in '+MO[NOW]))+
        `<div class="sm-body">${conts.map(c=>`<div class="sm-col"><h4>${esc(c)}</h4>${regs.filter(r=>r.continent===c).map(r=>{const m=(r.seasons_m||[])[NOW]??1;return item('reg:'+r.slug,r.name,`<small class="sea v${m}">${SEA[m]}</small>`,r.slug)}).join('')}</div>`).join('')}</div>`,
      plan:prev('plan','Pick a month, find a coast','The planner matches the month you can travel with the regions that are in season then.',stat(peak(NOW),'regions at peak now')+stat(st.stories,'stories'))+
        `<div class="sm-body">
          <div class="sm-col" style="grid-column:1/-1"><h4>When can you go?</h4><div class="sm-months">${MO.map((m,i)=>`<button type="button" data-a="month:${i}"${i===NOW?' class="cur"':''}>${m}<small>${peak(i)} at peak</small></button>`).join('')}</div><p class="sm-note">Counts are regions in peak season that month. ${MO[NOW]} is outlined.</p></div>
          <div class="sm-col" style="grid-column:1/-1"><div class="sm-cards">
            ${[['planner','Trip planner','Month, water temperature and style of trip'],['styles','Ways to surf','Longboard, reef passes, cold water and more'],['seasons','Season calendar','Every region across the twelve months'],['stories','Stories','History and people behind the breaks'],['howto','Read a forecast','What swell, period, wind and tide mean']].filter(x=>document.getElementById(x[0])).map(x=>`<button type="button" class="sm-card" data-a="go:${x[0]}"><b>${x[1]}</b><small>${x[2]}</small></button>`).join('')}
          </div></div>
        </div>`,
      schools:prev('schools','Lessons, boards and camps','Surf schools, rentals, camps and shops near the breaks, with direct contacts where we have them.',stat(st.schools,'listed')+stat(st.schools_with_contact,'with direct contact'))+
        `<div class="sm-body">
          <div class="sm-col"><h4>What you need</h4>${qa('#sch-kinds button').map(b=>item('kind:'+b.dataset.k,b.dataset.k?b.textContent.trim():'Everything')).join('')}</div>
          ${conts.map(c=>{const l=regs.filter(r=>r.continent===c&&r.school_count>0);return l.length?`<div class="sm-col"><h4>${esc(c)}</h4>${l.map(r=>item('sch:'+r.slug,r.name,`<small>${fmtNum(r.school_count)}</small>`,r.slug)).join('')}</div>`:''}).join('')}
        </div>`};
    mega.innerHTML=P.map(([k,l])=>`<section class="sm-p" data-p="${k}"><button type="button" class="sm-acc" aria-expanded="false">${l}</button>${sec[k]}</section>`).join('');
    qa('.sm-prev',mega).forEach(el=>{el.dataset.base=el.innerHTML});
    built=regs.length>0;
  }
  function preview(el){
    const sec=el.closest('.sm-p'),pv=sec&&q('.sm-prev',sec);if(!pv)return;
    const r=el.dataset.pv&&(S.regions||[]).find(x=>x.slug===el.dataset.pv);
    if(!r){pv.innerHTML=pv.dataset.base;return}
    const m=(r.seasons_m||[])[NOW]??1,tops=(r.top_spots||[]).slice(0,3).map(t=>t.name).join(', ');
    pv.innerHTML=`${r.photo_url?`<img src="${esc(r.photo_url)}" alt="" onerror="this.remove()">`:''}<b>${esc(r.name)}</b><p>${esc(r.tagline||'')}</p><div class="sm-stats"><span><strong>${SEA[m]}</strong></span>${stat(r.spot_count,'breaks')}${stat(r.school_count,'schools')}${r.water_temp_c?`<span>Water ${esc(r.water_temp_c)}</span>`:''}${tops?`<span>Known for ${esc(tops)}</span>`:''}</div>`;
  }
  const go=id=>{const t=document.getElementById(id);if(t)t.scrollIntoView({behavior:calm()?'auto':'smooth',block:'start'})};
  const setSel=(id,v)=>{const s=document.getElementById(id);if(s){s.value=v;s.dispatchEvent(new Event('change',{bubbles:true}))}};
  const press=sel=>{const b=q(sel);if(b)b.click();return !!b};
  function act(a){
    const i=a.indexOf(':'),k=i<0?a:a.slice(0,i),v=i<0?'':a.slice(i+1);
    close();
    if(k==='go')go(v);
    else if(k==='dm'){press(`#d-tabs button[data-dm="${v}"]`);go('dispatch')}
    else if(k==='near'){go('dispatch');press('#d-near-btn')||press('#near-btn')}
    else if(k==='type'){setSel('exp-type',v);go('explore')}
    else if(k==='lvl'){press(`#lvl button[data-l="${v}"]`);go('explore')}
    else if(k==='cont'){press(`#exp-ctabs [data-c="${CSS.escape(v)}"]`);go('explore')}
    else if(k==='lineup')press('#lineup-btn');
    else if(k==='reg')location.hash='#r/'+v;
    else if(k==='month'){press(`#pl-months button[data-pm="${v}"]`);go('planner')}
    else if(k==='kind'){press(`#sch-kinds button[data-k="${v}"]`);go('schools')}
    else if(k==='sch'){setSel('sch-region',v);go('schools')}
  }
  const wide=()=>innerWidth>980;
  let cur=null,tIn=0,tOut=0;
  function place(){mega.style.setProperty('--sm-top',Math.round(top.getBoundingClientRect().bottom)+'px')}
  function open(p){
    if(!built)build();
    place();mega.hidden=false;cur=p;
    qa('.sm-p',mega).forEach(s=>s.classList.toggle('on',s.dataset.p===p));
    qa('button',nav).forEach(b=>b.setAttribute('aria-expanded',b.dataset.p===p));
  }
  function drawer(){
    if(!built)build();
    place();mega.hidden=false;cur='drawer';document.body.classList.add('lock');burger.setAttribute('aria-expanded','true');
  }
  function close(){
    if(mega.hidden)return;
    const wasDrawer=cur==='drawer';
    mega.hidden=true;cur=null;
    qa('button',nav).forEach(b=>b.setAttribute('aria-expanded','false'));burger.setAttribute('aria-expanded','false');
    if(wasDrawer&&!S.sel&&!S.selReg)document.body.classList.remove('lock');
  }
  nav.addEventListener('click',e=>{const b=e.target.closest('button[data-p]');if(!b)return;cur===b.dataset.p?close():open(b.dataset.p)});
  nav.addEventListener('pointerover',e=>{if(e.pointerType!=='mouse')return;const b=e.target.closest('button[data-p]');if(!b)return;clearTimeout(tOut);clearTimeout(tIn);tIn=setTimeout(()=>open(b.dataset.p),140)});
  nav.addEventListener('pointerout',()=>clearTimeout(tIn));
  [top,mega].forEach(el=>{
    el.addEventListener('pointerleave',e=>{if(e.pointerType!=='mouse'||!wide())return;clearTimeout(tOut);tOut=setTimeout(close,320)});
    el.addEventListener('pointerenter',()=>clearTimeout(tOut));
  });
  burger.addEventListener('click',()=>cur==='drawer'?close():drawer());
  mega.addEventListener('click',e=>{
    const acc=e.target.closest('.sm-acc');
    if(acc){const s=acc.parentElement,on=!s.classList.contains('open');qa('.sm-p',mega).forEach(x=>{x.classList.toggle('open',x===s&&on);q('.sm-acc',x).setAttribute('aria-expanded',x===s&&on)});return}
    const a=e.target.closest('[data-a]');if(a)act(a.dataset.a);
  });
  mega.addEventListener('pointerover',e=>{if(e.pointerType!=='mouse')return;const el=e.target.closest('.sm-i');if(el)preview(el)});
  mega.addEventListener('focusin',e=>{const el=e.target.closest('.sm-i');if(el)preview(el)});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!mega.hidden){const was=cur;close();(was==='drawer'?burger:q(`button[data-p="${was}"]`,nav))?.focus()}});
  document.addEventListener('pointerdown',e=>{if(!mega.hidden&&!mega.contains(e.target)&&!top.contains(e.target))close()});
  addEventListener('resize',()=>{if(!mega.hidden)close()});
  addEventListener('hashchange',close);
})();
