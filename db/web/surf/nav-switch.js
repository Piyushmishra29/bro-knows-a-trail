/* Product switcher next to the logo: Trail maps <-> Tide charts.
   Drop-in: include this script on any page whose header has <a class="brand">…<span>Label</span></a>.
   It replaces the span with a dropdown button. Styles are injected so the page CSS needs no change. */
(function(){
  const brand=document.querySelector('#top .brand');if(!brand||document.getElementById('pswitch'))return;
  // In production each product has its own domain; locally they are sub-folders of one site.
  const H=location.hostname,prod=/(^|\.)broknowsaspot\.online$/.test(H);
  const D={trips:'https://broknowsaspot.online/',trails:'https://trails.broknowsaspot.online/',surf:'https://surf.broknowsaspot.online/',wildlife:'https://wildlife.broknowsaspot.online/'};
  const surf=prod?H.indexOf('surf.')===0:/\/surf\/?/.test(location.pathname);
  const wildlife=prod?H.indexOf('wildlife.')===0:/\/wildlife\/?/.test(location.pathname);
  const trips=prod?(H==='broknowsaspot.online'||H==='www.broknowsaspot.online'):/\/trips\/?/.test(location.pathname);
  const base=(surf||trips||wildlife)?'../':'';
  if(prod)document.addEventListener('click',function(e){const a=e.target.closest&&e.target.closest('a[href]');if(!a)return;const h=a.getAttribute('href');
    if(h.indexOf('../surf/')===0)a.href=D.surf+h.slice(8);else if(h.indexOf('../trips/')===0)a.href=D.trips+h.slice(9);else if(h.indexOf('../wildlife/')===0)a.href=D.wildlife+h.slice(12);else if(h.indexOf('../')===0)a.href=D.trails+h.slice(3);
    else if(h==='surf/'||h==='trips/'||h==='wildlife/')a.href=D[h.slice(0,-1)]},true);
  const items=[
    {k:'trips',href:prod?D.trips:base+'trips/',t:'Trips',d:'South Coast, Sri Lanka, Feb 2027',
     ic:'<circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'},
    {k:'trails',href:prod?D.trails:base||'./',t:'Trail maps',d:'Footpaths, peaks and places',
     ic:'<path d="M4 20c3-1 4-5 7-6s4 2 6 0 2-6 3-8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-dasharray="1 3.5"/><path d="m3 12 4-6 3 4 2-2 4 4" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'},
    {k:'surf',href:prod?D.surf:base+'surf/',t:'Tide charts',d:'Surf spots, tides and swell',
     ic:'<path d="M2 15c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2M2 19c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><path d="M5 11c0-4 3-7 7-7 3 0 5 2 5 4-2-1-5 0-5 3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'},
    {k:'wildlife',href:prod?D.wildlife:base+'wildlife/',t:'Wildlife',d:'Parks, tiger reserves & species',
     ic:'<circle cx="8" cy="9" r="1.7" fill="currentColor"/><circle cx="12" cy="6.8" r="1.7" fill="currentColor"/><circle cx="16" cy="9" r="1.7" fill="currentColor"/><circle cx="6.2" cy="13.5" r="1.5" fill="currentColor"/><path d="M12 11.5c-2.6 0-4.6 2.1-4.6 4.4 0 1.7 1.3 2.8 2.9 2.6.6-.1 1.1-.4 1.7-.4s1.1.3 1.7.4c1.6.2 2.9-.9 2.9-2.6 0-2.3-2-4.4-4.6-4.4z" fill="currentColor"/>'}
  ];
  const cur=trips?items[0]:surf?items[2]:wildlife?items[3]:items[1];
  const css=`#pswitch{position:relative;flex:none}
#pswitch>button{display:flex;align-items:center;gap:.45rem;margin-left:-.6rem;padding:.45rem .7rem .45rem .9rem;border:0;border-left:.18rem dotted rgba(242,233,206,.55);background:none;color:#F2E9CE;font:800 .78rem/1 Archivo,system-ui,sans-serif;letter-spacing:.18em;text-transform:uppercase;cursor:pointer;border-radius:0 .4rem .4rem 0}
#pswitch>button:hover,#pswitch>button[aria-expanded=true]{background:rgba(242,233,206,.1)}
#pswitch>button svg{width:.7rem;height:.7rem;transition:transform .2s}
#pswitch>button[aria-expanded=true] svg{transform:rotate(180deg)}
#pswitch ul{position:absolute;z-index:80;left:-.4rem;top:calc(100% + .5rem);min-width:17rem;margin:0;padding:.4rem;list-style:none;background:#FBF6E6;color:#221A12;border-radius:.8rem;box-shadow:0 18px 44px rgba(34,26,18,.38);transform-origin:top left;animation:psw .16s ease-out}
@keyframes psw{from{opacity:0;transform:translateY(-4px) scale(.98)}}
#pswitch a{display:grid;grid-template-columns:2.3rem 1fr auto;gap:.7rem;align-items:center;padding:.55rem .6rem;border-radius:.55rem;text-decoration:none;color:inherit}
#pswitch a:hover,#pswitch a:focus-visible{background:#F2E9CE;outline:0}
#pswitch a i{display:grid;place-items:center;width:2.3rem;height:2.3rem;border-radius:.5rem;background:#221A12;color:#F2E9CE}
#pswitch a[data-k=surf] i{background:#0F4C5C}
#pswitch a[data-k=trips] i{background:#B4502A}
#pswitch a[data-k=wildlife] i{background:#1E4D36}
#pswitch a i svg{width:1.3rem;height:1.3rem}
#pswitch a b{display:block;font:800 1rem/1.1 Archivo,system-ui,sans-serif;font-stretch:80%}
#pswitch a small{display:block;color:#6B5D4C;font-size:.78rem;margin-top:.1rem}
#pswitch a em{font:800 .6rem/1 Archivo,system-ui,sans-serif;font-style:normal;letter-spacing:.12em;text-transform:uppercase;color:#B4502A}`;
  const st=document.createElement('style');st.textContent=css;document.head.appendChild(st);
  const old=brand.querySelector('span');if(old)old.remove();
  const w=document.createElement('div');w.id='pswitch';
  w.innerHTML=`<button type="button" aria-haspopup="true" aria-expanded="false" aria-controls="pswitch-m">${cur.t}<svg viewBox="0 0 12 12" aria-hidden="true"><path d="m2 4 4 4 4-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button>
<ul id="pswitch-m" hidden>${items.map(i=>`<li><a href="${i.href}" data-k="${i.k}"${i===cur?' aria-current="page"':''}><i><svg viewBox="0 0 24 24" aria-hidden="true">${i.ic}</svg></i><span><b>${i.t}</b><small>${i.d}</small></span>${i===cur?'<em>Here</em>':''}</a></li>`).join('')}</ul>`;
  brand.after(w);
  // keep the switcher glued to the logo if the page moves other header items around
  new MutationObserver(()=>{if(brand.nextElementSibling!==w&&brand.isConnected)brand.after(w)}).observe(brand.parentElement,{childList:true});
  const btn=w.querySelector('button'),menu=w.querySelector('ul');
  const set=o=>{btn.setAttribute('aria-expanded',o);menu.hidden=!o;if(o)menu.querySelector('a').focus()};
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
