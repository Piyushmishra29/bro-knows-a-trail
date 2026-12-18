/* Trips hub: renders the 8-day itinerary (#days) and departures board (#board-rows),
   runs scroll reveals, header scroll state, active section highlighting,
   interactive itinerary photos, split-flap settle, and WhatsApp waitlist form.
   To add a trip, add an object to TRIPS. status: 'open' | 'soon' | 'idea'. */
(function(){
  const WA='919063492584';
  const TRIPS=[
    {code:'BKAS 001',status:'soon',title:'South Coast, Sri Lanka',
     sub:'Ahangama · Weligama · Mirissa · Hiriketiya',when:'Feb 2027',seats:'21',
     statusText:'Dates soon',href:'#waitlist'},
    {code:'BKAS 002',status:'idea',title:'Your call',
     sub:'Mountains, islands, or somewhere nobody has heard of yet',when:'2027',seats:'TBD',
     statusText:'Suggest a spot →',
     href:'https://wa.me/'+WA+'?text='+encodeURIComponent('Bro, the next trip should be to: ')}
  ];
  const DAYS=[
    ['Ahangama','Land and settle','Airport pickup and the drive south. Claim your room, toes in the water by sunset, first dinner out together.','img/stay.jpg','Arrival at the Ahangama villa'],
    ['Ahangama','Ease in','Slow morning, your surf lesson at Weligama bay, a café crawl through Ahangama and the first proper sunset session.','img/ahangama.jpg','Morning water in Ahangama'],
    ['To Weligama','Move east','Scooter convoy up the coast to the Weligama base. Golden-hour swim, then the party chapter opens.','img/scooter.jpg','A scooter each, all week'],
    ['Weligama','Beach day','A full beach day, then out to the Mirissa beach clubs for the first big night.','img/party.jpg','First big night on the coast'],
    ['Mirissa','The big one','Secret Beach and Coconut Tree Hill in the morning, a long lazy afternoon, then the night everyone flies here for.','img/mirissa.jpg','Mirissa harbour & coast'],
    ['To Hiriketiya','Reset','Recovery brunch, the scenic coastal drive east, sunset yoga in the last villa and an early night.','img/tuktuk.jpg','Coastal drive east'],
    ['Hiriketiya','Stillness','Horseshoe bay, jungle walks and your spa session. Then a farewell night and one last look at the coast.','img/self.jpg','Sauna, spa & stillness'],
    ['Departure','Last swim','Slow morning, a final swim and the airport transfer home, already planning the next one.','img/closing.jpg','One last look at sunset']
  ];
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const reducedMotion=matchMedia('(prefers-reduced-motion:reduce)').matches;

  const daysEl=document.getElementById('days');
  if(daysEl){
    daysEl.innerHTML=DAYS.map((d,i)=>{
      const num=String(i+1).padStart(2,'0');
      return `<li class="rv" tabindex="0" data-idx="${i}"><span class="d-n"><small>Day</small>${num}</span><div><p class="d-w">${esc(d[0])}</p><h3>${esc(d[1])}</h3><p>${esc(d[2])}</p></div></li>`;
    }).join('');
  }

  // interactive itinerary photo swap on hover/focus
  const itinImg=document.getElementById('itin-img'),itinCap=document.getElementById('itin-cap');
  if(daysEl&&itinImg&&itinCap){
    let swapTimer=0;
    const setDay=idx=>{
      const d=DAYS[idx];if(!d)return;
      [...daysEl.children].forEach((li,j)=>li.classList.toggle('active',j===idx));
      const src=d[3],cap=d[4];
      if(itinImg.getAttribute('src')===src&&itinCap.textContent===cap)return;
      clearTimeout(swapTimer);
      if(reducedMotion){
        itinImg.src=src;itinCap.textContent=cap;
      }else{
        itinImg.classList.add('swap');
        swapTimer=setTimeout(()=>{
          itinImg.src=src;itinCap.textContent=cap;
          itinImg.classList.remove('swap');
        },140);
      }
    };
    // preload day photos gently
    DAYS.forEach(d=>{const im=new Image();im.src=d[3];});
    daysEl.addEventListener('mouseover',e=>{
      const li=e.target.closest('li[data-idx]');
      if(li) setDay(Number(li.dataset.idx));
    });
    daysEl.addEventListener('focusin',e=>{
      const li=e.target.closest('li[data-idx]');
      if(li) setDay(Number(li.dataset.idx));
    });
  }

  const boardEl=document.getElementById('board-rows');
  if(boardEl){
    boardEl.innerHTML=TRIPS.map(t=>{
      const ext=/^https?:/.test(t.href);
      return `<a class="b-row rv" role="row" href="${esc(t.href)}"${ext?' target="_blank" rel="noopener"':''}>`
        +`<span class="fl" role="cell">${esc(t.code)}</span>`
        +`<span class="ds" role="cell">${esc(t.title)}<small>${esc(t.sub)}</small></span>`
        +`<span role="cell">${esc(t.when)}</span>`
        +`<span role="cell">${esc(t.seats)}</span>`
        +`<span class="st ${esc(t.status)}" role="cell">${t.status==='soon'?'<i></i>':''}<span data-flap="${esc(t.statusText)}">${esc(t.statusText)}</span></span>`
        +`</a>`;
    }).join('');
  }

  // header scroll state
  const topEl=document.getElementById('top');
  if(topEl){
    const onScroll=()=>topEl.classList.toggle('scrolled',scrollY>8);
    addEventListener('scroll',onScroll,{passive:true});
    onScroll();
  }

  // scroll reveals (run after dynamic sections are inserted)
  const rvs=document.querySelectorAll('.rv');
  if(!('IntersectionObserver' in window)||reducedMotion){
    rvs.forEach(el=>el.classList.add('in'));
  }else{
    const io=new IntersectionObserver(entries=>{
      entries.forEach(entry=>{
        if(entry.isIntersecting){
          entry.target.classList.add('in');
          io.unobserve(entry.target);
        }
      });
    },{rootMargin:'0px 0px -8% 0px'});
    rvs.forEach(el=>io.observe(el));
  }

  // active nav link highlighting
  const navLinks=[...document.querySelectorAll('.tnav a[href^="#"]')];
  const sections=navLinks.map(a=>document.querySelector(a.getAttribute('href'))).filter(Boolean);
  if('IntersectionObserver' in window&&sections.length){
    const setActive=id=>navLinks.forEach(a=>a.classList.toggle('on',a.getAttribute('href')==='#'+id));
    const navIo=new IntersectionObserver(entries=>{
      const vis=entries.filter(e=>e.isIntersecting).sort((a,b)=>b.intersectionRatio-a.intersectionRatio);
      if(vis.length) setActive(vis[0].target.id);
    },{rootMargin:'-25% 0px -55% 0px',threshold:[0,0.25,0.5]});
    sections.forEach(s=>navIo.observe(s));
  }

  // subtle split-flap settle on #departures
  const depEl=document.getElementById('departures');
  if(depEl&&!reducedMotion&&'IntersectionObserver' in window){
    const chars='ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789';
    const settle=()=>{
      const flaps=depEl.querySelectorAll('[data-flap]');
      const start=performance.now(),dur=520;
      const tick=now=>{
        const p=Math.min(1,(now-start)/dur);
        flaps.forEach(el=>{
          const target=el.getAttribute('data-flap')||'';
          const fixed=Math.floor(p*target.length);
          let out='';
          for(let i=0;i<target.length;i++){
            const ch=target[i];
            if(i<fixed||ch===' '||ch==='→') out+=ch;
            else out+=chars[Math.floor(Math.random()*chars.length)];
          }
          el.textContent=out;
        });
        if(p<1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    };
    const depIo=new IntersectionObserver(entries=>{
      if(entries.some(e=>e.isIntersecting)){
        settle();
        depIo.disconnect();
      }
    },{threshold:0.2});
    depIo.observe(depEl);
  }

  // waitlist live IATA-style origin + WhatsApp submit
  const f=document.getElementById('wl-form'),err=document.getElementById('wl-err'),wpRoute=document.getElementById('wp-route');
  const IATA={
    bengaluru:'BLR',bangalore:'BLR',mumbai:'BOM',bombay:'BOM',
    delhi:'DEL','new delhi':'DEL',gurgaon:'DEL',noida:'DEL',
    goa:'GOI',hyderabad:'HYD',chennai:'MAA',pune:'PNQ',
    kolkata:'CCU',kochi:'COK',cochin:'COK',jaipur:'JAI',
    ahmedabad:'AMD',chandigarh:'IXC'
  };
  const toCode=raw=>{
    const clean=raw.trim().toLowerCase().replace(/\s+/g,' ');
    if(!clean) return 'YOU';
    if(IATA[clean]) return IATA[clean];
    const letters=clean.replace(/[^a-z]/g,'').toUpperCase();
    return letters?letters.slice(0,3):'YOU';
  };
  if(f&&wpRoute&&f.elements.city){
    const syncRoute=()=>{wpRoute.textContent=`${toCode(f.elements.city.value)} → CMB`;};
    f.elements.city.addEventListener('input',syncRoute);
    syncRoute();
  }
  if(f) f.addEventListener('submit',e=>{
    e.preventDefault();
    const el=f.elements,name=el.name.value.trim(),city=el.city.value.trim(),n=el.n.value;
    if(!name){err.hidden=false;el.name.focus();return}
    err.hidden=true;
    const msg=`Hey! Put me on the South Coast (Feb 2027) waitlist.\nName: ${name}${city?`\nCity: ${city}`:''}\nComing: ${n}`;
    window.open('https://wa.me/'+WA+'?text='+encodeURIComponent(msg),'_blank','noopener');
  });
})();
