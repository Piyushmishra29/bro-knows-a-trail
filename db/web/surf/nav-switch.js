/* Product switcher next to the logo: Trail maps <-> Tide charts.
   Drop-in: include this script on any page whose header has <a class="brand">…<span>Label</span></a>.
   It replaces the span with a dropdown button. Styles are injected so the page CSS needs no change. */
(function(){
  const brand=document.querySelector('#top .brand');if(!brand||document.getElementById('pswitch'))return;
  // In production each product has its own domain; locally they are sub-folders of one site.
  const H=location.hostname,prod=/(^|\.)broknowsaspot\.online$/.test(H);
  const D={trips:'https://broknowsaspot.online/',trails:'https://trails.broknowsaspot.online/',surf:'https://surf.broknowsaspot.online/',wildlife:'https://wildlife.broknowsaspot.online/',glovebox:'https://glovebox.broknowsaspot.online/'};
  const surf=prod?H.indexOf('surf.')===0:/\/surf\/?/.test(location.pathname);
  const wildlife=prod?H.indexOf('wildlife.')===0:/\/wildlife\/?/.test(location.pathname);
  const trips=prod?(H==='broknowsaspot.online'||H==='www.broknowsaspot.online'):/\/trips\/?/.test(location.pathname);
  const glovebox=prod?H.indexOf('glovebox.')===0:/\/glovebox\/?/.test(location.pathname);
  const base=(surf||trips||wildlife||glovebox)?'../':'';
  if(prod)document.addEventListener('click',function(e){const a=e.target.closest&&e.target.closest('a[href]');if(!a)return;const h=a.getAttribute('href');
    if(h.indexOf('../surf/')===0)a.href=D.surf+h.slice(8);else if(h.indexOf('../trips/')===0)a.href=D.trips+h.slice(9);else if(h.indexOf('../wildlife/')===0)a.href=D.wildlife+h.slice(12);else if(h.indexOf('../glovebox/')===0)a.href=D.glovebox+h.slice(12);else if(h.indexOf('../')===0)a.href=D.trails+h.slice(3);
    else if(h==='surf/'||h==='trips/'||h==='wildlife/'||h==='glovebox/')a.href=D[h.slice(0,-1)]},true);
  const items=[
    {k:'trips',href:prod?D.trips:base+'trips/',t:'Trips',d:'South Coast, Sri Lanka, Feb 2027',
     ic:'<circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'},
    {k:'trails',href:prod?D.trails:base||'./',t:'Trail maps',d:'Footpaths, peaks and places',
     ic:'<path d="M4 20c3-1 4-5 7-6s4 2 6 0 2-6 3-8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-dasharray="1 3.5"/><path d="m3 12 4-6 3 4 2-2 4 4" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'},
    {k:'surf',href:prod?D.surf:base+'surf/',t:'Tide charts',d:'Surf spots, tides and swell',
     ic:'<path d="M2 15c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2M2 19c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><path d="M5 11c0-4 3-7 7-7 3 0 5 2 5 4-2-1-5 0-5 3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'},
    {k:'wildlife',href:prod?D.wildlife:base+'wildlife/',t:'Wildlife',d:'Parks, tiger reserves & species',
     ic:'<circle cx="8" cy="9" r="1.7" fill="currentColor"/><circle cx="12" cy="6.8" r="1.7" fill="currentColor"/><circle cx="16" cy="9" r="1.7" fill="currentColor"/><circle cx="6.2" cy="13.5" r="1.5" fill="currentColor"/><path d="M12 11.5c-2.6 0-4.6 2.1-4.6 4.4 0 1.7 1.3 2.8 2.9 2.6.6-.1 1.1-.4 1.7-.4s1.1.3 1.7.4c1.6.2 2.9-.9 2.9-2.6 0-2.3-2-4.4-4.6-4.4z" fill="currentColor"/>'},
    {k:'glovebox',href:prod?D.glovebox:base+'glovebox/',t:'Glovebox',d:'Free guides and maps to print',
     ic:'<path d="M5 4h9l5 5v11H5z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M12 10v6m-3-3 3 3 3-3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'}
  ];
  const cur=trips?items[0]:surf?items[2]:wildlife?items[3]:glovebox?items[4]:items[1];
  const css=`#pswitch{position:relative;flex:none}
#pswitch>button{display:flex;align-items:center;gap:.45rem;margin-left:-.6rem;padding:.45rem .7rem .45rem .9rem;position:relative;border:0;background:none;color:#F2E9CE;font:800 .78rem/1 Archivo,system-ui,sans-serif;letter-spacing:.18em;text-transform:uppercase;cursor:pointer;border-radius:0 .4rem .4rem 0;-webkit-tap-highlight-color:transparent}
#pswitch>button::before{content:"";position:absolute;left:0;top:.1rem;bottom:.1rem;width:.17rem;background:radial-gradient(circle closest-side,rgba(242,233,206,.62) 90%,transparent) 0 50%/.17rem .5rem repeat-y}
#pswitch>button:hover,#pswitch>button[aria-expanded=true]{background-color:rgba(242,233,206,.1)}
#pswitch>button:focus-visible{outline:2px solid #63C48C;outline-offset:2px}
#pswitch>button svg{width:.7rem;height:.7rem;transition:transform .2s}
#pswitch>button[aria-expanded=true] svg{transform:rotate(180deg)}
#pswitch ul{position:absolute;z-index:80;left:-.4rem;top:calc(100% + .5rem);width:19rem;max-width:calc(100vw - 1.2rem);margin:0;padding:.45rem;list-style:none;background:#141B17;color:#F2E9CE;border:1px solid rgba(242,233,206,.16);border-radius:.9rem;box-shadow:0 22px 50px rgba(0,0,0,.55);transform-origin:top left;animation:psw .16s ease-out}
#pswitch ul.flip{left:auto;right:0}
@keyframes psw{from{opacity:0;transform:translateY(-4px) scale(.98)}}
#pswitch a{display:grid;grid-template-columns:2.6rem 1fr auto;gap:.8rem;align-items:center;min-height:3.6rem;padding:.5rem .7rem .5rem .55rem;border-radius:.6rem;text-decoration:none;color:inherit;-webkit-tap-highlight-color:transparent}
#pswitch a:hover,#pswitch a:focus-visible{background:rgba(242,233,206,.09);outline:0}
#pswitch a:active{background:rgba(99,196,140,.2)}
#pswitch a[aria-current]{background:rgba(99,196,140,.13)}
#pswitch a i{display:grid;place-items:center;width:2.6rem;height:2.6rem;border-radius:.6rem;background:#1F6B47;color:#F2E9CE}
#pswitch a[data-k=surf] i{background:#0F4C5C}
#pswitch a[data-k=trips] i{background:#F0A21E;color:#1A1206}#pswitch a[data-k=trips][aria-current]{background:rgba(240,162,30,.13)}#pswitch a[data-k=trips] em{color:#F0A21E}
#pswitch a[data-k=wildlife] i{background:#3A4F2A}
#pswitch a[data-k=glovebox] i{background:#5A3E2B}
#pswitch a i svg{width:1.4rem;height:1.4rem}
#pswitch a b{display:block;font:800 1.02rem/1.15 Archivo,system-ui,sans-serif;font-stretch:80%}
#pswitch a small{display:block;color:rgba(242,233,206,.66);font-size:.8rem;line-height:1.25;margin-top:.12rem}
#pswitch a em{font:700 .72rem/1 Archivo,system-ui,sans-serif;font-style:normal;color:#63C48C}
#pswitch-bg{position:fixed;inset:0;z-index:79;background:rgba(6,10,8,.6);display:none}
@media (max-width:720px){#pswitch>button.nodiv-m::before{display:none}}
@media (max-width:700px){
#pswitch>button{min-height:2.75rem;padding:.6rem .7rem .6rem .8rem}
#pswitch ul,#pswitch ul.flip{position:fixed;left:.6rem;right:.6rem;top:var(--psw-top,3.5rem);width:auto;max-width:none;padding:.5rem}
#pswitch a{min-height:4.1rem;padding:.6rem .8rem .6rem .6rem}
#pswitch a b{font-size:1.12rem}#pswitch a small{font-size:.86rem}
#pswitch-bg.on{display:block}}
@media (prefers-reduced-motion:reduce){#pswitch ul{animation:none}}`;
  const st=document.createElement('style');st.textContent=css;document.head.appendChild(st);
  const old=brand.querySelector('span');if(old)old.remove();
  const w=document.createElement('div');w.id='pswitch';
  w.innerHTML=`<button type="button" aria-haspopup="true" aria-expanded="false" aria-controls="pswitch-m">${cur.t}<svg viewBox="0 0 12 12" aria-hidden="true"><path d="m2 4 4 4 4-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button>
<ul id="pswitch-m" hidden>${items.map(i=>`<li><a href="${i.href}" data-k="${i.k}"${i===cur?' aria-current="page"':''}><i><svg viewBox="0 0 24 24" aria-hidden="true">${i.ic}</svg></i><span><b>${i.t}</b><small>${i.d}</small></span>${i===cur?'<em>Here</em>':''}</a></li>`).join('')}</ul>`;
  brand.after(w);
  if(surf)w.querySelector('button').classList.add('nodiv-m');
  // keep the dotted divider clear of the logo, whatever gap the page's header uses
  const room=()=>{w.style.marginLeft='';const im=brand.querySelector('img')||brand,a=im.getBoundingClientRect(),b=w.querySelector('button').getBoundingClientRect();
    if(!a.width||b.top>=a.bottom||b.bottom<=a.top)return;const d=b.left-a.right;if(d<12)w.style.marginLeft=(12-d)+'px'};
  room();addEventListener('resize',room,{passive:true});addEventListener('load',room);if(document.fonts)document.fonts.ready.then(room);
  const bg=document.createElement('div');bg.id='pswitch-bg';w.appendChild(bg);
  window.BKASites={items,cur};
  // keep the switcher glued to the logo if the page moves other header items around
  new MutationObserver(()=>{if(brand.nextElementSibling!==w&&brand.isConnected)brand.after(w)}).observe(brand.parentElement,{childList:true});
  const btn=w.querySelector('button'),menu=w.querySelector('ul');
  const set=o=>{btn.setAttribute('aria-expanded',o);menu.hidden=!o;bg.classList.toggle('on',o);
    if(o){menu.classList.remove('flip');const top=document.getElementById('top'),b=btn.getBoundingClientRect();
      menu.style.setProperty('--psw-top',Math.round(Math.max(b.bottom,top?Math.min(top.getBoundingClientRect().bottom,b.bottom+40):0)+8)+'px');
      if(menu.getBoundingClientRect().right>innerWidth-8)menu.classList.add('flip');
      if(matchMedia('(hover:hover)').matches)menu.querySelector('a').focus()}};
  bg.addEventListener('click',()=>set(false));
  btn.addEventListener('click',e=>{e.stopPropagation();set(menu.hidden)});
  menu.addEventListener('click',e=>{const a=e.target.closest('a');if(a&&a.getAttribute('aria-current')){e.preventDefault();set(false)}});
  document.addEventListener('click',e=>{if(!w.contains(e.target))set(false)});
  w.addEventListener('keydown',e=>{
    const as=[...menu.querySelectorAll('a')],i=as.indexOf(document.activeElement);
    if(e.key==='Escape'){set(false);btn.focus()}
    else if(e.key==='ArrowDown'){e.preventDefault();if(menu.hidden)set(true);else as[(i+1)%as.length].focus()}
    else if(e.key==='ArrowUp'){e.preventDefault();as[(i-1+as.length)%as.length]?.focus()}
  });
})();
