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
  /* places on the map: [lng, lat, label, camera bearing, camera zoom]. Bearings stay close to each other so the
     coast keeps one orientation from stop to stop: shoreline across the frame, land above it, sea below. */
  const P={blr:[77.7068,13.1986,'Bengaluru',0,8.5],cmb:[79.8885,7.1764,'Colombo airport',0,11.5],aha:[80.3621,5.9735,'Ahangama',22,14.3],wel:[80.4297,5.9737,'Weligama',8,13.9],mir:[80.4581,5.9482,'Mirissa',30,14.5],hir:[80.7078,5.9628,'Hiriketiya',6,15]};
  /* day: [where, title, text, photo, focus]. focus is a place key, 'leg:N' (N = index in route.json) or 'all' */
  const DAYS=[
    ['Bengaluru to Ahangama','Land and settle','About an hour and a half in the air from Bengaluru to Colombo, then the airport pickup and the drive south, 165 km down the west coast. Claim your room, toes in the water by sunset, first dinner out together.','img/t26/flight.jpg','leg:0'],
    ['Ahangama','Ease in','Slow morning, your surf lesson at Weligama bay, a café crawl through Ahangama and the first proper sunset session.','img/t26/surf1.jpg','aha'],
    ['Ahangama to Weligama','Move east','Scooter convoy up the coast to the Weligama base, 9 km. Golden-hour swim, then the party chapter opens.','img/scooter.jpg','leg:1'],
    ['Weligama','Beach day','A full beach day, then out to the Mirissa beach clubs for the first big night.','img/party.jpg','wel'],
    ['Mirissa','The big one','Secret Beach and Coconut Tree Hill in the morning, a long lazy afternoon, then the night everyone flies here for.','img/mirissa.jpg','mir'],
    ['Weligama to Hiriketiya','Reset','Recovery brunch, the scenic 40 km coastal drive east, sunset yoga in the last villa and an early night.','img/t26/tuk.jpg','leg:3'],
    ['Hiriketiya','Stillness','Horseshoe bay, jungle walks and your spa session. Then a farewell night and one last look at the coast.','img/self.jpg','hir'],
    ['Back to Colombo','Last swim','Slow morning, a final swim and the airport transfer home, already planning the next one.','img/closing.jpg','all']
  ];
  /* the card that opens above a stop on the map: [when, name, line, three things, photo] */
  const PLACE={
    blr:['Day 1','Bengaluru','Where most of us fly from. The flight to Colombo takes about an hour and a half.',[],''],
    cmb:['Day 1, arrival','Colombo airport','We meet you at arrivals and drive south together.',['Airport pickup','165 km by road'],''],
    aha:['Days 1 to 3. Two nights in a villa','Ahangama','Base camp. Reef breaks, slow mornings and the villa with the long table.',['Café crawl','Sunset session','First dinner out'],'img/ahangama.jpg'],
    wel:['Days 3 to 6. Three nights in a villa','Weligama','The learning bay. Your surf lesson happens here, and Mirissa is ten minutes away.',['Surf lesson','Golden-hour swim','Beach day'],'img/weligama.jpg'],
    mir:['Day 5. 6 km from the Weligama villa','Mirissa','Harbour colour, Secret Beach, Coconut Tree Hill and the loudest night of the trip.',['Secret Beach','Coconut Tree Hill','Beach clubs'],'img/mirissa.jpg'],
    hir:['Days 6 to 8. Two nights in a villa','Hiriketiya','The horseshoe cove where jungle meets swell. We end here on purpose.',['Sunset yoga','Spa session','Farewell night'],'img/hiriketiya.jpg']};
  /* what is there: two or three small cards that open beside the stop's card. [icon, title, line] */
  const HERE={
    aha:[['cup','Cafés','Two or three good ones, a short scooter ride apart','s-cafe1'],['wave','Surf','Reef breaks out front, boards to hire in town','s-surf1'],['steam','Massage and sauna','Both in town, for the slow afternoons','s-self']],
    wel:[['wave','Your surf lesson','One lesson is included, in the beginner bay','s-surf4'],['sun','Beach day','A full day on the sand, a swim at golden hour','s-weligama'],['moon','Nights out','Mirissa beach clubs, ten minutes away','s-party']],
    mir:[['palm','Coconut Tree Hill','The palm-covered headland above the bay'],['wave','Secret Beach','A morning swim away from the crowd'],['moon','Beach clubs','The big night of the trip','s-party']],
    hir:[['leaf','Yoga at the villa','Included, on the deck'],['steam','Spa session','One luxury session is included','s-self'],['sun','Horseshoe bay','Jungle walks and a calm swim','s-hiriketiya']]};
  const ICON={cup:'<path d="M5 9h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5zM16 10h2a2 2 0 0 1 0 5h-2M8 3v3M12 3v3"/>',
    wave:'<path d="M2 15c3 0 3-3 6-3s3 3 6 3 3-3 6-3M2 20c3 0 3-3 6-3s3 3 6 3 3-3 6-3M7 9c2-4 7-5 10-2-2 0-3 1-3 3"/>',
    steam:'<path d="M8 4c-2 3 2 4 0 7M12 4c-2 3 2 4 0 7M16 4c-2 3 2 4 0 7M4 15h16v2a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3z"/>',
    sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"/>',
    moon:'<path d="M20 14A8 8 0 1 1 10 4a6.5 6.5 0 0 0 10 10z"/>',
    palm:'<path d="M12 21c0-5 .5-8 2-11M14 10c-3-3-7-2-9 0 3-.5 6 0 9 0zM14 10c1-4 5-5 8-3-3 0-6 1-8 3zM14 10c3 0 6 2 6 5-2-2-4-4-6-5z"/>',
    leaf:'<path d="M5 19c0-9 5-14 15-14 0 10-5 15-14 15M5 19l8-8"/>'};
  /* per day: where you sleep, and how you move */
  const SLEEP=['Ahangama villa','Ahangama villa','Weligama villa','Weligama villa','Weligama villa','Hiriketiya villa','Hiriketiya villa',''];
  const MOVE=['Flight, then 165 km by road','','9 km by scooter','','6 km each way','40 km along the coast','','Transfer to Colombo airport'];
  const OVER={w:'The route',t:'Colombo, then four towns on one coast road',p:'A short flight from Bengaluru to Colombo. We pick you up at the airport and drive south together. After that every move is a short scooter ride. Pick a day to fly there.',img:'img/hero-m.jpg'};

  /* ---------- day strip and card ---------- */
  const strip=$('#dstrip'),card=$('#dcard');let cur=-1;
  strip.innerHTML='<button type="button" data-d="-1" aria-pressed="true"><b>Route</b><span>Overview</span></button>'+DAYS.map((d,i)=>`<button type="button" data-d="${i}" aria-pressed="false"><b>Day ${i+1}</b><span>${esc(d[0].replace(/^.* to /,'To '))}</span></button>`).join('');
  function setDay(i,fromUser,auto){
    if(!auto)tourStop();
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
  {const dl=$('#daylist');if(dl){dl.innerHTML=DAYS.map((d,i)=>`<li><p class="dy-n">Day ${i+1}</p><div><h3>${esc(d[1])} <span>${esc(d[0])}</span></h3><p>${esc(d[2])}</p><p class="dy-m">${[MOVE[i]&&'Travel: '+MOVE[i],SLEEP[i]&&'Sleep: '+SLEEP[i]].filter(Boolean).map(esc).join('<i></i>')}</p></div><button type="button" data-d="${i}">Show on the map</button></li>`).join('');
    dl.addEventListener('click',e=>{const b=e.target.closest('button[data-d]');if(b){$('#plan').scrollIntoView({behavior:calm?'auto':'smooth'});setDay(Number(b.dataset.d),true)}})}}
  document.querySelectorAll('.towns button[data-day]').forEach(b=>b.onclick=()=>{$('#plan').scrollIntoView({behavior:calm?'auto':'smooth'});setDay(Number(b.dataset.day)-1,true)});

  /* ---------- the trip plays once on the map: fly, pause, open the cards, move on ---------- */
  let tour=false,tourT=0,autoOK=!calm;const play=$('#dc-play');
  const hold=i=>{const f=DAYS[i][4];return f==='all'?6500:f.startsWith('leg')?6400:9200};
  function tourStep(i){if(!tour)return;if(i>=DAYS.length){tourStop(true);setDay(-1,false,true);tour=false;return}
    setDay(i,true,true);const b=strip.children[i+1];[...strip.children].forEach(x=>x.classList.remove('run'));if(b){b.style.setProperty('--ms',hold(i)+'ms');void b.offsetWidth;b.classList.add('run')}
    tourT=setTimeout(()=>tourStep(i+1),hold(i))}
  function tourStart(i){if(calm||!ready)return;tour=true;if(play){play.textContent='Pause';play.setAttribute('aria-pressed','true')}tourStep(i)}
  function tourStop(done){autoOK=false;clearTimeout(tourT);if(!tour&&!done)return;tour=false;[...strip.children].forEach(x=>x.classList.remove('run'));if(play){play.textContent=done?'Play it again':'Play the trip';play.setAttribute('aria-pressed','false')}}
  if(play){if(calm)play.hidden=true;play.onclick=()=>{if(tour){tourStop();return}const from=cur>=DAYS.length-1?0:cur+1;tourStart(from)}}
  if('IntersectionObserver' in window)new IntersectionObserver(es=>{if(!es[0].isIntersecting)tourStop()},{threshold:.25}).observe($('#plan'));
  document.addEventListener('visibilitychange',()=>{if(document.hidden)tourStop()});

  /* ---------- the map ---------- */
  let map=null,legs=null,ready=false,pending=null;const pins={};
  /* one card, moved to whichever stop is in focus; it opens once the camera has arrived */
  let pc=null,pcM=null,pcT=0;
  function cardAt(k,html){if(!map)return;clearTimeout(pcT);if(!pc){const w=document.createElement('div');w.className='pwrap';pc=document.createElement('div');pc.className='pcard';w.append(pc);pc.addEventListener('click',e=>{if(e.target.closest('.pc-x'))cardOff()});pcM=new maplibregl.Marker({element:w,anchor:'bottom',offset:[0,-46]})}
    pc.classList.remove('open');const p=P[k];pcM.setLngLat([p[0],p[1]]).addTo(map);pc.innerHTML=html+'<button type="button" class="pc-x" aria-label="Close this card">Close</button>';
    const open=()=>{clearTimeout(pcT);pc.classList.add('open')};if(calm)open();else{map.once('moveend',open);pcT=setTimeout(open,3200)}}
  function cardOff(){clearTimeout(pcT);if(pc)pc.classList.remove('open')}
  const placeCard=k=>{const d=PLACE[k];return (d[4]?`<img src="${d[4]}" alt="">`:'')+`<div class="pc-b"><p class="pc-k">${esc(d[0])}</p><h3>${esc(d[1])}</h3><p class="pc-l">${esc(d[2])}</p>${d[3].length?'<ul>'+d[3].map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul>':''}</div>`+(HERE[k]?'<ol class="pm">'+HERE[k].map(h=>`<li>${h[3]?`<img src="img/t26/${h[3]}.jpg" alt="">`:`<svg viewBox="0 0 24 24" aria-hidden="true">${ICON[h[0]]}</svg>`}<b>${esc(h[1])}</b><span>${esc(h[2])}</span></li>`).join('')+'</ol>':'')};
  const mins=m=>m>=60?`${Math.floor(m/60)} h ${Math.round(m%60/5)*5||''}`.trim()+(Math.round(m%60/5)*5?' min':''):`${Math.round(m)} min`;
  const legCard=(k,t,ks)=>{const km=ks.reduce((s,i)=>s+legs[i].km,0),mn=ks.reduce((s,i)=>s+legs[i].min,0);return `<div class="pc-b"><p class="pc-k">${esc(k)}</p><h3>${esc(t)}</h3><p class="pc-l">${Math.round(km)} km by road, about ${mins(mn)}.</p></div>`};
  const wide=()=>innerWidth>=900;
  const pad=()=>wide()?{left:Math.min(innerWidth*.42,720),right:40,top:90,bottom:Math.min(innerHeight*.36,330)}:{left:28,right:28,top:70,bottom:190};
  const bounds=cs=>{let a=180,b=90,c=-180,d=-90;cs.forEach(([x,y])=>{a=Math.min(a,x);b=Math.min(b,y);c=Math.max(c,x);d=Math.max(d,y)});return [[a,b],[c,d]]};
  function fly(f){
    if(!ready){pending=f;return}
    relief();
    const ease=t=>t<.5?4*t*t*t:1-Math.pow(-2*t+2,3)/2;
    const go=o=>{if(calm){map.jumpTo(o);return}const c=map.getCenter(),near=Math.hypot(c.lng-o.center[0],c.lat-o.center[1])<.45&&Math.abs(map.getZoom()-o.zoom)<2.2;
      near?map.easeTo({...o,duration:3400,easing:ease,essential:true}):map.flyTo({...o,duration:3600,easing:ease,curve:1.15,essential:true})};
    const fit=(cs,bearing,pitch)=>{const b=bounds(cs),q=pad(),c=map.cameraForBounds(b,{padding:q,bearing});if(c)go({center:[(b[0][0]+b[1][0])/2,(b[0][1]+b[1][1])/2],zoom:Math.min(c.zoom-.25,13.2),bearing,pitch,offset:[(q.left-q.right)/2,(q.top-q.bottom)/2]})};
    let act=[-1],on=null;
    if(f==='over'||f==='all'){cardOff();const all=legs.flatMap(l=>l.c);fit(all,24,48);act=f==='all'?[0,1,2,3]:[-1];dotRun(f==='all'?all.slice().reverse():all,6000,900)}
    else if(f.startsWith('leg:')){const n=Number(f.slice(4));act=n===3?[2,3]:[n];const cs=(n===0?FL:[]).concat(act.flatMap(k=>legs[k].c));fit(cs,n===0?10:14,n===0?42:52);dotRun(cs,n===0?5200:3800,1100);if(!wide())cardOff();else cardAt(n===0?'aha':n===1?'wel':'hir',n===0?legCard('Day 1. After the flight','Colombo airport to Ahangama',[0]):n===1?legCard('Day 3. Scooter convoy','Ahangama to Weligama',[1]):legCard('Day 6. The coastal drive','Weligama to Hiriketiya',[2,3]))}
    else{const p=P[f];on=f;dotId++;map.getSource('dot').setData({type:'Feature',geometry:{type:'Point',coordinates:[p[0],p[1]]}});const q=pad();go({center:[p[0],p[1]],zoom:p[4]-(wide()?0:.7),pitch:HERE[f]?56:30,bearing:p[3],offset:[(q.left-q.right)/2-(innerWidth>=1100&&HERE[f]?7.6*parseFloat(getComputedStyle(document.documentElement).fontSize):0),(q.top-q.bottom)/2+(wide()?innerHeight*.055:54)]});cardAt(f,placeCard(f))}
    {const a=f==='leg:0'||f==='all'||f==='over';map.setPaintProperty('air','line-color',f==='leg:0'||f==='all'?'#7CF0AC':'#F2E9CE');map.setPaintProperty('air','line-width',f==='leg:0'||f==='all'?3.5:2);if(!airOn&&a){airOn=true;air(1)}}
    map.setFilter('rt-act',['in',['get','i'],['literal',act]]);map.setFilter('rt-glow',['in',['get','i'],['literal',act]]);
    Object.keys(pins).forEach(k=>pins[k].classList.toggle('on',k===on));
  }
  const R=Math.PI/180,gc=(a,b,n)=>{const v=p=>[Math.cos(p[1]*R)*Math.cos(p[0]*R),Math.cos(p[1]*R)*Math.sin(p[0]*R),Math.sin(p[1]*R)],A=v(a),B=v(b),w=Math.acos(A[0]*B[0]+A[1]*B[1]+A[2]*B[2]),o=[];
    for(let i=0;i<=n;i++){const t=i/n,s1=Math.sin((1-t)*w)/Math.sin(w),s2=Math.sin(t*w)/Math.sin(w),x=s1*A[0]+s2*B[0],y=s1*A[1]+s2*B[1],z=s1*A[2]+s2*B[2];o.push([Math.atan2(y,x)/R,Math.atan2(z,Math.hypot(x,y))/R])}return o};
  const FL=gc(P.blr,P.cmb,80);let airOn=false;
  const air=n=>{if(map&&map.getSource('air'))map.getSource('air').setData({type:'Feature',geometry:{type:'LineString',coordinates:FL.slice(0,Math.max(2,Math.round(n*FL.length)))}})};
  /* a small dot that travels a line once: the flight, a day's drive, or the whole coast */
  let dotId=0,relief=()=>{};
  function dotRun(cs,dur,wait){const id=++dotId,src=map&&map.getSource('dot');if(!src||!cs||cs.length<2)return;
    const put=p=>src.setData({type:'Feature',geometry:{type:'Point',coordinates:p}});
    if(calm){put(cs[cs.length-1]);return}
    const L=[0];for(let i=1;i<cs.length;i++)L.push(L[i-1]+Math.hypot((cs[i][0]-cs[i-1][0])*Math.cos(cs[i][1]*R),cs[i][1]-cs[i-1][1]));
    const T=L[L.length-1];let t0=null,k=1;put(cs[0]);
    const st=now=>{if(id!==dotId)return;if(t0==null)t0=now;const t=Math.min(1,(now-t0)/dur),e=t<.5?2*t*t:1-Math.pow(-2*t+2,2)/2,d=e*T;
      while(k<cs.length-1&&L[k]<d)k++;const a=cs[k-1],b=cs[k],f=L[k]>L[k-1]?(d-L[k-1])/(L[k]-L[k-1]):0;put([a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f]);if(t<1)requestAnimationFrame(st)};
    setTimeout(()=>{if(id===dotId)requestAnimationFrame(st)},wait||0)}
  const TL=$('#tload'),step=(n,t)=>{if(!TL)return;$('#tl-fill').style.transform=`scaleX(${n})`;$('#tl-pl').style.left=n*100+'%';if(t)$('#tl-s').textContent=t;if(n>=1)TL.classList.add('done')};
  function boot(){
    const box=$('#gl');if(!box||!window.maplibregl){step(1);return}
    step(.45,'Drawing the globe');
    try{
      map=new maplibregl.Map({container:box,attributionControl:false,center:[79.2,10.6],zoom:wide()?4.4:3.6,pitch:0,bearing:0,maxPitch:75,
        pixelRatio:Math.max(.6,Math.min(devicePixelRatio||1,1.5,Math.sqrt(2.6e6/Math.max(1,box.clientWidth*box.clientHeight)))),fadeDuration:0,scrollZoom:false,keyboard:false,doubleClickZoom:false,
        interactive:!matchMedia('(pointer:coarse)').matches,
        style:{version:8,projection:{type:'globe'},
          sky:{'sky-color':'#0B1512','horizon-color':'#3B6B58','fog-color':'#16241D','sky-horizon-blend':.7,'horizon-fog-blend':.8,'fog-ground-blend':.55,'atmosphere-blend':['interpolate',['linear'],['zoom'],0,1,5,.9,8,0]},
          sources:{sat:{type:'raster',tiles:['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],tileSize:256,maxzoom:17},
            dem:{type:'raster-dem',tiles:['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'],encoding:'terrarium',tileSize:256,maxzoom:12}},
          layers:[{id:'bg',type:'background',paint:{'background-color':'#0B1512'}},{id:'sat',type:'raster',source:'sat',paint:{'raster-brightness-min':.06,'raster-brightness-max':.92,'raster-saturation':-.08,'raster-contrast':.1,'raster-fade-duration':260}}]}});
    }catch(e){step(1);return}
    map.on('error',()=>{});map.on('dragstart',()=>tourStop());
    Promise.all([fetch('route.json?v=2').then(r=>r.json()),new Promise(r=>map.once('load',r))]).then(([rt])=>{
      legs=rt.legs;step(.7,'Loading satellite tiles');
      map.addSource('rt',{type:'geojson',data:{type:'FeatureCollection',features:legs.map((l,i)=>({type:'Feature',properties:{i},geometry:{type:'LineString',coordinates:l.c}}))}});
      const lay={'line-cap':'round','line-join':'round'};
      map.addLayer({id:'rt-case',type:'line',source:'rt',layout:lay,paint:{'line-color':'#0E120F','line-width':6,'line-opacity':.7}});
      map.addLayer({id:'rt-all',type:'line',source:'rt',layout:lay,paint:{'line-color':'#F2E9CE','line-width':2.2,'line-dasharray':[.2,2.2]}});
      map.addLayer({id:'rt-glow',type:'line',source:'rt',layout:lay,filter:['in',['get','i'],['literal',[-1]]],paint:{'line-color':'#3FA56B','line-width':16,'line-blur':12,'line-opacity':.6}});
      map.addLayer({id:'rt-act',type:'line',source:'rt',layout:lay,filter:['in',['get','i'],['literal',[-1]]],paint:{'line-color':'#7CF0AC','line-width':4.5}});
      map.addSource('air',{type:'geojson',data:{type:'Feature',geometry:{type:'LineString',coordinates:FL.slice(0,2)}}});
      map.addLayer({id:'air',type:'line',source:'air',layout:lay,paint:{'line-color':'#F2E9CE','line-width':2,'line-dasharray':[2,1.6]}});
      map.addSource('dot',{type:'geojson',data:{type:'Feature',geometry:{type:'Point',coordinates:P.blr.slice(0,2)}}});
      map.addLayer({id:'dot-g',type:'circle',source:'dot',paint:{'circle-radius':13,'circle-color':'#7CF0AC','circle-opacity':.35,'circle-blur':.6}});
      map.addLayer({id:'dot',type:'circle',source:'dot',paint:{'circle-radius':5.5,'circle-color':'#F2E9CE','circle-stroke-color':'#0E120F','circle-stroke-width':2}});
      Object.entries(P).forEach(([k,p])=>{const el=document.createElement('button');el.type='button';el.className='pin'+(k==='cmb'||k==='blr'?' air':'');el.innerHTML='<i></i><b>'+esc(p[2])+'</b>';
        el.onclick=()=>{const i=DAYS.findIndex(d=>d[4]===k);if(i<0){fly(k)}else setDay(i,true)};pins[k]=el;new maplibregl.Marker({element:el,anchor:'bottom'}).setLngLat([p[0],p[1]]).addTo(map)});
      const far=()=>box.classList.toggle('far',map.getZoom()<10.6);map.on('zoom',far);far();
      relief=()=>{try{if(!map.getTerrain())map.setTerrain({source:'dem',exaggeration:1.6})}catch(e){}};
      map.once('idle',()=>{DAYS.forEach(d=>{const im=new Image();im.src=d[3]});
        /* fetch the satellite and height tiles around each stop ahead of time, a few at a time */
        const t=(lng,lat,z)=>{const n=2**z,la=lat*R;return [Math.floor((lng+180)/360*n),Math.floor((1-Math.log(Math.tan(la)+1/Math.cos(la))/Math.PI)/2*n)]},q=[];
        ['aha','wel','mir','hir'].forEach(k=>{const z=Math.floor(P[k][4]+(wide()?1:.3)),[x,y]=t(P[k][0],P[k][1],z);for(let dy=-2;dy<=1;dy++)for(let dx=-2;dx<=2;dx++)q.push(`https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${z}/${y+dy}/${x+dx}`);
          const [a,b]=t(P[k][0],P[k][1],12);for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++)q.push(`https://s3.amazonaws.com/elevation-tiles-prod/terrarium/12/${a+dx}/${b+dy}.png`)});
        const u=[...new Set(q)];let i=0;const next=()=>{if(i>=u.length)return;const im=new Image();im.crossOrigin='anonymous';im.onload=im.onerror=next;im.src=u[i++]};for(let k=0;k<4;k++)next()});
      /* show the map only when its first tiles are in, so the flight starts on a drawn globe */
      let shown=false;const show=()=>{if(shown)return;shown=true;step(1,'Ready');
      ready=true;$('#tmap').classList.add('live');$('#h-cred').textContent='Imagery © Esri. Route © OpenStreetMap contributors';
      const f=pending||'over';pending=null;
      /* one flight on arrival: from the globe down to the coast */
      if(f==='over'&&!calm){const c=map.cameraForBounds(bounds(legs.flatMap(l=>l.c)),{padding:pad(),bearing:24});
        setTimeout(()=>{if(cur>=0||!c)return;airOn=true;{const b=bounds(legs.flatMap(l=>l.c)),q=pad();map.flyTo({center:[(b[0][0]+b[1][0])/2,(b[0][1]+b[1][1])/2],zoom:c.zoom-.25,bearing:24,pitch:48,offset:[(q.left-q.right)/2,(q.top-q.bottom)/2],duration:4600,curve:1.3,essential:true})}map.once('moveend',()=>{relief();setTimeout(()=>{if(autoOK&&cur<0&&!document.hidden)tourStart(0)},1300)});dotRun(FL.concat(legs.flatMap(l=>l.c)),7500,0);
          /* the flight line draws once, from Bengaluru to Colombo, while the camera comes down */
          let t0=null;const st=now=>{if(t0==null)t0=now;const t=Math.min(1,(now-t0)/2600);air(t*(2-t));if(t<1)requestAnimationFrame(st)};requestAnimationFrame(st)},150)}
      else{relief();if(calm){airOn=true;air(1)}fly(f)}
      };
      map.once('idle',show);setTimeout(show,5000);
    }).catch(()=>step(1));
  }
  /* load the map library after the page has painted, so text and photo come first */
  (function(){const c=document.createElement('canvas');if(!(c.getContext('webgl2')||c.getContext('webgl'))){step(1);return}step(.15,'Fetching the map');
    const go=()=>{const l=document.createElement('link');l.rel='stylesheet';l.href='vendor/maplibre-gl.css?v=5.24.2';document.head.append(l);
      const s=document.createElement('script');s.src='vendor/maplibre-gl.js?v=5.24.2';s.onload=boot;s.onerror=()=>step(1);document.head.append(s)};
    go()})();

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
