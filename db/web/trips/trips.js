/* Trips page: the 3D map hero (globe -> Sri Lanka's south coast), the day-by-day plan that drives the camera,
   the departures list and the WhatsApp waitlist form. To add a trip, add an object to TRIPS. */
(function(){
  const WA='919063492584';
  const $=s=>document.querySelector(s);
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const calm=matchMedia('(prefers-reduced-motion:reduce)').matches;
  const TRIPS=[
    {status:'soon',title:'South Coast, Sri Lanka',sub:'Ahangama, Weligama, Mirissa, Hiriketiya',when:'February 2027',seats:'21 seats',statusText:'Dates soon',href:'#waitlist'},
    {status:'idea',title:'Your call',sub:'Mountains, islands, or somewhere nobody has heard of yet',when:'2027',seats:'Seats to be decided',statusText:'Suggest a spot',
     href:'https://wa.me/'+WA+'?text='+encodeURIComponent('Bro, the next trip should be to: ')}
  ];
  /* places on the map: [lng, lat, label, camera bearing] */
  const P={blr:[77.7068,13.1986,'Bengaluru',0],cmb:[79.8885,7.1764,'Colombo airport',0],aha:[80.3621,5.9735,'Ahangama',-18],wel:[80.4297,5.9737,'Weligama',14],mir:[80.4581,5.9482,'Mirissa',-24],hir:[80.7186,5.9618,'Hiriketiya',20]};
  /* day: [where, title, text, photo, focus]. focus is a place key, 'leg:N' (N = index in route.json) or 'all' */
  const DAYS=[
    ['Bengaluru to Ahangama','Land and settle','About an hour and a half in the air from Bengaluru to Colombo, then the airport pickup and the drive south, 165 km down the west coast. Claim your room, toes in the water by sunset, first dinner out together.','img/stay.jpg','leg:0'],
    ['Ahangama','Ease in','Slow morning, your surf lesson at Weligama bay, a café crawl through Ahangama and the first proper sunset session.','img/ahangama.jpg','aha'],
    ['Ahangama to Weligama','Move east','Scooter convoy up the coast to the Weligama base, 9 km. Golden-hour swim, then the party chapter opens.','img/scooter.jpg','leg:1'],
    ['Weligama','Beach day','A full beach day, then out to the Mirissa beach clubs for the first big night.','img/party.jpg','wel'],
    ['Mirissa','The big one','Secret Beach and Coconut Tree Hill in the morning, a long lazy afternoon, then the night everyone flies here for.','img/mirissa.jpg','mir'],
    ['Weligama to Hiriketiya','Reset','Recovery brunch, the scenic 40 km coastal drive east, sunset yoga in the last villa and an early night.','img/tuktuk.jpg','leg:3'],
    ['Hiriketiya','Stillness','Horseshoe bay, jungle walks and your spa session. Then a farewell night and one last look at the coast.','img/self.jpg','hir'],
    ['Back to Colombo','Last swim','Slow morning, a final swim and the airport transfer home, already planning the next one.','img/closing.jpg','all']
  ];
  const OVER={w:'The route',t:'Colombo, then four towns on one coast road',p:'A short flight from Bengaluru to Colombo. We pick you up at the airport and drive south together. After that every move is a short scooter ride. Pick a day to fly there.',img:'img/hero.jpg'};

  /* ---------- day strip and card ---------- */
  const strip=$('#dstrip'),card=$('#dcard');let cur=-1;
  strip.innerHTML='<button type="button" data-d="-1" aria-pressed="true"><b>Route</b><span>Overview</span></button>'+DAYS.map((d,i)=>`<button type="button" data-d="${i}" aria-pressed="false"><b>Day ${i+1}</b><span>${esc(d[0].replace(/^.* to /,'To '))}</span></button>`).join('');
  function setDay(i,fromUser){
    i=Math.max(-1,Math.min(DAYS.length-1,i));cur=i;const d=DAYS[i];
    $('#dc-w').textContent=d?`Day ${i+1}. ${d[0]}`:OVER.w;$('#dc-t').textContent=d?d[1]:OVER.t;$('#dc-p').textContent=d?d[2]:OVER.p;
    const im=$('#dc-img');im.src=d?d[3]:OVER.img;
    $('#dc-prev').disabled=i<0;const nx=$('#dc-next');nx.textContent=i<0?'Start with day 1':i===DAYS.length-1?'Back to the route':'Next day';
    [...strip.children].forEach(b=>{const on=Number(b.dataset.d)===i;b.setAttribute('aria-pressed',on);if(on&&fromUser)b.scrollIntoView({block:'nearest',inline:'center',behavior:calm?'auto':'smooth'})});
    fly(d?d[4]:'over');
  }
  strip.addEventListener('click',e=>{const b=e.target.closest('button[data-d]');if(b)setDay(Number(b.dataset.d),true)});
  $('#dc-prev').onclick=()=>setDay(cur-1,true);
  $('#dc-next').onclick=()=>setDay(cur===DAYS.length-1?-1:cur+1,true);
  document.querySelectorAll('.towns button[data-day]').forEach(b=>b.onclick=()=>{$('#plan').scrollIntoView({behavior:calm?'auto':'smooth'});setDay(Number(b.dataset.day)-1,true)});
  DAYS.forEach(d=>{const im=new Image();im.src=d[3]});

  /* ---------- the map ---------- */
  let map=null,legs=null,ready=false,pending=null;const pins={};
  const wide=()=>innerWidth>=900;
  const pad=()=>wide()?{left:Math.min(innerWidth*.42,720),right:40,top:90,bottom:Math.min(innerHeight*.36,330)}:{left:28,right:28,top:70,bottom:190};
  const bounds=cs=>{let a=180,b=90,c=-180,d=-90;cs.forEach(([x,y])=>{a=Math.min(a,x);b=Math.min(b,y);c=Math.max(c,x);d=Math.max(d,y)});return [[a,b],[c,d]]};
  function fly(f){
    if(!ready){pending=f;return}
    const go=o=>calm?map.jumpTo(o):map.flyTo({...o,duration:o.duration||2600,essential:true,curve:1.3});
    const fit=(cs,bearing,pitch)=>{const c=map.cameraForBounds(bounds(cs),{padding:pad(),bearing});if(c)go({center:c.center,zoom:Math.min(c.zoom,13.4),bearing,pitch})};
    let act=[-1],on=null;
    if(f==='over'||f==='all'){fit(legs.flatMap(l=>l.c),24,48);act=f==='all'?[0,1,2,3]:[-1]}
    else if(f.startsWith('leg:')){const n=Number(f.slice(4));act=n===3?[2,3]:[n];fit((n===0?FL:[]).concat(act.flatMap(k=>legs[k].c)),n===0?14:8,n===0?38:58)}
    else{const p=P[f];on=f;const q=pad();go({center:[p[0],p[1]],zoom:wide()?13.3:12.8,pitch:64,bearing:p[3],offset:[(q.left-q.right)/2,(q.top-q.bottom)/2]})}
    {const a=f==='leg:0'||f==='all'||f==='over';map.setPaintProperty('air','line-color',f==='leg:0'||f==='all'?'#7CF0AC':'#F2E9CE');map.setPaintProperty('air','line-width',f==='leg:0'||f==='all'?3.5:2);if(!airOn&&a){airOn=true;air(1)}}
    map.setFilter('rt-act',['in',['get','i'],['literal',act]]);map.setFilter('rt-glow',['in',['get','i'],['literal',act]]);
    Object.keys(pins).forEach(k=>pins[k].classList.toggle('on',k===on));
  }
  const R=Math.PI/180,gc=(a,b,n)=>{const v=p=>[Math.cos(p[1]*R)*Math.cos(p[0]*R),Math.cos(p[1]*R)*Math.sin(p[0]*R),Math.sin(p[1]*R)],A=v(a),B=v(b),w=Math.acos(A[0]*B[0]+A[1]*B[1]+A[2]*B[2]),o=[];
    for(let i=0;i<=n;i++){const t=i/n,s1=Math.sin((1-t)*w)/Math.sin(w),s2=Math.sin(t*w)/Math.sin(w),x=s1*A[0]+s2*B[0],y=s1*A[1]+s2*B[1],z=s1*A[2]+s2*B[2];o.push([Math.atan2(y,x)/R,Math.atan2(z,Math.hypot(x,y))/R])}return o};
  const FL=gc(P.blr,P.cmb,80);let airOn=false;
  const air=n=>{if(map&&map.getSource('air'))map.getSource('air').setData({type:'Feature',geometry:{type:'LineString',coordinates:FL.slice(0,Math.max(2,Math.round(n*FL.length)))}})};
  function boot(){
    const box=$('#gl');if(!box||!window.maplibregl)return;
    try{
      map=new maplibregl.Map({container:box,attributionControl:false,center:[78.6,11.5],zoom:wide()?3.6:2.8,pitch:0,bearing:0,maxPitch:75,
        pixelRatio:Math.min(devicePixelRatio||1,1.5),fadeDuration:0,scrollZoom:false,keyboard:false,doubleClickZoom:false,
        interactive:!matchMedia('(pointer:coarse)').matches,
        style:{version:8,projection:{type:'globe'},
          sky:{'sky-color':'#0B1512','horizon-color':'#3B6B58','fog-color':'#16241D','sky-horizon-blend':.7,'horizon-fog-blend':.8,'fog-ground-blend':.55,'atmosphere-blend':['interpolate',['linear'],['zoom'],0,1,5,.9,8,0]},
          sources:{sat:{type:'raster',tiles:['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],tileSize:256,maxzoom:17},
            dem:{type:'raster-dem',tiles:['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'],encoding:'terrarium',tileSize:256,maxzoom:12}},
          layers:[{id:'bg',type:'background',paint:{'background-color':'#0B1512'}},{id:'sat',type:'raster',source:'sat',paint:{'raster-brightness-max':.9,'raster-saturation':-.08,'raster-contrast':.1,'raster-fade-duration':0}}]}});
    }catch(e){return}
    map.on('error',()=>{});
    Promise.all([fetch('route.json?v=1').then(r=>r.json()),new Promise(r=>map.once('load',r))]).then(([rt])=>{
      legs=rt.legs;
      map.addSource('rt',{type:'geojson',data:{type:'FeatureCollection',features:legs.map((l,i)=>({type:'Feature',properties:{i},geometry:{type:'LineString',coordinates:l.c}}))}});
      const lay={'line-cap':'round','line-join':'round'};
      map.addLayer({id:'rt-case',type:'line',source:'rt',layout:lay,paint:{'line-color':'#0E120F','line-width':6,'line-opacity':.7}});
      map.addLayer({id:'rt-all',type:'line',source:'rt',layout:lay,paint:{'line-color':'#F2E9CE','line-width':2.2,'line-dasharray':[.2,2.2]}});
      map.addLayer({id:'rt-glow',type:'line',source:'rt',layout:lay,filter:['in',['get','i'],['literal',[-1]]],paint:{'line-color':'#3FA56B','line-width':16,'line-blur':12,'line-opacity':.6}});
      map.addLayer({id:'rt-act',type:'line',source:'rt',layout:lay,filter:['in',['get','i'],['literal',[-1]]],paint:{'line-color':'#7CF0AC','line-width':4.5}});
      map.addSource('air',{type:'geojson',data:{type:'Feature',geometry:{type:'LineString',coordinates:FL.slice(0,2)}}});
      map.addLayer({id:'air',type:'line',source:'air',layout:lay,paint:{'line-color':'#F2E9CE','line-width':2,'line-dasharray':[2,1.6]}});
      Object.entries(P).forEach(([k,p])=>{const el=document.createElement('button');el.type='button';el.className='pin'+(k==='cmb'||k==='blr'?' air':'');el.innerHTML='<i></i><b>'+esc(p[2])+'</b>';
        el.onclick=()=>{const i=DAYS.findIndex(d=>d[4]===k);setDay(i<0?0:i,true)};pins[k]=el;new maplibregl.Marker({element:el,anchor:'bottom'}).setLngLat([p[0],p[1]]).addTo(map)});
      const far=()=>box.classList.toggle('far',map.getZoom()<10.6);map.on('zoom',far);far();
      try{map.setTerrain({source:'dem',exaggeration:1.6})}catch(e){}
      ready=true;$('#tmap').classList.add('live');$('#h-cred').textContent='Imagery © Esri. Route © OpenStreetMap contributors';
      const f=pending||'over';pending=null;
      /* one flight on arrival: from the globe down to the coast */
      if(f==='over'&&!calm){const c=map.cameraForBounds(bounds(legs.flatMap(l=>l.c)),{padding:pad(),bearing:24});
        setTimeout(()=>{if(cur>=0||!c)return;airOn=true;map.flyTo({center:c.center,zoom:c.zoom,bearing:24,pitch:48,duration:7000,curve:1.5,essential:true});
          /* the flight line draws once, from Bengaluru to Colombo, while the camera comes down */
          let t0=null;const st=now=>{if(t0==null)t0=now;const t=Math.min(1,(now-t0)/3600);air(t*(2-t));if(t<1)requestAnimationFrame(st)};requestAnimationFrame(st)},700)}
      else{if(calm){airOn=true;air(1)}fly(f)}
    }).catch(()=>{});
  }
  /* load the map library after the page has painted, so text and photo come first */
  (function(){const c=document.createElement('canvas');if(!(c.getContext('webgl2')||c.getContext('webgl')))return;
    const go=()=>{const l=document.createElement('link');l.rel='stylesheet';l.href='vendor/maplibre-gl.css';document.head.append(l);
      const s=document.createElement('script');s.src='vendor/maplibre-gl.js';s.onload=boot;document.head.append(s)};
    document.readyState==='complete'?go():addEventListener('load',go)})();

  /* ---------- departures ---------- */
  const board=$('#board-rows');
  if(board)board.innerHTML=TRIPS.map(t=>{const ext=/^https?:/.test(t.href);
    return `<a class="b-row" href="${esc(t.href)}"${ext?' target="_blank" rel="noopener"':''}><span class="ds"><b>${esc(t.title)}</b><small>${esc(t.sub)}</small></span><span>${esc(t.when)}</span><span>${esc(t.seats)}</span><span class="st ${esc(t.status)}">${esc(t.statusText)}</span></a>`}).join('');

  /* ---------- header state and active section ---------- */
  const top=$('#top');const onS=()=>top.classList.toggle('scrolled',scrollY>8);addEventListener('scroll',onS,{passive:true});onS();
  const links=[...document.querySelectorAll('.tnav a[href^="#"]')],secs=links.map(a=>$(a.getAttribute('href'))).filter(Boolean);
  if('IntersectionObserver' in window&&secs.length){const io=new IntersectionObserver(es=>{const v=es.filter(e=>e.isIntersecting).sort((a,b)=>b.intersectionRatio-a.intersectionRatio);
    if(v.length)links.forEach(a=>a.classList.toggle('on',a.getAttribute('href')==='#'+v[0].target.id))},{rootMargin:'-25% 0px -55% 0px',threshold:[0,.25,.5]});secs.forEach(s=>io.observe(s))}

  /* ---------- waitlist: opens WhatsApp with the message filled in ---------- */
  const f=$('#wl-form'),err=$('#wl-err');
  if(f)f.addEventListener('submit',e=>{e.preventDefault();const el=f.elements,name=el.name.value.trim(),city=el.city.value.trim(),n=el.n.value;
    if(!name){err.hidden=false;el.name.focus();return}err.hidden=true;
    const msg=`Hey! Put me on the South Coast (Feb 2027) waitlist.\nName: ${name}${city?`\nCity: ${city}`:''}\nComing: ${n}`;
    window.open('https://wa.me/'+WA+'?text='+encodeURIComponent(msg),'_blank','noopener')});
})();
