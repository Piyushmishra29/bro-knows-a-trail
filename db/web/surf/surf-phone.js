/* Surf on phones (#100): search button in the bar, saved spots + day mode inside the menu, shorter hero line. */
(function(){
  const top=document.getElementById('top');if(!top)return;
  const phone=matchMedia('(max-width:720px)');
  const $=s=>document.querySelector(s);

  // Shorter hero line on phones
  const lede=$('#lhero .lede'),long=lede&&lede.textContent;
  const SHORT='Live swell and dawn scores for 5,700+ breaks, with trip planning and surf schools.';
  const fit=()=>{if(lede)lede.textContent=phone.matches?SHORT:long};
  fit();phone.addEventListener('change',fit);

  // Search button: shows the header search under the bar
  const qb=document.createElement('button');
  qb.type='button';qb.id='ph-q';qb.className='ph-btn ph-only';qb.setAttribute('aria-label','Search breaks, regions and schools');qb.setAttribute('aria-expanded','false');
  qb.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="m16.5 16.5 4.5 4.5" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
  const place=()=>{const b=$('#sm-burger');top.insertBefore(qb,b&&b.parentNode===top?b:null)};
  place();
  const q=$('#q');
  const setQ=on=>{document.body.classList.toggle('q-open',on);qb.setAttribute('aria-expanded',on);if(on&&q)setTimeout(()=>q.focus(),30)};
  qb.addEventListener('click',()=>setQ(!document.body.classList.contains('q-open')));
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&document.body.classList.contains('q-open')){setQ(false);qb.focus()}});
  document.addEventListener('pointerdown',e=>{if(document.body.classList.contains('q-open')&&!top.contains(e.target))setQ(false)});
  addEventListener('hashchange',()=>setQ(false));
  phone.addEventListener('change',()=>{if(!phone.matches)setQ(false)});

  // Saved spots + day/night inside the phone menu
  const MOON='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>';
  const SUN='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.2" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 2.5v2.5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3l1.8 1.8M16.9 16.9l1.8 1.8M5.3 18.7l1.8-1.8M16.9 7.1l1.8-1.8" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
  function quick(mega){
    if(!phone.matches)return;
    let row=mega.querySelector('.sm-quick');
    if(!row){
      row=document.createElement('div');row.className='sm-quick';
      row.innerHTML='<button type="button" data-q="saved"></button><button type="button" data-q="theme"></button>';
      row.addEventListener('click',e=>{
        const b=e.target.closest('button[data-q]');if(!b)return;
        const real=b.dataset.q==='saved'?$('#lineup-btn'):$('#th-btn');
        $('#sm-burger')?.click();
        real?.click();
      });
      mega.prepend(row);
    }
    const n=($('#lineup-cnt')?.textContent||'0').trim();
    const dark=document.documentElement.dataset.theme!=='light';
    row.querySelector('[data-q=saved]').innerHTML='<span class="shaka" aria-hidden="true">🤙</span>Saved spots <em>'+n+'</em>';
    row.querySelector('[data-q=theme]').innerHTML=(dark?SUN+'Day mode':MOON+'Night mode');
  }
  function watch(){
    const mega=$('#smega');if(!mega)return false;
    new MutationObserver(()=>{if(!mega.hidden)quick(mega)}).observe(mega,{attributes:true,attributeFilter:['hidden']});
    place();return true;
  }
  if(!watch())addEventListener('DOMContentLoaded',watch);
})();
/* #104: wave-style card photos load when the section is near */
(function(){const s=document.getElementById('styles');if(!s)return;
  if(!('IntersectionObserver' in window)){s.classList.add('bg-on');return}
  const o=new IntersectionObserver(es=>{if(es.some(e=>e.isIntersecting)){s.classList.add('bg-on');o.disconnect()}},{rootMargin:'900px 0px'});o.observe(s)})();
