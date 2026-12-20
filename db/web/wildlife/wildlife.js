/* Wildlife, parks & regional species field guide — Bro Knows A Spot */
'use strict';
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fmt=n=>Number(n||0).toLocaleString('en-IN');
const fmtPop=n=>{n=Number(n);if(!n||n<=0)return '';if(n>=1e9)return (n/1e9).toFixed(2).replace(/\.?0+$/,'')+'B';if(n>=1e6)return (n/1e6).toFixed(1).replace(/\.0$/,'')+'M';if(n>=1e4)return (n/1e3).toFixed(1).replace(/\.0$/,'')+'K';return Math.round(n).toLocaleString('en-US')};
const fmtMass=g=>{g=Number(g);if(!g||g<=0)return '';if(g>=1e6)return (g/1e6).toFixed(2).replace(/\.?0+$/,'')+' t';if(g>=1e3)return (g/1e3).toFixed(g>=1e4?0:1).replace(/\.0$/,'')+' kg';return (g>=10?Math.round(g):g.toFixed(1))+' g'};
const fmtLen=cm=>{cm=Number(cm);if(!cm||cm<=0)return '';if(cm>=100)return (cm/100).toFixed(2).replace(/\.?0+$/,'')+' m';return cm.toFixed(cm>=10?0:1).replace(/\.0$/,'')+' cm'};
const fmtBiomass=t=>{t=Number(t);if(!t||t<=0)return '';if(t>=1e6)return (t/1e6).toFixed(2).replace(/\.?0+$/,'')+' Mt';if(t>=1e3)return (t/1e3).toFixed(1).replace(/\.0$/,'')+'K t';return Math.round(t).toLocaleString('en-US')+' t'};
const MONTHS=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const LL_KEY='bkw.lifelist.v1';
function loadLL(){
  try{
    const d=JSON.parse(localStorage.getItem(LL_KEY)||'{}');
    return {spotted:d.spotted||{},wishlist:d.wishlist||{},parks:d.parks||{}};
  }catch{return {spotted:{},wishlist:{},parks:{}}}
}
let LL=loadLL();
function saveLL(){
  try{localStorage.setItem(LL_KEY,JSON.stringify(LL))}catch{}
  updateLLBadge();
}
function updateLLBadge(){
  const n=Object.keys(LL.spotted).length+Object.keys(LL.wishlist).length+Object.keys(LL.parks).length;
  const el=$('#ll-cnt');if(el)el.textContent=n;
}
function toggleSpotted(s){
  const k=String(s.taxon_id);
  if(LL.spotted[k])delete LL.spotted[k];
  else{
    delete LL.wishlist[k];
    LL.spotted[k]={id:s.taxon_id,name:s.common_name,sci:s.sci_name,grp:s.taxon_group,iucn:s.iucn_status||'',photo:s.photo_url||'',at:new Date().toISOString().slice(0,10)};
  }
  saveLL();
}
function toggleWishlist(s){
  const k=String(s.taxon_id);
  if(LL.wishlist[k])delete LL.wishlist[k];
  else{
    delete LL.spotted[k];
    LL.wishlist[k]={id:s.taxon_id,name:s.common_name,sci:s.sci_name,grp:s.taxon_group,iucn:s.iucn_status||'',photo:s.photo_url||'',at:new Date().toISOString().slice(0,10)};
  }
  saveLL();
}
function toggleParkSave(p){
  const k=String(p.id);
  if(LL.parks[k])delete LL.parks[k];
  else LL.parks[k]={id:p.id,name:p.name,kind:p.kind,country:p.country,col:p.collection||'',photo:p.photo_url||p.photo||'',bm:p.best_months||'',at:new Date().toISOString().slice(0,10)};
  saveLL();
}
function dlFile(name,content,type){
  const b=new Blob([content],{type}),u=URL.createObjectURL(b);
  const a=document.createElement('a');a.href=u;a.download=name;document.body.appendChild(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(u),1000);
}
const KIND_LABEL={tiger_reserve:'Tiger Reserve',national_park:'National Park',wildlife_sanctuary:'Sanctuary',conservation_area:'Conservation',reserve_forest:'Reserve Forest',forest:'Forest',protected_area:'Protected Area'};
const KIND_COLOR={tiger_reserve:'#D97724',national_park:'#2E7D54',wildlife_sanctuary:'#5E9B63',conservation_area:'#2C7A82',reserve_forest:'#6D805B',forest:'#6D805B',protected_area:'#6D805B'};
const IUCN_LABEL={EX:'EX · Extinct',EW:'EW · Extinct in Wild',CR:'CR · Critical',EN:'EN · Endangered',VU:'VU · Vulnerable',NT:'NT · Near Thr.'};
const GROUPS=['all','Animals','Bats','Birds','Insects','Reptiles','Amphibians','Arachnids','Fish','Mollusks','Crustaceans','Invertebrates','Fungi','Flora','Microbes & Algae'];
const GRP_COL={Animals:'animals_count',Bats:'bats_count',Birds:'birds_count',Insects:'insects_count',Reptiles:'reptiles_count',Amphibians:'amphibians_count',Arachnids:'arachnids_count',Fish:'fish_count',Mollusks:'mollusks_count',Crustaceans:'crustaceans_count',Invertebrates:'invertebrates_count',Fungi:'fungi_count',Flora:'flora_count', 'Microbes & Algae':'microbes_algae_count'};
const grpCntId=g=>'cnt-'+g.replace(/[^A-Za-z0-9]+/g,'-').replace(/^-|-$/g,'');
const NOW_M=new Date().getMonth(); // 0..11

const S={
  stats:null, regions:[],
  regSlug:'all', regGrp:'all', regThr:false, regEnd:false, regNoc:false, regPeak:false, regCites:false, regVen:false, regAudio:false, regInv:false, regCz:'', regIucn:'', regSort:'iucn', regQ:'', spOff:0, spLim:60, spTotal:0, spItems:[],
  txGrp:'all', txIucn:'', txQ:'', txOff:0, txLim:48, txTotal:0, txItems:[],
  desSrc:'all', desQ:'', desOff:0, desLim:24, desTotal:0, desItems:[],
  rpQ:'', rpGrp:'all', rpOa:false, rpSort:'cited', rpOff:0, rpLim:18, rpTotal:0, rpItems:[],
  c:'all', k:'all', sp:'', q:'', sort:'featured', off:0, lim:40, total:0, items:[],
  selId:null, map:null, gmap:null, gspin:true, gRaf:0, m3d:false, sat:false, parkCache:new Map(),
  spCache:new Map(), wikiCache:new Map(), histCache:new Map(), spMiniMap:null,
  globeIdx:[], globeMap:new Map(), gMonth:-1, gRange:'', trekTheme:'all',
  nearLat:12.4244, nearLon:75.7382, nearKm:50, nearLabel:'Coorg (Madikeri)', nearPinMode:false,
};

async function api(fn,params={}){
  const qs=new URLSearchParams();
  Object.entries(params).forEach(([k,v])=>{if(v!==''&&v!=null)qs.set(k,v)});
  const r=await fetch(`../api/rpc/${fn}${qs.toString()?'?'+qs:''}`);
  if(!r.ok)throw new Error(`${fn} HTTP ${r.status}`);
  return r.json();
}

function monthSet(str){
  const set=new Set();if(!str)return set;
  const idx=m=>MONTHS.findIndex(x=>x.toLowerCase()===m.slice(0,3).toLowerCase());
  str.split(/[,;]/).forEach(part=>{
    const m=part.trim().match(/^([A-Za-z]{3,})\s*[–-]\s*([A-Za-z]{3,})$/);
    if(m){let a=idx(m[1]),b=idx(m[2]);if(a>=0&&b>=0){for(let i=0;i<12;i++){const cur=(a+i)%12;set.add(cur);if(cur===b)break}}}
    else{const a=idx(part.trim());if(a>=0)set.add(a)}
  });
  return set;
}

/* ── hero interactive 3D World View Globe (MapLibre GL globe + 3D terrain) ── */
const G_CAMS={
  globe:{center:[20,16],zoom:1.85,pitch:20,bearing:0,title:'3D World View',sub:'28,751 reserves · 82 biodiversity regions',hint:'Drag the globe to look around'},
  asia:{center:[88,24],zoom:3.4,pitch:32,bearing:-6,title:'Asia',sub:'Himalayas, Western Ghats, Borneo, Mongolia & Coral Triangle',hint:'Tap any glowing reserve on the map'},
  africa:{center:[24,-2],zoom:3.3,pitch:28,bearing:4,title:'Africa',sub:'Serengeti, Congo Basin, Kruger, Albertine Rift & Madagascar',hint:'Tap any glowing reserve on the map'},
  europe:{center:[14,50],zoom:3.8,pitch:34,bearing:0,title:'Europe',sub:'Alps, Carpathians, Balkans, Scotland, Iberia & Nordics',hint:'Tap any glowing reserve on the map'},
  na:{center:[-104,42],zoom:3.1,pitch:28,bearing:-4,title:'North America',sub:'Rockies, Yellowstone, Yosemite, Alaska, Appalachians & Mexico',hint:'Tap any glowing reserve on the map'},
  sa:{center:[-62,-16],zoom:3.0,pitch:26,bearing:6,title:'South America',sub:'Amazon Basin, Andes, Pantanal, Galápagos & Patagonia',hint:'Tap any glowing reserve on the map'},
  oce:{center:[142,-28],zoom:3.5,pitch:32,bearing:-8,title:'Australia & NZ',sub:'Great Barrier Reef, Kakadu, Tasmania & Fiordland',hint:'Tap any glowing reserve on the map'},
  ocean:{center:[-145,0],zoom:2.0,pitch:16,bearing:0,title:'Oceans & Marine Life',sub:'Pacific, Atlantic, Indian & Southern Ocean pelagic ecosystems',hint:'Drag the globe to explore reefs & open seas'},
};
let hlabelParkId=null;
function setHeroLabel(title,sub,hint,parkId=null){{const _h=$('#hlabel');if(_h)delete _h.dataset.tid}
  const el=$('#hlabel');if(!el)return;
  hlabelParkId=parkId;
  el.href=parkId?`#p/${parkId}`:'#explore';
  el.innerHTML=`<b>${esc(title)}</b><span>${esc(sub)}</span><i>${esc(hint)}</i>`;
}
function heroPad(){
  return innerWidth>900?{left:Math.round(innerWidth*0.34),top:20,right:20,bottom:90}:{left:12,top:12,right:12,bottom:20};
}
function initHeroGlobe(){
  const box=$('#wglobe');if(!box||typeof maplibregl==='undefined')return;
  const rm=matchMedia('(prefers-reduced-motion:reduce)').matches;
  const base=location.origin+location.pathname.replace(/[^/]*$/,'')+'../';
  let gmap;
  try{
    gmap=new maplibregl.Map({
      container:'wglobe',
      center:G_CAMS.globe.center,
      zoom:G_CAMS.globe.zoom,
      pitch:G_CAMS.globe.pitch,
      bearing:G_CAMS.globe.bearing,
      padding:heroPad(),
      minZoom:1.2,
      maxZoom:12,
      maxPitch:70,
      scrollZoom:false,
      attributionControl:false,
      style:{
        version:8,
        projection:{type:'globe'},
        glyphs:'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
        sky:{'atmosphere-blend':['interpolate',['linear'],['zoom'],0,1,5,1,7,0]},
        sources:{
          sat:{type:'raster',tiles:['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],tileSize:256,maxzoom:16},
          dem:{type:'raster-dem',tiles:['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'],encoding:'terrarium',tileSize:256,maxzoom:11},
          parks:{type:'vector',tiles:[`${base}tiles/public.parks/{z}/{x}/{y}.pbf?properties=id,name,kind,area_km2`],minzoom:2,maxzoom:12},
          regpts:{type:'geojson',data:{type:'FeatureCollection',features:[]}},
          hlpts:{type:'geojson',data:{type:'FeatureCollection',features:[]}},
          spbox:{type:'geojson',data:{type:'FeatureCollection',features:[]}},
        },
        terrain:{source:'dem',exaggeration:1.55},
        layers:[
          {id:'g-sat',type:'raster',source:'sat',paint:{'raster-brightness-max':0.92,'raster-contrast':0.08,'raster-saturation':0.1}},
          {id:'g-pk-f',type:'fill',source:'parks','source-layer':'public.parks',paint:{
            'fill-color':['match',['get','kind'],'tiger_reserve','#F0B35B','national_park','#4ADE80','wildlife_sanctuary','#86EFAC','conservation_area','#5EEAD4','#A3E635'],
            'fill-opacity':['interpolate',['linear'],['zoom'],2,0.58,6,0.46,11,0.28]
          }},
          {id:'g-pk-l',type:'line',source:'parks','source-layer':'public.parks',paint:{
            'line-color':['match',['get','kind'],'tiger_reserve','#FDE68A','national_park','#BBF7D0','wildlife_sanctuary','#DCFCE7','conservation_area','#99F6E4','#D9F99D'],
            'line-width':['interpolate',['linear'],['zoom'],2,0.6,7,1.8]
          }},
          {id:'g-sp-fill',type:'fill',source:'spbox',paint:{'fill-color':'#F0B35B','fill-opacity':0.16}},
          {id:'g-sp-line',type:'line',source:'spbox',paint:{'line-color':'#FDE68A','line-width':2.4,'line-dasharray':[3,2]}},
          {id:'g-hl-glow',type:'circle',source:'hlpts',paint:{
            'circle-radius':['interpolate',['linear'],['zoom'],2,['match',['get','mode'],'range',9,5.5],6,['match',['get','mode'],'range',14,8.5]],
            'circle-color':['match',['get','mode'],'range','#F0B35B','#5FD08F'],
            'circle-opacity':['match',['get','mode'],'range',0.42,0.5],
            'circle-blur':0.55
          }},
          {id:'g-hl-dot',type:'circle',source:'hlpts',paint:{
            'circle-radius':['interpolate',['linear'],['zoom'],2,['match',['get','mode'],'range',4.5,2.6],6,['match',['get','mode'],'range',6.5,4]],
            'circle-color':['match',['get','mode'],'range','#FDE68A','#86EFAC'],
            'circle-stroke-color':'#09110C',
            'circle-stroke-width':1
          }},
          {id:'g-reg-dot',type:'circle',source:'regpts',paint:{
            'circle-radius':['interpolate',['linear'],['zoom'],2,3.5,6,5.5],
            'circle-color':'#F0B35B','circle-stroke-color':'#050C08','circle-stroke-width':1.5,'circle-opacity':0.9
          }},
          {id:'g-reg-lab',type:'symbol',source:'regpts',minzoom:2.0,maxzoom:6.2,layout:{
            'text-field':['get','name'],'text-font':['Noto Sans Regular'],'text-size':10.5,'text-offset':[0,1.2],'text-max-width':10
          },paint:{'text-color':'#F2E9CE','text-halo-color':'#050C08','text-halo-width':1.4}},
        ]
      }
    });
  }catch(e){console.warn('3D globe init skipped',e);return}

  gmap.on('style.load',()=>{try{gmap.setProjection({type:'globe'})}catch{}});
  const gPop=new maplibregl.Popup({closeButton:false,closeOnClick:false,className:'gpop',offset:10});
  gmap.on('mouseenter','g-pk-f',()=>gmap.getCanvas().style.cursor='pointer');
  gmap.on('mouseleave','g-pk-f',()=>{gmap.getCanvas().style.cursor='grab';gPop.remove()});
  gmap.on('mousemove','g-pk-f',e=>{
    const f=e.features&&e.features[0];
    if(!f||!f.properties||!f.properties.id){gPop.remove();return}
    const id=+f.properties.id;
    const rec=S.globeMap.get(id);
    const nm=(rec&&rec.n)||f.properties.name||'Protected area';
    const kind=KIND_LABEL[(rec&&rec.k)||f.properties.kind]||'Reserve';
    const area=rec?rec.a:Math.round(f.properties.area_km2||0);
    const meta=[kind,area?`${fmt(area)} km²`:'',rec&&rec.bm?`Best ${rec.bm}`:''].filter(Boolean).join(' · ');
    const fl=rec&&rec.f&&rec.f.length?`<em>${esc(rec.f.slice(0,4).join(' · '))}</em>`:'';
    gPop.setLngLat(e.lngLat).setHTML(`<b>${esc(nm)}</b><small>${esc(meta)}</small>${fl}`).addTo(gmap);
  });
  gmap.on('click','g-pk-f',e=>{
    const f=e.features&&e.features[0];
    if(f&&f.properties&&f.properties.id)openPark(+f.properties.id);
  });

  // Gentle global orbital spin (pauses immediately on user drag)
  S.gspin=!rm;
  let lastT=0;
  const spin=now=>{
    if(S.gspin&&gmap&&!gmap.isMoving()){
      const dt=lastT?Math.min(0.05,(now-lastT)/1000):0.016;
      const c=gmap.getCenter();
      if(gmap.getZoom()<3.5)gmap.jumpTo({center:[((c.lng+dt*2.8+540)%360)-180,14+Math.cos(now/36000)*8]});
      else gmap.jumpTo({bearing:(gmap.getBearing()+dt*3.2)%360});
    }
    lastT=now;
    S.gRaf=requestAnimationFrame(spin);
  };
  S.gRaf=requestAnimationFrame(spin);
  const pause=()=>{
    S.gspin=false;
    const sb=$('#gspin');if(sb){sb.setAttribute('aria-pressed','false');sb.textContent='Paused'}
  };
  ['mousedown','touchstart','wheel'].forEach(ev=>gmap.getCanvas().addEventListener(ev,pause,{passive:true}));

  const sb=$('#gspin');
  if(sb){
    sb.setAttribute('aria-pressed',S.gspin?'true':'false');
    sb.textContent=S.gspin?'Spinning':'Paused';
    sb.onclick=()=>{
      S.gspin=!S.gspin;
      sb.setAttribute('aria-pressed',S.gspin?'true':'false');
      sb.textContent=S.gspin?'Spinning':'Paused';
    };
  }
  $$('.gctl button[data-cam]').forEach(b=>b.onclick=()=>{
    const key=b.dataset.cam,cam=G_CAMS[key];if(!cam)return;
    $$('.gctl button[data-cam]').forEach(x=>x.setAttribute('aria-pressed',x===b));
    pause();
    gmap.flyTo({center:cam.center,zoom:cam.zoom,pitch:cam.pitch,bearing:cam.bearing,padding:heroPad(),duration:2200,essential:true});
    setHeroLabel(cam.title,cam.sub,cam.hint,null);
  });
  addEventListener('resize',()=>{try{gmap.setPadding(heroPad())}catch{}});
  const hl=$('#hlabel');
  if(hl)hl.onclick=e=>{
    if(hlabelParkId){e.preventDefault();openPark(hlabelParkId)}
  };
  S.gmap=gmap;
}
function updateGlobeOverlay(flyToMatch=false){
  if(!S.gmap)return;
  const src=S.gmap.getSource('hlpts');
  const m=S.gMonth,sp=S.gRange;
  const active=(m>=0)||!!sp;
  let hits=[];
  if(active&&S.globeIdx.length){
    hits=S.globeIdx.filter(p=>{
      const okM=m<0||monthSet(p.bm).has(m);
      const okS=!sp||(Array.isArray(p.f)&&p.f.includes(sp));
      return okM&&okS;
    });
  }
  if(src){
    src.setData({
      type:'FeatureCollection',
      features:hits.map(p=>({
        type:'Feature',
        properties:{id:p.id,mode:sp?'range':'season'},
        geometry:{type:'Point',coordinates:[p.x,p.y]}
      }))
    });
  }
  try{
    S.gmap.setPaintProperty('g-pk-f','fill-opacity',active?['interpolate',['linear'],['zoom'],2,0.12,6,0.16,11,0.18]:['interpolate',['linear'],['zoom'],2,0.58,6,0.46,11,0.28]);
  }catch{}
  if(sp&&m>=0){
    setHeroLabel(`${sp} · ${MONTHS[m]}`,`${fmt(hits.length)} reserves in peak window`,'Click any glowing marker to open reserve');
  }else if(sp){
    setHeroLabel(`${sp} Range`,`${fmt(hits.length)} reserves carrying ${sp}`,'Click any amber ring to open reserve');
  }else if(m>=0){
    setHeroLabel(`${MONTHS[m]} Peak Season`,`${fmt(hits.length)} reserves in peak window`,'Slide Jan–Dec to watch monsoon shifts');
  }else{
    setHeroLabel(G_CAMS.globe.title,G_CAMS.globe.sub,G_CAMS.globe.hint);
  }
  if(flyToMatch&&hits.length){
    const lons=hits.map(p=>p.x),lats=hits.map(p=>p.y);
    if(hits.length===1)S.gmap.flyTo({center:[hits[0].x,hits[0].y],zoom:6.8,pitch:48,padding:heroPad(),duration:1400});
    else S.gmap.fitBounds([[Math.min(...lons)-1.5,Math.min(...lats)-1.5],[Math.max(...lons)+1.5,Math.max(...lats)+1.5]],{padding:heroPad(),maxZoom:6.5,duration:1400});
  }
}

function updateGlobeRegions(){
  if(!S.gmap||!S.regions.length)return;
  const src=S.gmap.getSource('regpts');if(!src)return;
  src.setData({
    type:'FeatureCollection',
    features:S.regions.map(r=>({
      type:'Feature',
      properties:{name:r.name,slug:r.slug,total:r.total_species},
      geometry:{type:'Point',coordinates:[(r.bbox[0]+r.bbox[2])/2,(r.bbox[1]+r.bbox[3])/2]}
    }))
  });
}

/* ── stats, seasonal feature cards & flagship strip ─────────────── */
function renderStats(st){
  const hs=$('#hstats');
  const phTotal=st.photos_total||st.webp_photos||0;
  hs.innerHTML=[
    [fmt(st.parks),'parks & reserves'],
    [fmt(st.unique_species||st.region_species_rows),'global species'],
    [fmt(phTotal),'CC species photos'],
    [fmt(st.km2),'km² protected'],
    [fmt(st.countries||66),'countries'],
  ].map(([v,l])=>`<div><dt>${v}</dt><dd>${l}</dd></div>`).join('');
  $('#st-parks').textContent=`${fmt(st.parks)} (${fmt(st.km2)} km²)`;
  $('#st-reg').textContent=`${fmt(st.unique_species||st.region_species_rows)} species · ${fmt(st.webp_photos||0)} local WebP`;
  $('#st-ps').textContent=`${fmt(st.park_species_rows)} records / ${fmt(st.parks_with_species)} parks`;
  const upd=$('#updated');
  if(upd)upd.textContent=`${fmt(st.unique_species||st.parks)} species · ${st.countries} countries · global`;
  if(st.unique_species){
    const hsEl=$('#hero-sp-cnt');if(hsEl)hsEl.textContent=fmt(st.unique_species);
    const chEl=$('#chip-sp-cnt');if(chEl)chEl.textContent=fmt(st.unique_species);
  }
  if(st.parks&&st.regions)G_CAMS.globe.sub=`${fmt(st.parks)} reserves · ${st.regions} biodiversity regions`;
  if(st.research_papers){
    const rpSub=$('#rp-sub');
    if(rpSub)rpSub.textContent=`Search ${fmt(st.research_papers)} peer-reviewed studies & open preprints (${fmt(st.oa_papers||0)} Open Access) across all 14 living-being groups, linked directly to ${fmt(st.species_with_papers||0)} species and ${fmt(st.parks_with_papers||0)} protected areas worldwide.`;
  }

  const fs=$('#flag-strip');
  fs.innerHTML=`<button data-sp="" aria-pressed="${!S.sp}">All species</button>`+
    (st.flagships||[]).slice(0,16).map(f=>`<button data-sp="${esc(f.name)}" aria-pressed="${S.sp===f.name}">${esc(f.name)}<em>${f.parks}</em></button>`).join('');
  $$('#flag-strip button').forEach(b=>b.onclick=()=>{
    S.sp=b.dataset.sp;$$('#flag-strip button').forEach(x=>x.setAttribute('aria-pressed',x===b));
    loadParks(true);
  });
  const gr=$('#g-range');
  if(gr){
    gr.innerHTML=`<option value="">Species range: All</option>`+(st.flagships||[]).map(f=>`<option value="${esc(f.name)}">${esc(f.name)} (${f.parks})</option>`).join('');
  }
}

function renderSeasonCards(items){
  const inSeason=items.filter(p=>monthSet(p.best_months).has(NOW_M));
  const pool=inSeason.length>=4?inSeason:items;
  const sub=$('#season-sub');
  if(sub)sub.textContent=`Peak ${MONTHS[NOW_M]} sighting windows worldwide, scored from 30-year NASA POWER climate normals and verified park checklists.`;
  const row=$('#season-row');
  if(!row||!pool.length)return;
  const picks=[];
  const seenPh=new Set();
  for(const p of pool){
    if(picks.length>=4)break;
    if(!p.photo||!seenPh.has(p.photo)){picks.push(p);if(p.photo)seenPh.add(p.photo);}
  }
  if(picks.length<4){
    const pickedIds=new Set(picks.map(p=>p.id));
    for(const p of pool){if(picks.length>=4)break;if(!pickedIds.has(p.id))picks.push(p);}
  }
  row.innerHTML=picks.map(p=>`<a class="scard" href="#p/${p.id}" data-pid="${p.id}">
    <div class="sc-ph">
      ${p.photo?`<img src="${esc(p.photo)}" alt="${esc(p.name)}" loading="lazy">`:`<div class="sc-no">${esc(p.country)}</div>`}
      <span class="kbadge ${esc(p.kind)}">${esc(KIND_LABEL[p.kind]||p.kind)}</span>
    </div>
    <div class="sc-body">
      <b>${esc(p.name)}</b>
      <span class="sc-loc">${esc([p.collection,p.country].filter((v,i,a)=>v&&a.indexOf(v)===i).join(', '))}</span>
      <div class="sc-meta">
        <span>Best <strong>${esc(p.best_months||'Dry season')}</strong></span>
        <span>${p.species_count?`<strong>${fmt(p.species_count)}</strong> sp`:`<strong>${fmt(Math.round(p.area_km2))}</strong> km²`}</span>
      </div>
    </div>
  </a>`).join('');
  $$('#season-row a[data-pid]').forEach(a=>a.onclick=e=>{e.preventDefault();openPark(+a.dataset.pid)});
  const p1=picks[0];
  if(p1&&!hlabelParkId){
    setHeroLabel(
      p1.name,
      `${[p1.collection,p1.country].filter((v,i,a)=>v&&a.indexOf(v)===i).join(', ')} · Peak in ${MONTHS[NOW_M]}`,
      'Open reserve card · Drag the globe to look around',
      p1.id
    );
  }
}

/* ── regional species field guide (12 taxonomic groups) ── */
function renderRegionStrip(){
  const box=$('#reg-strip');
  const nReg=S.regions.length||82;
  const nCtr=(S.stats&&S.stats.countries)||66;
  const totU=S.stats&&(S.stats.observed_species||S.stats.unique_species||S.stats.region_species_rows)||0;
  box.innerHTML=`<button class="reg-btn" data-slug="all" aria-pressed="${S.regSlug==='all'}">
    <b>All ${nReg} Regions</b>
    <small>${nCtr} countries · ${fmt(totU)} observed</small>
  </button>`+S.regions.map(r=>`<button class="reg-btn" data-slug="${esc(r.slug)}" aria-pressed="${r.slug===S.regSlug}">
    <b>${esc(r.name)}</b>
    <small>${esc(r.country)} · ${fmt(r.total_species)} species</small>
  </button>`).join('');
  $$('#reg-strip button').forEach(b=>b.onclick=()=>{
    S.regSlug=b.dataset.slug;
    $$('#reg-strip button').forEach(x=>x.setAttribute('aria-pressed',x===b));
    loadRegionSpecies(true);
  });
}

async function loadRegionSpecies(reset=true){
  if(reset){S.spOff=0;S.spItems=[]}
  if(S.regSlug==='all'&&S.stats){
    const nReg=S.regions.length||82;
    const cg=S.stats.observed_by_group||S.stats.catalog_by_group||S.stats.group_totals||{};
    const obsTot=S.stats.observed_species||S.stats.unique_species||0;
    const unobsTot=S.stats.unobserved_species||0;
    $('#reg-title').textContent=`All ${nReg} Global Regions & Oceans`;
    $('#reg-sub').innerHTML=`${fmt(obsTot)} observed Research-Grade species with ${fmt(S.stats.webp_photos||0)} local WebP photos (${fmt(S.stats.photos_total||0)} CC URLs). ${unobsTot?`Browse the <a href="#taxonomy-archive" style="color:var(--terra);font-weight:700">${fmt(unobsTot)} unobserved taxonomy-only species ↓</a>`:''}`;
    $('#cnt-all').textContent=fmt(obsTot);
    GROUPS.slice(1).forEach(g=>{const el=document.getElementById(grpCntId(g));if(el)el.textContent=fmt(cg[g]||0)});
  }else{
    const reg=S.regions.find(r=>r.slug===S.regSlug)||S.regions[0];
    if(!reg)return;
    $('#reg-title').textContent=reg.name;
    $('#reg-sub').textContent=`${reg.subtitle} — ${fmt(reg.total_species)} verified Research-Grade species recorded in iNaturalist.`;
    $('#cnt-all').textContent=fmt(reg.total_species);
    GROUPS.slice(1).forEach(g=>{const el=document.getElementById(grpCntId(g));if(el)el.textContent=fmt(reg[GRP_COL[g]]||0)});
  }

  const grid=$('#sp-grid');
  if(reset)grid.innerHTML='<p style="grid-column:1/-1;color:var(--dim)">Loading verified species…</p>';
  try{
    const res=await api('wildlife_region_species',{
      reg:S.regSlug,
      grp:S.regGrp==='all'?'':S.regGrp,
      threatened_only:S.regThr?'true':'false',
      endemic_only:S.regEnd?'true':'false',
      nocturnal_only:S.regNoc?'true':'false',
      cites_only:S.regCites?'true':'false',
      venomous_only:S.regVen?'true':'false',
      audio_only:S.regAudio?'true':'false',
      invasive_only:S.regInv?'true':'false',
      cz:S.regCz,
      iucn_f:S.regIucn,
      peak_month:S.regPeak?NOW_M:'',
      sort:S.regSort==='iucn'?'':S.regSort,
      q:S.regQ,
      lim:S.spLim,
      off:S.spOff
    });
    S.spTotal=res.total;
    S.spItems=reset?res.items:[...S.spItems,...res.items];
    if(!S.spItems.length){
      grid.innerHTML='<p style="grid-column:1/-1;color:var(--dim)">No matching species in this filter. Try clearing the search or loosening filters.</p>';
      return;
    }
    const cards=S.spItems.map(s=>{
      const k=String(s.taxon_id),isSp=!!LL.spotted[k],isWl=!!LL.wishlist[k];
      return `<article class="sp-card">
      <a href="#s/${s.taxon_id}" data-tid="${s.taxon_id}" style="text-decoration:none;color:inherit;display:flex;flex-direction:column;flex:1">
        <div class="sp-ph">
          ${s.photo_url?`<img src="${esc(s.photo_url)}" alt="${esc(s.common_name)}" title="${esc(s.photo_attr||'iNaturalist contributor')}" loading="lazy">`:`<div class="noimg">${esc(s.taxon_group)}<small>Photo on iNaturalist</small></div>`}
          <span class="grp">${esc(s.taxon_group)}</span>
          ${s.iucn_status&&IUCN_LABEL[s.iucn_status]?`<span class="iucn ${esc(s.iucn_status)}">${esc(s.iucn_status)}</span>`:''}
          ${s.regions_count===1?`<span class="end-tag">Endemic</span>`:''}
        </div>
        <div class="sp-body">
          <b>${esc(s.common_name)}</b>
          <i>${esc(s.sci_name)}</i>
          ${(s.pop_estimate||s.cites_appendix||s.venomous||s.danger_flag||s.is_invasive||s.has_audio||s.peak_months||s.climate_zone||s.diet)?`<div class="sp-specs-pills">${s.cites_appendix?`<span class="cites">CITES ${esc(s.cites_appendix)}</span>`:''}${s.venomous?`<span class="ven">Venomous</span>`:(s.danger_flag?`<span class="ven">${esc(s.danger_flag)}</span>`:'')}${s.is_invasive?`<span class="inv">Invasive</span>`:''}${s.has_audio?`<span class="aud">♪ Call</span>`:''}${s.pop_estimate?`<span class="pop">~${esc(fmtPop(s.pop_estimate))} wild</span>`:''}${s.peak_months?`<span class="pk">${esc(s.peak_months)}</span>`:''}${s.climate_zone?`<span class="cz">${esc(s.climate_zone)}</span>`:''}${s.diet?`<span>${esc(s.diet.split('(')[0].trim())}</span>`:''}</div>`:''}
          <div class="sp-meta"><span><strong>${fmt(s.obs_count)}</strong> obs</span><span>Field card →</span></div>
        </div>
      </a>
      <div class="sp-ll-row" style="padding:0 .65rem .65rem">
        <button type="button" class="sp-ll-btn${isSp?' on-sp':''}" data-act="sp" data-tid="${s.taxon_id}">${isSp?'✓ Spotted':'+ Spotted'}</button>
        <button type="button" class="sp-ll-btn${isWl?' on-wl':''}" data-act="wl" data-tid="${s.taxon_id}">${isWl?'★ Wish':'☆ Wish'}</button>
      </div>
    </article>`;
    }).join('');
    const rem=S.spTotal-S.spItems.length;
    grid.innerHTML=cards+(rem>0?`<button class="more-btn" id="sp-more" style="grid-column:1/-1;padding:.85rem">Load more species (${fmt(rem)} remaining)</button>`:'');
    $$('a[data-tid]',grid).forEach(a=>a.onclick=e=>{e.preventDefault();openSpecies(+a.dataset.tid)});
    $$('button[data-act]',grid).forEach(b=>b.onclick=()=>{
      const tid=+b.dataset.tid,s=S.spItems.find(x=>x.taxon_id===tid);if(!s)return;
      if(b.dataset.act==='sp')toggleSpotted(s);else toggleWishlist(s);
      const card=b.closest('.sp-card'),k=String(tid),spB=card.querySelector('[data-act=sp]'),wlB=card.querySelector('[data-act=wl]');
      spB.classList.toggle('on-sp',!!LL.spotted[k]);spB.textContent=LL.spotted[k]?'✓ Spotted':'+ Spotted';
      wlB.classList.toggle('on-wl',!!LL.wishlist[k]);wlB.textContent=LL.wishlist[k]?'★ Wish':'☆ Wish';
    });
    const mb=$('#sp-more');if(mb)mb.onclick=()=>{S.spOff+=S.spLim;loadRegionSpecies(false)};
  }catch(e){
    grid.innerHTML=`<p style="grid-column:1/-1;color:var(--cr)">Could not load species (${esc(e.message)}).</p>`;
  }
}

/* ── reserve explorer list ──────────────────────────────────────── */
async function loadParks(reset=true){
  if(reset){S.off=0;S.items=[]}
  $('#count').textContent='Searching reserves…';
  try{
    const res=await api('wildlife_parks',{
      c:S.c==='all'?'':S.c,
      k:S.k==='all'?'':S.k,
      sp:S.sp,
      q:S.q,
      sort:S.sort,
      lim:S.lim,
      off:S.off
    });
    S.total=res.total;
    S.items=reset?res.items:[...S.items,...res.items];
    $('#count').textContent=`${fmt(res.total)} reserves · ${fmt(res.km2)} km²`;
    renderParkList();
    if(reset&&S.c==='all'&&S.k==='all'&&!S.sp&&!S.q&&S.sort==='featured')renderSeasonCards(res.items);
  }catch(e){
    $('#count').textContent='Error loading reserves';
  }
}

function renderParkList(){
  const ul=$('#list');
  if(!S.items.length){
    ul.innerHTML='<li style="padding:1rem;color:var(--dim);font-size:.86rem">No reserves match these filters.</li>';
    return;
  }
  ul.innerHTML=S.items.map(p=>`<li><button class="pk-card${S.selId===p.id?' sel':''}" data-id="${p.id}">
    ${p.photo?`<img class="pk-th" src="${esc(p.photo)}" alt="${esc(p.name)}" loading="lazy">`:`<div class="pk-th ph">${esc(KIND_LABEL[p.kind]||'Reserve')}</div>`}
    <div class="pk-info">
      <div class="pk-top"><b>${esc(p.name)}</b><span class="kbadge ${esc(p.kind)}">${esc(KIND_LABEL[p.kind]||p.kind)}</span></div>
      <div class="pk-loc">${esc([p.collection,p.country].filter((v,i,a)=>v&&a.indexOf(v)===i).join(', '))}</div>
      <div class="pk-stats">
        <span><strong>${fmt(Math.round(p.area_km2))}</strong> km²</span>
        ${p.species_count?`<span><strong>${fmt(p.species_count)}</strong> sp</span>`:''}
        ${p.trails_count?`<span><strong>${fmt(p.trails_count)}</strong> trails</span>`:''}
        ${p.best_months?`<span>Best <strong>${esc(p.best_months)}</strong></span>`:''}
      </div>
      ${p.flagship&&p.flagship.length?`<div class="pk-flags">${p.flagship.slice(0,4).map(f=>`<span>${esc(f)}</span>`).join('')}</div>`:''}
    </div>
  </button></li>`).join('')+(S.items.length<S.total?`<li><button class="more-btn" id="load-more">Load more (${fmt(S.total-S.items.length)} remaining)</button></li>`:'');
  $$('.pk-card',ul).forEach(b=>b.onclick=()=>{
    const id=+b.dataset.id,p=S.items.find(x=>x.id===id);
    if(p&&S.map)S.map.fitBounds([[p.bbox[0],p.bbox[1]],[p.bbox[2],p.bbox[3]]],{padding:60,maxZoom:10,duration:700});
    openPark(id);
  });
  const mb=$('#load-more');if(mb)mb.onclick=()=>{S.off+=S.lim;loadParks(false)};
}

/* ── MapLibre GL vector-tile map (public.parks) ─────────────────── */
function initMap(){
  if(typeof maplibregl==='undefined')return;
  const base=location.origin+location.pathname.replace(/[^/]*$/,'')+'../';
  const map=new maplibregl.Map({
    container:'map',
    center:[84.5,19.5],
    zoom:4.1,
    minZoom:3.2,
    maxZoom:13,
    style:{
      version:8,
      glyphs:'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
      sources:{
        dark:{type:'raster',tiles:['https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}'],tileSize:256,attribution:'© Esri'},
        sat:{type:'raster',tiles:['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],tileSize:256,attribution:'© Esri'},
        dem:{type:'raster-dem',tiles:['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'],encoding:'terrarium',tileSize:256,maxzoom:11},
        parks:{type:'vector',tiles:[`${base}tiles/public.parks/{z}/{x}/{y}.pbf?properties=id,name,kind,area_km2`],minzoom:3,maxzoom:12},
        sel:{type:'geojson',data:{type:'FeatureCollection',features:[]}},
        nearpt:{type:'geojson',data:{type:'FeatureCollection',features:[]}},
      },
      layers:[
        {id:'b-dark',type:'raster',source:'dark'},
        {id:'b-sat',type:'raster',source:'sat',layout:{visibility:'none'}},
        {id:'pk-fill',type:'fill',source:'parks','source-layer':'public.parks',paint:{
          'fill-color':['match',['get','kind'],'tiger_reserve','#D97724','national_park','#2E7D54','wildlife_sanctuary','#5E9B63','conservation_area','#2C7A82','#6D805B'],
          'fill-opacity':['interpolate',['linear'],['zoom'],3,0.42,8,0.32,12,0.22]
        }},
        {id:'pk-line',type:'line',source:'parks','source-layer':'public.parks',paint:{
          'line-color':['match',['get','kind'],'tiger_reserve','#F0B35B','national_park','#63C48C','wildlife_sanctuary','#9AC4AA','conservation_area','#6CC4CF','#A4B395'],
          'line-width':['interpolate',['linear'],['zoom'],4,0.6,9,1.8]
        }},
        {id:'pk-lab',type:'symbol',source:'parks','source-layer':'public.parks',minzoom:6.5,filter:['>',['get','area_km2'],30],layout:{
          'text-field':['get','name'],'text-font':['Noto Sans Regular'],'text-size':11,'text-max-width':8
        },paint:{'text-color':'#F2E9CE','text-halo-color':'#0A1710','text-halo-width':1.5}},
        {id:'sel-box',type:'line',source:'sel',paint:{'line-color':'#F0B35B','line-width':3,'line-dasharray':[2,2]}},
        {id:'near-ring',type:'circle',source:'nearpt',paint:{'circle-radius':14,'circle-color':'#5FD08F','circle-opacity':0.22,'circle-stroke-color':'#5FD08F','circle-stroke-width':2}},
        {id:'near-dot',type:'circle',source:'nearpt',paint:{'circle-radius':5,'circle-color':'#F0B35B','circle-stroke-color':'#151A16','circle-stroke-width':1.6}},
      ]
    }
  });
  map.addControl(new maplibregl.NavigationControl({showCompass:false}),'top-right');
  map.on('mouseenter','pk-fill',()=>{if(!S.nearPinMode)map.getCanvas().style.cursor='pointer'});
  map.on('mouseleave','pk-fill',()=>{if(!S.nearPinMode)map.getCanvas().style.cursor=''});
  map.on('click',e=>{
    if(S.nearPinMode){
      S.nearPinMode=false;
      const pb=$('#near-pin');if(pb){pb.setAttribute('aria-pressed','false');pb.textContent='Drop pin on map'}
      map.getCanvas().style.cursor='';
      const la=+e.lngLat.lat.toFixed(4),lo=+e.lngLat.lng.toFixed(4);
      loadNearby(la,lo,`Pinned spot (${la}, ${lo})`);
      $('#near-me').scrollIntoView({behavior:'smooth'});
      return;
    }
    const feats=map.queryRenderedFeatures(e.point,{layers:['pk-fill']});
    const f=feats&&feats[0];
    if(f&&f.properties&&f.properties.id)openPark(+f.properties.id);
  });
  $('#bm-dark').onclick=()=>{map.setLayoutProperty('b-dark','visibility','visible');map.setLayoutProperty('b-sat','visibility','none');$('#bm-dark').setAttribute('aria-pressed','true');$('#bm-sat').setAttribute('aria-pressed','false')};
  $('#bm-sat').onclick=()=>{map.setLayoutProperty('b-dark','visibility','none');map.setLayoutProperty('b-sat','visibility','visible');$('#bm-sat').setAttribute('aria-pressed','true');$('#bm-dark').setAttribute('aria-pressed','false')};
  $('#bm-3d').onclick=()=>{
    S.m3d=!S.m3d;
    $('#bm-3d').setAttribute('aria-pressed',S.m3d?'true':'false');
    if(S.m3d){
      try{map.setProjection({type:'globe'})}catch{}
      map.setTerrain({source:'dem',exaggeration:1.5});
      map.easeTo({pitch:56,duration:900});
    }else{
      map.setTerrain(null);
      try{map.setProjection({type:'mercator'})}catch{}
      map.easeTo({pitch:0,bearing:0,duration:700});
    }
  };
  S.map=map;
}

/* ── NOAA solar / golden-hour / moon phase math + official booking portals ── */
const TZ_OFFSET={'India':330,'Sri Lanka':330,'Nepal':345,'Bhutan':360,'Thailand':420,'Vietnam':420,'Laos':420,'Cambodia':420,'Mongolia':480,'Kyrgyzstan':360,'Tajikistan':300,'Pakistan':300,'Taiwan':480,'Kazakhstan':300,'Uzbekistan':300,'South Korea':540,'Jordan':180,'Armenia':240,'Azerbaijan':240,'Malaysia':480,'Philippines':480,'Morocco':60,'Canary Islands':0,'Madagascar':180,'Tanzania':180,'Kenya':180,'South Africa':120,'Ethiopia':180,'Uganda':180,'Namibia':120,'Rwanda':120,'Lesotho':120,'Malawi':120,'Mauritius':240,'Seychelles':240,'Cape Verde':-60,'Australia':600,'Papua New Guinea':600,'French Polynesia':-600,'Fiji':720,'United States':-420,'Canada':-420,'Mexico':-360,'Greenland':-120,'Switzerland':60,'Austria':60,'Slovakia':60,'Bulgaria':120,'Ireland':0,'Serbia':60,'Wales':0,'Montenegro':60,'Albania':60,'Bosnia-Herzegovina':60,'North Macedonia':60,'Portugal':0,'Slovenia':60,'Romania':120,'Greece':120,'Croatia':60,'Scotland':0,'Georgia':240,'Iceland':0,'New Zealand':720,'Brazil':-180,'Chile':-240,'Colombia':-300,'Argentina':-180,'Ecuador':-300,'Bolivia':-240,'Peru':-300,'Uruguay':-180,'Venezuela':-240,'Paraguay':-240,'Suriname':-180,'Guyana':-240,'Costa Rica':-360,'Cuba':-300,'Dominican Republic':-240,'Bahamas':-300,'Panama':-300,'Nicaragua':-360,'Guatemala':-360,'Honduras':-360,'El Salvador':-360,'Jamaica':-300,'Belize':-360};
function fmtMin(m){const t=((Math.round(m)%1440)+1440)%1440;return `${String(Math.floor(t/60)).padStart(2,'0')}:${String(t%60).padStart(2,'0')}`}
function calcFieldLight(lat,lon,country){
  const now=new Date(),tz=TZ_OFFSET[country]??330;
  const start=new Date(Date.UTC(now.getUTCFullYear(),0,0));
  const doy=Math.floor((now-start)/86400000);
  const gamma=2*Math.PI/365*(doy-1);
  const eqTime=229.18*(0.000075+0.001868*Math.cos(gamma)-0.032077*Math.sin(gamma)-0.014615*Math.cos(2*gamma)-0.040849*Math.sin(2*gamma));
  const decl=0.006918-0.399912*Math.cos(gamma)+0.070257*Math.sin(gamma)-0.006758*Math.cos(2*gamma)+0.000907*Math.sin(2*gamma)-0.002697*Math.cos(3*gamma)+0.00148*Math.sin(3*gamma);
  const rad=lat*Math.PI/180;
  const ha=z=>{const c=(Math.cos(z*Math.PI/180)/(Math.cos(rad)*Math.cos(decl)))-Math.tan(rad)*Math.tan(decl);return Math.acos(Math.max(-1,Math.min(1,c)))*180/Math.PI};
  const haSun=ha(90.833),haCiv=ha(96),haGold=ha(84);
  const noon=720-4*lon-eqTime+tz;
  // Synodic moon phase relative to known new moon (2024-01-11 11:57 UTC)
  const syn=29.530588853;
  const age=(((now.getTime()-Date.UTC(2024,0,11,11,57,0))/86400000)%syn+syn)%syn;
  const illum=Math.round((1-Math.cos(2*Math.PI*age/syn))*50);
  const phase=age<1.8?'New Moon':age<7.4?'Waxing Crescent':age<9.2?'First Quarter':age<14.8?'Waxing Gibbous':age<16.6?'Full Moon':age<22.1?'Waning Gibbous':age<23.9?'Last Quarter':'Waning Crescent';
  const tzLbl=country==='Nepal'?'NPT':country==='Bhutan'?'BTT':(country==='India'||country==='Sri Lanka')?'IST':['Thailand','Vietnam','Laos','Cambodia'].includes(country)?'ICT':'local';
  return {dawn:fmtMin(noon-4*haCiv),sunrise:fmtMin(noon-4*haSun),goldAM:fmtMin(noon-4*haGold),goldPM:fmtMin(noon+4*haGold),sunset:fmtMin(noon+4*haSun),moon:`${phase} · ${illum}%`,tz:tzLbl,darkSky:illum<30};
}
const OFFICIAL_PORTALS={
  'Karnataka':{name:'Aranya Vihaara (Karnataka Forest Dept)',url:'https://aranyavihaara.karnataka.gov.in/'},
  'Tamil Nadu':{name:'Trek Tamil Nadu (TN Forest Dept)',url:'https://www.trektamilnadu.com/'},
  'Madhya Pradesh':{name:'MP Forest Safari Booking',url:'https://forest.mponline.gov.in/'},
  'Maharashtra':{name:'Maha Ecotourism Portal',url:'https://www.mahaecotourism.gov.in/'},
  'Uttarakhand':{name:'Corbett & UK Forest Portal',url:'https://booking.corbettgov.org/'},
  'Rajasthan':{name:'Rajasthan FMDSS Safari Booking',url:'https://fmdss.forest.rajasthan.gov.in/'},
  'Assam':{name:'Kaziranga / Assam Forest Portal',url:'https://www.kaziranga-national-park.com/'},
  'Kerala':{name:'Kerala Forest Ecotourism',url:'https://www.forest.kerala.gov.in/'},
  'Sri Lanka':{name:'Dept of Wildlife Conservation (Sri Lanka)',url:'https://www.dwc.gov.lk/'},
  'Nepal':{name:'National Trust for Nature Conservation',url:'https://ntnc.org.np/'},
  'Thailand':{name:'Dept of National Parks (Thailand)',url:'https://portal.dnp.go.th/'},
  'United States':{name:'National Park Service (NPS)',url:'https://www.nps.gov/'},
  'Canada':{name:'Parks Canada Reservations',url:'https://reservation.pc.gc.ca/'},
  'Australia':{name:'Parks Australia',url:'https://parksaustralia.gov.au/'},
  'New Zealand':{name:'Department of Conservation (DOC NZ)',url:'https://www.doc.govt.nz/'},
  'South Africa':{name:'SANParks Reservations',url:'https://www.sanparks.org/'},
  'Kenya':{name:'Kenya Wildlife Service (KWS)',url:'https://www.kws.go.ke/'},
  'Tanzania':{name:'Tanzania National Parks (TANAPA)',url:'https://www.tanzaniaparks.go.tz/'},
  'Costa Rica':{name:'SINAC Costa Rica',url:'https://www.sinac.go.cr/'},
  'Ecuador':{name:'Galápagos National Park',url:'https://www.galapagos.gob.ec/'},
  'Madagascar':{name:'Madagascar National Parks',url:'https://www.parcs-madagascar.com/'},
  'Namibia':{name:'MEFT Namibia Parks',url:'https://www.meft.gov.na/'},
  'Brazil':{name:'ICMBio (Brazil)',url:'https://www.gov.br/icmbio/'},
  'Peru':{name:'SERNANP Peru',url:'https://www.gob.pe/sernanp'},
  'Switzerland':{name:'Swiss National Park',url:'https://www.nationalpark.ch/'},
  'Iceland':{name:'Vatnajökull & Iceland Parks',url:'https://www.vatnajokulsthjodgardur.is/'},
};
function portalForPark(p){
  if(p.website&&/^https?:\/\//.test(p.website))return {name:'Official reserve website',url:p.website};
  return OFFICIAL_PORTALS[p.collection]||OFFICIAL_PORTALS[p.country]||null;
}
function monsoonNote(cm){
  if(!Array.isArray(cm)||cm.length!==12)return '';
  const wet=cm.map((m,i)=>m[2]>=240?MONTHS[i]:null).filter(Boolean);
  if(!wet.length)return '';
  return `Heavy rainfall (${wet.join(', ')}) — core safari zones in many reserves close or restrict vehicle entry during peak monsoon. Confirm locally before travelling.`;
}

/* ── reserve detail sheet (#p/<id>) + live iNaturalist + Open-Meteo ── */
function climateSVG(cm){
  if(!Array.isArray(cm)||cm.length!==12)return '';
  const W=600,H=180,cw=W/12,mr=Math.max(1,...cm.map(m=>m[2])),lo=Math.min(...cm.map(m=>m[0])),hi=Math.max(...cm.map(m=>m[1]));
  const ty=v=>26+(1-(v-lo)/Math.max(1,hi-lo))*66;
  const bars=cm.map((m,i)=>{const bh=(m[2]/mr)*54;return `<rect x="${i*cw+8}" y="${148-bh}" width="${cw-16}" height="${Math.max(1,bh)}" rx="3" fill="#4C8B68" opacity=".68"/>`}).join('');
  const maxL=cm.map((m,i)=>`${i*cw+cw/2},${ty(m[1]).toFixed(1)}`).join(' ');
  const minL=cm.map((m,i)=>`${i*cw+cw/2},${ty(m[0]).toFixed(1)}`).join(' ');
  const lbls=cm.map((m,i)=>`<text x="${i*cw+cw/2}" y="168" text-anchor="middle" font-size="11" fill="#645948">${MONTHS[i]}</text><text x="${i*cw+cw/2}" y="${(ty(m[1])-5).toFixed(1)}" text-anchor="middle" font-size="10" fill="#B55E15" font-weight="700">${Math.round(m[1])}°</text>`).join('');
  return `<svg class="clim-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Monthly temperature and rainfall">${bars}<polyline fill="none" stroke="#D97724" stroke-width="2.4" points="${maxL}"/><polyline fill="none" stroke="#2C7A82" stroke-width="2" stroke-dasharray="4 3" points="${minL}"/>${lbls}</svg>`;
}

const PEND={s:new Map(),p:new Map()};
function getSpecies(tid){
  if(S.spCache.has(tid))return Promise.resolve(S.spCache.get(tid));
  if(!PEND.s.has(tid))PEND.s.set(tid,api('wildlife_species',{tid}).then(s=>{S.spCache.set(tid,s);return s}).finally(()=>PEND.s.delete(tid)));
  return PEND.s.get(tid);
}
function getPark(id){
  if(S.parkCache.has(id))return Promise.resolve(S.parkCache.get(id));
  if(!PEND.p.has(id))PEND.p.set(id,api('wildlife_park',{pid:id}).then(p=>{S.parkCache.set(id,p);return p}).finally(()=>PEND.p.delete(id)));
  return PEND.p.get(id);
}
{
  let hov=0;
  const ahead=e=>{
    const el=e.target.closest&&e.target.closest('[data-tid],[data-pid]');if(!el)return;
    const tid=+el.dataset.tid,pid=+el.dataset.pid;
    const go=()=>{if(tid)getSpecies(tid).catch(()=>{});else if(pid)getPark(pid).catch(()=>{})};
    clearTimeout(hov);
    if(e.type==='touchstart')go();else hov=setTimeout(go,70);
  };
  document.addEventListener('pointerover',e=>{if(e.pointerType==='mouse')ahead(e)},{passive:true});
  document.addEventListener('touchstart',ahead,{passive:true});
}
// what a card already shows, so a record can open before its data arrives
function shellFrom(sel,word){
  let img='',name='';
  for(const el of document.querySelectorAll(sel)){
    if(el.closest('#sheet .panel'))continue;
    const i=el.matches('img')?el:el.querySelector('img');
    if(i&&(i.currentSrc||i.src)){img=i.currentSrc||i.src;name=i.alt||'';break}
  }
  return `<button class="sh-close" data-close aria-label="Close">×</button>
    <div class="sh-hero" style="min-height:15.5rem">${img?`<img src="${esc(img)}" alt="" style="opacity:.85">`:''}
      <div class="sh-hbody"><h2>${esc(name||'Loading '+word)}</h2><p>${name?'Loading '+word+'…':'\u00a0'}</p></div></div>
    <div class="sh-sec sh-wait" aria-hidden="true"><i></i><i></i><i></i><i></i></div>`;
}
let openTok=0;
async function openPark(id){
  destroyMiniMap();killRangeMap();
  S.selId=id;
  setRoute(`#p/${id}`);
  renderParkList();
  const sh=$('#sheet'),panel=sh.querySelector('.panel');
  sh.hidden=false;document.body.classList.add('lock');
  const tok=++openTok;
  if(!S.parkCache.has(id)){panel.innerHTML=shellFrom(`[data-pid="${id}"]`,'reserve');sh.scrollTop=0;panel.scrollTop=0}
  try{
    const p=await getPark(id);
    if(tok!==openTok)return;
    if(S.map&&p.bbox){
      const [x1,y1,x2,y2]=p.bbox;
      S.map.getSource('sel')?.setData({type:'Feature',geometry:{type:'Polygon',coordinates:[[[x1,y1],[x2,y1],[x2,y2],[x1,y2],[x1,y1]]]}});
    }
    const spList=Array.isArray(p.species)?p.species:[];
    const hasMap=typeof maplibregl!=='undefined'&&Array.isArray(p.bbox)&&p.bbox.length===4;
    const stars=(p.flagship||[]).map(name=>{
      const parts=String(name).toLowerCase().split('/').map(t=>t.trim()).filter(Boolean),tail=parts[parts.length-1].split(/\s+/).slice(1).join(' ');
      const keys=parts.map((t,i)=>(i<parts.length-1&&tail&&!/\s/.test(t)?`${t} ${tail}`:t).split(/\s+/));
      const sp=spList.filter(s=>{const n=` ${(s.common_name||'').toLowerCase().replace(/[^a-z ]/g,' ')} `;return keys.some(k=>k.every(w=>n.includes(' '+w)))}).sort((a,b)=>b.obs_count-a.obs_count)[0];
      return {name,sp};
    });
    panel.innerHTML=`
      <button class="sh-close" data-close aria-label="Close">×</button>
      <div class="sh-hero${hasMap?' has-map pk-hero':''}">
        ${hasMap?`<div id="pk-map" class="sp-range-map" role="img" aria-label="Satellite map of ${esc(p.name)} with its boundary outlined"></div><div class="pk-loc" id="pk-loc" aria-hidden="true"></div>`:''}
        ${p.photo_url?`<img src="${esc(p.photo_url)}" alt="${esc(p.name)}">`:''}
        <div class="sh-hbody">
          <span class="kbadge ${esc(p.kind)}">${esc(KIND_LABEL[p.kind]||p.kind)}</span>
          <h2 id="sh-title">${esc(p.name)}</h2>
          <p>${esc([p.collection,p.country].filter((v,i,a)=>v&&a.indexOf(v)===i).join(', '))}${p.area_km2?` · ${fmt(Math.round(p.area_km2))} km²`:''}</p>
          <div class="pk-hstats">
            <div><b>${p.species_count?fmt(p.species_count):'–'}</b><small>species logged</small></div>
            <div><b>${fmt(p.threatened_count||0)}</b><small>threatened</small></div>
            <div><b>${fmt(p.trails_count||0)}</b><small>trails inside</small></div>
            <div><b>${esc(p.best_months||'Dry season')}</b><small>best time</small></div>
          </div>
        </div>
        ${hasMap?`<div class="pk-ctl" role="group" aria-label="Map view"><button type="button" data-pkv="sat" aria-pressed="true">Satellite</button><button type="button" data-pkv="topo" aria-pressed="false">Map</button><button type="button" data-pkreset>Whole reserve</button></div>`:''}
      </div>
      ${hasMap?`<p class="range-key pk-key"><span><i class="k-sel"></i>This reserve</span><span><i class="k-oth"></i>Neighbouring reserves, click one to open</span><span><i class="k-trl"></i>Mapped trails</span><span class="k-note">Imagery: Esri, Maxar, Earthstar Geographics. Terrain: Mapzen on AWS. Boundaries and trails: OpenStreetMap contributors.</span></p>`:''}
      ${(stars.length||(Array.isArray(p.designations)&&p.designations.length))?`<div class="sh-sec">
        <h3>${stars.length?'Star residents':'Listed site'}</h3>
        ${stars.length?`<div class="pk-stars">${stars.map(s=>s.sp?`<a class="pk-star" href="#s/${s.sp.taxon_id}" data-tid="${s.sp.taxon_id}">${s.sp.photo_url?`<img src="${esc(s.sp.photo_url)}" alt="${esc(s.sp.common_name)}" loading="lazy" onerror="this.remove()">`:''}<span><b>${esc(s.name)}</b><small>${fmt(s.sp.obs_count)} sightings here</small></span></a>`:`<span class="pk-star none"><span><b>${esc(s.name)}</b><small>Known for it</small></span></span>`).join('')}</div>`:''}
        ${(Array.isArray(p.designations)&&p.designations.length)?`<div class="pk-des-row">${p.designations.map(d=>{const lbl=d.source==='unesco_wh'?'UNESCO World Heritage':d.source==='unesco_mab'?'UNESCO Biosphere':'Ramsar Wetland';return `<a class="des-badge ${esc(d.source)}" href="${esc(d.url||'#designations')}" ${d.url?'target="_blank" rel="noopener"':''}>${esc(lbl)}${d.designated_year?` (${d.designated_year})`:''}${d.name&&d.name!==p.name?` · ${esc(d.name)}`:''}</a>`}).join('')}</div>`:''}
      </div>`:''}
      <div class="sh-sec">
        <h3>5-day weather at reserve</h3>
        <div id="sh-wx" class="wx-row"><span style="grid-column:1/-1;font-size:.8rem;color:var(--dim)">Loading forecast…</span></div>
      </div>
      ${(()=>{const L=calcFieldLight(p.y,p.x,p.country);const pr=portalForPark(p);const mn=monsoonNote(p.climate_monthly);return `<div class="sh-sec">
        <h3>Today's safari light &amp; moon (${esc(L.tz)})</h3>
        <div class="light-grid">
          <div class="light-card"><small>Dawn</small><b>${L.dawn}</b></div>
          <div class="light-card"><small>Sunrise</small><b>${L.sunrise}</b></div>
          <div class="light-card"><small>AM Gold Ends</small><b>${L.goldAM}</b></div>
          <div class="light-card"><small>PM Gold / Set</small><b>${L.goldPM} / ${L.sunset}</b></div>
          <div class="light-card moon"><small>${L.darkSky?'Good bat/owl sky':'Bright moon'}</small><b>${esc(L.moon)}</b></div>
        </div>
        ${(pr||mn)?`<div class="portal-box" style="margin-top:.75rem">
          ${pr?`<div><b>Permits &amp; official booking:</b> <a href="${esc(pr.url)}" target="_blank" rel="noopener">${esc(pr.name)} ↗</a></div>`:''}
          ${mn?`<p class="monsoon-note">${esc(mn)}</p>`:''}
        </div>`:''}
      </div>`})()}
      ${p.story?`<div class="sh-sec"><h3>About this reserve</h3><p class="sh-story">${esc(p.story)}</p>${p.wiki_url?`<p class="sh-cite">Source: <a href="${esc(p.wiki_url)}" target="_blank" rel="noopener">Wikipedia — ${esc(p.wiki_title||p.name)}</a> (CC BY-SA 4.0)</p>`:''}</div>`:''}
      <div class="sh-sec">
        <h3>Species checklist</h3>
        <div id="sh-sp-tabs" class="gtabs" style="margin-bottom:.75rem"></div>
        <div id="sh-sp-grid" class="sh-sp-grid"></div>
        <div style="margin-top:.8rem;display:flex;gap:.5rem;align-items:center;flex-wrap:wrap">
          <button class="live-btn" id="btn-live-inat">Fetch live recent sightings (iNaturalist)</button>
          <span id="live-inat-st" style="font-size:.76rem;color:var(--dim)"></span>
        </div>
        <div id="live-obs" class="obs-list"></div>
      </div>
      ${p.climate_monthly?`<div class="sh-sec"><h3>Monthly climate normals</h3><p style="margin:0 0 .5rem;font-size:.82rem;color:var(--dim)">${esc(p.best_time_note||'')}</p>${climateSVG(p.climate_monthly)}</div>`:''}
      ${(Array.isArray(p.papers)&&p.papers.length)?`<div class="sh-sec"><h3>Published field research (${fmt(p.papers_count||p.papers.length)})</h3><div class="rp-list">${renderPaperCards(p.papers)}</div></div>`:''}
      ${p.trails&&p.trails.length?`<div class="sh-sec"><h3>Trails inside this reserve</h3><div class="sh-trails">${p.trails.map(t=>`<a href="../#t/${t.id}"><span><b>${esc(t.name)}</b><br><small style="color:var(--dim)">${t.km} km${t.gain?` · ${fmt(t.gain)} m`:''}${t.avg_grade_pct!=null?` · ${t.avg_grade_pct}% avg`:''}</small></span><span class="sh-tmeta">${t.difficulty?`<span class="dpill ${esc(t.difficulty)}">${esc(t.difficulty)}</span>`:''}${t.water_count?`<span class="tag-wat">${t.water_count} water</span>`:''}${t.permit_likely?`<span class="tag-perm">Permit</span>`:''}<span>→</span></span></a>`).join('')}</div></div>`:''}
    `;
    parkExtras(panel,p,spList);
    pageify(panel,{kind:'Reserves',title:p.name,photo:p.photo_url,aside:parkAside(p),actions:`<button type="button" class="pg-back${LL.parks[String(p.id)]?' on-wl':''}" id="sh-pk-save">${LL.parks[String(p.id)]?'★ Saved':'☆ Save'}</button>`});bindParkAside(panel,p,spList);
    if(hasMap)drawParkMap(p);
    panel.focus();
    const pkSave=$('#sh-pk-save');
    if(pkSave)pkSave.onclick=()=>{
      toggleParkSave(p);
      const on=!!LL.parks[String(p.id)];
      pkSave.classList.toggle('on-wl',on);
      pkSave.textContent=on?'★ Saved':'☆ Save';
    };

    const drawParkSpecies=arr=>{
      const tabs=$('#sh-sp-tabs'),grid=$('#sh-sp-grid');
      if(!arr.length){tabs.innerHTML='';grid.innerHTML='<p style="grid-column:1/-1;font-size:.82rem;color:var(--dim)">No pre-cached checklist yet — click "Fetch live recent sightings" above to pull live Research-Grade species from iNaturalist.</p>';return}
      const gs=['all',...GROUPS.slice(1).filter(g=>arr.some(s=>s.taxon_group===g))];
      tabs.innerHTML=gs.map(g=>`<button data-pg="${g}" aria-pressed="${g==='all'}">${g==='all'?'All':g} <em>${g==='all'?arr.length:arr.filter(s=>s.taxon_group===g).length}</em></button>`).join('');
      const paint=sel=>{
        const list=sel==='all'?arr:arr.filter(s=>s.taxon_group===sel);
        grid.innerHTML=list.map(s=>`<a class="sh-sp" href="#s/${s.taxon_id}" data-tid="${s.taxon_id}">
          ${s.photo_url?`<img src="${esc(s.photo_url)}" alt="${esc(s.common_name)}" loading="lazy">`:`<div style="aspect-ratio:4/3;background:var(--canopy);display:grid;place-items:center;color:var(--sage);font-size:.66rem">${esc(s.taxon_group)}</div>`}
          <div><b>${esc(s.common_name)}</b><small>${esc(s.taxon_group)} · ${fmt(s.obs_count)} obs ${s.iucn_status?`· ${esc(s.iucn_status)}`:''}</small></div>
        </a>`).join('');
        $$('a[data-tid]',grid).forEach(a=>a.onclick=e=>{e.preventDefault();openSpecies(+a.dataset.tid)});
        S.pkPaint=sel;
      };
      paint('all');
      $$('button',tabs).forEach(b=>b.onclick=()=>{$$('button',tabs).forEach(x=>x.setAttribute('aria-pressed',x===b));paint(b.dataset.pg)});
    };
    drawParkSpecies(spList);

    // Live Open-Meteo 5-day forecast
    fetch(`https://api.open-meteo.com/v1/forecast?latitude=${p.y}&longitude=${p.x}&daily=temperature_2m_max,temperature_2m_min,precipitation_sum&forecast_days=5&timezone=auto`)
      .then(r=>r.json()).then(w=>{
        const d=w.daily;if(!d||!d.time)return;
        $('#sh-wx').innerHTML=d.time.map((dt,i)=>`<div class="wx-d"><span>${new Date(dt).toLocaleDateString('en-GB',{weekday:'short'})}</span><b>${Math.round(d.temperature_2m_max[i])}° / ${Math.round(d.temperature_2m_min[i])}°</b><small>${Number(d.precipitation_sum[i]||0).toFixed(1)} mm</small></div>`).join('');
      }).catch(()=>{$('#sh-wx').innerHTML='<span style="grid-column:1/-1;font-size:.8rem;color:var(--dim)">Weather unavailable right now.</span>'});

    // Live iNaturalist button (recent observations + full species fetch incl. bats & insects!)
    $('#btn-live-inat').onclick=async()=>{
      const st=$('#live-inat-st'),ol=$('#live-obs');
      st.textContent='Querying iNaturalist live…';
      const [x1,y1,x2,y2]=p.bbox;
      const cl=(v,c)=>Math.abs(v-c)>0.4?c+(v>c?0.4:-0.4):v;
      const swlng=cl(x1,p.x),nelng=cl(x2,p.x),swlat=cl(y1,p.y),nelat=cl(y2,p.y);
      try{
        const [rObs,rBats,rMain]=await Promise.all([
          fetch(`https://api.inaturalist.org/v1/observations?swlat=${swlat}&swlng=${swlng}&nelat=${nelat}&nelng=${nelng}&quality_grade=research&iconic_taxa=Mammalia,Aves,Reptilia,Amphibia,Insecta,Arachnida,Actinopterygii,Mollusca,Fungi,Plantae&per_page=10&order_by=observed_on&order=desc`).then(r=>r.json()),
          !spList.length?fetch(`https://api.inaturalist.org/v1/observations/species_counts?swlat=${swlat}&swlng=${swlng}&nelat=${nelat}&nelng=${nelng}&quality_grade=research&taxon_id=40268&per_page=10`).then(r=>r.json()):Promise.resolve({results:[]}),
          !spList.length?fetch(`https://api.inaturalist.org/v1/observations/species_counts?swlat=${swlat}&swlng=${swlng}&nelat=${nelat}&nelng=${nelng}&quality_grade=research&iconic_taxa=Mammalia,Aves,Reptilia,Amphibia,Insecta,Arachnida,Actinopterygii,Mollusca,Fungi,Plantae&per_page=30`).then(r=>r.json()):Promise.resolve({results:[]}),
        ]);
        if(!spList.length&&rMain.results&&rMain.results.length){
          const batIds=new Set((rBats.results||[]).map(r=>r.taxon.id));
          const IM={Mammalia:'Animals',Aves:'Birds',Reptilia:'Reptiles',Amphibia:'Amphibians',Insecta:'Insects',Arachnida:'Arachnids',Actinopterygii:'Fish',Mollusca:'Mollusks',Fungi:'Fungi',Plantae:'Flora'};
          const liveArr=[...(rMain.results||[]),...(rBats.results||[])].map(r=>({
            taxon_id:r.taxon.id,common_name:r.taxon.preferred_common_name||r.taxon.name,sci_name:r.taxon.name,
            taxon_group:batIds.has(r.taxon.id)?'Bats':(IM[r.taxon.iconic_taxon_name]||'Animals'),
            iucn_status:((r.taxon.conservation_status||{}).status||'').toUpperCase()||null,
            obs_count:r.count,photo_url:((r.taxon.default_photo||{}).license_code?(r.taxon.default_photo||{}).medium_url:'')||'',inat_url:`https://www.inaturalist.org/taxa/${r.taxon.id}`
          }));
          drawParkSpecies(liveArr);
        }
        const obs=(rObs.results||[]).filter(o=>o.taxon);
        st.textContent=`${obs.length} recent verified sightings loaded`;
        ol.innerHTML=obs.map(o=>{
          const ph=(o.photos&&o.photos[0]&&o.photos[0].license_code&&o.photos[0].url)||'';
          return `<a class="obs-row" href="https://www.inaturalist.org/observations/${o.id}" target="_blank" rel="noopener">
            ${ph?`<img src="${esc(ph.replace('/square.','/small.'))}" alt="">`:`<div style="width:3.2rem;height:3.2rem;border-radius:.4rem;background:var(--canopy)"></div>`}
            <span><b>${esc(o.taxon.preferred_common_name||o.taxon.name)}</b><br><small style="color:var(--dim)">${esc(o.user?o.user.login:'Observer')} · ${esc(o.observed_on||'')}</small></span>
            <span style="font-size:.7rem;color:var(--moss);font-weight:700">View →</span>
          </a>`;
        }).join('');
      }catch(e){st.textContent='Could not reach iNaturalist right now.'}
    };
  }catch(e){
    if(tok!==openTok)return;
    panel.innerHTML=`<button class="sh-close" data-close aria-label="Close">×</button><div style="padding:2rem;color:var(--cr)">Could not load reserve (${esc(e.message)}).</div>`;
  }
}

function destroyMiniMap(){
  if(S.spMiniMap){try{S.spMiniMap.remove()}catch{}S.spMiniMap=null}
  if(S.spRangeMap&&!document.body.contains(S.spRangeMap.getContainer()))killRangeMap();
}

async function fetchWikiSummary(sciName,commonName){
  const key=(sciName||commonName||'').toLowerCase();
  if(S.wikiCache.has(key))return S.wikiCache.get(key);
  const tries=[sciName,commonName].filter(Boolean).map(n=>n.trim().replace(/\s+/g,'_'));
  for(const t of tries){
    try{
      const r=await fetch(`https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(t)}`);
      if(r.ok){
        const d=await r.json();
        if(d&&d.extract&&d.type!=='disambiguation'){S.wikiCache.set(key,d);return d}
      }
    }catch{}
  }
  S.wikiCache.set(key,null);
  return null;
}

async function openSpecies(tid){
  destroyMiniMap();
  S.selId=null;
  setRoute(`#s/${tid}`);
  const sh=$('#sheet'),panel=sh.querySelector('.panel');
  sh.hidden=false;document.body.classList.add('lock');
  const tok=++openTok;
  if(!S.spCache.has(tid)){panel.innerHTML=shellFrom(`[data-tid="${tid}"]`,'species');sh.scrollTop=0;panel.scrollTop=0}
  try{
    const s=await getSpecies(tid);
    if(tok!==openTok)return;
    if(!s||!s.taxon_id)throw new Error('Species not found');
    const regs=Array.isArray(s.regions)?s.regions:[];
    const parks=Array.isArray(s.parks)?s.parks:[];
    const iucnBadge=s.iucn_status&&IUCN_LABEL[s.iucn_status]?`<span class="iucn ${esc(s.iucn_status)}">${esc(IUCN_LABEL[s.iucn_status])}</span>`:'';
    panel.innerHTML=`
      <button class="sh-close" data-close aria-label="Close">×</button>
      <div class="sh-hero" style="min-height:15.5rem">
        ${s.photo_url?`<img src="${esc(s.photo_url)}" alt="${esc(s.common_name)}" style="opacity:.85">`:''}
        <div class="sh-hbody">
          <div class="sh-badges">
            <span class="kbadge national_park">${esc(s.taxon_group)}</span>
            ${iucnBadge}
            ${s.is_endemic?`<span class="badge-end">Regional Endemic</span>`:''}
          </div>
          <h2 id="sh-title">${esc(s.common_name)}</h2>
          <p><i>${esc(s.sci_name)}</i> · ${fmt(s.total_obs)} verified sightings${s.photo_attr?` · ${esc(s.photo_attr)}`:''}</p>
        </div>
      </div>
      <div class="sh-sec">
        <div class="sp-head4">
          <div class="st-${esc(s.iucn_status||'NA')}"><small>Conservation status</small><b>${esc(IUCN_FULL[s.iucn_status]||'Not assessed')}</b><span>${s.iucn_status?`IUCN Red List category ${esc(s.iucn_status)}`:'No IUCN category on record'}</span></div>
          ${s.pop_estimate?`<div><small>Wild population</small><b>~${esc(fmtPop(s.pop_estimate))}</b><span>${(s.pop_low&&s.pop_high)?`Range ${esc(fmtPop(s.pop_low))} to ${esc(fmtPop(s.pop_high))}`:'Estimated individuals'}</span></div>`:`<div><small>Verified sightings</small><b>${fmt(s.total_obs)}</b><span>Research-grade, iNaturalist</span></div>`}
          <div><small>Best months to see it</small><b>${esc(s.peak_months||'Year-round')}</b><span>From dated sightings</span></div>
          <div><small>Recorded in</small><b>${fmt(s.regions_count||regs.length)} region${(s.regions_count||regs.length)===1?'':'s'}</b><span>${parks.length?`${parks.length} reserve${parks.length>1?'s':''} listed below`:'No reserve records yet'}</span></div>
        </div>
        ${(()=>{
          const hasLat=s.lat_min!=null&&s.lat_max!=null;
          const fmtLat=v=>`${Math.abs(Number(v)).toFixed(1)}°${Number(v)>=0?'N':'S'}`;
          const latSpan=hasLat?`${fmtLat(s.lat_min)} – ${fmtLat(s.lat_max)}`:'';
          const popRange=(s.pop_low&&s.pop_high)?` (${fmtPop(s.pop_low)}–${fmtPop(s.pop_high)})`:'';
          const depthStr=(s.depth_max_m!=null)?`${s.depth_min_m!=null?s.depth_min_m:0}–${fmt(s.depth_max_m)} m`:'';
          const cards=[
            s.biomass_tonnes?['Global biomass',fmtBiomass(s.biomass_tonnes),'Greenspoon et al. 2023']:null,
            s.mass_g?['Adult weight',fmtMass(s.mass_g),'']:null,
            s.length_cm?['Body / max length',fmtLen(s.length_cm),'']:null,
            s.lifespan_yr?['Max lifespan',`${Number(s.lifespan_yr).toFixed(s.lifespan_yr>=10?0:1)} yrs`,'']:null,
            depthStr?['Depth range',depthStr,'FishBase v24.07']:null,
            s.habitat?['Habitat',s.habitat,'']:null,
            s.growth_form?['Growth form',s.growth_form,'Kew WCVP']:null,
            s.diet?['Diet',s.diet,'']:null,
            s.reproduction?['Reproduction',s.reproduction,'']:null,
            s.activity?['Activity cycle',s.activity,'']:null,
            s.migration?['Migration',s.migration,'']:null,
            s.venomous!=null?['Venomous',s.venomous?'Yes':'No','']:null,
            s.vulnerability!=null?['Fishing vulnerability',`${Number(s.vulnerability).toFixed(0)} / 100`,'FishBase v24.07']:null,
            s.climate_zone?['Climate zone',s.climate_zone,'']:null,
            s.hemisphere?['Hemisphere',s.hemisphere,'']:null,
          ].filter(Boolean);
          if(!cards.length)return '';
          return `</div><div class="sh-sec"><h3>Biology</h3><dl class="bio">${cards.map(([k,v,tip])=>`<div${tip?` title="${esc(tip)}"`:''}><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>${s.pop_source?`<p class="pg-note">Population source: ${esc(s.pop_source)}</p>`:''}`;
        })()}
      </div>
      <div class="sh-sec" id="sp-wiki-sec">
        <h3>Field notes (Wikipedia)</h3>
        <p class="sh-story" id="sp-wiki" style="color:var(--dim)">Fetching field notes…</p>
      </div>
      ${(()=>{const c=s.conservation;if(!c||(!c.cites_appendix&&!c.danger_flag&&!c.is_invasive))return '';const cards=[];
        if(c.cites_appendix)cards.push(`<div class="cons-card cites"><small>International Trade</small><b>CITES Appendix ${esc(c.cites_appendix)}</b><span>${c.cites_listing_date?`Listed ${esc(c.cites_listing_date)} · `:''}Regulated under CITES</span></div>`);
        if(c.danger_flag)cards.push(`<div class="cons-card danger"><small>Safety &amp; Defense</small><b>${esc(c.danger_flag)}</b><span>${esc(c.danger_note||'Documented biological hazard')}</span></div>`);
        if(c.is_invasive)cards.push(`<div class="cons-card inv"><small>Introduced Range</small><b>Global Invasive Species</b><span>${c.invasive_countries>0?`Reported invasive in ${c.invasive_countries} countries/territories`:'Listed in GISD / GRIIS global invasive registries'}</span></div>`);
        return `<div class="sh-sec"><h3>Conservation, trade &amp; safety</h3><div class="cons-grid">${cards.join('')}</div>${c.sources?`<p class="pg-note">Sources: ${esc(c.sources)}</p>`:''}</div>`;
      })()}
      ${(Array.isArray(s.vernaculars)&&s.vernaculars.length)?`<div class="sh-sec">
        <h3>Names around the world (${s.vernaculars.length})</h3>
        <div class="vern-chips">${s.vernaculars.map(v=>`<span class="vern-chip"><em>${esc(v.lang_label||v.lang)}</em><b>${esc(v.name)}</b></span>`).join('')}</div>
      </div>`:''}
      <div class="sh-sec">
        <h3>When to spot it (monthly sightings)</h3>
        <div id="sp-hist" class="sp-hist-wrap"><span style="font-size:.8rem;color:var(--dim)">Loading 12-month sighting calendar…</span></div>
      </div>
      <div class="sh-sec">
        <h3>Real calls &amp; audio recordings</h3>
        <div id="sp-audio" class="audio-list"><span style="font-size:.8rem;color:var(--dim)">Checking iNaturalist audio archives…</span></div>
      </div>
      ${(Array.isArray(s.relatives)&&s.relatives.length)?`<div class="sh-sec">
        <h3>Related species in ${esc(s.family||'same family')} (${s.relatives.length})</h3>
        <div class="rel-grid">${s.relatives.map(r=>`<a class="rel-card" href="#s/${r.taxon_id}" data-tid="${r.taxon_id}">
          ${r.photo_url?`<img src="${esc(r.photo_url)}" alt="${esc(r.common_name)}" loading="lazy">`:''}
          <div><b>${esc(r.common_name)}</b><small>${esc(r.iucn_status||r.taxon_group)} · ${fmt(r.total_obs)} obs</small></div>
        </a>`).join('')}</div>
      </div>`:''}
      ${regs.length?`<div class="sh-sec">
        <h3>Biogeographic regions (${regs.length})</h3>
        <div class="reg-chips" id="sp-reg-chips">${regs.map(r=>`<button type="button" data-reg="${esc(r.slug)}" data-name="${esc(r.name)}">${esc(r.name)}<em>${fmt(r.obs_count)}</em></button>`).join('')}</div>
      </div>`:''}
      ${parks.length?`<div class="sh-sec">
        <h3>Where to see it: reserves (${parks.length})</h3>
        <div class="rsv-grid" id="sp-parks">${(()=>{const mx=Math.max(1,...parks.map(p=>+p.obs_count||0));return parks.map(p=>`<a class="rsv" href="#p/${p.id}" data-pid="${p.id}"><span class="kbadge ${esc(p.kind)}">${esc(KIND_LABEL[p.kind]||p.kind)}</span><b>${esc(p.name)}</b><small>${esc([p.collection,p.country].filter((v,i,a)=>v&&a.indexOf(v)===i).join(', '))}</small><span class="rsv-meta"><span>${p.best_months?`Best <b>${esc(p.best_months)}</b>`:''}</span><span><b>${fmt(p.obs_count)}</b> sightings</span></span><i class="rsv-bar" style="width:${Math.max(4,Math.round((+p.obs_count||0)/mx*100))}%"></i></a>`).join('')})()}</div>
      </div>`:''}
      <div class="sh-sec">
        <h3>Recent verified sightings</h3>
        <div id="sp-mini-map" class="sp-mini-map"></div>
        <div id="sp-obs" class="obs-list"><span style="font-size:.8rem;color:var(--dim)">Loading live sightings…</span></div>
      </div>
      ${(Array.isArray(s.papers)&&s.papers.length)?`<div class="sh-sec">
        <h3>Peer-reviewed research (${fmt(s.papers_count||s.papers.length)})</h3>
        <div class="rp-list">${renderPaperCards(s.papers)}</div>
      </div>`:''}
    `;
    addRangeSec(panel,s,regs,parks);pageify(panel,{kind:'Species',title:s.common_name,photo:s.photo_url,aside:speciesAside(s),actions:`<button type="button" class="pg-back${LL.spotted[String(s.taxon_id)]?' on-sp':''}" id="sp-btn-sp">${LL.spotted[String(s.taxon_id)]?'✓ Spotted':'+ Spotted'}</button><button type="button" class="pg-back${LL.wishlist[String(s.taxon_id)]?' on-wl':''}" id="sp-btn-wl">${LL.wishlist[String(s.taxon_id)]?'★ Wishlisted':'☆ Wishlist'}</button>`});bindSpeciesAside(panel,s,parks,regs);drawRangeMap(s,regs,parks);
    panel.focus();
    const pkSave=$('#sh-pk-save');
    if(pkSave)pkSave.onclick=()=>{
      toggleParkSave(p);
      const on=!!LL.parks[String(p.id)];
      pkSave.classList.toggle('on-wl',on);
      pkSave.textContent=on?'★ Saved in Life List':'☆ Save reserve';
    };

    const spB=$('#sp-btn-sp'),wlB=$('#sp-btn-wl');
    const syncLL=()=>{
      const k=String(s.taxon_id);
      if(spB){spB.classList.toggle('on-sp',!!LL.spotted[k]);spB.textContent=LL.spotted[k]?'✓ Spotted':'+ Spotted'}
      if(wlB){wlB.classList.toggle('on-wl',!!LL.wishlist[k]);wlB.textContent=LL.wishlist[k]?'★ Wishlisted':'☆ Wishlist'}
    };
    if(spB)spB.onclick=()=>{toggleSpotted(s);syncLL()};
    if(wlB)wlB.onclick=()=>{toggleWishlist(s);syncLL()};
    const gRangeBtn=$('#sp-btn-globe');
    if(gRangeBtn&&S.gmap){
      gRangeBtn.onclick=()=>{
        const x1=Math.max(-180,Number(s.lon_min)),x2=Math.min(180,Number(s.lon_max));
        const y1=Math.max(-85,Number(s.lat_min)),y2=Math.min(85,Number(s.lat_max));
        closeSheet(true);
        S.gspin=false;
        const sb=$('#gspin');if(sb){sb.setAttribute('aria-pressed','false');sb.textContent='Paused'}
        const src=S.gmap.getSource('spbox');
        if(src){
          src.setData({type:'FeatureCollection',features:[{type:'Feature',geometry:{type:'Polygon',coordinates:[[[x1,y1],[x2,y1],[x2,y2],[x1,y2],[x1,y1]]]}}]});
        }
        setHeroLabel(s.common_name,`${s.climate_zone||'Global'} · ${s.peak_months||'Year-round'} · ${fmt(s.total_obs)} obs`,'Observed range extent across Earth');
        $('#lhero').scrollIntoView({behavior:'smooth'});
        if(Math.abs(x2-x1)>200){
          S.gmap.flyTo({center:[0,(y1+y2)/2],zoom:1.5,pitch:16,padding:heroPad(),duration:1600});
        }else{
          S.gmap.fitBounds([[x1,y1],[x2,y2]],{padding:heroPad(),maxZoom:5.5,duration:1600});
        }
      };
    }
    $$('.rel-card[data-tid]',panel).forEach(a=>a.onclick=e=>{e.preventDefault();openSpecies(+a.dataset.tid)});

    $$('#sp-reg-chips button',panel).forEach(b=>b.onclick=()=>{
      const slug=b.dataset.reg;
      closeSheet(true);
      S.regSlug=slug;
      $$('#reg-strip button').forEach(x=>x.setAttribute('aria-pressed',x.dataset.slug===slug));
      loadRegionSpecies(true);
      $('#species-guide').scrollIntoView({behavior:'smooth'});
    });
    $$('a[data-pid]',panel).forEach(a=>a.onclick=e=>{e.preventDefault();openPark(+a.dataset.pid)});

    // Async Wikipedia summary
    fetchWikiSummary(s.sci_name,s.common_name).then(w=>{
      const el=$('#sp-wiki');if(!el)return;
      if(w&&w.extract){
        el.style.color='#2D2820';
        el.textContent=w.extract;
        const sec=$('#sp-wiki-sec');
        const link=w.content_urls&&w.content_urls.desktop&&w.content_urls.desktop.page;
        if(sec&&link)sec.insertAdjacentHTML('beforeend',`<p class="sh-cite">Source: <a href="${esc(link)}" target="_blank" rel="noopener">Wikipedia — ${esc(w.title||s.common_name)}</a> (CC BY-SA 4.0)</p>`);
      }else{
        el.textContent='No Wikipedia summary found for this species yet. Check the iNaturalist link above for taxonomy and range details.';
      }
    });

    // 12-month sighting calendar: INSTANT 0ms from precomputed DB monthly_obs (live fallback if missing)
    const drawHist=(vals,tot,scope)=>{
      const curBox=$('#sp-hist');if(!curBox)return;
      if(!tot){curBox.innerHTML='<span style="font-size:.8rem;color:var(--dim)">No dated Research-Grade sightings recorded yet.</span>';return}
      const mx=Math.max(1,...vals);
      const peaks=[];
      const nowM=new Date().getMonth();let peakSum=0;
      const bars=vals.map((v,i)=>{
        const isPeak=v>0&&v>=mx*0.65;
        if(isPeak){peaks.push(MONTHS[i]);peakSum+=v}
        const pct=v>0?Math.max(4,Math.round(v/mx*100)):1;
        return `<div class="ss-col${isPeak?' peak':''}${i===nowM?' now':''}" tabindex="0" title="${MONTHS[i]}: ${fmt(v)} verified sightings (${Math.round(v/tot*100)}% of the year)"><em>${fmt(v)}</em><div class="ss-bar" style="height:${pct}%"></div><span>${MONTHS[i]}</span></div>`;
      }).join('');
      curBox.innerHTML=`<div class="sp-season" role="img" aria-label="Verified sightings by month">${bars}</div><p class="sp-hsum"><b>${esc(s.peak_months||(peaks.length?peaks.join(', '):'Year-round'))}</b> ${peaks.length?`hold ${Math.round(peakSum/tot*100)}% of ${fmt(tot)} dated sightings`:`· ${fmt(tot)} dated sightings`} (${esc(scope)}, iNaturalist). The outlined month is now. More sightings can also mean more visitors, not only more animals.</p>`;
    };
    if(Array.isArray(s.monthly_obs)&&s.monthly_obs.length===12){
      const vals=s.monthly_obs.map(v=>Number(v||0));
      const tot=vals.reduce((a,b)=>a+b,0);
      drawHist(vals,tot,'Global · precomputed');
    }else{
      (async()=>{
        const box=$('#sp-hist');if(!box)return;
        try{
          let h=S.histCache.get(tid);
          if(!h){
            const rGlobal=await fetch(`https://api.inaturalist.org/v1/observations/histogram?date_field=observed&interval=month_of_year&taxon_id=${tid}&quality_grade=research`).then(r=>r.json());
            const m=(rGlobal.results&&rGlobal.results.month_of_year)||{};
            const tot=Object.values(m).reduce((a,b)=>a+Number(b||0),0);
            h={m,tot,scope:'Global'};S.histCache.set(tid,h);
          }
          drawHist(MONTHS.map((_,i)=>Number(h.m[String(i+1)]||0)),h.tot,h.scope);
        }catch{
          const curBox=$('#sp-hist');if(curBox)curBox.innerHTML='<span style="font-size:.8rem;color:var(--dim)">Could not reach iNaturalist for monthly sightings right now.</span>';
        }
      })();
    }

    // Real audio recordings: INSTANT from pre-indexed CC/CC0 DB table, fallback to live iNaturalist API
    if(Array.isArray(s.audio)&&s.audio.length){
      const box=$('#sp-audio');
      if(box){
        box.innerHTML=s.audio.map(r=>`<div class="audio-row">
          <audio controls preload="none" src="${esc(r.audio_url)}"></audio>
          <div class="audio-meta"><span>${r.quality?`<b class="audio-q">Q:${esc(r.quality)}</b>`:''}${esc([r.call_type,r.country,r.duration_s?`${Math.round(r.duration_s)}s`:'',r.recordist,r.license].filter(Boolean).join(' · '))}</span>${r.source_url?`<a href="${esc(r.source_url)}" target="_blank" rel="noopener">${esc(r.source||'Source')} ↗</a>`:''}</div>
        </div>`).join('');
      }
    }else{
      fetch(`https://api.inaturalist.org/v1/observations?taxon_id=${tid}&sounds=true&quality_grade=research&per_page=4`)
        .then(r=>r.json()).then(d=>{
          const box=$('#sp-audio');if(!box)return;
          const rows=[];
          (d.results||[]).forEach(o=>{
            const snd=(o.sounds||[])[0];
            if(snd&&snd.file_url)rows.push({id:o.id,url:snd.file_url,attr:snd.attribution||(o.user?o.user.login:'Observer'),date:o.observed_on||'',place:o.place_guess||''});
          });
          if(!rows.length){
            box.innerHTML='<span style="font-size:.8rem;color:var(--dim)">No Research-Grade audio recordings archived yet for this species.</span>';
            return;
          }
          box.innerHTML=rows.map(r=>`<div class="audio-row">
            <audio controls preload="none" src="${esc(r.url)}"></audio>
            <div class="audio-meta"><span>${esc(r.place||r.date||'Field recording')} · ${esc(r.attr)}</span><a href="https://www.inaturalist.org/observations/${r.id}" target="_blank" rel="noopener">Obs #${r.id} ↗</a></div>
          </div>`).join('');
        }).catch(()=>{const box=$('#sp-audio');if(box)box.innerHTML='<span style="font-size:.8rem;color:var(--dim)">Could not reach audio archive right now.</span>'});
    }

    // Async recent verified sightings + mini MapLibre map (global)
    fetch(`https://api.inaturalist.org/v1/observations?taxon_id=${tid}&quality_grade=research&per_page=15&order_by=observed_on&order=desc`)
      .then(r=>r.json()).then(d=>{
        const obsBox=$('#sp-obs'),mapEl=$('#sp-mini-map');if(!obsBox)return;
        const obs=(d.results||[]).filter(o=>o.geojson&&o.geojson.coordinates);
        if(!obs.length){
          if(mapEl)mapEl.style.display='none';
          obsBox.innerHTML='<span style="font-size:.8rem;color:var(--dim)">No recent georeferenced Research-Grade sightings in this region window.</span>';
          return;
        }
        if(mapEl&&typeof maplibregl!=='undefined'&&!$('#sheet').hidden){
          destroyMiniMap();
          const feats=obs.map(o=>({
            type:'Feature',
            properties:{id:o.id,date:o.observed_on||'',place:o.place_guess||''},
            geometry:{type:'Point',coordinates:o.geojson.coordinates}
          }));
          const lons=feats.map(f=>f.geometry.coordinates[0]),lats=feats.map(f=>f.geometry.coordinates[1]);
          const mm=new maplibregl.Map({
            container:'sp-mini-map',
            bounds:[[Math.min(...lons)-1,Math.min(...lats)-1],[Math.max(...lons)+1,Math.max(...lats)+1]],
            fitBoundsOptions:{padding:26,maxZoom:8},
            attributionControl:false,
            style:{
              version:8,
              sources:{
                dark:{type:'raster',tiles:['https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}'],tileSize:256},
                pts:{type:'geojson',data:{type:'FeatureCollection',features:feats}},
              },
              layers:[
                {id:'d',type:'raster',source:'dark'},
                {id:'p',type:'circle',source:'pts',paint:{'circle-radius':6,'circle-color':'#F0B35B','circle-stroke-color':'#151A16','circle-stroke-width':1.6,'circle-opacity':0.92}}
              ]
            }
          });
          mm.on('click','p',e=>{const f=e.features&&e.features[0];if(f)window.open(`https://www.inaturalist.org/observations/${f.properties.id}`,'_blank','noopener')});
          S.spMiniMap=mm;
        }
        obsBox.innerHTML=obs.slice(0,6).map(o=>{
          const ph=(o.photos&&o.photos[0]&&o.photos[0].license_code&&o.photos[0].url)||'';
          return `<a class="obs-row" href="https://www.inaturalist.org/observations/${o.id}" target="_blank" rel="noopener">
            ${ph?`<img src="${esc(ph.replace('/square.','/small.'))}" alt="">`:`<div style="width:3.2rem;height:3.2rem;border-radius:.4rem;background:var(--canopy)"></div>`}
            <span><b>${esc(o.place_guess||'Verified sighting')}</b><br><small style="color:var(--dim)">${esc(o.user?o.user.login:'Observer')} · ${esc(o.observed_on||'')}</small></span>
            <span style="font-size:.7rem;color:var(--terra);font-weight:700">View →</span>
          </a>`;
        }).join('');
      }).catch(()=>{const obsBox=$('#sp-obs');if(obsBox)obsBox.innerHTML='<span style="font-size:.8rem;color:var(--dim)">Could not reach iNaturalist right now.</span>'});
  }catch(e){
    if(tok!==openTok)return;
    panel.innerHTML=`<button class="sh-close" data-close aria-label="Close">×</button><div style="padding:2rem;color:var(--cr)">Could not load species (${esc(e.message)}).</div>`;
  }
}

function openLifeList(tab='spotted'){
  destroyMiniMap();
  S.selId=null;
  const sh=$('#sheet'),panel=sh.querySelector('.panel');
  sh.hidden=false;document.body.classList.add('lock');
  const spArr=Object.values(LL.spotted),wlArr=Object.values(LL.wishlist),pkArr=Object.values(LL.parks);
  const gCnt=g=>spArr.filter(x=>x.grp===g).length;
  const draw=cur=>{
    const items=cur==='spotted'?spArr:cur==='wishlist'?wlArr:pkArr;
    panel.innerHTML=`
      <button class="sh-close" data-close aria-label="Close">×</button>
      <div class="sh-hero" style="min-height:10rem">
        <div class="sh-hbody">
          <span class="kbadge tiger_reserve">Saved locally · No sign-up</span>
          <h2 id="sh-title">Your Life List</h2>
          <p>${spArr.length} spotted · ${wlArr.length} wishlist · ${pkArr.length} saved reserves (stored in your browser)</p>
        </div>
      </div>
      <div class="sh-sec">
        <h3>Spotted breakdown</h3>
        <div class="ll-bars">${GROUPS.slice(1).map(g=>`<div class="ll-stat"><span>${g}</span><b>${gCnt(g)}</b></div>`).join('')}</div>
        <div class="sp-acts">
          <button type="button" class="btn pri" id="ll-csv">Export CSV</button>
          <button type="button" class="btn outline" id="ll-json">Export JSON</button>
          <button type="button" class="btn outline" id="ll-clear" style="margin-left:auto;color:var(--cr)">Clear list</button>
        </div>
      </div>
      <div class="sh-sec">
        <div class="gtabs" id="ll-tabs" style="margin-bottom:.8rem">
          <button type="button" data-lt="spotted" aria-pressed="${cur==='spotted'}">Spotted <em>${spArr.length}</em></button>
          <button type="button" data-lt="wishlist" aria-pressed="${cur==='wishlist'}">Wishlist <em>${wlArr.length}</em></button>
          <button type="button" data-lt="parks" aria-pressed="${cur==='parks'}">Saved Reserves <em>${pkArr.length}</em></button>
        </div>
        <div class="ll-list" id="ll-list">
          ${!items.length?`<p style="color:var(--dim);font-size:.86rem">Nothing here yet. Tap <b>+ Spotted</b> or <b>☆ Wish</b> on any species card, or save a reserve while exploring.</p>`:
            items.map(it=>cur==='parks'
              ?`<div class="ll-row">${it.photo?`<img src="${esc(it.photo)}" alt="">`:`<div class="ll-ph">${esc(it.country||'Park')}</div>`}<a href="#p/${it.id}" data-pid="${it.id}"><b>${esc(it.name)}</b><br><small style="color:var(--dim)">${esc([it.col,it.country,it.bm].filter(Boolean).join(' · '))}</small></a><button type="button" class="ll-rm" data-rm="${it.id}">Remove</button></div>`
              :`<div class="ll-row">${it.photo?`<img src="${esc(it.photo)}" alt="">`:`<div class="ll-ph">${esc(it.grp||'Sp')}</div>`}<a href="#s/${it.id}" data-tid="${it.id}"><b>${esc(it.name)}</b><br><small style="color:var(--dim)"><i>${esc(it.sci)}</i> · ${esc(it.grp)}${it.iucn?` · ${esc(it.iucn)}`:''}</small></a><button type="button" class="ll-rm" data-rm="${it.id}">Remove</button></div>`
            ).join('')}
        </div>
      </div>`;
    panel.focus();
    $$('#ll-tabs button',panel).forEach(b=>b.onclick=()=>openLifeList(b.dataset.lt));
    $$('a[data-tid]',panel).forEach(a=>a.onclick=e=>{e.preventDefault();openSpecies(+a.dataset.tid)});
    $$('a[data-pid]',panel).forEach(a=>a.onclick=e=>{e.preventDefault();openPark(+a.dataset.pid)});
    $$('button[data-rm]',panel).forEach(b=>b.onclick=()=>{
      const k=b.dataset.rm;
      if(cur==='spotted')delete LL.spotted[k];
      else if(cur==='wishlist')delete LL.wishlist[k];
      else delete LL.parks[k];
      saveLL();openLifeList(cur);
    });
    $('#ll-json').onclick=()=>dlFile('bro-knows-wildlife-lifelist.json',JSON.stringify(LL,null,2),'application/json');
    $('#ll-csv').onclick=()=>{
      const escC=v=>`"${String(v??'').replace(/"/g,'""')}"`;
      const rows=[['list','id','name','scientific_or_country','group_or_kind','iucn_or_best_months','saved_date']];
      spArr.forEach(x=>rows.push(['spotted',x.id,x.name,x.sci,x.grp,x.iucn,x.at]));
      wlArr.forEach(x=>rows.push(['wishlist',x.id,x.name,x.sci,x.grp,x.iucn,x.at]));
      pkArr.forEach(x=>rows.push(['reserve',x.id,x.name,x.country,x.kind,x.bm,x.at]));
      dlFile('bro-knows-wildlife-lifelist.csv',rows.map(r=>r.map(escC).join(',')).join('\n'),'text/csv');
    };
    $('#ll-clear').onclick=()=>{
      if(confirm('Clear your entire Life List and saved reserves from this browser?')){
        LL={spotted:{},wishlist:{},parks:{}};saveLL();openLifeList(cur);
      }
    };
  };
  draw(tab);
}

/* ── full-page record view: own address, browser Back, research side panel ── */
const BASE_TITLE=document.title;
function setRoute(h){
  if(location.hash===h)return;
  history.pushState({wl:((history.state&&history.state.wl)||0)+1},'',h);
}
function hideSheet(){
  destroyMiniMap();killRangeMap();
  $('#sheet').hidden=true;document.body.classList.remove('lock');
  S.selId=null;renderParkList();document.title=BASE_TITLE;
}
function closeSheet(home){
  const onRoute=/^#[ps]\//.test(location.hash),n=(history.state&&history.state.wl)||0;
  if(onRoute&&n>0){if(home===true){hideSheet();history.go(-n)}else history.back();return}
  hideSheet();
  if(onRoute)history.replaceState(null,'',location.pathname+location.search);
}
function dlCSV(name,rows){
  const q=v=>{v=v==null?'':String(v);if(/^[=+\-@]/.test(v))v="'"+v;return /[",\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v};
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([rows.map(r=>r.map(q).join(',')).join('\n')],{type:'text/csv'}));
  a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
}
const slugify=t=>String(t||'record').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,60);
const recordUrl=()=>location.origin+location.pathname+location.hash;
const today=()=>new Date().toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'});
function citeCard(text){
  return `<div class="pg-card"><h4>Cite this record</h4><p class="pg-cite">${esc(text)}</p>
    <button type="button" class="pg-btn" data-copy="${esc(text)}">Copy citation</button>
    <p class="pg-note">For published work, cite the original sources linked below as well.</p></div>`;
}
function speciesAside(s){
  const tx=[['Kingdom',s.kingdom],['Phylum',s.phylum],['Class',s.taxon_class],['Order',s.taxon_order],['Family',s.family],['Species',s.sci_name]].filter(r=>r[1]);
  const sci=encodeURIComponent(s.sci_name||s.common_name);
  const cite=`Bro Knows A Spot Wildlife (${new Date().getFullYear()}). ${s.common_name} (${s.sci_name}), species record. Compiled from iNaturalist research-grade observations and the IUCN Red List. ${recordUrl()} (accessed ${today()}).`;
  return `
    <div class="pg-card"><h4>Classification</h4><dl>${tx.map(r=>`<dt>${r[0]}</dt><dd>${r[0]==='Species'?`<i>${esc(r[1])}</i>`:esc(r[1])}</dd>`).join('')}</dl></div>
    <div class="pg-card"><h4>Range and counts</h4><dl>
      <dt>Verified sightings</dt><dd>${fmt(s.total_obs)}</dd>
      ${s.lat_min!=null?`<dt>Latitude</dt><dd>${Number(s.lat_min).toFixed(2)} to ${Number(s.lat_max).toFixed(2)}</dd>`:''}
      ${s.lon_min!=null?`<dt>Longitude</dt><dd>${Number(s.lon_min).toFixed(2)} to ${Number(s.lon_max).toFixed(2)}</dd>`:''}
    </dl><p class="pg-note">Sighting counts follow where people look, so they show observer effort as much as abundance.</p></div>
    <div class="pg-card"><h4>Download data</h4>
      <button type="button" class="pg-btn" id="pg-csv-month">Monthly sightings (CSV)</button>
      <button type="button" class="pg-btn" id="pg-csv-parks">Reserves and regions (CSV)</button>
    </div>
    ${citeCard(cite)}
    <div class="pg-card pg-links"><h4>Original sources</h4>
      <a href="${esc(s.inat_url)}" target="_blank" rel="noopener">iNaturalist taxon page <span>↗</span></a>
      <a href="https://www.gbif.org/species/search?q=${sci}" target="_blank" rel="noopener">GBIF occurrence records <span>↗</span></a>
      <a href="https://www.iucnredlist.org/search?query=${sci}&searchType=species" target="_blank" rel="noopener">IUCN Red List assessment <span>↗</span></a>
      <a href="https://scholar.google.com/scholar?q=%22${sci}%22" target="_blank" rel="noopener">Papers on Google Scholar <span>↗</span></a>
      <a href="https://en.wikipedia.org/wiki/${encodeURIComponent((s.sci_name||s.common_name).replace(/\s+/g,'_'))}" target="_blank" rel="noopener">Wikipedia article <span>↗</span></a>
    </div>
`;
}
function bindSpeciesAside(panel,s,parks,regs){
  const M=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  const a=$('#pg-csv-month'),b=$('#pg-csv-parks'),mo=Array.isArray(s.monthly_obs)?s.monthly_obs:[];
  if(a){if(!mo.length)a.remove();else a.onclick=()=>dlCSV(`${slugify(s.sci_name)}-monthly-sightings.csv`,[['taxon_id','scientific_name','month','verified_sightings'],...mo.map((v,i)=>[s.taxon_id,s.sci_name,M[i],typeof v==='object'&&v?(v.n??v.count??v.obs??''):v])])}
  if(b){if(!parks.length&&!regs.length)b.remove();else b.onclick=()=>dlCSV(`${slugify(s.sci_name)}-localities.csv`,[['taxon_id','scientific_name','locality_type','name','country','verified_sightings'],...regs.map(r=>[s.taxon_id,s.sci_name,'region',r.name,r.country||'',r.obs_count]),...parks.map(p=>[s.taxon_id,s.sci_name,'reserve',p.name,p.country||'',p.obs_count])])}
}
function parkAside(p){
  const cite=`Bro Knows A Spot Wildlife (${new Date().getFullYear()}). ${p.name}${p.country?`, ${p.country}`:''}, reserve record and species checklist. Compiled from OpenStreetMap boundaries and iNaturalist research-grade observations. ${recordUrl()} (accessed ${today()}).`;
  const q=encodeURIComponent(p.name);
  const bb=Array.isArray(p.bbox)?p.bbox.map(v=>Number(v).toFixed(3)):null;
  return `
    <div class="pg-card"><h4>Site record</h4><dl>
      <dt>Type</dt><dd>${esc(KIND_LABEL[p.kind]||p.kind||'Protected area')}</dd>
      ${p.country?`<dt>Country</dt><dd>${esc(p.country)}</dd>`:''}
      ${p.area_km2?`<dt>Area</dt><dd>${fmt(Math.round(p.area_km2))} km²</dd>`:''}
      ${p.y!=null?`<dt>Centre</dt><dd>${Number(p.y).toFixed(4)}, ${Number(p.x).toFixed(4)}</dd>`:''}
      ${bb?`<dt>Bounds W,S,E,N</dt><dd>${bb.join(', ')}</dd>`:''}
      <dt>Species logged</dt><dd>${fmt(p.species_count||0)}</dd>
      <dt>Threatened</dt><dd>${fmt(p.threatened_count||0)}</dd>
    </dl><p class="pg-note">A checklist records what observers have photographed here. A species missing from it may still be present.</p></div>
    <div class="pg-card"><h4>Download data</h4>
      <button type="button" class="pg-btn" id="pg-csv-check">Species checklist (CSV)</button>
    </div>
    ${citeCard(cite)}
    <div class="pg-card pg-links"><h4>Original sources</h4>
      ${bb?`<a href="https://www.inaturalist.org/observations?swlng=${bb[0]}&swlat=${bb[1]}&nelng=${bb[2]}&nelat=${bb[3]}&quality_grade=research" target="_blank" rel="noopener">iNaturalist observations here <span>↗</span></a>`:''}
      <a href="https://www.protectedplanet.net/en/search-areas?search_term=${q}" target="_blank" rel="noopener">Protected Planet (WDPA) <span>↗</span></a>
      ${p.wiki_url?`<a href="${esc(p.wiki_url)}" target="_blank" rel="noopener">Wikipedia article <span>↗</span></a>`:''}
      <a href="https://scholar.google.com/scholar?q=%22${q}%22+biodiversity" target="_blank" rel="noopener">Papers on Google Scholar <span>↗</span></a>
    </div>`;
}
function bindParkAside(panel,p,spList){
  const b=$('#pg-csv-check');if(!b)return;
  if(!spList.length){b.closest('.pg-card').remove();return}
  b.onclick=()=>dlCSV(`${slugify(p.name)}-species-checklist.csv`,[['reserve','taxon_id','common_name','scientific_name','group','iucn_status','verified_sightings'],...spList.map(s=>[p.name,s.taxon_id,s.common_name,s.sci_name||'',s.taxon_group,s.iucn_status||'',s.obs_count])]);
}
/* world map of where a species is recorded: shaded regions + full range outline */
function killRangeMap(){if(S.spRangeMap){try{S.spRangeMap.remove()}catch{}S.spRangeMap=null}for(const n of ['pkMap','pkLoc'])if(S[n]){try{S[n].remove()}catch{}S[n]=null}}
/* reserve page: extra sections, then a satellite hero map with the boundary */
function parkExtras(panel,p,spList){
  const secs=()=>[...panel.children].filter(el=>el.classList.contains('sh-sec'));
  const by=t=>secs().find(s=>{const h=s.querySelector('h3');return h&&h.textContent.trim().startsWith(t)});
  const mk=html=>{const d=document.createElement('div');d.className='sh-sec';d.innerHTML=html;return d};
  const card=(s,extra='')=>`<a class="sh-sp" href="#s/${s.taxon_id}" data-tid="${s.taxon_id}">${s.photo_url?`<img src="${esc(s.photo_url)}" alt="${esc(s.common_name)}" loading="lazy" onerror="this.remove()">`:`<div class="pk-noph">${esc(s.taxon_group)}</div>`}<div><b>${esc(s.common_name)}</b><small>${extra||`${esc(s.taxon_group)} · ${fmt(s.obs_count)} sightings`}</small></div></a>`;
  // one tile per kind of life, showing its most recorded species
  const gs=GROUPS.slice(1).map(g=>{const l=spList.filter(s=>s.taxon_group===g).sort((a,b)=>b.obs_count-a.obs_count);return l.length?{g,n:l.length,top:l.find(s=>s.photo_url)||l[0]}:null}).filter(Boolean);
  const kinds=gs.length>=3?mk(`<h3>Browse by kind</h3><p class="pk-sub">Pick a kind to filter the checklist below. Each tile shows the most recorded species of that kind here.</p><div class="pk-kinds">${gs.map(k=>`<button type="button" class="pk-kind" data-g="${esc(k.g)}">${k.top.photo_url?`<img src="${esc(k.top.photo_url)}" alt="" loading="lazy" onerror="this.remove()">`:''}<span><b>${esc(k.g)}</b><small>${esc(k.top.common_name)}</small></span></button>`).join('')}</div>`):null;
  const ORD={CR:0,EN:1,VU:2};
  const risk=spList.filter(s=>s.iucn_status in ORD).sort((a,b)=>ORD[a.iucn_status]-ORD[b.iucn_status]||b.obs_count-a.obs_count).slice(0,12);
  const riskSec=risk.length?mk(`<h3>At risk here</h3><p class="pk-sub">${p.threatened_count?`${fmt(p.threatened_count)} threatened species are recorded in this reserve. `:''}These are the ones observers photograph most, most at risk first.</p><div class="sh-sp-grid">${risk.map(s=>card(s,`<i class="pk-st st-${esc(s.iucn_status)}">${esc(IUCN_FULL[s.iucn_status]||s.iucn_status)}</i> ${fmt(s.obs_count)} sightings`)).join('')}</div>`):null;
  const places=Array.isArray(p.places)?p.places:[];
  const placeSec=places.length?mk(`<h3>Landmarks inside</h3><div class="pk-places">${places.map(x=>`<span><b>${esc(x.name)}</b>${esc(String(x.kind||'').replace(/_/g,' '))}${x.ele?` · ${fmt(x.ele)} m`:''}</span>`).join('')}</div>`):null;
  const nearSec=p.y!=null?mk(`<h3>Reserves nearby</h3><div class="rsv-grid" id="pk-near"><p class="pk-sub">Finding reserves within 150 km…</p></div>`):null;
  [secs().find(s=>s.querySelector('.pk-stars,.pk-des-row')),by('About'),kinds,riskSec,by('Species checklist'),by('Monthly climate'),by('5-day'),by("Today's"),by('Trails inside'),placeSec,by('Published field research'),nearSec].filter(Boolean).forEach(s=>panel.appendChild(s));
  $$('a[data-tid]',panel).forEach(a=>a.onclick=e=>{e.preventDefault();openSpecies(+a.dataset.tid)});
  $$('.pk-kind',panel).forEach(b=>b.onclick=()=>{
    const t=$$('#sh-sp-tabs button').find(x=>x.dataset.pg===b.dataset.g);if(t)t.click();
    const sec=$('#sh-sp-tabs');if(sec)sec.closest('.sh-sec').scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth',block:'start'});
  });
  if(nearSec)api('wildlife_near',{lat:p.y,lon:p.x,km:150}).then(d=>{
    const box=nearSec.querySelector('#pk-near');if(!box||!document.body.contains(box))return;
    const list=(d.parks||[]).filter(x=>x.id!==p.id).slice(0,8);
    if(!list.length){box.innerHTML='<p class="pk-sub">No other mapped reserve within 150 km.</p>';return}
    box.innerHTML=list.map(x=>`<a class="rsv" href="#p/${x.id}" data-pid="${x.id}"><span class="kbadge ${esc(x.kind)}">${esc(KIND_LABEL[x.kind]||x.kind)}</span><b>${esc(x.name)}</b><small>${esc([x.collection,x.country].filter((v,i,a)=>v&&a.indexOf(v)===i).join(', '))}</small><span class="rsv-meta"><span>${x.species_count?`${fmt(x.species_count)} species`:'Checklist pending'}</span><b>${x.dist_km!=null?`${fmt(Math.round(x.dist_km))} km away`:''}</b></span></a>`).join('');
    $$('a[data-pid]',box).forEach(a=>{
      a.onclick=e=>{e.preventDefault();openPark(+a.dataset.pid)};
      const on=()=>{try{S.pkMap&&S.pkMap.setFilter('oh',['==',['id'],+a.dataset.pid])}catch{}},off=()=>{try{S.pkMap&&S.pkMap.setFilter('oh',['==',['id'],-1])}catch{}};
      a.addEventListener('mouseenter',on);a.addEventListener('focus',on);a.addEventListener('mouseleave',off);a.addEventListener('blur',off);
    });
  }).catch(()=>{nearSec.remove()});
}
function drawParkMap(p){
  const el=$('#pk-map');if(!el)return;
  const base=location.origin+location.pathname.replace(/[^/]*$/,'')+'../';
  const [x1,y1,x2,y2]=p.bbox.map(Number),wide=el.clientWidth>900,calm=matchMedia('(prefers-reduced-motion:reduce)').matches;
  const pad=wide?{left:Math.round(el.clientWidth*.42),right:90,top:60,bottom:50}:{left:24,right:24,top:70,bottom:Math.round(el.clientHeight*.52)};
  const fit={padding:pad,maxZoom:13.5};
  const esri=n=>`https://server.arcgisonline.com/ArcGIS/rest/services/${n}/MapServer/tile/{z}/{y}/{x}`;
  const me=['==',['id'],+p.id],others=['!=',['id'],+p.id];
  try{
    const m=new maplibregl.Map({
      container:el,bounds:[[x1,Math.max(-84,y1)],[x2,Math.min(84,y2)]],fitBoundsOptions:fit,
      attributionControl:false,scrollZoom:false,maxZoom:15,minZoom:1.5,maxPitch:70,cooperativeGestures:!wide,
      style:{version:8,sources:{
        sat:{type:'raster',tiles:[esri('World_Imagery')],tileSize:256,maxzoom:17,attribution:'Imagery: Esri, Maxar, Earthstar Geographics'},
        topo:{type:'raster',tiles:[esri('World_Topo_Map')],tileSize:256,maxzoom:17,attribution:'Map: Esri'},
        dem:{type:'raster-dem',tiles:['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'],encoding:'terrarium',tileSize:256,maxzoom:12,attribution:'Terrain: Mapzen, AWS'},
        parks:{type:'vector',tiles:[`${base}tiles/public.parks/{z}/{x}/{y}.pbf?properties=id,name,kind,area_km2`],minzoom:2,maxzoom:12,attribution:'Boundaries: OpenStreetMap'},
        trails:{type:'vector',tiles:[`${base}tiles/public.trails_hi/{z}/{x}/{y}.pbf`],minzoom:9,maxzoom:14}},
      layers:[
        {id:'sat',type:'raster',source:'sat',paint:{'raster-saturation':-0.12,'raster-contrast':0.06}},
        {id:'topo',type:'raster',source:'topo',layout:{visibility:'none'}},
        {id:'of',type:'fill',source:'parks','source-layer':'public.parks',filter:others,paint:{'fill-color':'#FFFFFF','fill-opacity':0.05}},
        {id:'ol',type:'line',source:'parks','source-layer':'public.parks',filter:others,paint:{'line-color':'#FFFFFF','line-width':0.9,'line-opacity':0.4,'line-dasharray':[3,2]}},
        {id:'oh',type:'line',source:'parks','source-layer':'public.parks',filter:['==',['id'],-1],paint:{'line-color':'#FFFFFF','line-width':3.5}},
        {id:'mf',type:'fill',source:'parks','source-layer':'public.parks',filter:me,paint:{'fill-color':'#5FD08F','fill-opacity':0.13}},
        {id:'mg',type:'line',source:'parks','source-layer':'public.parks',filter:me,paint:{'line-color':'#5FD08F','line-width':12,'line-blur':10,'line-opacity':0.55}},
        {id:'ml',type:'line',source:'parks','source-layer':'public.parks',filter:me,paint:{'line-color':'#D8FFE6','line-width':2.4}},
        {id:'tc',type:'line',source:'trails','source-layer':'public.trails_hi',minzoom:9,layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':'#0A1710','line-width':3.4,'line-opacity':0.7}},
        {id:'tl',type:'line',source:'trails','source-layer':'public.trails_hi',minzoom:9,layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':'#F2E9CE','line-width':1.6}}]}
    });
    m.addControl(new maplibregl.NavigationControl({visualizePitch:true}),'bottom-right');
    const tilt=(p.area_km2||0)>8000?38:52,home={bearing:-14,pitch:tilt};
    m.on('load',()=>{
      try{m.setTerrain({source:'dem',exaggeration:1.35})}catch{}
      if(calm)m.jumpTo(home);else m.easeTo({...home,duration:2600});
    });
    const pop=new maplibregl.Popup({closeButton:false,closeOnClick:false,className:'gpop',offset:8});
    m.on('mousemove','of',e=>{const f=e.features&&e.features[0];if(!f)return;m.getCanvas().style.cursor='pointer';m.setFilter('oh',['==',['id'],f.id]);pop.setLngLat(e.lngLat).setHTML(`<b>${esc(f.properties.name||'Reserve')}</b><small>${esc(KIND_LABEL[f.properties.kind]||'Protected area')}${f.properties.area_km2?` · ${fmt(Math.round(f.properties.area_km2))} km²`:''}</small><em>Click to open</em>`).addTo(m)});
    m.on('mouseleave','of',()=>{m.getCanvas().style.cursor='';m.setFilter('oh',['==',['id'],-1]);pop.remove()});
    m.on('click','of',e=>{
      if(m.queryRenderedFeatures(e.point,{layers:['mf']}).length)return;
      const f=e.features&&e.features.slice().sort((a,b)=>(a.properties.area_km2||0)-(b.properties.area_km2||0))[0];if(f&&f.id!=null)openPark(+f.id);
    });
    const hero=el.closest('.sh-hero');
    $$('[data-pkv]',hero).forEach(b=>b.onclick=()=>{
      const v=b.dataset.pkv;
      m.setLayoutProperty('sat','visibility',v==='sat'?'visible':'none');m.setLayoutProperty('topo','visibility',v==='topo'?'visible':'none');
      $$('[data-pkv]',hero).forEach(x=>x.setAttribute('aria-pressed',x===b));
    });
    const rs=hero.querySelector('[data-pkreset]');
    if(rs)rs.onclick=()=>m.fitBounds([[x1,Math.max(-84,y1)],[x2,Math.min(84,y2)]],{...fit,...home,duration:calm?0:1200});
    S.pkMap=m;
    // small world locator, desktop only
    const le=$('#pk-loc');
    if(le&&wide&&p.x!=null){
      const lm=new maplibregl.Map({container:le,center:[+p.x,Math.max(-60,Math.min(70,+p.y))],zoom:0.6,interactive:false,attributionControl:false,
        style:{version:8,sources:{d:{type:'raster',tiles:[esri('Canvas/World_Dark_Gray_Base')],tileSize:256},pt:{type:'geojson',data:{type:'Feature',properties:{},geometry:{type:'Point',coordinates:[+p.x,+p.y]}}}},
          layers:[{id:'d',type:'raster',source:'d',paint:{'raster-brightness-min':0.12}},{id:'h',type:'circle',source:'pt',paint:{'circle-radius':11,'circle-color':'#5FD08F','circle-opacity':0.28}},{id:'p',type:'circle',source:'pt',paint:{'circle-radius':4,'circle-color':'#D8FFE6','circle-stroke-color':'#0A1710','circle-stroke-width':1.2}}]}});
      S.pkLoc=lm;
    }else if(le)le.remove();
  }catch(e){el.closest('.sh-hero').classList.remove('has-map','pk-hero');el.remove();const le=$('#pk-loc');if(le)le.remove()}
}

const rangeBox=s=>(s.lat_min!=null&&s.lon_min!=null)?[Math.max(-180,+s.lon_min),Math.max(-85,+s.lat_min),Math.min(180,+s.lon_max),Math.min(85,+s.lat_max)]:null;
const IUCN_FULL={EX:'Extinct',EW:'Extinct in the wild',CR:'Critically endangered',EN:'Endangered',VU:'Vulnerable',NT:'Near threatened',LC:'Least concern',DD:'Data deficient'};
function addRangeSec(panel,s,regs,parks=[]){
  {const pk=panel.querySelector('#sp-parks'),hist=panel.querySelector('#sp-hist');if(pk&&hist)hist.closest('.sh-sec').after(pk.closest('.sh-sec'))}
  const withBox=regs.filter(r=>Array.isArray(r.bbox)&&r.bbox.length===4);
  if(!withBox.length&&!rangeBox(s))return;
  const hero=panel.querySelector('.sh-hero');if(!hero)return;
  hero.classList.add('has-map');
  const map=document.createElement('div');map.id='sp-range-map';map.className='sp-range-map';
  map.setAttribute('role','img');map.setAttribute('aria-label',`World map of regions where ${s.common_name} is recorded`);
  hero.prepend(map);
  const key=document.createElement('p');key.className='range-key';
  key.innerHTML=`${withBox.length?`<span><i class="k-reg"></i>${withBox.length} region${withBox.length>1?'s':''} with verified sightings, stronger colour for more</span>`:''}${rangeBox(s)?`<span><i class="k-box"></i>Full recorded range</span>`:''}${parks.length?`<span><i class="k-pk"></i>Reserves where it is recorded (click a dot)</span>`:''}<span class="k-note">Regions are broad areas: a shaded box means recorded somewhere inside it.</span>${S.gmap?`<button type="button" class="pg-back" id="sp-btn-globe">Show on 3D globe</button>`:''}`;
  hero.after(key);
}
function drawRangeMap(s,regs,parks=[]){
  killRangeMap();
  const el=$('#sp-range-map');if(!el)return;
  if(typeof maplibregl==='undefined'){el.remove();return}
  const withBox=regs.filter(r=>Array.isArray(r.bbox)&&r.bbox.length===4),rb=rangeBox(s);
  const poly=b=>({type:'Polygon',coordinates:[[[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]],[b[0],b[1]]]]});
  const isBig=b=>(b[2]-b[0]>90||b[3]-b[1]>55);
  const mx=Math.max(1,...withBox.map(r=>+r.obs_count||0));
  const feats=withBox.map(r=>({type:'Feature',properties:{name:r.name,obs:+r.obs_count||0,w:Math.sqrt((+r.obs_count||0)/mx),big:isBig(r.bbox)?1:0},geometry:poly(r.bbox)})).sort((a,b)=>b.properties.big-a.properties.big);
  const tight=withBox.filter(r=>!isBig(r.bbox)).map(r=>r.bbox);
  const all=tight.length||rb?[...tight,...(rb?[rb]:[])]:withBox.map(r=>r.bbox);
  let x1=Math.min(...all.map(b=>b[0])),y1=Math.min(...all.map(b=>b[1])),x2=Math.max(...all.map(b=>b[2])),y2=Math.max(...all.map(b=>b[3]));
  if(x2-x1>300){x1=-170;x2=170}
  try{
    const m=new maplibregl.Map({
      container:el,bounds:[[x1,Math.max(-80,y1)],[x2,Math.min(84,y2)]],fitBoundsOptions:{padding:(w=>w>900?(x2-x1>150?{left:40,right:40,top:24,bottom:24}:{left:Math.round(w*.4),right:70,top:30,bottom:30}):{left:16,right:100,top:16,bottom:Math.round(el.clientHeight*.5)})(el.clientWidth),maxZoom:4.5},
      attributionControl:false,renderWorldCopies:el.clientWidth<=900,dragRotate:false,pitchWithRotate:false,scrollZoom:false,maxZoom:7,
      style:{version:8,sources:{
        dark:{type:'raster',tiles:['https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}'],tileSize:256,attribution:'Esri'},
        reg:{type:'geojson',data:{type:'FeatureCollection',features:feats}},
        box:{type:'geojson',data:{type:'FeatureCollection',features:rb?[{type:'Feature',properties:{},geometry:poly(rb)}]:[]}},
        pk:{type:'geojson',data:{type:'FeatureCollection',features:[]}}},
      layers:[
        {id:'d',type:'raster',source:'dark'},
        {id:'rf',type:'fill',source:'reg',filter:['==',['get','big'],0],paint:{'fill-color':'#5FD08F','fill-opacity':['+',0.16,['*',0.5,['get','w']]]}},
        {id:'rl',type:'line',source:'reg',paint:{'line-color':'#9BE7BC','line-width':['case',['==',['get','big'],1],0.8,1.2],'line-opacity':['case',['==',['get','big'],1],0.35,1]}},
        {id:'rh',type:'line',source:'reg',filter:['==',['get','name'],''],paint:{'line-color':'#FFFFFF','line-width':3}},
        {id:'bx',type:'line',source:'box',paint:{'line-color':'#F0B35B','line-width':1.6,'line-dasharray':[2,2]}},
        {id:'pk',type:'circle',source:'pk',paint:{'circle-radius':4.5,'circle-color':'#F0B35B','circle-stroke-color':'#151A16','circle-stroke-width':1.4}},
        {id:'pkh',type:'circle',source:'pk',filter:['==',['get','id'],-1],paint:{'circle-radius':9,'circle-color':'#F0B35B','circle-stroke-color':'#FFFFFF','circle-stroke-width':2.5}}]}
    });
    m.addControl(new maplibregl.NavigationControl({showCompass:false}),'bottom-right');
    m.addControl(new maplibregl.AttributionControl({compact:true}),'bottom-left');
    const pop=new maplibregl.Popup({closeButton:false,closeOnClick:false,className:'gpop',offset:8});
    const show=e=>{const f=e.features&&e.features[0];if(!f)return;m.getCanvas().style.cursor='pointer';pop.setLngLat(e.lngLat).setHTML(`<b>${esc(f.properties.name)}</b><br>${fmt(f.properties.obs)} verified sightings`).addTo(m)};
    m.on('mousemove','rf',show);
    const overPk=e=>m.queryRenderedFeatures(e.point,{layers:['pk']})[0];
    m.on('click','rf',e=>{
      if(overPk(e))return;
      const f=e.features&&e.features[0];if(!f)return;
      const chip=$$('#sp-reg-chips button').find(b=>b.dataset.name===f.properties.name);
      if(chip){chip.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth',block:'center'});chip.classList.add('hit');setTimeout(()=>chip.classList.remove('hit'),1800)}
    });
    const setDots=()=>{
      const fs=parks.map(p=>{const g=S.globeMap.get(p.id);return g&&g.x!=null?{type:'Feature',properties:{id:p.id,name:p.name,obs:+p.obs_count||0},geometry:{type:'Point',coordinates:[g.x,g.y]}}:null}).filter(Boolean);
      const src=m.getSource('pk');if(src)src.setData({type:'FeatureCollection',features:fs});
      return fs.length;
    };
    m.on('load',()=>{if(!setDots()&&parks.length)setTimeout(()=>{if(S.spRangeMap===m)setDots()},3000)});
    m.on('mousemove','pk',e=>{const f=e.features[0];m.getCanvas().style.cursor='pointer';pop.setLngLat(f.geometry.coordinates).setHTML(`<b>${esc(f.properties.name)}</b><br>${fmt(f.properties.obs)} sightings · click to open`).addTo(m)});
    m.on('mouseleave','pk',()=>{m.getCanvas().style.cursor='';pop.remove()});
    m.on('click','pk',e=>{const f=e.features[0];if(f)openPark(+f.properties.id)});
    const lit=(layer,key,val)=>{try{m.setFilter(layer,['==',['get',key],val])}catch{}};
    $$('#sp-parks [data-pid]').forEach(a=>{const on=()=>lit('pkh','id',+a.dataset.pid),off=()=>lit('pkh','id',-1);a.addEventListener('mouseenter',on);a.addEventListener('focus',on);a.addEventListener('mouseleave',off);a.addEventListener('blur',off)});
    $$('#sp-reg-chips button').forEach(b=>{const on=()=>lit('rh','name',b.dataset.name),off=()=>lit('rh','name','');b.addEventListener('mouseenter',on);b.addEventListener('focus',on);b.addEventListener('mouseleave',off);b.addEventListener('blur',off)});
    m.on('mouseleave','rf',()=>{m.getCanvas().style.cursor='';pop.remove()});
    S.spRangeMap=m;
  }catch(e){el.remove()}
}
function pageify(panel,o){
  const secs=[...panel.children].filter(el=>el.classList.contains('sh-sec'));
  const hero=panel.querySelector('.sh-hero');
  if(hero&&o.photo)hero.style.setProperty('--ph',`url("${String(o.photo).replace(/["\\\n]/g,'')}")`);
  const body=document.createElement('div');body.className='pg-body';
  const main=document.createElement('div');main.className='pg-main';
  const aside=document.createElement('aside');aside.className='pg-aside';aside.setAttribute('aria-label','Research details');
  const toc=secs.map((s,i)=>{const h=s.querySelector('h3');if(!h)return '';s.id=`pg-s${i}`;return `<a href="#" data-jump="pg-s${i}">${esc(h.textContent.split('(')[0].trim())}</a>`}).join('');
  aside.innerHTML=(toc?`<nav class="pg-card pg-toc" aria-label="On this page"><h4>On this page</h4>${toc}</nav>`:'')+o.aside;
  secs.forEach(s=>main.appendChild(s));
  body.append(main,aside);panel.appendChild(body);
  const bar=document.createElement('div');bar.className='pg-bar';
  bar.innerHTML=`<button type="button" class="pg-back" data-close>← Back</button>
    <span class="pg-crumbs">Wildlife <i>/</i> ${esc(o.kind)} <i>/</i> <b>${esc(o.title)}</b></span>
    ${o.actions||''}<button type="button" class="pg-back" data-copy="${esc(recordUrl())}">Copy link</button>`;
  panel.prepend(bar);
  panel.scrollTop=0;
  document.title=`${o.title} | Wildlife | Bro Knows A Spot`;
  panel.onclick=e=>{
    const j=e.target.closest('[data-jump]');
    if(j){e.preventDefault();const t=document.getElementById(j.dataset.jump);if(t)t.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth',block:'start'});return}
    const c=e.target.closest('[data-copy]');
    if(c&&navigator.clipboard){const was=c.textContent;navigator.clipboard.writeText(c.dataset.copy).then(()=>{c.textContent='Copied';setTimeout(()=>{c.textContent=was},1400)}).catch(()=>{})}
  };
}


/* ── wildlife near a spot (PostGIS radius lookup) ───────────────── */
async function loadNearby(lat,lon,label='Selected spot'){
  S.nearLat=lat;S.nearLon=lon;S.nearLabel=label;
  const out=$('#near-out');if(!out)return;
  out.innerHTML=`<p style="color:var(--dim);font-size:.9rem">Scanning reserves and species within ${S.nearKm} km of <b>${esc(label)}</b>…</p>`;
  try{S.map&&S.map.getSource('nearpt')?.setData({type:'FeatureCollection',features:[{type:'Feature',geometry:{type:'Point',coordinates:[lon,lat]}}]}) }catch{}
  try{
    const d=await api('wildlife_near',{lat,lon,km:S.nearKm});
    const pks=d.parks||[],sps=d.species||[],reg=d.region;
    out.innerHTML=`
      <div class="near-summary">
        <span><strong>${pks.length}</strong> reserves within ${d.km} km of <b>${esc(label)}</b> · <strong>${fmt(d.trails_nearby||0)}</strong> mapped trails nearby${reg?` · Region: <b>${esc(reg.name)}</b>`:''}</span>
        <button type="button" class="live-btn" id="near-inat-btn">Live iNaturalist sightings here</button>
      </div>
      ${pks.length?`<div class="near-parks">${pks.map(p=>`<button type="button" class="near-pk" data-pid="${p.id}">
        <span><b>${esc(p.name)}</b><small>${esc(KIND_LABEL[p.kind]||p.kind)}${p.species_count?` · ${fmt(p.species_count)} sp`:''}${p.best_months?` · Best ${esc(p.best_months)}`:''}</small></span>
        <span class="near-dist">${p.dist_km} km</span>
      </button>`).join('')}</div>`:`<p style="color:var(--dim);font-size:.86rem;margin-bottom:1rem">No mapped reserve polygons within ${d.km} km — try increasing the radius to 100 km.</p>`}
      ${sps.length?`<h3 style="font:800 .72rem/1 var(--body);letter-spacing:var(--track);text-transform:uppercase;color:var(--terra);margin:0 0 .65rem">Local species snapshot (${sps.length} across 6 groups)</h3>
      <div class="near-sp">${sps.map(s=>`<a class="sp-card" href="#s/${s.taxon_id}" data-tid="${s.taxon_id}">
        <div class="sp-ph">
          ${s.photo_url?`<img src="${esc(s.photo_url)}" alt="${esc(s.common_name)}" loading="lazy">`:`<div class="noimg">${esc(s.taxon_group)}<small>Photo on iNaturalist</small></div>`}
          <span class="grp">${esc(s.taxon_group)}</span>
          ${s.iucn_status&&IUCN_LABEL[s.iucn_status]?`<span class="iucn ${esc(s.iucn_status)}">${esc(s.iucn_status)}</span>`:''}
        </div>
        <div class="sp-body"><b>${esc(s.common_name)}</b><i>${esc(s.sci_name)}</i></div>
      </a>`).join('')}</div>`:''}
      <div id="near-live" class="obs-list near-live"></div>
    `;
    $$('.near-pk[data-pid]',out).forEach(b=>b.onclick=()=>openPark(+b.dataset.pid));
    $$('a[data-tid]',out).forEach(a=>a.onclick=e=>{e.preventDefault();openSpecies(+a.dataset.tid)});
    const ib=$('#near-inat-btn');
    if(ib)ib.onclick=async()=>{
      const box=$('#near-live');ib.disabled=true;ib.textContent='Querying iNaturalist…';
      try{
        const r=await fetch(`https://api.inaturalist.org/v1/observations?lat=${lat}&lng=${lon}&radius=${Math.min(d.km,50)}&quality_grade=research&iconic_taxa=Mammalia,Aves,Reptilia,Amphibia,Insecta&per_page=8&order_by=observed_on&order=desc`).then(x=>x.json());
        const obs=(r.results||[]).filter(o=>o.taxon);
        ib.textContent=`${obs.length} live sightings loaded`;
        box.innerHTML=obs.length?obs.map(o=>{
          const ph=(o.photos&&o.photos[0]&&o.photos[0].license_code&&o.photos[0].url)||'';
          return `<a class="obs-row" href="https://www.inaturalist.org/observations/${o.id}" target="_blank" rel="noopener">
            ${ph?`<img src="${esc(ph.replace('/square.','/small.'))}" alt="">`:`<div style="width:3.2rem;height:3.2rem;border-radius:.4rem;background:var(--canopy)"></div>`}
            <span><b>${esc(o.taxon.preferred_common_name||o.taxon.name)}</b><br><small style="color:var(--dim)">${esc(o.place_guess||'Nearby')} · ${esc(o.observed_on||'')}</small></span>
            <span style="font-size:.7rem;color:var(--terra);font-weight:700">View →</span>
          </a>`;
        }).join(''):'<span style="font-size:.8rem;color:var(--dim)">No recent Research-Grade sightings returned for this spot.</span>';
      }catch{ib.textContent='Retry live sightings';ib.disabled=false}
    };
  }catch(e){
    out.innerHTML=`<p style="color:var(--cr);font-size:.88rem">Could not load nearby biodiversity (${esc(e.message)}).</p>`;
  }
}

/* ── best wildlife treks bridge (joins trails & parks) ──────────── */
async function loadWildlifeTreks(theme='all'){
  S.trekTheme=theme;
  const grid=$('#trek-grid');if(!grid)return;
  grid.innerHTML='<p style="grid-column:1/-1;color:var(--dim)">Loading trails inside reserves…</p>';
  try{
    const items=await api('wildlife_treks',{theme,lim:9});
    if(!Array.isArray(items)||!items.length){
      grid.innerHTML='<p style="grid-column:1/-1;color:var(--dim)">No matching named trails inside reserves for this theme yet.</p>';
      return;
    }
    grid.innerHTML=items.map(t=>`<article class="trk-card">
      <div class="trk-body">
        <div class="trk-top">
          <b>${esc(t.name)}</b>
          ${t.difficulty?`<span class="dpill ${esc(t.difficulty)}">${esc(t.difficulty)}</span>`:''}
        </div>
        <div class="trk-loc">${esc([t.park_name,t.region,t.country].filter((v,i,a)=>v&&a.indexOf(v)===i).join(' · '))}</div>
        <div class="trk-stats">
          <span><strong>${t.km}</strong> km</span>
          ${t.gain?`<span><strong>${fmt(t.gain)}</strong> m climb</span>`:''}
          ${t.species_count?`<span><strong>${fmt(t.species_count)}</strong> sp in park</span>`:''}
          ${t.water_count?`<span class="tag-wat">${t.water_count} water</span>`:''}
          ${t.permit_likely?`<span class="tag-perm">Permit</span>`:''}
        </div>
        ${t.flagship&&t.flagship.length?`<div class="pk-flags" style="margin-bottom:.5rem">${t.flagship.slice(0,3).map(f=>`<span>${esc(f)}</span>`).join('')}</div>`:''}
        <div class="trk-acts">
          <a href="../#t/${t.id}">Trail profile &amp; GPX →</a>
          <button type="button" data-pid="${t.park_id}">Open reserve</button>
        </div>
      </div>
    </article>`).join('');
    $$('button[data-pid]',grid).forEach(b=>b.onclick=()=>openPark(+b.dataset.pid));
  }catch(e){
    grid.innerHTML=`<p style="grid-column:1/-1;color:var(--cr)">Could not load wildlife treks (${esc(e.message)}).</p>`;
  }
}

/* ── world taxonomy archive (unobserved species) ────────────────── */
async function loadTaxonomyArchive(reset=true){
  if(reset){S.txOff=0;S.txItems=[]}
  if(S.stats){
    const ug=S.stats.unobserved_by_group||{};
    const ca=$('#tx-cnt-all');if(ca)ca.textContent=fmt(S.stats.unobserved_species||0);
    GROUPS.slice(1).forEach(g=>{const el=document.getElementById('tx-'+grpCntId(g));if(el)el.textContent=fmt(ug[g]||0)});
  }
  const grid=$('#tx-grid'),cntEl=$('#tx-count');
  if(!grid)return;
  if(reset)grid.innerHTML='<p style="grid-column:1/-1;color:var(--dim)">Loading taxonomy archive…</p>';
  try{
    const res=await api('wildlife_unobserved_species',{
      grp:S.txGrp==='all'?'':S.txGrp,
      iucn_f:S.txIucn,
      q:S.txQ,
      lim:S.txLim,
      off:S.txOff
    });
    S.txTotal=res.total||0;
    S.txItems=reset?(res.items||[]):[...S.txItems,...(res.items||[])];
    if(cntEl)cntEl.textContent=`${fmt(S.txTotal)} taxonomy-only species`;
    if(!S.txItems.length){
      grid.innerHTML='<p style="grid-column:1/-1;color:var(--dim)">No unobserved species match this filter.</p>';
      return;
    }
    const cards=S.txItems.map(s=>{
      const crumb=[s.kingdom,s.phylum,s.taxon_class,s.taxon_order,s.family].filter(Boolean).join(' › ');
      const iucn=(s.iucn_status&&IUCN_LABEL[s.iucn_status])?`<span class="iucn ${esc(s.iucn_status)}">${esc(s.iucn_status)}</span>`:(s.iucn_status?`<span class="iucn" style="background:var(--sand);color:var(--dim)">${esc(s.iucn_status)}</span>`:'');
      const pills=[
        s.pop_estimate?`<span class="pop">~${esc(fmtPop(s.pop_estimate))} wild</span>`:'',
        s.mass_g?`<span>${esc(fmtMass(s.mass_g))}</span>`:'',
        s.length_cm?`<span>${esc(fmtLen(s.length_cm))}</span>`:'',
        s.habitat?`<span>${esc(s.habitat.split('·')[0].trim())}</span>`:'',
      ].filter(Boolean).join('');
      return `<article class="tx-card">
        <div class="tx-top"><span class="grp-pill">${esc(s.taxon_group)}</span>${iucn}</div>
        <a class="tx-link" href="#s/${s.taxon_id}" data-tid="${s.taxon_id}">
          <b>${esc(s.common_name)}</b>
          <i>${esc(s.sci_name)}</i>
        </a>
        ${crumb?`<div class="tx-crumb" title="${esc(crumb)}">${esc(crumb)}</div>`:''}
        ${pills?`<div class="sp-specs-pills">${pills}</div>`:''}
        <div class="tx-foot">
          <a href="#s/${s.taxon_id}" data-tid="${s.taxon_id}">Species page →</a>
          <span><a href="${esc(s.inat_url)}" target="_blank" rel="noopener">iNat ↗</a> · <a href="https://en.wikipedia.org/wiki/${encodeURIComponent((s.sci_name||s.common_name).replace(/\s+/g,'_'))}" target="_blank" rel="noopener">Wiki ↗</a></span>
        </div>
      </article>`;
    }).join('');
    const rem=S.txTotal-S.txItems.length;
    grid.innerHTML=cards+(rem>0?`<button class="more-btn" id="tx-more" style="grid-column:1/-1;padding:.8rem">Load more archive taxa (${fmt(rem)} remaining)</button>`:'');
    $$('a[data-tid]',grid).forEach(a=>a.onclick=e=>{e.preventDefault();openSpecies(+a.dataset.tid)});
    const mb=$('#tx-more');if(mb)mb.onclick=()=>{S.txOff+=S.txLim;loadTaxonomyArchive(false)};
  }catch(e){
    grid.innerHTML=`<p style="grid-column:1/-1;color:var(--cr)">Could not load taxonomy archive (${esc(e.message)}).</p>`;
  }
}

/* ── global biodiversity spotlight ──────────────────────────────── */
function renderSpotlight(sp){
  if(!sp){const x=$('#spotlight');if(x)x.hidden=true;return}
  const cb=$('#cont-bars');
  if(cb&&Array.isArray(sp.continents)&&sp.continents.length){
    const mx=Math.max(1,...sp.continents.map(c=>c.parks));
    cb.innerHTML=sp.continents.map(c=>`<button type="button" class="cont-card" data-cont="${esc(c.name)}">
      <b>${esc(c.name)}</b>
      <small>${fmt(c.parks)} reserves · ${fmt(c.parks_with_species)} with species</small>
      <div class="cont-track"><i style="width:${Math.max(6,Math.round(c.parks/mx*100))}%"></i></div>
    </button>`).join('');
    $$('.cont-card[data-cont]',cb).forEach(b=>b.onclick=()=>{
      S.c=b.dataset.cont;
      $$('.ctabs button').forEach(x=>x.setAttribute('aria-pressed',x.dataset.c===S.c));
      loadParks(true);
      $('#explore').scrollIntoView({behavior:'smooth'});
    });
  }
  const spPk=$('#spot-parks');
  if(spPk&&Array.isArray(sp.top_parks)&&sp.top_parks.length){
    spPk.innerHTML=sp.top_parks.slice(0,8).map(p=>`<a class="scard" href="#p/${p.id}" data-pid="${p.id}">
      <div class="sc-ph">
        ${p.photo?`<img src="${esc(p.photo)}" alt="${esc(p.name)}" loading="lazy">`:`<div class="sc-no">${esc(p.country)}</div>`}
        <span class="kbadge ${esc(p.kind)}">${esc(KIND_LABEL[p.kind]||p.kind)}</span>
      </div>
      <div class="sc-body">
        <b>${esc(p.name)}</b>
        <span class="sc-loc">${esc(p.country)}</span>
        <div class="sc-meta">
          <span><strong>${fmt(p.species_count)}</strong> sp</span>
          <span><strong>${fmt(p.threatened_count)}</strong> thr</span>
        </div>
      </div>
    </a>`).join('');
    $$('a[data-pid]',spPk).forEach(a=>a.onclick=e=>{e.preventDefault();openPark(+a.dataset.pid)});
  }
  const spCr=$('#spot-cr');
  if(spCr&&Array.isArray(sp.cr_species)&&sp.cr_species.length){
    spCr.innerHTML=sp.cr_species.map(s=>`<a class="sp-card" href="#s/${s.taxon_id}" data-tid="${s.taxon_id}">
      <div class="sp-ph">
        ${s.photo_url?`<img src="${esc(s.photo_url)}" alt="${esc(s.common_name)}" loading="lazy">`:`<div class="noimg">${esc(s.taxon_group)}</div>`}
        <span class="grp">${esc(s.taxon_group)}</span>
        <span class="iucn CR">CR</span>
      </div>
      <div class="sp-body">
        <b>${esc(s.common_name)}</b>
        <i>${esc(s.sci_name)}</i>
        ${(s.peak_months||s.climate_zone)?`<div class="sp-specs-pills">${s.peak_months?`<span class="pk">${esc(s.peak_months)}</span>`:''}${s.climate_zone?`<span class="cz">${esc(s.climate_zone)}</span>`:''}</div>`:''}
        <div class="sp-meta"><span><strong>${fmt(s.total_obs)}</strong> obs</span><span>View →</span></div>
      </div>
    </a>`).join('');
    $$('a[data-tid]',spCr).forEach(a=>a.onclick=e=>{e.preventDefault();openSpecies(+a.dataset.tid)});
  }
  const spPop=$('#spot-pop');
  if(spPop&&Array.isArray(sp.rarest_by_pop)&&sp.rarest_by_pop.length){
    spPop.innerHTML=sp.rarest_by_pop.map(s=>`<a class="sp-card" href="#s/${s.taxon_id}" data-tid="${s.taxon_id}">
      <div class="sp-ph">
        ${s.photo_url?`<img src="${esc(s.photo_url)}" alt="${esc(s.common_name)}" loading="lazy">`:`<div class="noimg">${esc(s.taxon_group)}</div>`}
        <span class="grp">${esc(s.taxon_group)}</span>
        ${s.iucn_status&&IUCN_LABEL[s.iucn_status]?`<span class="iucn ${esc(s.iucn_status)}">${esc(s.iucn_status)}</span>`:''}
      </div>
      <div class="sp-body">
        <b>${esc(s.common_name)}</b>
        <i>${esc(s.sci_name)}</i>
        <div class="sp-specs-pills"><span class="pop">~${esc(fmtPop(s.pop_estimate))} wild</span>${s.habitat?`<span>${esc(s.habitat.split('·')[0].trim())}</span>`:''}</div>
        <div class="sp-meta"><span>${esc(s.pop_source?s.pop_source.split('(')[0].trim():'')}</span><span>View →</span></div>
      </div>
    </a>`).join('');
    $$('a[data-tid]',spPop).forEach(a=>a.onclick=e=>{e.preventDefault();openSpecies(+a.dataset.tid)});
  }
}

/* ── 12-month global biome calendar ─────────────────────────────── */
function renderCalendar(){
  const BIOMES=[
    ['East Africa Savanna','Serengeti, Masai Mara, Ngorongoro','gg...ppppgpp'],
    ['Southern Africa Dry Season','Kruger, Etosha, Okavango, Chobe','..ggpppppp..'],
    ['Central India Tiger Belt','Kanha, Bandhavgarh, Tadoba, Pench','pppppg....gp'],
    ['Western Ghats & Sri Lanka','Bandipur, Periyar, Yala, Sinharaja','pppppgg...gp'],
    ['High Himalaya & Karakoram','Hemis, Annapurna, Sagarmatha, K2','pp..gg..pppp'],
    ['Southeast Asia Rainforests','Khao Yai, Borneo, Cat Tien, Palawan','ppppg...ggpp'],
    ['Amazon Basin & Pantanal','Manu, Yasuní, Pantanal, Madidi','..g.ppppppg.'],
    ['Andes & Patagonia','Torres del Paine, Atacama, Los Glaciares','ppp..g...ppp'],
    ['Galápagos Archipelago','Santa Cruz, Isabela, Fernandina','ppppppgggppp'],
    ['North American Rockies','Yellowstone, Banff, Jasper, Glacier','..ggpppppp..'],
    ['Arctic, Alaska & Iceland','Denali, Svalbard, Greenland, Westfjords','....ggppp...'],
    ['European Alps & Carpathians','Hohe Tauern, Swiss Alps, Triglav','...gpppppg..'],
    ['Great Barrier Reef & Australia','GBR, Kakadu, Daintree, Ningaloo','..gpppppppg.'],
    ['New Zealand Alpine & Fjords','Fiordland, Tongariro, Stewart Island','ppp......ppp'],
  ];
  const el=$('#cal');
  el.innerHTML=`<div class="cal-row hd"><span>Global biome</span>${MONTHS.map(m=>`<span>${m}</span>`).join('')}</div>`+
    BIOMES.map(([n,sub,pat])=>`<div class="cal-row"><div class="cal-nm"><b>${n}</b><small>${sub}</small></div>${[...pat].map(c=>`<div class="cal-c ${c==='p'?'peak':c==='g'?'good':'rain'}"><i></i></div>`).join('')}</div>`).join('');
}

/* ── wire events & boot ─────────────────────────────────────────── */
let qT=0,sqT=0;
$('#q').oninput=e=>{const v=e.target.value;const hq=$('#hq');if(hq&&hq.value!==v)hq.value=v;clearTimeout(qT);qT=setTimeout(()=>{S.q=v.trim();loadParks(true)},260)};
const hqEl=$('#hq');
if(hqEl){
  // suggestions under the hero search: reserves from the loaded index, species from the catalogue
  const sug=$('#hsug');let sgT=0,sgN=0,sgI=-1;
  const sgOpts=()=>$$('#hsug [role=option]');
  const sgRow=hqEl.closest('.hrow'),sgHero=$('#lhero');
  const sgFit=()=>{if(sgRow)sgRow.classList.add('sg-open');if(sgHero){const room=sgHero.getBoundingClientRect().bottom-hqEl.getBoundingClientRect().bottom-14;sug.style.maxHeight=Math.max(176,Math.min(room,innerHeight*.6,440))+'px'}};
  const sgClose=()=>{if(sgRow)sgRow.classList.remove('sg-open');sug.hidden=true;sgI=-1;hqEl.setAttribute('aria-expanded','false');hqEl.removeAttribute('aria-activedescendant')};
  const sgMark=i=>{const o=sgOpts();if(!o.length)return;sgI=(i+o.length)%o.length;o.forEach((x,k)=>x.setAttribute('aria-selected',k===sgI));hqEl.setAttribute('aria-activedescendant',o[sgI].id);o[sgI].scrollIntoView({block:'nearest'})};
  const sgPick=o=>{if(!o)return;const t=o.dataset.t,id=+o.dataset.id;sgClose();hqEl.blur();if(t==='park')openPark(id);else if(t==='sp')openSpecies(id);else hqEl.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}))};
  const sgParks=v=>{const t=v.toLowerCase(),out=[];for(const p of S.globeIdx||[]){const n=(p.n||'').toLowerCase(),i=n.indexOf(t);if(i<0)continue;
      const pos=i===0?0:n[i-1]===' '?1:2;out.push([pos===2?100:(p.k==='national_park'||p.k==='tiger_reserve'?0:10)+pos,-(p.a||0),p])}
    return out.sort((a,b)=>a[0]-b[0]||a[1]-b[1]).slice(0,4).map(x=>x[2])};
  const sgDraw=(v,parks,sp,busy)=>{let k=0;const row=(t,id,inner)=>`<div class="sg-o" role="option" id="sg-${k++}" aria-selected="false" data-t="${t}" data-id="${id}">${inner}</div>`;
    let html='';
    if(parks.length)html+=`<p class="sg-h">Reserves</p>`+parks.map(p=>row('park',p.id,`<span class="sg-ic pk" aria-hidden="true"></span><span class="sg-t"><b>${esc(p.n)}</b><small>${esc([KIND_LABEL[p.k]||'Reserve',p.c].filter(Boolean).join(', '))}</small></span>`)).join('');
    if(sp.length)html+=`<p class="sg-h">Species</p>`+sp.map(s=>row('sp',s.id,`${s.photo?`<img class="sg-ic" src="${esc(s.photo)}" alt="" loading="lazy" onerror="this.style.visibility='hidden'">`:`<span class="sg-ic" aria-hidden="true"></span>`}<span class="sg-t"><b>${esc(s.name)}</b><small><i>${esc(s.sci)}</i>, ${esc(s.group==='Animals'?'Mammals':s.group)}</small></span>${['CR','EN','VU'].includes(s.iucn)?`<span class="sg-st">${esc(s.iucn)}</span>`:''}`)).join('');
    if(!parks.length&&!sp.length)html+=`<p class="sg-h">${busy?'Searching':'No reserve or species by that name'}</p>`;
    html+=row('all',0,`<span class="sg-ic all" aria-hidden="true"></span><span class="sg-t"><b>Search everything for “${esc(v)}”</b></span>`);
    sug.innerHTML=html;sug.hidden=false;sgFit();sgI=-1;hqEl.setAttribute('aria-expanded','true')};
  const sgRun=()=>{const v=hqEl.value.trim();if(v.length<2){sgClose();return}const n=++sgN,parks=sgParks(v);sgDraw(v,parks,[],true);
    api('wildlife_suggest',{q:v,lim:5}).then(sp=>{if(n===sgN&&document.activeElement===hqEl)sgDraw(v,parks,Array.isArray(sp)?sp:[],false)}).catch(()=>{if(n===sgN)sgDraw(v,parks,[],false)})};
  sug.addEventListener('pointerdown',e=>e.preventDefault());
  sug.addEventListener('click',e=>sgPick(e.target.closest('[role=option]')));
  hqEl.addEventListener('focus',()=>{if(innerWidth<720)hqEl.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'});if(hqEl.value.trim().length>=2)sgRun()});
  hqEl.addEventListener('blur',()=>setTimeout(sgClose,120));
  hqEl.oninput=e=>{const v=e.target.value;$('#q').value=v;clearTimeout(qT);qT=setTimeout(()=>{S.q=v.trim();loadParks(true)},260);clearTimeout(sgT);sgT=setTimeout(sgRun,140)};
  hqEl.onkeydown=e=>{
    if(!sug.hidden){
      if(e.key==='ArrowDown'){e.preventDefault();sgMark(sgI+1);return}
      if(e.key==='ArrowUp'){e.preventDefault();sgMark(sgI<0?-1:sgI-1);return}
      if(e.key==='Escape'){e.preventDefault();sgClose();return}
      if(e.key==='Enter'&&e.isTrusted&&sgI>=0){e.preventDefault();sgPick(sgOpts()[sgI]);return}
    }
    if(e.key==='Enter'){
      e.preventDefault();sgClose();
      const v=hqEl.value.trim();
      $('#q').value=v;S.q=v;S.c='all';S.k='all';S.sp='';
      $$('.ctabs button').forEach(x=>x.setAttribute('aria-pressed',x.dataset.c==='all'));
      loadParks(true);
      const spHints=/\b(bat|bird|insect|beetle|butterfly|moth|frog|snake|lizard|turtle|mammal|deer|monkey|elephant|tiger|leopard|bear|wolf|fox|cat|owl|eagle)\b/i;
      if(spHints.test(v)){
        $('#sp-q').value=v;S.regQ=v;loadRegionSpecies(true);
        $('#species-guide').scrollIntoView({behavior:'smooth'});
      }else{
        $('#explore').scrollIntoView({behavior:'smooth'});
      }
    }
  };
}
$('#sp-q').oninput=e=>{clearTimeout(sqT);sqT=setTimeout(()=>{S.regQ=e.target.value.trim();loadRegionSpecies()},220)};
$('#sp-thr').onchange=e=>{S.regThr=e.target.checked;loadRegionSpecies()};
const peakEl=$('#sp-peak');if(peakEl)peakEl.onchange=e=>{S.regPeak=e.target.checked;loadRegionSpecies()};
const czEl=$('#sp-cz');if(czEl)czEl.onchange=e=>{S.regCz=e.target.value;loadRegionSpecies()};
const iucnEl=$('#sp-iucn');if(iucnEl)iucnEl.onchange=e=>{S.regIucn=e.target.value;loadRegionSpecies()};
const spSortEl=$('#sp-sort');if(spSortEl)spSortEl.onchange=e=>{S.regSort=e.target.value;loadRegionSpecies()};
const endEl=$('#sp-end');if(endEl)endEl.onchange=e=>{S.regEnd=e.target.checked;loadRegionSpecies()};
const nocEl=$('#sp-noc');if(nocEl)nocEl.onchange=e=>{S.regNoc=e.target.checked;loadRegionSpecies()};
const citesEl=$('#sp-cites');if(citesEl)citesEl.onchange=e=>{S.regCites=e.target.checked;loadRegionSpecies()};
const venEl=$('#sp-ven');if(venEl)venEl.onchange=e=>{S.regVen=e.target.checked;loadRegionSpecies()};
const audEl=$('#sp-aud');if(audEl)audEl.onchange=e=>{S.regAudio=e.target.checked;loadRegionSpecies()};
const invEl=$('#sp-inv');if(invEl)invEl.onchange=e=>{S.regInv=e.target.checked;loadRegionSpecies()};
$$('#gtabs button').forEach(b=>b.onclick=()=>{
  S.regGrp=b.dataset.g;$$('#gtabs button').forEach(x=>x.setAttribute('aria-pressed',x===b));
  loadRegionSpecies();
});
$$('.ctabs button').forEach(b=>b.onclick=()=>{
  S.c=b.dataset.c;$$('.ctabs button').forEach(x=>x.setAttribute('aria-pressed',x===b));
  loadParks(true);
});
$$('#kseg button').forEach(b=>b.onclick=()=>{
  S.k=b.dataset.k;$$('#kseg button').forEach(x=>x.setAttribute('aria-pressed',x===b));
  loadParks(true);
});
$('#sort').onchange=e=>{S.sort=e.target.value;loadParks(true)};
function jumpReserve(q){
  $('#q').value=q;if(hqEl)hqEl.value=q;S.q=q;S.c='all';S.k='all';S.sp='';
  $$('.ctabs button').forEach(x=>x.setAttribute('aria-pressed',x.dataset.c==='all'));
  // the search also matches species names, so take the reserve whose own name carries the word
  const plain=s=>String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
  loadParks(true);
  const land=p=>{
    if(p){
      if(S.gmap){
        S.gspin=false;
        const sb=$('#gspin');if(sb){sb.setAttribute('aria-pressed','false');sb.textContent='Paused'}
        S.gmap.flyTo({center:[p.x,p.y],zoom:7.2,pitch:54,bearing:0,padding:heroPad(),duration:1800,essential:true});
      }
      setHeroLabel(p.name,[p.collection,p.country].filter((v,i,a)=>v&&a.indexOf(v)===i).join(', '),'Tap to open reserve page',p.id);
      openPark(p.id);
    }else{
      if(!$('#sheet').hidden&&!/^#[ps]\//.test(location.hash))hideSheet();
      $('#explore').scrollIntoView({behavior:'smooth'});
    }
  };
  // the index the globe already holds answers at once; the search is the slow fallback
  const w=plain(q),byArea=(a,b)=>(b.a||0)-(a.a||0);
  const hits=(S.globeIdx||[]).filter(g=>plain(g.n).includes(w)).sort(byArea);
  const g=hits.find(h=>h.k==='national_park')||hits[0];
  if(g){land({id:g.id,name:g.n,kind:g.k,country:g.c,x:g.x,y:g.y});return}
  api('wildlife_parks',{q,lim:40}).then(res=>{
    const its=(res&&res.items)||[],named=its.filter(x=>plain(x.name).includes(w));
    land(named.find(x=>x.kind==='national_park')||named[0]||its[0]);
  }).catch(()=>{if(!$('#sheet').hidden&&!/^#[ps]\//.test(location.hash))hideSheet()});
}
$$('#hchips button[data-jump]').forEach(b=>b.onclick=()=>jumpReserve(b.dataset.jump));
$('#sheet').addEventListener('click',e=>{if(e.target.closest('[data-close]'))closeSheet()});
addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('#sheet').hidden)closeSheet()});

const gmEl=$('#g-month'),gmLbl=$('#g-month-lbl'),grEl=$('#g-range');
if(gmEl){
  gmEl.oninput=()=>{
    const v=+gmEl.value;S.gMonth=v;
    if(gmLbl)gmLbl.textContent=v<0?'All':MONTHS[v];
    if(S.gmap){S.gspin=false;const sb=$('#gspin');if(sb){sb.setAttribute('aria-pressed','false');sb.textContent='Paused'}}
    updateGlobeOverlay(false);
  };
}
if(grEl){
  grEl.onchange=()=>{
    S.gRange=grEl.value;
    if(S.gmap){S.gspin=false;const sb=$('#gspin');if(sb){sb.setAttribute('aria-pressed','false');sb.textContent='Paused'}}
    updateGlobeOverlay(!!S.gRange);
  };
}

const llBtn=$('#ll-btn');if(llBtn)llBtn.onclick=()=>openLifeList('spotted');
updateLLBadge();
initHeroGlobe();
renderCalendar();
initMap();
$$('#trek-tabs button').forEach(b=>b.onclick=()=>{
  $$('#trek-tabs button').forEach(x=>x.setAttribute('aria-pressed',x===b));
  loadWildlifeTreks(b.dataset.th);
});
loadWildlifeTreks('all');

// Wire #near-me controls
const nearQ=$('#near-q'),nearSug=$('#near-sug');
let nqT=0;
if(nearQ&&nearSug){
  nearQ.oninput=()=>{
    const v=nearQ.value.trim();clearTimeout(nqT);
    if(v.length<2){nearSug.hidden=true;return}
    nqT=setTimeout(async()=>{
      try{
        const rows=await api('wildlife_place_search',{q:v,lim:8});
        if(!rows.length){nearSug.hidden=true;return}
        nearSug.innerHTML=rows.map(r=>`<button type="button" data-lat="${r.lat}" data-lon="${r.lon}" data-nm="${esc(r.name)}"><span><b>${esc(r.name)}</b></span><small>${esc([KIND_LABEL[r.kind]||r.kind,r.country].filter(Boolean).join(' · '))}</small></button>`).join('');
        nearSug.hidden=false;
        $$('button',nearSug).forEach(b=>b.onclick=()=>{
          nearSug.hidden=true;nearQ.value=b.dataset.nm;
          loadNearby(+b.dataset.lat,+b.dataset.lon,b.dataset.nm);
        });
      }catch{nearSug.hidden=true}
    },220);
  };
  document.addEventListener('click',e=>{if(!e.target.closest('.near-search'))nearSug.hidden=true});
}
$$('#near-hubs button').forEach(b=>b.onclick=()=>{
  $$('#near-hubs button').forEach(x=>x.setAttribute('aria-pressed',x===b));
  if(nearQ)nearQ.value=b.dataset.lbl;
  loadNearby(+b.dataset.lat,+b.dataset.lon,b.dataset.lbl);
});
$$('#near-km button').forEach(b=>b.onclick=()=>{
  S.nearKm=+b.dataset.km;
  $$('#near-km button').forEach(x=>x.setAttribute('aria-pressed',x===b));
  const txQ=$('#tx-q');let txQT=0;
if(txQ)txQ.oninput=e=>{clearTimeout(txQT);txQT=setTimeout(()=>{S.txQ=e.target.value.trim();loadTaxonomyArchive(true)},240)};
const txIucn=$('#tx-iucn');
if(txIucn)txIucn.onchange=e=>{S.txIucn=e.target.value;loadTaxonomyArchive(true)};
$$('#tx-gtabs button').forEach(b=>b.onclick=()=>{
  S.txGrp=b.dataset.tg;
  $$('#tx-gtabs button').forEach(x=>x.setAttribute('aria-pressed',x===b));
  loadTaxonomyArchive(true);
});
loadNearby(S.nearLat,S.nearLon,S.nearLabel);
});
const nearGps=$('#near-gps');
if(nearGps)nearGps.onclick=()=>{
  if(!navigator.geolocation){alert('Geolocation is not supported in this browser.');return}
  nearGps.textContent='Locating…';
  navigator.geolocation.getCurrentPosition(pos=>{
    nearGps.textContent='Use my location';
    loadNearby(+pos.coords.latitude.toFixed(4),+pos.coords.longitude.toFixed(4),'Your location');
  },()=>{nearGps.textContent='Use my location';alert('Could not get location permission.')},{timeout:8000});
};
const nearPin=$('#near-pin');
if(nearPin)nearPin.onclick=()=>{
  S.nearPinMode=!S.nearPinMode;
  nearPin.setAttribute('aria-pressed',S.nearPinMode?'true':'false');
  nearPin.textContent=S.nearPinMode?'Click map to drop pin…':'Drop pin on map';
  if(S.map)S.map.getCanvas().style.cursor=S.nearPinMode?'crosshair':'';
  if(S.nearPinMode)$('#explore').scrollIntoView({behavior:'smooth'});
};
const txQ=$('#tx-q');let txQT=0;
if(txQ)txQ.oninput=e=>{clearTimeout(txQT);txQT=setTimeout(()=>{S.txQ=e.target.value.trim();loadTaxonomyArchive(true)},240)};
const txIucn=$('#tx-iucn');
if(txIucn)txIucn.onchange=e=>{S.txIucn=e.target.value;loadTaxonomyArchive(true)};
$$('#tx-gtabs button').forEach(b=>b.onclick=()=>{
  S.txGrp=b.dataset.tg;
  $$('#tx-gtabs button').forEach(x=>x.setAttribute('aria-pressed',x===b));
  loadTaxonomyArchive(true);
});
loadNearby(S.nearLat,S.nearLon,S.nearLabel);
const whenGlobe=fn=>{if(!S.gmap)return;if(S.gmap.isStyleLoaded())fn();else S.gmap.on('load',fn)};
Promise.all([api('wildlife_stats'),api('wildlife_regions')]).then(([st,regs])=>{
  S.stats=st;S.regions=regs||[];
  renderStats(st);
  renderRegionStrip();
  loadTaxonomyArchive(true);
  whenGlobe(updateGlobeRegions);
  if(S.regions.length)loadRegionSpecies();
}).catch(e=>console.error(e));
api('wildlife_spotlight').catch(()=>null).then(renderSpotlight);
// the reserve index is large: it only feeds the globe overlays, so nothing else waits for it
api('wildlife_globe_index').then(gidx=>{
  S.globeIdx=Array.isArray(gidx)?gidx:[];
  S.globeMap=new Map(S.globeIdx.map(p=>[p.id,p]));
  whenGlobe(()=>{if(S.gMonth>=0||S.gRange)updateGlobeOverlay(false)});
}).catch(e=>console.error(e));
loadParks(true);
async function loadDesignations(reset=true){
  const grid=$('#des-grid');if(!grid)return;
  if(reset){S.desOff=0;S.desItems=[];grid.innerHTML='<p style="grid-column:1/-1;color:var(--dim)">Loading designations…</p>'}
  try{
    const res=await api('wildlife_designations',{src:S.desSrc,q:S.desQ,lim:S.desLim,off:S.desOff});
    const bs=res.by_source||{};
    const setT=(id,v)=>{const el=document.getElementById(id);if(el&&v!=null)el.textContent=fmt(v)};
    setT('ds-cnt-all',(bs.ramsar||0)+(bs.unesco_wh||0)+(bs.unesco_mab||0));
    setT('ds-cnt-wh',bs.unesco_wh);setT('ds-cnt-mab',bs.unesco_mab);setT('ds-cnt-ramsar',bs.ramsar);
    S.desTotal=res.total||0;
    S.desItems=reset?(res.items||[]):[...S.desItems,...(res.items||[])];
    if(!S.desItems.length){grid.innerHTML='<p style="grid-column:1/-1;color:var(--dim)">No matching designations found.</p>';return}
    const lbl={unesco_wh:'UNESCO World Heritage',unesco_mab:'UNESCO Biosphere',ramsar:'Ramsar Wetland'};
    grid.innerHTML=S.desItems.map(d=>{
      const href=d.park_id?`#p/${d.park_id}`:(d.url||'#designations');
      const attrs=d.park_id?`data-pid="${d.park_id}"`:(d.url?'target="_blank" rel="noopener"':'');
      return `<a class="des-card" href="${esc(href)}" ${attrs}>
        <span class="des-badge ${esc(d.source)}" style="align-self:flex-start">${esc(lbl[d.source]||d.source)}</span>
        <b>${esc(d.name)}</b>
        <small>${esc([d.country,d.designated_year?`Since ${d.designated_year}`:'',d.area_ha?`${fmt(Math.round(d.area_ha/100))} km²`:''].filter(Boolean).join(' · '))}</small>
        <span class="des-foot"><span>${d.park_name?`Linked: <strong>${esc(d.park_name)}</strong>`:'Official record'}</span><span>${d.park_id?'Open reserve →':'↗'}</span></span>
      </a>`;
    }).join('')+(S.desItems.length<S.desTotal?`<button type="button" class="more-btn" id="des-more" style="grid-column:1/-1;padding:.8rem">Load more (${fmt(S.desTotal-S.desItems.length)} remaining)</button>`:'');
    $$('a[data-pid]',grid).forEach(a=>a.onclick=e=>{e.preventDefault();openPark(+a.dataset.pid)});
    const mb=$('#des-more');if(mb)mb.onclick=()=>{S.desOff+=S.desLim;loadDesignations(false)};
  }catch(e){grid.innerHTML='<p style="grid-column:1/-1;color:var(--dim)">Designations unavailable right now.</p>'}
}
$$('#des-tabs button').forEach(b=>b.onclick=()=>{
  S.desSrc=b.dataset.ds;$$('#des-tabs button').forEach(x=>x.setAttribute('aria-pressed',x===b));
  loadDesignations(true);
});
const desQ=$('#des-q');let desQT=0;
if(desQ)desQ.oninput=e=>{clearTimeout(desQT);desQT=setTimeout(()=>{S.desQ=e.target.value.trim();loadDesignations(true)},240)};
loadDesignations(true);
function renderPaperCards(arr){
  return (arr||[]).map(rp=>{
    const meta=[rp.authors,rp.journal,rp.year].filter(Boolean).join(' · ');
    return `<article class="rp-card">
      <div class="rp-top">
        <span class="rp-pill">${esc(rp.source||'paper')}</span>
        ${rp.cited_by>0?`<span class="rp-pill cite">${fmt(rp.cited_by)} citations</span>`:''}
        ${rp.is_oa?`<span class="rp-pill oa">Open Access</span>`:''}
      </div>
      <a class="rp-title" href="${esc(rp.url)}" target="_blank" rel="noopener">${esc(rp.title)}</a>
      ${meta?`<div class="rp-meta">${esc(meta)}</div>`:''}
      ${rp.abstract?`<details class="rp-abs"><summary>Read abstract ▾</summary><p>${esc(rp.abstract)}</p></details>`:''}
      <div class="rp-foot">
        <a href="${esc(rp.url)}" target="_blank" rel="noopener">${rp.doi?`DOI: ${esc(rp.doi.slice(0,32))}${rp.doi.length>32?'…':''}`:'View paper →'}</a>
        ${rp.is_oa&&rp.oa_url?`<a class="oa-btn" href="${esc(rp.oa_url)}" target="_blank" rel="noopener">Free PDF ↗</a>`:''}
      </div>
    </article>`;
  }).join('');
}
async function loadPapers(reset=true){
  const grid=$('#rp-grid'),cnt=$('#rp-count');if(!grid)return;
  if(reset){S.rpOff=0;S.rpItems=[];grid.innerHTML='<p style="grid-column:1/-1;color:var(--dim)">Searching research library…</p>'}
  try{
    const res=await api('wildlife_papers',{q:S.rpQ,grp:S.rpGrp,oa_only:S.rpOa?'true':'false',sort:S.rpSort,lim:S.rpLim,off:S.rpOff});
    S.rpTotal=res.total||0;
    S.rpItems=reset?(res.items||[]):[...S.rpItems,...(res.items||[])];
    if(cnt)cnt.textContent=`${fmt(res.total||0)} papers (${fmt(res.oa_total||0)} Open Access)`;
    if(!S.rpItems.length){grid.innerHTML='<p style="grid-column:1/-1;color:var(--dim)">No matching papers. Try broadening your search or clearing filters.</p>';return}
    grid.innerHTML=renderPaperCards(S.rpItems)+(S.rpItems.length<S.rpTotal?`<button type="button" class="more-btn" id="rp-more" style="grid-column:1/-1;padding:.8rem">Load more (${fmt(S.rpTotal-S.rpItems.length)} remaining)</button>`:'');
    const mb=$('#rp-more');if(mb)mb.onclick=()=>{S.rpOff+=S.rpLim;loadPapers(false)};
  }catch(e){grid.innerHTML='<p style="grid-column:1/-1;color:var(--dim)">Research library unavailable right now.</p>'}
}
const rpQ=$('#rp-q');let rpQT=0;
if(rpQ)rpQ.oninput=e=>{clearTimeout(rpQT);rpQT=setTimeout(()=>{S.rpQ=e.target.value.trim();loadPapers(true)},260)};
const rpGrp=$('#rp-grp');if(rpGrp)rpGrp.onchange=e=>{S.rpGrp=e.target.value;loadPapers(true)};
const rpSort=$('#rp-sort');if(rpSort)rpSort.onchange=e=>{S.rpSort=e.target.value;loadPapers(true)};
const rpOa=$('#rp-oa');if(rpOa)rpOa.onchange=e=>{S.rpOa=e.target.checked;loadPapers(true)};
loadPapers(true);
function routeHash(){
  const hp=location.hash.match(/^#p\/(\d+)/);if(hp){openPark(+hp[1]);return true}
  const hs=location.hash.match(/^#s\/(\d+)/);if(hs){openSpecies(+hs[1]);return true}
  return false;
}
addEventListener('popstate',()=>{if(!routeHash()&&!$('#sheet').hidden)hideSheet()});
setTimeout(routeHash,350);

/* ── home: hero animal dock, legend cards, kind-of-life cards ── */
(()=>{
  // taxon id, name, globe range option, where it lives
  const LEGENDS=[
    [41967,'Tiger','Tiger','Forests of Asia'],[74831,'Snow Leopard','Snow Leopard','High mountains of Asia'],
    [41964,'Lion','Lion','African savanna and Gir'],[41644,'Polar Bear','Polar Bear','Arctic sea ice'],
    [41566,'Humpback Whale','Humpback Whale','Every ocean'],[41653,'Red Panda','Red Panda','Eastern Himalaya'],
    [68790,'Eastern Gorilla','Gorilla','Albertine Rift forests'],[52188,'Whale Shark','Whale Shark','Warm seas worldwide'],
    [41955,'Cheetah','Cheetah','African grasslands'],[42983,'Koala','Koala','Eucalypt forests of Australia'],
    [41641,'Brown Bear','Grizzly / Brown Bear','Northern forests and tundra'],[5536,'Great Hornbill','Great Hornbill','Rainforests of South Asia'],
    [39659,'Green Turtle','Green Sea Turtle','Tropical coasts and reefs']];
  const KINDS=[['Animals',41967,'Mammals'],['Birds',5536,'Birds'],['Reptiles',39659,'Reptiles'],['Amphibians',64968,'Amphibians'],
    ['Fish',52188,'Fish'],['Bats',40905,'Bats'],['Insects',47219,'Insects'],['Arachnids',52628,'Spiders and kin'],
    ['Mollusks',480298,'Molluscs'],['Crustaceans',56083,'Crustaceans'],['Invertebrates',49699,'Other invertebrates'],
    ['Flora',52821,'Plants'],['Fungi',48715,'Fungi'],['Microbes & Algae',55483,'Microbes and algae']];
  const dock=$('#hdock'),row=$('#legend-row'),kg=$('#kind-grid'),hl=$('#hlabel');
  if(hl)hl.addEventListener('click',e=>{if(hl.dataset.tid){e.preventDefault();e.stopImmediatePropagation();openSpecies(+hl.dataset.tid)}},true);
  const follow=(L,btn)=>{
    const gr=$('#g-range');
    if(!S.gmap||btn.getAttribute('aria-pressed')==='true'){openSpecies(L[0]);return}
    $$('button',dock).forEach(x=>x.setAttribute('aria-pressed',x===btn));
    if(gr&&[...gr.options].some(o=>o.value===L[2])){gr.value=L[2];gr.dispatchEvent(new Event('change'))}
    S.gspin=false;const sb=$('#gspin');if(sb){sb.setAttribute('aria-pressed','false');sb.textContent='Paused'}
    setTimeout(()=>{setHeroLabel(L[1],L[3],'Open species page',null);if(hl)hl.dataset.tid=L[0]},80);
  };
  if(dock){
    dock.innerHTML='<span>Follow</span>'+LEGENDS.slice(0,6).map((L,i)=>`<button type="button" data-i="${i}" aria-pressed="false" title="${esc(L[1])}: ${esc(L[3])}"><img src="img/${L[0]}.webp" alt="" loading="lazy" width="84" height="84"><b>${esc(L[1])}</b></button>`).join('');
    $$('button',dock).forEach(b=>b.onclick=()=>follow(LEGENDS[+b.dataset.i],b));
  }
  if(row){
    row.innerHTML=LEGENDS.map(L=>`<a class="legend" href="#s/${L[0]}" data-tid="${L[0]}"><img src="img/${L[0]}.webp" alt="${esc(L[1])}" loading="lazy"><span><b>${esc(L[1])}</b><small>${esc(L[3])}</small></span></a>`).join('');
    $$('a',row).forEach(a=>a.onclick=e=>{e.preventDefault();openSpecies(+a.dataset.tid)});
  }
  if(kg){
    kg.innerHTML=KINDS.map(K=>`<button type="button" class="kind" data-g="${esc(K[0])}"><img src="img/${K[1]}.webp" alt="" loading="lazy"><span><b>${esc(K[2])}</b><small data-cnt></small></span></button>`).join('');
    $$('.kind',kg).forEach(b=>b.onclick=()=>{
      const t=$$('#gtabs button').find(x=>x.dataset.g===b.dataset.g);if(t)t.click();
      $('#species-guide').scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'});
    });
    let n=0;const t=setInterval(()=>{
      const c=S.stats&&S.stats.catalog_by_group;
      if(c){$$('.kind',kg).forEach(b=>{const v=c[b.dataset.g];if(v)b.querySelector('[data-cnt]').textContent=`${fmt(v)} species`});clearInterval(t)}
      else if(++n>40)clearInterval(t);
    },400);
  }

  /* ── main menu: four detailed panels, photo preview on desktop, drawer on phones ── */
  (()=>{
    const nav=$('#wnav'),mega=$('#wmega'),burger=$('#wm-burger'),top=$('#top');
    if(!nav||!mega)return;
    const small=()=>matchMedia('(max-width:62rem)').matches;
    const GROUPS_OF={'South Asia':['India','Nepal','Bhutan','Sri Lanka','Pakistan'],
      'Rest of Asia':['China','Japan','Taiwan','Mongolia','Kazakhstan','Russia','Georgia','Middle East','Thailand','Vietnam','Laos','Cambodia','Malaysia','Indonesia','Philippines'],
      'Africa':['Tanzania','Uganda','Ethiopia','Malawi','Madagascar','Mauritius','Namibia','South Africa','Morocco','North Africa','West Africa','Central Africa','Cape Verde'],
      'Europe':['Europe','Croatia','Greece','Iceland','Portugal','Romania','Scandinavia','Scotland','Switzerland'],
      'Americas':['United States','Canada','Mexico','Cuba','Costa Rica','Guatemala','Colombia','Peru','Brazil','Argentina','Ecuador','Suriname'],
      'Oceania and oceans':['Australia','New Zealand','Oceania','Ocean','Antarctica']};
    const groupOf=c=>Object.keys(GROUPS_OF).find(g=>GROUPS_OF[g].includes(c))||'Elsewhere';
    // reserve search word, name, country, flagship animal photo (taxon id) and its name
    const FAMOUS=[['Serengeti','Serengeti','Tanzania',41964,'Lion'],['Yellowstone','Yellowstone','United States',41641,'Brown Bear'],
      ['Kruger','Kruger','South Africa',41955,'Cheetah'],['Corbett','Jim Corbett','India',41967,'Tiger'],
      ['Galápagos','Galápagos','Ecuador',39659,'Green Turtle'],['Blue Mountains','Blue Mountains','Australia',42983,'Koala'],
      ['Banff','Banff','Canada',0,''],['Fiordland','Fiordland','New Zealand',0,''],['Kaziranga','Kaziranga','India',0,''],['Chitwan','Chitwan','Nepal',0,'']];
    const CONTS=[['all','Whole world'],['Asia','Asia'],['India','India'],['Africa','Africa'],['Europe','Europe'],['North America','North America'],['South America','South America'],['Oceania','Oceania']];
    const TYPES=[['national_park','National parks','national_parks'],['tiger_reserve','Tiger reserves','tiger_reserves'],['wildlife_sanctuary','Wildlife sanctuaries','sanctuaries'],
      ['conservation_area','Conservation areas','conservation_areas'],['forest_other','Forests and reserves','reserve_forests']];
    const PV=new Map();let pvN=0,cur=null,built=false,tO=0,tC=0;
    const pv=o=>{const k='k'+(pvN++);PV.set(k,o);return k};
    const th=id=>id?`<img class="wm-th" src="img/${id}.webp" alt="" loading="lazy" width="64" height="64">`:'<i class="wm-th"></i>';
    const it=(a,label,note,key,thumb)=>`<button type="button" class="wm-i" data-a="${esc(a)}"${key?` data-pv="${key}"`:''}>${thumb||''}<span>${esc(label)}</span>${note?`<small>${esc(note)}</small>`:''}</button>`;
    const prevBox=p=>`<div class="wm-prev" data-prev="${p}"><div class="wm-ph"><img alt="" hidden><div class="wm-cap"><b></b><small></small></div></div><dl class="wm-stat"></dl><p class="wm-note"></p><button type="button" class="wm-go"></button></div>`;
    const foot=(text,btns)=>`<div class="wm-foot"><span>${esc(text)}</span>${btns.map(b=>`<button type="button" class="wm-btn${b[2]?' pri':''}" data-a="${esc(b[1])}">${esc(b[0])}</button>`).join('')}</div>`;
    const sec=(p,title,body)=>`<section class="wm-p" data-p="${p}"><button type="button" class="wm-acc" aria-expanded="false">${esc(title)}<svg viewBox="0 0 12 12" aria-hidden="true"><path d="m2.5 4.5 3.5 3.5 3.5-3.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></button><div class="wm-body">${body}</div></section>`;
    function build(){
      const st=S.stats||{},cat=st.catalog_by_group||{},obs=st.observed_by_group||{},tot=st.unique_species||0;
      PV.clear();pvN=0;
      const kinds=KINDS.map(K=>it('kind:'+K[0],K[2],cat[K[0]]?fmt(cat[K[0]]):'',pv({img:K[1],name:K[2],sub:'Field guide',a:'kind:'+K[0],go:'Browse '+K[2].toLowerCase(),
        stats:[[cat[K[0]]?fmt(cat[K[0]]):'–','species listed'],[obs[K[0]]?fmt(obs[K[0]]):'–','seen in the wild'],[tot&&cat[K[0]]?(cat[K[0]]/tot*100).toFixed(cat[K[0]]/tot<.1?1:0)+'%':'–','of all species']]}),th(K[1]))).join('');
      const legends=LEGENDS.map(L=>it('sp:'+L[0],L[1],'',pv({img:L[0],name:L[1],sub:L[3],a:'sp:'+L[0],go:'Open '+L[1],note:'Range map, best months, reserves where it is recorded and where to see it.'}),th(L[0]))).join('');
      const species=prevBox('species')+`<div class="wm-col"><h3>Kinds of life</h3><div class="wm-list two">${kinds}</div></div><div class="wm-col"><h3>Animals people cross the world for</h3><div class="wm-list two">${legends}</div></div>`
        +foot(tot?`${fmt(tot)} species, ${fmt(st.observed_species||0)} of them seen and logged`:'Every species in the field guide',[['In season now','go:l-season'],['Open the field guide','go:species-guide',1]]);
      const conts=CONTS.map(c=>it('cont:'+c[0],c[1],'',pv({name:c[1],sub:'Reserves',a:'cont:'+c[0],go:'Show reserves in '+(c[0]==='all'?'the whole world':c[1]),note:'Opens the reserve map and list filtered to this part of the world.'}))).join('');
      const types=TYPES.map(t=>it('type:'+t[0],t[1],st[t[2]]?fmt(st[t[2]]):'',pv({name:t[1],sub:'Reserve type',a:'type:'+t[0],go:'Show '+t[1].toLowerCase(),stats:[[st[t[2]]?fmt(st[t[2]]):'–','mapped'],[st.parks?fmt(st.parks):'–','reserves in all'],[st.countries||'–','countries']]}))).join('');
      const famous=FAMOUS.map(f=>it('jump:'+f[0],f[1],f[2],pv({img:f[3],name:f[1],sub:f[2],a:'jump:'+f[0],go:'Open '+f[1],note:f[4]?`Photo: ${f[4]}, a flagship animal here.`:'Flies the globe there and opens the reserve page.'}),th(f[3]))).join('');
      const reserves=prevBox('reserves')+`<div class="wm-col"><h3>By part of the world</h3><div class="wm-list two">${conts}</div><h3>By type</h3><div class="wm-list">${types}</div></div><div class="wm-col"><h3>Famous reserves</h3><div class="wm-list two">${famous}</div>
        <h3>Listed sites</h3><div class="wm-list">${it('go:designations','Ramsar wetlands and UNESCO sites',st.ramsar_sites?fmt((st.ramsar_sites||0)+(st.unesco_wh_sites||0)+(st.unesco_mab_sites||0)):'',pv({name:'Ramsar and UNESCO',sub:'Listed sites',a:'go:designations',go:'See listed sites',stats:[[st.ramsar_sites?fmt(st.ramsar_sites):'–','Ramsar wetlands'],[st.unesco_wh_sites?fmt(st.unesco_wh_sites):'–','World Heritage'],[st.unesco_mab_sites?fmt(st.unesco_mab_sites):'–','biosphere reserves']]}))}</div></div>`
        +foot(st.parks?`${fmt(st.parks)} reserves in ${st.countries} countries`:'Every mapped reserve',[['Wildlife near me','go:near-me'],['Open the reserve map','go:explore',1]]);
      const byG={};(S.regions||[]).forEach(r=>{(byG[groupOf(r.country)]=byG[groupOf(r.country)]||[]).push(r)});
      const regs=[...Object.keys(GROUPS_OF),'Elsewhere'].filter(g=>byG[g]).map(g=>`<div class="wm-grp"><h3>${esc(g)}</h3>${byG[g].sort((a,b)=>a.name.localeCompare(b.name)).map(r=>it('reg:'+r.slug,r.name,fmt(r.total_species),pv({name:r.name,sub:r.country,a:'reg:'+r.slug,go:'Open this region',note:r.subtitle||'',
        stats:[[fmt(r.total_species),'species'],[fmt(r.birds_count||0),'birds'],[fmt(r.animals_count||0),'mammals']]}))).join('')}</div>`).join('');
      const regions=prevBox('regions')+`<div class="wm-col wide"><div class="wm-cols">${regs||'<p class="wm-note">Regions are still loading.</p>'}</div></div>`
        +foot(`${(S.regions||[]).length||82} biodiversity regions, each with its own species list`,[['All regions','reg:all',1]]);
      const vis=id=>{const x=document.getElementById(id);return x&&!x.hidden};
      const PLAN=[['go:near-me','Wildlife near a spot','Pick a place and see the reserves and species around it.'],
        ['go:wildlife-treks','Best wildlife treks','Trails chosen for what you can see on them, by theme.'],
        ['go:seasons','When each biome peaks','A month by month calendar for forests, wetlands, mountains and coasts.'],
        ['go:l-season','In season right now','Reserves at their best this month.'],
        vis('spotlight')&&['go:spotlight','Global wildlife spotlight','Standout species and records from the catalogue.'],
        ['go:designations','Ramsar wetlands and UNESCO sites','Internationally listed wetlands, heritage sites and biosphere reserves.'],
        vis('taxonomy-archive')&&['go:taxonomy-archive','World taxonomy archive','Named species that nobody has logged in the wild yet.'],
        ['go:howto','Before you head into the forest','Permits, distance, noise and what to carry.'],
        ['ll','Your life list','Species you have spotted and the ones on your wishlist, kept on this device.']].filter(Boolean);
      const plan=`<div class="wm-col wide"><div class="wm-plan">${PLAN.map(p=>`<button type="button" class="wm-card" data-a="${p[0]}"><b>${esc(p[1])}</b><span>${esc(p[2])}</span></button>`).join('')}</div></div>`
        +foot('Free to use, built from open data',[['Trail maps','href:../'],['How the data works','href:../data/']]);
      mega.innerHTML=sec('species','Species',species)+sec('reserves','Reserves',reserves)+sec('regions','Regions',regions)+sec('plan','Plan a trip',plan);
      $$('.wm-p',mega).forEach(s=>{const f=s.querySelector('[data-pv]');if(f)show(s,f.dataset.pv)});
      built=!!S.stats&&(S.regions||[]).length>0;
    }
    function show(s,key){
      const o=PV.get(key),box=s.querySelector('.wm-prev');if(!o||!box)return;
      const img=box.querySelector('img');
      if(o.img){img.hidden=false;if(img.dataset.id!==String(o.img)){img.dataset.id=o.img;img.src=`img/${o.img}.webp`}}else img.hidden=true;
      box.classList.toggle('noimg',!o.img);
      box.querySelector('.wm-cap b').textContent=o.name;box.querySelector('.wm-cap small').textContent=o.sub||'';
      const dl=box.querySelector('.wm-stat');dl.hidden=!o.stats;dl.innerHTML=(o.stats||[]).map(x=>`<div><dt>${esc(x[1])}</dt><dd>${esc(String(x[0]))}</dd></div>`).join('');
      const n=box.querySelector('.wm-note');n.textContent=o.note||'';n.hidden=!o.note;
      const go=box.querySelector('.wm-go');go.textContent=o.go||'Open';go.dataset.a=o.a;
      $$('.wm-i.on',s).forEach(x=>x.classList.remove('on'));const cur=s.querySelector(`[data-pv="${key}"]`);if(cur)cur.classList.add('on');
    }
    const smooth=()=>matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth';
    const goTo=id=>{const x=document.getElementById(id);if(x)x.scrollIntoView({behavior:smooth()})};
    function act(a){
      const i=a.indexOf(':'),k=i<0?a:a.slice(0,i),v=i<0?'':a.slice(i+1);
      close();
      if(!$('#sheet').hidden&&k!=='sp'&&k!=='jump'&&k!=='ll'&&k!=='href')closeSheet(true);
      if(k==='kind'){const b=$$('#kind-grid .kind').find(x=>x.dataset.g===v);if(b)b.click()}
      else if(k==='sp')openSpecies(+v);
      else if(k==='cont'){const b=$$('.ctabs button').find(x=>x.dataset.c===v);if(b)b.click();goTo('explore')}
      else if(k==='type'){const b=$$('#kseg button').find(x=>x.dataset.k===v);if(b)b.click();goTo('explore')}
      else if(k==='jump'){
        // the name search can take a few seconds: show the page shell straight away
        const f=FAMOUS.find(x=>x[0]===v),sh=$('#sheet');
        if(sh.hidden){sh.hidden=false;document.body.classList.add('lock');
          sh.querySelector('.panel').innerHTML=`<button class="sh-close" data-close aria-label="Close">×</button><div class="sh-hero" style="min-height:15.5rem">${f&&f[3]?`<img src="img/${f[3]}.webp" alt="" style="opacity:.85">`:''}<div class="sh-hbody"><h2>${esc(f?f[1]:v)}</h2><p>Finding the reserve…</p></div></div><div class="sh-sec sh-wait" aria-hidden="true"><i></i><i></i><i></i><i></i></div>`}
        jumpReserve(v);
      }
      else if(k==='reg'){const b=$$('#reg-strip button').find(x=>x.dataset.slug===v);if(b)b.click();goTo('species-guide')}
      else if(k==='go')goTo(v);
      else if(k==='ll')openLifeList('spotted');
      else if(k==='href')location.href=v;
    }
    function open(p){
      if(!built)build();
      cur=p;mega.hidden=false;
      $$('.wm-p',mega).forEach(s=>s.classList.toggle('on',s.dataset.p===p));
      $$('button',nav).forEach(b=>b.setAttribute('aria-expanded',b.dataset.p===p));
    }
    function openDrawer(){
      if(!built)build();
      cur='drawer';mega.style.top=Math.round(top.getBoundingClientRect().bottom)+'px';mega.hidden=false;mega.scrollTop=0;
      document.body.classList.add('wm-open');burger.setAttribute('aria-expanded','true');
      if(!mega.querySelector('.wm-p.open')){const f=mega.querySelector('.wm-p');f.classList.add('open');f.querySelector('.wm-acc').setAttribute('aria-expanded','true')}
    }
    function close(){
      if(!cur)return;cur=null;mega.hidden=true;mega.style.top='';
      document.body.classList.remove('wm-open');if(burger)burger.setAttribute('aria-expanded','false');
      $$('button',nav).forEach(b=>b.setAttribute('aria-expanded','false'));
    }
    $$('button',nav).forEach(b=>{
      b.onclick=()=>{clearTimeout(tO);cur===b.dataset.p?close():open(b.dataset.p)};
      b.addEventListener('pointerenter',e=>{if(e.pointerType!=='mouse')return;clearTimeout(tC);clearTimeout(tO);tO=setTimeout(()=>open(b.dataset.p),cur?40:140)});
      b.addEventListener('pointerleave',()=>clearTimeout(tO));
    });
    if(burger)burger.onclick=()=>cur?close():openDrawer();
    top.addEventListener('pointerleave',e=>{if(e.pointerType!=='mouse'||small()||!cur)return;clearTimeout(tC);tC=setTimeout(close,320)});
    top.addEventListener('pointerenter',()=>clearTimeout(tC));
    mega.addEventListener('click',e=>{
      const acc=e.target.closest('.wm-acc');
      if(acc){const s=acc.parentElement,on=!s.classList.contains('open');s.classList.toggle('open',on);acc.setAttribute('aria-expanded',on);return}
      const a=e.target.closest('[data-a]');if(a)act(a.dataset.a);
    });
    const peek=e=>{const i=e.target.closest&&e.target.closest('[data-pv]');if(i&&!small())show(i.closest('.wm-p'),i.dataset.pv)};
    mega.addEventListener('pointerover',peek);mega.addEventListener('focusin',peek);
    addEventListener('keydown',e=>{if(e.key==='Escape'&&cur){const was=cur;close();const b=was==='drawer'?burger:$$('button',nav).find(x=>x.dataset.p===was);if(b)b.focus()}});
    document.addEventListener('pointerdown',e=>{if(cur&&!top.contains(e.target))close()});
    addEventListener('resize',()=>{if(cur&&((cur==='drawer')!==small()))close()});
  })();
  // sections whose data is not in this database yet stay out of sight
  api('wildlife_unobserved_species',{lim:1}).catch(()=>{const x=$('#taxonomy-archive');if(x)x.hidden=true});
  const hero=$('#lhero');
  if(hero&&'IntersectionObserver' in window)new IntersectionObserver(es=>document.body.classList.toggle('at-hero',es[0].isIntersecting),{rootMargin:'-30% 0px 0px 0px'}).observe(hero);
})();
