/* Start trekking: a location prompt on every trail, the walker's live position, and turn-by-turn guidance
   on a 3D satellite view. Uses globals from app.js (map, $, el, fmt, hrs, FK, setBase, set3d, stopFly) at call time only.
   The walker's position never leaves the browser. All motion follows the walker or a button press; nothing loops. */
const Trek=(()=>{
const RAD=Math.PI/180,ER=6371000,EX=1.5,ZOOM=16,PITCH=62;
const hav=(a,b)=>{const y=(b[1]-a[1])*RAD,x=(b[0]-a[0])*RAD,s=Math.sin(y/2)**2+Math.cos(a[1]*RAD)*Math.cos(b[1]*RAD)*Math.sin(x/2)**2;return 2*ER*Math.asin(Math.sqrt(s))};
const bear=(a,b)=>{const y=Math.sin((b[0]-a[0])*RAD)*Math.cos(b[1]*RAD),x=Math.cos(a[1]*RAD)*Math.sin(b[1]*RAD)-Math.sin(a[1]*RAD)*Math.cos(b[1]*RAD)*Math.cos((b[0]-a[0])*RAD);return (Math.atan2(y,x)/RAD+360)%360};
const turn=(a,b)=>((b-a+540)%360)-180;
const dm=m=>m<1000?(m<100?Math.max(5,Math.round(m/5)*5):Math.round(m/10)*10)+' m':(m<10000?(m/1000).toFixed(1):fmt(Math.round(m/1000)))+' km';
const say_m=m=>m<1000?Math.max(10,Math.round(m/10)*10)+' metres':(m/1000).toFixed(1)+' kilometres';
const reduced=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ---- route: the longest connected line through the trail's pieces, starting at the trailhead ---- */
function chain(geom,start){
  let parts=(geom.type==='LineString'?[geom.coordinates]:geom.coordinates).filter(p=>p&&p.length>1).map(p=>p.slice());if(!parts.length)return null;
  const len=p=>{let s=0;for(let i=1;i<p.length;i++)s+=hav(p[i-1],p[i]);return s};
  parts.sort((a,b)=>len(b)-len(a));let line=parts.shift(),grew=true;const TOL=20;
  while(grew&&parts.length){grew=false;
    for(let i=0;i<parts.length;i++){const p=parts[i],h=line[0],t=line[line.length-1],a=p[0],b=p[p.length-1];
      if(hav(t,a)<TOL)line=line.concat(p.slice(1));else if(hav(t,b)<TOL)line=line.concat(p.slice().reverse().slice(1));
      else if(hav(h,b)<TOL)line=p.slice(0,-1).concat(line);else if(hav(h,a)<TOL)line=p.slice().reverse().slice(0,-1).concat(line);else continue;
      parts.splice(i,1);grew=true;break}}
  if(start&&hav(line[line.length-1],start)<hav(line[0],start))line.reverse();
  return line}
function build(line,prof,gain){
  const n=line.length,d=new Float64Array(n),e=new Float32Array(n),g=new Float32Array(n);let far=0;
  for(let i=1;i<n;i++)d[i]=d[i-1]+hav(line[i-1],line[i]);
  if(prof&&prof.length>1){const c=Math.cos(line[0][1]*RAD);
    for(let i=0;i<n;i++){let bd=1e9,bj=0;for(let j=0;j<prof.length;j++){const q=((prof[j][2]-line[i][0])*c)**2+(prof[j][3]-line[i][1])**2;if(q<bd){bd=q;bj=j}}e[i]=prof[bj][1]||0;if(bd>1.3e-5)far++}
    /* the profile is coarser than the line: smooth the steps out */
    const w=Math.max(2,Math.round(n/prof.length)),s=new Float32Array(n);for(let i=0;i<n;i++){let t=0,k=0;for(let j=Math.max(0,i-w);j<=Math.min(n-1,i+w);j++){t+=e[j];k++}s[i]=t/k}e.set(s)}
  for(let i=1;i<n;i++)g[i]=g[i-1]+Math.max(0,e[i]-e[i-1]);
  return {line,d,e,g,n,D:d[n-1],flat:!prof||prof.length<2||far>n*.3,gk:gain!=null&&g[n-1]>1?gain/g[n-1]:1}}
function idx(rt,dist){let lo=0,hi=rt.n-1;while(hi-lo>1){const m=(lo+hi)>>1;if(rt.d[m]<=dist)lo=m;else hi=m}return lo}
function at(rt,dist){dist=Math.max(0,Math.min(rt.D,dist));const i=idx(rt,dist),a=rt.line[i],b=rt.line[i+1]||a,l=rt.d[i+1]-rt.d[i],f=l>0?(dist-rt.d[i])/l:0;
  return [a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f,rt.e[i]+((rt.e[i+1]??rt.e[i])-rt.e[i])*f,rt.g[i]+((rt.g[i+1]??rt.g[i])-rt.g[i])*f]}
const head=(rt,a,b)=>bear(at(rt,a),at(rt,b));
function snap(rt,p,hint){
  const c=Math.cos(p[1]*RAD);let best=null;
  const scan=(i0,i1)=>{for(let i=Math.max(0,i0);i<Math.min(rt.n-1,i1);i++){const a=rt.line[i],b=rt.line[i+1],ax=(a[0]-p[0])*c,ay=a[1]-p[1],dx=(b[0]-a[0])*c,dy=b[1]-a[1],l=dx*dx+dy*dy,t=l?Math.max(0,Math.min(1,-(ax*dx+ay*dy)/l)):0,qx=ax+dx*t,qy=ay+dy*t,q=qx*qx+qy*qy;if(!best||q<best.q)best={q,i,t}}};
  if(hint!=null){scan(idx(rt,hint-150),idx(rt,hint+500)+2);if(best&&Math.sqrt(best.q)*111320>60)best=null}
  if(!best)scan(0,rt.n-1);
  const a=rt.line[best.i],b=rt.line[best.i+1],pt=[a[0]+(b[0]-a[0])*best.t,a[1]+(b[1]-a[1])*best.t];
  return {d:rt.d[best.i]+(rt.d[best.i+1]-rt.d[best.i])*best.t,off:hav(p,pt),pt}}

/* ---- cues: turns from the line's shape, steep pitches from the profile, mapped features, the finish ---- */
function cues(rt,feats){
  const out=[],W=25,S=10,sm=[];
  for(let s=W;s<rt.D-W;s+=S)sm.push([s,turn(head(rt,s-W,s),head(rt,s,s+W)),turn(head(rt,Math.max(0,s-70),Math.max(1,s-10)),head(rt,Math.min(rt.D-1,s+10),Math.min(rt.D,s+70)))]);
  for(let k=0;k<sm.length;k++){const [s,a,wide]=sm[k],m=Math.abs(a);if(m<42||Math.abs(wide)<32||Math.sign(wide)!==Math.sign(a))continue;
    let top=true;for(let j=Math.max(0,k-5);j<=Math.min(sm.length-1,k+5);j++)if(Math.abs(sm[j][1])>m||(Math.abs(sm[j][1])===m&&j<k)){top=false;break}
    if(!top)continue;const side=a<0?'left':'right',big=Math.max(m,Math.abs(wide));
    out.push({d:s,kind:'turn',ang:Math.max(-150,Math.min(150,a<0?-big:big)),text:big>=125?`Switchback ${side}`:big>=68?`Turn ${side}`:`Bear ${side}`})}
  /* steep pitches: 18% or more held for 250 m */
  if(!rt.flat){const endOf={climb:-1e9,drop:-1e9},lastQ={};const steep=(q,s,e,up)=>{const dz=Math.round(Math.abs(at(rt,e)[2]-at(rt,s)[2])/10)*10;q.text=up?`Steep climb, ${fmt(dz)} m up over ${dm(e-s)}`:`Steep descent, ${fmt(dz)} m down over ${dm(e-s)}`;q.say=up?`a steep climb, about ${dz} metres up`:`a steep descent, about ${dz} metres down`;return q};
  for(let s=0;s<rt.D-250;s+=100){const up=at(rt,s+250)[2]-at(rt,s)[2],gr=up/250;if(Math.abs(gr)<.18)continue;let e=s+250;
    while(e<rt.D-100&&Math.abs((at(rt,e+100)[2]-at(rt,e)[2])/100)>=.14&&Math.sign(at(rt,e+100)[2]-at(rt,e)[2])===Math.sign(up))e+=100;
    const kd=up>0?'climb':'drop',near=s-endOf[kd]<500;endOf[kd]=e;if(near){steep(lastQ[kd],lastQ[kd].d,e,up>0);s=e;continue}out.push(lastQ[kd]=steep({d:Math.max(1,s),kind:kd},s,e,up>0));s=e}}
  for(const f of feats||[]){if(f.x==null)continue;const s=snap(rt,[f.x,f.y]);if(s.off>90||s.d<30||s.d>rt.D-30)continue;
    const lab=(typeof FK!=='undefined'&&FK[f.kind]?FK[f.kind][0]:'Point of interest');out.push({d:s.d,kind:'poi',text:f.name?`${f.name} (${lab.toLowerCase()})`:lab,say:f.name||lab.toLowerCase(),soft:true})}
  out.push({d:rt.D,kind:'end',text:'End of the trail',say:'you reach the end of the trail'});
  return out.sort((a,b)=>a.d-b.d)}

/* ---- icons ---- */
const ICON={turn:'<svg viewBox="0 0 48 48" aria-hidden="true"><path d="M24 42V12M12 23 24 10l12 13" fill="none" stroke="currentColor" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  climb:'<svg viewBox="0 0 48 48" aria-hidden="true"><path d="M4 40 18 16l8 12 6-8 12 20z" fill="none" stroke="currentColor" stroke-width="4" stroke-linejoin="round"/></svg>',
  poi:'<svg viewBox="0 0 48 48" aria-hidden="true"><path d="M24 44S9 29 9 19a15 15 0 0 1 30 0c0 10-15 25-15 25z" fill="none" stroke="currentColor" stroke-width="4" stroke-linejoin="round"/><circle cx="24" cy="19" r="5" fill="currentColor"/></svg>',
  end:'<svg viewBox="0 0 48 48" aria-hidden="true"><path d="M12 44V6M12 8h26l-7 9 7 9H12" fill="none" stroke="currentColor" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/></svg>'};
ICON.drop=ICON.climb;

let T=null,ME=null,meMk=null,box=null,askEl=null;
const E=(t,c,x)=>el(t,c,x),btn=(c,x,f)=>{const b=E('button',c,x);b.type='button';b.onclick=f;return b};

/* ---- the walker's dot ---- */
function dot(p,hdg){
  if(!meMk){const d=E('div','tk-me');d.innerHTML='<i></i>';meMk=new maplibregl.Marker({element:d,rotationAlignment:'map',pitchAlignment:'map'}).setLngLat(p).addTo(map)}
  meMk.setLngLat(p);if(hdg!=null){meMk.setRotation(hdg);meMk.getElement().classList.add('hd')}}

/* ---- location prompt when a trail opens ---- */
function closeAsk(){if(askEl){askEl.remove();askEl=null}}
function whereLine(line,r,rt){if(!ME||!line.isConnected)return;const s=rt?snap(rt,ME):null,ds=hav(ME,r.start);
  line.textContent=s&&s.off<120?'You are on this trail.':`You are ${dm(ds)} from the start`+(s&&s.off<ds*.8?`, ${dm(s.off)} from the nearest point of the trail.`:'.');line.hidden=false}
function locate(line,r,rt,loud){
  navigator.geolocation.getCurrentPosition(g=>{ME=[g.coords.longitude,g.coords.latitude];if(!T)dot(ME);whereLine(line,r,rt)},
    e=>{if(loud&&line.isConnected){line.textContent=e.code===1?'Location is blocked for this site. You can allow it in your browser\'s site settings.':'Could not find your position. Check that location is switched on.';line.hidden=false}},
    {enableHighAccuracy:true,maximumAge:30000,timeout:15000})}
function ask(line,r,rt){
  closeAsk();if(!('geolocation' in navigator))return;
  const show=()=>{try{if(sessionStorage.getItem('bkat.locask'))return}catch(_){}
    const a=E('div','locask');a.setAttribute('role','dialog');a.setAttribute('aria-label','Show your position on this trail');
    const t=E('div','la-t');t.append(E('b',null,'See yourself on this trail'),E('span',null,'Allow location to show where you are and how far the start is. Your position stays in your browser.'));
    const done=()=>{try{sessionStorage.setItem('bkat.locask','1')}catch(_){}closeAsk()};
    const b=E('div','la-b');b.append(btn('btn pri','Allow location',()=>{done();locate(line,r,rt,true)}),btn('btn','Not now',done));a.append(t,b);document.body.append(a);askEl=a};
  if(navigator.permissions&&navigator.permissions.query)navigator.permissions.query({name:'geolocation'}).then(s=>{if(s.state==='granted')locate(line,r,rt);else if(s.state==='prompt')show()},show);else show()}

/* ---- trail page hook ---- */
function attach(A,r,c){
  if(r.access&&r.access.self_ok===false)return; /* inside a reserve that is closed to independent walkers: no self-guided navigation */
  const line=chain(r.geom,r.start);if(!line||line.length<2)return;
  const rt=build(line,r.profile,c.gain),w=E('p','youline');w.hidden=true;w.setAttribute('aria-live','polite');
  const g=A.querySelector('a.btn.pri');if(g)g.classList.remove('pri');
  A.prepend(btn('btn pri tk-go','Start trekking',()=>start(r,c,rt)));A.after(w);
  ask(w,r,rt);if(ME)whereLine(w,r,rt)}

/* ---- screens inside the map ---- */
function sheet(title,text,acts){const s=box.querySelector('.tk-sheet');s.textContent='';if(!title){s.hidden=true;return}
  s.append(E('b',null,title));if(text)s.append(E('p',null,text));const a=E('div','tk-acts');acts.forEach(x=>a.append(x));s.append(a);s.hidden=false}
function ui(){
  if(box)return;box=E('div','trek');box.id='trek';
  box.innerHTML='<div class="tk-top" role="status" aria-live="polite"><div class="tk-ic"></div><div class="tk-in"><b class="tk-dist"></b><span class="tk-text"></span><small class="tk-then"></small></div><span class="tk-tag" hidden>Preview</span></div>'+
    '<div class="tk-warn" role="alert" hidden><i></i><span></span></div><div class="tk-side"></div><div class="tk-sheet" hidden></div>'+
    '<div class="tk-bot"><div class="tk-prog"><svg viewBox="0 0 600 60" preserveAspectRatio="none" aria-hidden="true"><path class="pa"/><path class="pd"/><line class="pm" y1="0" y2="60"/></svg></div>'+
    '<dl><div><dt class="k-left"></dt><dd>to go</dd></div><div><dt class="k-climb"></dt><dd>climb left</dd></div><div><dt class="k-time"></dt><dd>walking left</dd></div><div><dt class="k-ele"></dt><dd>elevation</dd></div></dl></div>';
  const side=box.querySelector('.tk-side');
  side.append(btn('tk-b tk-rec','Recenter',()=>{T.follow=true;side.classList.remove('free');kick()}),btn('tk-b tk-ov','Whole route',()=>overview()),btn('tk-b tk-voice','',()=>{T.voice=!T.voice;try{localStorage.setItem('bkat.voice',T.voice?'1':'0')}catch(_){}voiceBtn();if(!T.voice&&window.speechSynthesis)speechSynthesis.cancel()}),btn('tk-b tk-end','End',()=>stop()));
  $('#mapwrap').append(box)}
function voiceBtn(){const b=box.querySelector('.tk-voice');b.textContent=T.voice?'Voice on':'Voice off';b.setAttribute('aria-pressed',T.voice)}
function say(t,buzz){if(!T||T.sim)return;if(buzz&&navigator.vibrate)try{navigator.vibrate(180)}catch(_){}
  if(!T.voice||!window.speechSynthesis)return;try{const u=new SpeechSynthesisUtterance(t);u.lang='en-IN';u.rate=1;speechSynthesis.cancel();speechSynthesis.speak(u)}catch(_){}}

/* ---- camera: eases toward the walker, then rests ---- */
const setEl=e=>{try{map.transform.elevation=e}catch(_){}};
/* ground height under the camera target: the 3D terrain itself when its tile is in, else the trail profile */
const ground=(x,y,fb)=>{try{const g=map.terrain&&map.terrain.getElevationForLngLatZoom(new maplibregl.LngLat(x,y),map.transform.tileZoom);if(g>0)return g}catch(_){}return fb*EX};
function padFor(){const h=map.getContainer().clientHeight;return {top:Math.round(h*.42),bottom:0,left:0,right:0}}
function kick(){if(!T||T.raf||!T.follow||!T.tg)return;let last=null;
  const step=now=>{if(!T){return}T.raf=0;if(!T.follow||!T.tg)return;const dt=Math.min(.12,(now-(last??now-16))/1000);last=now;
    const k=reduced()?1:1-Math.exp(-dt/.55),kb=reduced()?1:1-Math.exp(-dt/1.1),c=T.cam,g=T.tg;
    c.x+=(g.x-c.x)*k;c.y+=(g.y-c.y)*k;c.b+=turn(c.b,g.b)*kb;const ge=ground(c.x,c.y,g.e);c.e=c.e>0?c.e+(ge-c.e)*k:ge;
    setEl(c.e);map.jumpTo({center:[c.x,c.y],bearing:c.b,pitch:PITCH,zoom:ZOOM,padding:padFor()});
    const far=Math.abs(g.x-c.x)+Math.abs(g.y-c.y)>2e-6||Math.abs(turn(c.b,g.b))>.4;if(far||T.sim)T.raf=requestAnimationFrame(step)};
  T.raf=requestAnimationFrame(step)}
function overview(){if(!T)return;T.follow=false;box.querySelector('.tk-side').classList.add('free');const rt=T.rt;let x1=1e9,y1=1e9,x2=-1e9,y2=-1e9;for(const p of rt.line){x1=Math.min(x1,p[0]);y1=Math.min(y1,p[1]);x2=Math.max(x2,p[0]);y2=Math.max(y2,p[1])}
  const b=head(rt,0,rt.D)-50,h=map.getContainer().clientHeight,c=map.cameraForBounds([[x1,y1],[x2,y2]],{padding:{top:Math.round(h*.2),bottom:Math.round(h*.3),left:40,right:40},bearing:b,maxZoom:15.5});
  map.easeTo({center:c.center,zoom:Math.max(8,c.zoom-.15),pitch:54,bearing:b,padding:{top:0,bottom:0,left:0,right:0},duration:reduced()?0:1400})}

/* ---- the panel ---- */
function profPath(rt){const N=120,lo=Math.min(...rt.e),hi=Math.max(...rt.e),sp=Math.max(20,hi-lo),pts=[];for(let i=0;i<=N;i++){const p=at(rt,rt.D*i/N);pts.push([600*i/N,54-((p[2]-lo)/sp)*46])}return pts}
function paint(){
  const rt=T.rt,d=T.d,q=at(rt,d),left=rt.D-d,up=Math.max(0,(rt.g[rt.n-1]-q[3])*rt.gk),B=box;
  B.querySelector('.k-left').textContent=dm(left);B.querySelector('.k-climb').textContent=rt.flat?'–':fmt(Math.round(up/5)*5)+' m';
  const h=T.hours?T.hours*left/rt.D:left/4000+up/600;{const m=Math.max(1,Math.round(h*60));B.querySelector('.k-time').textContent=m<60?m+' min':Math.floor(m/60)+'h '+String(m%60).padStart(2,'0')+'m'};B.querySelector('.k-ele').textContent=rt.flat?'–':fmt(Math.round(q[2]))+' m';
  const x=600*d/rt.D,pp=T.pp,done=pp.filter(p=>p[0]<=x);done.push([x,54-((q[2]-T.lo)/T.sp)*46]);
  B.querySelector('.pd').setAttribute('d','M0,60 L'+done.map(p=>p[0].toFixed(1)+','+p[1].toFixed(1)).join(' L')+` L${x.toFixed(1)},60 Z`);const pm=B.querySelector('.pm');pm.setAttribute('x1',x);pm.setAttribute('x2',x);
  /* next instruction */
  const nx=T.cues.filter(c=>c.d>d+6),hard=nx.find(c=>!c.soft)||nx[0],first=nx[0]&&nx[0].d-d<350?nx[0]:hard,c=first||hard||T.cues[T.cues.length-1],gap=Math.max(0,c.d-d);
  const ic=B.querySelector('.tk-ic'),far=c.kind==='turn'&&gap>600;
  ic.innerHTML=ICON[far?'turn':c.kind];ic.firstChild.style.transform=c.kind==='turn'&&!far?`rotate(${c.ang}deg)`:'';
  B.querySelector('.tk-dist').textContent=far?dm(gap):dm(gap);B.querySelector('.tk-text').textContent=far?'Stay on the trail':c.text;
  const after=nx[nx.indexOf(c)+1];B.querySelector('.tk-then').textContent=far?`Then ${c.text.toLowerCase()}`:after&&after.d-c.d<400?`Then ${after.kind==='poi'?after.text:after.text.charAt(0).toLowerCase()+after.text.slice(1)}`:'';
  /* spoken cues */
  for(const k of nx){const g=k.d-d;if(g>90)break;const sp=k.say||k.text.toLowerCase();
    if(g<=22&&!k.a2){k.a2=k.a1=1;if(k.kind!=='end')say(k.kind==='turn'?k.text:sp.charAt(0).toUpperCase()+sp.slice(1)+' here',true)}
    else if(g>30&&!k.a1&&!k.soft){k.a1=1;say(`In ${say_m(g)}, ${sp}`)}}
  /* walked part of the line */
  const i=idx(rt,d),src=map.getSource('navd');if(src)src.setData({type:'Feature',geometry:{type:'LineString',coordinates:rt.line.slice(0,i+1).concat([[q[0],q[1]]])}})}
function warn(off,p,pt){const w=box.querySelector('.tk-warn');if(off==null){if(!w.hidden){w.hidden=true;if(T.wasOff){T.wasOff=false;say('Back on the trail')}}return}
  w.querySelector('span').textContent=`You are ${dm(off)} off the trail. Head back toward the line.`;w.querySelector('i').style.transform=`rotate(${bear(p,pt)-map.getBearing()}deg)`;w.hidden=false;
  if(!T.wasOff){T.wasOff=true;say(`You are about ${say_m(off)} off the trail`,true)}}

/* ---- a position fix, real or previewed ---- */
function flip(){const o=T.rt,line=o.line.slice().reverse();T.rt=build(line,T.r.profile,null);T.rt.gk=1;T.d=T.rt.D-T.d;T.rev=!T.rev;T.cues=cues(T.rt,T.r.features);T.hist=[];
  T.pp=profPath(T.rt);box.querySelector('.pa').setAttribute('d','M0,60 L'+T.pp.map(p=>p[0].toFixed(1)+','+p[1].toFixed(1)).join(' L')+' L600,60 Z')}
function fix(p,acc,hdg){
  if(!T||T.done)return;const rt=T.rt,s=snap(rt,p,T.d>0?T.d:null),lim=Math.max(45,Math.min(120,(acc||0)*1.5)),on=s.off<=lim;
  if(on){
    if(!T.sim){T.hist.push(s.d);if(T.hist.length>8)T.hist.shift();const h=T.hist.slice(-5);
      if(h.length>=5&&h[0]-h[h.length-1]>70&&h.every((v,i)=>!i||v<=h[i-1]+3)){flip();say(T.rev?'Guiding you back to the start':'Guiding you along the trail');return fix(p,acc,hdg)}}
    T.d=s.d;warn(null)}else warn(s.off,p,s.pt);
  const q=at(T.rt,T.d),b=head(T.rt,Math.max(0,T.d-4),Math.min(T.rt.D,T.d+22)),pos=on?[q[0],q[1]]:p;
  dot(pos,hdg!=null&&!isNaN(hdg)?hdg:b);T.tg={x:pos[0],y:pos[1],e:q[2],b:isFinite(b)?b:T.cam.b};paint();kick();
  if(on&&T.rt.D-T.d<25)arrive()}
function arrive(){T.done=true;const min=Math.round((Date.now()-T.t0)/60000),loop=T.c.route_type==='Loop';say('You have reached the end of the trail',true);
  sheet('You made it.',T.sim?`That was the whole ${dm(T.rt.D)} line.`:`${dm(T.rt.D)} of trail`+(min>1?` in ${hrs(min/60)}.`:'.'),
    [T.sim||loop?null:btn('btn pri','Guide me back',()=>{sheet();T.done=false;T.t0=Date.now();flip();T.d=0;const q=at(T.rt,0);fix([q[0],q[1]],10)}),btn('btn'+(T.sim||loop?' pri':''),'Done',()=>stop())].filter(Boolean))}

/* ---- start, preview, stop ---- */
function begin(sim,p){
  sheet();T.sim=sim;T.t0=Date.now();T.follow=true;box.classList.add('live');box.querySelector('.tk-tag').hidden=!sim;box.querySelector('.tk-side').classList.remove('free');
  const q0=at(T.rt,0);T.cam={x:map.getCenter().lng,y:map.getCenter().lat,e:0,b:map.getBearing()};
  if(sim){const D=T.rt.D,dur=Math.min(150,Math.max(40,D/1000*7))*1000;let t0=null;T.d=0;
    const run=now=>{if(!T||!T.sim||T.done)return;t0??=now;const d=Math.min(D,D*(now-t0)/dur),q=at(T.rt,d);fix([q[0],q[1]],5);if(d<D)T.simraf=requestAnimationFrame(run)};
    const q=at(T.rt,0);map.easeTo({center:[q[0],q[1]],zoom:ZOOM,pitch:PITCH,bearing:head(T.rt,0,30),padding:padFor(),duration:reduced()?0:1600});
    map.once('moveend',()=>{if(!T||!T.sim)return;const c=map.getCenter();T.cam={x:c.lng,y:c.lat,e:0,b:map.getBearing()};T.simraf=requestAnimationFrame(run)});return}
  if(!T.c.route_type||T.c.route_type!=='Loop'){const s=snap(T.rt,p);if(s.off<150&&s.d>T.rt.D*.7)flip()}
  const s=snap(T.rt,p),q=at(T.rt,s.d);map.easeTo({center:[p[0],p[1]],zoom:ZOOM,pitch:PITCH,bearing:head(T.rt,s.d,Math.min(T.rt.D,s.d+30)),padding:padFor(),duration:reduced()?0:1600});
  map.once('moveend',()=>{if(!T||T.sim)return;const c=map.getCenter();T.cam={x:c.lng,y:c.lat,e:0,b:map.getBearing()};fix(p,30);
    T.watch=navigator.geolocation.watchPosition(g=>{ME=[g.coords.longitude,g.coords.latitude];fix(ME,g.coords.accuracy,g.coords.speed>.6?g.coords.heading:null)},()=>{},{enableHighAccuracy:true,maximumAge:2000,timeout:30000})});
  say(`Starting ${T.name}. ${say_m(T.rt.D)} to go.`);lock()}
function lock(){if(!navigator.wakeLock||!T)return;navigator.wakeLock.request('screen').then(l=>{if(T)T.wl=l;else l.release()},()=>{})}
function gate(){
  const r=T.r,dir=E('a','btn','Directions to the start');dir.href=`https://www.google.com/maps/dir/?api=1&destination=${r.start[1]},${r.start[0]}`;dir.target='_blank';dir.rel='noopener';
  const prev=()=>btn('btn','Preview the route',()=>begin(true)),close=()=>btn('btn','Close',()=>stop());
  if(!('geolocation' in navigator)){sheet('This browser cannot share a position','You can still preview the route in 3D.',[prev(),close()]);return}
  sheet('Finding you…','Allow location when your browser asks.',[prev(),close()]);
  navigator.geolocation.getCurrentPosition(g=>{if(!T||T.t0)return;ME=[g.coords.longitude,g.coords.latitude];const s=snap(T.rt,ME);
      if(s.off<=250){begin(false,ME);return}dot(ME);
      sheet(`The trail is ${dm(s.off)} away`,`You are ${dm(hav(ME,r.start))} from the start. Guidance begins once you are on the trail.`,[dir,prev(),btn('btn pri','Start anyway',()=>begin(false,ME)),close()])},
    e=>{if(!T||T.t0)return;sheet(e.code===1?'Location is blocked for this site':'Could not find you',e.code===1?'Allow location in your browser\'s site settings to be guided. You can still preview the route.':'Check that location is switched on, then try again.',[e.code===1?null:btn('btn pri','Try again',gate),prev(),close()].filter(Boolean))},
    {enableHighAccuracy:true,maximumAge:5000,timeout:20000})}
function start(r,c,rt0){
  if(T)return;closeAsk();stopFly();ui();
  const rt=build(rt0.line.slice(),r.profile,c.gain);
  T={r,c,rt,name:c.name||'this trail',d:0,cues:cues(rt,r.features),hist:[],hours:c.hours&&c.km?c.hours*(rt.D/1000)/c.km:null,voice:true,rev:false,
     prev:{base:typeof BASE!=='undefined'?BASE:'Map',d3:typeof is3d!=='undefined'&&is3d,pad:map.getPadding(),bbox:c.bbox}};
  try{T.voice=localStorage.getItem('bkat.voice')!=='0'}catch(_){}
  T.lo=Math.min(...rt.e);T.sp=Math.max(20,Math.max(...rt.e)-T.lo);T.pp=profPath(rt);box.querySelector('.pa').setAttribute('d','M0,60 L'+T.pp.map(p=>p[0].toFixed(1)+','+p[1].toFixed(1)).join(' L')+' L600,60 Z');
  box.classList.remove('live');box.hidden=false;document.body.classList.add('trekking');voiceBtn();map.resize();
  pickBase('Satellite');set3d(true);
  if(!map.getSource('navd')){map.addSource('navd',{type:'geojson',data:{type:'FeatureCollection',features:[]}});map.addLayer({id:'navd',type:'line',source:'navd',layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':'#F2E9CE','line-width':5.5,'line-opacity':.92}})}
  T.onDrag=()=>{if(T&&T.follow&&T.t0){T.follow=false;box.querySelector('.tk-side').classList.add('free')}};map.on('dragstart',T.onDrag);
  T.onVis=()=>{if(document.visibilityState==='visible'&&T&&T.t0&&!T.sim)lock()};document.addEventListener('visibilitychange',T.onVis);
  T.onHash=()=>stop(true);addEventListener('hashchange',T.onHash);
  paint();overview();gate()}
function pickBase(k){const b=[...document.querySelectorAll('#bases button')].find(x=>x.textContent===k);if(b)b.click();else if(typeof setBase==='function')setBase(k)}
function stop(quiet){
  if(!T)return;const P=T.prev;cancelAnimationFrame(T.raf);cancelAnimationFrame(T.simraf);if(T.watch!=null)navigator.geolocation.clearWatch(T.watch);if(T.wl)T.wl.release().catch(()=>{});
  if(window.speechSynthesis)speechSynthesis.cancel();map.off('dragstart',T.onDrag);document.removeEventListener('visibilitychange',T.onVis);removeEventListener('hashchange',T.onHash);
  if(map.getLayer('navd')){map.removeLayer('navd');map.removeSource('navd')}T=null;
  box.hidden=true;sheet();document.body.classList.remove('trekking');map.resize();pickBase(P.base);set3d(P.d3);map.setPadding(P.pad||{top:0,bottom:0,left:0,right:0});
  if(meMk&&!ME){meMk.remove();meMk=null}else if(meMk){meMk.setLngLat(ME);meMk.getElement().classList.remove('hd')}
  if(!quiet)map.fitBounds([[P.bbox[0],P.bbox[1]],[P.bbox[2],P.bbox[3]]],{padding:60,maxZoom:15,pitch:P.d3?56:0,duration:reduced()?0:900})}
addEventListener('hashchange',closeAsk);
return {attach,stop,get on(){return !!T},_t:()=>T,_fix:fix};
})();
