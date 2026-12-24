"use strict";
/* Slots: places left on Karnataka forest treks (#172). A module; the map loads after the numbers. */
var KN={143:"Hulukudi Betta",77:"Makalidurga",117:"Kaiwara Betta",80:"Skandagiri",85:"Ballalarayana Durga",84:"Bandaje Falls",98:"Ettina Bhuja",114:"Gangadikal",144:"Karshigudda",112:"Kudremukha",110:"Kurinjal",88:"Merthigudda",113:"Nethravathi",126:"Chandrampalli long",127:"Chandrampalli short",73:"Kumara Parvatha",50:"Sharadhabbi",71:"Shesha Parvatha",65:"Tadiandamol",63:"Nishani Motte",131:"Bidirukatte",128:"Savandurga",119:"Kodachadri"};
var WD=["Sunday","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"],MO=["January","February","March","April","May","June","July","August","September","October","November","December"];
function dd(x){return new Date(x+"T00:00:00Z")}
function longd(x){var d=dd(x);return WD[d.getUTCDay()]+" "+d.getUTCDate()+" "+MO[d.getUTCMonth()]}
function we(x){var k=dd(x).getUTCDay();return k==0||k==6}
function calm(){return matchMedia("(prefers-reduced-motion:reduce)").matches}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"})[c])}
function nm(t){return KN[t.id]||esc(t.name)}
function ago(t){var m=Math.max(0,Math.round(Date.now()/60000-t/60));return m<2?"just now":m<60?m+" minutes ago":m<120?"1 hour ago":m<2880?Math.floor(m/60)+" hours ago":Math.floor(m/1440)+" days ago"}
/* the portal stops selling tomorrow at noon in India */
function late(x){var n=new Date(Date.now()+198e5),tom=new Date(n.getTime()+864e5).toISOString().slice(0,10);return x<tom||(x===tom&&n.getUTCHours()>=12)}
/* the detail panel */
var DET={},DIST={21:"Bengaluru Rural",28:"Chikkaballapur",17:"Chikkamagaluru",24:"Dakshina Kannada",4:"Kalaburagi",25:"Kodagu",29:"Ramanagara",15:"Shivamogga"};
var SH=document.createElement("dialog");SH.className="sh";SH.setAttribute("aria-labelledby","shh");document.body.append(SH);
SH.addEventListener("click",e=>{if(e.target===SH||e.target.closest(".x"))SH.close()});
function sheet(t,days,day,onday){
 var e=t.days[day]||{},d=DET[t.id]||{},mo=dd(day).getUTCMonth(),sh=x=>WD[dd(x).getUTCDay()].slice(0,3)+" "+dd(x).getUTCDate()+" "+MO[dd(x).getUTCMonth()].slice(0,3);
 var L=x=>(t.days[x]||{}).left,wk=days.filter(x=>dd(x).getUTCDay()===6&&L(x)>0)[0],qs=days.filter(x=>we(x)&&L(x)!=null).sort((a,b)=>L(b)-L(a)||(a<b?-1:1))[0],full=days.filter(x=>L(x)===0).length,cl=days.filter(x=>L(x)==null).length;
 var st=e.left==null?"<b>"+(e.closed?"Closed":"Not read")+"</b><span>on "+sh(day)+"</span>":e.left===0?"<b>Full</b><span>on "+sh(day)+", all "+e.total+" booked</span>":"<b>"+e.left+"</b><span>of "+e.total+" places left on "+sh(day)+"</span>";
 var h=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"].map(x=>"<i>"+x+"</i>").join("")+"<i></i>".repeat((dd(days[0]).getUTCDay()+6)%7)+days.map((x,i)=>{var q=t.days[x]||{},n=dd(x).getUTCDate(),lab=n+(i===0||n===1?" "+MO[dd(x).getUTCMonth()].slice(0,3):"");return q.left==null?'<button class="cl" disabled><span>'+lab+"</span><b>"+(q.closed?"Closed":"No data")+"</b></button>":'<button data-x="'+x+'" class="'+(q.left?"":"fu")+(x===day?" on":"")+'"><u style="height:'+Math.round(100*(1-q.left/q.total))+'%"></u><span>'+lab+"</span><b>"+(q.left||"Full")+"</b></button>"}).join("");
 var pr="";if(d.profile){var P=d.profile,mx=Math.max(...P.map(p=>p[1])),mn=Math.min(...P.map(p=>p[1])),K=P[P.length-1][0],pt=P.map(p=>(p[0]/K*400).toFixed(1)+" "+(100-(p[1]-mn)/(mx-mn||1)*88).toFixed(1)).join("L");pr='<section><h3>The climb</h3><svg viewBox="0 0 400 104" role="img" aria-label="Height profile from '+mn+" to "+mx+' metres"><path d="M0 104L'+pt+'L400 104Z" fill="#7FA083"/><path d="M'+pt+'" fill="none" stroke="#1F2A22" stroke-width="2" stroke-linejoin="round"/></svg><p class="hint">'+mn.toLocaleString("en-IN")+" m to "+mx.toLocaleString("en-IN")+" m over the "+K.toFixed(1)+" km mapped on our Trails site.</p></section>"}
 var R=[];if(t.time)R.push(["Entry time",esc(t.time)]);if(e.slots)R.push(["Entry times",e.slots.map(s=>esc(s.time)+": "+s.left+" left").join("<br>")]);
 R.push(["Next Saturday with room",wk?sh(wk)+", "+L(wk)+" left":"None in 30 days"]);if(qs&&L(qs))R.push(["Quietest weekend day",sh(qs)+", "+L(qs)+" left"]);R.push(["Sold out",full+" of "+(days.length-cl)+" open days"]);
 if(d.climate){var c=d.climate[mo];R.push(["Usual weather in "+MO[mo],c[0]+" to "+c[1]+"°C, "+c[2]+" mm rain"])}if(d.best)R.push(["Best months",d.best]);if(d.town)R.push(["Nearest town",d.town+(d.town_km?", "+d.town_km+" km":"")]);if(d.park)R.push(["Protected area",d.park]);if(d.water)R.push(["Water points mapped",d.water]);
 var ph=d.photo,pic=ph?'<figure class="pic"><img src="photos/'+ph.src+'" width="'+ph.w+'" height="'+ph.h+'" alt="'+esc(ph.alt)+'"><figcaption><a href="'+esc(ph.page)+'" target="_blank" rel="noopener">'+(ph.near?'Nearby: '+esc(ph.alt)+'. ':'')+'Photo: '+esc(ph.author)+'</a>, <a href="'+esc(ph.licurl||ph.page)+'" target="_blank" rel="noopener license">'+esc(ph.lic)+'</a></figcaption></figure>':'';
 SH.innerHTML=pic+'<header'+(ph?' class="hp"':'')+'><h2 id="shh" tabindex="-1">'+nm(t)+'</h2><p class="f">'+[DIST[t.district],t.km&&t.km+" km",t.hours&&t.hours+" hours",t.grade&&t.grade.toLowerCase()].filter(Boolean).join(", ")+'</p><button class="x" aria-label="Close">×</button></header><div class="g"><div><div class="now">'+st+'</div><div class="cal">'+h+'</div><p class="hint">The orange fills up as places are booked. Tap a day to switch.</p>'+(pr?'<div style="margin-top:26px">'+pr+"</div>":"")+'</div><div><section><h3>Plan it</h3><ul>'+R.map(r=>"<li><span>"+r[0]+"</span><b>"+r[1]+"</b></li>").join("")+'</ul></section><section><h3>'+(e.left?"Book "+sh(day):"Booking")+"</h3>"+(e.left?"<ol><li>District: <b>"+(DIST[t.district]||"Karnataka")+"</b></li><li>Trek: <b>"+esc(t.name)+"</b></li><li>Date: <b>"+day.split("-").reverse().join("-")+"</b></li></ol>":'<p style="margin:0 0 14px">No places that day. Pick a day with a number.</p>')+'<a class="bt" href="https://aranyavihaara.karnataka.gov.in/" target="_blank" rel="noopener">Open the booking portal</a>'+(d.trail?'<a class="bt o" href="https://trails.broknowsaspot.online/trail/'+d.trail+'" target="_blank" rel="noopener">See the trail map</a>':"")+(e.at?'<p class="hint">Number read at '+new Date(e.at*1000).toLocaleTimeString("en-IN",{timeZone:"Asia/Kolkata",hour:"numeric",minute:"2-digit"})+(d.approx?". Its spot on the map is approximate":"")+".</p>":"")+"</section></div></div>";
 SH.querySelector(".cal").onclick=ev=>{var b=ev.target.closest("[data-x]");if(b){var y=SH.scrollTop;sheet(t,days,b.dataset.x,onday);SH.scrollTop=y;if(onday)onday(days.indexOf(b.dataset.x))}};
 if(!SH.open){SH.showModal();SH.querySelector('h2').focus({preventScroll:true});SH.scrollTop=0}}
/* date strip and play button */
function strip(el,T,days,set,start){var bk=days.map(D=>T.reduce((a,t)=>{var e=t.days[D];return a+(e&&e.left!=null?e.total-e.left:0)},0)),mx=Math.max(...bk),tm;
 el.innerHTML='<button class="pl" aria-label="Play the month"><svg viewBox="0 0 24 24"><path d="M7 4v16l13-8z"/></svg></button><div class="dy">'+days.map((D,i)=>'<button class="'+(we(D)?"w":"")+'" aria-label="'+longd(D)+'"><s style="height:'+Math.max(2,30*bk[i]/mx)+'px"></s><b>'+dd(D).getUTCDate()+"</b></button>").join("")+"</div>";
 var dy=el.lastChild,cur=start,go=(i,quiet)=>{cur=i;[...dy.children].forEach((b,j)=>b.setAttribute("aria-pressed",j===i));var b=dy.children[i];if(dy.scrollWidth>dy.clientWidth)dy.scrollTo({left:b.offsetLeft-dy.offsetLeft-dy.clientWidth/2,behavior:"smooth"});set(i)};
 dy.onclick=e=>{var b=e.target.closest("button");if(b){clearInterval(tm);go([...dy.children].indexOf(b))}};
 el.firstChild.onclick=()=>{clearInterval(tm);var i=0;go(0);tm=setInterval(()=>{if(++i>=days.length){clearInterval(tm);return go(start)}go(i)},650)};
 document.addEventListener("keydown",e=>{if(SH.open)return;var k={ArrowLeft:-1,ArrowRight:1}[e.key];if(k&&days[cur+k]){clearInterval(tm);go(cur+k)}});go(start);return{go:i=>{clearInterval(tm);go(i)},get cur(){return cur}}}
function totals(T,D){var a=0,n=0;T.forEach(t=>{var e=t.days[D];if(e&&e.left){a+=e.left;n++}});return a.toLocaleString("en-IN")+" places left on "+n+" treks"}
function state(e){return!e?"not read":e.left==null?"closed":e.left===0?"full":e.left+" left"}
const $=i=>document.getElementById(i),L0=73.7,L1=79.1,A0=11.3,A1=14.75,C=760,R=480,U=10,EX=.00092,ph=()=>innerWidth<700,still=calm();
const wx=lo=>(lo-76.35)*U*.974,wz=la=>(13.0-la)*U;

/* day map from 6 am to 6:30 pm in India, night map after that; ?look=day or ?look=night shows either one */
function look(){var q=/[?&]look=(day|night)/.exec(location.search),n=new Date(Date.now()+198e5),m=n.getUTCHours()*60+n.getUTCMinutes();return q?q[1]:m>=360&&m<1110?"day":"night"}
function dress(){var k=look(),H=document.documentElement;if(H.dataset.look!==k)H.dataset.look=k;document.querySelector("meta[name=theme-color]").content=k==="day"?"#EFE7D0":"#05090D";$("k1").textContent=k==="day"?"Taller column, more room":"Taller light, more room";$("k2").textContent=k==="day"?"One dot, one person booked":"One ember, one person booked"}

/* the 3D map: a gold beam is places left, an ember is one booked place */
async function night(T,days,go){
const T3=await import("../vendor/three.module.min.js"),buf=await fetch("terrain.bin?v=1").then(r=>{if(!r.ok)throw 0;return r.arrayBuffer()}),EL=new Uint16Array(buf);
const elev=(lo,la)=>{const c=(lo-L0)/(L1-L0)*(C-1),r=(A1-la)/(A1-A0)*(R-1);let m=0;for(let i=-1;i<2;i++)for(let j=-1;j<2;j++)m=Math.max(m,EL[Math.min(R-1,Math.max(0,Math.round(r)+i))*C+Math.min(C-1,Math.max(0,Math.round(c)+j))]);return m};
const HM=ph()?6:5;const N=T.length,gl=$("gl"),W=$("w");const rn=new T3.WebGLRenderer({canvas:gl,antialias:true,powerPreference:"high-performance"});
rn.setClearColor(0x05090D);const sc=new T3.Scene(),cam=new T3.PerspectiveCamera(30,1,.1,200),clk={t:0};
/* places: true positions, nudged apart just enough to tell neighbours from each other */
const FIX={85:[75.4103,13.1437],84:[75.4172,13.1594]};
T.forEach((t,i)=>{let[lo,la]=FIX[t.id]||DET[t.id].pos;t.far=la>A1;if(t.far)la=14.42;t.i=i;t.w=[wx(lo),wz(la)];t.h=0;t.b=0;t.cap=Math.max(...Object.values(t.days).map(e=>e.total||0))});
for(let k=0;k<60;k++)for(let i=0;i<N;i++)for(let j=0;j<i;j++){const a=T[i].w,b=T[j].w,dx=a[0]-b[0]||.01,dz=a[1]-b[1]||.01,d=Math.hypot(dx,dz);if(d<.62){const f=(.62-d)/d/2;a[0]+=dx*f;a[1]+=dz*f;b[0]-=dx*f;b[1]-=dz*f}}
T.forEach(t=>{t.y=elev(t.w[0]/(U*.974)+76.35,13-t.w[1]/U)*EX});
const uP=T.map(t=>new T3.Vector3(t.w[0],t.y,t.w[1])),uL=T.map(()=>new T3.Vector2()),uT={value:0},uI={value:0},uD={value:0};
/* land */
const st=ph()?2:1,cc=Math.floor((C-1)/st)+1,rr=Math.floor((R-1)/st)+1,pos=new Float32Array(cc*rr*3),idx=new Uint32Array((cc-1)*(rr-1)*6);
for(let r=0,p=0;r<rr;r++)for(let c=0;c<cc;c++){pos[p++]=wx(L0+(L1-L0)*c*st/(C-1));pos[p++]=EL[r*st*C+c*st]*EX;pos[p++]=wz(A1-(A1-A0)*r*st/(R-1))}
for(let r=0,p=0;r<rr-1;r++)for(let c=0;c<cc-1;c++){const a=r*cc+c;idx[p++]=a;idx[p++]=a+cc;idx[p++]=a+1;idx[p++]=a+1;idx[p++]=a+cc;idx[p++]=a+cc+1}
const g=new T3.BufferGeometry();g.setAttribute("position",new T3.BufferAttribute(pos,3));g.setIndex(new T3.BufferAttribute(idx,1));
sc.add(new T3.Mesh(g,new T3.ShaderMaterial({uniforms:{P:{value:uP},L:{value:uL},t:uT,I:uI,D:uD},vertexShader:`
uniform vec3 P[${N}];uniform vec2 L[${N}];varying vec3 w;varying vec2 q;varying float d;void main(){w=position;q=vec2(0.);for(int i=0;i<${N};i++){vec2 e=w.xz-P[i].xz;float r=dot(e,e);q.x+=L[i].x*exp(-r*.62);q.y+=L[i].y*exp(-r*1.5);}vec4 m=modelViewMatrix*vec4(position,1.);d=-m.z;gl_Position=projectionMatrix*m;}`,
fragmentShader:`uniform float t,I,D;varying vec3 w;varying vec2 q;varying float d;
float ln(float v,float k){float f=fwidth(v);float a=abs(fract(v-.5)-.5)/max(f,1e-4);return (1.-smoothstep(k,k+1.1,a))*clamp(.85/ (f*2.2),0.,1.);}
void main(){float m=w.y/${EX.toFixed(5)};float hi=clamp(m/1500.,0.,1.);float sea=1.-smoothstep(1.,9.,m);
float ridge=ln(w.z*7.5,.25);vec3 c=mix(vec3(.012,.026,.034),vec3(.03,.052,.055),hi);
vec3 lc=mix(vec3(.13,.24,.25),vec3(.74,.80,.66),pow(hi,1.35));
vec3 land=c+lc*ridge*(.30+.62*hi);
float con=ln(m/75.,.15);vec3 gold=vec3(1.,.72,.30),red=vec3(1.,.24,.08);
land+=gold*q.x*(.13+.95*con+.35*ridge)+red*q.y*(.17+1.0*con+.35*ridge);
float s=sin(w.x*5.+w.z*2.3+t*.7)*sin(w.x*2.1-w.z*3.7-t*.5);vec3 se=vec3(.008,.022,.036)+vec3(.10,.24,.32)*ridge*(.22+.5*smoothstep(.35,1.,s));se+=gold*q.x*.10+red*q.y*.10;
vec3 o=mix(land,se,sea);
float e=smoothstep(26.2,20.,abs(w.x))*smoothstep(-17.4,-12.,w.z)*smoothstep(16.9,11.,w.z);float f=exp(-max(0.,d-${ph()?'60.':'34.'})*.028);
vec3 pap=vec3(.937,.906,.816),ink=vec3(.12,.18,.13);
vec3 dl=mix(pap*.985,vec3(.70,.76,.60),smoothstep(.12,.9,hi)*.75);
dl=mix(dl,vec3(.16,.50,.34),min(.62,q.x*.5));dl=mix(dl,vec3(.90,.36,.18),min(.72,q.y*.75));
dl=mix(dl,ink,ridge*(.20+.62*hi)+con*min(.55,q.x*.4+q.y*.5));
vec3 ds=mix(vec3(.72,.83,.82),vec3(.30,.50,.53),ridge*(.12+.45*smoothstep(.35,1.,s)));
o=mix(mix(vec3(.0196,.0353,.051),o,e*f*I),mix(pap,mix(dl,ds,sea),e*mix(1.,f,.8)*I),D);gl_FragColor=vec4(o,1.);}`,extensions:{derivatives:true}})));
/* beams, one instanced quad each, always facing the camera */
const bq=new T3.InstancedBufferGeometry();bq.setAttribute("position",new T3.BufferAttribute(new Float32Array([-1,0,0,1,0,0,1,1,0,-1,1,0]),3));bq.setIndex([0,1,2,0,2,3]);bq.instanceCount=N;
const bP=new T3.InstancedBufferAttribute(new Float32Array(uP.flatMap(p=>[p.x,p.y,p.z])),3),bH=new T3.InstancedBufferAttribute(new Float32Array(N*2),2);bH.setUsage(T3.DynamicDrawUsage);bq.setAttribute("p",bP);bq.setAttribute("h",bH);
const add={transparent:true,depthWrite:false,blending:T3.AdditiveBlending};
const beams=new T3.Mesh(bq,new T3.ShaderMaterial({...add,uniforms:{t:uT,D:uD},vertexShader:`attribute vec3 p;attribute vec2 h;varying vec2 u;varying vec2 k;void main(){u=vec2(position.x,position.y);k=h;vec3 v=cameraPosition-p;vec3 s=normalize(vec3(v.z,0.,-v.x));vec3 q=p+s*position.x*.34+vec3(0.,position.y*h.x*1.12,0.);gl_Position=projectionMatrix*viewMatrix*vec4(q,1.);}`,
fragmentShader:`uniform float t,D;varying vec2 u;varying vec2 k;void main(){float x=abs(u.x);float core=smoothstep(.10,.03,x),mid=exp(-x*x*42.),halo=exp(-x*x*7.)*(1.-smoothstep(.75,1.,x));float y=u.y;float top=pow(max(0.,1.-y),.55);float fl=.86+.14*sin(y*k.x*7.-t*2.6);vec3 c=vec3(1.,.97,.86)*core*1.15+vec3(1.,.76,.36)*mid*.75+vec3(1.,.55,.18)*halo*.30;vec4 nt=vec4(c*top*fl*(.72+.6*k.y),1.);float a=clamp(core+mid*.45+halo*(.10+.12*k.y),0.,1.)*mix(1.,.12,y*y);gl_FragColor=mix(nt,vec4(mix(vec3(.10,.50,.33),vec3(.03,.36,.23),core),a),D)*step(.02,k.x);}`}));beams.frustumCulled=false;sc.add(beams);
/* embers: one per booked place */
const E=[];T.forEach((t,i)=>{for(let k=0;k<t.cap;k++){const a=k*2.39996+i,r=.05+.46*Math.sqrt((k+.5)/300);E.push([uP[i].x+Math.cos(a)*r,uP[i].z+Math.sin(a)*r,k,i,Math.random()])}});
const eg=new T3.BufferGeometry(),ep=new Float32Array(E.length*3),ek=new Float32Array(E.length*3);E.forEach((e,i)=>{ep.set([e[0],Math.max(T[e[3]].y*.55,elev(e[0]/(U*.974)+76.35,13-e[1]/U)*EX)+.05,e[1]],i*3);ek.set([e[2],e[3],e[4]],i*3)});eg.setAttribute("position",new T3.BufferAttribute(ep,3));eg.setAttribute("k",new T3.BufferAttribute(ek,3));
const uB={value:new Float32Array(N)},uS={value:1};
const em=new T3.Points(eg,new T3.ShaderMaterial({...add,uniforms:{t:uT,B:uB,S:uS,D:uD},vertexShader:`attribute vec3 k;uniform float B[${N}];uniform float t,S;varying float o;void main(){float b=B[int(k.y+.5)];float on=smoothstep(0.,14.,b-k.x);if(b-k.x>=.0&&b-k.x<14.)on=max(on,.35);vec3 p=position;p.y+=(1.-on)*2.4+.05*sin(t*1.5+k.z*40.)+.30*k.z*k.z;p.xz+=.03*vec2(sin(t*.8+k.z*30.),cos(t*.7+k.z*50.));o=on*(.55+.45*sin(t*(1.2+k.z*2.)+k.z*60.));vec4 m=modelViewMatrix*vec4(p,1.);gl_Position=projectionMatrix*m;gl_PointSize=on<.01?0.:S*(.075+.05*k.z)/-m.z;}`,
fragmentShader:`uniform float D;varying float o;void main(){float d=length(gl_PointCoord-.5)*2.;float a=exp(-d*d*4.5)-.011;gl_FragColor=vec4(mix(vec3(1.,.20,.05),vec3(1.,.72,.42),smoothstep(.45,0.,d))*a*o*1.25,1.);if(D>.5)gl_FragColor=vec4(.80,.20,.06,(1.-smoothstep(.42,.62,d))*min(1.,o*1.3));}`}));em.frustumCulled=false;sc.add(em);
/* stars */
const sg=new T3.BufferGeometry(),sp=[];for(let i=0;i<700;i++){const a=(Math.random()-.5)*2.6-Math.PI/2,r=90;sp.push(Math.cos(a)*r,4+Math.pow(Math.random(),1.4)*46,Math.sin(a)*r)}sg.setAttribute("position",new T3.Float32BufferAttribute(sp,3));const stars=new T3.Points(sg,new T3.PointsMaterial({color:0xBFD0D6,size:1.5,sizeAttenuation:false,transparent:true,opacity:.42,depthWrite:false}));sc.add(stars);
/* the daytime sun: one flat disc on the horizon */
const sun=new T3.Mesh(new T3.CircleGeometry(1,72),new T3.MeshBasicMaterial({color:0xF2A541,toneMapped:false}));rn.outputColorSpace=T3.LinearSRGBColorSpace;T3.ColorManagement.enabled=false;sun.material.color.setRGB(.949,.647,.255);sc.add(sun);
function light(){dress();const d=look()==="day";uD.value=d?1:0;rn.setClearColor(d?0xEFE7D0:0x05090D);stars.visible=!d;sun.visible=d&&!ph();[beams,em].forEach(m=>{m.material.blending=d?T3.NormalBlending:T3.AdditiveBlending;m.material.needsUpdate=true});
const h=home();sun.position.set(h[3]-Math.sin(h[0])*26+1.4,-2.6,h[5]-Math.cos(h[0])*26);sun.rotation.y=h[0];sun.scale.setScalar(4.6)}
/* camera: az, el, dist, target x y z, sideways shift of the picture */
const home=()=>ph()?[-1.22,.60,70,-1.5,1.2,-1.2,.05,-.11]:[-.20,.47,37.5,.2,3.1,-.4,0,-.01];
let sel=0,cur=still?home():[-.95,.13,13,-10.5,1.4,1.0,0,0],from=cur.slice(),to=home(),ft=0,fd=still?0:4200,dx=0,mx=0,my=0,sxx=0,syy=0,focus=null,hov=null,start=performance.now(),vw=1,vh=1;
const fly=(v,d)=>{from=cur.slice();to=v;ft=performance.now();fd=still?0:d};ft=start;
function size(){vw=W.clientWidth;vh=W.clientHeight;rn.setPixelRatio(Math.min(devicePixelRatio||1,ph()?1.6:2)*q);rn.setSize(vw,vh,false);cam.aspect=vw/vh;uS.value=vh*rn.getPixelRatio()/ (2*Math.tan(cam.fov*Math.PI/360));if(!focus&&performance.now()-ft>fd){cur=home();to=home()}place=0}
/* labels */
const svg=$("ln");T.forEach(t=>{const b=document.createElement("button");b.className="l hd0";b.innerHTML=nm(t)+"<span></span>";b.onclick=()=>open(t);b.onpointerenter=()=>hov=t;b.onpointerleave=()=>hov=null;$("lb").append(b);t.lb=b;t.ln=document.createElementNS("http://www.w3.org/2000/svg","line");svg.append(t.ln);t.ox=0;t.oy=0;t.tx=0;t.ty=0;t.show=false});
let place=0;const v3=new T3.Vector3(),proj=(x,y,z)=>{v3.set(x,y,z).project(cam);return[(v3.x+1)/2*vw,(1-v3.y)/2*vh]};
function labels(now){const list=T.map(t=>{const e=t.days[days[sel]]||{},hh=(e.left||0)/300*HM;const a=proj(uP[t.i].x,uP[t.i].y+Math.max(hh,.12)*1.02,uP[t.i].z);t.sx=a[0];t.sy=a[1];const z=proj(uP[t.i].x,uP[t.i].y,uP[t.i].z);t.bx=z[0];t.by=z[1];return t});
 if(now-place>300){place=now;const box=[],top=$("s").parentNode.getBoundingClientRect(),hb=[0,0,Math.min(vw,ph()?vw:Math.max($("h").getBoundingClientRect().left+hw+20,520)),top.height+4];box.push(hb);
  const pr=t=>{const e=t.days[days[sel]]||{};return(t===hov?1e6:0)+(e.left||0)+(e.left===0?.5:0)+(t.show?25:0)};let cnt=0,max=ph()?9:23;
  list.slice().sort((a,b)=>pr(b)-pr(a)).forEach(t=>{const w=t.lb.offsetWidth+4,h=36;let best=null;const X=[0,-w*.55,w*.55,-w*1.05,w*1.05];if(cnt<max)for(let r=0;r<(ph()?4:9);r++)for(const ox of X){const x0=t.sx+ox-w/2,y0=t.sy-h-6-r*22;if(x0<4||x0+w>vw-4||y0<6||y0+h>vh-90)continue;if(box.some(b=>x0<b[2]&&x0+w>b[0]&&y0<b[3]&&y0+h>b[1]))continue;const cost=r*22+Math.abs(ox)*.45+(Math.abs(ox-t.tx)+Math.abs(-r*22-t.ty)>1?14:0);if(!best||cost<best[0])best=[cost,ox,-r*22,x0,y0]}
   t.show=!!best;if(best){cnt++;t.tx=best[1];t.ty=best[2];box.push([best[3],best[4],best[3]+w,best[4]+h])}})}
 list.forEach(t=>{const k=still?1:.3;if(!t.was&&t.show){t.ox=t.tx;t.oy=t.ty}t.was=t.show;t.ox+=(t.tx-t.ox)*k;t.oy+=(t.ty-t.oy)*k;const w=t.lb.offsetWidth;t.lb.style.transform=`translate(${(t.sx+t.ox-w/2).toFixed(1)}px,${(t.sy+t.oy-42).toFixed(1)}px)`;t.lb.classList.toggle("hd0",!t.show);t.lb.classList.toggle("hv",t===hov);const far=Math.hypot(t.ox,t.oy)>12&&t.show;t.ln.style.display=far?"":"none";if(far){t.ln.setAttribute("x1",t.sx);t.ln.setAttribute("y1",t.sy);t.ln.setAttribute("x2",t.sx+t.ox);t.ln.setAttribute("y2",t.sy+t.oy-3)}})}
let soft=false,slow=16,qt=start,q=1,hw=400,last=start,lit=still?1:0;
function frame(now){requestAnimationFrame(frame);if(document.hidden)return;if(soft){soft=false;size()}/* before drawing: resizing clears the picture */const dt=Math.min(.05,(now-last)/1000);last=now;uT.value=still?0:now/1000;
 let u=fd?Math.min(1,(now-ft)/fd):1;const s=u<.5?4*u*u*u:1-Math.pow(-2*u+2,3)/2;cur=from.map((a,i)=>a+(to[i]-a)*s);uI.value=still?1:Math.min(1,(now-start)/1600);
 sxx+=(mx-sxx)*.04;syy+=(my-syy)*.04;const dr=still||focus?0:Math.sin(now/9000)*.05,az=cur[0]+dx+dr+sxx*.05,el=Math.max(.08,cur[1]+syy*.03),d=cur[2]*(ph()||vw/vh>1.35?1:1.35/(vw/vh));
 cam.position.set(cur[3]+Math.sin(az)*Math.cos(el)*d,cur[4]+Math.sin(el)*d,cur[5]+Math.cos(az)*Math.cos(el)*d);cam.lookAt(cur[3],cur[4],cur[5]);cam.setViewOffset(vw,vh,cur[6]*vw,cur[7]*vh,vw,vh);cam.updateMatrixWorld();
 const age=(now-start)/1000;T.forEach((t,i)=>{const e=t.days[days[sel]]||{},go=still||age>1.1+(t.w[0]+13)*.075,k=still?1:1-Math.exp(-dt*4.2);const H=go&&e.left?Math.max(.16,e.left/300*HM):0,B=go&&e.left!=null?e.total-e.left:0;t.h+=(H-t.h)*k;t.b+=(B-t.b)*k;if(Math.abs(B-t.b)<.4)t.b=B;const hot=t===hov||t===focus?1:0;bH.setXY(i,t.h,hot);uB.value[i]=t.b;const fr=t.b/Math.max(1,t.cap);uL[i].set(Math.min(1,t.h/HM*.75+(t.h>.1?.22:0))*(1+hot*.5),fr*(e.left===0?.95:.45)*(e.left===0&&!still?.88+.12*Math.sin(now/700+i):1))});bH.needsUpdate=true;
 rn.render(sc,cam);if(now-ft>fd-500)W.classList.remove('in');if(!focus)labels(now);
 /* slow graphics: draw fewer pixels rather than stutter */
 if(dt<.05||now-start>1500){slow+=(dt*1000-slow)*.03;if(slow>30&&now-qt>2500&&q>.6){q*=.8;qt=now;soft=true}}}
/* choosing */
function open(t){focus=t;hov=null;W.classList.add("fly");dx=0;const p=uP[t.i],wide=!ph();const e=t.days[days[sel]]||{},hh=(e.left||0)/300*HM;fly([p.x<0?-.55:.35,.30,13.5,p.x,p.y+Math.max(1.2,hh*.40),p.z,wide?.17:0,wide?0:.24],1500);setTimeout(()=>{if(focus===t)sheet(t,days,days[sel],i=>go(i))},still?0:850)}
/* the panel sits beside the mountain, so the calendar can change the light live */
SH.addEventListener("close",()=>{focus=null;W.classList.remove("fly");dx=0;fly(home(),1300);place=0});
function hit(x,y){let b=null,bd=ph()?30:20;T.forEach(t=>{const top=t.sy-8,bot=t.by+12;if(y<top||y>bot)return;const k=(y-top)/(bot-top),d=Math.abs(x-(t.sx+(t.bx-t.sx)*k));if(d<bd){bd=d;b=t}});return b}
let dn=null;gl.onpointerdown=e=>{dn=[e.clientX,dx,0];gl.setPointerCapture(e.pointerId)};
gl.onpointermove=e=>{const r=gl.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top;mx=x/vw*2-1;my=y/vh*2-1;if(dn){const m=e.clientX-dn[0];dn[2]=Math.max(dn[2],Math.abs(m));if(dn[2]>5){dx=Math.max(-.9,Math.min(.9,dn[1]-m*.004));gl.classList.add("dr")}}else if(e.pointerType==="mouse"){hov=hit(x,y);gl.classList.toggle("pt",!!hov)}};
gl.onpointerup=e=>{const r=gl.getBoundingClientRect();if(dn&&dn[2]<=5&&!focus){const t=hit(e.clientX-r.left,e.clientY-r.top);if(t)open(t)}dn=null;gl.classList.remove("dr")};gl.onpointercancel=()=>{dn=null;gl.classList.remove("dr")};
addEventListener("resize",()=>{size();light()});size();light();setInterval(light,60000);requestAnimationFrame(frame);
return{open,date(i){sel=i;place=0;const r=document.createRange();r.selectNodeContents($("h"));hw=r.getBoundingClientRect().width;T.forEach(t=>{const e=t.days[days[i]],s=state(e);t.lb.className="l"+(s==="full"?" f":!e||e.left==null?" c":"")+(t.show?"":" hd0");t.lb.lastChild.textContent=s+(t.far?", far north":"")})}}}

function fail(m){$("w").className="off";$("h").textContent="Karnataka trek slots";$("s").textContent=m;$("t").hidden=true}
async function main(){
dress();setInterval(dress,60000);
let D;try{const r=await(window.SLOTS||fetch("slots.json"));if(!r.ok)throw 0;D=await r.json();DET=await fetch("treks.json?v=3").then(r=>r.json()).catch(()=>({}))}catch(e){return fail("We couldn't load the latest check. Refresh in a minute, or look on the booking portal.")}
if(D.paused)return fail("We've paused this page and taken the numbers down. You can still check and book on the forest department's portal.");
const T=D.treks,days=[...new Set(T.flatMap(t=>Object.keys(t.days)))].sort().filter(x=>!late(x));
if(!days.length)return fail("The last check is too old to show. Look on the booking portal for now.");
if(Date.now()/1000-D.checked>5*3600){$("warn").hidden=false;$("warn").textContent="These numbers are from "+ago(D.checked)+". Check the portal before you plan."}
let map=null,S,at=0;const show=i=>{at=i;$("h").textContent=longd(days[i]);$("s").textContent=totals(T,days[i])+". Checked "+ago(D.checked)+".";
$("li").innerHTML=T.slice().sort((a,b)=>((b.days[days[i]]||{}).left||0)-((a.days[days[i]]||{}).left||0)).map(t=>'<button data-t="'+esc(t.id)+'"><span>'+nm(t)+"</span><span>"+state(t.days[days[i]])+"</span></button>").join("");if(map)map.date(i)};
const want=days.indexOf((location.hash.match(/\d{4}-\d\d-\d\d/)||[])[0]),sat=days.findIndex(x=>dd(x).getUTCDay()===6);
S=strip($("t"),T,days,i=>{show(i);if(S)history.replaceState(null,"","#"+days[i])},want>=0?want:Math.max(0,sat));
const placed=T.filter(t=>DET[t.id]&&DET[t.id].pos);
$("li").onclick=e=>{const b=e.target.closest("button");if(!b)return;const t=T.find(t=>String(t.id)===b.dataset.t);if(map&&placed.includes(t)){scrollTo({top:0,behavior:still?"auto":"smooth"});map.open(t)}else sheet(t,days,days[at],i=>S.go(i))};
try{map=await night(placed,days,i=>S.go(i));map.date(at)}catch(e){console.warn("Map not available, showing the list",e);$("w").className="off"}
}
main();
