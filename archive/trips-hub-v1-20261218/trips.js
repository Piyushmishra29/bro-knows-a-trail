/* Trips hub: renders the day list and the trip grid, runs reveals and the WhatsApp waitlist form.
   To add a trip, add an object to TRIPS. status: 'open' | 'soon' | 'idea'. */
(function(){
  const WA='919063492584';
  const TRIPS=[
    {k:'south-coast',status:'soon',no:'001',title:'South Coast',where:'Sri Lanka',when:'February 2027',
     blurb:'Eight days, four surf towns, three villas, 21 seats.',img:'img/hero.jpg',href:'#next',price:'₹50,000'},
    {k:'next',status:'idea',no:'002',title:'Your call',where:'Where next?',when:'2027',
     blurb:'Mountains, islands or somewhere nobody has heard of yet. Tell us and we might build it.',
     href:'https://wa.me/'+WA+'?text='+encodeURIComponent('Bro, the next trip should be to: ')}
  ];
  const DAYS=[
    ['Ahangama','Land and settle','Airport pickup and the drive south. Claim your room, toes in the water by sunset, first dinner out together.'],
    ['Ahangama','Ease in','Slow morning, your surf lesson at Weligama bay, a café crawl through Ahangama and the first proper sunset session.'],
    ['To Weligama','Move east','Scooter convoy up the coast to the Weligama base. Golden-hour swim, then the party chapter opens.'],
    ['Weligama','Beach day','A full beach day, then out to the Mirissa beach clubs for the first big night.'],
    ['Mirissa','The big one','Secret Beach and Coconut Tree Hill in the morning, a long lazy afternoon, then the night everyone flies here for.'],
    ['To Hiriketiya','Reset','Recovery brunch, the scenic coastal drive east, sunset yoga in the last villa and an early night.'],
    ['Hiriketiya','Stillness','Horseshoe bay, jungle walks and your spa session. Then a farewell night and one last look at the coast.'],
    ['Departure','Last swim','Slow morning, a final swim and the airport transfer home, already planning the next one.']
  ];
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

  const dl=document.getElementById('dlist');
  if(dl) dl.innerHTML=DAYS.map((d,i)=>`<li class="rv"><span class="d-n">Day ${i+1}</span><div><p class="d-where">${esc(d[0])}</p><h3>${esc(d[1])}</h3><p>${esc(d[2])}</p></div></li>`).join('');

  const tg=document.getElementById('tgrid');
  const badge={open:'Booking now',soon:'Dates soon',idea:'Open to ideas'};
  if(tg) tg.innerHTML=TRIPS.map(t=>{
    const ext=/^https?:/.test(t.href);
    return `<a class="tcard rv ${t.status}" href="${esc(t.href)}"${ext?' target="_blank" rel="noopener"':''}>
      <div class="tc-img"${t.img?` style="background-image:url('${esc(t.img)}')"`:''}>${t.img?'':'<span class="tc-q">?</span>'}<span class="tc-badge">${badge[t.status]}</span></div>
      <div class="tc-body"><p class="tc-meta">Trip Nº ${esc(t.no)} · ${esc(t.when)}</p><h3>${esc(t.title)}<small>${esc(t.where)}</small></h3>
      <p>${esc(t.blurb)}</p><span class="tc-go">${t.price?esc(t.price)+' a head':'Suggest a spot'}<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14m-5-5 5 5-5 5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></span></div></a>`;
  }).join('');

  // reveal on scroll
  const els=document.querySelectorAll('.rv');
  if(!('IntersectionObserver' in window)||matchMedia('(prefers-reduced-motion:reduce)').matches){els.forEach(e=>e.classList.add('in'));}
  else{const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target)}}),{rootMargin:'0px 0px -8% 0px'});els.forEach(e=>io.observe(e));}

  // header shadow once scrolled
  const top=document.getElementById('top');
  const onS=()=>top.classList.toggle('scrolled',scrollY>8);addEventListener('scroll',onS,{passive:true});onS();

  // waitlist -> WhatsApp
  const f=document.getElementById('wl-form'),err=document.getElementById('wl-err');
  if(f) f.addEventListener('submit',e=>{
    e.preventDefault();
    const el=f.elements,name=el.name.value.trim(),city=el.city.value.trim(),n=el.n.value;
    if(!name){err.hidden=false;el.name.focus();return}
    err.hidden=true;
    const msg=`Hey! Put me on the South Coast (Feb 2027) waitlist.\nName: ${name}${city?`\nCity: ${city}`:''}\nComing: ${n}`;
    window.open('https://wa.me/'+WA+'?text='+encodeURIComponent(msg),'_blank','noopener');
  });
})();
