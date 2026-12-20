'use strict';
const $=(s,r=document)=>r.querySelector(s), el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e};
const NS='http://www.w3.org/2000/svg', sv=(t,a)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);return e};
const fmt=n=>Number(n).toLocaleString('en-IN'), DC={Easy:'#5B7F4B',Moderate:'#C9861A',Hard:'#8C2318'};
const hrs=h=>{if(!h)return '';let m=Math.round(h*60);if(m<60)return m+' min';m=Math.round(m/5)*5;return Math.floor(m/60)+' h'+(m%60?' '+m%60+' min':'')};
const api=(fn,p={})=>fetch('api/rpc/'+fn+'?'+new URLSearchParams(p)).then(r=>{if(!r.ok)throw new Error(r.status);return r.json()});
const parts=l=>!l||!l.length?[]:typeof l[0][0]==='number'?[l]:l;
const FK={water:['Water','#2c7fb8'],shelter:['Shelter or hut','#7A5230'],camp:['Campsite','#7A5230'],stay:['Guest house','#7A5230'],food:['Food','#1F6B45'],view:['Viewpoint','#151A16'],shrine:['Temple or shrine','#5C645C'],parking:['Parking or trailhead','#5C645C'],toilet:['Toilets','#5C645C'],sign:['Signpost','#5C645C'],falls:['Waterfall','#2c7fb8'],picnic:['Picnic spot','#5C645C'],ford:['Stream crossing','#2c7fb8']},FKL=['match',['get','kind'],...Object.entries({water:'Water',shelter:'Shelter',camp:'Camp',stay:'Stay',food:'Food',view:'View',shrine:'Shrine',parking:'Parking',toilet:'Toilets',sign:'Signpost',falls:'Waterfall',picnic:'Picnic',ford:'Crossing'}).flat(),''],FKC=['match',['get','kind'],...Object.entries(FK).flatMap(([k,v])=>[k,v[1]]),'#5C645C'];
const FKN={water:['water point','water points'],shelter:['shelter','shelters'],camp:['campsite','campsites'],stay:['guest house','guest houses'],food:['food stop','food stops'],view:['viewpoint','viewpoints'],shrine:['shrine','shrines'],parking:['parking spot','parking spots'],toilet:['toilet','toilets'],sign:['signpost','signposts'],falls:['waterfall','waterfalls'],picnic:['picnic spot','picnic spots'],ford:['stream crossing','stream crossings']};
const KI={'peak / hike':['▲','Peak or hill'],water:['≈','Waterfall or water'],fort:['♜','Fort'],'scouted spot':['★','Scouted spot'],place:['●','Place']};
const BASES={Topo:['https://tile.opentopomap.org/{z}/{x}/{y}.png','© OpenTopoMap (CC-BY-SA), © OpenStreetMap contributors',17],
 Satellite:['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}','Imagery © Esri',17],
 Streets:['https://tile.openstreetmap.org/{z}/{x}/{y}.png','© OpenStreetMap contributors',19]};
const SAVED=new Set(JSON.parse(localStorage.getItem('bkat.saved')||'[]'));
const S={home:true,tab:'trails',diff:new Set(),len:'',gain:'',coll:'',sort:'best',named:false,kinds:new Set(),psort:'highest',q:'',off:0,view:'list',areas:[]};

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
    svg.append(sv('circle',{cx:mx(b[0],z)-L,cy:my(b[1],z)-T,r:6,fill:'#151A16',stroke:'#fff','stroke-width':2.5}),sv('circle',{cx:mx(a[0],z)-L,cy:my(a[1],z)-T,r:6,fill:'#5B7F4B',stroke:'#fff','stroke-width':2.5}))}
  if(pin){svg.append(sv('circle',{cx:W/2,cy:H/2,r:13,fill:color,stroke:'#fff','stroke-width':4}))}
  return svg}
const lazy=new IntersectionObserver(es=>{for(const e of es)if(e.isIntersecting){lazy.unobserve(e.target);e.target._fill()}},{root:$('#panel'),rootMargin:'400px'});

/* ---------- map ---------- */
/* our own base map: cream land, contours, hill shading. One palette per theme. */
const PAL={day:{land:'#ECEEE3',wood:'#CCDCB6',grass:'#DDE6C8',ice:'#FCFAF1',sand:'#E6E3CE',urban:'#E1E1D6',bld:'#D0D0C3',water:'#A9C7CA',waterl:'#86AEB5',road:'#151A16',roadm:'#8B7A62',bound:'#5C645C',cont:'#9C9478',lab:'#151A16',halo:'#ECEEE3',dimlab:'#5C645C',wlab:'#3E6E78',shadow:'#2C3A2E',light:'#FFFFFA',accent:'#5C645C',cas:'#FBFAF5',park:'#5B7F4B',Easy:'#5B7F4B',Moderate:'#C9861A',Hard:'#8C2318',sel:'#151A16'},
 night:{land:'#0E120F',wood:'#14201A',grass:'#121A13',ice:'#262C28',sand:'#181B15',urban:'#171A17',bld:'#222722',water:'#0D2226',waterl:'#1F444C',road:'#D5D8CC',roadm:'#6E776C',bound:'#6E7A6E',cont:'#4C594C',lab:'#F2E9CE',halo:'#0E120F',dimlab:'#A7AEA0',wlab:'#7FB3BD',shadow:'#000000',light:'#4D5F4E',accent:'#000000',cas:'#0E120F',park:'#7FA06C',Easy:'#8DB078',Moderate:'#E3A636',Hard:'#E5604A',sel:'#F2E9CE'}};
let TH=document.documentElement.dataset.theme==='dark'?'night':'day';
const DEMURL='https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png';let demSrc=null;
try{demSrc=new mlcontour.DemSource({url:DEMURL,encoding:'terrarium',maxzoom:13,worker:true,cacheSize:120,timeoutMs:15000});demSrc.setupMaplibre(maplibregl)}catch(e){demSrc=null}
function baseLayers(P){const z=(a,b,c,d)=>['interpolate',['linear'],['zoom'],a,b,c,d],ex=(a,b,c,d)=>['interpolate',['exponential',1.5],['zoom'],a,b,c,d],o='omt',rc={'line-cap':'round','line-join':'round'},cls=(...c)=>['in',['get','class'],['literal',c]];
  const L=[{id:'v_bg',type:'background',paint:{'background-color':P.land}},
   {id:'v_wood',type:'fill',source:o,'source-layer':'landcover',filter:cls('wood'),paint:{'fill-color':P.wood,'fill-opacity':z(4,.5,12,.85)}},
   {id:'v_grass',type:'fill',source:o,'source-layer':'landcover',filter:cls('grass'),paint:{'fill-color':P.grass,'fill-opacity':.7}},
   {id:'v_sand',type:'fill',source:o,'source-layer':'landcover',filter:cls('sand'),paint:{'fill-color':P.sand,'fill-opacity':.8}},
   {id:'v_ice',type:'fill',source:o,'source-layer':'landcover',filter:cls('ice'),paint:{'fill-color':P.ice}},
   {id:'v_urban',type:'fill',source:o,'source-layer':'landuse',filter:cls('residential','commercial','industrial'),paint:{'fill-color':P.urban,'fill-opacity':z(8,.9,14,.5)}},
   {id:'v_park',type:'fill',source:o,'source-layer':'park',paint:{'fill-color':P.park,'fill-opacity':.07}},
   {id:'hill',type:'hillshade',source:'dem',paint:{'hillshade-exaggeration':z(4,.25,10,.42,15,.3),'hillshade-shadow-color':P.shadow,'hillshade-highlight-color':P.light,'hillshade-accent-color':P.accent}}];
  if(demSrc)L.push({id:'v_cont',type:'line',source:'cont','source-layer':'contours',paint:{'line-color':P.cont,'line-opacity':['match',['get','level'],1,.6,.32],'line-width':['match',['get','level'],1,1.1,.6]}},
   {id:'v_contl',type:'symbol',source:'cont','source-layer':'contours',filter:['>',['get','level'],0],layout:{'symbol-placement':'line','text-field':['concat',['number-format',['get','ele'],{}],' m'],'text-font':['Noto Sans Regular'],'text-size':10,'symbol-spacing':420},paint:{'text-color':P.cont,'text-halo-color':P.halo,'text-halo-width':1.4}});
  L.push({id:'v_parkl',type:'line',source:o,'source-layer':'park',minzoom:7,paint:{'line-color':P.park,'line-opacity':.45,'line-width':1.2,'line-dasharray':[3,2]}},
   {id:'v_water',type:'fill',source:o,'source-layer':'water',paint:{'fill-color':P.water}},
   {id:'v_river',type:'line',source:o,'source-layer':'waterway',layout:rc,paint:{'line-color':P.waterl,'line-width':ex(6,.5,16,6),'line-opacity':.9}},
   {id:'v_bld',type:'fill',source:o,'source-layer':'building',minzoom:14,paint:{'fill-color':P.bld,'fill-opacity':.7}},
   {id:'v_state',type:'line',source:o,'source-layer':'boundary',filter:['all',['==',['get','admin_level'],4],['!=',['get','maritime'],1]],paint:{'line-color':P.bound,'line-opacity':.35,'line-width':z(4,.5,10,1.4),'line-dasharray':[4,3]}},
   {id:'v_rail',type:'line',source:o,'source-layer':'transportation',minzoom:9,filter:cls('rail'),paint:{'line-color':P.roadm,'line-opacity':.6,'line-width':1,'line-dasharray':[5,3]}},
   {id:'v_path',type:'line',source:o,'source-layer':'transportation',minzoom:13,filter:cls('path','track'),paint:{'line-color':P.roadm,'line-opacity':.55,'line-width':.9,'line-dasharray':[2,2]}},
   {id:'v_rdmin',type:'line',source:o,'source-layer':'transportation',minzoom:11,filter:cls('minor','service'),layout:rc,paint:{'line-color':P.road,'line-opacity':.16,'line-width':ex(11,.5,17,6)}},
   {id:'v_rdmid',type:'line',source:o,'source-layer':'transportation',minzoom:8,filter:cls('secondary','tertiary'),layout:rc,paint:{'line-color':P.road,'line-opacity':.28,'line-width':ex(8,.5,17,9)}},
   {id:'v_rdmaj',type:'line',source:o,'source-layer':'transportation',minzoom:5,filter:cls('motorway','trunk','primary'),layout:rc,paint:{'line-color':P.road,'line-opacity':z(5,.25,10,.45),'line-width':ex(5,.5,17,12)}},
   {id:'v_wname',type:'symbol',source:o,'source-layer':'water_name',layout:{'text-field':['coalesce',['get','name:en'],['get','name']],'text-font':['Noto Sans Italic'],'text-size':z(4,11,12,14),'text-letter-spacing':.1,'text-max-width':6},paint:{'text-color':P.wlab,'text-halo-color':P.halo,'text-halo-width':1.2}},
   {id:'v_peak',type:'symbol',source:o,'source-layer':'mountain_peak',minzoom:9,filter:['has','name'],layout:{'text-field':['case',['has','ele'],['concat',['coalesce',['get','name:en'],['get','name']],'\n',['number-format',['get','ele'],{}],' m'],['coalesce',['get','name:en'],['get','name']]],'text-font':['Noto Sans Italic'],'text-size':11,'text-max-width':7},paint:{'text-color':P.dimlab,'text-halo-color':P.halo,'text-halo-width':1.4}},
   {id:'v_vill',type:'symbol',source:o,'source-layer':'place',minzoom:10,filter:cls('village','suburb','hamlet'),layout:{'text-field':['coalesce',['get','name:en'],['get','name']],'text-font':['Noto Sans Regular'],'text-size':z(10,10.5,15,13),'text-max-width':7},paint:{'text-color':P.dimlab,'text-halo-color':P.halo,'text-halo-width':1.5}},
   {id:'v_town',type:'symbol',source:o,'source-layer':'place',minzoom:6,filter:cls('town'),layout:{'text-field':['coalesce',['get','name:en'],['get','name']],'text-font':['Noto Sans Regular'],'text-size':z(6,10.5,14,15),'text-max-width':7},paint:{'text-color':P.lab,'text-halo-color':P.halo,'text-halo-width':1.6}},
   {id:'v_city',type:'symbol',source:o,'source-layer':'place',minzoom:4,filter:cls('city'),layout:{'text-field':['coalesce',['get','name:en'],['get','name']],'text-font':['Noto Sans Bold'],'text-size':z(4,11,12,18),'text-max-width':7},paint:{'text-color':P.lab,'text-halo-color':P.halo,'text-halo-width':1.8}},
   {id:'v_statel',type:'symbol',source:o,'source-layer':'place',minzoom:4,maxzoom:8,filter:cls('state'),layout:{'text-field':['coalesce',['get','name:en'],['get','name']],'text-font':['Noto Sans Bold'],'text-size':z(4,10,8,14),'text-transform':'uppercase','text-letter-spacing':.18,'text-max-width':8},paint:{'text-color':P.dimlab,'text-halo-color':P.halo,'text-halo-width':1.5}});
  return L}
const style={version:8,glyphs:'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',sources:{omt:{type:'vector',url:'https://tiles.openfreemap.org/planet',attribution:'© <a href="https://openfreemap.org">OpenFreeMap</a> © <a href="https://www.openmaptiles.org/">OpenMapTiles</a> © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'},
  dem:{type:'raster-dem',tiles:[demSrc?demSrc.sharedDemProtocolUrl:DEMURL],encoding:'terrarium',tileSize:256,maxzoom:13,attribution:'Elevation: Mapzen / AWS Open Data'}},layers:baseLayers(PAL[TH])};
if(demSrc)style.sources.cont={type:'vector',tiles:[demSrc.contourProtocolUrl({thresholds:{9:[500,2000],10:[200,1000],11:[100,500],12:[100,500],13:[50,200],14:[20,100]},elevationKey:'ele',levelKey:'level',contourLayer:'contours',overzoom:1})],maxzoom:15};
const VL=style.layers.map(l=>l.id);let BASE='Map';
for(const [k,[u,a,mz]] of Object.entries(BASES)){style.sources['b_'+k]={type:'raster',tiles:[u],tileSize:256,attribution:a,maxzoom:mz};
  style.layers.push({id:'b_'+k,type:'raster',source:'b_'+k,layout:{visibility:'none'}})}
function setBase(k){BASE=k;for(const id of VL)if(id!=='hill')map.setLayoutProperty(id,'visibility',k==='Map'?'visible':'none');map.setLayoutProperty('hill','visibility',k==='Map'||is3d?'visible':'none');for(const j of Object.keys(BASES))map.setLayoutProperty('b_'+j,'visibility',j===k?'visible':'none')}
/* repaint the map for the current theme without reloading the style */
function mapTheme(){const P=PAL[TH];for(const l of baseLayers(P))for(const [p,v] of Object.entries(l.paint||{}))map.setPaintProperty(l.id,p,v);
  if(!map.getLayer('tr'))return;for(const l of ['trm-case','tr-case','hl-c','sel-c'])map.setPaintProperty(l,'line-color',P.cas);for(const l of ['tr','trm'])map.setPaintProperty(l,'line-color',dcolOf(P));
  map.setPaintProperty('hl','line-color',P.sel);map.setPaintProperty('sel','line-color',['coalesce',['get','color'],P.sel]);
  for(const l of ['tr-lab','ft-lab','pl-lab']){map.setPaintProperty(l,'text-color',P.lab);map.setPaintProperty(l,'text-halo-color',P.halo)}
  map.setPaintProperty('pk-f','fill-color',P.park);map.setPaintProperty('pk-l','line-color',P.park);map.setPaintProperty('pk-lab','text-color',P.park);map.setPaintProperty('pk-lab','text-halo-color',P.halo);
  for(const l of ['pl','ft'])map.setPaintProperty(l,'circle-stroke-color',P.cas);
  map.setPaintProperty('pl','circle-color',['match',['get','kind'],'water','#2b8fd6','fort',TH==='night'?'#C08A5A':'#7A5230','scouted spot',TH==='night'?'#3FA56B':'#1F6B45',P.sel])}
function setTheme(t,save){document.documentElement.dataset.theme=t;TH=t==='dark'?'night':'day';const P=PAL[TH];Object.assign(DC,{Easy:P.Easy,Moderate:P.Moderate,Hard:P.Hard});
  const b=$('#th-btn');b.setAttribute('aria-pressed',t==='dark');b.setAttribute('aria-label',t==='dark'?'Switch to day mode':'Switch to night mode');b.title=b.getAttribute('aria-label');
  if(save)try{localStorage.setItem('bkat.theme',t)}catch(e){}}
const dcolOf=P=>['match',['get','difficulty'],'Moderate',P.Moderate,'Hard',P.Hard,P.Easy];
setTheme(TH==='night'?'dark':'light');
const map=new maplibregl.Map({container:'map',style,center:[79.5,22],zoom:4.2,maxZoom:18,maxPitch:75,pixelRatio:Math.min(window.devicePixelRatio||1,2),attributionControl:{compact:true}});
map.addControl(new maplibregl.NavigationControl({visualizePitch:true}),'top-right');map.addControl(new maplibregl.GeolocateControl({}),'top-right');map.addControl(new maplibregl.ScaleControl(),'bottom-right');
const TL=['tr-case','tr','tr-lab'],PL=['pl','pl-lab'];let hoverMk=null,selMk=[];
map.on('load',()=>{
  map.addSource('trails',{type:'vector',tiles:[location.origin+location.pathname.replace(/[^/]*$/,'')+'tiles/public.trails_hi/{z}/{x}/{y}.pbf'],minzoom:9,maxzoom:14});
  map.addSource('trmaj',{type:'vector',tiles:[location.origin+location.pathname.replace(/[^/]*$/,'')+'tiles/public.trails_lo/{z}/{x}/{y}.pbf'],minzoom:3,maxzoom:8});
  map.addSource('places',{type:'vector',tiles:[location.origin+location.pathname.replace(/[^/]*$/,'')+'tiles/public.places/{z}/{x}/{y}.pbf?properties=id,name,kind,ele_m,collection'],minzoom:3,maxzoom:14});
  map.addSource('hl',{type:'geojson',data:{type:'FeatureCollection',features:[]}});map.addSource('sel',{type:'geojson',data:{type:'FeatureCollection',features:[]}});
  const lw=(a,b,c)=>['interpolate',['linear'],['zoom'],4,a,10,b,15,c],dcol=dcolOf(PAL[TH]),PP=PAL[TH],rnd={'line-cap':'round','line-join':'round'};
  map.addSource('parks',{type:'vector',tiles:[location.origin+location.pathname.replace(/[^/]*$/,'')+'tiles/public.parks/{z}/{x}/{y}.pbf?properties=id,name,kind,area_km2'],minzoom:4,maxzoom:11});
  map.addLayer({id:'pk-f',type:'fill',source:'parks','source-layer':'public.parks',paint:{'fill-color':PP.park,'fill-opacity':['interpolate',['linear'],['zoom'],4,.2,9,.13,13,.07]}});
  map.addLayer({id:'pk-l',type:'line',source:'parks','source-layer':'public.parks',minzoom:6,paint:{'line-color':PP.park,'line-opacity':.7,'line-width':['interpolate',['linear'],['zoom'],6,.8,12,1.8],'line-dasharray':[3,2]}});
  map.addLayer({id:'trm-case',type:'line',source:'trmaj','source-layer':'public.trails_major',maxzoom:9,layout:rnd,paint:{'line-color':'#fff','line-width':lw(2,4.6,8),'line-opacity':.85}});
  map.addLayer({id:'trm',type:'line',source:'trmaj','source-layer':'public.trails_major',maxzoom:9,layout:rnd,paint:{'line-color':dcol,'line-width':lw(1,2.6,4.6)}});
  map.addLayer({id:'tr-case',type:'line',minzoom:9,source:'trails','source-layer':'public.trails',layout:rnd,paint:{'line-color':'#fff','line-width':lw(2,4.6,8),'line-opacity':.85}});
  map.addLayer({id:'tr',type:'line',minzoom:9,source:'trails','source-layer':'public.trails',layout:rnd,paint:{'line-color':dcol,'line-width':lw(1,2.6,4.6)}});
  map.addLayer({id:'pl',type:'circle',source:'places','source-layer':'public.places',minzoom:6,paint:{'circle-color':['match',['get','kind'],'water','#2b8fd6','fort','#7A5230','scouted spot','#1F6B45','#151A16'],
    'circle-radius':['interpolate',['linear'],['zoom'],4,1.5,8,3,12,5.5,16,8],'circle-stroke-color':'#fff','circle-stroke-width':['interpolate',['linear'],['zoom'],4,.4,10,1.6]}});
  map.addLayer({id:'hl-c',type:'line',source:'hl',layout:rnd,paint:{'line-color':'#fff','line-width':9}});map.addLayer({id:'hl',type:'line',source:'hl',layout:rnd,paint:{'line-color':'#151A16','line-width':5}});
  map.addLayer({id:'sel-c',type:'line',source:'sel',layout:rnd,paint:{'line-color':'#fff','line-width':10}});map.addLayer({id:'sel',type:'line',source:'sel',layout:rnd,paint:{'line-color':['coalesce',['get','color'],'#151A16'],'line-width':5.5}});
  const txt={'text-color':PP.lab,'text-halo-color':PP.halo,'text-halo-width':2};
  map.addLayer({id:'tr-lab',type:'symbol',source:'trails','source-layer':'public.trails',minzoom:11,filter:['==',['get','named'],true],layout:{'symbol-placement':'line','text-field':['get','name'],'text-font':['Noto Sans Bold'],'text-size':['interpolate',['linear'],['zoom'],11,11,16,16]},paint:txt});
  map.addSource('feat',{type:'vector',tiles:[location.origin+location.pathname.replace(/[^/]*$/,'')+'tiles/public.features/{z}/{x}/{y}.pbf?properties=id,name,kind,ele_m,note'],minzoom:11,maxzoom:14});
  map.addLayer({id:'ft',type:'circle',source:'feat','source-layer':'public.features',minzoom:12,paint:{'circle-color':FKC,'circle-radius':['interpolate',['linear'],['zoom'],12,2.5,15,5.5],'circle-stroke-color':'#F2E9CE','circle-stroke-width':1.5}});
  map.addLayer({id:'ft-lab',type:'symbol',source:'feat','source-layer':'public.features',minzoom:14,layout:{'text-field':['case',['has','name'],['concat',FKL,': ',['get','name']],FKL],'text-font':['Noto Sans Bold'],'text-size':11,'text-offset':[0,.7],'text-anchor':'top','text-max-width':8,'text-optional':true},paint:{'text-color':FKC,'text-halo-color':'#F2E9CE','text-halo-width':1.6}});
  map.addLayer({id:'pl-lab',type:'symbol',source:'places','source-layer':'public.places',minzoom:10,layout:{'text-field':['get','name'],'text-font':['Noto Sans Bold'],'text-size':['interpolate',['linear'],['zoom'],10,11,15,16],'text-offset':[0,.8],'text-anchor':'top','text-max-width':9},paint:txt});
  map.addLayer({id:'pk-lab',type:'symbol',source:'parks','source-layer':'public.parks',minzoom:7.5,filter:['>',['get','area_km2'],8],layout:{'text-field':['get','name'],'text-font':['Noto Sans Italic'],'text-size':['interpolate',['linear'],['zoom'],7.5,10.5,12,14],'text-max-width':8,'text-letter-spacing':.04,'symbol-placement':'point'},paint:{'text-color':PP.park,'text-halo-color':PP.halo,'text-halo-width':1.6}},'tr-lab');
  map.on('click','ft',e=>{const p=e.features[0].properties;e.originalEvent.stopPropagation();featPop(e.features[0].geometry.coordinates,p)});
  for(const l of ['pl','tr','trm','ft']){map.on('mouseenter',l,()=>map.getCanvas().style.cursor='pointer');map.on('mouseleave',l,()=>map.getCanvas().style.cursor='')}
  map.on('click',e=>{if(e.originalEvent.cancelBubble)return;const b=[[e.point.x-7,e.point.y-7],[e.point.x+7,e.point.y+7]];const f=map.queryRenderedFeatures(b,{layers:S.tab==='places'?['pl','tr','trm']:['tr','trm','pl']})[0];
    if(f){location.hash=(f.layer.id!=='pl'?'t/':'p/')+(f.id??f.properties.id);return}
    const pk=map.queryRenderedFeatures(e.point,{layers:['pk-f']}).sort((x,y)=>(x.properties.area_km2||0)-(y.properties.area_km2||0))[0];if(pk)parkPop(e.lngLat,{...pk.properties,id:pk.id??pk.properties.id})});
  mapTheme();$('#th-btn').onclick=()=>{setTheme(TH==='night'?'light':'dark',true);mapTheme();if(S.view==='list'||S.view==='detail')route(true)};
  mapTheme();mapFilters();applyTab();if(S.areas.length){regionMarkers();route()}
});
let mvT;map.on('moveend',e=>{clearTimeout(mvT);mvT=setTimeout(()=>{if(S.home&&e.originalEvent&&map.getZoom()>=6.5&&S.view==='home'){S.home=false;route()}else if(S.view==='list'&&S.tab!=='saved')load(true)},250)});
map.on('zoom',()=>document.body.classList.toggle('lowz',map.getZoom()<6.2));
function lenRange(){return {'':[0,1e9],s:[0,2],m:[2,6],l:[6,15],xl:[15,1e9]}[S.len]}
function mapFilters(){if(!map.getLayer('tr'))return;const t=['all'],p=['all'],[a,b]=lenRange();
  if(S.coll){t.push(['==',['get','collection'],S.coll]);p.push(['==',['get','collection'],S.coll])}
  if(S.diff.size)t.push(['in',['get','difficulty'],['literal',[...S.diff]]]);if(S.len)t.push(['all',['>=',['get','length_km'],a],['<=',['get','length_km'],b]]);
  if(S.gain)t.push(['>=',['coalesce',['get','gain_m'],0],+S.gain]);if(S.named)t.push(['==',['get','named'],true]);
  if(S.kinds.size)p.push(['in',['get','kind'],['literal',[...S.kinds]]]);
  for(const l of ['tr-case','tr','trm-case','trm'])map.setFilter(l,t);map.setFilter('tr-lab',['all',t,['==',['get','named'],true]]);PL.forEach(l=>map.setFilter(l,p))}
function applyTab(){if(!map.getLayer('tr'))return;const tr=S.tab==='trails';
  map.setPaintProperty('pl','circle-opacity',tr?.55:1);map.setPaintProperty('pl','circle-stroke-opacity',tr?.6:1);for(const l of ['tr','trm'])map.setPaintProperty(l,'line-opacity',tr?1:.45);for(const l of ['tr-case','trm-case'])map.setPaintProperty(l,'line-opacity',tr?.85:.3);
  map.setLayoutProperty('pl-lab','visibility',tr?'none':'visible')}
const bd=$('#bases');for(const k of ['Map',...Object.keys(BASES)]){const b=el('button',k==='Map'?'on':'',k);b.onclick=()=>{setBase(k);[...bd.children].forEach(c=>c.classList.toggle('on',c===b))};bd.append(b)}
let is3d=false;$('#b3d').onclick=e=>{is3d=!is3d;e.currentTarget.setAttribute('aria-pressed',is3d);map.setTerrain(is3d?{source:'dem',exaggeration:1.5}:null);map.setLayoutProperty('hill','visibility',is3d||BASE==='Map'?'visible':'none');map.easeTo({pitch:is3d?62:0,duration:800})};
/* ---------- 3D view and a one-shot fly-along, both started by the visitor ---------- */
let fly=null;const brg=(a,b)=>{const r=Math.PI/180,y=Math.sin((b[0]-a[0])*r)*Math.cos(b[1]*r),x=Math.cos(a[1]*r)*Math.sin(b[1]*r)-Math.sin(a[1]*r)*Math.cos(b[1]*r)*Math.cos((b[0]-a[0])*r);return Math.atan2(y,x)/r};
function set3d(on){if(is3d!==on)$('#b3d').click()}
function stopFly(){if(!fly)return;cancelAnimationFrame(fly.raf);fly.off();fly.btn.textContent='Fly the route';fly.btn.setAttribute('aria-pressed','false');fly=null}
function view3d(prof,bbox){stopFly();set3d(true);const ax=brg([prof[0][2],prof[0][3]],[prof[prof.length-1][2],prof[prof.length-1][3]]),h=prof.length>>1,lo=prof.slice(0,h).reduce((s,p)=>s+(p[1]||0),0)/h,hi=prof.slice(h).reduce((s,p)=>s+(p[1]||0),0)/(prof.length-h),b=isFinite(ax)?ax+(hi>=lo?-55:125):0,
    c=map.cameraForBounds([[bbox[0],bbox[1]],[bbox[2],bbox[3]]],{padding:{top:80,bottom:60,left:50,right:50},bearing:b,maxZoom:15});
  map.easeTo({center:c.center,zoom:Math.max(8,c.zoom-.1),pitch:56,bearing:b,duration:matchMedia('(prefers-reduced-motion: reduce)').matches?0:1600})}
/* fly-through: the camera follows a smoothed copy of the route (no zigzag on switchbacks), turns and climbs through
   time-based low-pass filters, and eases in and out. Ground height comes from the profile so the camera never sinks into a ridge. */
function flyRoute(prof,bbox,btn){if(fly){stopFly();return}if(matchMedia('(prefers-reduced-motion: reduce)').matches){view3d(prof,bbox);return}
  set3d(true);const D=prof[prof.length-1][0]||.1,dur=Math.min(100000,Math.max(26000,D*3600)),win=Math.max(.15,Math.min(1.6,D*.03)),look=Math.max(.4,Math.min(3,D*.06)),zoom=Math.max(12.4,Math.min(14.6,15-Math.log2(Math.max(D,2)/2)*.5)),EX=1.5;let i=0;
  const seg=d=>{d=Math.max(0,Math.min(D,d));while(i<prof.length-2&&prof[i+1][0]<d)i++;while(i>0&&prof[i][0]>d)i--;const a=prof[i],b=prof[i+1]||a,f=b[0]>a[0]?Math.min(1,Math.max(0,(d-a[0])/(b[0]-a[0]))):0;return [a[2]+(b[2]-a[2])*f,a[3]+(b[3]-a[3])*f,(a[1]||0)+((b[1]||0)-(a[1]||0))*f]},
    at=d=>seg(d),sm=d=>{let x=0,y=0,z=0;for(let k=-4;k<=4;k++){const p=seg(d+k*win/4);x+=p[0];y+=p[1];z+=p[2]}return [x/9,y/9,z/9]},
    ease=t=>t<.5?2*t*t:1-Math.pow(-2*t+2,2)/2,setEl=e=>{try{map.transform.elevation=e}catch(_){}};
  const s0=sm(0);let cur=brg(s0,sm(look)),ele=s0[2]*EX,cx=s0[0],cy=s0[1],t0=null,last=null;if(!isFinite(cur))cur=0;const quit=()=>stopFly(),cv=map.getCanvas(),ev=['mousedown','touchstart','wheel'];ev.forEach(e=>cv.addEventListener(e,quit,{passive:true}));
  fly={btn,raf:0,off:()=>ev.forEach(e=>cv.removeEventListener(e,quit))};btn.textContent='Stop the flight';btn.setAttribute('aria-pressed','true');
  if(!hoverMk)hoverMk=new maplibregl.Marker({element:el('div','mk h')}).setLngLat(at(0)).addTo(map);
  map.easeTo({center:[cx,cy],zoom,pitch:62,bearing:cur,duration:1800});
  const step=now=>{if(!fly)return;if(t0==null)t0=now+1850;
    if(now>=t0){const dt=Math.min(.1,(now-(last??now))/1000);last=now;const t=Math.min(1,(now-t0)/dur),d=ease(t)*D,p=sm(d),q=sm(Math.min(D,d+look)),kp=1-Math.exp(-dt/.5),kb=1-Math.exp(-dt/1.6),ke=1-Math.exp(-dt/.7);
      cx+=(p[0]-cx)*kp;cy+=(p[1]-cy)*kp;ele+=(p[2]*EX-ele)*ke;const tb=brg(p,q);if(isFinite(tb)&&d<D-look*.3)cur+=((tb-cur+540)%360-180)*kb;
      setEl(ele);map.jumpTo({center:[cx,cy],bearing:cur,pitch:62,zoom});hoverMk&&hoverMk.setLngLat(at(d));
      if(t>=1){stopFly();return}}
    fly.raf=requestAnimationFrame(step)};fly.raf=requestAnimationFrame(step)}
function clearSel(){stopFly();map.getSource('sel')&&map.getSource('sel').setData({type:'FeatureCollection',features:[]});selMk.forEach(m=>m.remove());selMk=[];if(hoverMk){hoverMk.remove();hoverMk=null}}
function mk(c,ll){const m=new maplibregl.Marker({element:el('div','mk '+c)}).setLngLat(ll).addTo(map);selMk.push(m);return m}
const pad=()=>({top:90,bottom:70,left:70,right:70});

/* ---------- filters ---------- */
function sel(opts,val,on,def=''){const s=el('select','chip'+(val!==def?' on':''));for(const [v,t] of opts){const o=el('option',null,t);o.value=v;s.append(o)}s.value=val;s.onchange=()=>on(s.value);return s}
function drawFilters(){const F=$('#filters');F.textContent='';const go=()=>{S.off=0;drawFilters();mapFilters();load(true)};
  const areas=[['','All regions'],...S.areas.map(a=>[a.collection,a.collection])];
  if(S.tab==='saved'){return}
  F.append(sel(areas,S.coll,v=>{setRegion(v);go()}));
  if(S.tab==='trails'){
    for(const d of ['Easy','Moderate','Hard']){const b=el('button','chip '+d+(S.diff.has(d)?' on':''));const i=el('i');i.style.background=DC[d];b.append(i,d);b.onclick=()=>{S.diff.has(d)?S.diff.delete(d):S.diff.add(d);go()};F.append(b)}
    F.append(sel([['','Any length'],['s','Under 2 km'],['m','2 to 6 km'],['l','6 to 15 km'],['xl','Over 15 km']],S.len,v=>{S.len=v;go()}),
      sel([['','Any climb'],['100','Climb 100 m +'],['300','Climb 300 m +'],['600','Climb 600 m +'],['1000','Climb 1,000 m +']],S.gain,v=>{S.gain=v;go()}));
    const n=el('button','chip'+(S.named?' on':''),'Named trails only');n.onclick=()=>{S.named=!S.named;go()};F.append(n,
      sel([['best','Sort: Best match'],['longest','Sort: Longest'],['shortest','Sort: Shortest'],['climb','Sort: Most climb'],['highest','Sort: Highest point']],S.sort,v=>{S.sort=v;go()},'best'));
  }else{
    for(const [k,t] of [['peak / hike','Peaks & hills'],['water','Waterfalls & water'],['fort','Forts'],['park','City parks & lakes'],['scouted spot','Scouted spots']]){const b=el('button','chip'+(S.kinds.has(k)?' on':''),t);b.onclick=()=>{S.kinds.has(k)?S.kinds.delete(k):S.kinds.add(k);go()};F.append(b)}
    F.append(sel([['highest','Sort: Highest'],['name','Sort: A to Z']],S.psort,v=>{S.psort=v;go()},'highest'))}
  if(S.q){const b=el('button','chip on','“'+S.q+'” ✕');b.onclick=()=>{S.q='';$('#q').value='';go()};F.append(b)}
  if(S.coll||S.diff.size||S.len||S.gain||S.named||S.kinds.size||S.q){const c=el('button','clear','Clear filters');c.onclick=()=>{resetFilters();go()};F.append(c)}}
function setTab(t){S.tab=t;markTabs();S.off=0;applyTab();drawFilters()}
document.querySelectorAll('.tabs button[data-tab]').forEach(b=>b.onclick=()=>goTab(b.dataset.tab));
function goTab(t){S.home=false;setView('list');setTab(t);if(location.hash)location.hash='';else route(true)}
function setRegion(v){S.coll=v;S.home=false;const a=S.areas.find(x=>x.collection===v);if(a)map.fitBounds([[a.x1,a.y1],[a.x2,a.y2]],{padding:60,maxZoom:11,duration:900})}
function saveBtn(id){const b=el('button','save'+(SAVED.has(id)?' on':''));b.setAttribute('aria-label','Save trail');b.setAttribute('aria-pressed',SAVED.has(id));b.append(sv('svg',{viewBox:'0 0 24 24'}));b.firstChild.append(sv('path',{d:'M6 3h12v18l-6-4.5L6 21z','stroke-linejoin':'round'}));
  b.onclick=e=>{e.stopPropagation();SAVED.has(id)?SAVED.delete(id):SAVED.add(id);localStorage.setItem('bkat.saved',JSON.stringify([...SAVED]));offline(id,SAVED.has(id));document.querySelectorAll('.save[data-id="'+id+'"]').forEach(x=>{x.classList.toggle('on',SAVED.has(id));x.setAttribute('aria-pressed',SAVED.has(id))});savedCount()};b.dataset.id=id;return b}
function savedCount(){$('#savedn').textContent=SAVED.size||''}savedCount();
function ms(cls,cap,big,unit){const m=el('div','ms '+cls);m.append(el('i',null,cap),el('b',null,big),el('small',null,unit));return m}

/* ---------- cards ---------- */
function pic(src,alt){const i=el('img','ph');i.src=src.replace('/960px-','/500px-');i.alt='Photo near '+(alt||'this spot');i.loading='lazy';i.onerror=()=>i.remove();return i}
function gallery(B,ph){if(!ph||!ph.length)return;B.append(el('h4',null,'Photos from around here'));const g=el('div','gal');
  for(const p of ph){const f=el('figure'),a=el('a'),i=el('img');a.href=p.page;a.target='_blank';a.rel='noopener';i.src=p.thumb;i.alt=p.title;i.loading='lazy';a.append(i);
    f.append(a,el('figcaption',null,`${p.author}, ${p.license}`));g.append(f)}
  B.append(g,el('div','note','Photos are from Wikimedia Commons, taken near this spot by the people credited and shared under free licences. Click a photo for its source page. They may not show the trail itself.'))}
/* ---------- trail plate: the route shape drawn in our own style, with a mini elevation profile ---------- */
const SPQ=new Map();let spT;function spark(id){return new Promise(res=>{SPQ.set(id,res);clearTimeout(spT);spT=setTimeout(()=>{const q=new Map(SPQ);SPQ.clear();api('sparks',{ids:'{'+[...q.keys()].join(',')+'}'}).then(r=>q.forEach((f,i)=>f(r[i]||null)),()=>q.forEach(f=>f(null)))},40)})}
function plate(c,small){const W=480,H=320,svg=sv('svg',{viewBox:`0 0 ${W} ${H}`,preserveAspectRatio:'xMidYMid slice',class:'plate d-'+(c.difficulty||'Easy')}),ls=parts(c.line),b=c.bbox;
  const k=Math.cos((b[1]+b[3])/2*Math.PI/180),bw=Math.max((b[2]-b[0])*k,1e-5),bh=Math.max(b[3]-b[1],1e-5),ax=small?[40,440,40,280]:[56,424,36,196],s=Math.min((ax[1]-ax[0])/bw,(ax[3]-ax[2])/bh);
  const ox=(ax[0]+ax[1])/2-bw*s/2,oy=(ax[2]+ax[3])/2+bh*s/2,X=x=>ox+(x-b[0])*k*s,Y=y=>oy-(y-b[1])*s;
  for(const p of ls){const d=p.map(q=>X(q[0]).toFixed(1)+','+Y(q[1]).toFixed(1)).join(' ');svg.append(sv('polyline',{points:d,class:'pc'}),sv('polyline',{points:d,class:'pr'}))}
  if(ls.length===1&&ls[0].length>1){const a=ls[0][0],z=ls[0][ls[0].length-1];svg.append(sv('circle',{cx:X(z[0]),cy:Y(z[1]),r:small?11:6.5,class:'pe'}),sv('circle',{cx:X(a[0]),cy:Y(a[1]),r:small?11:6.5,class:'ps'}))}
  if(!small)spark(c.id).then(e=>{if(!e||e.length<4)return;const lo=Math.min(...e),hi=Math.max(...e),r=Math.max(hi-lo,30),x0=118,x1=W,y0=312,h=Math.min(78,22+r/12),pt=e.map((v,i)=>[x0+i/(e.length-1)*(x1-x0),y0-(v-lo)/r*h]),d=pt.map(p=>p[0].toFixed(1)+','+p[1].toFixed(1)).join(' ');
    const g=sv('g',{class:'pp'});g.append(sv('polygon',{points:`${x0},${H} ${d} ${x1},${H}`,class:'pa'}),sv('polyline',{points:d,class:'pl'}));
    const m=pt.reduce((a,p)=>p[1]<a[1]?p:a),t=sv('text',{x:Math.min(Math.max(m[0],x0+30),x1-40),y:m[1]-8,'text-anchor':'middle',class:'pt'});t.textContent=fmt(Math.round(hi))+' m';g.append(t);svg.insertBefore(g,svg.firstChild)});
  return svg}
const GUIDES={};function guide(H,coll){const show=g=>{if(!g||!g.summary||S.coll!==coll||!H.isConnected)return;const b=el('div','guide'),p=el('p',null,g.summary),c=el('p','cite'),a=el('a','lnk','Wikivoyage: '+(g.title||coll));a.href=g.url;a.rel='noopener';a.target='_blank';c.append('From ',a,', CC BY-SA 4.0');
    b.append(p,c);H.append(b);if(p.scrollHeight>p.clientHeight+4){const m=el('button','more-t','Read more');m.onclick=()=>{b.classList.add('open');m.remove()};b.insertBefore(m,c)}};
  if(coll in GUIDES)show(GUIDES[coll]);else api('region_guide',{coll}).then(r=>{GUIDES[coll]=Array.isArray(r)?r[0]:r;show(GUIDES[coll])}).catch(()=>{GUIDES[coll]=null})}
function tcard(c){const a=el('article','card'),t=el('div','thumb');t._fill=()=>{if(c.photo){const p=plate(c,true);p.classList.add('inset');t.prepend(pic(c.photo,c.name),p)}else{t.classList.add('plated');t.prepend(plate(c))}};lazy.observe(t);
  t.append(ms(c.difficulty,c.difficulty,c.km,'km'),saveBtn(c.id));const m=el('div','meta');
  if(c.gain!=null){const g=el('span');g.append(el('b',null,fmt(c.gain)+' m'),' climb');m.append(g)}if(c.hours){const g=el('span');g.append('about ',el('b',null,hrs(c.hours)));m.append(g)}if(c.best_months){const g=el('span','bm');g.append('best ',el('b',null,c.best_months));m.append(g)}
  a.append(t,el('h3',null,c.name||'Unnamed trail'),el('div','loc',[c.region,c.collection].filter((v,i,x)=>v&&x.indexOf(v)===i).join(', ')),m);a.tabIndex=0;a.onclick=()=>location.hash='t/'+c.id;a.onkeydown=e=>{if(e.key==='Enter')a.onclick()};
  a.onmouseenter=()=>map.getSource('hl')&&map.getSource('hl').setData({type:'Feature',geometry:{type:'MultiLineString',coordinates:parts(c.line)}});
  a.onmouseleave=()=>map.getSource('hl')&&map.getSource('hl').setData({type:'FeatureCollection',features:[]});return a}
function pcard(p){const a=el('article','card'),t=el('div','thumb'),k=KI[p.kind]||KI.place;t._fill=()=>t.prepend(p.photo?pic(p.photo,p.name):thumb([p.x,p.y,p.x,p.y],[],p.kind==='water'?'#2c7fb8':p.kind==='fort'?'#8C2318':'#151A16',480,320,true));lazy.observe(t);
  if(p.ele!=null)t.append(ms('plc',k[1].split(' ')[0],fmt(p.ele),'m'));const m=el('div','meta');m.append(el('span',null,k[1]));if(p.dist_km!=null)m.append(el('span',null,p.dist_km+' km away'));
  a.append(t,el('h3',null,p.name||'Unnamed'),el('div','loc',[p.region,p.collection].filter((v,i,x)=>v&&x.indexOf(v)===i).join(', ')),m);a.tabIndex=0;a.onclick=()=>location.hash='p/'+p.id;a.onkeydown=e=>{if(e.key==='Enter')a.onclick()};return a}
let reqN=0;
function empty(t,d){const e=el('div','empty');e.append(el('b',null,t),d);return e}
async function load(reset){if(reset)S.off=0;const L=$('#list'),H=$('#lhead'),b=map.getBounds(),n=++reqN,sv_=S.tab==='saved',tr=S.tab!=='places',[a,z]=lenRange();
  if(reset&&!L.querySelector('.card')){L.textContent='';const g=el('div','grid');for(let i=0;i<6;i++)g.append(el('div','sk'));L.append(g)}
  const base={x1:b.getWest(),y1:b.getSouth(),x2:b.getEast(),y2:b.getNorth(),q:S.q,coll:S.coll,lim:30,off:S.off};
  let r;try{r=sv_?(SAVED.size?await api('explore',{ids:[...SAVED].join(','),lim:100,sort:'best'}):{total:0,km:0,items:[]})
    :tr?await api('explore',{...base,diff:[...S.diff].join(','),minkm:a,maxkm:z,mingain:S.gain||0,named_only:S.named,sort:S.sort}):await api('explore_places',{...base,kinds:[...S.kinds].join(','),sort:S.psort})}
  catch(e){L.textContent='';L.append(empty('The trail database is not answering','Check that the Docker containers are running, then reload.'));return}
  if(n!==reqN)return;
  if(reset){L.textContent='';H.textContent='';const up=el('button','up','All regions');up.prepend('‹ ');up.onclick=goHome;
    const title=sv_?'Saved trails':S.q?'Results for “'+S.q+'”':S.coll?(tr?'Trails in ':'Peaks and places in ')+S.coll:tr?'Trails on this part of the map':'Peaks and places on this part of the map';
    H.append(up,el('h2',null,title),el('p',null,sv_?`${fmt(r.total)} saved, ${fmt(r.km)} km in all`:tr?`${fmt(r.total)} trails, ${fmt(r.km)} km. Move the map to change the list.`:`${fmt(r.total)} places. Move the map to change the list.`));if(S.coll&&!sv_&&!S.q)guide(H,S.coll);L.append(el('div','grid'));$('#panel').scrollTop=0}
  const g=$('.grid',L);$('.more',L)?.remove();
  if(!r.items.length&&reset){g.remove();L.append(sv_?empty('Nothing saved yet','Tap the bookmark on any trail and it will wait for you here.'):empty('No matches here','Zoom out, drag the map somewhere else, or clear a filter.'));return}
  r.items.forEach(c=>g.append(tr?tcard(c):pcard(c)));
  if(!sv_&&S.off+r.items.length<r.total){const m=el('button','chip more','Show 30 more');m.onclick=()=>{S.off+=30;load(false)};L.append(m)}}

/* ---------- home ---------- */
const PICKS=[
 {t:'Around Bengaluru',ph:'blr2',d:'Sunrise hills within two hours',b:[76.6,12.1,78.4,13.7],img:[77.42,12.71,12]},
 {t:'Weekend from Mysuru',ph:'mys',d:'Chamundi to the BR Hills',b:[75.9,11.6,77.4,13.0],img:[76.67,12.27,12]},
 {t:'Sahyadri forts',ph:'sahy',d:'Ridge walks around Pune and Nashik',b:[73.2,17.6,74.4,20.3],img:[73.68,18.25,12],set:{named:true}},
 {t:'Big Himalayan climbs',ph:'him',d:'Over 1,000 m of ascent',b:[73,26.5,97,36],img:[78.86,30.55,11],set:{gain:'1000',sort:'climb'}},
 {t:'Short walks',ph:'short',d:'Named trails under 2 km',b:[68,6,97.5,36],img:[75.75,13.4,13],set:{len:'s',named:true}},
 {t:'Waterfalls',ph:'falls',d:'Falls, pools and lakes',b:[74,11,78.5,15.5],img:[74.81,14.23,13],tab:'places',kinds:['water']},
 {t:'Sri Lanka hill country',ph:'lk',d:'Ella, Knuckles and Horton Plains',b:[80.3,6.6,81.2,7.5],img:[81.05,6.87,12]},
 {t:'Scouted by us',d:'Spots the crew has walked',b:[76.3,11.6,78.4,13.3],img:[77.37,12.5,12],coll:'BKAS scouted spots',tab:'places'}];
const CTRY=[
 ['India','him','Western Ghats to the high Himalaya'],
 ['Nepal','r-np','The best-mapped trekking country'],
 ['United States','r-us','Sierra Nevada, Rockies, Cascades and desert canyons'],
 ['Switzerland','r-che','Bernese Oberland, Valais passes and Alpine ridges'],
 ['Austria','r-at','Tyrol, Hohe Tauern and Dachstein mountain huts'],
 ['Australia','r-au','Blue Mountains, Tasmanian peaks and outback walks'],
 ['Canada','r-ca','Banff, Jasper, Coast Mountains and Yukon wilderness'],
 ['Portugal','r-pt','Peneda-Gerês, Serra da Estrela and Atlantic cliffs'],
 ['Slovenia','r-si','Julian Alps, Triglav and Soča valley trails'],
 ['Romania','r-ro','Carpathian ridges, Făgăraș and Retezat glacial lakes'],
 ['New Zealand','r-nz','Southern Alps, Great Walks and volcanic plateaus'],
 ['Brazil','r-bra','Chapada Diamantina, Serra da Mantiqueira and Atlantic forest'],
 ['Greece','r-gr','Mount Olympus, Pindus gorges and island footpaths'],
 ['Croatia','r-cro','Velebit, Paklenica canyons and Dalmatian peaks'],
 ['Scotland','r-sct','Highland Munros, Skye ridges and West Highland Way'],
 ['Chile','r-chl','Patagonia, Torres del Paine and Andean volcanoes'],
 ['Colombia','r-co','Cocuy peaks, Sierra Nevada and cloud-forest páramos'],
 ['Argentina','r-arg','Fitz Roy, Aconcagua valleys and Andean lakes'],
 ['Mexico','r-mx','Volcanic peaks, Copper Canyon and Oaxaca sierras'],
 ['South Africa','r-za','Table Mountain, Drakensberg and Cederberg'],
 ['Ecuador','r-ec','Avenue of the Volcanoes, Quilotoa and cloud forests'],
 ['Georgia','r-ge','Greater Caucasus, Svaneti towers and Kazbegi passes'],
 ['Philippines','r-ph','Volcanoes, Cordillera terraces and mossy peaks'],
 ['Bolivia','r-bo','Cordillera Real, Yungas cloud trails and altiplano'],
 ['Iceland','r-is','Laugavegur, rhyolite highlands and volcanic valleys'],
 ['Malaysia','r-my','Kinabalu, ancient rainforest and highland ridges'],
 ['Peru','r-pe','Cordillera Blanca, Sacred Valley and Inca routes'],
 ['Taiwan','r-tw','Jade Mountain, Taroko and forest ridges'],
 ['Costa Rica','r-cr','Volcanoes, Monteverde cloud forest and Osa trails'],
 ['Cuba','r-cu','Viñales karst, Sierra Maestra and Pico Turquino'],
 ['Kyrgyzstan','r-kg','Tian Shan alpine lakes and passes'],
 ['Panama','r-pa','Volcán Barú, cloud ridges and coastal jungle'],
 ['Uruguay','r-uy','Coastal dunes, Cabo Polonio and sierra ridges'],
 ['Kenya','r-ke','Mount Kenya, Aberdares and Rift ridges'],
 ['Cape Verde','r-cv','Santo Antão canyons and Pico do Fogo'],
 ['Thailand','r-th','Northern hills and island paths'],
 ['Bhutan','r-bt','Monastery paths and high passes'],
 ['Sri Lanka','lk','Hill country and tea trails'],
 ['Morocco','r-ma','High Atlas, Toubkal and Rif valleys'],
 ['Venezuela','r-ve','Mount Roraima tepuis and Mérida Andes'],
 ['Tanzania','r-tz','Kilimanjaro, Meru and the Usambara hills'],
 ['Kazakhstan','r-kz','Ile-Alatau peaks, alpine lakes and canyons'],
 ['Tajikistan','r-tj','Fann Mountains and the Pamirs'],
 ['Nicaragua','r-ni','Volcano craters, Ometepe and Mombacho cloud forest'],
 ['Vietnam','r-vn','Terraced valleys of the north'],
 ['Uganda','r-ug','Rwenzori peaks and Bwindi rainforest'],
 ['Paraguay','r-pry','Ybycuí hills, Mbaracayú forest and waterfalls'],
 ['Guatemala','r-gt','Acatenango, Lake Atitlán ridges and Mayan highlands'],
 ['Pakistan','r-pk','Karakoram glaciers and high valleys'],
 ['Namibia','r-na','Fish River Canyon, Naukluft and Spitzkoppe'],
 ['Greenland','r-gl','Arctic Circle Trail, fjords and ice-cap edges'],
 ['Honduras','r-hn','Pico Bonito, Celaque cloud forest and Cusuco'],
 ['Ethiopia','r-et','Simien cliffs and Bale highlands'],
 ['Malawi','r-mw','Mount Mulanje, Zomba and Nyika Plateau'],
 ['Mongolia','r-mg','Steppe, the Altai and Gobi canyons'],
 ['Rwanda','r-rw','Virunga volcanoes and Nyungwe canopy'],
 ['El Salvador','r-sv','Santa Ana volcano, El Imposible and crater rims'],
 ['Jamaica','r-jm','Blue Mountain Peak, Cockpit Country and waterfalls'],
 ['Laos','r-lao','Karst rivers and jungle ridges'],
 ['Lesotho','r-ls','Maloti peaks and Sani Pass escarpment'],
 ['Belize','r-bz','Maya Mountains, Victoria Peak and jungle falls'],
 ['Mauritius','r-mu','Le Morne and Black River Gorges'],
 ['Seychelles','r-sc','Morne Seychellois and granite ridges'],
 ['Cambodia','r-kh','Cardamom forests and temple paths'],
 ['Suriname','r-sr','Brownsberg rainforest and Guiana Shield rivers'],
 ['Guyana','r-gy','Kaieteur Falls, Iwokrama canopy and Pakaraima trails'],
 ['Spain','r-es','Picos de Europa, Pyrenees, Sierra Nevada and Camino routes'],
 ['Norway','r-no','Lofoten ridges, Jotunheimen, Trolltunga and fjord cliffs'],
 ['Sweden','r-se','Kungsleden, Sarek wilderness and Abisko alpine valleys'],
 ['Finland','r-fi','Karhunkierros, Lapland fells and taiga national parks'],
 ['Czech Republic','r-cz','Krkonoše ridges, Bohemian Switzerland and Šumava forests'],
 ['Turkey','r-tur','Lycian Way, Kaçkar peaks, Cappadocia and Carian trails'],
 ['Indonesia','r-id','Mount Rinjani, Bromo, Ijen and Sumatra volcanic peaks'],
 ['South Korea','r-kr','Hallasan, Seoraksan granite peaks and Bukhansan ridges'],
 ['Slovakia','r-svk','High Tatras peaks, Slovak Paradise and Rysy climbs'],
 ['Ireland','r-ie','Wicklow Way, Kerry Way, Connemara and Carrauntoohil'],
 ['Bulgaria','r-bg','Rila Seven Lakes, Pirin marble ridges and Musala peak'],
 ['Serbia','r-rs','Tara canyons, Stara Planina and Đerdap Danube gorges'],
 ['Wales','r-wls','Snowdonia ridges, Yr Wyddfa and Pembrokeshire coast'],
 ['Bosnia-Herzegovina','r-ba','Sutjeska, Maglić peaks and Dinaric mountain trails'],
 ['Albania','r-al','Accursed Mountains, Valbona to Theth and Korab ridges'],
 ['Armenia','r-am','Mount Aragats, Dilijan forests and Tatev canyon paths'],
 ['Azerbaijan','r-az','Greater Caucasus villages, Shahdag and Khinalug routes'],
 ['Montenegro','r-me','Durmitor peaks, Bobotov Kuk and Prokletije passes'],
 ['Uzbekistan','r-uz','Chimgan peaks, Nuratau hills and Zaamin mountain trails'],
 ['North Macedonia','r-mk','Šar Mountains, Mavrovo and Pelister glacial lakes'],
 ['Jordan','r-jo','Jordan Trail, Petra sandstone canyons and Wadi Rum'],
 ['Canary Islands','r-ic','Teide volcano, GR 131 ridges and La Palma calderas'],
 ['Madagascar','r-mdg','Isalo canyons, Tsingy limestone peaks and Andringitra'],
 ['Dominican Republic','r-do','Pico Duarte, Cordillera Central and cloud forests'],
 ['Papua New Guinea','r-pg','Kokoda Track, Mount Wilhelm and highland jungle trails'],
 ['French Polynesia','r-pf','Moorea peaks, Tahiti Aorai ridge and lagoon valleys'],
 ['Fiji','r-fj','Mount Tomanivi, Taveuni waterfalls and highland tracks'],
 ['Faroe Islands','r-fo','Sea cliffs, Slættaratindur and inter-village cairn paths'],
 ['Bahamas','r-bs','Lucayan trails, coastal dunes and blue hole reserves'],
 ['Germany','r-de','Bavarian Alps, Zugspitze, Black Forest and Saxon Switzerland'],
 ['France','r-fr','Mont Blanc, Écrins, Pyrenees GR 10 and Corsica GR 20'],
 ['Italy','r-it','Dolomites, Tre Cime, Gran Paradiso and Cinque Terre trails'],
 ['Poland','r-pl','High Tatras, Morskie Oko, Bieszczady and Karkonosze ridges'],
 ['England','r-eng','Lake District fells, Peak District, Yorkshire Dales and Dartmoor'],
 ['Russia','r-ru','Caucasus, Elbrus, Altai, Ergaki and Great Ural Trail'],
 ['Japan','r-jp','Northern Alps, Kamikōchi, Mount Fuji and Yakushima trails'],
 ['China','r-cn','Zhangjiajie, Huangshan, Tiger Leaping Gorge and Yading']
],
 REGS=[['Ladakh','High passes and cold desert'],['Himachal Pradesh','Kullu, Spiti and the Dhauladhar'],['Uttarakhand','Garhwal and Kumaon'],['Jammu and Kashmir','Alpine lakes and meadows'],['Sikkim','Under Kangchenjunga'],['Meghalaya','Khasi and Jaintia hills'],['Nagaland','Dzukou and the Naga hills'],['Arunachal Pradesh','The far-east ridges'],['Karnataka','Shola ridges of the Western Ghats'],['Kerala','Tea hills, falls and forest'],['Maharashtra','Sahyadri forts and plateaus'],['Tamil Nadu','Nilgiris and the Palani hills']];
function shelfCard(t,ph,d,n,km,tag,go){const b=el('button','pick tc'),w=el('div');if(ph&&PHOTOS[ph]){const i=el('img');i.src='photos/t/'+ph+'.webp';i.alt='';i.loading='lazy';i.decoding='async';b.append(i,el('small','pc',cred(ph)))}
  const f=el('em',null,'');f.append(el('strong',null,fmt(n)),' trails',el('u',null,''),el('strong',null,fmt(km)),' km');w.append(el('b',null,t),el('span',null,d),f);
  const g=el('i','pgo');g.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h13M12.5 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  if(tag)b.append(el('small','pn',tag));b.append(w,g);b.setAttribute('aria-label',`${t}: ${fmt(n)} trails, ${fmt(km)} km`);b.onclick=go;return b}
const CONTS={Asia:['India','Nepal','Sri Lanka','Bhutan','Thailand','Vietnam','Laos','Cambodia','Mongolia','Pakistan','Malaysia','Philippines','Indonesia','Taiwan','Kazakhstan','Kyrgyzstan','Tajikistan','South Korea','Uzbekistan','Jordan','Armenia','Azerbaijan','Georgia','Turkey','China','Japan'],
  Europe:['Austria','Romania','Greece','Scotland','Portugal','Croatia','Switzerland','Iceland','Slovenia','Slovakia','Bulgaria','Ireland','Serbia','Wales','Montenegro','Albania','Bosnia-Herzegovina','North Macedonia','Spain','Norway','Sweden','Finland','Czech Republic','Faroe Islands','England','Poland','Italy','Germany','France','Russia'],
  Africa:['South Africa','Kenya','Tanzania','Uganda','Namibia','Ethiopia','Malawi','Morocco','Rwanda','Lesotho','Cape Verde','Mauritius','Seychelles','Madagascar','Canary Islands'],
  Americas:['United States','Canada','Mexico','Greenland','Guatemala','Cuba','Costa Rica','Belize','Honduras','Nicaragua','Panama','El Salvador','Jamaica','Dominican Republic','Bahamas','Brazil','Argentina','Chile','Colombia','Peru','Venezuela','Ecuador','Bolivia','Paraguay','Uruguay','Suriname','Guyana'],
  Oceania:['Australia','New Zealand','Papua New Guinea','French Polynesia','Fiji']};
const contOf=n=>{for(const k in CONTS)if(CONTS[k].includes(n))return k;return ''};
const shuffle=a=>{a=a.slice();for(let i=a.length-1;i>0;i--){const j=Math.random()*(i+1)|0;[a[i],a[j]]=[a[j],a[i]]}return a};
function drawShelves(){const C=$('#ctry'),R=$('#regs');if(!C||!R||C.dataset.done)return;C.dataset.done=1;
  const all=[],seen=new Set(),tot=c=>{const as=S.areas.filter(a=>a.country===c&&a.collection!=='BKAS scouted spots');return [as.length,as.reduce((s,a)=>s+a.trails,0),as.reduce((s,a)=>s+a.trail_km,0)]};
  const add=(c,ph,d,nw)=>{if(seen.has(c))return;const[k,n,km]=tot(c);if(!k||!n)return;seen.add(c);all.push({c,ph,d,nw,n,km,k:contOf(c),go:c==='India'?()=>pick({b:[68,6,97.5,36]}):()=>openRegion(c)})};
  for(const[c,ph,d,nw]of CTRY)add(c,ph,d,nw);
  for(const a of S.areas)if(a.country)add(a.country,'','',false);
  const T=$('#ctabs'),X=$('#cindex'),M=$('#cmore'),H=$('#cih');let cur='All',open=false;
  const pool=k=>k==='All'?all:all.filter(x=>x.k===k),hasPh=x=>x.ph&&PHOTOS[x.ph];
  const cards=()=>{const p=pool(cur);C.textContent='';for(const x of shuffle(p.filter(hasPh)).concat(shuffle(p.filter(x=>!hasPh(x)))).slice(0,6))C.append(shelfCard(x.c,x.ph,x.d,x.n,x.km,x.nw?'New':'',x.go))};
  const list=()=>{const p=pool(cur).slice().sort((a,b)=>b.n-a.n),lim=innerWidth<640?10:24,cap=open||p.length<=lim+4?p.length:lim;X.textContent='';
    for(const x of p.slice(0,cap)){const li=el('li'),b=el('button');b.type='button';b.append(el('span',null,x.c),el('small',null,fmt(x.n)+' trails'));b.onclick=x.go;li.append(b);X.append(li)}
    H.textContent=(cur==='All'?'All '+p.length+' countries':p.length+' countries in '+cur)+' by number of trails';
    M.hidden=p.length<=lim+4;M.textContent=open?'Show the top '+lim+' only':'Show all '+p.length+' countries'};
  for(const k of ['All','Asia','Europe','Africa','Americas','Oceania']){const n=pool(k).length;if(!n)continue;const b=el('button','chip');b.type='button';b.append(k+' ',el('small',null,String(n)));b.setAttribute('aria-pressed',k===cur);
    b.onclick=()=>{cur=k;open=false;T.querySelectorAll('button').forEach(z=>z.setAttribute('aria-pressed',z===b));cards();list()};T.append(b)}
  $('#cshuf').onclick=cards;M.onclick=()=>{open=!open;list();if(!open)H.scrollIntoView({block:'nearest'})};cards();list();
  for(const[r,d]of shuffle(REGS)){const a=S.areas.find(x=>x.collection===r);if(a)R.append(shelfCard(r,RPH[r],d,a.trails,a.trail_km,'',()=>openRegion(r)))}}
function resetFilters(){S.coll=S.len=S.gain=S.q='';S.diff.clear();S.kinds.clear();S.named=false;S.sort='best';$('#q').value=''}
function listSoon(ms_){setView('list');$('#list').textContent='';$('#lhead').textContent='';if(location.hash)history.replaceState(null,'',location.pathname);clearSel();setTimeout(()=>load(true),ms_)}
function goHome(){resetFilters();S.home=true;setTab('trails');mapFilters();if(location.hash)location.hash='';else route(true);$('#site').scrollTop=0}
function openRegion(name){setView('list');resetFilters();setRegion(name);setTab('trails');mapFilters();listSoon(950)}
function pick(p){setView('list');resetFilters();Object.assign(S,p.set||{});if(p.coll)S.coll=p.coll;if(p.kinds)p.kinds.forEach(k=>S.kinds.add(k));S.home=false;setTab(p.tab||'trails');mapFilters();
  map.fitBounds([[p.b[0],p.b[1]],[p.b[2],p.b[3]]],{padding:30,duration:900});listSoon(950)}
const PHOTOS={"blr2": {"by": "Sri chakra pranav", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Sun_rising_over_a_blanket_of_clouds,_Nandi_Hills,_Karnataka.jpg", "t": "Sun rising over a blanket of clouds, Nandi Hills, Karnataka"}, "hero": {"by": "Ramesh Desai", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Kudremukh_Peak.jpg", "t": "Kudremukh Peak"}, "blr": {"by": "Pravega", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Savandurga_Hill_02.jpg", "t": "Savandurga Hill 02"}, "mys": {"by": "Prashanth shivanna", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:KuntiBetta01.jpg", "t": "KuntiBetta01"}, "sahy": {"by": "Rohan sangodkar", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Suvela_machi,Rajgad_fort,_Maharashtra,India_July2015.jpg", "t": "Suvela machi,Rajgad fort, Maharashtra,India July2015"}, "him": {"by": "Kanthi Kiran", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Kedarkantha_Peak.jpg", "t": "Kedarkantha Peak"}, "r-hp": {"by": "Kunalsvnit", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Hampta_pass.jpg", "t": "Hampta pass"}, "short": {"by": "Original: Rohit Sharma Derivative work: UnpetitproleX", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Valley_of_flowers_national_park,_Uttarakhand,_India_03_(edit).jpg", "t": "Valley of flowers national park, Uttarakhand, India 03 (edit)"}, "falls": {"by": "Vis M", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Athirappilly_Falls_2025_June.jpg", "t": "Athirappilly Falls 2025 June"}, "lk": {"by": "Bourgeois", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Sri_Pada.JPG", "t": "Sri Pada"}, "r-bt": {"by": "Nina R, edited by Unpetitprol", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Paro_Taktsang,_Bhutan_(edited).jpg", "t": "Paro Taktsang, Bhutan (edited)"}, "r-la": {"by": "Timothy A. Gonsalves", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Road_Padum_Zanskar_Range_Jun24_A7CR_00818.jpg", "t": "Road Padum Zanskar Range Jun24 A7CR 00818"}, "r-jk": {"by": "UnpetitproleX", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Shiva_shrine,_Gangabal_Lake.jpg", "t": "Shiva shrine, Gangabal Lake"}, "r-tn": {"by": "Timothy A. Gonsalves", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Nilgiris_Range_Bokkapuram_Sep22_R16_06380.jpg", "t": "Nilgiris Range Bokkapuram Sep22 R16 06380"}, "r-ar": {"by": "Kingshuk Mondal", "lic": "CC BY 4.0", "url": "https://commons.wikimedia.org/wiki/File:Landscape_as_seen_Sela_Pass,_Tawang_Dist,_Arunachal_Pradesh_2.jpg", "t": "Landscape as seen Sela Pass, Tawang Dist, Arunachal Pradesh 2"}, "r-wb": {"by": "Tomabarker", "lic": "CC BY 3.0", "url": "https://commons.wikimedia.org/wiki/File:Kangchenjunga_PangPema.JPG", "t": "Kangchenjunga PangPema"}, "r-np": {"by": "Bijay Chaurasia", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Machhapuchhre_or_Fishtail_Mountain_6,993_m_(22,943_ft)-_IMG_5246.jpg", "t": "Machhapuchhre or Fishtail Mountain 6,993 m (22,943 ft)- IMG 5246"}, "r-ml": {"by": "Joydeep Chakraborty", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Living_root_bridge,_Maghalaya,_India1.jpg", "t": "Living root bridge, Maghalaya, India1"}, "r-sk": {"by": "Yoghya, edited by UnpetitproleX", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Gurudongmar_Lake_Sikkim,_India_(edit).jpg", "t": "Gurudongmar Lake Sikkim, India (edit)"}, "r-gj": {"by": "Sachinvenga", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Dattatreya_Temple_of_Girnar.JPG", "t": "Dattatreya Temple of Girnar"}, "r-kh": {"by": "yeowatzup", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Phnom_Kulen,_Cambodia_(2211417201).jpg", "t": "Phnom Kulen, Cambodia (2211417201)"}, "r-ap": {"by": "Maina Tudu", "lic": "CC0", "url": "https://commons.wikimedia.org/wiki/File:Araku_Valley,_Visakhapatnam.jpg", "t": "Araku Valley, Visakhapatnam"}, "r-mz": {"by": "Lalnunfela Hlawndo", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Mizoram_Hills_and_Mountains.jpg", "t": "Mizoram Hills and Mountains"}, "r-ga": {"by": "Hsp wiki", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Doodhsagar_Fall.jpg", "t": "Doodhsagar Fall"}, "r-py": {"by": "KARTY JazZ", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Gingee_Fort_Hill_view_from_road.jpg", "t": "Gingee Fort Hill view from road"}, "r-tr": {"by": "Barunghosh", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Unakoti_3.jpg", "t": "Unakoti 3"}, "r-up": {"by": "Rosehubwiki, Kuber Patel", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Devdari_Water_fall_in_Chandra_prabha.jpg", "t": "Devdari Water fall in Chandra prabha"}, "r-dn": {"by": "Raman Patel", "lic": "CC BY 3.0", "url": "https://commons.wikimedia.org/wiki/File:Evening_View_at_Devka_Beach,_Daman_-_panoramio.jpg", "t": "Evening View at Devka Beach, Daman - panoramio"}, "r-cg": {"by": "Kailash Mohankar", "lic": "CC BY 3.0", "url": "https://commons.wikimedia.org/wiki/File:Beautiful_close_up_of_Amritdhara_Waterfall_-_panoramio.jpg", "t": "Beautiful close up of Amritdhara Waterfall - panoramio"}, "r-dl": {"by": "Ashish Gupta from Noida, India", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:The_bank_protruding_into_the_Death_Valley_lake_(19705915599).jpg", "t": "The bank protruding into the Death Valley lake (19705915599)"}, "r-hr": {"by": "Wikimedia Commons contributor", "lic": "CC BY-SA 2.5", "url": "https://commons.wikimedia.org/wiki/File:Aravalli.jpg", "t": "Aravalli"}, "r-mp": {"by": "Abhayashok", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Pachmarhi_valley_Madhya_Pradesh_INDIA.jpg", "t": "Pachmarhi valley Madhya Pradesh INDIA"}, "r-od": {"by": "Sreejeetmaity1998", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Simlipal_tiger_reserve.jpg", "t": "Simlipal tiger reserve"}, "r-pb": {"by": "Nitesh Gill", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Dhar_Kalan,_Pathankot_view.jpg", "t": "Dhar Kalan, Pathankot view"}, "r-rj": {"by": "Rajesh Kapoor", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Kumbhalgarh_055.jpg", "t": "Kumbhalgarh 055"}, "r-tg": {"by": "Gaurav.alaspure", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Bhongir_Fort_Royal_gate.jpg", "t": "Bhongir Fort Royal gate"}, "r-an": {"by": "Dorhodor", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Keshet_neal_island_india.jpg", "t": "Keshet neal island india"}, "r-as": {"by": "AmAnand", "lic": "CC0", "url": "https://commons.wikimedia.org/wiki/File:Manas_landscape_rhino.jpg", "t": "Manas landscape rhino"}, "r-br": {"by": "RohitKrBiharSharif", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Saptaparni_Caves,_Rajgir.jpg", "t": "Saptaparni Caves, Rajgir"}, "r-ch": {"by": "Ken Wieland from Philadelphia, USA", "lic": "CC BY-SA 2.0", "url": "https://commons.wikimedia.org/wiki/File:Ganges_and_the_Shivalik_ranges,_near_Rishikesh.jpg", "t": "Ganges and the Shivalik ranges, near Rishikesh"}, "r-jh": {"by": "Nizil Shah", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Views_of_Shikharji_on_way_to_Anantnatha_Tonk_3.jpg", "t": "Views of Shikharji on way to Anantnatha Tonk 3"}, "r-ld": {"by": "Salahpoomalika", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Waiting_for_the_good_season.jpg", "t": "Waiting for the good season"}, "r-mn": {"by": "Samudra Bikash Hazarika", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Breathtaking_beauty_of_Dzukou_Valley_in_Manipur-Nagaland_border_(edit).jpg", "t": "Breathtaking beauty of Dzukou Valley in Manipur-Nagaland border (edit)"}, "r-nl": {"by": "Original: Samudra Bikash Hazarika Derivative work: Unpetitpr", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Breathtaking_beauty_of_Dzukou_Valley_in_Manipur-Nagaland_border_(edit).jpg", "t": "Breathtaking beauty of Dzukou Valley in Manipur-Nagaland border (edit)"}, "r-th": {"by": "Vyacheslav Argenberg", "lic": "CC BY 4.0", "url": "https://commons.wikimedia.org/wiki/File:Doi_Inthanon,_View_of_the_mountains,_Thailand.jpg", "t": "Doi Inthanon, View of the mountains, Thailand"}, "r-vn": {"by": "Wikimedia Commons contributor", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Landscape_in_Sa_Pa_(Vietnam).jpg", "t": "Landscape in Sa Pa (Vietnam)"}, "r-lao": {"by": "Ekrem Canli", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Nong_Khiaw_pano(1).jpg", "t": "Nong Khiaw pano(1)"}, "r-mg": {"by": "Marcin Konsek", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Krajobraz_w_Parku_Narodowym_Gorchi-Tereld%C5%BC_17.JPG", "t": "Krajobraz w Parku Narodowym Gorchi-Tereldż 17"}, "r-kg": {"by": "Ekrem Canli", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Ala-Kul_lake.jpg", "t": "Ala-Kul lake"}, "r-tj": {"by": "Benoît Vicart", "lic": "CC0", "url": "https://commons.wikimedia.org/wiki/File:Border_Pamir_highway_China.jpg", "t": "Border Pamir highway China"}, "r-pk": {"by": "Hunzavalley", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Jurjur_Khona_Sar_and_Passu_Cones.jpg", "t": "Jurjur Khona Sar and Passu Cones"}, "r-tw": {"by": "潘麗峰", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Rhododendron_rubropilosum_Hayata_in_Hehuan_Mount_DSC_2480-2.jpg", "t": "Rhododendron rubropilosum Hayata in Hehuan Mount DSC 2480-2"}, "r-kz": {"by": "Bgag", "lic": "CC0", "url": "https://commons.wikimedia.org/wiki/File:Charyn_Canyon,_Kazakhstan_03.jpg", "t": "Charyn Canyon, Kazakhstan 03"}, "r-my": {"by": "Will Ellis from Reading, England", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Tea_fields_(Will_Ellis).jpg", "t": "Tea fields (Will Ellis)"}, "r-ph": {"by": "Bien02", "lic": "CC BY 4.0", "url": "https://commons.wikimedia.org/wiki/File:Panoramic_Shot_of_Mt._Pulag_Summit_and_Grassland.jpg", "t": "Panoramic Shot of Mt. Pulag Summit and Grassland"}, "r-ma": {"by": "SimonKing74", "lic": "CC0", "url": "https://commons.wikimedia.org/wiki/File:My_Toubkal.jpg", "t": "My Toubkal"}, "r-tz": {"by": "Sergey Pesterev", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Kilimanjaro_from_Amboseli.jpg", "t": "Kilimanjaro from Amboseli"}, "r-ke": {"by": "Don Elvis Muraya", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:MtKenya.jpg", "t": "MtKenya"}, "r-za": {"by": "Danie van der Merwe from Cape Town, South Africa", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Table_Mountain_DanieVDM.jpg", "t": "Table Mountain DanieVDM"}, "r-et": {"by": "Hulivili", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Semien_Mountains_9.jpg", "t": "Semien Mountains 9"}, "r-ug": {"by": "Ingo Wölbern", "lic": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Rwenzori_mountains_FP.jpg", "t": "Rwenzori mountains FP"}, "r-na": {"by": "Hp.Baumeler", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Spitzkoppe_year_2006.jpg", "t": "Spitzkoppe year 2006"}, "r-rw": {"by": "Lionpock", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Mountain_Sabyinyo.jpg", "t": "Mountain Sabyinyo"}, "r-ls": {"by": "Vaiz Ha", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Sani_Pass_heading_into_Lesotho.jpg", "t": "Sani Pass heading into Lesotho"}, "r-mw": {"by": "Dr. Thomas Wagner, Agricultural and Environmental Consulting and Research", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Nyika_grassland.jpg", "t": "Nyika grassland"}, "r-mu": {"by": "\"dronepicr\"", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Le_Morne_Peninsula_in_Mauritius_(53697779236).jpg", "t": "Le Morne Peninsula in Mauritius (53697779236)"}, "r-sc": {"by": "Wikimedia Commons contributor", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Valle%C3%A9_de_mai2.jpg", "t": "Valleé de mai2"}, "r-cv": {"by": "Cayambe", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Cape_Verde_Pico_do_Fogo_b.jpg", "t": "Cape Verde Pico do Fogo b"}, "r-au": {"by": "Bjørn Christian Tørrissen", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Cradle_Mountain_Behind_Dove_Lake.jpg", "t": "Cradle Mountain Behind Dove Lake"}, "r-gy": {"by": "Bill Cameron", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Kaieteur_Falls_Guyana_(2)_2007.jpg", "t": "Kaieteur Falls Guyana (2) 2007"}, "r-sr": {"by": "David Evers", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Amazon_jungle_from_above.jpg", "t": "Amazon jungle from above"}, "r-uy": {"by": "Pablofor", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Cabo_Polonio_desde_el_faro.jpg", "t": "Cabo Polonio desde el faro"}, "r-ec": {"by": "Dick Culbert from Gibsons, B.C., Canada", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Chimborazo,_aspecto_norte,_Ecuador._(26354503702).jpg", "t": "Chimborazo, aspecto norte, Ecuador. (26354503702)"}, "r-ve": {"by": "Paolo Costa Baldi", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Roraima3_(79).JPG", "t": "Roraima3 (79)"}, "r-pry": {"by": "Garcia.dennis", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Salto_Monday_Paraguay.jpg", "t": "Salto Monday Paraguay"}, "r-bo": {"by": "CLAUDIOLD", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:HUAYNA_POTOS%C3%8D.jpg", "t": "HUAYNA POTOSÍ"}, "r-pe": {"by": "Draceane", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Machu_Picchu,_2023_(012).jpg", "t": "Machu Picchu, 2023 (012)"}, "r-co": {"by": "Lobocordero5", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Amanecer_en_la_Sierra.jpg", "t": "Amanecer en la Sierra"}, "r-chl": {"by": "sergejf", "lic": "CC BY-SA 2.0", "url": "https://commons.wikimedia.org/wiki/File:Ojos_del_Salado_looming_big_on_the_horizon.jpg", "t": "Ojos del Salado looming big on the horizon"}, "r-arg": {"by": "Bjørn Christian Tørrissen", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Aconcagua2016.jpg", "t": "Aconcagua2016"}, "r-bra": {"by": "roney", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Chapada_diamantina.jpg", "t": "Chapada diamantina"}, "r-nz": {"by": "Hagai Agmon-Snir حچاي اچمون-سنير חגי אגמון-שניר", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:LakeTekapoNov242024_05.jpg", "t": "LakeTekapoNov242024 05"}, "r-bz": {"by": "Russell Harrison Photography from Raleigh, NC, US", "lic": "CC BY-SA 2.0", "url": "https://commons.wikimedia.org/wiki/File:Big_Rock_Falls_Belize.jpg", "t": "Big Rock Falls Belize"}, "r-sv": {"by": "Wikimedia Commons contributor", "lic": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Santa_Ana_Volcano.USAF.C-130.1.jpg", "t": "Santa Ana Volcano.USAF.C-130.1"}, "r-pa": {"by": "Seibert", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Coiba.JPG", "t": "Coiba"}, "r-jm": {"by": "Wolmadrian", "lic": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Blue_Mountains,_Jamaica.jpg", "t": "Blue Mountains, Jamaica"}, "r-cr": {"by": "Rhododendrites", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Arenal_volcano_(70785p)_(cropped).jpg", "t": "Arenal volcano (70785p) (cropped)"}, "r-ni": {"by": "NicaPlease", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Cerro_Negro_Volcano_Crater_Nicaragua_August_2011.jpg", "t": "Cerro Negro Volcano Crater Nicaragua August 2011"}, "r-cu": {"by": "Severin.stalder", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Vi%C3%B1ales_Valley.jpg", "t": "Viñales Valley"}, "r-hn": {"by": "Denis Fournier from Longueuil, Canada", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Pico-Bonito_(12122463094).jpg", "t": "Pico-Bonito (12122463094)"}, "r-gt": {"by": "Christopher Crouzet", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Semuc_Champey,_Guatemala.jpg", "t": "Semuc Champey, Guatemala"}, "r-is": {"by": "Anjali Kiggal", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Landmannalaugar_Campsite.jpg", "t": "Landmannalaugar Campsite"}, "r-ge": {"by": "Аліна Семенець", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:%D0%93%D0%BE%D1%80%D0%B0_%D0%9A%D0%B0%D0%B7%D0%B1%D0%B5%D0%BA,_%D0%93%D1%80%D1%83%D0%B7%D0%B8%D1%8F.jpg", "t": "Гора Казбек, Грузия"}, "r-cro": {"by": "optimatyi", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Canyon_of_Paklenica.jpg", "t": "Canyon of Paklenica"}, "r-si": {"by": "Andrej Jakobčič", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Triglav.jpg", "t": "Triglav"}, "r-sct": {"by": "Thincat", "lic": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:BenNevis2005.jpg", "t": "BenNevis2005"}, "r-ro": {"by": "Igor.skokan at English Wikipedia", "lic": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Retezat_near_camp_Bucura.JPG", "t": "Retezat near camp Bucura"}, "r-gr": {"by": "kallerna", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Olympus_National_Park_30.jpg", "t": "Olympus National Park 30"}, "r-pt": {"by": "manjerix", "lic": "CC BY-SA 2.0", "url": "https://commons.wikimedia.org/wiki/File:Serra_Amarela_(3998067385)_(2).jpg", "t": "Serra Amarela (3998067385) (2)"}, "r-che": {"by": "Photo: chil, on Camptocamp.org Derivative work: Zacharie Grossen", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Matterhorn_from_Domh%C3%BCtte_-_2.jpg", "t": "Matterhorn from Domhütte - 2"}, "r-at": {"by": "Michieliosios", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Gro%C3%9Fglockner_from_behind_the_glass_panorama_tower.JPG", "t": "Großglockner from behind the glass panorama tower"}, "r-gl": {"by": "Quintin Soloviev", "lic": "CC BY 4.0", "url": "https://commons.wikimedia.org/wiki/File:Ilulissat_Icefjord.jpg", "t": "Ilulissat Icefjord"}, "r-mx": {"by": "AlejandroLinaresGarcia", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:IztaccihualtSacromonte1.JPG", "t": "IztaccihualtSacromonte1"}, "r-ca": {"by": "Gorgo", "lic": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Moraine_Lake_17092005.jpg", "t": "Moraine Lake 17092005"}, "r-us": {"by": "Diliff", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Tunnel_View,_Yosemite_Valley,_Yosemite_NP_-_Diliff.jpg", "t": "Tunnel View, Yosemite Valley, Yosemite NP - Diliff"}, "r-fo": {"by": "kallerna", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:S%C3%B8rv%C3%A1gsvatn_4.jpg", "t": "Sørvágsvatn 4"}, "r-bs": {"by": "katiebordner", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Lucayan_National_Park_(4495719058).jpg", "t": "Lucayan National Park (4495719058)"}, "r-fj": {"by": "Stemoc", "lic": "CC0", "url": "https://commons.wikimedia.org/wiki/File:Mount_Koroyanitu_January_2017.jpg", "t": "Mount Koroyanitu January 2017"}, "r-pf": {"by": "DANIEL JULIE from Paris, France", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:DSC00042_Polyn%C3%A9sia_Moor%C3%A9a_Island_Motu_Mo%C3%A9a_Lagoon_and_transportation_Boat_(8076082190).jpg", "t": "DSC00042 Polynésia Mooréa Island Motu Moéa Lagoon and transportation Boat (8076082190)"}, "r-pg": {"by": "Nomadtales ( talk · contribs )", "lic": "CC BY-SA 2.1 au", "url": "https://commons.wikimedia.org/wiki/File:Mount_Wilhelm.jpg", "t": "Mount Wilhelm"}, "r-do": {"by": "Cuyaya at English Wikipedia", "lic": "CC BY 3.0", "url": "https://commons.wikimedia.org/wiki/File:Hispaniolanpineforest.jpg", "t": "Hispaniolanpineforest"}, "r-ic": {"by": "Thomas Wolf , www.foto-tw.de", "lic": "CC BY-SA 3.0 de", "url": "https://commons.wikimedia.org/wiki/File:Roque_Cinchado_und_Teide.jpg", "t": "Roque Cinchado und Teide"}, "r-mdg": {"by": "JialiangGao www.peace-on-earth.org", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Isalo_National_Park_Madagascar.jpg", "t": "Isalo National Park Madagascar"}, "r-jo": {"by": "Daniel Case", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Mountain_in_Wadi_Rum,_Jordan.jpg", "t": "Mountain in Wadi Rum, Jordan"}, "r-am": {"by": "Armenak Margarian", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Mount_Aragats_2020-05-11.jpg", "t": "Mount Aragats 2020-05-11"}, "r-az": {"by": "Freieck", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Bazarduzu_detail.JPG", "t": "Bazarduzu detail"}, "r-uz": {"by": "Jabez at English Wikipedia", "lic": "Public domain", "url": "https://commons.wikimedia.org/wiki/File:Greater_Chimgan_Mountain.JPG", "t": "Greater Chimgan Mountain"}, "r-me": {"by": "Andrea Polereczky", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Durmitor.jpg", "t": "Durmitor"}, "r-al": {"by": "peter_h", "lic": "CC0", "url": "https://commons.wikimedia.org/wiki/File:Theth_Church_Albania.jpg", "t": "Theth Church Albania"}, "r-mk": {"by": "kallerna", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Matka_Canyon_Skopje_3.jpg", "t": "Matka Canyon Skopje 3"}, "r-ba": {"by": "Budzak2", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:NP001_nacionalni_park_sutjeska_perucica.jpg", "t": "NP001 nacionalni park sutjeska perucica"}, "r-rs": {"by": "Vladimir Mijailović", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Tarski_pejza%C5%BE,_jezero_Spaji%C4%87i,_Nacionalni_park_Tara.jpg", "t": "Tarski pejzaž, jezero Spajići, Nacionalni park Tara"}, "r-bg": {"by": "Dido3", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Pirin_-_Gergiyski_ezera_-_IMG_4439.jpg", "t": "Pirin - Gergiyski ezera - IMG 4439"}, "r-wls": {"by": "Scott Wylie from UK", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Snowdon_Ranger_path_on_a_cold_February_day._(16431627106).jpg", "t": "Snowdon Ranger path on a cold February day. (16431627106)"}, "r-ie": {"by": "Ingo Mehling", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Ladies_view.jpg", "t": "Ladies view"}, "r-svk": {"by": "Wikimedia Commons contributor", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Tatry_Panorama01xxx.jpg", "t": "Tatry Panorama01xxx"}, "r-kr": {"by": "Taewangkorea", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Dinosaur_Ridge_of_Seoraksan.jpg", "t": "Dinosaur Ridge of Seoraksan"}, "r-id": {"by": "Suryanata budi", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:KAGAGAHAN_RIJANI.jpg", "t": "KAGAGAHAN RIJANI"}, "r-tur": {"by": "Arian Zwegers from Brussels, Belgium", "lic": "CC BY 2.0", "url": "https://commons.wikimedia.org/wiki/File:Cappadocia_balloon_trip,_Ortahisar_Castle_(11893715185).jpg", "t": "Cappadocia balloon trip, Ortahisar Castle (11893715185)"}, "r-fi": {"by": "Lobke Thijssen", "lic": "CC BY-SA 2.5", "url": "https://commons.wikimedia.org/wiki/File:Koli_hill_view.jpg", "t": "Koli hill view"}, "r-se": {"by": "kallerna", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Sarek_aerial_1.jpg", "t": "Sarek aerial 1"}, "r-no": {"by": "Lukas Beck", "lic": "CC BY 4.0", "url": "https://commons.wikimedia.org/wiki/File:Moskenes_Reinebringen_lub_2025-07-21_img09_Aussicht.jpg", "t": "Moskenes Reinebringen lub 2025-07-21 img09 Aussicht"}, "r-cz": {"by": "No machine-readable author provided. Olaf1541 assumed (based on copyright claims", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Pravcicka_brana_001.jpg", "t": "Pravcicka brana 001"}, "r-es": {"by": "Evölah", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Picu_Urriellu.jpg", "t": "Picu Urriellu"}, "r-cn": {"by": "chensiyuan", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:1_tianzishan_wulingyuan_zhangjiajie_2012.jpg", "t": "1 tianzishan wulingyuan zhangjiajie 2012"}, "r-eng": {"by": "User:Diliff", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:Derwent_Water,_Lake_District,_Cumbria_-_June_2009.jpg", "t": "Derwent Water, Lake District, Cumbria - June 2009"}, "r-jp": {"by": "lumoplank", "lic": "CC0", "url": "https://commons.wikimedia.org/wiki/File:Kamikochi_-_Kamikochi6538.jpg", "t": "Kamikochi - Kamikochi6538"}, "r-pl": {"by": "Aneta Pawska", "lic": "CC BY-SA 3.0 pl", "url": "https://commons.wikimedia.org/wiki/File:Morskie_Oko,_widok_na_Mi%C4%99guszowieckie_Szczyty.jpg", "t": "Morskie Oko, widok na Mięguszowieckie Szczyty"}, "r-it": {"by": "Tiia Monto", "lic": "CC BY-SA 3.0", "url": "https://commons.wikimedia.org/wiki/File:2019_Tre_Cime.jpg", "t": "2019 Tre Cime"}, "r-de": {"by": "Jörg Braukmann", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Herbst_in_den_Berchtesgadener_Alpen.jpg", "t": "Herbst in den Berchtesgadener Alpen"}, "r-fr": {"by": "Hseugut", "lic": "CC BY-SA 4.0", "url": "https://commons.wikimedia.org/wiki/File:Mont_Blanc_Aiguille.jpg", "t": "Mont Blanc Aiguille"}, "r-ru": {"by": "Vyacheslav Argenberg", "lic": "CC BY 4.0", "url": "https://commons.wikimedia.org/wiki/File:Mountain_landscape,_Weathering_in_ancient_glacial_valley,_Otherworldly,_Ergaki,_Sayan_Mountains,_Siberia.jpg", "t": "Mountain landscape, Weathering in ancient glacial valley, Otherworldly, Ergaki, Sayan Mountains, Siberia"}};
function cred(k){const p=PHOTOS[k];return `Photo: ${p.by}, ${p.lic}`}
const FEAT=[65028,9403,121,65894,136,65832,66420,65930];
/* ---------- hero: the real map in 3D, gliding once along a well-known trek ---------- */
const HEROES=[136,121,83461,65824,76847,76765,75850,65894,73722,77936,65028,82825,9403,64895,66420,66408,6428,78289,80608];let hm=null,hmProf=null,hmFly=0,hmPlayed=false;
function heroMap(){if(hm||heroMap.busy||!$('#hmap')||/[?&]nohero/.test(location.search))return;heroMap.busy=1;const P=PAL.night,B0=baseLayers(P),L=[B0.find(l=>l.type==='background'),{id:'sat',type:'raster',source:'sat',paint:{'raster-brightness-max':.86,'raster-saturation':-.12,'raster-contrast':.12,'raster-fade-duration':0}},...B0.filter(l=>l.id==='hill'||(l.type==='symbol'&&!/^v_(cont|contl|vill|town|city|statel|wname|rail|rdmin|rdmid|path|bld|urban)$/.test(l.id)))].filter(Boolean),ld=$('#hload'),bar=$('#hcut .hc-r');
  const fail=()=>{ld.hidden=true;$('#lhero').classList.add('nomap')};
  (window.__hero||Promise.resolve(null)).then(r=>{window.__hero=null;return r||api('trail',{tid:HEROES[Math.floor(Math.random()*HEROES.length)]})}).then(r=>{const c=r.card;hmProf=r.profile;const s=hmProf[0];const fit=heroCut(r)||{bc:[s[2],s[3]],zoom:12,pad:{left:0,right:0,top:0,bottom:0}};{$('#hl-n').textContent=c.name;$('#hl-m').textContent=`${c.collection}. ${c.km} km, ${fmt(c.gain)} m of climb`}ld.hidden=false;
    const st={version:8,glyphs:style.glyphs,sources:{omt:style.sources.omt,dem:{...style.sources.dem,maxzoom:11},sat:{type:'raster',tiles:[BASES.Satellite[0]],tileSize:256,maxzoom:16,attribution:BASES.Satellite[1]}},layers:L,terrain:{source:'dem',exaggeration:1.45}};
    try{hm=new maplibregl.Map({container:'hmap',style:st,center:fit.bc,zoom:fit.zoom,pitch:52,bearing:0,maxPitch:70,pixelRatio:Math.min(devicePixelRatio||1,1.5),maxTileCacheSize:40,interactive:!matchMedia('(pointer:coarse)').matches,attributionControl:false,scrollZoom:false,keyboard:false,doubleClickZoom:false,touchZoomRotate:false,dragPan:!matchMedia('(pointer:coarse)').matches,fadeDuration:0})}catch(e){return fail()}
    hm.jumpTo({center:fit.bc,zoom:fit.zoom,padding:fit.pad});
    /* the bar follows real tile loads, so it only ever moves forward */
    let want=0,got=0,done=false;let top=0;const tick=()=>{if(done)return;top=Math.max(top,Math.min(.96,want?got/want*.96:0));bar.style.strokeDashoffset=1-top;$('#hl-p').textContent=Math.round(top*100)+'%'};
    hm.on('dataloading',e=>{if(e.tile){want++;tick()}});hm.on('data',e=>{if(e.tile){got++;tick()}});hm.on('error',()=>{got++;tick()});
    hm.on('load',()=>{if(hm.getLayer('hill')){hm.setPaintProperty('hill','hillshade-exaggeration',.32);hm.setPaintProperty('hill','hillshade-highlight-color','rgba(255,255,255,.25)')}
      hm.addSource('rt',{type:'geojson',data:{type:'Feature',geometry:r.geom}});const rc={'line-cap':'round','line-join':'round'};
      hm.addLayer({id:'rt-g',type:'line',source:'rt',layout:rc,paint:{'line-color':'#3FA56B','line-width':16,'line-blur':14,'line-opacity':.55}});hm.addLayer({id:'rt-c',type:'line',source:'rt',layout:rc,paint:{'line-color':'#0E120F','line-width':8}});hm.addLayer({id:'rt',type:'line',source:'rt',layout:rc,paint:{'line-color':'#7CF0AC','line-width':4.5}});
      let f1=0;const fin=()=>{if(f1)return;f1=1;done=true;bar.style.strokeDashoffset=0;$('#hl-p').textContent='100%';ld.classList.add('full');const rm=matchMedia('(prefers-reduced-motion: reduce)').matches;
        /* the cut: the flat route leans into the exact shape it has on the 3D map, then the contours dissolve into the terrain under it */
        {const G=r.geom.type==='LineString'?[r.geom.coordinates]:r.geom.coordinates;let T=null;try{T=G.map(l=>l.map(c=>{const p=hm.project(c);return [p.x,p.y]}))}catch(e){}
          heroMorph(T,rm?0:750,()=>{$('#lhero').classList.add('ready');setTimeout(()=>{ld.hidden=true},900);if(!hmPlayed&&!rm&&document.body.classList.contains('landing')){hmPlayed=true;setTimeout(()=>{if(hm)hmGlide()},1500)}})}
        {const hc=$('#hcred');if(hc&&!/Esri/.test(hc.textContent))hc.textContent=(hc.textContent?hc.textContent.trim()+' ':'')+'Imagery © Esri.'}const lb=$('#hlabel');lb.hidden=false;lb.href='#t/'+c.id;lb.textContent='';lb.append(el('b',null,c.name),el('span',null,`${c.collection}${c.country&&c.country!==c.collection&&c.country!=='India'?', '+c.country:''}. ${c.km} km, ${fmt(c.gain)} m of climb`),el('i',null,matchMedia('(pointer:coarse)').matches?'Open this trail':'Drag the map to look around'));
        };hm.once('idle',fin);setTimeout(fin,3500)});
    const stop=()=>{cancelAnimationFrame(hmFly);hmFly=0};for(const e of ['mousedown','touchstart'])hm.getCanvas().addEventListener(e,stop,{passive:true})}).catch(fail)}
function hmAt(d){const p=hmProf;let i=0;while(i<p.length-2&&p[i+1][0]<d)i++;const a=p[i],b=p[i+1]||a,f=b[0]>a[0]?Math.min(1,Math.max(0,(d-a[0])/(b[0]-a[0]))):0;return [a[2]+(b[2]-a[2])*f,a[3]+(b[3]-a[3])*f]}
function hmView(d,jump,dur){const D=hmProf[hmProf.length-1][0],p=hmAt(d),q=hmAt(Math.min(D,d+D*.12));let b=brg(p,q);if(!isFinite(b))b=20;const o={center:p,zoom:Math.max(11.6,Math.min(13.6,15.2-Math.log2(Math.max(1,D))*.65)),pitch:62,bearing:b,padding:innerWidth<700?{left:0,top:70,right:0,bottom:0}:{left:Math.min(700,innerWidth*.34),top:0,right:0,bottom:60}};jump?hm.jumpTo(o):hm.easeTo({...o,duration:dur||900,easing:t=>t<.5?4*t*t*t:1-Math.pow(-2*t+2,3)/2})}
/* one slow pass over the first two thirds of the route, then it rests */
function heroMorph(T,dur,done){const sv=$('#hcut'),A=sv&&sv._pts;if(!A||!T||A.length!==T.length||!dur){if(sv&&T){const d=T.map(l=>'M'+l.map(p=>p[0].toFixed(1)+' '+p[1].toFixed(1)).join('L')).join('');$('.hc-g',sv).setAttribute('d',d);$('.hc-r',sv).setAttribute('d',d)}return done()}
  const t0=performance.now(),g=$('.hc-g',sv),rr=$('.hc-r',sv),cs=$('.hc-s',sv),ce=$('.hc-e',sv),step=now=>{const t=Math.min(1,(now-t0)/dur),e=t*t*(3-2*t);let d='',f=null,l=null;
    for(let i=0;i<A.length;i++){const a=A[i],b=T[i];d+='M';for(let k=0;k<a.length;k++){const x=a[k][0]+(b[k][0]-a[k][0])*e,y=a[k][1]+(b[k][1]-a[k][1])*e;d+=(k?'L':'')+x.toFixed(1)+' '+y.toFixed(1);if(!f)f=[x,y];l=[x,y]}}
    g.setAttribute('d',d);rr.setAttribute('d',d);cs.setAttribute('cx',f[0]);cs.setAttribute('cy',f[1]);ce.setAttribute('cx',l[0]);ce.setAttribute('cy',l[1]);t<1?requestAnimationFrame(step):done()};requestAnimationFrame(step)}
function hmGlide(){const D=hmProf[hmProf.length-1][0],end=D*.62,dur=38000,look=D*.12;let t0=null,cur=hm.getBearing();const c0=hm.getCenter();
  const step=now=>{if(!hm)return;if(t0==null)t0=now;const t=Math.min(1,(now-t0)/dur),e=t<.5?2*t*t:1-Math.pow(-2*t+2,2)/2,d=end*e,p=hmAt(d),q=hmAt(Math.min(D,d+look)),tb=brg(p,q);
    if(isFinite(tb))cur+=((tb-cur+540)%360-180)*.02;{const w=Math.min(1,t*7),m=w*w*(3-2*w);hm.jumpTo({center:[c0.lng+(p[0]-c0.lng)*m,c0.lat+(p[1]-c0.lat)*m],bearing:cur})}if(t<1)hmFly=requestAnimationFrame(step);else hmFly=0};hmFly=requestAnimationFrame(step)}
/* live numbers count up once when they come into view (hero ones wait for the hero to finish loading) */
function countUp(e,n){e.setAttribute('aria-label',fmt(n));e.style.fontVariantNumeric='tabular-nums';
  if(matchMedia('(prefers-reduced-motion: reduce)').matches||!('IntersectionObserver' in window))return;
  requestAnimationFrame(()=>{const w=e.getBoundingClientRect().width;if(w){e.style.display='inline-block';e.style.minWidth=Math.ceil(w)+'px'}e.style.visibility='hidden';
    const run=()=>{e.style.visibility='';const t0=performance.now(),dur=1500+Math.min(700,String(n).length*90),step=t=>{const k=Math.min(1,(t-t0)/dur);e.textContent=fmt(Math.round(n*(1-Math.pow(1-k,4))));if(k<1)requestAnimationFrame(step)};requestAnimationFrame(step)};
    const seen=()=>{const io=new IntersectionObserver(es=>{if(es.some(x=>x.isIntersecting)){io.disconnect();run()}},{threshold:.5});io.observe(e)};
    seen()})}
function drawHome(){const L=$('#land');if(L.dataset.done||!S.areas.length)return;L.dataset.done=1;const tot=k=>S.areas.reduce((n,r)=>n+Number(r[k]||0),0);
  const hs=$('#hstats'),pre=[...hs.children];for(const [i,[n,l]] of [[tot('trails'),'trails'],[tot('trail_km'),'kilometres'],[tot('places'),'peaks, falls and forts'],[new Set(S.areas.map(a=>a.country)).size,'countries']].entries()){const v=fmt(n);let d=pre[i],t;if(d&&d.querySelector('dt')){t=d.querySelector('dt');t.textContent=v;d.querySelector('dd').textContent=l}else{d=el('div');t=el('dt',null,v);d.append(t,el('dd',null,l));hs.append(d)}countUp(t,n);const fs=$('#fstats');if(fs){const f=el('div'),u=el('dt',null,v);f.append(u,el('dd',null,l));fs.append(f);countUp(u,n)}}
  hs.classList.remove('hs-wait');
  const P=$('#picks');for(const p of shuffle(PICKS)){const b=el('button','pick'),d=el('div');const[x,y,z]=p.img;if(p.ph){const i=el('img');i.src='photos/t/'+p.ph+'.webp';i.alt='';i.loading='lazy';b.append(i,el('small','pc',cred(p.ph)))}else{b.classList.add('ours');const s=el('img','ps');s.src='brand/star-cream.svg';s.alt='';b.append(s)}d.append(el('b',null,p.t),el('span',null,p.d));const go=el('i','pgo');go.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h13M12.5 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';b.append(d,go);b.onclick=()=>pick(p);P.append(b);
    if(!p.tab){const s=p.set||{},q={x1:p.b[0],y1:p.b[1],x2:p.b[2],y2:p.b[3],lim:1};if(s.named)q.named_only=true;if(s.gain)q.mingain=s.gain;if(s.len==='s')q.maxkm=2;api('explore',q).then(r=>{if(r&&r.total){const c=el('small','pn',fmt(r.total)+' trails');b.append(c)}}).catch(()=>{})}
    else b.append(el('small','pn',p.kinds?'Falls and lakes':'Our own pins'))}
  {const f=$('.fsky'),lp=$('#l-picks');if(f&&lp&&!$('.hridge',lp)){const s=f.cloneNode(true);s.setAttribute('class','hridge');s.setAttribute('aria-hidden','true');lp.prepend(s)}}
  const byC={};S.areas.forEach(a=>{if(a.country)byC[a.country]=(byC[a.country]||0)+Number(a.trails||0)});const CN=Object.keys(byC).filter(k=>byC[k]).sort((x,y)=>byC[y]-byC[x]);CN.sort((x,y)=>(y==='India')-(x==='India'));
  const hc=$('#hcred');hc.textContent='Map data © OpenStreetMap contributors. Terrain: Mapzen.';hc.href='#credits';hc.removeAttribute('rel');heroMap();
  api('explore',{ids:FEAT.join(','),lim:20,sort:'best'}).then(r=>{const F=$('#feat'),by=new Map(r.items.map(c=>[c.id,c]));for(const id of shuffle(FEAT)){const c=by.get(id);if(!c)continue;const k=tcard(c);F.append(k);$('.thumb',k)._fill()}if(!F.children.length)$('#l-feat').hidden=true}).catch(()=>$('#l-feat').hidden=true);
  const R=$('#regions'),srt=[...S.areas].sort((x,y)=>(y.trail_km||0)-(x.trail_km||0)),mxk=Math.max(...S.areas.map(a=>+a.trail_km||0));
  for(const a of srt){const b=el('button','reg'),n=el('div'),bar=el('div','bar'),i=el('i'),c=el('div','n');
    n.append(el('b',null,a.collection),el('small',null,`${fmt(a.places)} peaks and places`));i.style.width=Math.max(1.5,(a.trail_km||0)/mxk*100)+'%';bar.append(i);c.append(fmt(a.trail_km||0)+' km',el('small',null,' '+fmt(a.trails)+' trails'));
    b.append(n,bar,c);b.onclick=()=>openRegion(a.collection);if(R)R.append(b)}
  const FR=$('#fregions');for(const a of srt.filter(a=>!/area$|scouted/i.test(a.collection)).slice(0,9)){const l=el('a',null,a.collection);l.href='#';l.onclick=e=>{e.preventDefault();openRegion(a.collection)};FR.append(l)}
  api('trail',{tid:FEAT[0]}).then(r=>{if(!r||!r.profile||r.profile.length<2)return;const c=r.card,S_=$('#sample'),h=el('div','shead'),fs=prepFeats(r.features,r.profile);
    h.append(el('b',null,c.name),el('span',null,`${c.collection}. ${c.km} km, ${fmt(c.gain)} m of climb, about ${hrs(c.hours)}`));S_.href='#t/'+c.id;
    const cnt={};fs.forEach(f=>cnt[f.kind]=(cnt[f.kind]||0)+1);const ch=el('div','wchips');for(const k of ['water','shelter','camp','stay','view'])if(cnt[k]){const s=el('span','chip');s.append(el('i'),`${cnt[k]} ${FKN[k][cnt[k]>1?1:0]}`);s.firstChild.style.background=FK[k][1];ch.append(s)}
    S_.append(h,chart(r.profile,DC[c.difficulty]||DC.Hard,fs),ch,el('span','more-link','Open this trail'));S_.hidden=false}).catch(()=>{})}
const usedPh=new Set();let phQ=Promise.resolve();function pickPhoto(b,p){phQ=phQ.then(()=>api('box_photos',{x1:p.b[0],y1:p.b[1],x2:p.b[2],y2:p.b[3]})).then(a=>{const ph=a.find(x=>!usedPh.has(x.thumb));if(!ph)return;usedPh.add(ph.thumb);const i=el('img');i.src=ph.thumb.replace('/960px-','/500px-');i.alt='';i.title=`Photo: ${ph.author||'Wikimedia Commons'}, ${ph.license||''}`;i.onload=()=>b.querySelector('svg')?.remove();i.onerror=()=>i.remove();b.prepend(i)}).catch(()=>{})}
function thumbAt(lon,lat,z){const W=320,H=240,svg=sv('svg',{viewBox:`0 0 ${W} ${H}`,preserveAspectRatio:'xMidYMid slice'}),L=mx(lon,z)-W/2,T=my(lat,z)-H/2;
  for(let tx=Math.floor(L/256);tx<=Math.floor((L+W)/256);tx++)for(let ty=Math.floor(T/256);ty<=Math.floor((T+H)/256);ty++)svg.append(sv('image',{href:`https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${z}/${ty}/${tx}`,x:tx*256-L,y:ty*256-T,width:256.5,height:256.5}));return svg}
let rmDone=false,RB=[],rbQ=0;function regionMarkers(){if(rmDone)return;rmDone=true;for(const a of [...S.areas].sort((x,y)=>y.trails-x.trails)){if(/area$|scouted/i.test(a.collection)||!a.trails)continue;const b=el('button','rb',fmt(a.trails));b.append(el('small',null,a.collection));b.title=`${a.collection}: ${fmt(a.trails)} trails, ${fmt(a.trail_km)} km`;
    b.onclick=e=>{e.stopPropagation();openRegion(a.collection)};new maplibregl.Marker({element:b,anchor:'bottom'}).setLngLat([(a.x1+a.x2)/2,(a.y1+a.y2)/2]).addTo(map);RB.push(b)}
  map.on('move',()=>{if(!rbQ)rbQ=requestAnimationFrame(declutter)});declutter()}
// Region markers, biggest region first: full label if it fits, count only if not, hidden if even that collides.
function declutter(){rbQ=0;if(!RB.length||map.getZoom()>=6.2)return;const set=(b,c,x)=>{b.classList.toggle('c',c);b.classList.toggle('x',!!x)},box=c=>{for(const b of RB)set(b,c);return RB.map(b=>b.getBoundingClientRect())},F=box(false),C=box(true),kept=[],
  hit=r=>kept.some(k=>r.left<k.right+3&&r.right>k.left-3&&r.top<k.bottom+3&&r.bottom>k.top-3);
  RB.forEach((b,i)=>{if(!hit(F[i])){kept.push(F[i]);set(b,false)}else if(!hit(C[i])){kept.push(C[i]);set(b,true)}else set(b,true,true)})}
function markTabs(){const land=document.body.classList.contains('landing');document.querySelectorAll('.tabs button[data-tab]').forEach(x=>x.classList.toggle('on',!land&&x.dataset.tab===S.tab))}
const HANDLERS=['scrollZoom','boxZoom','dragRotate','dragPan','keyboard','doubleClickZoom','touchZoomRotate'];
function extent(){const A=S.areas.filter(a=>a.trails);return A.length?[[Math.min(...A.map(a=>a.x1)),Math.min(...A.map(a=>a.y1))],[Math.max(...A.map(a=>a.x2)),Math.max(...A.map(a=>a.y2))]]:[[68,6],[97.5,36]]}
function listNames(a){return a.length>1?a.slice(0,-1).join(', ')+' and '+a[a.length-1]:a[0]||''}
function heroFit(anim){map.fitBounds(extent(),{padding:24,duration:anim?700:0,pitch:0,bearing:0})}
function setView(v){mfull(false);const land=v==='home'||v==='doc',was=document.body.classList.contains('landing'),first=!setView.done;setView.done=1;S.view=v;mfull(false);
  $('#land').hidden=v!=='home';$('#doc').hidden=v!=='doc';$('#listwrap').hidden=v!=='list';$('#detail').hidden=v!=='detail';
  if(land!==was||first){document.body.classList.toggle('landing',land);const W=$('#mapwrap');(land?$('#heromap'):$('main')).append(W);HANDLERS.forEach(h=>map[h][land?'disable':'enable']());map.resize();if(land&&v==='home')heroFit(false);if(!land&&was&&!first)map.fitBounds(extent(),{padding:20,duration:0})}
  else if(v==='home'){map.resize();heroFit(false)}
  const SE=$('.search');if(v==='home'){if(SE.parentElement.id!=='hsearch')$('#hsearch').append(SE)}else if(SE.parentElement.id==='hsearch')$('#top .brand').after(SE);
  closeMenus();solid();
  markTabs()}
addEventListener('resize',()=>{if(S.view==='home')heroFit(false)});
const DOCS={about:'About this map',credits:'Data and credits',safety:'Safety and terms',privacy:'Privacy',cookies:'Cookies and storage'};
function openDoc(k){setView('doc');const D=$('#doc');D.textContent='';const nav=el('nav','dnav');nav.setAttribute('aria-label','About pages');for(const [id,t] of Object.entries(DOCS)){const a=el('a',id===k?'on':null,t);a.href='#'+id;if(id===k)a.setAttribute('aria-current','page');nav.append(a)}
  const body=el('div','dtext');body.append($('#pg-'+k).content.cloneNode(true));D.append(nav,body);document.title=DOCS[k]+' | Bro Knows A Trail';$('#site').scrollTop=0;
  if(k==='credits'){const pc=$('#pcredits',D),ul=el('ul');for(const p of Object.values(PHOTOS)){const li=el('li'),a=el('a',null,p.t);a.href=p.url;a.rel='noopener';li.append(a,` by ${p.by}, ${p.lic}`);ul.append(li)}pc.append(el('p',null,'The landing page uses these photos from Wikimedia Commons, unaltered apart from cropping:'),ul);const box=el('div','pcall');box.append(el('h3',null,'Every photographer'),el('p','pcsum','Loading the full list.'));pc.append(box);api('photo_credits').then(d=>{const L=d.list||[],sum=$('.pcsum',box),inp=el('input');inp.type='search';inp.placeholder='Find a photographer';inp.setAttribute('aria-label','Find a photographer');const ol=el('ul','pclist'),more=el('p','pcmore');sum.textContent=`${fmt(d.photos)} photos by ${fmt(d.people)} photographers appear on trail, place and wildlife pages. Each one is listed here with the licence they chose.`;const draw=()=>{const q=inp.value.trim().toLowerCase(),M=q?L.filter(x=>x[0].toLowerCase().includes(q)):L;ol.textContent='';for(const x of M.slice(0,400)){const li=el('li');li.append(el('b',null,x[0]),el('span',null,`${fmt(x[1])} ${x[1]===1?'photo':'photos'}, ${x[2]}, ${x[3]?'iNaturalist':'Wikimedia Commons'}`));ol.append(li)}more.textContent=M.length>400?`Showing 400 of ${fmt(M.length)}. Type a name to narrow the list.`:M.length?'':'No photographer matches that name.'};inp.addEventListener('input',draw);box.append(inp,ol,more);draw()}).catch(()=>{$('.pcsum',box).textContent='The full list could not be loaded. Reload the page to try again.'})}
  if(k==='cookies'){const st=$('#store-state',D),say=()=>st.textContent=SAVED.size?`Right now this browser holds ${SAVED.size} saved trail${SAVED.size>1?'s':''}.`:'Right now this browser holds no saved trails.';say();
    $('#store-clear',D).onclick=e=>{SAVED.clear();localStorage.removeItem('bkat.saved');localStorage.removeItem('bkat.notice');savedCount();say();e.target.textContent='Cleared'}}}

/* ---------- detail pages ---------- */
function stat(v,l){const d=el('div');d.append(el('strong',null,v),el('span',null,l));return d}
const TAGS={'trail-clear':'Trail clear','overgrown':'Overgrown','slippery':'Slippery','leeches':'Leeches','water-ok':'Water on the way','water-dry':'Water sources dry','permit-needed':'Permit needed','guide-needed':'Guide needed','crowded':'Crowded','closed':'Closed'};
function conds(B,id){const W=el('section','conds');W.append(el('h4',null,'Trail conditions'));const L=el('div','creps');W.append(L);B.append(W);
  const show=()=>api('trail_reports',{tid:id}).then(rs=>{L.textContent='';if(!rs.length){L.append(el('p','dim','No reports yet. Walked it lately? Tell the next person what to expect.'));return}
    rs.slice(0,5).forEach(x=>{const d=el('div','crep'),t=el('div','ctags');(x.tags||[]).forEach(k=>t.append(el('span','ctag'+(k==='closed'?' bad':''),TAGS[k]||k)));d.append(t);if(x.note)d.append(el('p',null,x.note));d.append(el('small',null,'Walked '+x.walked+' · posted '+x.ago));L.append(d)})}).catch(()=>{});
  show();
  const open=el('button','btn','I walked this trail');open.type='button';W.append(open);
  open.onclick=()=>{open.remove();const F=el('form','cform');const sel=new Set();
    const G=el('div','ctags cpick');Object.entries(TAGS).forEach(([k,v])=>{const b=el('button','ctag',v);b.type='button';b.setAttribute('aria-pressed','false');b.onclick=()=>{sel.has(k)?sel.delete(k):sel.add(k);b.setAttribute('aria-pressed',sel.has(k))};G.append(b)});
    const lw=el('label',null,'When did you walk it?'),wd=el('input');wd.type='date';const today=new Date().toISOString().slice(0,10);wd.max=today;wd.value=today;wd.min=new Date(Date.now()-365*864e5).toISOString().slice(0,10);lw.append(wd);
    const ln=el('label',null,'Anything the next person should know? (optional)'),nt=el('textarea');nt.maxLength=280;nt.rows=3;nt.placeholder='Leeches after the first stream, gate opens at 6 am, water at the temple…';ln.append(nt);
    const msg=el('p','cmsg');msg.setAttribute('role','status');const go=el('button','btn pri','Post report');go.type='submit';
    F.append(el('p','dim','Pick what you saw. No sign-up; we do not store who you are. Links and phone numbers are not allowed.'),G,lw,ln,go,msg);
    F.onsubmit=async e=>{e.preventDefault();go.disabled=true;msg.textContent='Posting…';
      try{const r=await fetch('api/rpc/report_trail',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({tid:id,tags:[...sel],note:nt.value.trim()||null,walked:wd.value||null})});
        const j=await r.json();if(j.ok){F.replaceWith(el('p','cmsg ok','Thanks, your report is up. It helps the next person.'));show()}else{msg.textContent=j.why||'Could not post that. Try again.';go.disabled=false}}
      catch(err){msg.textContent='Could not post right now. Check your connection and try again.';go.disabled=false}};
    W.append(F);G.querySelector('button').focus()}}
function xnear(B,pt,id){if(!pt)return;const X=el('div','xnear');B.append(X);
  api('xsite_near',{lon:pt[0],lat:pt[1],here:'trail',skip:id}).then(j=>{const L=[['reserves','Wildlife reserves nearby',x=>(x.km<.5?'Right here':x.km+' km away')+' · '+x.kind],['breaks','Surf breaks nearby',x=>x.km+' km away'+(x.type?' · '+x.type+' break':'')]];
   L.forEach(([k,h,sub])=>{if(!j[k]||!j[k].length)return;X.append(el('h4',null,h));const g=el('div','pois');j[k].forEach(x=>{const a=el('a','poi xn');a.href=x.url;a.target='_blank';a.rel='noopener';const t=el('div');t.append(el('b',null,x.name),el('small',null,sub(x)));a.append(t);g.append(a)});X.append(g)});
   if(!X.children.length)X.remove()}).catch(()=>X.remove())}
function gpx(name,geom){const x='<?xml version="1.0"?>\n<gpx version="1.1" creator="bro-knows-a-trail" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>'+name.replace(/[<&>]/g,'')+'</name>'+geom.coordinates.map(p=>'<trkseg>'+p.map(c=>`<trkpt lat="${c[1]}" lon="${c[0]}"/>`).join('')+'</trkseg>').join('')+'</trk></gpx>';
  const a=el('a');a.href=URL.createObjectURL(new Blob([x],{type:'application/gpx+xml'}));a.download=name.replace(/[^\w]+/g,'-').toLowerCase()+'.gpx';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
function chart(prof,color,feats){const W=640,H=190,P={l:44,r:8,t:14,b:24},box=el('div','chart'),tip=el('div','tip','Hover to trace the route'),svg=sv('svg',{viewBox:`0 0 ${W} ${H}`});
  const D=prof[prof.length-1][0]||1,es=prof.map(p=>p[1]);let lo=Math.min(...es),hi=Math.max(...es);if(hi-lo<40){const m=(hi+lo)/2;lo=m-20;hi=m+20}const padE=(hi-lo)*.08;lo-=padE;hi+=padE;
  const X=d=>P.l+d/D*(W-P.l-P.r),Y=e=>P.t+(1-(e-lo)/(hi-lo))*(H-P.t-P.b);
  for(let i=0;i<=3;i++){const e=lo+(hi-lo)*i/3;svg.append(sv('line',{x1:P.l,x2:W-P.r,y1:Y(e),y2:Y(e),stroke:'#D5D8CC'}));const t=sv('text',{x:P.l-6,y:Y(e)+4,'text-anchor':'end','font-size':11,fill:'#5C645C'});t.textContent=fmt(Math.round(e/10)*10);svg.append(t)}
  for(let i=0;i<=4;i++){const d=D*i/4,t=sv('text',{x:X(d),y:H-6,'text-anchor':i===0?'start':i===4?'end':'middle','font-size':11,fill:'#5C645C'});t.textContent=d.toFixed(D<5?1:0)+' km';svg.append(t)}
  const pts=prof.map(p=>X(p[0]).toFixed(1)+','+Y(p[1]).toFixed(1)).join(' ');
  svg.append(sv('polygon',{points:`${P.l},${H-P.b} ${pts} ${W-P.r},${H-P.b}`,fill:color,opacity:.16}),sv('polyline',{points:pts,fill:'none',stroke:color,'stroke-width':2.4,'stroke-linejoin':'round'}));
  for(const f of (feats||[]).filter(f=>f.km!=null&&/water|shelter|camp|stay|view|falls/.test(f.kind)).slice(0,60)){let p=prof[0];for(const q of prof)if(Math.abs(q[0]-f.km)<Math.abs(p[0]-f.km))p=q;const c=sv('circle',{cx:X(p[0]),cy:Y(p[1]),r:4,fill:(FK[f.kind]||[0,'#5C645C'])[1],stroke:'#FBFAF5','stroke-width':1.5});const tt=sv('title');tt.textContent=`${f.name||FK[f.kind][0]} at ${f.km.toFixed(1)} km`;c.append(tt);svg.append(c)}
  const cur=sv('line',{y1:P.t,y2:H-P.b,stroke:'#151A16','stroke-width':1,visibility:'hidden'}),dot=sv('circle',{r:4.5,fill:'#fff',stroke:color,'stroke-width':2.5,visibility:'hidden'});svg.append(cur,dot);
  const mv=e=>{const r=svg.getBoundingClientRect(),d=Math.max(0,Math.min(D,((e.clientX-r.left)/r.width*W-P.l)/(W-P.l-P.r)*D));let p=prof[0];for(const q of prof)if(Math.abs(q[0]-d)<Math.abs(p[0]-d))p=q;
    cur.setAttribute('x1',X(p[0]));cur.setAttribute('x2',X(p[0]));cur.setAttribute('visibility','visible');dot.setAttribute('cx',X(p[0]));dot.setAttribute('cy',Y(p[1]));dot.setAttribute('visibility','visible');
    tip.textContent=fmt(p[1])+' m at '+p[0].toFixed(1)+' km';if(!hoverMk)hoverMk=new maplibregl.Marker({element:el('div','mk h')}).setLngLat([p[2],p[3]]).addTo(map);else hoverMk.setLngLat([p[2],p[3]])};
  svg.addEventListener('pointermove',mv);svg.addEventListener('pointerleave',()=>{cur.setAttribute('visibility','hidden');dot.setAttribute('visibility','hidden');tip.textContent='Hover to trace the route';if(hoverMk){hoverMk.remove();hoverMk=null}});
  box.append(tip,svg);return box}
/* a protected area: what it is, how big, what is inside, and its Wikipedia background when we have one */
const PKK={national_park:'National park',tiger_reserve:'Tiger reserve',wildlife_sanctuary:'Wildlife sanctuary',conservation_area:'Conservation area',protected_area:'Protected area',reserve_forest:'Reserve forest',forest:'Forest',nature_reserve:'Nature reserve'};
function parkPop(ll,p){fpop?.remove();const d=el('div','fpop ppop'),kind=PKK[p.kind]||'Protected area';d.append(el('b',null,p.name||kind),el('span',null,[p.name?kind:'',p.area_km2?fmt(Math.round(p.area_km2))+' km²':''].filter(Boolean).join(', ')));
  fpop=new maplibregl.Popup({closeButton:true,offset:6,maxWidth:'22rem'}).setLngLat(ll).setDOMContent(d).addTo(map);
  api('park',{pid:p.id}).then(r=>{r=Array.isArray(r)?r[0]:r;if(!r||!d.isConnected)return;const n=[r.trails_count?fmt(r.trails_count)+(r.trails_count===1?' trail':' trails'):'',r.places_count?fmt(r.places_count)+(r.places_count===1?' place':' places'):''].filter(Boolean).join(' and ');
    const a=r.access;if(n)d.append(el('p','pin',n+' inside.'+(a&&a.note?'':' Parks like this often need a permit or entry ticket.')));
    if(a&&(a.note||a.url)){const q=el('p','pacc');if(a.note)q.append(a.note);accessBits(q,a);d.append(q)}
    if(a&&a.held_back)d.append(el('p','pin',fmt(a.held_back)+' mapped '+(a.held_back===1?'track':'tracks')+' inside '+(a.held_back===1?'is':'are')+' not listed, because '+(a.held_back===1?'it is':'they are')+' not open to walkers.'));
    if(r.story){const s=r.story.length>260?r.story.slice(0,r.story.lastIndexOf(' ',260))+'…':r.story;const q=el('p','pst',s);d.append(q);if(r.wiki_url){const a=el('a','lnk','Wikipedia');a.href=r.wiki_url;a.rel='noopener';a.target='_blank';const c=el('p','cite');c.append('From ',a,', CC BY-SA 4.0');d.append(c)}}
    if(r.bbox&&r.trails_count){const b=el('button','btn pri','Show the trails here');b.onclick=()=>{fpop?.remove();if(S.view!=='list'||S.tab!=='trails'||S.coll||S.q){S.tab='trails';S.coll='';S.q='';S.home=false;location.hash='';route(true)}map.fitBounds([[r.bbox[0],r.bbox[1]],[r.bbox[2],r.bbox[3]]],{padding:pad(),maxZoom:13})};d.append(b)}}).catch(()=>{})}
let fpop=null;function featPop(ll,p){fpop?.remove();const k=FK[p.kind]||['Feature'],d=el('div','fpop');d.append(el('b',null,p.name||k[0]),el('span',null,[p.name?k[0]:'',(p.ele??p.ele_m)!=null?fmt(p.ele??p.ele_m)+' m':'',p.note||''].filter(Boolean).join(', ')));fpop=new maplibregl.Popup({closeButton:false,offset:10,maxWidth:'18rem'}).setLngLat(ll).setDOMContent(d).addTo(map)}
// Things met along the way, in walking order: each feature is placed at the nearest point of the elevation profile.
function prepFeats(fs,prof){if(!fs||!fs.length)return[];const P=prof&&prof.length>1?prof:null,c=Math.cos(fs[0].y*Math.PI/180),seen=new Set(),out=[];
  for(const f of fs){f.km=null;if(P){let bd=1e9,km=null;for(const p of P){const d=((p[2]-f.x)*c)**2+(p[3]-f.y)**2;if(d<bd){bd=d;km=p[0]}}if(bd<1.6e-5)f.km=km}}
  fs.sort((a,b)=>(a.km??1e9)-(b.km??1e9));
  for(const f of fs){const key=f.kind+'|'+(f.name||'').toLowerCase().trim()+'|'+(f.name?'':Math.round((f.km??0)*5));if(seen.has(key))continue;seen.add(key);out.push(f)}return out}
function along(B,fs,prof){if(!fs.length)return;const cnt={};fs.forEach(f=>cnt[f.kind]=(cnt[f.kind]||0)+1);B.append(el('h4',null,'Along the way'));
  const W=fs.filter(f=>f.kind==='water'&&f.km!=null),D=prof&&prof.length?prof[prof.length-1][0]:0;
  if(W.length&&D){let gap=0,prev=0;for(const w of W){gap=Math.max(gap,w.km-prev);prev=w.km}gap=Math.max(gap,D-prev);B.append(el('p','desc',`First mapped water at ${W[0].km.toFixed(1)} km. Longest stretch without mapped water: ${gap.toFixed(1)} km.`))}
  const bar=el('div','wchips'),L=el('ol','way');let kind='',open=false;
  const row=f=>{const k=FK[f.kind]||['Feature','#5C645C'],li=el('li'),d=el('div');li.style.setProperty('--c',k[1]);d.append(el('b',null,f.name||k[0]),el('small',null,[f.name?k[0]:'',f.ele!=null?fmt(f.ele)+' m':'',f.note||''].filter(Boolean).join(', ')));
    li.append(el('span','km',f.km!=null?f.km.toFixed(1)+' km':''),el('i'),d);li.onclick=()=>{map.flyTo({center:[f.x,f.y],zoom:Math.max(map.getZoom(),15)});featPop([f.x,f.y],f)};return li};
  const more=el('button','btn more'),draw=()=>{const v=fs.filter(f=>!kind||f.kind===kind);L.textContent='';(open?v:v.slice(0,8)).forEach(f=>L.append(row(f)));more.hidden=open||v.length<=8;more.textContent=`Show all ${v.length}`;[...bar.children].forEach(b=>b.classList.toggle('on',b.dataset.k===kind))};
  more.onclick=()=>{open=true;draw()};
  const chip=(k,label,n)=>{const b=el('button','chip',label+' ');b.dataset.k=k;if(k){const i=el('i');i.style.background=FK[k][1];b.prepend(i)}b.append(el('span',null,String(n)));b.onclick=()=>{kind=k;open=false;draw()};bar.append(b)};
  chip('','All',fs.length);Object.entries(cnt).sort((a,b)=>b[1]-a[1]).forEach(([k,n])=>chip(k,(FKN[k]||[k,k])[1].replace(/^./,c=>c.toUpperCase()),n));
  B.append(bar,L,more,el('p','note','Mapped by OpenStreetMap volunteers. Check locally before relying on water or shelter.'));draw()}
// Jump bar for the trail page: one chip per section that exists, pinned while you scroll.
function sectionNav(B){const hs=[...B.querySelectorAll('h4')];if(hs.length<3)return;const nav=el('nav','snav');nav.setAttribute('aria-label','On this page');
  hs.forEach(h=>{const b=el('button',null,h.textContent.replace(/ from around here| at the start|On and near this trail/,m=>m==='On and near this trail'?'Places':''));b.onclick=()=>$('#panel').scrollTo({top:h.offsetTop-nav.offsetHeight-12,behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'});nav.append(b)});
  B.querySelector('.acts').after(nav)}
function poi(p){const d=el('div','poi'),k=KI[p.kind]||KI.place,w=el('div');w.append(el('b',null,p.name||'Unnamed'),el('small',null,[k[1],p.ele!=null?fmt(p.ele)+' m':'',p.dist_km!=null?p.dist_km+' km away':''].filter(Boolean).join(', ')));d.append(el('div','ic',k[0]),w);d.onclick=()=>location.hash='p/'+p.id;return d}
function hero(svg,title,crumb,stone,ph){const h=el('div','hero'+(ph?' hasph':'')),b=el('button','back','Back'),t=el('div','t'),w=el('div');b.prepend('‹ ');b.onclick=()=>location.hash='';if(ph){const i=el('img','hph');i.src=ph.thumb;i.alt='Photo near '+title;i.onerror=()=>{i.remove();h.classList.remove('hasph')};const c=el('a','cred',`Photo: ${ph.author||'Wikimedia Commons'}, ${ph.license||''}`);c.href=ph.page;c.target='_blank';c.rel='noopener';h.append(i,c);svg.classList.add('inset')}h.append(svg,b);if(stone){stone.classList.add('inline');t.append(stone)}
  w.append(el('h1',null,title),el('div','crumb',crumb));t.append(w);h.append(t);return h}
function show(node){setView('detail');const D=$('#detail');D.textContent='';D.append(node);$('#panel').scrollTop=0}
const WX=c=>c===0?'Clear':c<4?'Some cloud':c<50?'Fog':c<58?'Drizzle':c<68?'Rain':c<78?'Snow':c<83?'Showers':c<87?'Snow showers':'Thunderstorm';
async function weather(box,lat,lon){try{const r=await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${lat.toFixed(2)}&longitude=${lon.toFixed(2)}&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=auto&forecast_days=5`).then(r=>r.json()),d=r.daily,w=el('div','wx');
  d.time.forEach((t,i)=>{const c=el('div');c.append(el('b',null,i===0?'Today':new Date(t+'T12:00').toLocaleDateString('en-IN',{weekday:'short'})),el('strong',null,Math.round(d.temperature_2m_max[i])+'°'),el('span',null,'low '+Math.round(d.temperature_2m_min[i])+'°'),el('span',null,WX(d.weather_code[i])),el('span','rain',(d.precipitation_probability_max[i]??0)+'% rain'));w.append(c)});
  box.append(el('h4',null,'Weather at the start'),w,el('div','note','Forecast from Open-Meteo for the trailhead, not the summit. Expect it colder and windier higher up.'))}catch(e){}}
async function openTrail(id){let r;try{r=await api('trail',{tid:id})}catch(e){location.hash='';return}if(!r){location.hash='';return}
  const c=r.card,col=DC[c.difficulty]||DC.Easy,f=document.createDocumentFragment(),name=c.name||'Unnamed trail';
  const hh=hero(thumb(c.bbox,r.geom.coordinates,col,960,412),name,[c.region,c.collection,c.country].filter((v,i,a)=>v&&a.indexOf(v)===i).join(', '),ms(c.difficulty,c.difficulty,c.km,'km'),r.photos&&r.photos[0]);hh.append(saveBtn(c.id));f.append(hh);
  const B=el('div','dbody'),st=el('div','stats');st.append(stat(c.km+' km','Length'),stat(c.gain!=null?fmt(c.gain)+' m':'–','Elevation gain'),stat(c.max_ele!=null?fmt(c.max_ele)+' m':'–','Highest point'),stat(hrs(c.hours)||'–','Est. time'));B.append(st);
  const A=el('div','acts'),g=el('a','btn pri','Directions to start');g.href=`https://www.google.com/maps/dir/?api=1&destination=${r.start[1]},${r.start[0]}`;g.target='_blank';g.rel='noopener';
  const x=el('button','btn','Download GPX');x.onclick=()=>gpx(name,r.geom);const s=el('button','btn','Copy link');s.onclick=()=>{navigator.clipboard?.writeText(c.named&&c.name?location.origin+'/trail/'+c.id+'-'+((c.name.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,''))||'trail'):location.href);s.textContent='Link copied'};
  const z=el('button','btn','Zoom to trail');z.onclick=()=>map.fitBounds([[c.bbox[0],c.bbox[1]],[c.bbox[2],c.bbox[3]]],{padding:pad(),maxZoom:15});A.append(g,x,z);
  {const ob=el('span','offl','Saved for offline use');ob.dataset.id=c.id;ob.hidden=true;A.append(ob);if(window.caches)caches.open('bkat-data').then(k=>k.match('/offline/'+c.id)).then(h=>{if(h)ob.hidden=false}).catch(()=>{})}
  if(r.profile&&r.profile.length>3){const v=el('button','btn','See it in 3D'),f=el('button','btn','Fly the route');f.setAttribute('aria-pressed','false');v.onclick=()=>view3d(r.profile,c.bbox);f.onclick=()=>flyRoute(r.profile,c.bbox,f);A.append(v,f)}
  A.append(s);B.append(A);Trek.attach(A,r,c);
  const grade=c.gain>=50&&c.km>0?Math.round(c.gain/(c.km*10)):0;
  B.append(el('p','desc',`${c.route_type==='Loop'?'A loop':'A one-way route'} of ${c.km} km`+(c.gain>=50?` that climbs ${fmt(c.gain)} m, an average grade of about ${grade}%.`:' with almost no climbing.')+(r.profile&&r.profile.length&&c.max_ele!=null?` It starts near ${fmt(r.profile[0][1])} m and tops out at ${fmt(c.max_ele)} m.`:'')));
  {const pn=(r.terrain_note||'').match(/Passes near ([^.]+)\./),sp=(r.terrain_note||'').match(/steepest pitch ~(\d+)%/),fx=el('div','facts');if(pn)B.lastChild.append(` It passes near ${pn[1]}.`);
   if(r.best_months)fx.append(el('span',null,'Best '+r.best_months));if(r.surface)fx.append(el('span',null,'Surface: '+r.surface.replace(/_/g,' ')));{const mg=r.max_grade_pct??(sp&&+sp[1]);if(mg>=8)fx.append(el('span',null,`Steepest pitch about ${Math.round(mg)}%`))}
   if(r.avg_grade_pct>=3)fx.append(el('span',null,`Average grade ${Math.round(r.avg_grade_pct)}%`));if(r.descent_m>=30)fx.append(el('span',null,`${fmt(r.descent_m)} m of descent`));
   if(r.nearest_town)fx.append(el('span',null,`Nearest village: ${r.nearest_town}`+(r.nearest_town_km!=null?` (${r.nearest_town_km<10?(+r.nearest_town_km).toFixed(1):Math.round(r.nearest_town_km)} km from the start)`:'')));
   {const pl=(n,a,b)=>n?`${n} ${n===1?a:b}`:'',cn=[pl(r.water_count,'water point','water points'),pl(r.camp_count,'campsite','campsites'),pl(r.viewpoint_count,'viewpoint','viewpoints')].filter(Boolean);if(cn.length)fx.append(el('span',null,'Mapped nearby: '+cn.join(', ')))}
   if(r.permit_likely&&!r.park_name)fx.append(el('span','warn','Permit or entry ticket likely'));if(fx.children.length)B.append(fx);parkNote(B,r.park_name,r.access)}
  const feats=prepFeats(r.features,r.profile);gallery(B,r.photos.slice(r.photos.length>1?1:0));const wxb=el('div');
  if(r.profile&&r.profile.length>2){B.append(el('h4',null,'Elevation'),chart(r.profile,col,feats),el('div','note',`Lowest point ${fmt(r.min_ele)} m, highest ${fmt(c.max_ele)} m. Heights come from a 60 m terrain grid, so the climb figure is approximate.`+(r.profile[r.profile.length-1][0]<c.km*.9?` The chart covers the longest unbroken section, ${r.profile[r.profile.length-1][0].toFixed(1)} of ${c.km} km.`:'')))}
  along(B,feats,r.profile);climate(B,r);B.append(wxb);weather(wxb,r.start[1],r.start[0]);wikiStory(B,r);
  if(r.places.length){B.append(el('h4',null,'On and near this trail'));const p=el('div','pois');r.places.forEach(q=>p.append(poi(q)));B.append(p)}
  if(r.nearby.length){B.append(el('h4',null,'Nearby trails'));const n=el('div','grid tight');const sn=new Set([name]);r.nearby.filter(q=>!q.name||!sn.has(q.name)&&sn.add(q.name)).forEach(q=>n.append(tcard(q)));if(n.children.length)B.append(n);else B.lastChild.remove()}
  if(c.named)conds(B,c.id);
  xnear(B,r.start,c.id);
  B.append(el('div','note','Route data from OpenStreetMap contributors. Not checked on the ground: confirm access, permits and conditions before you go.'));f.append(B);show(f);sectionNav(B);
  clearSel();map.getSource('sel').setData({type:'Feature',properties:{color:col},geometry:r.geom});const P=r.geom.coordinates;
  if(P.length===1){mk('s',P[0][0]);mk('e',P[0][P[0].length-1])}
  map.fitBounds([[c.bbox[0],c.bbox[1]],[c.bbox[2],c.bbox[3]]],{padding:pad(),maxZoom:15,duration:900})}
async function openPlace(id){let r;try{r=await api('place',{pid:id})}catch(e){location.hash='';return}if(!r){location.hash='';return}
  const p=r.card,k=KI[p.kind]||KI.place,f=document.createDocumentFragment(),col=p.kind==='water'?'#2b8fd6':p.kind==='fort'?'#7A5230':'#151A16';
  f.append(hero(thumb([p.x,p.y,p.x,p.y],[],col,960,412,true),p.name||'Unnamed',[p.region,p.collection,p.country].filter((v,i,a)=>v&&a.indexOf(v)===i).join(', '),p.ele!=null?ms('plc',k[1].split(' ')[0],fmt(p.ele),'m'):null));
  const B=el('div','dbody'),st=el('div','stats');st.append(stat(p.ele!=null?fmt(p.ele)+' m':'–','Elevation'),stat(k[1],'Type'),stat(r.nearby.length+'','Trails nearby'),stat(p.y.toFixed(4)+', '+p.x.toFixed(4),'Lat, long'));st.lastChild.firstChild.style.fontSize='.95em';B.append(st);
  const A=el('div','acts'),g=el('a','btn pri','Directions');g.href=`https://www.google.com/maps/dir/?api=1&destination=${p.y},${p.x}`;g.target='_blank';g.rel='noopener';
  const e=el('a','btn','Open in Google Earth');e.href=`https://earth.google.com/web/@${p.y},${p.x},${p.ele||0}a,3000d,35y,0h,60t,0r`;e.target='_blank';e.rel='noopener';A.append(g,e);B.append(A);
  if(r.description&&!/^OpenStreetMap /.test(r.description))B.append(el('p','desc',r.description));parkNote(B,r.park_name,r.access);gallery(B,r.photos);wikiStory(B,r);climate(B,r);
  if(r.nearby.length){B.append(el('h4',null,'Trails nearby'));const n=el('div','grid tight');r.nearby.forEach(q=>n.append(tcard(q)));B.append(n)}
  if(r.places.length){B.append(el('h4',null,'Other places nearby'));const n=el('div','pois');r.places.forEach(q=>n.append(poi(q)));B.append(n)}
  f.append(B);show(f);sectionNav(B);clearSel();selMk.push(new maplibregl.Marker({color:col}).setLngLat([p.x,p.y]).addTo(map));map.flyTo({center:[p.x,p.y],zoom:Math.max(map.getZoom(),12.5),duration:900})}
/* ---------- season, park and background, from the enriched data ---------- */
const MONL=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
function bestSet(s){const set=new Set();for(const part of (s||'').split(',')){const[a,b]=part.trim().split('–').map(x=>MONL.indexOf(x.trim().slice(0,3)));if(a==null||a<0)continue;if(b==null||b<0){set.add(a);continue}for(let i=a,n=0;n<12;i=(i+1)%12,n++){set.add(i);if(i===b)break}}return set}
function climate(B,r){const cm=r.climate_monthly;if(!Array.isArray(cm)||cm.length!==12)return;B.append(el('h4',null,'When to go'));
  const extra=(r.best_time_note||'').split('. ').map(s=>s.replace(/\.$/,'')).filter(s=>s&&!/^Best months|^Based on NASA/.test(s)),lead=el('p','desc');
  if(r.best_months){lead.append('Best months: ',el('b',null,r.best_months),'. ')}if(extra.length)lead.append(extra.join('. ')+'.');if(lead.childNodes.length)B.append(lead);
  const best=bestSet(r.best_months),W=640,H=214,cw=W/12,lo=Math.min(...cm.map(m=>m[0])),hi=Math.max(...cm.map(m=>m[1])),mr=Math.max(1,...cm.map(m=>m[2])),ty=v=>30+(1-(v-lo)/Math.max(1,hi-lo))*62,box=el('div','chart clim'),svg=sv('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':'Monthly temperature range and rainfall'});
  cm.forEach(([a,b,rn],i)=>{const x=i*cw,cx=x+cw/2,g=sv('g',{}),t=sv('title',{});t.textContent=`${MONL[i]}: ${a} to ${b}°C, about ${fmt(rn)} mm of rain`;g.append(t);
    if(best.has(i))g.append(sv('rect',{x:x+2,y:4,width:cw-4,height:H-8,rx:8,fill:'rgba(91,127,75,.16)'}));else g.append(sv('rect',{x,y:0,width:cw,height:H,fill:'transparent'}));
    const rh=rn/mr*58;g.append(sv('rect',{x:cx-11,y:178-rh,width:22,height:Math.max(1,rh),rx:3,fill:'#2c7fb8',opacity:.75}));
    const rl=sv('text',{x:cx,y:172-rh,'text-anchor':'middle',class:'cl-s'});rl.textContent=rn>=1?fmt(rn):'';g.append(rl);
    g.append(sv('rect',{x:cx-5,y:ty(b),width:10,height:Math.max(6,ty(a)-ty(b)),rx:5,fill:'#1F6B45'}));
    const th=sv('text',{x:cx,y:ty(b)-5,'text-anchor':'middle',class:'cl-t'});th.textContent=b+'°';const tl=sv('text',{x:cx,y:ty(a)+13,'text-anchor':'middle',class:'cl-s'});tl.textContent=a+'°';g.append(th,tl);
    const ml=sv('text',{x:cx,y:H-10,'text-anchor':'middle',class:'cl-m'+(best.has(i)?' on':'')});ml.textContent=MONL[i];g.append(ml);svg.append(g)});
  const lg=el('div','cl-leg');lg.append(el('span','t','Daily low to high, °C'),el('span','r','Rain, mm a month'));if(best.size)lg.append(el('span','b','Best months'));box.append(svg,lg);
  B.append(box,el('div','note','Typical conditions from NASA POWER 30-year climate normals, adjusted for altitude. A guide to the season, not a forecast.'))}
function accessBits(d,a){if(a.mode)d.append(el('span','acc-mode','How to visit: '+a.mode));if(a.url){const l=el('a','lnk',a.url_label||'Official website');l.href=a.url;l.rel='noopener';l.target='_blank';const c=el('span','acc-link');c.append(l);d.append(c)}}
function parkNote(B,name,a){if(!name)return;const d=el('div','callout');
  if(a&&a.note){d.classList.add('strict');d.append(el('b',null,'Inside '+name+'. '),a.note,' Confirm with the park that this route is open to you before you go.');accessBits(d,a)}
  else if(a&&a.strict){d.classList.add('strict');d.append(el('b',null,'Inside '+name+'. '),'This is a protected area with its own entry rules. A line on the map is not permission to walk it: confirm with the park office that this route is open before you go.');accessBits(d,a)}
  else d.append(el('b',null,'Inside '+name+'. '),'Protected areas often need a permit or entry ticket, and some trails close by season. Check with the forest department before you go.');
  B.append(d)}
function wikiStory(B,r){if(!r.story||!r.wiki_url)return;let s=r.story,near=false;const m=s.match(/^Landmark along\/near this route — [^:]+:\s*/);if(m){s=s.slice(m[0].length);near=true}
  B.append(el('h4',null,near?'Near this route':'Background'));const w=el('div','story'),p=el('p',null,s),c=el('p','cite'),a=el('a',null,'Wikipedia: '+(r.wiki_title||'article'));a.href=r.wiki_url;a.target='_blank';a.rel='noopener';
  if(near)w.append(el('b','st',r.wiki_title));w.append(p);if(s.length>420){p.classList.add('clamp');const b=el('button','lnk','Read more');b.onclick=()=>{const o=p.classList.toggle('clamp');b.textContent=o?'Read more':'Show less'};w.append(b)}
  c.append('Text from ',a,', used under CC BY-SA 4.0.');w.append(c);B.append(w)}
function route(force){const m=location.hash.match(/^#([tp])\/(\d+)/),d=location.hash.slice(1);if(!map.getSource('sel'))return;
  if(m){m[1]==='t'?openTrail(+m[2]):openPlace(+m[2]);return}
  if(DOCS[d]){clearSel();openDoc(d);return}
  document.title='Bro Knows A Trail: free trek and hiking maps across 103 countries';
  const was=S.view;clearSel();if(S.home&&S.tab==='trails'){setView('home');drawHome();const s=d&&document.getElementById(d);if(s&&s.closest('#land'))s.scrollIntoView({behavior:'smooth'});return}
  setView('list');if(force||was!=='list'||!$('#list').children.length)load(true)}
addEventListener('hashchange',()=>route());$('#home-link').onclick=e=>{e.preventDefault();goHome()};

/* ---------- search ---------- */
const Q=$('#q'),SG=$('#sug');let sgT,sgN=0;
Q.addEventListener('input',()=>{clearTimeout(sgT);const v=Q.value.trim();if(v.length<2){SG.hidden=true;return}sgT=setTimeout(async()=>{const n=++sgN,r=await api('suggest',{q:v}).catch(()=>[]);if(n!==sgN)return;SG.textContent='';
  for(const s of r){const d=el('div'),e=el('em',s.t,s.t==='area'?'Region':s.t);d.append(e,el('span',null,s.name),el('small',null,[s.meta,s.t==='area'?'':s.collection].filter(Boolean).join(', ')));
    d.onmousedown=ev=>{ev.preventDefault();SG.hidden=true;Q.blur();if(s.t==='area'){openRegion(s.name)}else location.hash=(s.t==='trail'?'t/':'p/')+s.id};SG.append(d)}
  SG.hidden=!r.length},160)});
Q.addEventListener('keydown',e=>{if(e.key==='Enter'&&Q.value.trim()){S.q=Q.value.trim();S.home=false;SG.hidden=true;setView('list');if(S.tab==='saved')setTab('trails');map.fitBounds([[66,5],[98,37]],{duration:600});drawFilters();listSoon(700)}if(e.key==='Escape')SG.hidden=true});
Q.addEventListener('blur',()=>setTimeout(()=>SG.hidden=true,150));

api('areas').then(a=>{S.areas=a;buildRegMenu();drawShelves();drawFilters();if(S.home&&location.hash.length<2&&document.body.classList.contains('landing'))drawHome();const go=()=>{regionMarkers();route()};map.getSource('sel')?go():map.once('load',go)});
drawFilters();

/* ---------- landing chrome ---------- */
document.querySelectorAll('.go-map').forEach(b=>b.onclick=()=>goTab('trails'));
$('#go-scouted').onclick=()=>pick(PICKS.find(p=>p.coll));
document.querySelectorAll('#foot [data-go]').forEach(a=>a.onclick=e=>{e.preventDefault();goTab(a.dataset.go)});
document.querySelectorAll('#foot [data-home]').forEach(a=>a.onclick=()=>{S.home=true;S.tab='trails'});
try{localStorage.removeItem('bkat.notice')}catch(e){}

/* ---------- navigation ---------- */
const TOP=$('#top'),RBTN=$('#reg-btn'),RMENU=$('#reg-menu'),MBTN=$('#menu-btn');
function solid(){TOP.classList.toggle('solid',S.view!=='home'||$('#site').scrollTop>24)}
$('#site').addEventListener('scroll',solid,{passive:true});
/* ---------- one scroll moment: a dotted route down the left margin that draws as you read ---------- */
(function(){const L=$('#land'),SC=$('#site');if(!L)return;const svg=sv('svg',{id:'tline','aria-hidden':'true'});L.append(svg);let H=0,W=0,top=0,pts=[],way=[],mask=null,head=null,raf=0;const still=matchMedia('(prefers-reduced-motion: reduce)').matches;
  const xa=y=>W*.5+W*.2*Math.sin(y/250)+W*.07*Math.sin(y/90+1);
  function build(){const first=$('#l-picks'),bands=[...L.querySelectorAll('.band')],wrap=first&&$('.wrap',first);if(!first||!bands.length)return;
    W=Math.min(260,(L.clientWidth-wrap.clientWidth)/2);if(W<110||L.offsetParent===null){svg.style.display='none';return}
    const last=bands[bands.length-1];top=first.offsetTop+30;H=last.offsetTop+last.offsetHeight-top-40;if(H<400)return;
    svg.style.cssText=`display:block;top:${top}px;width:${W}px;height:${H}px`;svg.setAttribute('viewBox',`0 0 ${W} ${H}`);svg.textContent='';
    let d='';for(let y=0;y<=H;y+=20)d+=(y?'L':'M')+xa(y).toFixed(1)+' '+y;
    const defs=sv('defs'),m=sv('mask',{id:'tlm',maskUnits:'userSpaceOnUse',x:0,y:0,width:W,height:H});mask=sv('path',{d,fill:'none',stroke:'#fff','stroke-width':14,pathLength:1,'stroke-dasharray':1,'stroke-dashoffset':still?0:1});m.append(mask);defs.append(m);
    svg.append(defs,sv('path',{d,class:'tl-g'}),sv('path',{d,class:'tl-d',mask:'url(#tlm)'}));
    way=bands.map(b=>{const h=$('h2',b);if(!h)return null;const y=b.offsetTop+h.offsetTop+h.offsetHeight/2-top;if(y<0||y>H)return null;const c=sv('circle',{cx:xa(y),cy:y,r:7,class:'tl-w'});svg.append(c);return [y,c]}).filter(Boolean);
    svg.append(sv('circle',{cx:xa(0),cy:0,r:8,class:'tl-s'}));head=sv('circle',{r:6,class:'tl-h'});svg.append(head);paint()}
  function paint(){raf=0;if(!mask||svg.style.display==='none')return;const y=still?H:Math.max(0,Math.min(H,SC.scrollTop+SC.clientHeight*.62-top));mask.setAttribute('stroke-dashoffset',(1-y/H).toFixed(4));
    head.setAttribute('cx',xa(y));head.setAttribute('cy',y);head.style.opacity=y>4&&y<H-4?1:0;for(const [wy,c] of way)c.classList.toggle('on',y>=wy)}
  SC.addEventListener('scroll',()=>{if(!raf)raf=requestAnimationFrame(paint)},{passive:true});let bt;new ResizeObserver(()=>{clearTimeout(bt);bt=setTimeout(build,120)}).observe(L);})();
function regOpen(o){RMENU.hidden=!o;RBTN.setAttribute('aria-expanded',o)}
function closeMenus(){regOpen(false);document.body.classList.remove('menu-open');MBTN.setAttribute('aria-expanded',false)}
RBTN.onclick=e=>{e.stopPropagation();regOpen(RMENU.hidden)};
MBTN.onclick=e=>{e.stopPropagation();const o=!document.body.classList.contains('menu-open');if(o&&window.BKASites&&!$('#nav .nsites')){const S=window.BKASites,b=el('div','nsites');b.append(el('p',null,'More from Bro Knows A Spot'));S.items.filter(i=>i!==S.cur).forEach(i=>{const a=el('a');a.href=i.href;a.dataset.k=i.k;const ic=el('i');ic.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true">'+i.ic+'</svg>';const t=el('span');t.append(el('b',null,i.t),el('small',null,i.d));a.append(ic,t);b.append(a)});$('#nav .nmore').before(b)}document.body.classList.toggle('menu-open',o);MBTN.setAttribute('aria-expanded',o);if(!o)regOpen(false)};
document.addEventListener('click',e=>{if(!e.target.closest('#nav'))closeMenus()});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&(!RMENU.hidden||document.body.classList.contains('menu-open'))){const f=!RMENU.hidden?RBTN:MBTN;closeMenus();f.focus()}});
document.querySelectorAll('#nav .nmore a').forEach(a=>a.addEventListener('click',closeMenus));
$('#hs-btn').onclick=()=>{if(S.view!=='home'){goHome()}$('#site').scrollTo({top:0,behavior:'smooth'});setTimeout(()=>Q.focus({preventScroll:true}),S.view==='home'?250:600)};
const RPH={Nepal:'r-np',Bhutan:'r-bt',Cambodia:'r-kh',Thailand:'r-th',Vietnam:'r-vn',Laos:'r-lao',Mongolia:'r-mg','Sri Lanka':'lk',Karnataka:'hero',Maharashtra:'sahy','Himachal Pradesh':'r-hp',Uttarakhand:'short',Kerala:'falls',Ladakh:'r-la','Jammu and Kashmir':'r-jk',Sikkim:'r-sk','Tamil Nadu':'r-tn','Arunachal Pradesh':'r-ar','West Bengal':'r-wb','Bagdogra area':'r-wb',Meghalaya:'r-ml',Gujarat:'r-gj','Andhra Pradesh':'r-ap',Mizoram:'r-mz',"Goa":"r-ga","Puducherry":"r-py","Tripura":"r-tr","Uttar Pradesh":"r-up","Dadra and Nagar Haveli and Daman and Diu":"r-dn","Chhattisgarh":"r-cg","Delhi":"r-dl","Haryana":"r-hr","Madhya Pradesh":"r-mp","Odisha":"r-od","Punjab":"r-pb","Rajasthan":"r-rj","Telangana":"r-tg",'Dehradun area':'short',"Andaman and Nicobar":"r-an","Assam":"r-as","Bihar":"r-br","Chandigarh":"r-ch","Jharkhand":"r-jh","Lakshadweep":"r-ld","Manipur":"r-mn","Nagaland":"r-nl",'Kyrgyzstan':'r-kg','Tajikistan':'r-tj','Pakistan':'r-pk','Taiwan':'r-tw','Kazakhstan':'r-kz','Malaysia':'r-my','Philippines':'r-ph','Morocco':'r-ma','Tanzania':'r-tz','Kenya':'r-ke','South Africa':'r-za','Ethiopia':'r-et','Uganda':'r-ug','Namibia':'r-na','Rwanda':'r-rw','Lesotho':'r-ls','Malawi':'r-mw','Mauritius':'r-mu','Seychelles':'r-sc','Cape Verde':'r-cv','Australia':'r-au','United States':'r-us','Canada':'r-ca','Mexico':'r-mx','Greenland':'r-gl','Switzerland':'r-che','Austria':'r-at','Portugal':'r-pt','Slovenia':'r-si','Romania':'r-ro','Greece':'r-gr','Croatia':'r-cro','Scotland':'r-sct','Georgia':'r-ge','Iceland':'r-is','New Zealand':'r-nz','Brazil':'r-bra','Chile':'r-chl','Colombia':'r-co','Argentina':'r-arg','Ecuador':'r-ec','Bolivia':'r-bo','Peru':'r-pe','Uruguay':'r-uy','Venezuela':'r-ve','Paraguay':'r-pry','Suriname':'r-sr','Guyana':'r-gy','Costa Rica':'r-cr','Cuba':'r-cu','Panama':'r-pa','Nicaragua':'r-ni','Guatemala':'r-gt','Honduras':'r-hn','El Salvador':'r-sv','Jamaica':'r-jm','Belize':'r-bz','Spain':'r-es','Norway':'r-no','Sweden':'r-se','Finland':'r-fi','Czech Republic':'r-cz','Turkey':'r-tur','Indonesia':'r-id','South Korea':'r-kr','Slovakia':'r-svk','Ireland':'r-ie','Bulgaria':'r-bg','Serbia':'r-rs','Wales':'r-wls','Bosnia-Herzegovina':'r-ba','Albania':'r-al','Armenia':'r-am','Azerbaijan':'r-az','Montenegro':'r-me','Uzbekistan':'r-uz','North Macedonia':'r-mk','Jordan':'r-jo','Canary Islands':'r-ic','Madagascar':'r-mdg','Dominican Republic':'r-do','Papua New Guinea':'r-pg','French Polynesia':'r-pf','Fiji':'r-fj','Faroe Islands':'r-fo','Bahamas':'r-bs','Germany':'r-de','France':'r-fr','Italy':'r-it','Poland':'r-pl','England':'r-eng','Russia':'r-ru','Japan':'r-jp','China':'r-cn'},RTOP={};
function buildRegMenu(){RMENU.textContent='';const A=S.areas.filter(a=>a.trails&&!/scouted/i.test(a.collection)).sort((x,y)=>(y.trail_km||0)-(x.trail_km||0));
  const prev=el('div','mprev'),ph=el('button','mph'),pimg=el('img'),pcap=el('span','mcap'),pname=el('b'),pctry=el('small'),pst=el('dl','mstat'),ptop=el('div','mtop'),pgo=el('button','btn pri'),pcr=el('small','mcr');
  pimg.alt='';pcap.append(pname,pctry);ph.append(pimg,pcap);prev.append(ph,pst,ptop,pgo,pcr);let cur=null,tm=0;
  const go=a=>{closeMenus();openRegion(a.collection)},
  tops=a=>{const L=RTOP[a.collection];ptop.textContent='';ptop.append(el('h3',null,'Top trails'));if(!L){ptop.append(el('p','mwait','Finding the best ones…'));return}
    if(!L.length){ptop.append(el('p','mwait','No named trails yet. Browse the mapped paths.'));return}
    L.forEach(c=>{const l=el('a','mt');l.href='#t/'+c.id;l.append(el('i','d '+(c.difficulty||'')),el('span',null,c.name),el('small',null,c.km+' km'));l.onclick=closeMenus;ptop.append(l)})},
  show=a=>{if(cur===a)return;cur=a;RMENU.querySelectorAll('.mi.on').forEach(b=>b.classList.remove('on'));if(a._b)a._b.classList.add('on');
    const k=RPH[a.collection];ph.classList.toggle('nop',!k);ph.classList.remove('in');if(k){pimg.src='photos/t/'+k+'.webp';requestAnimationFrame(()=>ph.classList.add('in'))}else pimg.removeAttribute('src');
    pname.textContent=a.collection;pctry.textContent=a.country&&a.country!==a.collection?a.country:'';pcr.textContent=k?cred(k):'';
    pst.textContent='';[[fmt(a.trails),'trails'],[fmt(a.trail_km||0),'km'],[fmt(a.places||0),'places']].forEach(([v,l])=>{const d=el('div');d.append(el('dt',null,l),el('dd',null,v));pst.append(d)});
    pgo.textContent='Explore '+a.collection;pgo.onclick=()=>go(a);ph.onclick=()=>go(a);ph.setAttribute('aria-label','Explore '+a.collection);tops(a);
    if(!RTOP[a.collection]){clearTimeout(tm);tm=setTimeout(()=>api('explore',{coll:a.collection,named_only:true,sort:'best',lim:4}).then(r=>{RTOP[a.collection]=r.items||[];if(cur===a)tops(a)}).catch(()=>{RTOP[a.collection]=[];if(cur===a)tops(a)}),140)}},
  item=(a,short)=>{const b=el('button','mi'),k=RPH[a.collection];a._b=b;if(k){const i=el('img','mth');i.src='photos/t-'+k+'.jpg';i.alt='';i.loading='lazy';b.append(i)}else{const i=el('img','mth star');i.src='brand/star-cream.svg';i.alt='';b.append(i)}
    b.append(el('span',null,a.collection),el('small',null,fmt(a.trail_km||0)+(short?'':' km')));b.title=a.collection+', '+fmt(a.trail_km||0)+' km of trail';b.onclick=()=>go(a);b.onmouseenter=b.onfocus=()=>show(a);return b},
  col=(t,list,cls)=>{const c=el('div','mcol '+(cls||''));c.append(el('h3',null,t));const g=el('div','mlist');list.forEach(a=>g.append(item(a,cls==='wide')));c.append(g);return c};
  const ind=A.filter(a=>a.country==='India'&&!/area$/i.test(a.collection)),out=A.filter(a=>a.country!=='India'),near=A.filter(a=>a.country==='India'&&/area$/i.test(a.collection));
  const side=el('div','mside');if(out.length)side.append(col('Beyond India',out));if(near.length)side.append(col('Weekend bases',near));
  const foot=el('div','mfoot'),all=el('button','btn pri','Open the whole map'),sc=el('button','btn','Scouted by us');all.onclick=()=>{closeMenus();goTab('trails')};sc.onclick=()=>{closeMenus();pick(PICKS.find(p=>p.coll))};
  foot.append(el('span',null,`${fmt(A.reduce((n,a)=>n+Number(a.trails),0))} trails in ${A.length} regions. Point at one to preview it.`),sc,all);
  RMENU.append(prev,side,col('India, by kilometres of trail',ind,'wide'),foot);
  RMENU._first=()=>show(A.find(a=>a.collection===S.coll)||A.find(a=>a.collection==='Karnataka')||A[0])}
RBTN.addEventListener('click',()=>requestAnimationFrame(()=>{if(RMENU.hidden)return;RMENU._first&&RMENU._first();RMENU.style.right='';if(getComputedStyle(RMENU).position!=='absolute')return;const r=RMENU.getBoundingClientRect();if(r.left<16)RMENU.style.right=(parseFloat(getComputedStyle(RMENU).right)-(16-r.left))+'px'}));
solid();

/* phones: one thing at a time. Full list by default with a map strip; the switch opens the map full screen. */
function mfull(on){const b=document.body,t=document.getElementById('mtog'),L=S.view==='list';b.dataset.view=S.view||'';if(on===undefined)on=!b.classList.contains(L?'mlist':'mfull');b.classList.toggle('mfull',!L&&!!on);b.classList.toggle('mlist',L&&!!on);if(t){t.querySelector('span').textContent=L?(on?'Map':'List'):on?'Details':'Map';t.setAttribute('aria-pressed',on?'true':'false')}if(L&&!on){const l=document.getElementById('list');if(l)l.scrollLeft=0}}
(function(){const t=document.createElement('button');t.id='mtog';t.type='button';t.innerHTML='<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 4 3 6.5v13L9 17l6 2.5 6-2.5v-13L15 6.5 9 4Zm0 0v13m6-10.500v13"/></svg><span>Map</span>';t.onclick=()=>mfull();document.body.append(t);
 {const l=document.getElementById('list');let tm,cur;if(l)l.addEventListener('scroll',()=>{if(innerWidth>900||S.view!=='list'||document.body.classList.contains('mlist'))return;clearTimeout(tm);tm=setTimeout(()=>{const mid=innerWidth/2;let best,bd=1e9;l.querySelectorAll('.card').forEach(c=>{const r=c.getBoundingClientRect(),d=Math.abs((r.left+r.right)/2-mid);if(d<bd){bd=d;best=c}});if(best&&best!==cur){cur=best;best.onmouseenter&&best.onmouseenter()}},140)},{passive:true})}
 const mw=document.getElementById('mapwrap');if(mw)mw.addEventListener('click',e=>{if(innerWidth<=900&&S.view!=='list'&&!document.body.classList.contains('mfull')&&!document.body.classList.contains('landing')&&!e.target.closest('button,a,.maplibregl-ctrl,.maplibregl-marker,.rb'))mfull(true)},true);
 const fold=()=>{if(innerWidth<=900)document.querySelectorAll('.maplibregl-ctrl-attrib.maplibregl-compact-show').forEach(a=>a.classList.remove('maplibregl-compact-show'))};setTimeout(fold,2500);setTimeout(fold,6000)})();

/* region links from the crawlable pages: /#r/<region name> opens that region on the map */
(function(){const go=()=>{const m=location.hash.match(/^#r\/(.+)/);if(!m)return;let n;try{n=decodeURIComponent(m[1])}catch(e){return}let k=0;const t=setInterval(()=>{if(++k>60)return clearInterval(t);if(S.areas&&S.areas.length&&map.getSource('sel')){clearInterval(t);history.replaceState(null,'',location.pathname);openRegion(n)}},300)};go();addEventListener('hashchange',go)})();

/* count trail and place views (cookie-free GoatCounter on our own server) */
addEventListener('hashchange',()=>{const m=location.hash.match(/^#([tp])\/(\d+)/);if(m&&window.goatcounter&&window.goatcounter.count)window.goatcounter.count({path:location.host+'/'+(m[1]==='t'?'trail':'place')+'/'+m[2]})});

/* offline saved trails (#110): a service worker keeps each saved trail's data, photos and map tiles */
function tileTemplates(){const T=[],add=(n,a,b)=>{const src=map.getSource(n);if(src&&src.tiles&&src.tiles[0])T.push({url:src.tiles[0],minzoom:a,maxzoom:b})};
  add('omt',9,14);add('trails',10,14);add('feat',11,14);add('places',10,14);return T}
function offline(id,on){const sw=navigator.serviceWorker&&navigator.serviceWorker.controller;if(!sw)return;
  sw.postMessage(on?{type:'offline-save',id,templates:tileTemplates()}:{type:'offline-drop',id})}
if('serviceWorker' in navigator&&(location.protocol==='https:'||location.hostname==='127.0.0.1')){
  navigator.serviceWorker.register('/sw.js').then(()=>navigator.serviceWorker.ready).then(async()=>{
    // saved before offline existed? store them now, a few at a time
    const c=await caches.open('bkat-data');const todo=[];for(const id of SAVED)if(!await c.match('/offline/'+id))todo.push(id);
    const go=()=>{const id=todo.shift();if(id==null)return;offline(id,true);setTimeout(go,4000)};
    if(navigator.serviceWorker.controller)map.loaded()?go():map.once('idle',go)}).catch(()=>{});
  navigator.serviceWorker.addEventListener('message',e=>{if(e.data&&e.data.type==='offline-ready'){const b=document.querySelector('.dbody .offl[data-id="'+e.data.id+'"]');if(b)b.hidden=false}});
}
addEventListener('offline',()=>document.documentElement.classList.add('is-offline'));addEventListener('online',()=>document.documentElement.classList.remove('is-offline'));
if(!navigator.onLine)document.documentElement.classList.add('is-offline');
