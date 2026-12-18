/* Windy-style ocean layer for MapLibre: colour field (waves / swell period / wind) + animated flow particles,
   a forecast time slider and a value readout under the cursor. Data: Open-Meteo Marine + Forecast (open source).
   Land mask: Natural Earth 1:10m land, clipped to the region (land.json). */
'use strict';
const OceanMap=(function(){
  const G0={lon0:64,lat0:1,step:1.5,nx:23,ny:17,
    mask:['11111111111111111111111','11111111111111111111111','11111111111111111111110','11111111111111111111111','11111111111011111111111',
          '11111111101011111111111','11111111100111111111111','11111111000111111111111','11111111000111111111111','11111111000111111111111',
          '11111110000011111111111','11111110000001111111100','11111110000000111111100','11111110000000001111000','11110000000000001110000',
          '11110000000000000000000','11000000000000000000000']};   // row 0 = southernmost (lat0)
  // sample every other point (3° grid) to stay well inside Open-Meteo's free rate limits; bilinear + particles keep it smooth
  const G={lon0:64,lat0:1,step:3,nx:12,ny:9,mask:G0.mask.filter((_,j)=>j%2===0).map(r=>[...r].filter((_,i)=>i%2===0).join(''))};
  const BB={W:G.lon0-G.step/2,E:G.lon0+(G.nx-1)*G.step+G.step/2,S:G.lat0-G.step/2,N:G.lat0+(G.ny-1)*G.step+G.step/2};
  const RAD=Math.PI/180,TAU=Math.PI*2;
  const LAYERS={
    waves:{label:'Waves',unit:'m',min:0,max:4,stops:[[0,'#1E2F6B'],[.4,'#24529A'],[.8,'#1F86A8'],[1.2,'#25A88C'],[1.6,'#6CBF55'],[2,'#C9C845'],[2.5,'#EBA33A'],[3,'#E3643B'],[3.6,'#C93B62'],[4,'#8E2D8C']],ticks:[0,1,2,3,4]},
    period:{label:'Swell period',unit:'s',min:4,max:18,stops:[[4,'#22306E'],[6,'#2A5E9E'],[8,'#2B8FA8'],[10,'#2FAE8A'],[12,'#86C24E'],[14,'#E2C03E'],[16,'#E98738'],[18,'#D44A4A']],ticks:[4,8,12,16]},
    wind:{label:'Wind',unit:'km/h',min:0,max:60,stops:[[0,'#2E3D8F'],[8,'#3270B4'],[15,'#2DA3B0'],[22,'#3DB77D'],[30,'#99C847'],[38,'#E5C23B'],[46,'#EA8734'],[54,'#D2414C'],[60,'#9B2F86']],ticks:[0,15,30,45,60]}
  };
  const S={map:null,layer:'waves',ti:0,times:[],wave:null,wind:null,land:null,lw:0,lh:0,heat:null,flow:null,fctx:null,parts:[],moving:false,raf:0,playing:null,onTime:null,ready:false};
  const lut={};
  for(const [k,L] of Object.entries(LAYERS)){const c=document.createElement('canvas');c.width=256;c.height=1;const x=c.getContext('2d'),g=x.createLinearGradient(0,0,256,0);
    for(const [v,col] of L.stops)g.addColorStop((v-L.min)/(L.max-L.min),col);x.fillStyle=g;x.fillRect(0,0,256,1);lut[k]=x.getImageData(0,0,256,1).data;L.grad=`linear-gradient(90deg,${L.stops.map(([v,c])=>`${c} ${((v-L.min)/(L.max-L.min)*100).toFixed(1)}%`).join(',')})`}

  /* ── grid points ─────────────────────────── */
  const wpts=[];for(let j=0;j<G.ny;j++)for(let i=0;i<G.nx;i++)if(G.mask[j][i]==='1')wpts.push([i,j]);
  const vpts=wpts;
  const lon=i=>+(G.lon0+i*G.step).toFixed(2),lat=j=>+(G.lat0+j*G.step).toFixed(2);

  async function fetchWaves(){
    const q=`latitude=${wpts.map(p=>lat(p[1]))}&longitude=${wpts.map(p=>lon(p[0]))}&hourly=wave_height,wave_direction,wave_period,swell_wave_period&forecast_days=3&timeformat=unixtime&timezone=GMT`;
    const d=await getJSON('https://marine-api.open-meteo.com/v1/marine?'+q);
    const nt=d[0].hourly.time.length,n=G.nx*G.ny;S.times=d[0].hourly.time;
    const H=[],U=[],V=[],P=[];
    for(let t=0;t<nt;t++){const h=new Float32Array(n).fill(NaN),u=h.slice(),v=h.slice(),p=h.slice();
      wpts.forEach(([i,j],k)=>{const o=d[k].hourly,idx=j*G.nx+i,hh=o.wave_height[t],dd=o.wave_direction[t];if(hh==null||dd==null)return;
        h[idx]=hh;const go=(dd+180)*RAD;u[idx]=Math.sin(go);v[idx]=Math.cos(go);p[idx]=o.swell_wave_period[t]??o.wave_period[t]??8});
      H.push(fill(h));U.push(fill(u));V.push(fill(v));P.push(fill(p))}
    S.wave={H,U,V,P};
  }
  async function fetchWind(){
    const q=`latitude=${vpts.map(p=>lat(p[1]))}&longitude=${vpts.map(p=>lon(p[0]))}&hourly=wind_speed_10m,wind_direction_10m&forecast_days=3&timeformat=unixtime&timezone=GMT`;
    const d=await getJSON('https://api.open-meteo.com/v1/forecast?'+q);
    const nt=S.times.length,n=G.nx*G.ny,tidx=new Map(d[0].hourly.time.map((t,i)=>[t,i]));const Sp=[],U=[],V=[];
    for(let t=0;t<nt;t++){const s=new Float32Array(n).fill(NaN),u=s.slice(),v=s.slice(),ti=tidx.get(S.times[t])??t;
      vpts.forEach(([i,j],k)=>{const o=d[k].hourly,idx=j*G.nx+i,ws=o.wind_speed_10m[ti],wd=o.wind_direction_10m[ti];if(ws==null)return;
        s[idx]=ws;const go=(wd+180)*RAD;u[idx]=Math.sin(go)*ws;v[idx]=Math.cos(go)*ws});
      Sp.push(fill(s,6));U.push(fill(u,6));V.push(fill(v,6))}
    S.wind={S:Sp,U,V};
  }
  // push values into empty (land / unsampled) cells so coastal pixels and particles have data
  function fill(a,passes=2){
    for(let p=0;p<passes;p++){const b=a.slice();let any=false;
      for(let j=0;j<G.ny;j++)for(let i=0;i<G.nx;i++){const k=j*G.nx+i;if(!isNaN(a[k]))continue;let s=0,c=0;
        for(let dj=-1;dj<=1;dj++)for(let di=-1;di<=1;di++){const ii=i+di,jj=j+dj;if(ii<0||jj<0||ii>=G.nx||jj>=G.ny)continue;const v=a[jj*G.nx+ii];if(!isNaN(v)){s+=v;c++}}
        if(c){b[k]=s/c;any=true}}
      a=b;if(!any)break}
    return a;
  }
  function bil(a,lo,la){
    const x=(lo-G.lon0)/G.step,y=(la-G.lat0)/G.step;if(x<0||y<0||x>G.nx-1||y>G.ny-1)return NaN;
    const i=Math.min(G.nx-2,Math.floor(x)),j=Math.min(G.ny-2,Math.floor(y)),fx=x-i,fy=y-j,k=j*G.nx+i;
    const a00=a[k],a10=a[k+1],a01=a[k+G.nx],a11=a[k+G.nx+1];
    if(isNaN(a00)||isNaN(a10)||isNaN(a01)||isNaN(a11)){const vs=[[a00,(1-fx)*(1-fy)],[a10,fx*(1-fy)],[a01,(1-fx)*fy],[a11,fx*fy]].filter(v=>!isNaN(v[0]));if(!vs.length)return NaN;let s=0,w=0;for(const [v,ww] of vs){s+=v*ww;w+=ww}return w?s/w:vs[0][0]}
    return a00*(1-fx)*(1-fy)+a10*fx*(1-fy)+a01*(1-fx)*fy+a11*fx*fy;
  }
  function sample(lo,la){
    const t=S.ti;
    if(S.layer==='wind'&&S.wind){const u=bil(S.wind.U[t],lo,la),v=bil(S.wind.V[t],lo,la),s=bil(S.wind.S[t],lo,la);return{val:s,u:u/Math.max(1,Math.hypot(u,v)),v:v/Math.max(1,Math.hypot(u,v)),spd:s}}
    if(!S.wave)return null;
    const u=bil(S.wave.U[t],lo,la),v=bil(S.wave.V[t],lo,la),m=Math.hypot(u,v)||1,p=bil(S.wave.P[t],lo,la),h=bil(S.wave.H[t],lo,la);
    return{val:S.layer==='period'?p:h,u:u/m,v:v/m,spd:p,h,p};
  }

  /* ── land mask ───────────────────────────── */
  async function loadLand(){
    const gj=await fetch('land.json').then(r=>r.json());const res=.015;
    S.lw=Math.round((BB.E-BB.W)/res);S.lh=Math.round((BB.N-BB.S)/res);
    const c=document.createElement('canvas');c.width=S.lw;c.height=S.lh;const x=c.getContext('2d');x.fillStyle='#000';
    for(const poly of gj.geometry.coordinates){x.beginPath();for(const ring of poly){ring.forEach(([lo,la],i)=>{const px=(lo-BB.W)/res,py=(BB.N-la)/res;i?x.lineTo(px,py):x.moveTo(px,py)});x.closePath()}x.fill('evenodd')}
    const d=x.getImageData(0,0,S.lw,S.lh).data;S.land=new Uint8Array(S.lw*S.lh);for(let i=0;i<S.land.length;i++)S.land[i]=d[i*4+3]>110?1:0;
  }
  const isLand=(lo,la)=>{if(!S.land)return false;const x=Math.floor((lo-BB.W)/(BB.E-BB.W)*S.lw),y=Math.floor((BB.N-la)/(BB.N-BB.S)*S.lh);if(x<0||y<0||x>=S.lw||y>=S.lh)return true;return S.land[y*S.lw+x]===1};

  /* ── colour field (canvas source, rows spaced in Web Mercator) ── */
  const mercY=la=>Math.log(Math.tan(Math.PI/4+la*RAD/2)),invMerc=y=>(2*Math.atan(Math.exp(y))-Math.PI/2)/RAD;
  function drawHeat(){
    const c=S.heat,x=c.getContext('2d'),w=c.width,h=c.height,img=x.createImageData(w,h),D=img.data,L=LAYERS[S.layer],tab=lut[S.layer];
    const yN=mercY(BB.N),yS=mercY(BB.S),arr=S.layer==='wind'?S.wind?.S[S.ti]:S.layer==='period'?S.wave?.P[S.ti]:S.wave?.H[S.ti];if(!arr)return;
    for(let py=0;py<h;py++){const la=invMerc(yN+(yS-yN)*(py+.5)/h);
      for(let px=0;px<w;px++){const lo=BB.W+(BB.E-BB.W)*(px+.5)/w,o=(py*w+px)*4;if(isLand(lo,la)){D[o+3]=0;continue}
        const v=bil(arr,lo,la);if(isNaN(v)){D[o+3]=0;continue}
        const k=Math.max(0,Math.min(255,Math.round((v-L.min)/(L.max-L.min)*255)))*4;D[o]=tab[k];D[o+1]=tab[k+1];D[o+2]=tab[k+2];D[o+3]=235}}
    x.putImageData(img,0,0);
    const src=S.map.getSource('heat');if(src){src.play();requestAnimationFrame(()=>requestAnimationFrame(()=>src.pause()))}
  }

  /* ── particles ───────────────────────────── */
  function sizeFlow(){const m=S.map.getContainer(),dpr=Math.min(2,devicePixelRatio||1);S.flow.width=m.clientWidth*dpr;S.flow.height=m.clientHeight*dpr;S.flow.style.width=m.clientWidth+'px';S.flow.style.height=m.clientHeight+'px';S.fctx.setTransform(dpr,0,0,dpr,0,0);seed()}
  function spawn(p){
    const b=S.map.getBounds();
    for(let k=0;k<12;k++){const lo=b.getWest()+Math.random()*(b.getEast()-b.getWest()),la=b.getSouth()+Math.random()*(b.getNorth()-b.getSouth());
      if(lo<BB.W||lo>BB.E||la<BB.S||la>BB.N||isLand(lo,la))continue;const s=S.map.project([lo,la]);Object.assign(p,{lo,la,x:s.x,y:s.y,age:Math.random()*80|0,max:60+Math.random()*80|0});return}
    p.age=999;
  }
  function seed(){const m=S.map.getContainer(),n=Math.round(Math.min(4200,Math.max(900,m.clientWidth*m.clientHeight/380)));S.parts=Array.from({length:n},()=>{const p={};spawn(p);return p});S.fctx.clearRect(0,0,S.flow.width,S.flow.height)}
  function tick(){
    S.raf=requestAnimationFrame(tick);
    const c=S.fctx,W=S.flow.clientWidth,H=S.flow.clientHeight;
    if(S.moving||!S.wave){c.clearRect(0,0,W,H);return}
    c.globalCompositeOperation='destination-in';c.fillStyle='rgba(0,0,0,.93)';c.fillRect(0,0,W,H);c.globalCompositeOperation='source-over';
    const z=S.map.getZoom(),dpp=360/(512*Math.pow(2,z));
    c.beginPath();
    for(const p of S.parts){
      if(p.age++>p.max){spawn(p);continue}
      const f=sample(p.lo,p.la);if(!f||isNaN(f.u)){spawn(p);continue}
      const px=S.layer==='wind'?.25+f.spd*.045:.35+(f.p||8)*.075;
      const nlo=p.lo+f.u*px*dpp,nla=p.la+f.v*px*dpp*Math.cos(p.la*RAD);
      if(isLand(nlo,nla)){spawn(p);continue}
      const s=S.map.project([nlo,nla]);if(s.x<-5||s.y<-5||s.x>W+5||s.y>H+5){spawn(p);continue}
      c.moveTo(p.x,p.y);c.lineTo(s.x,s.y);p.lo=nlo;p.la=nla;p.x=s.x;p.y=s.y;
    }
    c.strokeStyle='rgba(255,255,255,.72)';c.lineWidth=1.1;c.stroke();
  }

  /* ── controls ───────────────────────────── */
  const fmt=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Kolkata',weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',hour12:false});
  function ui(box){
    box.insertAdjacentHTML('beforeend',`
<div class="om-layers" role="group" aria-label="Map layer">${Object.entries(LAYERS).map(([k,L])=>`<button data-l="${k}" aria-pressed="${k===S.layer}">${L.label}</button>`).join('')}</div>
<div class="om-time"><button class="om-play" aria-label="Play forecast"><svg viewBox="0 0 24 24"><path d="M7 5v14l12-7z" fill="currentColor"/></svg></button>
  <div class="om-track"><input type="range" min="0" max="0" value="0" aria-label="Forecast time"><div class="om-days"></div></div><output class="om-when">Loading forecast…</output></div>
<div class="om-legend"><span class="om-lu"></span><i></i><div class="om-ticks"></div></div>
<div class="om-read" hidden></div>`);
    $$('.om-layers button',box).forEach(b=>b.addEventListener('click',()=>setLayer(b.dataset.l)));
    const r=$('.om-time input',box);r.addEventListener('input',()=>setTime(+r.value));
    $('.om-play',box).addEventListener('click',togglePlay);
    const rd=$('.om-read',box);
    S.map.on('mousemove',e=>{if(!S.wave)return;const {lng,lat}=e.lngLat;if(isLand(lng,lat)&&S.layer!=='wind'){rd.hidden=true;return}const f=sample(lng,lat);if(!f||isNaN(f.val)){rd.hidden=true;return}
      const L=LAYERS[S.layer];rd.hidden=false;rd.style.transform=`translate(${e.point.x+14}px,${e.point.y-14}px)`;
      const dir=['N','NE','E','SE','S','SW','W','NW'][Math.round(((Math.atan2(-f.u,-f.v)/RAD)+360)%360/45)%8];
      rd.innerHTML=S.layer==='waves'?`<b>${f.h.toFixed(1)} m</b> · ${Math.round(f.p)} s · from ${dir}`:S.layer==='period'?`<b>${Math.round(f.p)} s</b> period · ${f.h.toFixed(1)} m`:`<b>${Math.round(f.val)} km/h</b> from ${dir}`});
    S.map.getCanvas().addEventListener('mouseleave',()=>rd.hidden=true);
    legend();
  }
  const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
  function legend(){const L=LAYERS[S.layer],box=S.map.getContainer().parentElement;$('.om-legend i',box).style.background=L.grad;$('.om-lu',box).textContent=L.unit;
    $('.om-ticks',box).innerHTML=L.ticks.map(t=>`<span style="left:${(t-L.min)/(L.max-L.min)*100}%">${t}</span>`).join('')}
  async function setLayer(k){
    S.layer=k;const box=S.map.getContainer().parentElement;$$('.om-layers button',box).forEach(b=>b.setAttribute('aria-pressed',b.dataset.l===k));legend();
    if(k==='wind'&&!S.wind){$('.om-when',box).textContent='Loading wind…';try{await fetchWind()}catch(e){console.warn(e);S.layer='waves';return setLayer('waves')}setTime(S.ti)}
    drawHeat();S.fctx.clearRect(0,0,S.flow.width,S.flow.height);
  }
  function setTime(i){
    S.ti=Math.max(0,Math.min(S.times.length-1,i));const box=S.map.getContainer().parentElement;
    $('.om-time input',box).value=S.ti;$('.om-when',box).textContent=fmt.format(S.times[S.ti]*1000).replace(',',' ·');drawHeat();S.onTime?.(S.times[S.ti]);
  }
  function togglePlay(){
    const b=$('.om-play',S.map.getContainer().parentElement);
    if(S.playing){clearInterval(S.playing);S.playing=null;b.innerHTML='<svg viewBox="0 0 24 24"><path d="M7 5v14l12-7z" fill="currentColor"/></svg>';b.setAttribute('aria-label','Play forecast');return}
    b.innerHTML='<svg viewBox="0 0 24 24"><path d="M7 5h4v14H7zM13 5h4v14h-4z" fill="currentColor"/></svg>';b.setAttribute('aria-label','Pause forecast');
    S.playing=setInterval(()=>setTime(S.ti+1>=S.times.length?0:S.ti+1),650);
  }

  async function init(map,box,{onTime}={}){
    S.map=map;S.onTime=onTime;
    S.heat=document.createElement('canvas');S.heat.width=1150;S.heat.height=Math.round(1150*(mercY(BB.N)-mercY(BB.S))/((BB.E-BB.W)*RAD));
    const add=()=>{map.addSource('heat',{type:'canvas',canvas:S.heat,animate:false,coordinates:[[BB.W,BB.N],[BB.E,BB.N],[BB.E,BB.S],[BB.W,BB.S]]});
      map.addLayer({id:'heat',type:'raster',source:'heat',paint:{'raster-opacity':['interpolate',['linear'],['zoom'],5,.92,9,.8,12,.35],'raster-resampling':'linear','raster-fade-duration':0}},map.getLayer('labels')?'labels':undefined)};
    map.loaded()?add():map.once('load',add);
    S.flow=document.createElement('canvas');S.flow.className='om-flow';map.getCanvas().after(S.flow);S.fctx=S.flow.getContext('2d');
    ui(box);
    map.on('movestart',()=>{S.moving=true});map.on('moveend',()=>{S.moving=false;seed()});
    new ResizeObserver(()=>sizeFlow()).observe(map.getContainer());
    await new Promise(res=>{const io=new IntersectionObserver(([e])=>{if(e.isIntersecting){io.disconnect();res()}},{rootMargin:'600px'});io.observe(map.getContainer())});
    try{await Promise.all([loadLand(),fetchWaves()])}catch(e){console.warn('ocean layer',e);$('.om-when',box).textContent='Forecast unavailable';return}
    const now=Date.now()/1000;let ti=S.times.findIndex(t=>t>now)-1;if(ti<0)ti=0;
    const r=$('.om-time input',box);r.max=S.times.length-1;
    const d0=S.times[0];$('.om-days',box).innerHTML=[0,1,2].map(d=>`<span style="left:${d*24/(S.times.length-1)*100}%">${new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Kolkata',weekday:'short'}).format((d0+d*86400)*1000)}</span>`).join('');
    sizeFlow();setTime(ti);S.ready=true;
    if(!matchMedia('(prefers-reduced-motion: reduce)').matches)tick();
  }
  return{init,sample:(lo,la)=>sample(lo,la)};
})();
