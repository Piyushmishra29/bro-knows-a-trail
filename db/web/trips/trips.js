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
  const P={blr:[77.7068,13.1986,'Bengaluru',0,8.5],cmb:[79.8885,7.1764,'Colombo airport',0,11.5],col:[79.8500,6.9290,'Colombo',20,12.3],aha:[80.3621,5.9735,'Ahangama',12,14.3],wel:[80.4297,5.9737,'Weligama',8,13.9],mir:[80.4602,5.9441,'Mirissa',24,14.7],hir:[80.7078,5.9628,'Hiriketiya',6,15]};
  /* day: [where, title, text, photo, scenes]. A scene is 'fly', a place key, 'leg:N' (N = index in route.json) or 'all'; a day plays its scenes in order */
  const DAYS=[
    ['Bengaluru to Ahangama','Land and settle','About an hour and a half in the air from Bengaluru to Colombo. A first look at the city, then the drive south, 165 km down the west coast. Claim your room, toes in the water by sunset, first dinner out together.','img/t26/flight.jpg',['fly','col','leg:0']],
    ['Ahangama','Ease in','Slow morning, your surf lesson at Weligama bay, a café crawl through Ahangama and the first proper sunset session.','img/t26/surf1.jpg',['aha']],
    ['Ahangama to Weligama','Move east','Scooter convoy up the coast to the Weligama base, 9 km. Golden-hour swim, then the party chapter opens.','img/scooter.jpg',['leg:1']],
    ['Weligama','Beach day','A full day on the sand in the learning bay, a swim at golden hour and an easy dinner. Save your legs for tomorrow.','img/weligama.jpg',['wel']],
    ['Mirissa','The party','Mirissa is why half of us come. Secret Beach and Coconut Tree Hill by day, then tuk-tuks to the beach clubs: tables on the sand, music till late.','img/party.jpg',['leg:2','mir']],
    ['Weligama to Hiriketiya','Reset','Recovery brunch, then 40 km east along the coast by tuk-tuk. Sunset yoga in the last villa and an early night.','img/t26/tuk.jpg',['leg:3']],
    ['Hiriketiya','Stillness','Horseshoe bay, jungle walks and your spa session. Then a farewell night and one last look at the coast.','img/self.jpg',['hir']],
    ['Back to Colombo','Last swim','Slow morning, a final swim and the airport transfer home, already planning the next one.','img/closing.jpg',['all']]
  ];
  /* the card that opens above a stop on the map: [when, name, line, three things, photo] */
  const PLACE={
    blr:['Day 1','Bengaluru','Where most of us fly from. The flight to Colombo takes about an hour and a half.',[],''],
    cmb:['Day 1, arrival','Colombo airport','We meet you at arrivals and drive south together.',['Airport pickup','165 km by road'],''],
    aha:['Days 1 to 3. Two nights in a villa','Ahangama','Base camp. Reef breaks, slow mornings and the villa with the long table.',['Café crawl','Sunset session','First dinner out'],'img/ahangama.jpg'],
    wel:['Days 3 to 6. Three nights in a villa','Weligama','The learning bay. Your surf lesson happens here, and Mirissa is ten minutes away.',['Surf lesson','Golden-hour swim','Beach day'],'img/weligama.jpg'],
    mir:['Day 5. The party stop','Mirissa','Beach clubs on the sand and music till late. This is the night the trip is built around.',['Beach clubs','Secret Beach','Coconut Tree Hill'],'img/party.jpg'],
    col:['Day 1. We land here','Colombo','',[],''],
    hir:['Days 6 to 8. Two nights in a villa','Hiriketiya','The horseshoe cove where jungle meets swell. We end here on purpose.',['Sunset yoga','Spa session','Farewell night'],'img/hiriketiya.jpg']};
  /* what is there: two or three small cards that open beside the stop's card. [icon, title, line] */
  const HERE={
    aha:[['cup','Cafés','Two or three good ones, a short scooter ride apart','s-cafe1'],['wave','Surf','Reef breaks out front, boards to hire in town','s-surf1'],['steam','Massage and sauna','Both in town, for the slow afternoons','s-self']],
    wel:[['wave','Your surf lesson','One lesson is included, in the beginner bay','s-surf4'],['sun','Beach day','A full day on the sand, a swim at golden hour','s-weligama'],['moon','Nights out','Mirissa beach clubs, ten minutes away','s-party']],
    mir:[['moon','Beach clubs','Tables on the sand, music till late','s-party'],['wave','Secret Beach','A morning swim away from the crowd'],['palm','Coconut Tree Hill','The palm-covered headland above the bay']],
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
  const MOVE=['Flight, then 165 km by road','','9 km by scooter','','6 km each way by tuk-tuk','40 km along the coast by tuk-tuk','','Transfer to Colombo airport'];
  /* Colombo: three photos, three facts, one dish */
  const CITY={ph:[['img/col/green.jpg','Galle Face Green and the city towers'],['img/col/mosque.jpg','The Red Mosque in Pettah'],['img/col/dusk.jpg','The old parliament building at dusk']],
    facts:['The biggest city in Sri Lanka and its commercial capital. The official capital, Sri Jayawardenepura Kotte, is the suburb next door.','The Lotus Tower is about 350 m tall, the tallest tower in South Asia.','Galle Face Green, the seafront lawn, fills with kites and food carts at sunset.'],
    food:['img/col/kottu.jpg','The dish to know: kottu roti','Flatbread chopped on a hot griddle with vegetables, egg and curry. You hear it before you see it.']};
  const OVER={w:'The route',t:'Colombo, then four towns on one coast road',p:'A short flight from Bengaluru to Colombo, the drive south together, then scooters and tuk-tuks between four surf towns. Play the trip, or pick a day.',img:'img/hero-s.jpg'};  /* the small card needs only the phone-size photo (#166) */

  /* ---------- day strip and card ---------- */
  const strip=$('#dstrip'),card=$('#dcard');let cur=-1;
  strip.innerHTML='<button type="button" data-d="-1" aria-pressed="true"><b>Route</b><span>Overview</span></button>'+DAYS.map((d,i)=>`<button type="button" data-d="${i}" aria-pressed="false"><b>Day ${i+1}</b><span>${esc(d[0].replace(/^.* to /,'To '))}</span></button>`).join('');
  function setDay(i,fromUser,auto,from){
    if(!auto)tourStop();
    i=Math.max(-1,Math.min(DAYS.length-1,i));cur=i;const d=DAYS[i];
    $('#dc-w').textContent=d?`Day ${i+1}. ${d[0]}`:OVER.w;$('#dc-t').textContent=d?d[1]:OVER.t;$('#dc-p').textContent=d?d[2]:OVER.p;
    const im=$('#dc-img');im.src=d?d[3]:OVER.img;
    $('#dc-prev').disabled=i<0;const nx=$('#dc-next');nx.textContent=i<0?'Start with day 1':i===DAYS.length-1?'Back to the route':'Next day';
    [...strip.children].forEach(b=>{const on=Number(b.dataset.d)===i;b.setAttribute('aria-pressed',on);if(on&&fromUser)b.scrollIntoView({block:'nearest',inline:'center',behavior:calm?'auto':'smooth'})});
    scenes(d?d[4]:['over'],from);
  }
  strip.addEventListener('click',e=>{const b=e.target.closest('button[data-d]');if(b)setDay(Number(b.dataset.d),true)});
  $('#dc-prev').onclick=()=>setDay(cur-1,true);
  $('#dc-next').onclick=()=>setDay(cur===DAYS.length-1?-1:cur+1,true);
  {const dl=$('#daylist');if(dl){dl.innerHTML=DAYS.map((d,i)=>`<li><p class="dy-n">Day ${i+1}</p><div><h3>${esc(d[1])} <span>${esc(d[0])}</span></h3><p>${esc(d[2])}</p><p class="dy-m">${[MOVE[i]&&'Travel: '+MOVE[i],SLEEP[i]&&'Sleep: '+SLEEP[i]].filter(Boolean).map(esc).join('<i></i>')}</p></div><button type="button" data-d="${i}">Show on the map</button></li>`).join('');
    dl.addEventListener('click',e=>{const b=e.target.closest('button[data-d]');if(b){$('#plan').scrollIntoView({behavior:calm?'auto':'smooth'});setDay(Number(b.dataset.d),true)}})}}
  document.querySelectorAll('.towns button[data-day]').forEach(b=>b.onclick=()=>{$('#plan').scrollIntoView({behavior:calm?'auto':'smooth'});setDay(Number(b.dataset.day)-1,true)});

  /* ---------- the trip plays once on the map: fly, pause, open the cards, move on ---------- */
  let tour=false,tourT=0,autoOK=!calm;const play=$('#dc-play');
  const H=f=>f==='fly'?6800:f==='col'?9000:f==='all'?6500:f==='over'?0:f.startsWith('leg')?6200:9200,hold=i=>DAYS[i][4].reduce((s,f)=>s+H(f),0);
  /* a day's scenes, one after the other */
  let chT=0;
  function scenes(list,from){clearTimeout(chT);if(!ready){pending=[list,from];return}if(calm){fly(list[from==null?list.length-1:from]);return}let i=from||0;const go=()=>{fly(list[i]);if(++i<list.length)chT=setTimeout(go,H(list[i-1]))};go()}
  function tourStep(i){if(!tour)return;if(i>=DAYS.length){tourStop(true);setDay(-1,false,true);tour=false;return}
    setDay(i,true,true);const b=strip.children[i+1];[...strip.children].forEach(x=>x.classList.remove('run'));if(b){b.style.setProperty('--ms',hold(i)+'ms');void b.offsetWidth;b.classList.add('run')}
    tourT=setTimeout(()=>tourStep(i+1),hold(i))}
  function tourStart(i){if(calm||!ready)return;tour=true;if(play){play.textContent='Pause';play.setAttribute('aria-pressed','true')}tourStep(i)}
  function tourStop(done){autoOK=false;clearTimeout(tourT);clearTimeout(chT);if(!tour&&!done)return;tour=false;[...strip.children].forEach(x=>x.classList.remove('run'));if(play){play.textContent=done?'Play it again':'Play the trip';play.setAttribute('aria-pressed','false')}}
  if(play){if(calm)play.hidden=true;play.onclick=()=>{if(tour){tourStop();return}const from=cur>=DAYS.length-1?0:cur+1;tourStart(from)}}
  if('IntersectionObserver' in window)new IntersectionObserver(es=>{if(!es[0].isIntersecting)tourStop()},{threshold:.25}).observe($('#plan'));
  document.addEventListener('visibilitychange',()=>{if(document.hidden)tourStop()});

  /* ---------- the map ---------- */
  let map=null,legs=null,ready=false,pending=null;const pins={};
  /* one card, moved to whichever stop is in focus; it opens once the camera has arrived */
  let pc=null,pcM=null,pcT=0;
  function cardAt(k,html,cls){if(!map)return;clearTimeout(pcT);if(!pc){const w=document.createElement('div');w.className='pwrap';pc=document.createElement('div');pc.className='pcard';w.append(pc);pc.addEventListener('click',e=>{if(e.target.closest('.pc-x'))cardOff()});pcM=new maplibregl.Marker({element:w,anchor:'bottom',offset:[0,-46]})}
    pc.className='pcard'+(cls?' '+cls:'');const p=P[k];pcM.setLngLat([p[0],p[1]]).addTo(map);pc.innerHTML=html+'<button type="button" class="pc-x" aria-label="Close this card">Close</button>';
    const open=()=>{clearTimeout(pcT);pc.classList.add('open')};if(calm)open();else{map.once('moveend',open);pcT=setTimeout(open,3200)}}
  function cardOff(){clearTimeout(pcT);if(pc)pc.classList.remove('open')}
  const placeCard=k=>{const d=PLACE[k];return (d[4]?`<img src="${d[4]}" alt="">`:'')+`<div class="pc-b"><p class="pc-k">${esc(d[0])}</p><h3>${esc(d[1])}</h3><p class="pc-l">${esc(d[2])}</p>${d[3].length?'<ul>'+d[3].map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul>':''}</div>`+(HERE[k]?'<ol class="pm">'+HERE[k].map(h=>`<li>${h[3]?`<img src="img/t26/${h[3]}.jpg" alt="">`:`<svg viewBox="0 0 24 24" aria-hidden="true">${ICON[h[0]]}</svg>`}<b>${esc(h[1])}</b><span>${esc(h[2])}</span></li>`).join('')+'</ol>':'')};
  const cityCard=()=>`<div class="pc-ph">${CITY.ph.map(p=>`<img src="${p[0]}" alt="${esc(p[1])}">`).join('')}</div><div class="pc-b"><p class="pc-k">${esc(PLACE.col[0])}</p><h3>Colombo</h3><ul class="pc-f">${CITY.facts.map(x=>'<li>'+esc(x)+'</li>').join('')}</ul><p class="pc-food"><img src="${CITY.food[0]}" alt=""><span><b>${esc(CITY.food[1])}</b>${esc(CITY.food[2])}</span></p></div>`;
  const mins=m=>m>=60?`${Math.floor(m/60)} h ${Math.round(m%60/5)*5||''}`.trim()+(Math.round(m%60/5)*5?' min':''):`${Math.round(m)} min`;
  const legCard=(k,t,ks)=>{const km=ks.reduce((s,i)=>s+legs[i].km,0),mn=ks.reduce((s,i)=>s+legs[i].min,0);return `<div class="pc-b"><p class="pc-k">${esc(k)}</p><h3>${esc(t)}</h3><p class="pc-l">${Math.round(km)} km by road, about ${mins(mn)}.</p></div>`};
  const wide=()=>innerWidth>=900;
  const pad=()=>wide()?{left:Math.min(innerWidth*.42,720),right:40,top:90,bottom:Math.min(innerHeight*.36,330)}:{left:28,right:28,top:70,bottom:190};
  const bounds=cs=>{let a=180,b=90,c=-180,d=-90;cs.forEach(([x,y])=>{a=Math.min(a,x);b=Math.min(b,y);c=Math.max(c,x);d=Math.max(d,y)});return [[a,b],[c,d]]};
  const fitCam=(cs,bearing,pitch)=>{const b=bounds(cs),q=pad(),c=map.cameraForBounds(b,{padding:q,bearing});return c&&{center:[(b[0][0]+b[1][0])/2,(b[0][1]+b[1][1])/2],zoom:Math.min(c.zoom-.25,13.2),bearing,pitch,offset:[(q.left-q.right)/2,(q.top-q.bottom)/2]}};
  function cam(f){if(f==='over'||f==='all')return fitCam(legs.flatMap(l=>l.c),24,48);if(f==='fly')return fitCam(FL,0,34);
    if(f.startsWith('leg:')){const n=Number(f.slice(4));return fitCam((n===3?[2,3]:[n]).flatMap(k=>legs[k].c),n===0?10:14,n===0?44:52)}
    const p=P[f],q=pad(),city=f==='col';return {center:[p[0],p[1]],zoom:p[4]-(wide()?0:.7),pitch:HERE[f]?56:city?50:30,bearing:p[3],offset:[(q.left-q.right)/2-(innerWidth>=1100&&HERE[f]?7.6*parseFloat(getComputedStyle(document.documentElement).fontSize):0),(q.top-q.bottom)/2+(wide()?innerHeight*(city?.31:.2):city?120:54)]}}
  function fly(f){
    if(!ready)return;
    relief();
    const ease=t=>t<.5?4*t*t*t:1-Math.pow(-2*t+2,3)/2;
    const go=o=>{if(calm){map.jumpTo(o);return}const c=map.getCenter(),near=Math.hypot(c.lng-o.center[0],c.lat-o.center[1])<.45&&Math.abs(map.getZoom()-o.zoom)<2.2;
      near?map.easeTo({...o,duration:3400,easing:ease,essential:true}):map.flyTo({...o,duration:3600,easing:ease,curve:1.15,essential:true})};
    {const o=cam(f);if(o)go(o)}
    let act=[-1],on=null;const all=legs.flatMap(l=>l.c),hot=f==='fly';
    if(f==='over'){cardOff();ride(null)}
    else if(f==='all'){cardOff();act=[0,1,2,3];ride('bus',all.slice().reverse(),5600,900)}
    else if(f==='fly'){cardOff();air(0);ride('plane',FL,5200,1100,air)}
    else if(f.startsWith('leg:')){const n=Number(f.slice(4));act=n===3?[2,3]:[n];const cs=act.flatMap(k=>legs[k].c);ride(n===0?'bus':n===1?'scooter':'tuk',cs,n===0?5200:4300,1100);
      if(!wide())cardOff();else cardAt(n===0?'col':n===3?'hir':'wel',n===0?legCard('Day 1. The drive south','Colombo to Ahangama',[0]):n===1?legCard('Day 3. Scooter convoy','Ahangama to Weligama',[1]):n===2?legCard('Day 5. Tuk-tuks to the party','Weligama to Mirissa',[2]):legCard('Day 6. Tuk-tuks along the coast','Weligama to Hiriketiya',[2,3]))}
    else{on=f;ride(null);const city=f==='col';cardAt(f,city?cityCard():placeCard(f),city?'city':'')}
    if(!hot)air(1);map.setPaintProperty('air','line-color',hot||f==='all'?'#FFC65C':'#F2E9CE');map.setPaintProperty('air','line-width',hot?3.5:2);
    map.setFilter('rt-act',['in',['get','i'],['literal',act]]);map.setFilter('rt-glow',['in',['get','i'],['literal',act]]);
    Object.keys(pins).forEach(k=>pins[k].classList.toggle('on',k===on));
  }
  const R=Math.PI/180,gc=(a,b,n)=>{const v=p=>[Math.cos(p[1]*R)*Math.cos(p[0]*R),Math.cos(p[1]*R)*Math.sin(p[0]*R),Math.sin(p[1]*R)],A=v(a),B=v(b),w=Math.acos(A[0]*B[0]+A[1]*B[1]+A[2]*B[2]),o=[];
    for(let i=0;i<=n;i++){const t=i/n,s1=Math.sin((1-t)*w)/Math.sin(w),s2=Math.sin(t*w)/Math.sin(w),x=s1*A[0]+s2*B[0],y=s1*A[1]+s2*B[1],z=s1*A[2]+s2*B[2];o.push([Math.atan2(y,x)/R,Math.atan2(z,Math.hypot(x,y))/R])}return o};
  const FL=gc(P.blr,P.cmb,80);
  const air=n=>{if(map&&map.getSource('air'))map.getSource('air').setData({type:'Feature',geometry:{type:'LineString',coordinates:FL.slice(0,Math.max(2,Math.round(n*FL.length)))}})};
  /* the vehicle that makes each move: plane, bus, scooter or tuk-tuk. Loaded after the map; ride(null) puts it away */
  let relief=()=>{},veh=null,rideId=0;
  // the vehicle models (570 KB) wait for the page to finish loading, so the headline and photo come first (#166)
  const afterLoad=()=>new Promise(r=>document.readyState==='complete'?r():addEventListener('load',()=>r(),{once:true}));
  const vehMod=calm?Promise.resolve(null):afterLoad().then(()=>import('./veh.js?v=2')).catch(()=>null);
  function ride(k,cs,dur,wait,tick){const id=++rideId;if(!k){if(veh)veh.hide();return}if(tick&&!veh)tick(1);vehReady.then(()=>{if(id!==rideId||!veh)return;veh.run(k,cs,dur,wait,tick)})}
  let vehOK,vehReady=new Promise(r=>vehOK=r);
  const TL=$('#tload'),step=(n,t)=>{if(!TL)return;$('#tl-fill').style.transform=`scaleX(${n})`;$('#tl-pl').style.left=n*100+'%';if(t)$('#tl-s').textContent=t;if(n>=1)TL.classList.add('done')};
  function boot(){
    const box=$('#gl');if(!box||!window.maplibregl){step(1);return}
    step(.45,'Drawing the globe');
    /* wide views come from our own copy of Sentinel-2 cloudless 2016 (EOX, CC BY 4.0); Esri only for close-ups */
    const OWN=location.origin+location.pathname.replace(/[^/]*$/,'')+'sat/{z}/{x}/{y}.jpg';
    const RAS=['sat0','s2','sat'];
    const mkStyle=()=>({version:8,projection:{type:'globe'},
          sky:{'sky-color':'#0B1512','horizon-color':'#3B6B58','fog-color':'#16241D','sky-horizon-blend':.7,'horizon-fog-blend':.8,'fog-ground-blend':.55,'atmosphere-blend':['interpolate',['linear'],['zoom'],0,1,5,.9,8,0]},
          sources:{sat0:{type:'raster',tiles:[OWN],tileSize:256,maxzoom:4},s2:{type:'raster',tiles:[OWN],tileSize:256,minzoom:5,maxzoom:10,bounds:[74,4,84,15]},sat:{type:'raster',tiles:['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}','https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],tileSize:256,maxzoom:17},
            dem:{type:'raster-dem',tiles:['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'],encoding:'terrarium',tileSize:256,maxzoom:12}},
          layers:[{id:'bg',type:'background',paint:{'background-color':'#0B1512'}},{id:'sat0',type:'raster',source:'sat0',paint:{'raster-brightness-min':.06,'raster-brightness-max':.92,'raster-saturation':-.08,'raster-contrast':.1}},{id:'s2',type:'raster',source:'s2',paint:{'raster-brightness-min':.06,'raster-brightness-max':.92,'raster-saturation':-.08,'raster-contrast':.1}},{id:'sat',type:'raster',source:'sat',minzoom:11,paint:{'raster-brightness-min':.06,'raster-brightness-max':.92,'raster-saturation':-.08,'raster-contrast':.1,'raster-fade-duration':260}}]});
    const PR=Math.max(.6,Math.min(devicePixelRatio||1,1.5,Math.sqrt(2.6e6/Math.max(1,box.clientWidth*box.clientHeight))));
    try{
      map=new maplibregl.Map({container:box,attributionControl:false,center:[79.2,10.6],zoom:wide()?4.4:3.6,pitch:0,bearing:0,maxPitch:75,
        pixelRatio:PR,fadeDuration:0,scrollZoom:false,keyboard:false,doubleClickZoom:false,
        interactive:!matchMedia('(pointer:coarse)').matches,
        style:(()=>{const s=mkStyle();s.layers.forEach(l=>{if(l.type==='raster'){l.paint['raster-opacity']=0;l.paint['raster-opacity-transition']={duration:1100,delay:0}}});return s})()});
    }catch(e){$('#tmap').classList.add('nomap');step(1);return}
    setTimeout(()=>{const m=$('#tmap');if(!/lines|live/.test(m.className))m.classList.add('nomap')},7000);
    /* the loader is the map itself: contour lines of the same globe, drawn first, then the satellite fades in under them */
    const CT=[['ct-sea',['<',['get','e'],0],'#3F7A62',.8,.6,0],['ct-coast',['==',['get','e'],0],'#8FE3B4',1.5,.95,260],['ct-land',['>',['get','e'],0],'#F2E9CE',.8,.5,520]];
    Promise.all([fetch('contours.json?v=1').then(r=>r.json()),new Promise(r=>map.once('load',r))]).then(([d])=>{if(ready)return;
      map.addSource('ct',{type:'geojson',data:d,tolerance:.2});const under=map.getLayer('rt-case')?'rt-case':undefined;
      CT.forEach(([id,f,c,w,o,dl])=>{map.addLayer({id,type:'line',source:'ct',filter:f,layout:{'line-join':'round'},paint:{'line-color':c,'line-width':w,'line-opacity':calm?o:0,'line-opacity-transition':{duration:700,delay:0}}},under);
        if(!calm)setTimeout(()=>{if(map.getLayer(id)&&!ready)map.setPaintProperty(id,'line-opacity',o)},60+dl)});
      $('#tmap').classList.add('lines')}).catch(()=>{});
    map.on('error',()=>{});map.on('dragstart',()=>tourStop());
    Promise.all([fetch('route.json?v=2').then(r=>r.json()),new Promise(r=>map.once('load',r))]).then(([rt])=>{
      legs=rt.legs;step(.7,'Loading satellite tiles');
      map.addSource('rt',{type:'geojson',data:{type:'FeatureCollection',features:legs.map((l,i)=>({type:'Feature',properties:{i},geometry:{type:'LineString',coordinates:l.c}}))}});
      const lay={'line-cap':'round','line-join':'round'};
      map.addLayer({id:'rt-case',type:'line',source:'rt',layout:lay,paint:{'line-color':'#0E120F','line-width':6,'line-opacity':.7}});
      map.addLayer({id:'rt-all',type:'line',source:'rt',layout:lay,paint:{'line-color':'#F2E9CE','line-width':2,'line-opacity':.8}});
      map.addLayer({id:'rt-glow',type:'line',source:'rt',layout:lay,filter:['in',['get','i'],['literal',[-1]]],paint:{'line-color':'#F0A21E','line-width':16,'line-blur':12,'line-opacity':.6}});
      map.addLayer({id:'rt-act',type:'line',source:'rt',layout:lay,filter:['in',['get','i'],['literal',[-1]]],paint:{'line-color':'#FFC65C','line-width':4.5}});
      map.addSource('air',{type:'geojson',data:{type:'Feature',geometry:{type:'LineString',coordinates:FL.slice(0,2)}}});
      map.addLayer({id:'air',type:'line',source:'air',layout:lay,paint:{'line-color':'#F2E9CE','line-width':2}});
      /* labels only, no dots: Bengaluru and Colombo always, the four towns once you are close, one label for the coast from far away */
      [['blr','air'],['col','air'],['aha',''],['wel',''],['mir',''],['hir','']].forEach(([k,c])=>{const p=P[k],el=document.createElement('button');el.type='button';el.className='pin '+c;el.innerHTML='<b>'+esc(p[2])+'</b>';
        el.onclick=()=>{const i=Math.max(0,DAYS.findIndex(d=>d[4].includes(k)));setDay(i,true,false,Math.max(0,DAYS[i][4].indexOf(k)))};pins[k]=el;new maplibregl.Marker({element:el,anchor:'bottom'}).setLngLat([p[0],p[1]]).addTo(map)});
      {const el=document.createElement('button');el.type='button';el.className='pin air faronly';el.innerHTML='<b>The south coast</b>';el.onclick=()=>setDay(1,true);new maplibregl.Marker({element:el,anchor:'bottom'}).setLngLat([P.wel[0],P.wel[1]]).addTo(map)}
      vehMod.then(m=>{if(m){try{veh=m.vehicles(map,maplibregl,'models/',calm);veh.preload()}catch(e){veh=null}}vehOK()});
      const far=()=>box.classList.toggle('far',map.getZoom()<10.6);map.on('zoom',far);far();
      relief=()=>{try{if(!map.getTerrain())map.setTerrain({source:'dem',exaggeration:1.6})}catch(e){}};
      map.once('idle',()=>{DAYS.map(d=>d[3]).concat(CITY.ph.map(p=>p[0]),CITY.food[0],PLACE.mir[4]).forEach(s=>{const im=new Image();im.src=s});});
      /* load every view's tiles ahead of the trip: a hidden second map visits each scene's camera in order, so the
         satellite and height tiles are already in the browser's cache when the real camera gets there */
      const warm=()=>{const list=['col','leg:0','aha','leg:1','wel','leg:2','mir','leg:3','hir','over'],host=document.createElement('div');let pre,i=0;
        host.style.cssText='position:absolute;inset:0;opacity:0;pointer-events:none;z-index:-1';host.setAttribute('aria-hidden','true');box.parentNode.insertBefore(host,box);
        try{pre=new maplibregl.Map({container:host,interactive:false,attributionControl:false,fadeDuration:0,maxPitch:75,pixelRatio:PR,style:{...mkStyle(),projection:{type:'mercator'}},center:[80.2,6.4],zoom:8})}catch(e){host.remove();return}
        pre.on('error',()=>{});
        const next=()=>{if(i>=list.length){try{pre.remove()}catch(e){}host.remove();return}
          /* the visible map goes first: only fetch ahead while it is still and fully drawn */
          if(map.isMoving()||!map.areTilesLoaded()){setTimeout(next,350);return}
          const o=cam(list[i++]);if(!o){next();return}
          let done=false,t=0;const go=()=>{if(done)return;done=true;clearTimeout(t);next()};{const x=o.offset[0]*2,y=o.offset[1]*2;pre.jumpTo({center:o.center,zoom:o.zoom,bearing:o.bearing,pitch:o.pitch,padding:{left:Math.max(0,x),right:Math.max(0,-x),top:Math.max(0,y),bottom:Math.max(0,-y)}})}pre.once('idle',go);t=setTimeout(go,6000)};
        pre.once('load',next)};
      /* height tiles for the same stops, fetched straight into the cache a few at a time */
      const warmDem=()=>{const t=(lng,lat,z)=>{const n=2**z,la=lat*R;return [Math.floor((lng+180)/360*n),Math.floor((1-Math.log(Math.tan(la)+1/Math.cos(la))/Math.PI)/2*n)]},q=new Set();
        ['col','aha','wel','mir','hir'].forEach(k=>[[12,1],[11,1],[10,1],[9,0]].forEach(([z,r])=>{const [x,y]=t(P[k][0],P[k][1],z);for(let dy=-r;dy<=r;dy++)for(let dx=-r;dx<=r;dx++)q.add(`https://s3.amazonaws.com/elevation-tiles-prod/terrarium/${z}/${x+dx}/${y+dy}.png`)}));
        const u=[...q];let i=0;const nx=()=>{if(i<u.length)fetch(u[i++],{mode:'cors'}).then(r=>r.blob()).catch(()=>{}).then(nx)};for(let k=0;k<3;k++)nx()};
      /* show the map only when its first tiles are in, so the flight starts on a drawn globe */
      let shown=false;const show=()=>{if(shown)return;shown=true;step(1,'Ready');
      ready=true;$('#tmap').classList.add('live');$('#h-cred').textContent='Imagery © Esri, Sentinel-2 cloudless by EOX. Route © OpenStreetMap contributors';
      RAS.forEach(id=>map.setPaintProperty(id,'raster-opacity',1));
      CT.forEach(([id])=>{if(map.getLayer(id)){map.setPaintProperty(id,'line-opacity-transition',{duration:1300,delay:300});map.setPaintProperty(id,'line-opacity',0)}});
      setTimeout(()=>{CT.forEach(([id])=>{if(map.getLayer(id))map.removeLayer(id)});if(map.getSource('ct'))map.removeSource('ct')},2200);
      const f=pending;pending=null;relief();air(1);
      /* on arrival the trip starts by itself, once: the plane leaves Bengaluru while the globe is still in view */
      if(f)scenes(f[0],f[1]);
      else if(calm)fly('over');
      else setTimeout(()=>{if(cur>=0)return;if(autoOK&&!document.hidden)tourStart(0);else fly('over')},700);
      };
            let warmed=false;const sw=()=>{show();if(!warmed){warmed=true;warm();warmDem()}};map.once('idle',sw);setTimeout(sw,5000);
    }).catch(()=>step(1));
  }
  /* load the map library after the page has painted, so text and photo come first */
  (function(){const c=document.createElement('canvas');if(!(c.getContext('webgl2')||c.getContext('webgl'))){step(1);return}step(.15,'Fetching the map');
    const go=()=>{const l=document.createElement('link');l.rel='stylesheet';l.href='vendor/maplibre-gl.css?v=5.24.2';document.head.append(l);
      const s=document.createElement('script');s.src='vendor/maplibre-gl.js?v=5.24.2';s.onload=boot;s.onerror=()=>step(1);document.head.append(s)};
    afterLoad().then(go)})();  /* #166: was go() straight away, alongside a preload in <head> */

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

/* #101: phone menu */
(function(){
  const top=document.getElementById('top'),nav=top&&top.querySelector('.tnav');if(!nav)return;
  const b=document.createElement('button');b.type='button';b.className='tburger';b.setAttribute('aria-label','Menu');b.setAttribute('aria-expanded','false');b.setAttribute('aria-controls','tnav');nav.id='tnav';
  b.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
  top.appendChild(b);
  const set=on=>{nav.classList.toggle('open',on);document.body.classList.toggle('tnav-open',on);b.setAttribute('aria-expanded',on)};
  b.addEventListener('click',()=>set(!nav.classList.contains('open')));
  nav.addEventListener('click',e=>{if(e.target.closest('a'))set(false)});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&nav.classList.contains('open')){set(false);b.focus()}});
  document.addEventListener('pointerdown',e=>{if(nav.classList.contains('open')&&!top.contains(e.target))set(false)});
  addEventListener('resize',()=>{if(innerWidth>860)set(false)});
})();
