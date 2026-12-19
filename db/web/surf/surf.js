/* Tide charts: Bro Knows A Spot */
'use strict';
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const TZ='Asia/Kolkata',OFF=19800,H=3600,DAY=86400;
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fT=new Intl.DateTimeFormat('en-GB',{timeZone:TZ,hour:'2-digit',minute:'2-digit',hour12:false});
const fW=new Intl.DateTimeFormat('en-GB',{timeZone:TZ,weekday:'short'});
const fD=new Intl.DateTimeFormat('en-GB',{timeZone:TZ,day:'numeric',month:'short'});
const tm=t=>fT.format(t*1000),wd=t=>fW.format(t*1000),dm=t=>fD.format(t*1000);
const dayStart=t=>Math.floor((t+OFF)/DAY)*DAY-OFF;
const COMP=['N','NNE','NE','ENE','E','ESE','SE','SSE','S','SSW','SW','WSW','W','WNW','NW','NNW'];
const cdir=d=>d==null?'–':COMP[Math.round(((d%360)+360)%360/22.5)%16];
const adiff=(a,b)=>{const d=Math.abs(((a-b)%360+360)%360);return d>180?360-d:d};
const ft=m=>m*3.281;
const QL=['Flat','Poor','Fair','Good','Firing'];
const qi=s=>s==null?0:s<2?0:s<4?1:s<6?2:s<8?3:4;
const qc=s=>`var(--q${qi(s)})`;
/* arrow pointing the way the swell or wind is travelling (from dir + 180) */
const ARR='<svg class="arr" viewBox="0 0 12 12" style="--r:{r}deg" aria-hidden="true"><path d="M6 1v10M2.5 7.5 6 11l3.5-3.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" transform="rotate(180 6 6)"/></svg>';
const arr=d=>ARR.replace('{r}',(d??0)+180);
const LV={beginner:'Beginner',intermediate:'Intermediate',advanced:'Advanced'};
const TY={beach:'Beach break',reef:'Reef break',point:'Point break',rivermouth:'River mouth'};
const TIDE={low:'Low tide',mid:'Mid tide',high:'High tide',all:'All tides'};
const COAST_ORDER=['Maharashtra','Goa','Karnataka','Kerala','Tamil Nadu','Puducherry','Andhra Pradesh','Odisha','Andaman and Nicobar','Galle','Matara','Hambantota','Ampara'];
const COAST_NAME={Galle:'Sri Lanka, south-west',Matara:'Sri Lanka, south',Hambantota:'Sri Lanka, south',Ampara:'Sri Lanka, east (Arugam Bay)'};

const S={c:'all',lv:new Set(),sort:'score',q:'',sel:null,day:0,now:Date.now()/1000,ok:false,hot:null};

/* ── scoring ─────────────────────────────────────────── */
const IDEAL={beginner:[.4,1.1],intermediate:[.8,2],advanced:[1.2,3.2]};
function dirFactor(sp,sd){
  if(sd==null)return .5;
  if(adiff(sd,sp.face)>100)return .05;            // swell travelling away from the coast
  const d=adiff(sd,sp.swell);
  return d<=25?1:d>=110?.12:1-(d-25)/85*.88;
}
function windInfo(sp,wd,ws){
  if(ws==null)return{k:'calm',l:'–',f:1};
  if(ws<6)return{k:'calm',l:'Glassy',f:.97};
  const off=Math.cos(adiff(wd,(sp.face+180)%360)*Math.PI/180);
  if(off>.45)return{k:'off',l:'Offshore',f:ws<25?1.02:.82};
  if(off>-.45)return{k:'cross',l:'Cross-shore',f:ws<12?.9:ws<22?.72:.55};
  return{k:'on',l:'Onshore',f:ws<10?.78:ws<18?.55:.32};
}
function score(sp,r){
  const sh=r.sh??r.wh;if(sh==null)return null;
  const df=dirFactor(sp,r.sd??r.wd);
  const e=Math.max(sh,(r.wh??0)*.55)*df*1.15;   // breaking height estimate, m
  const [a,b]=IDEAL[sp.level];
  const a2=a+(b-a)*.35;
  let s=e<.15?0:e<a2?Math.pow((e-.15)/(a2-.15),1.3):e<=b?1:Math.max(.3,1-(e-b)/(b*1.3));
  const T=r.sp??r.wp??0;
  const pf=T<6?.35:T<8?.55:T<10?.72:T<12?.86:T<14?.97:1.03;
  s*=pf*windInfo(sp,r.wdir,r.ws).f;
  return{s:Math.max(0,Math.min(10,Math.round(s*100)/10)),e};
}
const surfRange=e=>{const lo=Math.max(0,ft(e*.75)),hi=ft(e*1.15);return hi<.8?'Flat':`${Math.round(lo)}–${Math.max(Math.round(lo)+1,Math.round(hi))} ft`};

/* ── tides: harmonic prediction from TPXO10 constituents (ODB Open Tide API) ── */
const TIDE_API='https://eco.odb.ntu.edu.tw/api/tide/const';
// Doodson multipliers for tau, s, h, p, N, p' and a phase offset in degrees
const DOOD={m2:[2,0,0,0,0,0,0],s2:[2,2,-2,0,0,0,0],n2:[2,-1,0,1,0,0,0],k2:[2,2,0,0,0,0,0],'2n2':[2,-2,0,2,0,0,0],
  k1:[1,1,0,0,0,0,90],o1:[1,-1,0,0,0,0,-90],p1:[1,1,-2,0,0,0,-90],q1:[1,-2,0,1,0,0,-90],s1:[1,1,-1,0,0,0,180],
  m4:[4,0,0,0,0,0,0],ms4:[4,2,-2,0,0,0,0],mn4:[4,-1,0,1,0,0,0],mf:[0,2,0,0,0,0,0],mm:[0,1,0,-1,0,0,0]};
const RAD=Math.PI/180;
function astro(t){                                   // t = unix seconds (UTC)
  const d=(t-946728000)/DAY;                          // days from J2000.0
  const s=218.3164477+13.17639648*d,h=280.4664567+.98564736*d,p=83.3532465+.11140353*d,N=125.04452-.05295377*d,pp=282.94+.0000471*d;
  const tau=15*((t/H)%24)+h-s;
  const cN=Math.cos(N*RAD),sN=Math.sin(N*RAD),c2=Math.cos(2*N*RAD),s2=Math.sin(2*N*RAD);
  const fm2=1-.037*cN,um2=-2.1*sN,fo1=1.009+.187*cN-.015*c2,uo1=10.8*sN-1.3*s2;
  const nod={m2:[fm2,um2],n2:[fm2,um2],'2n2':[fm2,um2],s2:[1,0],p1:[1,0],s1:[1,0],
    k2:[1.024+.286*cN+.008*c2,-17.7*sN+.7*s2],k1:[1.006+.115*cN-.009*c2,-8.9*sN+.7*s2],o1:[fo1,uo1],q1:[fo1,uo1],
    m4:[fm2*fm2,2*um2],mn4:[fm2*fm2,2*um2],ms4:[fm2,um2],mf:[1.043+.414*cN,-23.7*sN+2.7*s2],mm:[1-.13*cN,0]};
  return{v:[tau,s,h,p,N,pp],nod};
}
function tideAt(sp,t){
  if(!sp.hc){const i=sp.h?.findIndex(r=>r.t>t);if(!(i>0))return null;const a=sp.h[i-1],b=sp.h[i];return a.sl==null?null:a.sl+(b.sl-a.sl)*(t-a.t)/H}
  const {v,nod}=astro(t);let z=0;
  for(const k in sp.hc){const [A,G]=sp.hc[k],D=DOOD[k],[f,u]=nod[k];
    z+=f*A*Math.cos((D[0]*v[0]+D[1]*v[1]+D[2]*v[2]+D[3]*v[3]+D[4]*v[4]+D[5]*v[5]+D[6]+u-G)*RAD)}
  if(sp.corr){                                        // residual vs the tide server's own hourly prediction, smoothly interpolated
    const r=sp.corr.r,x=(t-sp.corr.t0)/H,i=Math.floor(x);
    if(i>=0&&i<r.length-1){const f=x-i,p0=r[i-1]??r[i],p1=r[i],p2=r[i+1],p3=r[i+2]??p2;
      z+=.5*(2*p1+(-p0+p2)*f+(2*p0-5*p1+4*p2-p3)*f*f+(-p0+3*p1-3*p2+p3)*f*f*f)}
  }
  return z;
}
const isoUTC=t=>new Date(t*1000).toISOString().slice(0,19);
function rebuildTide(sp){
  sp.h.forEach(r=>{r.sl=tideAt(sp,r.t)});
  sp.tz=[];for(let t=sp.h[0].t;t<=sp.h.at(-1).t;t+=600)sp.tz.push({t,sl:tideAt(sp,t)});
  sp.ex=extremes(sp.tz,600);
}
/* match the browser curve to ODB's server-side hourly prediction (adds the minor constituents it infers) */
async function refineTide(sp){
  if(!sp.hc||sp.corr||sp.refining)return false;sp.refining=true;
  try{
    const t0=Math.floor(sp.h[0].t/H)*H-H,t1=Math.ceil(sp.h.at(-1).t/H)*H+H;
    const d=await getJSON(`https://eco.odb.ntu.edu.tw/api/tide?lon0=${sp.cell[1]}&lat0=${sp.cell[0]}&start=${isoUTC(t0)}&end=${isoUTC(t1)}&mode=nearest&tol=0.25`,{ttl:86400});
    if(!d?.z?.length||d.z.some(v=>v==null))return false;
    const ts=d.time.map(x=>Date.parse(x+'Z')/1000);
    const r=ts.map((t,i)=>d.z[i]/100-tideAt(sp,t));
    if(r.some(x=>!isFinite(x)||Math.abs(x)>.5))return false;   // sanity: never let a bad response distort the curve
    sp.corr={t0:ts[0],r};rebuildTide(sp);return true;
  }catch(e){console.warn('tide refine',sp.name,e);return false}finally{sp.refining=false}
}
async function refineTop(){
  const top=SPOTS.map(sp=>({sp,s:cur(sp).s??-1})).sort((a,b)=>b.s-a.s).slice(0,3).map(x=>x.sp).filter(s=>s.hc&&!s.corr);
  const res=await Promise.all(top.map(sp=>refineTide(sp)));
  if(res.some(Boolean)){heroData();renderList();if(S.sel)renderDay()}
}
const seaward=(sp,o)=>[+(sp.lon+o*Math.sin(sp.face*RAD)/Math.cos(sp.lat*RAD)).toFixed(4),+(sp.lat+o*Math.cos(sp.face*RAD)).toFixed(4)];
/* fetch with timeout, one retry, and a short session cache so reloads don't re-hit the free APIs */
async function getJSON(url,{ttl=20*60,timeout=25000,tries=2}={}){
  const key='bkas.c.'+url.length+'.'+url.slice(-120);
  try{const c=JSON.parse(sessionStorage.getItem(key)||'null');if(c&&c.u===url&&Date.now()/1000-c.t<ttl)return c.d}catch{}
  let err;
  for(let i=0;i<tries;i++){
    try{const r=await fetch(url,{signal:AbortSignal.timeout(timeout)});if(!r.ok)throw Error(`${new URL(url).host} ${r.status}`);
      const d=await r.json();try{sessionStorage.setItem(key,JSON.stringify({u:url,t:Date.now()/1000,d}))}catch{}return d}
    catch(e){err=e;if(i<tries-1)await new Promise(r=>setTimeout(r,1200))}
  }
  throw err;
}
async function loadTides(){
  let todo=SPOTS.slice();
  for(const o of [.03,.08,.15,.25]){                  // step out to sea until the 1/30° model grid has a wet cell
    if(!todo.length)break;
    const P=todo.map(sp=>seaward(sp,o));
    const d=await getJSON(`${TIDE_API}?lon=${P.map(p=>p[0]).join(',')}&lat=${P.map(p=>p[1]).join(',')}&tol=0.25`,{ttl:7*86400});
    for(const k of Object.keys(d.longitude||{})){
      const j=P.findIndex(p=>Math.abs(p[0]-d.longitude[k])<1e-4&&Math.abs(p[1]-d.latitude[k])<1e-4);if(j<0)continue;
      const sp=todo[j];if(d.m2_amp?.[k]==null)continue;
      sp.hc={};for(const c in DOOD)sp.hc[c]=[d[c+'_amp']?.[k]??0,d[c+'_ph']?.[k]??0];sp.cell=[d.grid_lat[k],d.grid_lon[k]];
    }
    todo=todo.filter(sp=>!sp.hc);
  }
  if(todo.length)console.warn('No tide model cell for',todo.map(s=>s.name));
}

/* ── data: tides, swell and wind load independently; tides never wait on or fail with the others ── */
async function load(){
  const lat=SPOTS.map(s=>s.lat).join(','),lon=SPOTS.map(s=>s.lon).join(',');
  const common=`latitude=${lat}&longitude=${lon}&timezone=Asia%2FKolkata&timeformat=unixtime&past_days=1&forecast_days=7`;
  const [T,Mr,Fr]=await Promise.allSettled([
    loadTides(),
    getJSON(`https://marine-api.open-meteo.com/v1/marine?${common}&hourly=sea_level_height_msl,wave_height,wave_direction,wave_period,swell_wave_height,swell_wave_direction,swell_wave_period,sea_surface_temperature`),
    getJSON(`https://api.open-meteo.com/v1/forecast?${common}&hourly=wind_speed_10m,wind_direction_10m,wind_gusts_10m&daily=sunrise,sunset`)
  ]);
  if(T.status==='rejected')console.warn('Open Tide API unavailable, using Open-Meteo sea level',T.reason);
  if(Mr.status==='rejected')console.warn('Marine forecast unavailable',Mr.reason);
  if(Fr.status==='rejected')console.warn('Wind forecast unavailable',Fr.reason);
  const M=Mr.value&&(Array.isArray(Mr.value)?Mr.value:[Mr.value]),F=Fr.value&&(Array.isArray(Fr.value)?Fr.value:[Fr.value]);
  S.swellOK=!!M;S.windOK=!!F;S.tideSrc=SPOTS.some(s=>s.hc)?'tpxo':M?'om':null;
  if(!S.tideSrc&&!M)throw Error('No tide or swell data could be loaded');
  const d0=dayStart(Date.now()/1000)-DAY,grid=Array.from({length:8*24+1},(_,i)=>d0+i*H);   // fallback hourly timeline
  SPOTS.forEach((sp,i)=>{
    const h=M?.[i]?.hourly,w=F?.[i]?.hourly,dl=F?.[i]?.daily;
    const mi=h?new Map(h.time.map((t,j)=>[t,j])):null,wi=w?new Map(w.time.map((t,j)=>[t,j])):null;
    const times=h?h.time:grid,g=(arr,m,t)=>{if(!arr||!m)return null;const j=m.get(t);return j==null?null:arr[j]};
    sp.h=times.map(t=>({t,sl:g(h?.sea_level_height_msl,mi,t),wh:g(h?.wave_height,mi,t),wd:g(h?.wave_direction,mi,t),wp:g(h?.wave_period,mi,t),
      sh:g(h?.swell_wave_height,mi,t),sd:g(h?.swell_wave_direction,mi,t),sp:g(h?.swell_wave_period,mi,t),sst:g(h?.sea_surface_temperature,mi,t),
      ws:g(w?.wind_speed_10m,wi,t),wdir:g(w?.wind_direction_10m,wi,t),gu:g(w?.wind_gusts_10m,wi,t)}));
    sp.h.forEach(r=>{const x=score(sp,r);r.s=x?.s??null;r.e=x?.e??0});
    sp.sun=dl?dl.time.map((t,j)=>({d:t,rise:dl.sunrise[j],set:dl.sunset[j]})):[];
    if(sp.hc){                                        // harmonic tide on a 10-minute grid
      sp.h.forEach(r=>{r.sl=tideAt(sp,r.t)});
      sp.tz=[];for(let t=sp.h[0].t;t<=sp.h.at(-1).t;t+=600)sp.tz.push({t,sl:tideAt(sp,t)});
    }else sp.tz=sp.h.map(r=>({t:r.t,sl:r.sl}));
    sp.ex=extremes(sp.tz,sp.hc?600:H);
  });
  S.ok=true;
}

function extremes(h,step=H){
  const out=[];
  for(let i=1;i<h.length-1;i++){
    const a=h[i-1].sl,b=h[i].sl,c=h[i+1].sl;if(a==null||b==null||c==null)continue;
    const hi=b>a&&b>=c,lo=b<a&&b<=c;if(!hi&&!lo)continue;
    const den=a-2*b+c,o=den?.5*(a-c)/den:0;
    out.push({hi,t:h[i].t+o*step,v:b-.25*(a-c)*o});
  }
  return out;
}
function cur(sp){
  const t=S.now;let i=sp.h.findIndex(r=>r.t>t);if(i<1)i=1;
  const a=sp.h[i-1],b=sp.h[i],k=(t-a.t)/(b.t-a.t);
  const r={...(k<.5?a:b),sl:tideAt(sp,t),i:k<.5?i-1:i};
  const nx=sp.ex.find(e=>e.t>t);r.next=nx;r.rising=nx?nx.hi:(b.sl>a.sl);
  return r;
}

/* ── hero ─────────────────────────────────────────────── */
function heroCurve(sp){
  const d0=dayStart(S.now),d1=d0+DAY;
  const pts=sp.tz.filter((r,i)=>r.t>=d0&&r.t<=d1&&r.sl!=null&&(i%3===0||r.t===d0||r.t===d1));
  if(pts.length<3)return'';
  const W=380,Hh=74,pl=4,pr=4,pt=10,pb=16,vs=pts.map(r=>r.sl),mn=Math.min(...vs)-.06,mx=Math.max(...vs)+.06,rng=Math.max(.05,mx-mn);
  const X=t=>pl+(t-d0)/DAY*(W-pl-pr),Y=v=>pt+(1-(v-mn)/rng)*(Hh-pt-pb);
  const yMid=(0>=mn&&0<=mx)?Y(0):(pt+Hh-pb)/2,P=pts.map(r=>[X(r.t),Y(r.sl)]),path=catmull(P);
  const ex=sp.ex.filter(e=>e.t>=d0&&e.t<d1).map(e=>`<circle cx="${X(e.t).toFixed(1)}" cy="${Y(e.v).toFixed(1)}" r="2.8" fill="${e.hi?'#8FC6C4':'#9BE7DA'}" stroke="#0B2F38" stroke-width="1.2"/>`).join('');
  const c=cur(sp),nx=X(Math.max(d0,Math.min(d1,S.now))),ny=c.sl!=null?Y(c.sl):yMid;
  return`<svg viewBox="0 0 ${W} ${Hh}" preserveAspectRatio="none" aria-hidden="true">
    <defs><linearGradient id="hcg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8FC6C4" stop-opacity=".42"/><stop offset="1" stop-color="#1F7A8C" stop-opacity=".04"/></linearGradient></defs>
    <line x1="${pl}" x2="${W-pr}" y1="${yMid.toFixed(1)}" y2="${yMid.toFixed(1)}" stroke="rgba(242,233,206,.12)" stroke-dasharray="3 3"/>
    <path d="${path} L${P.at(-1)[0].toFixed(1)} ${Hh-pb} L${P[0][0].toFixed(1)} ${Hh-pb} Z" fill="url(#hcg)"/>
    <path d="${path}" fill="none" stroke="#8FC6C4" stroke-width="2"/>
    ${ex}
    <line x1="${nx.toFixed(1)}" x2="${nx.toFixed(1)}" y1="2" y2="${Hh-pb}" stroke="#9BE7DA" stroke-width="1.4" stroke-dasharray="3 3"/>
    <circle cx="${nx.toFixed(1)}" cy="${ny.toFixed(1)}" r="6" fill="rgba(155,231,218,.28)"/>
    <circle cx="${nx.toFixed(1)}" cy="${ny.toFixed(1)}" r="3.2" fill="#0E8C80" stroke="#F2E9CE" stroke-width="1.5"/>
    <text x="${pl}" y="${Hh-2}" fill="rgba(242,233,206,.45)" font-size="9" font-weight="700">00h</text>
    <text x="${W/2}" y="${Hh-2}" text-anchor="middle" fill="rgba(242,233,206,.45)" font-size="9" font-weight="700">12h</text>
    <text x="${W-pr}" y="${Hh-2}" text-anchor="end" fill="rgba(242,233,206,.45)" font-size="9" font-weight="700">24h</text>
  </svg>`;
}
function heroData(){
  let rows=S.swellOK?SPOTS.map(sp=>({sp,c:cur(sp)})).filter(x=>x.c.s!=null).sort((a,b)=>b.c.s-a.c.s):[];
  if(!rows.length)rows=['Sasihithlu, Mulki','Weligama Bay','Arugam Bay Main Point'].map(n=>SPOTS.find(s=>s.name===n)).filter(Boolean).map(sp=>({sp,c:cur(sp)}));
  const good=S.swellOK?rows.filter(x=>x.c.s>=6).length:null;
  const reg={};if(S.swellOK)rows.forEach(x=>{const k=coast(x.sp);(reg[k]??=[]).push(x.c.s)});
  const bestCoast=Object.entries(reg).map(([k,v])=>[k,v.reduce((a,b)=>a+b,0)/v.length]).sort((a,b)=>b[1]-a[1])[0];
  $('#hstats').innerHTML=[[SPOTS.length,'surf spots'],[good!=null?good:'–','good or better now'],[bestCoast?bestCoast[0].replace(/^Sri Lanka, /,'SL ').replace(/ \(.*\)/,''):'–','best coast now']]
    .map(([v,l])=>`<div><dt>${l}</dt><dd>${esc(v)}</dd></div>`).join('');
  const top=rows[0],s1=$('#spot1');
  if(top&&s1){
    const {sp,c}=top,w=windInfo(sp,c.wdir,c.ws),nx=c.next;
    s1.classList.remove('ghost');s1.href='#s/'+sp.slug;
    s1.innerHTML=`<div class="s1-top"><span class="s1-rk">1</span><div><h3>${esc(sp.name)}</h3><p>${esc(sp.region)} · ${esc(sp.country)} · ${TY[sp.type]}</p></div>${ring(c.s)}</div>
      <div class="s1-metrics">
        <div><small>Surf</small><b>${S.swellOK?`${surfRange(c.e)} @ ${Math.round(c.sp??c.wp??0)}s`:'–'}</b></div>
        <div><small>Wind</small><b>${S.windOK?`${arr(c.wdir)} ${w.l}${c.ws!=null?' · '+Math.round(c.ws)+' km/h':''}`:'–'}</b></div>
        <div><small>Water &amp; tide</small><b>${c.sst!=null?Math.round(c.sst)+'°C · ':''}${c.rising?'▲ rising':'▼ falling'}</b></div>
      </div>
      <span class="s1-curve"><span class="s1-ch"><span>Today’s tide · <b>${c.sl!=null?c.sl.toFixed(2)+' m':'–'}</b></span><span>${nx?`${nx.hi?'High':'Low'} ${tm(nx.t)} (${nx.v.toFixed(2)} m)`:''}</span></span>${heroCurve(sp)}</span>`;
    $('#btag').textContent=S.swellOK?(c.s>=8?'Firing now':c.s>=6?'Good now':'Top pick now'):'Live tides';
  }
  $('#best').innerHTML=rows.slice(1,3).map((x,i)=>`<li><a href="#s/${x.sp.slug}"><span class="rk">${i+2}</span><span><b>${esc(x.sp.name)}</b><small>${esc(x.sp.region)}${S.swellOK?` · ${surfRange(x.c.e)}`:''}${S.windOK?` · ${windInfo(x.sp,x.c.wdir,x.c.ws).l.toLowerCase()}`:''} · ${x.c.rising?'▲':'▼'} tide</small></span>${ring(x.c.s)}</a></li>`).join('');
  $('#updated').textContent=`Live · updated ${tm(S.now)} IST`;
}
const ring=(s,big)=>`<span class="ring${big?' big':''}" style="--v:${s??0};--c:${qc(s)}"><span>${s==null?'–':s.toFixed(1)}</span></span>`;
const coast=sp=>COAST_NAME[sp.region]||(sp.country==='India'?({'Maharashtra':'Konkan','Goa':'Goa','Karnataka':'Karnataka','Kerala':'Kerala','Andaman and Nicobar':'Andamans'}[sp.region]||'India, east coast'):sp.region);
const COAST_LIST=[...[...SPOTS].sort((a,b)=>COAST_ORDER.indexOf(a.region)-COAST_ORDER.indexOf(b.region)).reduce((m,sp)=>{const k=coast(sp);return m.set(k,(m.get(k)||0)+1)},new Map())];
const COAST_SET=new Set(COAST_LIST.map(([c])=>c.toLowerCase()));

/* ── list ─────────────────────────────────────────────── */
function spark(sp){
  const d0=dayStart(S.now),pts=sp.tz.filter((r,i)=>r.t>=d0-H&&r.t<=d0+DAY+H&&r.sl!=null&&i%3===0);
  if(pts.length<3)return'';
  const W=110,Hh=34,vs=pts.map(p=>p.sl),mn=Math.min(...vs)-.05,mx=Math.max(...vs)+.05;
  const X=t=>(t-d0)/DAY*W,Y=v=>Hh-4-(v-mn)/(mx-mn)*(Hh-10);
  const p=pts.map((r,i)=>`${i?'L':'M'}${X(r.t).toFixed(1)} ${Y(r.sl).toFixed(1)}`).join('');
  const c=cur(sp),nx=X(S.now),ny=Y(c.sl);
  return`<svg class="spark" viewBox="0 0 ${W} ${Hh}" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="sg${sp.id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8FC6C4" stop-opacity=".32"/><stop offset="1" stop-color="#8FC6C4" stop-opacity="0"/></linearGradient></defs>
<path d="${p}L${W} ${Hh}L0 ${Hh}Z" fill="url(#sg${sp.id})"/><path d="${p}" fill="none" stroke="#8FC6C4" stroke-width="1.5" vector-effect="non-scaling-stroke"/>
<line x1="${nx}" x2="${nx}" y1="0" y2="${Hh}" stroke="#9BE7DA" stroke-width="1" stroke-dasharray="2 2" vector-effect="non-scaling-stroke"/><circle cx="${nx}" cy="${ny}" r="2.6" fill="#9BE7DA"/></svg>`;
}
function filtered(){
  const q=S.q.trim().toLowerCase(),exact=q&&COAST_SET.has(q);
  return SPOTS.filter(sp=>(S.c==='all'||sp.country===S.c)&&(!S.lv.size||S.lv.has(sp.level))&&
    (!q||(exact?coast(sp).toLowerCase()===q:`${sp.name} ${sp.region} ${sp.country} ${coast(sp)} ${sp.type}`.toLowerCase().includes(q))));
}
function renderList(){
  const L=$('#list'),arr0=filtered();
  const rows=arr0.map(sp=>({sp,c:S.ok?cur(sp):null}));
  if(S.sort==='score')rows.sort((a,b)=>(b.c?.s??-1)-(a.c?.s??-1));
  else if(S.sort==='tide')rows.sort((a,b)=>(b.c?.rising?1:0)-(a.c?.rising?1:0)||(a.c?.next?.t??0)-(b.c?.next?.t??0));
  else rows.sort((a,b)=>COAST_ORDER.indexOf(a.sp.region)-COAST_ORDER.indexOf(b.sp.region)||(a.sp.country==='India'?b.sp.lat-a.sp.lat:a.sp.lon-b.sp.lon));
  $('#count').textContent=`${rows.length} spot${rows.length===1?'':'s'}${S.sort==='score'?' · best first':''}`;
  if(!rows.length){L.innerHTML='<li class="empty">No spots match. Try another level or country.</li>';syncPins(arr0);return}
  let last='',h='';
  for(const {sp,c} of rows){
    if(S.sort==='coast'&&coast(sp)!==last){last=coast(sp);h+=`<li class="grp">${esc(last)}</li>`}
    const w=c?windInfo(sp,c.wdir,c.ws):null;
    h+=`<li class="card" data-id="${sp.id}" tabindex="0" role="link" aria-label="${esc(sp.name)}">${ring(c?.s)}
<div><h3>${esc(sp.name)}</h3><div class="meta"><span>${esc(sp.region)}</span>${c?`${S.swellOK?`<span><b>${surfRange(c.e)}</b> @ ${Math.round(c.sp??c.wp??0)}s</span>`:''}${S.windOK?`<span class="w-${w.k}">${arr(c.wdir)} ${w.l}</span>`:''}<span title="Tide ${c.rising?'rising':'falling'}">${c.rising?'▲':'▼'} tide</span>`:'<span>Loading…</span>'}</div></div>
<div>${c?spark(sp):''}</div></li>`;
  }
  L.innerHTML=h;syncPins(arr0);
}

/* ── map ──────────────────────────────────────────────── */
let map,pins=new Map();
const ESRI='https://server.arcgisonline.com/ArcGIS/rest/services/';
function initMap(){
  map=new maplibregl.Map({container:'map',attributionControl:{compact:true},
    style:{version:8,sources:{
      dark:{type:'raster',tiles:[ESRI+'Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}'],tileSize:256,maxzoom:16,attribution:'© Esri, HERE, Garmin, © OpenStreetMap contributors · Data: Open-Meteo, Natural Earth'},
      labels:{type:'raster',tiles:[ESRI+'Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}'],tileSize:256,maxzoom:16},
      sat:{type:'raster',tiles:[ESRI+'World_Imagery/MapServer/tile/{z}/{y}/{x}'],tileSize:256,maxzoom:18,attribution:'© Esri'}},
      layers:[{id:'bg',type:'background',paint:{'background-color':'#0B1418'}},{id:'dark',type:'raster',source:'dark',paint:{'raster-brightness-max':.85,'raster-saturation':-.2}},
        {id:'sat',type:'raster',source:'sat',minzoom:9,paint:{'raster-opacity':['interpolate',['linear'],['zoom'],9,0,11,1]}},
        {id:'labels',type:'raster',source:'labels',paint:{'raster-opacity':.9}}]},
    bounds:[[71.5,5.4],[93.5,20.5]],fitBoundsOptions:{padding:30},maxZoom:16,cooperativeGestures:false});
  map.addControl(new maplibregl.NavigationControl({showCompass:false}),'top-right');
  for(const sp of SPOTS){
    const el=document.createElement('button');el.className='pin';el.type='button';el.setAttribute('aria-label',sp.name);
    el.innerHTML=`<b>–</b><span class="lab">${esc(sp.name)}</span>`;
    el.addEventListener('click',e=>{e.stopPropagation();location.hash='s/'+sp.slug});
    el.addEventListener('mouseenter',()=>hot(sp.id,'pin'));el.addEventListener('mouseleave',()=>hot(null));
    pins.set(sp.id,{el,m:new maplibregl.Marker({element:el}).setLngLat([sp.lon,sp.lat]).addTo(map)});
  }
  OceanMap.init(map,$('.mapbox'));
}
function syncPins(vis){
  if(!map)return;const ids=new Set(vis.map(s=>s.id));
  for(const sp of SPOTS){const p=pins.get(sp.id);if(!p)continue;p.el.style.display=ids.has(sp.id)?'':'none';
    if(S.ok){const c=cur(sp);p.el.style.setProperty('--c',qc(c.s));p.el.querySelector('b').textContent=c.s==null?'–':Math.round(c.s);p.el.style.zIndex=Math.round((c.s??0)*10)}}
}
function fitVisible(){
  if(!map)return;const v=filtered();if(!v.length)return;
  const b=new maplibregl.LngLatBounds();v.forEach(s=>b.extend([s.lon,s.lat]));map.fitBounds(b,{padding:50,maxZoom:11,duration:900});
}
function hot(id,src){
  if(S.hot!=null){pins.get(S.hot)?.el.classList.remove('hot');$(`.card[data-id="${S.hot}"]`)?.classList.remove('hot')}
  S.hot=id;if(id==null)return;
  pins.get(id)?.el.classList.add('hot');const c=$(`.card[data-id="${id}"]`);c?.classList.add('hot');
  if(src==='pin'&&c){const L=$('#list'),r=c.getBoundingClientRect(),lr=L.getBoundingClientRect();if(r.top<lr.top||r.bottom>lr.bottom)c.scrollIntoView({block:'nearest',behavior:'smooth'})}
}

/* ── seasons band ─────────────────────────────────────── */
function seasons(){
  const M='JFMAMJJASOND',mo=new Date(S.now*1000).getMonth();
  let h='<div></div>'+[...M].map((m,i)=>`<div class="mh${i===mo?' cm':''}">${m}</div>`).join('');
  for(const [k,v] of Object.entries(SEASONS))h+=`<div class="rl">${v.label}<small>${SPOTS.filter(s=>s.season===k).length} spots</small></div>`+v.m.map((x,i)=>`<div class="c v${x}${i===mo?' cm':''}" title="${v.label}: ${['off season','works','best'][x]}"></div>`).join('');
  $('#cal').innerHTML=h;
}

/* ── detail sheet ─────────────────────────────────────── */
function openSpot(sp,keep){
  const P=$('#sheet .panel'),y0=keep?P.scrollTop:0,d0=keep?S.day:0;
  S.sel=sp;S.day=d0;
  $('#sheet').hidden=false;document.body.classList.add('lock');
  if(!S.ok){P.innerHTML=`<div class="shead"><button class="close" data-close aria-label="Close">×</button><p class="crumbs">${esc(sp.region)} · ${esc(sp.country)}</p><h2 id="s-name">${esc(sp.name)}</h2><p class="snote">Loading tides…</p></div>`;return}
  const c=cur(sp),w=windInfo(sp,c.wdir,c.ws),sun=sp.sun.find(d=>d.rise>=dayStart(S.now))||sp.sun[1];
  const nx=c.next,dt=nx?Math.max(0,nx.t-S.now):0;
  P.innerHTML=`<header class="shead"><button class="close" data-close aria-label="Close">×</button>
  <p class="crumbs">${esc(coast(sp))} · ${esc(sp.country)}</p><h2 id="s-name">${esc(sp.name)}</h2>
  <div class="pills"><span class="pill">${TY[sp.type]}</span><span class="pill lv-${sp.level}">${LV[sp.level]}</span><span class="pill">Best on ${TIDE[sp.tide].toLowerCase()}</span><span class="pill">Faces ${cdir(sp.face)}</span></div>
  <p class="snote">${esc(sp.note)}</p></header>
  <div class="now">
    <div class="sc">${ring(c.s,true)}<div><b>${S.swellOK?QL[qi(c.s)]:'No swell data'}</b><small>Score for right now<br>${tm(S.now)} IST</small></div></div>
    <div><h4>Tide</h4><div class="v">${c.sl!=null?c.sl.toFixed(2):'–'}<small>m</small> <span style="color:var(--sea2)">${c.rising?'▲':'▼'}</span></div><p>${nx?`${nx.hi?'High':'Low'} ${tm(nx.t)} · ${nx.v.toFixed(2)} m<br>in ${Math.floor(dt/H)}h ${String(Math.round(dt%H/60)).padStart(2,'0')}m`:'–'}</p></div>
    <div><h4>Surf</h4><div class="v">${S.swellOK?surfRange(c.e):'–'}</div><p>${arr(c.sd??c.wd)} ${cdir(c.sd??c.wd)} swell ${(c.sh??c.wh??0).toFixed(1)} m @ ${(c.sp??c.wp??0).toFixed(0)} s</p></div>
    <div><h4>Wind</h4><div class="v">${c.ws!=null?Math.round(c.ws):'–'}<small>km/h</small> ${arr(c.wdir)}</div><p><span class="tag ${w.k}">${w.l}</span> from ${cdir(c.wdir)}${c.gu?` · gusts ${Math.round(c.gu)}`:''}</p></div>
    <div><h4>Water and sun</h4><div class="v">${c.sst!=null?c.sst.toFixed(0):'–'}<small>°C</small></div><p>☀ ${sun?tm(sun.rise):'–'} – ${sun?tm(sun.set):'–'}</p></div>
  </div>
  <section class="sec"><h3>Tide chart</h3><p class="sub">Hover or drag across the chart for the hour-by-hour tide, surf and wind. Shading marks night.</p>
    <div class="days" id="days" role="group" aria-label="Day"></div><div class="chart" id="chart"></div><div class="tides" id="tides"></div></section>
  <section class="sec"><h3>Seven-day surf forecast</h3><p class="sub">Every three hours. Bars show the estimated surf height at this spot; the coloured strip is the score.</p><div class="tape" id="tape"></div></section>
  <section class="sec"><h3>How ${esc(sp.name.split(',')[0])} works</h3><p class="sub">${esc(SEASONS[sp.season].why)}</p>
    <div class="guide">${compass(sp,c)}<div><div class="facts">
      <div><h4>Best swell</h4><p>${cdir(sp.swell)} (${sp.swell}°)</p></div><div><h4>Best wind</h4><p>Offshore, from the ${cdir((sp.face+180)%360)}</p></div>
      <div><h4>Best tide</h4><p>${TIDE[sp.tide]}</p></div><div><h4>Level</h4><p>${LV[sp.level]}</p></div></div>
      <h4 style="margin-top:1.2rem;font:800 .66rem/1 var(--body);letter-spacing:var(--track);text-transform:uppercase;color:var(--dim)">Season: ${SEASONS[sp.season].label}</h4>
      <div class="months">${[...'JFMAMJJASOND'].map((m,i)=>`<span class="v${SEASONS[sp.season].m[i]}${i===new Date().getMonth()?' cm':''}">${m}</span>`).join('')}</div>
      <div class="acts"><a class="btn pri" href="https://www.google.com/maps/dir/?api=1&destination=${sp.lat},${sp.lon}" target="_blank" rel="noopener">Directions</a>
      <a class="btn" href="https://www.google.com/maps/@?api=1&map_action=map&center=${sp.lat},${sp.lon}&zoom=16&basemap=satellite" target="_blank" rel="noopener">Satellite view</a>
      <a class="btn" href="../#" title="Trail maps">Trails nearby →</a></div></div></div></section>
  <p class="sfoot">${sp.hc?`Tide predicted from the TPXO10-atlas global tide model (15 harmonic constituents) for the nearest ocean cell at ${sp.cell[0].toFixed(3)}°N, ${sp.cell[1].toFixed(3)}°E, served by the open-source <a href="https://github.com/cywhale/tide" rel="noopener">ODB Open Tide API</a>${sp.corr?' and matched to its hourly server prediction':''}. Heights are relative to mean sea level and show the astronomical tide only, not storm surge.`:'The Open Tide API did not answer, so this chart shows modelled sea level from Open-Meteo instead.'} Times can be off by a few minutes and heights by a few centimetres at the beach. Not for navigation. Spot positions are approximate.</p>`;
  renderDays();renderDay();renderTape();
  P.scrollTop=y0;
  if(!keep){P.focus({preventScroll:true});if(map)map.easeTo({center:[sp.lon,sp.lat],zoom:Math.max(map.getZoom(),9),duration:800})}
  if(sp.hc&&!sp.corr)refineTide(sp).then(ok=>{if(ok&&S.sel===sp)openSpot(sp,true)});
}
function closeSpot(){$('#sheet').hidden=true;document.body.classList.remove('lock');S.sel=null}
function days(sp){const d0=dayStart(S.now);return Array.from({length:7},(_,i)=>d0+i*DAY).filter(d=>sp.h.some(r=>r.t>=d+DAY-H))}
function renderDays(){
  const sp=S.sel,D=days(sp);
  $('#days').innerHTML=D.map((d,i)=>{const rs=sp.h.filter(r=>r.t>=d+5*H&&r.t<d+19*H&&r.s!=null),mx=rs.length?Math.max(...rs.map(r=>r.s)):null,ee=rs.length?Math.max(...rs.map(r=>r.e)):0;
    return`<button data-d="${i}" aria-pressed="${i===S.day}"><b>${i===0?'Today':i===1?'Tomorrow':wd(d)}</b><small>${dm(d)} · ${surfRange(ee)}</small><i style="background:${qc(mx)}"></i></button>`}).join('');
}
function catmull(pts){
  if(pts.length<2)return'';let d=`M${pts[0][0]} ${pts[0][1]}`;
  for(let i=0;i<pts.length-1;i++){const p0=pts[i-1]||pts[i],p1=pts[i],p2=pts[i+1],p3=pts[i+2]||p2;
    d+=` C${(p1[0]+(p2[0]-p0[0])/6).toFixed(1)} ${(p1[1]+(p2[1]-p0[1])/6).toFixed(1)},${(p2[0]-(p3[0]-p1[0])/6).toFixed(1)} ${(p2[1]-(p3[1]-p1[1])/6).toFixed(1)},${p2[0].toFixed(1)} ${p2[1].toFixed(1)}`}
  return d;
}
function renderDay(){
  const sp=S.sel,el=$('#chart'),d0=days(sp)[S.day],d1=d0+DAY;
  const W=Math.max(320,el.clientWidth||900),Hh=Math.round(Math.min(340,Math.max(230,W*.32))),pl=40,pr=14,pt=46,pb=30;
  const pts=sp.tz.filter(r=>r.t>=d0-2*H&&r.t<=d1+2*H&&r.sl!=null);
  const all=sp.tz.filter(r=>r.sl!=null).map(r=>r.sl),mn=Math.floor((Math.min(...all)-.08)*10)/10,mx=Math.ceil((Math.max(...all)+.12)*10)/10;
  const X=t=>pl+(t-d0)/DAY*(W-pl-pr),Y=v=>pt+(1-(v-mn)/(mx-mn))*(Hh-pt-pb);
  let g='';
  const sun=sp.sun.find(s=>s.rise>=d0&&s.rise<d1),prevSet=sp.sun.find(s=>s.set>=d0-DAY&&s.set<d0);
  if(sun){g+=`<rect class="night" x="${pl}" y="0" width="${X(sun.rise)-pl}" height="${Hh-pb}"/><rect class="night" x="${X(sun.set)}" y="0" width="${W-pr-X(sun.set)}" height="${Hh-pb}"/>
    <text class="sun" x="${X(sun.rise)+4}" y="${Hh-pb-6}">☀ ${tm(sun.rise)}</text><text class="sun" x="${X(sun.set)-4}" y="${Hh-pb-6}" text-anchor="end">☾ ${tm(sun.set)}</text>`}
  const step=(mx-mn)>1.2?.5:.25;
  for(let v=Math.ceil(mn/step)*step;v<=mx;v+=step)g+=`<line class="gl" x1="${pl}" x2="${W-pr}" y1="${Y(v)}" y2="${Y(v)}"/><text class="ax" x="${pl-6}" y="${Y(v)+4}" text-anchor="end">${(Math.abs(v)<1e-6?0:+v.toFixed(2)).toFixed(step<.5?2:1)}</text>`;
  for(let h=0;h<=24;h+=3)g+=`<text class="ax" x="${X(d0+h*H)}" y="${Hh-10}" text-anchor="${h===0?'start':h===24?'end':'middle'}">${String(h%24).padStart(2,'0')}:00</text>`;
  const P=pts.map(r=>[X(r.t),Y(r.sl)]),path=catmull(P);
  g+=`<defs><linearGradient id="tg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1F7A8C" stop-opacity=".55"/><stop offset="1" stop-color="#0F4C5C" stop-opacity=".08"/></linearGradient><clipPath id="cp"><rect x="${pl}" y="0" width="${W-pl-pr}" height="${Hh}"/></clipPath></defs>
  <g clip-path="url(#cp)"><path d="${path} L${P.at(-1)[0]} ${Hh-pb} L${P[0][0]} ${Hh-pb} Z" fill="url(#tg)"/><path class="tc" d="${path}"/>`;
  for(const e of sp.ex.filter(e=>e.t>=d0&&e.t<d1)){const x=X(e.t),y=Y(e.v),up=e.hi;
    g+=`<g class="ex"><circle cx="${x}" cy="${y}" r="4.5" fill="${up?'#0F4C5C':'#C99A5B'}" stroke="#fff" stroke-width="2"/><text x="${x}" y="${up?y-20:y+22}" text-anchor="middle">${e.v.toFixed(2)} m</text><text class="sm" x="${x}" y="${up?y-8:y+34}" text-anchor="middle">${up?'High':'Low'} ${tm(e.t)}</text></g>`}
  if(S.now>=d0&&S.now<d1){const c=cur(sp),x=X(S.now),y=Y(c.sl);g+=`<line class="nowl" x1="${x}" x2="${x}" y1="${pt-14}" y2="${Hh-pb}"/><circle class="nowd" cx="${x}" cy="${y}" r="6"/><text class="ax" x="${x}" y="${pt-18}" text-anchor="middle" style="fill:var(--terra)">NOW ${tm(S.now)}</text>`}
  g+=`</g><line id="scrub" x1="0" x2="0" y1="${pt-10}" y2="${Hh-pb}" stroke="#06181D" stroke-width="1" visibility="hidden"/><circle id="scrubd" r="5" fill="#06181D" visibility="hidden"/>`;
  el.innerHTML=`<svg viewBox="0 0 ${W} ${Hh}" height="${Hh}" role="img" aria-label="Tide chart for ${esc(sp.name)}, ${dm(d0)}">${g}</svg><div class="tip" hidden></div>`;
  const svg=$('svg',el),tip=$('.tip',el),ln=$('#scrub',el),dot=$('#scrubd',el);
  const move=ev=>{const r=svg.getBoundingClientRect(),px=(ev.clientX-r.left)*(W/r.width);if(px<pl||px>W-pr){leave();return}
    const t=d0+(px-pl)/(W-pl-pr)*DAY,i=sp.h.findIndex(h=>h.t>t);if(i<1)return;const a=sp.h[i-1],b=sp.h[i],k=(t-a.t)/H,v=tideAt(sp,t),q=k<.5?a:b,wi=windInfo(sp,q.wdir,q.ws),up=tideAt(sp,t+300)>v;
    ln.setAttribute('x1',px);ln.setAttribute('x2',px);ln.setAttribute('visibility','visible');dot.setAttribute('cx',px);dot.setAttribute('cy',Y(v));dot.setAttribute('visibility','visible');
    tip.hidden=false;tip.style.left=Math.min(r.width-90,Math.max(90,px*r.width/W))+'px';
    tip.innerHTML=`<b>${tm(t)}</b> · tide ${v.toFixed(2)} m ${up?'▲':'▼'}<br>${surfRange(q.e)} · ${(q.sh??q.wh??0).toFixed(1)} m @ ${Math.round(q.sp??q.wp??0)}s ${cdir(q.sd??q.wd)}<br>Wind ${Math.round(q.ws??0)} km/h ${wi.l.toLowerCase()} · score ${q.s?.toFixed(1)??'–'}`};
  const leave=()=>{tip.hidden=true;ln.setAttribute('visibility','hidden');dot.setAttribute('visibility','hidden')};
  svg.addEventListener('pointermove',move);svg.addEventListener('pointerdown',move);svg.addEventListener('pointerleave',leave);
  const dayEx=sp.ex.filter(e=>e.t>=d0&&e.t<d1),dv=sp.tz.filter(r=>r.t>=d0&&r.t<d1&&r.sl!=null).map(r=>r.sl),rng=dv.length?Math.max(...dv)-Math.min(...dv):0;
  $('#tides').innerHTML=dayEx.map(e=>`<span class="${e.hi?'hi':'lo'}"><b>${e.hi?'High':'Low'}</b>${tm(e.t)} · ${e.v.toFixed(2)} m</span>`).join('')+
    `<span class="rng">Range ${(rng*100).toFixed(0)} cm${rng<.4?' · small tide here, so high and low times are approximate':''}</span>`;
}
function renderTape(){
  const sp=S.sel,D=days(sp),cols=[];
  for(const d of D)for(let h=0;h<24;h+=3){const t=d+h*H,r=sp.h.find(x=>x.t===t);if(r)cols.push({r,d,h})}
  const mxe=Math.max(1.2,...cols.map(c=>c.r.e));
  const cls=c=>`${c.h===0?'d0 ':''}${c.r.t+3*H<=S.now?'past ':''}${c.r.t<=S.now&&S.now<c.r.t+3*H?'cur':''}`;
  const row=(lab,fn,extra='')=>`<tr${extra}><th scope="row">${lab}</th>${cols.map(c=>`<td class="${cls(c)}">${fn(c.r)}</td>`).join('')}</tr>`;
  $('#tape').innerHTML=`<table><thead><tr class="dh"><th scope="row" style="border-left:0"></th>${D.map((d,i)=>`<th colspan="${cols.filter(c=>c.d===d).length}">${i===0?'Today':wd(d)} ${dm(d)}</th>`).join('')}</tr>
  ${row('Time',r=>tm(r.t).slice(0,2))}</thead><tbody>
  ${row('Surf',r=>`<div class="bar"><i style="height:${Math.max(2,r.e/mxe*100)}%;background:${qc(r.s)}"></i></div>`)}
  ${row('Feet',r=>{const s=surfRange(r.e);return s==='Flat'?'–':s.replace(' ft','')})}
  ${row('Swell m',r=>(r.sh??r.wh??0).toFixed(1))}
  ${row('Period',r=>Math.round(r.sp??r.wp??0)+'s')}
  ${row('Swell dir',r=>`<span title="${cdir(r.sd??r.wd)}">${arr(r.sd??r.wd)}</span>`)}
  ${row('Wind',r=>{const w=windInfo(sp,r.wdir,r.ws);return`<span style="color:${w.k==='off'||w.k==='calm'?'var(--q3)':w.k==='on'?'var(--terra)':'#B07A1E'}" title="${w.l} ${cdir(r.wdir)}">${arr(r.wdir)}${Math.round(r.ws??0)}</span>`})}
  ${row('Tide m',r=>r.sl!=null?r.sl.toFixed(1):'–')}
  ${row('Score',r=>`<i style="background:${qc(r.s)}" title="${r.s??'–'}"></i>`,' class="rate"')}
  </tbody></table>`;
  const c=$('#tape td.cur');if(c)$('#tape').scrollLeft=Math.max(0,c.offsetLeft-140);
}
function compass(sp,c){
  const R=110,cx=130,cy=130,rad=d=>(d-90)*Math.PI/180,P=(d,r)=>[cx+Math.cos(rad(d))*r,cy+Math.sin(rad(d))*r];
  // land half: centred on face+180
  const lb=(sp.face+180)%360,[ax,ay]=P(lb-90,R),[bx,by]=P(lb+90,R);
  const arrow=(from,col,lab,r0=R+8,r1=38)=>{const[x0,y0]=P(from,r0),[x1,y1]=P(from,r1),a=Math.atan2(y1-y0,x1-x0),h=10;
    return`<g><line x1="${x0}" y1="${y0}" x2="${x1}" y2="${y1}" stroke="${col}" stroke-width="4" stroke-linecap="round"/><path d="M${x1} ${y1} L${x1-h*Math.cos(a-.5)} ${y1-h*Math.sin(a-.5)} L${x1-h*Math.cos(a+.5)} ${y1-h*Math.sin(a+.5)}Z" fill="${col}"/>${lab?`<text x="${P(from,R+24)[0]}" y="${P(from,R+24)[1]+4}" text-anchor="middle" style="font:800 10px var(--body);fill:${col}">${lab}</text>`:''}</g>`};
  return`<div><svg class="compass" viewBox="-20 -20 300 300" role="img" aria-label="Spot orientation: faces ${cdir(sp.face)}, best swell from ${cdir(sp.swell)}">
  <circle cx="${cx}" cy="${cy}" r="${R}" fill="#CFE8E4"/>
  <path d="M${ax} ${ay} A${R} ${R} 0 0 1 ${bx} ${by} Z" fill="#E6D7AE"/>
  <line x1="${ax}" y1="${ay}" x2="${bx}" y2="${by}" stroke="#C9B27A" stroke-width="3"/>
  <circle cx="${cx}" cy="${cy}" r="${R}" fill="none" stroke="#DDD0AE" stroke-width="2"/>
  ${['N','E','S','W'].map((l,i)=>{const[x,y]=P(i*90,R-14);return`<text class="lbl" x="${x}" y="${y+5}" text-anchor="middle">${l}</text>`}).join('')}
  ${arrow(sp.swell,'#1F7A8C','IDEAL')}
  ${c&&(c.sd??c.wd)!=null?arrow(c.sd??c.wd,'#06181D','',R-4,48):''}
  ${arrow(lb,'#5E9C62','',R-6,62)}
  <circle cx="${cx}" cy="${cy}" r="6" fill="#0E8C80" stroke="#fff" stroke-width="2"/>
  </svg>
  <p style="font-size:.78rem;color:var(--dim);margin:.4rem 0 0"><span class="qdot" style="background:#1F7A8C"></span>Ideal swell <span class="qdot" style="background:#06181D;margin-left:.6rem"></span>Swell now <span class="qdot" style="background:#5E9C62;margin-left:.6rem"></span>Offshore wind</p></div>`;
}

/* ── routing and events ───────────────────────────────── */
function route(){
  const m=location.hash.match(/^#s\/([\w-]+)/),sp=m&&SPOTS.find(s=>s.slug===m[1]);
  if(sp)openSpot(sp);else if(S.sel)closeSpot();
}
function bind(){
  $('#q').addEventListener('input',e=>{S.q=e.target.value;renderList()});
  $('#q').addEventListener('keydown',e=>{if(e.key==='Enter'){const f=filtered()[0];if(f)location.hash='s/'+f.slug}});
  $$('.ctabs button').forEach(b=>b.addEventListener('click',()=>{S.c=b.dataset.c;$$('.ctabs button').forEach(x=>x.setAttribute('aria-pressed',x===b));renderList();fitVisible()}));
  $$('#lvl button').forEach(b=>{b.setAttribute('aria-pressed','false');b.addEventListener('click',()=>{const l=b.dataset.l;S.lv.has(l)?S.lv.delete(l):S.lv.add(l);b.setAttribute('aria-pressed',S.lv.has(l));renderList()})});
  $('#sort').addEventListener('change',e=>{S.sort=e.target.value;renderList();$('#list').scrollTop=0});
  const L=$('#list');
  L.addEventListener('click',e=>{const c=e.target.closest('.card');if(c)location.hash='s/'+SPOTS[c.dataset.id].slug});
  L.addEventListener('keydown',e=>{if(e.key==='Enter'){const c=e.target.closest('.card');if(c)location.hash='s/'+SPOTS[c.dataset.id].slug}});
  L.addEventListener('mouseover',e=>{const c=e.target.closest('.card');if(c&&+c.dataset.id!==S.hot)hot(+c.dataset.id)});
  L.addEventListener('mouseleave',()=>hot(null));
  $('#sheet').addEventListener('click',e=>{
    if(e.target.closest('[data-close]')){history.pushState(null,'',location.pathname+location.search);closeSpot();return}
    const d=e.target.closest('#days button');if(d){S.day=+d.dataset.d;$$('#days button').forEach(x=>x.setAttribute('aria-pressed',x===d));renderDay()}
  });
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&S.sel&&!document.querySelector('#pswitch ul:not([hidden])')){history.pushState(null,'',location.pathname+location.search);closeSpot()}});
  addEventListener('hashchange',route);
  let rt;addEventListener('resize',()=>{clearTimeout(rt);rt=setTimeout(()=>{if(S.sel&&S.ok)renderDay()},150)});
}

/* ── footer ───────────────────────────────────────────── */
function footerCoasts(){
  const el=$('#fcoasts');if(!el)return;
  el.innerHTML=COAST_LIST.map(([c,n])=>`<a href="#explore" data-coast="${esc(c)}">${esc(c)}<small>${n}</small></a>`).join('');
  el.addEventListener('click',e=>{
    const a=e.target.closest('a[data-coast]');if(!a)return;
    e.preventDefault();const c=a.dataset.coast;
    S.c='all';$$('.ctabs button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.c==='all'));
    S.lv.clear();$$('#lvl button').forEach(b=>b.setAttribute('aria-pressed','false'));
    $('#q').value=c;S.q=c;renderList();fitVisible();
    $('#explore').scrollIntoView({behavior:'smooth'});
  });
}
function footerStatus(failed=false){
  const set=(k,cls,txt)=>{const el=$(`#fstatus .st[data-k="${k}"]`);if(!el)return;el.className=`st ${cls}`;$('em',el).textContent=txt};
  if(S.tideSrc==='tpxo')set('tide','ok',`TPXO10 · ${SPOTS.filter(s=>s.hc).length}/${SPOTS.length}`);
  else if(S.tideSrc==='om')set('tide','warn','Open-Meteo fallback');
  else set('tide','bad','Unavailable');
  set('swell',S.swellOK?'ok':'warn',S.swellOK?'Open-Meteo · 7d':'Unavailable');
  set('wind',S.windOK?'ok':'warn',S.windOK?'Open-Meteo · 7d':'Unavailable');
  const u=$('#fupd');if(u)u.textContent=failed?'Offline':`Updated ${tm(S.now)} IST`;
}
function footerSkyline(){
  const svg=$('.ftide');if(!svg)return;
  const bands=[[40,130],[95,180],[145,225]];
  if(!S.ok){
    bands.forEach(([yTop,yBot],idx)=>{
      const mid=(yTop+yBot)/2,amp=(yBot-yTop)*.36;let d='M0 260';
      for(let x=0;x<=1600;x+=20){const y=mid+Math.sin(x/170+idx*1.6)*amp+Math.sin(x/78-idx)*.3*amp;d+=` L${x} ${y.toFixed(1)}`}
      $(`.r${idx+1}`,svg)?.setAttribute('d',d+' L1600 260 Z');
    });
    return;
  }
  const picks=['Sasihithlu, Mulki','Puri','Hikkaduwa Main Reef'].map(n=>SPOTS.find(s=>s.name===n&&s.tz?.length)).filter(Boolean);
  for(const sp of SPOTS)if(picks.length<3&&sp.tz?.length&&!picks.includes(sp))picks.push(sp);
  const t0=dayStart(S.now),span=3*DAY;
  picks.slice(0,3).forEach((sp,idx)=>{
    const pts=sp.tz.filter((r,i)=>r.t>=t0&&r.t<=t0+span&&r.sl!=null&&(i%3===0||r.t===t0||r.t===t0+span));
    if(pts.length<3)return;
    const vs=pts.map(r=>r.sl),mn=Math.min(...vs),mx=Math.max(...vs),rng=Math.max(.05,mx-mn),[yTop,yBot]=bands[idx];
    const Y=v=>yBot-(v-mn)/rng*(yBot-yTop);
    let d=`M0 260 L0 ${Y(pts[0].sl).toFixed(1)}`;
    for(const r of pts)d+=` L${((r.t-t0)/span*1600).toFixed(1)} ${Y(r.sl).toFixed(1)}`;
    d+=` L1600 ${Y(pts.at(-1).sl).toFixed(1)} L1600 260 Z`;
    $(`.r${idx+1}`,svg)?.setAttribute('d',d);
  });
  const fn=$('#fnote');if(fn)fn.textContent='The skyline above is drawn from the next three days of tide at Mulki, Puri and Hikkaduwa Main Reef.';
}

async function start(){
  seasons();footerCoasts();footerSkyline();bind();renderList();
  try{initMap()}catch(e){console.warn('map',e)}
  route();
  try{await load()}catch(e){console.error(e);$('#updated').textContent='Could not reach the ocean model';footerStatus(true);
    $('#list').insertAdjacentHTML('beforebegin',`<div class="err">Tide and swell data did not load (${esc(e.message)}). Check your connection and <a href="">try again</a>.</div>`);return}
  S.now=Date.now()/1000;heroData();renderList();footerStatus();footerSkyline();route();
  refineTop();
  setInterval(()=>{S.now=Date.now()/1000;heroData();renderList();footerStatus();if(S.sel)renderDay()},5*60*1000);
}
start();
