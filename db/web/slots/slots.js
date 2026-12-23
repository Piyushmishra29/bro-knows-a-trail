(function(){
"use strict";
var $=function(i){return document.getElementById(i)},H=document.documentElement;
/* names people use, and the matching page on Trail maps. A trek missing here still shows, under the portal's name. */
var KNOWN={143:["Hulukudi Betta"],77:["Makalidurga",6716],117:["Kaiwara Betta",68850],80:["Skandagiri",68533],85:["Ballalarayana Durga",142],84:["Bandaje Falls",155],98:["Ettina Bhuja",137],114:["Gangadikal",6496],144:["Karshigudda"],112:["Kudremukha",136],110:["Kurinjal",157],88:["Merthigudda",66931],113:["Nethravathi"],126:["Chandrampalli, long trail"],127:["Chandrampalli, short trail"],73:["Kumara Parvatha from Beedahalli",67058],50:["Kutiyala to Sharadhabbi"],71:["Shesha Parvatha from Subrahmanya"],65:["Tadiandamol",67056],63:["Nishani Motte from Talacauvery",129],131:["Bidirukatte"],128:["Savandurga",68424],119:["Kodachadri via Hidlumane",6556]};
var DIST={21:"Bengaluru Rural",28:"Chikkaballapur",17:"Chikkamagaluru",24:"Dakshina Kannada",4:"Kalaburagi",25:"Kodagu",29:"Ramanagara",15:"Shivamogga"};
var NEAR=["21","28","29"],MAIN=NEAR.concat("17","25");
var AREAS=[["all","All Karnataka",function(){return true}],["near","Near Bengaluru",function(d){return NEAR.indexOf(d)>=0}],["17","Chikkamagaluru",function(d){return d==="17"}],["25","Kodagu",function(d){return d==="25"}],["rest","Elsewhere",function(d){return MAIN.indexOf(d)<0}]];
var WD=["Sunday","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"],MO=["January","February","March","April","May","June","July","August","September","October","November","December"];
var D,days=[],S={day:null,area:"all",ppl:2,open:null},peaks=[];
try{S.ppl=Math.min(20,Math.max(1,+localStorage.getItem("bkat.ppl")||2))}catch(e){}

function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function dt(iso){return new Date(iso+"T00:00:00Z")}
function long(iso){var d=dt(iso);return WD[d.getUTCDay()]+" "+d.getUTCDate()+" "+MO[d.getUTCMonth()]}
function short(iso){var d=dt(iso);return WD[d.getUTCDay()].slice(0,3)+" "+d.getUTCDate()+" "+MO[d.getUTCMonth()].slice(0,3)}
function n(x){return x.toLocaleString("en-IN")}
function nowIST(){return new Date(Date.now()+198e5)}
function ist(t){return new Date(t*1000).toLocaleTimeString("en-IN",{timeZone:"Asia/Kolkata",hour:"numeric",minute:"2-digit"})}
function ago(t){var m=Math.max(0,Math.round(Date.now()/60000-t/60));return m<2?"just now":m<60?m+" minutes ago":m<120?"1 hour ago":m<2880?Math.floor(m/60)+" hours ago":Math.floor(m/1440)+" days ago"}
function area(){return AREAS.filter(function(a){return a[0]===S.area})[0]}
function shown(){var f=area()[2];return D.treks.filter(function(t){return f(t.district)})}
function name(t){return KNOWN[t.id]?KNOWN[t.id][0]:t.name}
/* left: a number, or null when the date can't be booked */
function left(t,iso){var e=t.days[iso];return e&&e.left!=null&&!late(iso)?e.left:null}
function late(iso){var x=nowIST(),today=x.toISOString().slice(0,10),tom=new Date(x.getTime()+864e5).toISOString().slice(0,10);return iso<=today||(iso===tom&&x.getUTCHours()>=12)}

function start(d){
  D=d;var set={};
  d.treks.forEach(function(t){Object.keys(t.days).forEach(function(k){set[k]=1})});
  days=Object.keys(set).sort().filter(function(x){return !late(x)});
  if(!days.length)return fail("The last check is too old to show. We'll be back with fresh numbers after the next one.");
  var want=(location.hash.match(/\d{4}-\d\d-\d\d/)||[])[0];
  S.day=days.indexOf(want)>=0?want:days.filter(function(x){return dt(x).getUTCDay()===6})[0]||days[0];
  if(Date.now()/1000-d.checked>5*3600){$("warn").hidden=false;$("warn").textContent="These numbers are from "+ago(d.checked)+". The portal hasn't answered since, so check there before you plan."}
  $("areas").innerHTML=AREAS.map(function(a){return'<button type="button" data-a="'+a[0]+'">'+a[1]+"</button>"}).join("");
  build();draw();centre(false);
}

/* the range */
var W=1000,TH=300,BASE=300;
function build(){
  $("range-in").innerHTML='<svg viewBox="0 0 '+W+" "+TH+'" preserveAspectRatio="none" aria-hidden="true"><g id="pk"></g></svg><div class="days" role="group" aria-label="Date">'+days.map(function(x){
    var d=dt(x),k=d.getUTCDay();return'<button type="button" data-d="'+x+'"'+(k===0||k===6?' class="we"':"")+"><i>"+WD[k].slice(0,3)+"</i><b>"+d.getUTCDate()+"</b></button>"}).join("")+"</div>";
  var svg=$("range-in").querySelector("svg"),sun=document.createElement("div");
  sun.className="sky";sun.innerHTML='<div class="disc" id="disc"></div>';svg.parentNode.insertBefore(sun,svg);
}
function totals(){var ts=shown();return days.map(function(x){return ts.reduce(function(a,t){return a+(left(t,x)||0)},0)})}
function range(){
  var tot=totals(),max=Math.max.apply(0,tot)||1,w=W/days.length,sel=days.indexOf(S.day),out=[];
  peaks=tot.map(function(v){return v/max});
  peaks.forEach(function(p,i){
    if(!p)return;
    /* the summit is the number; the flanks and the ridge line below it are only drawing */
    var cx=(i+.5)*w,h=p*(BASE-46),y=BASE-h,q=((i*37)%11)/10,l=w*(1.5+q*.5),r=w*(2-q*.5),P=function(x,f){return(cx+x).toFixed(1)+" "+(y+h*f).toFixed(1)};
    var edge=[P(w*.16,.2),P(-w*.1,.38),P(w*.22,.6),P(w*(q-.6)*.5,1)];
    out.push([h,'<g class="'+(i===sel?"on":"")+'"><path class="lit" d="M'+P(-l,1)+"L"+P(-l*.42,.5)+"L"+P(0,0)+"L"+edge.join("L")+'Z"/><path class="shade" d="M'+P(0,0)+"L"+P(r*.36,.46)+"L"+P(r,1)+"L"+edge.slice().reverse().join("L")+'Z"/></g>',i===sel]);
  });
  out.sort(function(a,b){return a[2]-b[2]||b[0]-a[0]});
  $("pk").innerHTML=out.map(function(o){return o[1]}).join("");
  var disc=$("disc");disc.style.left=(sel+.5)/days.length*100+"%";disc.style.setProperty("--h",(peaks[sel]||0)*(BASE-46)/BASE);
  [].forEach.call($("range-in").querySelectorAll("[data-d]"),function(b,i){b.setAttribute("aria-pressed",i===sel);b.setAttribute("aria-label",long(days[i])+", "+n(tot[i])+" places left");b.tabIndex=i===sel?0:-1});
  return tot[sel];
}
function centre(smooth){
  var r=$("range"),b=r.querySelector("[aria-pressed=true]");if(!b)return;
  r.scrollTo({left:b.offsetLeft+b.offsetWidth/2-r.clientWidth/2+parseFloat(getComputedStyle(r).paddingLeft),behavior:smooth&&!matchMedia("(prefers-reduced-motion:reduce)").matches?"smooth":"auto"});
}

/* the treks */
function mini(t){
  var w=100/days.length,m=1;days.forEach(function(x){var e=t.days[x];if(e&&e.total>m)m=e.total});
  return'<svg class="mini" viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true"><line x1="0" x2="100" y1="30" y2="30"/>'+days.map(function(x,i){
    var v=left(t,x);if(!v)return"";var c=(i+.5)*w;return'<path'+(x===S.day?' class="on"':"")+' d="M'+(c-w*.95).toFixed(2)+" 30L"+c.toFixed(2)+" "+(30-28*v/m).toFixed(2)+"L"+(c+w*.95).toFixed(2)+' 30Z"/>'}).join("")+"</svg>";
}
function next(t){for(var i=0;i<days.length;i++)if(days[i]>S.day&&left(t,days[i])>=S.ppl)return days[i];for(i=0;i<days.length;i++)if(left(t,days[i])>=S.ppl)return days[i];return null}
function facts(t){var f=[DIST[t.district]||"Karnataka"];if(t.km)f.push(t.km+" km");if(t.hours)f.push(t.hours+" hours");if(t.grade)f.push(t.grade.toLowerCase());return f.join(", ")}
function num(t,kind){
  var e=t.days[S.day]||{},x,s="";
  if(kind==="open"||kind==="tight"){
    if(e.was!=null&&e.was!==e.left)s=e.was>e.left?n(e.was-e.left)+" booked since the last check":n(e.left-e.was)+" came back since the last check";
    return"<b>"+n(e.left)+"</b><span>of "+n(e.total)+" left</span>"+(s?"<small>"+s+"</small>":"");
  }
  x=next(t);
  return"<b>"+(kind==="full"?"Full":kind==="closed"?"Closed":"Not read yet")+"</b><small>"+(x?"Next with room: "+short(x):"No room in the next 30 days")+"</small>";
}
function cal(t){
  var first=(dt(days[0]).getUTCDay()+6)%7,h=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"].map(function(x){return"<i>"+x+"</i>"}).join("");
  for(var i=0;i<first;i++)h+="<span></span>";
  return'<div class="cal">'+h+days.map(function(x,i){
    var v=left(t,x),e=t.days[x]||{},d=dt(x),lab=d.getUTCDate()+(i===0||d.getUTCDate()===1?" "+MO[d.getUTCMonth()].slice(0,3):"");
    if(v==null)return'<span class="no"><small>'+lab+"</small><b>"+(e.closed?"Closed":"No data")+"</b></span>";
    return'<button type="button" data-d="'+x+'" class="'+(v?"":"full")+'" style="--p:'+(v/e.total).toFixed(2)+'" aria-pressed="'+(x===S.day)+'" aria-label="'+long(x)+", "+(v?v+" places left":"full")+'"><small>'+lab+"</small><b>"+(v||"Full")+"</b></button>"}).join("")+"</div>";
}
function detail(t,kind){
  var e=t.days[S.day]||{},k=KNOWN[t.id]||[],p=S.day.split("-").reverse().join("-");
  var go=kind==="open"||kind==="tight";
  return'<div class="more">'+cal(t)+'<div class="book"><h3>'+(go?"Book "+short(S.day):"Pick another day to book")+"</h3>"+
    (go?"<p>On the portal, choose:</p><ol><li>District: <b>"+esc(DIST[t.district]||"")+"</b></li><li>Trek: <b>"+esc(t.name)+"</b></li><li>Date: <b>"+p+"</b>"+(!e.slots&&t.time?", entry "+esc(t.time):"")+"</li>"+(e.slots?"<li>Entry time: "+e.slots.map(function(s){return"<b>"+esc(s.time)+"</b>, "+s.left+" left"}).join(" or ")+"</li>":"")+"</ol>":'<p style="margin-bottom:1.1rem">Tap any day with a number to see this trek and everything else open then.</p>')+
    '<div class="acts"><a class="btn" href="'+esc(D.source)+'/" target="_blank" rel="noopener">Open the booking portal</a>'+(k[1]?'<a class="btn alt" href="https://trails.broknowsaspot.online/trail/'+k[1]+'">See the trail map</a>':"")+"</div>"+
    (e.at?'<p class="read">Read from the portal at '+ist(e.at)+", "+ago(e.at)+".</p>":"")+"</div></div>";
}
function draw(){
  var tot=range(),g={open:[],tight:[],full:[],closed:[],unknown:[]};
  shown().forEach(function(t){var v=left(t,S.day),e=t.days[S.day];g[v==null?(e&&e.closed?"closed":"unknown"):v===0?"full":v<S.ppl?"tight":"open"].push(t)});
  var by=function(a,b){return(left(b,S.day)||0)-(left(a,S.day)||0)||name(a).localeCompare(name(b))};
  $("day").textContent=long(S.day);
  $("sum").textContent=(tot?n(tot)+" places left on "+(g.open.length+g.tight.length)+" treks":"No places left")+(S.area==="all"?" across Karnataka":"")+". Checked "+ago(D.checked)+".";
  [].forEach.call($("areas").children,function(b){b.setAttribute("aria-pressed",b.dataset.a===S.area)});
  $("ppl").textContent=S.ppl;$("less").disabled=S.ppl<=1;$("more").disabled=S.ppl>=20;
  var T={open:"Room for "+(S.ppl===1?"one":S.ppl),tight:"Not enough for your group",full:"Full",closed:"Closed that day",unknown:"Not read yet"};
  $("list").innerHTML=["open","tight","full","closed","unknown"].map(function(k){
    var L=g[k].sort(by);
    if(!L.length)return k==="open"?'<p class="none">Nothing has room for '+S.ppl+" that day. Try a taller peak, or a weekday.</p>":"";
    return'<h2 class="grp">'+T[k]+"</h2>"+L.map(function(t){
      var e=t.days[S.day]||{},o=S.open===t.id,low=k==="tight"||(k==="open"&&e.left/e.total<.2);
      return'<article class="trek '+(low?"low":k==="open"?"":"off")+'"><button type="button" class="row" data-t="'+esc(t.id)+'" aria-expanded="'+o+'"><span><span class="nm">'+esc(name(t))+'</span><span class="ft">'+esc(facts(t))+"</span></span>"+mini(t)+'<span class="num">'+num(t,k)+'</span><svg class="chev" viewBox="0 0 24 24" aria-hidden="true"><path d="m5 9 7 7 7-7"/></svg></button>'+(o?detail(t,k):"")+"</article>"}).join("");
  }).join("");
}
function pick(x,focus){S.day=x;history.replaceState(null,"","#"+x);draw();centre(true);if(focus)$("range-in").querySelector("[aria-pressed=true]").focus({preventScroll:true})}
function fail(m){$("sum").textContent=m;$("key").hidden=true;$("range").hidden=true;document.querySelector(".bar").hidden=true}

$("range").addEventListener("click",function(e){var b=e.target.closest("[data-d]");if(b)pick(b.dataset.d)});
$("range").addEventListener("keydown",function(e){
  var i=days.indexOf(S.day),j={ArrowLeft:i-1,ArrowRight:i+1,Home:0,End:days.length-1}[e.key];
  if(j==null||!days[j])return;e.preventDefault();pick(days[j],true)});
$("list").addEventListener("click",function(e){
  var c=e.target.closest("[data-d]"),r=e.target.closest("[data-t]"),id=S.open,sel;
  if(c){var y=c.getBoundingClientRect().top;pick(c.dataset.d);sel=$("list").querySelector('.cal [data-d="'+c.dataset.d+'"]');if(sel){scrollBy({top:sel.getBoundingClientRect().top-y,behavior:"instant"});sel.focus({preventScroll:true})}return}
  if(r){S.open=id===r.dataset.t?null:r.dataset.t;var t0=r.getBoundingClientRect().top;draw();sel=$("list").querySelector('[data-t="'+r.dataset.t+'"]');scrollBy({top:sel.getBoundingClientRect().top-t0,behavior:"instant"});sel.focus({preventScroll:true})}});
$("areas").addEventListener("click",function(e){var b=e.target.closest("[data-a]");if(b){S.area=b.dataset.a;draw()}});
function ppl(d){S.ppl=Math.min(20,Math.max(1,S.ppl+d));try{localStorage.setItem("bkat.ppl",S.ppl)}catch(e){}draw()}
$("less").onclick=function(){ppl(-1)};$("more").onclick=function(){ppl(1)};
$("theme").onclick=function(){var t=H.dataset.theme==="dark"?"light":"dark";H.dataset.theme=t;try{localStorage.setItem("bkat.theme",t)}catch(e){}};
(window.SLOTS||fetch("slots.json")).then(function(r){if(!r.ok)throw 0;return r.json()}).then(start).catch(function(e){if(e)console.error(e);fail("We couldn't load the latest check. Refresh in a minute, or look on the booking portal.")});
})();
