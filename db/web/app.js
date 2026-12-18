'use strict';
const $=(s,r=document)=>r.querySelector(s), el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e};
const NS='http://www.w3.org/2000/svg', sv=(t,a)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);return e};
const fmt=n=>Number(n).toLocaleString('en-IN'), DC={Easy:'#2f9e44',Moderate:'#e08a00',Hard:'#d6336c'};
const hrs=h=>{if(!h)return '';const m=Math.round(h*60);return m<60?m+' min':Math.floor(m/60)+' h'+(m%60>=5?' '+Math.round(m%60/5)*5+' m':'')};
const api=(fn,p={})=>fetch('api/rpc/'+fn+'?'+new URLSearchParams(p)).then(r=>{if(!r.ok)throw new Error(r.status);return r.json()});
const parts=l=>!l||!l.length?[]:typeof l[0][0]==='number'?[l]:l;
const KI={'peak / hike':['▲','Peak or hill'],water:['≈','Waterfall or water'],fort:['♜','Fort'],'scouted spot':['★','Scouted spot'],place:['●','Place']};
const BASES={Map:['https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}','Map © Esri and contributors',15],
 Topo:['https://tile.opentopomap.org/{z}/{x}/{y}.png','© OpenTopoMap (CC-BY-SA), © OpenStreetMap contributors',17],
 Satellite:['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}','Imagery © Esri',17],
 Streets:['https://tile.openstreetmap.org/{z}/{x}/{y}.png','© OpenStreetMap contributors',19]};
const S={tab:'trails',diff:new Set(),len:'',gain:'',coll:'',sort:'best',named:false,kinds:new Set(),psort:'highest',q:'',off:0,view:'list',areas:[]};

/* ---------- satellite thumbnail with the route drawn on it ---------- */
const mx=(lon,z)=>(lon+180)/360*256*2**z, my=(lat,z)=>(1-Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)/2*256*2**z;
function thumb(bbox,lines,color,W=480,H=320,pin){
  const svg=sv('svg',{viewBox:`0 0 ${W} ${H}`,preserveAspectRatio:'xMidYMid slice'});let z=15;
  if(!pin)for(z=16;z>3;z--){if(mx(bbox[2],z)-mx(bbox[0],z)<=W*.7&&my(bbox[1],z)-my(bbox[3],z)<=H*.66)break}
  const cx=(mx(bbox[0],z)+mx(bbox[2],z))/2,cy=(my(bbox[1],z)+my(bbox[3],z))/2,L=cx-W/2,T=cy-H/2,n=2**z;
  for(let tx=Math.floor(L/256);tx<=Math.floor((L+W)/256);tx++)for(let ty=Math.floor(T/256);ty<=Math.floor((T+H)/256);ty++){
    if(ty<0||ty>=n)continue;svg.append(sv('image',{href:`https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${z}/${ty}/${((tx%n)+n)%n}`,x:tx*256-L,y:ty*256-T,width:256.5,height:256.5}))}
  for(const p of lines){const d=p.map(c=>(mx(c[0],z)-L).toFixed(1)+','+(my(c[1],z)-T).toFixed(1)).join(' ');
    svg.append(sv('polyline',{points:d,fill:'none',stroke:'#fff','stroke-width':7,'stroke-linejoin':'round','stroke-linecap':'round',opacity:.9}),sv('polyline',{points:d,fill:'none',stroke:color,'stroke-width':3.6,'stroke-linejoin':'round','stroke-linecap':'round'}))}
  if(lines.length===1&&lines[0].length>1){const a=lines[0][0],b=lines[0][lines[0].length-1];
    svg.append(sv('circle',{cx:mx(b[0],z)-L,cy:my(b[1],z)-T,r:6,fill:'#111',stroke:'#fff','stroke-width':2.5}),sv('circle',{cx:mx(a[0],z)-L,cy:my(a[1],z)-T,r:6,fill:'#2f9e44',stroke:'#fff','stroke-width':2.5}))}
  if(pin){svg.append(sv('circle',{cx:W/2,cy:H/2,r:13,fill:color,stroke:'#fff','stroke-width':4}))}
  return svg}
const lazy=new IntersectionObserver(es=>{for(const e of es)if(e.isIntersecting){lazy.unobserve(e.target);e.target._fill()}},{root:$('#panel'),rootMargin:'400px'});

/* ---------- map ---------- */
const style={version:8,glyphs:'https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf',sources:{},layers:[]};
for(const [k,[u,a,mz]] of Object.entries(BASES)){style.sources['b_'+k]={type:'raster',tiles:[u],tileSize:256,attribution:a,maxzoom:mz};
  style.layers.push({id:'b_'+k,type:'raster',source:'b_'+k,layout:{visibility:k==='Map'?'visible':'none'}})}
const map=new maplibregl.Map({container:'map',style,center:[79.5,22],zoom:4.2,maxZoom:18,maxPitch:75,attributionControl:{compact:true}});
map.addControl(new maplibregl.NavigationControl({visualizePitch:true}),'top-right');map.addControl(new maplibregl.GeolocateControl({}),'top-right');map.addControl(new maplibregl.ScaleControl(),'bottom-right');
const TL=['tr-case','tr','tr-lab'],PL=['pl','pl-lab'];let hoverMk=null,selMk=[];
map.on('load',()=>{
  map.addSource('dem',{type:'raster-dem',tiles:['https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'],encoding:'terrarium',tileSize:256,maxzoom:13,attribution:'Elevation: Mapzen / AWS Open Data'});
  map.addLayer({id:'hill',type:'hillshade',source:'dem',layout:{visibility:'none'},paint:{'hillshade-exaggeration':.35,'hillshade-shadow-color':'#1b2a1e'}});
  map.addSource('trails',{type:'vector',tiles:[location.origin+location.pathname.replace(/[^/]*$/,'')+'tiles/public.trails/{z}/{x}/{y}.pbf?properties=id,name,difficulty,length_km,gain_m,named,collection'],minzoom:3,maxzoom:14});
  map.addSource('places',{type:'vector',tiles:[location.origin+location.pathname.replace(/[^/]*$/,'')+'tiles/public.places/{z}/{x}/{y}.pbf?properties=id,name,kind,ele_m,collection'],minzoom:3,maxzoom:14});
  map.addSource('hl',{type:'geojson',data:{type:'FeatureCollection',features:[]}});map.addSource('sel',{type:'geojson',data:{type:'FeatureCollection',features:[]}});
  const lw=(a,b,c)=>['interpolate',['linear'],['zoom'],4,a,10,b,15,c],dcol=['match',['get','difficulty'],'Moderate',DC.Moderate,'Hard',DC.Hard,DC.Easy],rnd={'line-cap':'round','line-join':'round'};
  map.addLayer({id:'tr-case',type:'line',source:'trails','source-layer':'public.trails',layout:rnd,paint:{'line-color':'#fff','line-width':lw(2,4.6,8),'line-opacity':.85}});
  map.addLayer({id:'tr',type:'line',source:'trails','source-layer':'public.trails',layout:rnd,paint:{'line-color':dcol,'line-width':lw(1,2.6,4.6)}});
  map.addLayer({id:'pl',type:'circle',source:'places','source-layer':'public.places',paint:{'circle-color':['match',['get','kind'],'water','#2b8fd6','fort','#b5432c','scouted spot','#7a3ff2','#1e5631'],
    'circle-radius':['interpolate',['linear'],['zoom'],4,1.5,8,3,12,5.5,16,8],'circle-stroke-color':'#fff','circle-stroke-width':['interpolate',['linear'],['zoom'],4,.4,10,1.6]}});
  map.addLayer({id:'hl-c',type:'line',source:'hl',layout:rnd,paint:{'line-color':'#fff','line-width':9}});map.addLayer({id:'hl',type:'line',source:'hl',layout:rnd,paint:{'line-color':'#0b3d1c','line-width':5}});
  map.addLayer({id:'sel-c',type:'line',source:'sel',layout:rnd,paint:{'line-color':'#fff','line-width':10}});map.addLayer({id:'sel',type:'line',source:'sel',layout:rnd,paint:{'line-color':['coalesce',['get','color'],'#1e5631'],'line-width':5.5}});
  const txt={'text-color':'#142016','text-halo-color':'#fff','text-halo-width':2};
  map.addLayer({id:'tr-lab',type:'symbol',source:'trails','source-layer':'public.trails',minzoom:11,filter:['==',['get','named'],true],layout:{'symbol-placement':'line','text-field':['get','name'],'text-font':['Open Sans Semibold'],'text-size':['interpolate',['linear'],['zoom'],11,11,16,16]},paint:txt});
  map.addLayer({id:'pl-lab',type:'symbol',source:'places','source-layer':'public.places',minzoom:10,layout:{'text-field':['get','name'],'text-font':['Open Sans Semibold'],'text-size':['interpolate',['linear'],['zoom'],10,11,15,16],'text-offset':[0,.8],'text-anchor':'top','text-max-width':9},paint:txt});
  for(const l of ['pl','tr']){map.on('mouseenter',l,()=>map.getCanvas().style.cursor='pointer');map.on('mouseleave',l,()=>map.getCanvas().style.cursor='')}
  map.on('click',e=>{const b=[[e.point.x-7,e.point.y-7],[e.point.x+7,e.point.y+7]];const f=map.queryRenderedFeatures(b,{layers:S.tab==='places'?['pl','tr']:['tr','pl']})[0];
    if(f)location.hash=(f.layer.id==='tr'?'t/':'p/')+(f.id??f.properties.id)});
  mapFilters();applyTab();route();
});
let mvT;map.on('moveend',()=>{clearTimeout(mvT);mvT=setTimeout(()=>{if(S.view==='list')load(true)},250)});
function lenRange(){return {'':[0,1e9],s:[0,2],m:[2,6],l:[6,15],xl:[15,1e9]}[S.len]}
function mapFilters(){if(!map.getLayer('tr'))return;const t=['all'],p=['all'],[a,b]=lenRange();
  if(S.coll){t.push(['==',['get','collection'],S.coll]);p.push(['==',['get','collection'],S.coll])}
  if(S.diff.size)t.push(['in',['get','difficulty'],['literal',[...S.diff]]]);if(S.len)t.push(['all',['>=',['get','length_km'],a],['<=',['get','length_km'],b]]);
  if(S.gain)t.push(['>=',['coalesce',['get','gain_m'],0],+S.gain]);if(S.named)t.push(['==',['get','named'],true]);
  if(S.kinds.size)p.push(['in',['get','kind'],['literal',[...S.kinds]]]);
  map.setFilter('tr-case',t);map.setFilter('tr',t);map.setFilter('tr-lab',['all',t,['==',['get','named'],true]]);PL.forEach(l=>map.setFilter(l,p))}
function applyTab(){if(!map.getLayer('tr'))return;const tr=S.tab==='trails';
  map.setPaintProperty('pl','circle-opacity',tr?.55:1);map.setPaintProperty('pl','circle-stroke-opacity',tr?.6:1);map.setPaintProperty('tr','line-opacity',tr?1:.45);map.setPaintProperty('tr-case','line-opacity',tr?.85:.3);
  map.setLayoutProperty('pl-lab','visibility',tr?'none':'visible')}
const bd=$('#bases');for(const k of Object.keys(BASES)){const b=el('button',k==='Map'?'on':'',k);b.onclick=()=>{for(const j of Object.keys(BASES))map.setLayoutProperty('b_'+j,'visibility',j===k?'visible':'none');[...bd.children].forEach(c=>c.classList.toggle('on',c===b))};bd.append(b)}
let is3d=false;$('#b3d').onclick=e=>{is3d=!is3d;e.currentTarget.classList.toggle('on',is3d);map.setTerrain(is3d?{source:'dem',exaggeration:1.5}:null);map.setLayoutProperty('hill','visibility',is3d?'visible':'none');map.easeTo({pitch:is3d?62:0,duration:800})};
function clearSel(){map.getSource('sel')&&map.getSource('sel').setData({type:'FeatureCollection',features:[]});selMk.forEach(m=>m.remove());selMk=[];if(hoverMk){hoverMk.remove();hoverMk=null}}
function mk(c,ll){const m=new maplibregl.Marker({element:el('div','mk '+c)}).setLngLat(ll).addTo(map);selMk.push(m);return m}
const pad=()=>({top:90,bottom:70,left:70,right:70});

/* ---------- filters ---------- */
function sel(opts,val,on,def=''){const s=el('select','pill'+(val!==def?' on':''));for(const [v,t] of opts){const o=el('option',null,t);o.value=v;s.append(o)}s.value=val;s.onchange=()=>on(s.value);return s}
function drawFilters(){const F=$('#filters');F.textContent='';const go=()=>{S.off=0;drawFilters();mapFilters();load(true)};
  const areas=[['','All regions'],...S.areas.map(a=>[a.collection,a.collection])];
  F.append(sel(areas,S.coll,v=>{S.coll=v;const a=S.areas.find(x=>x.collection===v);if(a)map.fitBounds([[a.x1,a.y1],[a.x2,a.y2]],{padding:60,maxZoom:11,duration:900});go()}));
  if(S.tab==='trails'){F.append(el('span','sep'));
    for(const d of ['Easy','Moderate','Hard']){const b=el('button','pill'+(S.diff.has(d)?' on':''));const i=el('i');i.style.background=DC[d];b.append(i,d);b.onclick=()=>{S.diff.has(d)?S.diff.delete(d):S.diff.add(d);go()};F.append(b)}
    F.append(el('span','sep'),sel([['','Any length'],['s','Under 2 km'],['m','2 to 6 km'],['l','6 to 15 km'],['xl','Over 15 km']],S.len,v=>{S.len=v;go()}),
      sel([['','Any climb'],['100','Climb 100 m +'],['300','Climb 300 m +'],['600','Climb 600 m +'],['1000','Climb 1,000 m +']],S.gain,v=>{S.gain=v;go()}));
    const n=el('button','pill'+(S.named?' on':''),'Named trails only');n.onclick=()=>{S.named=!S.named;go()};F.append(n,el('span','sep'),
      sel([['best','Sort: Best match'],['longest','Sort: Longest'],['shortest','Sort: Shortest'],['climb','Sort: Most climb'],['highest','Sort: Highest point']],S.sort,v=>{S.sort=v;go()},'best'));
  }else{F.append(el('span','sep'));
    for(const [k,t] of [['peak / hike','Peaks & hills'],['water','Waterfalls & water'],['fort','Forts'],['scouted spot','Scouted spots']]){const b=el('button','pill'+(S.kinds.has(k)?' on':''),t);b.onclick=()=>{S.kinds.has(k)?S.kinds.delete(k):S.kinds.add(k);go()};F.append(b)}
    F.append(el('span','sep'),sel([['highest','Sort: Highest'],['name','Sort: A to Z']],S.psort,v=>{S.psort=v;go()},'highest'))}
  if(S.q){const b=el('button','pill on','“'+S.q+'” ✕');b.onclick=()=>{S.q='';$('#q').value='';go()};F.append(b)}
  if(S.coll||S.diff.size||S.len||S.gain||S.named||S.kinds.size||S.q){const c=el('button','clear','Clear all');c.onclick=()=>{S.coll=S.len=S.gain=S.q='';S.diff.clear();S.kinds.clear();S.named=false;$('#q').value='';go()};F.append(c)}}
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{S.tab=b.dataset.tab;document.querySelectorAll('.tabs button').forEach(x=>x.classList.toggle('on',x===b));S.off=0;applyTab();drawFilters();if(S.view!=='list')location.hash='';else load(true)});

/* ---------- cards ---------- */
function tcard(c){const a=el('article','card'),t=el('div','thumb');t._fill=()=>t.prepend(thumb(c.bbox,parts(c.line),DC[c.difficulty]||DC.Easy));lazy.observe(t);
  t.append(el('span','badge '+c.difficulty,c.difficulty));const h=el('h3',null,c.name||'Unnamed trail'),l=el('div','loc',[c.region,c.collection].filter(Boolean).join(', ')),m=el('div','meta');
  const b=el('b',null,c.km+' km');m.append(b);if(c.gain!=null){const g=el('span','dotsep','↗ '+fmt(c.gain)+' m');m.append(g)}if(c.hours){m.append(el('span','dotsep','Est. '+hrs(c.hours)))}
  a.append(t,h,l,m);a.onclick=()=>location.hash='t/'+c.id;
  a.onmouseenter=()=>map.getSource('hl')&&map.getSource('hl').setData({type:'Feature',geometry:{type:'MultiLineString',coordinates:parts(c.line)}});
  a.onmouseleave=()=>map.getSource('hl')&&map.getSource('hl').setData({type:'FeatureCollection',features:[]});return a}
function pcard(p){const a=el('article','card'),t=el('div','thumb'),k=KI[p.kind]||KI.place;t._fill=()=>t.prepend(thumb([p.x,p.y,p.x,p.y],[],p.kind==='water'?'#2b8fd6':p.kind==='fort'?'#b5432c':'#1e5631',480,320,true));lazy.observe(t);
  const bg=el('span','badge',k[0]+' '+k[1]);t.append(bg);const m=el('div','meta');if(p.ele!=null)m.append(el('b',null,fmt(p.ele)+' m'));if(p.dist_km!=null)m.append(el('span',p.ele!=null?'dotsep':'',p.dist_km+' km away'));
  a.append(t,el('h3',null,p.name||'Unnamed'),el('div','loc',[p.region,p.collection].filter(Boolean).join(', ')),m);a.onclick=()=>location.hash='p/'+p.id;return a}
let reqN=0;
async function load(reset){if(reset)S.off=0;const L=$('#list'),b=map.getBounds(),n=++reqN,tr=S.tab==='trails',[a,z]=lenRange();
  const base={x1:b.getWest(),y1:b.getSouth(),x2:b.getEast(),y2:b.getNorth(),q:S.q,coll:S.coll,lim:30,off:S.off};
  let r;try{r=tr?await api('explore',{...base,diff:[...S.diff].join(','),minkm:a,maxkm:z,mingain:S.gain||0,named_only:S.named,sort:S.sort}):await api('explore_places',{...base,kinds:[...S.kinds].join(','),sort:S.psort})}
  catch(e){L.textContent='';L.append(el('div','empty','Could not reach the trail database.'));return}
  if(n!==reqN)return;
  if(reset){L.textContent='';const h=el('div','head');h.append(el('h2',null,(S.coll||'Trails and places')===S.coll?(tr?'Trails in '+S.coll:'Peaks and places in '+S.coll):(tr?'Trails in this map area':'Peaks and places in this map area')),
      el('p',null,tr?`${fmt(r.total)} trails · ${fmt(r.km)} km in view`:`${fmt(r.total)} places in view`));L.append(h,el('div','grid'));$('#panel').scrollTop=0}
  const g=$('.grid',L);$('.more',L)?.remove();
  if(!r.items.length&&reset){L.append(el('div','empty','Nothing here matches. Zoom out, move the map or clear a filter.'));return}
  r.items.forEach(c=>g.append(tr?tcard(c):pcard(c)));
  if(S.off+r.items.length<r.total){const m=el('button','pill more','Show more');m.onclick=()=>{S.off+=30;load(false)};L.append(m)}}

/* ---------- detail pages ---------- */
function stat(v,l){const d=el('div');d.append(el('strong',null,v),el('span',null,l));return d}
function gpx(name,geom){const x='<?xml version="1.0"?>\n<gpx version="1.1" creator="bro-knows-a-trail" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>'+name.replace(/[<&>]/g,'')+'</name>'+geom.coordinates.map(p=>'<trkseg>'+p.map(c=>`<trkpt lat="${c[1]}" lon="${c[0]}"/>`).join('')+'</trkseg>').join('')+'</trk></gpx>';
  const a=el('a');a.href=URL.createObjectURL(new Blob([x],{type:'application/gpx+xml'}));a.download=name.replace(/[^\w]+/g,'-').toLowerCase()+'.gpx';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
function chart(prof,color){const W=640,H=190,P={l:44,r:8,t:14,b:24},box=el('div','chart'),tip=el('div','tip','Move over the chart'),svg=sv('svg',{viewBox:`0 0 ${W} ${H}`});
  const D=prof[prof.length-1][0]||1,es=prof.map(p=>p[1]);let lo=Math.min(...es),hi=Math.max(...es);if(hi-lo<40){const m=(hi+lo)/2;lo=m-20;hi=m+20}const padE=(hi-lo)*.08;lo-=padE;hi+=padE;
  const X=d=>P.l+d/D*(W-P.l-P.r),Y=e=>P.t+(1-(e-lo)/(hi-lo))*(H-P.t-P.b);
  for(let i=0;i<=3;i++){const e=lo+(hi-lo)*i/3;svg.append(sv('line',{x1:P.l,x2:W-P.r,y1:Y(e),y2:Y(e),stroke:'#e3e7e1'}));const t=sv('text',{x:P.l-6,y:Y(e)+4,'text-anchor':'end','font-size':11,fill:'#5d6b60'});t.textContent=fmt(Math.round(e/10)*10);svg.append(t)}
  for(let i=0;i<=4;i++){const d=D*i/4,t=sv('text',{x:X(d),y:H-6,'text-anchor':i===0?'start':i===4?'end':'middle','font-size':11,fill:'#5d6b60'});t.textContent=d.toFixed(D<5?1:0)+' km';svg.append(t)}
  const pts=prof.map(p=>X(p[0]).toFixed(1)+','+Y(p[1]).toFixed(1)).join(' ');
  svg.append(sv('polygon',{points:`${P.l},${H-P.b} ${pts} ${W-P.r},${H-P.b}`,fill:color,opacity:.16}),sv('polyline',{points:pts,fill:'none',stroke:color,'stroke-width':2.4,'stroke-linejoin':'round'}));
  const cur=sv('line',{y1:P.t,y2:H-P.b,stroke:'#142016','stroke-width':1,visibility:'hidden'}),dot=sv('circle',{r:4.5,fill:'#fff',stroke:color,'stroke-width':2.5,visibility:'hidden'});svg.append(cur,dot);
  const mv=e=>{const r=svg.getBoundingClientRect(),d=Math.max(0,Math.min(D,((e.clientX-r.left)/r.width*W-P.l)/(W-P.l-P.r)*D));let p=prof[0];for(const q of prof)if(Math.abs(q[0]-d)<Math.abs(p[0]-d))p=q;
    cur.setAttribute('x1',X(p[0]));cur.setAttribute('x2',X(p[0]));cur.setAttribute('visibility','visible');dot.setAttribute('cx',X(p[0]));dot.setAttribute('cy',Y(p[1]));dot.setAttribute('visibility','visible');
    tip.textContent=p[0].toFixed(1)+' km · '+fmt(p[1])+' m';if(!hoverMk)hoverMk=new maplibregl.Marker({element:el('div','mk h')}).setLngLat([p[2],p[3]]).addTo(map);else hoverMk.setLngLat([p[2],p[3]])};
  svg.addEventListener('pointermove',mv);svg.addEventListener('pointerleave',()=>{cur.setAttribute('visibility','hidden');dot.setAttribute('visibility','hidden');tip.textContent='Move over the chart';if(hoverMk){hoverMk.remove();hoverMk=null}});
  box.append(tip,svg);return box}
function poi(p){const d=el('div','poi'),k=KI[p.kind]||KI.place,w=el('div');w.append(el('b',null,p.name||'Unnamed'),el('small',null,[k[1],p.ele!=null?fmt(p.ele)+' m':'',p.dist_km!=null?p.dist_km+' km away':''].filter(Boolean).join(' · ')));d.append(el('div','ic',k[0]),w);d.onclick=()=>location.hash='p/'+p.id;return d}
function hero(svg,title,crumb,badge){const h=el('div','hero'),b=el('button','back','← Back to results'),t=el('div','t');b.onclick=()=>location.hash='';h.append(svg,b);if(badge){const s=el('span','badge '+badge,badge);s.style.position='static';t.append(s)}
  t.append(el('h1',null,title),el('div','crumb',crumb));h.append(t);return h}
function show(node){S.view='detail';$('#list').hidden=true;const D=$('#detail');D.hidden=false;D.textContent='';D.append(node);$('#panel').scrollTop=0}
async function openTrail(id){let r;try{r=await api('trail',{tid:id})}catch(e){location.hash='';return}if(!r){location.hash='';return}
  const c=r.card,col=DC[c.difficulty]||DC.Easy,f=document.createDocumentFragment(),name=c.name||'Unnamed trail';
  f.append(hero(thumb(c.bbox,r.geom.coordinates,col,960,412),name,[c.region,c.collection,c.country].filter((v,i,a)=>v&&a.indexOf(v)===i).join(' · '),c.difficulty));
  const B=el('div','dbody'),st=el('div','stats');st.append(stat(c.km+' km','Length'),stat(c.gain!=null?fmt(c.gain)+' m':'–','Elevation gain'),stat(c.max_ele!=null?fmt(c.max_ele)+' m':'–','Highest point'),stat(hrs(c.hours)||'–','Est. walking time'));B.append(st);
  const A=el('div','acts'),g=el('a','btn pri','Directions to start');g.href=`https://www.google.com/maps/dir/?api=1&destination=${r.start[1]},${r.start[0]}`;g.target='_blank';g.rel='noopener';
  const x=el('button','btn','Download GPX');x.onclick=()=>gpx(name,r.geom);const s=el('button','btn','Copy link');s.onclick=()=>{navigator.clipboard?.writeText(location.href);s.textContent='Link copied'};
  const z=el('button','btn','Zoom to trail');z.onclick=()=>map.fitBounds([[c.bbox[0],c.bbox[1]],[c.bbox[2],c.bbox[3]]],{padding:pad(),maxZoom:15});A.append(g,x,z,s);B.append(A);
  B.append(el('p','desc',`${c.route_type} · ${c.difficulty}. ${r.description||''}`));
  if(r.profile&&r.profile.length>2){B.append(el('h4',null,'Elevation'),chart(r.profile,col),el('div','note',`Low ${fmt(r.min_ele)} m · High ${fmt(c.max_ele)} m. Heights come from a 60 m terrain grid, so the climb figure is approximate.`))}
  if(r.places.length){B.append(el('h4',null,'On and near this trail'));const p=el('div','pois');r.places.forEach(q=>p.append(poi(q)));B.append(p)}
  if(r.nearby.length){B.append(el('h4',null,'Nearby trails'));const n=el('div','grid tight');r.nearby.forEach(q=>n.append(tcard(q)));B.append(n)}
  B.append(el('div','note','Route data from OpenStreetMap contributors. Not checked on the ground: confirm access, permits and conditions before you go.'));f.append(B);show(f);
  clearSel();map.getSource('sel').setData({type:'Feature',properties:{color:col},geometry:r.geom});const P=r.geom.coordinates;
  if(P.length===1){mk('s',P[0][0]);mk('e',P[0][P[0].length-1])}
  map.fitBounds([[c.bbox[0],c.bbox[1]],[c.bbox[2],c.bbox[3]]],{padding:pad(),maxZoom:15,duration:900})}
async function openPlace(id){let r;try{r=await api('place',{pid:id})}catch(e){location.hash='';return}if(!r){location.hash='';return}
  const p=r.card,k=KI[p.kind]||KI.place,f=document.createDocumentFragment(),col=p.kind==='water'?'#2b8fd6':p.kind==='fort'?'#b5432c':'#1e5631';
  f.append(hero(thumb([p.x,p.y,p.x,p.y],[],col,960,412,true),p.name||'Unnamed',[p.region,p.collection,p.country].filter((v,i,a)=>v&&a.indexOf(v)===i).join(' · ')));
  const B=el('div','dbody'),st=el('div','stats');st.append(stat(p.ele!=null?fmt(p.ele)+' m':'–','Elevation'),stat(k[1],'Type'),stat(r.nearby.length+'','Trails nearby'),stat(p.y.toFixed(4)+', '+p.x.toFixed(4),'Lat, long'));st.lastChild.firstChild.style.fontSize='.95em';B.append(st);
  const A=el('div','acts'),g=el('a','btn pri','Directions');g.href=`https://www.google.com/maps/dir/?api=1&destination=${p.y},${p.x}`;g.target='_blank';g.rel='noopener';
  const e=el('a','btn','Open in Google Earth');e.href=`https://earth.google.com/web/@${p.y},${p.x},${p.ele||0}a,3000d,35y,0h,60t,0r`;e.target='_blank';e.rel='noopener';A.append(g,e);B.append(A);
  if(r.description)B.append(el('p','desc',r.description));
  if(r.nearby.length){B.append(el('h4',null,'Trails nearby'));const n=el('div','grid tight');r.nearby.forEach(q=>n.append(tcard(q)));B.append(n)}
  if(r.places.length){B.append(el('h4',null,'Other places nearby'));const n=el('div','pois');r.places.forEach(q=>n.append(poi(q)));B.append(n)}
  f.append(B);show(f);clearSel();selMk.push(new maplibregl.Marker({color:col}).setLngLat([p.x,p.y]).addTo(map));map.flyTo({center:[p.x,p.y],zoom:Math.max(map.getZoom(),12.5),duration:900})}
function route(){const m=location.hash.match(/^#([tp])\/(\d+)/);if(!map.getSource('sel'))return;
  if(m){m[1]==='t'?openTrail(+m[2]):openPlace(+m[2])}else{const was=S.view;S.view='list';$('#detail').hidden=true;$('#list').hidden=false;clearSel();if(was!=='list'||!$('#list').children.length)load(true)}}
addEventListener('hashchange',route);$('#home').onclick=e=>{e.preventDefault();location.hash='';map.flyTo({center:[79.5,22],zoom:4.2})};

/* ---------- search ---------- */
const Q=$('#q'),SG=$('#sug');let sgT,sgN=0;
Q.addEventListener('input',()=>{clearTimeout(sgT);const v=Q.value.trim();if(v.length<2){SG.hidden=true;return}sgT=setTimeout(async()=>{const n=++sgN,r=await api('suggest',{q:v}).catch(()=>[]);if(n!==sgN)return;SG.textContent='';
  for(const s of r){const d=el('div'),e=el('em',s.t,s.t==='area'?'Region':s.t);d.append(e,el('span',null,s.name),el('small',null,[s.meta,s.t==='area'?'':s.collection].filter(Boolean).join(' · ')));
    d.onmousedown=ev=>{ev.preventDefault();SG.hidden=true;Q.blur();if(s.t==='area'){S.coll=s.name;Q.value='';const a=S.areas.find(x=>x.collection===s.name);if(a)map.fitBounds([[a.x1,a.y1],[a.x2,a.y2]],{padding:60,maxZoom:11});location.hash='';drawFilters();mapFilters();load(true)}else location.hash=(s.t==='trail'?'t/':'p/')+s.id};SG.append(d)}
  SG.hidden=!r.length},160)});
Q.addEventListener('keydown',e=>{if(e.key==='Enter'){S.q=Q.value.trim();SG.hidden=true;location.hash='';map.fitBounds([[66,5],[98,37]],{duration:600});drawFilters();setTimeout(()=>load(true),700)}if(e.key==='Escape')SG.hidden=true});
Q.addEventListener('blur',()=>setTimeout(()=>SG.hidden=true,150));

api('areas').then(a=>{S.areas=a.sort((x,y)=>(y.places+y.trails)-(x.places+x.trails));const s=k=>a.reduce((n,r)=>n+Number(r[k]),0),T=$('#totals');
  T.append(el('b',null,fmt(s('trails'))),' trails · ',el('b',null,fmt(s('trail_km'))),' km · ',el('b',null,fmt(s('places'))),' places');drawFilters()});
drawFilters();
