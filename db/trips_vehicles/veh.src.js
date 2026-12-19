/* 3D vehicles for the trips map: one small three.js canvas inside a MapLibre marker.
   The model keeps a fixed size on screen and turns with the route and the map camera.
   Build: npx esbuild veh.src.js --bundle --minify --format=esm --outfile=../web/trips/veh.js */
import {WebGLRenderer,Scene,PerspectiveCamera,HemisphereLight,DirectionalLight,Group,Box3,Vector3,Mesh,CircleGeometry,MeshBasicMaterial,CanvasTexture} from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
const R=Math.PI/180,SZ=260;
/* yaw turns the file's nose to north; px is the model's length on screen */
const KIND={plane:{yaw:180,px:150,air:1},bus:{yaw:180,px:96},scooter:{yaw:180,px:80,lean:1},tuk:{yaw:0,px:84}};
export function vehicles(map,maplibregl,base,calm){
  const el=document.createElement('div');el.className='veh';const cv=document.createElement('canvas');el.append(cv);
  const rn=new WebGLRenderer({canvas:cv,alpha:true,antialias:true,powerPreference:'low-power'});
  rn.setPixelRatio(Math.min(devicePixelRatio||1,2));rn.setSize(SZ,SZ,false);
  const sc=new Scene(),cam=new PerspectiveCamera(18,1,.1,60);
  sc.add(new HemisphereLight(0xffffff,0x3a4a40,1.5));const sun=new DirectionalLight(0xfff4de,2.4);sc.add(sun);
  const rig=new Group(),tilt=new Group();rig.add(tilt);sc.add(rig);
  /* soft ground shadow */
  const sh=(()=>{const c=document.createElement('canvas');c.width=c.height=64;const g=c.getContext('2d'),gr=g.createRadialGradient(32,32,2,32,32,32);gr.addColorStop(0,'rgba(0,0,0,.55)');gr.addColorStop(1,'rgba(0,0,0,0)');g.fillStyle=gr;g.fillRect(0,0,64,64);
    const m=new Mesh(new CircleGeometry(.5,24),new MeshBasicMaterial({map:new CanvasTexture(c),transparent:true,depthWrite:false}));m.rotation.x=-Math.PI/2;m.position.y=.004;return m})();
  rig.add(sh);
  const mk=new maplibregl.Marker({element:el,anchor:'center',opacityWhenCovered:'1'}).setLngLat([0,0]);let added=false;
  const models={},loader=new GLTFLoader();
  const load=k=>models[k]||(models[k]=new Promise((ok,no)=>loader.load(base+k+'.glb',g=>{const o=g.scene,K=KIND[k];o.rotation.y=K.yaw*R;o.updateMatrixWorld(true);
    const b=new Box3().setFromObject(o),s=new Vector3(),c=new Vector3();b.getSize(s);b.getCenter(c);const f=1/Math.max(s.x,s.y,s.z),w=new Group();
    o.position.set(-c.x,-b.min.y,-c.z);w.add(o);w.scale.setScalar(f);w.userData={w:s.x*f,l:s.z*f};ok(w)},undefined,no)));
  let kind=null,cur=null,head=0,id=0,alt=0;
  const draw=()=>{if(!cur)return;const K=KIND[kind],p=map.getPitch(),b=map.getBearing()*R,e=Math.max(24,90-p)*R,d=(SZ/(K.px*(innerWidth<700?.72:1)))/(2*Math.tan(9*R)),vx=Math.sin(b),vz=-Math.cos(b),ty=.22+alt*.5;
    cam.position.set(-vx*Math.cos(e)*d,ty+Math.sin(e)*d,-vz*Math.cos(e)*d);cam.up.set(vx,1,vz);cam.lookAt(0,ty,0);
    sun.position.set(-vx*2-vz*1.5,4,-vz*2+vx*1.5);rig.rotation.y=-head*R;rn.render(sc,cam)};
  const use=async k=>{const m=await load(k);if(cur)tilt.remove(cur);cur=m;kind=k;tilt.add(m);tilt.rotation.set(0,0,0);tilt.position.y=0;alt=0;
    sh.scale.set(Math.max(.34,m.userData.w*1.25),m.userData.l*1.1,1);sh.material.opacity=1;sh.position.set(0,.004,0)};
  const at=p=>{mk.setLngLat(p);if(!added){mk.addTo(map);added=true}};
  const bearing=(a,b)=>Math.atan2((b[0]-a[0])*Math.cos(a[1]*R),b[1]-a[1])/R;
  map.on('move',()=>{if(cur&&!cv.classList.contains('off'))draw()});
  return {
    preload(){Object.keys(KIND).forEach(load)},
    hide(){id++;cv.classList.add('off')},
    /* run one vehicle along a line, once. tick(t) is called with progress 0..1 */
    async run(k,cs,dur,wait,tick){const me=++id;if(!cs||cs.length<2)return;try{await use(k)}catch(e){return}if(me!==id)return;
      const K=KIND[k],L=[0];for(let i=1;i<cs.length;i++)L.push(L[i-1]+Math.hypot((cs[i][0]-cs[i-1][0])*Math.cos(cs[i][1]*R),cs[i][1]-cs[i-1][1]));
      const T=L[L.length-1],pos=d=>{let lo=1,hi=cs.length-1;while(lo<hi){const m=(lo+hi)>>1;L[m]<d?lo=m+1:hi=m}const a=cs[lo-1],b=cs[lo],f=L[lo]>L[lo-1]?(d-L[lo-1])/(L[lo]-L[lo-1]):0;return [a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f]};
      const look=T*.02,set=t=>{const e=t<.5?2*t*t:1-Math.pow(-2*t+2,2)/2,d=e*T,p=pos(d),h=bearing(pos(Math.max(0,d-look)),pos(Math.min(T,d+look)));
        let dh=((h-head+540)%360)-180;head+=t===0||t===1?dh:dh*.25;at(p);
        if(K.air){alt=Math.sin(Math.PI*e);tilt.position.y=alt*.5;tilt.rotation.x=(e<.18?(1-e/.18)*10:e>.82?-(e-.82)/.18*5:0)*R*(e<.02?e/.02:1);const s=.72+.28*alt;tilt.scale.setScalar(s);
          sh.position.set(.16*alt,.004,.3*alt);sh.material.opacity=1-.55*alt}
        if(K.lean)tilt.rotation.z=Math.max(-.32,Math.min(.32,-dh*.05));
        if(tick)tick(e);draw()};
      head=bearing(cs[0],pos(look));set(0);cv.classList.remove('off');
      if(calm){set(1);return}
      let t0=null;const st=now=>{if(me!==id)return;if(t0==null)t0=now;const t=Math.min(1,(now-t0)/dur);set(t);if(t<1)requestAnimationFrame(st)};
      setTimeout(()=>{if(me===id)requestAnimationFrame(st)},wait||0)}
  };
}
