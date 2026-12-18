/* Hero ocean: layered Gerstner (trochoidal) swells rolling in to a beach, with a breaking bore,
   asymmetric swash run-up, lacy foam, wet sand that dries, and sun glints. Canvas 2D, ~0 deps. */
(function(){
  const cv=document.getElementById('ocean');if(!cv)return;
  const ctx=cv.getContext('2d');
  const reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
  const TAU=Math.PI*2,G=16,STEP=5;
  let W=0,H=0,dpr=1,vis=true,raf=0,last=0,t=0;

  // [wavelength px, amplitude px, steepness 0..1, phase]
  const LAYERS=[
    {y:.24,comps:[[560,5,.45,0],[230,2.2,.5,1.7],[120,1,.4,3.1]],top:'rgba(143,198,196,.22)',bot:'rgba(31,122,140,.16)',speed:.55,line:.10,foam:0},
    {y:.40,comps:[[700,8,.6,2.2],[310,3.5,.6,.5],[150,1.5,.5,4.2]],top:'rgba(38,128,145,.70)',bot:'rgba(15,76,92,.70)',speed:.75,line:.14,foam:.15},
    {y:.56,comps:[[900,12,.8,1.1],[400,5.5,.7,3.3],[190,2.2,.55,5.4],[95,.8,.4,.9]],top:'#2A8A9B',bot:'#0F4C5C',speed:1,line:.22,foam:.55}
  ];
  const PERIOD=7.5;                 // seconds per set wave reaching the shore
  let wet=null,bubbles=[],glints=[];

  function size(){
    dpr=Math.min(2,devicePixelRatio||1);W=cv.clientWidth;H=cv.clientHeight;
    cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr);ctx.setTransform(dpr,0,0,dpr,0,0);
    wet=new Float32Array(Math.ceil(W/STEP)+3).fill(0);
    let s=7;const rnd=()=>(s=(s*16807)%2147483647)/2147483647;
    bubbles=Array.from({length:Math.round(W/3)},()=>({x:rnd()*W,o:rnd(),r:.5+rnd()*rnd()*2.6,a:.35+rnd()*.6,j:rnd()*TAU}));
    glints=Array.from({length:Math.round(W/22)},()=>({x:rnd()*W,ph:rnd()*TAU,sp:.6+rnd()*1.8,l:rnd()}));
  }

  // trochoid surface for one layer -> arrays of x,y and "crestness"
  function surface(L){
    const base=H*L.y,xs=[],ys=[],cr=[],n=L.comps.length;
    let ampSum=0;for(const c of L.comps)ampSum+=c[1];
    for(let x0=-60;x0<=W+60;x0+=STEP){
      let dx=0,dy=0;
      for(const [lam,A,Q,ph] of L.comps){
        const k=TAU/lam,w=Math.sqrt(G*k)*L.speed,th=k*x0-w*t+ph;
        dx-=(Q/(k*n))*Math.sin(th)*.9;dy+=A*Math.cos(th);
      }
      xs.push(x0+dx);ys.push(base-dy);cr.push(dy/ampSum);
    }
    return{xs,ys,cr};
  }
  function fillLayer(L,S){
    const g=ctx.createLinearGradient(0,H*L.y-20,0,H);g.addColorStop(0,L.top);g.addColorStop(1,L.bot);
    ctx.beginPath();ctx.moveTo(S.xs[0],H);for(let i=0;i<S.xs.length;i++)ctx.lineTo(S.xs[i],S.ys[i]);ctx.lineTo(S.xs.at(-1),H);ctx.closePath();
    ctx.fillStyle=g;ctx.fill();
    // sky reflection along the surface
    ctx.beginPath();for(let i=0;i<S.xs.length;i++)i?ctx.lineTo(S.xs[i],S.ys[i]):ctx.moveTo(S.xs[i],S.ys[i]);
    ctx.strokeStyle=`rgba(225,245,240,${L.line})`;ctx.lineWidth=1.2;ctx.stroke();
    // whitecaps where crests sharpen
    if(L.foam){
      ctx.lineCap='round';
      for(let i=1;i<S.xs.length;i++){const c=S.cr[i];if(c<.5)continue;
        const a=Math.min(1,(c-.5)/.3)*L.foam;
        ctx.strokeStyle=`rgba(245,250,245,${a})`;ctx.lineWidth=1+2.2*a;
        ctx.beginPath();ctx.moveTo(S.xs[i-1],S.ys[i-1]+.5);ctx.lineTo(S.xs[i],S.ys[i]+.5);ctx.stroke();
      }
    }
  }
  const easeOut=x=>1-Math.pow(1-x,3),easeInOut=x=>x<.5?2*x*x:1-Math.pow(-2*x+2,2)/2;

  function frame(now){
    const dt=last?Math.min(.05,(now-last)/1000):0;last=now;t+=dt;
    ctx.clearRect(0,0,W,H);
    let near;
    for(const L of LAYERS){const S=surface(L);fillLayer(L,S);near=S}

    // sun glints on the near swell
    for(const g of glints){
      const i=Math.max(0,Math.min(near.xs.length-1,Math.round((g.x+60)/STEP)));
      const a=Math.max(0,Math.sin(t*g.sp+g.ph))**8*(near.cr[i]>.2?1:.3);
      if(a<.05)continue;const y=near.ys[i]+5+g.l*H*.1,w=3+6*a;
      ctx.fillStyle=`rgba(255,250,235,${a*.18})`;ctx.beginPath();ctx.ellipse(g.x,y,w*1.6,1.6,0,0,TAU);ctx.fill();
      ctx.fillStyle=`rgba(255,252,240,${a*.7})`;ctx.beginPath();ctx.ellipse(g.x,y,w*.6,.7,0,0,TAU);ctx.fill();
    }

    // shore: swash cycle (fast run-up, slow backwash)
    const p=(t/PERIOD)%1,shoreTop=H*.70,run=H*.13;
    const r=p<.32?easeOut(p/.32):1-easeInOut((p-.32)/.68);
    const edge=x=>shoreTop+r*run+3.5*Math.sin(x*.011+t*.35)+2.2*Math.sin(x*.029-t*.6)+1.2*Math.sin(x*.07+t*.9);
    const n=Math.ceil(W/STEP)+2,ex=new Float32Array(n);
    for(let i=0;i<n;i++){const y=edge(i*STEP);ex[i]=y;wet[i]=Math.max(y,(wet[i]||y)-dt*H*.012)}

    // shallow-water tint over sand near the edge
    const sg=ctx.createLinearGradient(0,shoreTop-H*.12,0,shoreTop+run);
    sg.addColorStop(0,'rgba(120,200,190,0)');sg.addColorStop(1,'rgba(150,215,200,.45)');
    ctx.fillStyle=sg;ctx.fillRect(0,shoreTop-H*.12,W,run+H*.12);

    // dry sand
    ctx.beginPath();ctx.moveTo(0,H);for(let i=0;i<n;i++)ctx.lineTo(i*STEP,wet[i]);ctx.lineTo(W,H);ctx.closePath();ctx.fillStyle='#F2E9CE';ctx.fill();
    // wet sand: between the water's edge and the furthest recent reach, glossy and darker
    ctx.beginPath();for(let i=0;i<n;i++)i?ctx.lineTo(i*STEP,ex[i]):ctx.moveTo(0,ex[i]);for(let i=n-1;i>=0;i--)ctx.lineTo(i*STEP,wet[i]+1);ctx.closePath();
    const wg=ctx.createLinearGradient(0,shoreTop,0,shoreTop+run+10);wg.addColorStop(0,'#D8C493');wg.addColorStop(1,'#E4D5AC');ctx.fillStyle=wg;ctx.fill();
    ctx.strokeStyle='rgba(255,250,230,.35)';ctx.lineWidth=1;ctx.beginPath();for(let i=0;i<n;i++)i?ctx.lineTo(i*STEP,wet[i]):ctx.moveTo(0,wet[i]);ctx.stroke();

    // thin sheet of water riding up the sand
    ctx.beginPath();ctx.moveTo(0,shoreTop-40);for(let i=0;i<n;i++)ctx.lineTo(i*STEP,ex[i]);ctx.lineTo(W,shoreTop-40);ctx.closePath();
    const sh=ctx.createLinearGradient(0,shoreTop-40,0,shoreTop+run);const sa=.3+.25*(p<.32?1:1-r);
    sh.addColorStop(0,'rgba(170,225,215,0)');sh.addColorStop(.45,`rgba(170,225,215,${sa*.6})`);sh.addColorStop(1,`rgba(190,235,222,${sa})`);
    ctx.fillStyle=sh;ctx.fill();

    // foam at the swash edge: bright lip + lacy bubbles that linger on the backwash
    const lip=p<.32?1:.35+.65*r;
    ctx.beginPath();for(let i=0;i<n;i++)i?ctx.lineTo(i*STEP,ex[i]):ctx.moveTo(0,ex[i]);
    ctx.strokeStyle=`rgba(255,255,250,${.85*lip})`;ctx.lineWidth=2.4;ctx.stroke();
    ctx.strokeStyle=`rgba(255,255,250,${.35*lip})`;ctx.lineWidth=6;ctx.stroke();
    for(const b of bubbles){
      const i=Math.round(b.x/STEP),spread=(p<.32?6:6+22*(1-r));
      const y=ex[i]-b.o*spread+Math.sin(t*1.7+b.j)*.8;const a=b.a*(lip*.9+.1)*(1-b.o*.6);
      if(a<.05)continue;ctx.beginPath();ctx.arc(b.x+Math.sin(t+b.j)*1.5,y,b.r,0,TAU);
      ctx.strokeStyle=`rgba(255,255,250,${a})`;ctx.lineWidth=.8;ctx.stroke();
    }

    // the breaking bore: a white line of broken water rolling in to become the next run-up
    const bp=(p+.78)%1;
    if(bp<.54){
      const k=bp/.54,yb=H*.58+(shoreTop+run*.15-H*.58)*easeInOut(k),a=Math.sin(k*Math.PI)*.9;
      // the wave peels: break intensity varies along the line instead of one uniform stripe
      ctx.lineCap='butt';let px=-10,py=0;
      for(let x=-10;x<=W+10;x+=STEP){
        const y=yb+3*Math.sin(x*.014-t*.8)+1.6*Math.sin(x*.043+t*1.3);
        const m=Math.max(0,.35+.65*Math.sin(x*.0042-t*.25+k*2.2))*(.75+.25*Math.sin(x*.021+t));
        if(x>-10){
          ctx.strokeStyle=`rgba(255,255,250,${a*m*.22})`;ctx.lineWidth=8+10*m;ctx.beginPath();ctx.moveTo(px,py);ctx.lineTo(x,y);ctx.stroke();
          ctx.strokeStyle=`rgba(255,255,250,${a*m})`;ctx.lineWidth=1.2+3.5*m;ctx.beginPath();ctx.moveTo(px,py);ctx.lineTo(x,y);ctx.stroke();
        }
        px=x;py=y;
      }
    }
    if(!reduce&&vis)raf=requestAnimationFrame(frame);
  }
  function start(){if(raf||reduce)return;last=0;raf=requestAnimationFrame(frame)}
  function stop(){cancelAnimationFrame(raf);raf=0}
  size();
  if(reduce){t=3.2;frame(0);}else start();
  addEventListener('resize',()=>{size();if(reduce)frame(0)});
  new IntersectionObserver(([e])=>{vis=e.isIntersecting;vis&&!document.hidden?start():stop()}).observe(cv);
  document.addEventListener('visibilitychange',()=>{document.hidden?stop():vis&&start()});
})();
