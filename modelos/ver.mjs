// node ver.mjs <carpeta/modelo.glb> [lee ficha.json de la misma carpeta] → <carpeta>/vistas.jpg y detalle.jpg, y comprueba las reglas del encargo.
import { createServer } from "node:http"; import { readFileSync, writeFileSync, existsSync, mkdtempSync, rmSync, statSync } from "node:fs";
import { spawn } from "node:child_process"; import { dirname, join, resolve, normalize } from "node:path"; import { tmpdir } from "node:os"; import { fileURLToPath } from "node:url";
const root = dirname(fileURLToPath(import.meta.url)), glb = resolve(process.argv[2] ?? ""), out = dirname(glb);
if (!existsSync(glb)) { console.error("No existe " + glb); process.exit(1); }
const need = ["estructura", "cama", "boquilla", "barra"], card = existsSync(join(out, "ficha.json")) ? JSON.parse(readFileSync(join(out, "ficha.json"), "utf8")) : null;
if (!card || need.some((k) => card[k] === undefined) || !["i3", "corexy"].includes(card.estructura)) { console.error("Falta ficha.json con " + need.join(", ") + " (estructura: i3 o corexy)"); process.exit(1); }
const chrome = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const page = `<!doctype html><script type="importmap">{"imports":{"three":"/node_modules/three/build/three.module.js","three/addons/":"/node_modules/three/examples/jsm/"}}</script><script type="module">
const C=${JSON.stringify(card)},[BW,BD,BH]=C.cama,hx=BW/2,hy=BD/2,fall=C.estructura==="corexy";const send=(p,b)=>fetch(p,{method:"POST",body:b});
try{
const T=await import("three");const {GLTFLoader}=await import("three/addons/loaders/GLTFLoader.js");const {RoomEnvironment}=await import("three/addons/environments/RoomEnvironment.js");
T.Object3D.DEFAULT_UP.set(0,0,1);
const W=900,H=760,r=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});r.setSize(W,H);r.toneMapping=T.ACESFilmicToneMapping;r.shadowMap.enabled=true;r.shadowMap.type=T.PCFSoftShadowMap;
const g=(await new GLTFLoader().loadAsync("/m.glb")).scene, n=k=>g.getObjectByName(k), bad=[], info={};
const parts=["base","plate","beam","head"];for(const k of parts)if(!n(k))bad.push("Falta el nodo "+k);
let tri=0,meshes=0;const mats=new Set();g.traverse(o=>{if(o.isMesh){meshes++;mats.add(o.material.uuid);tri+=(o.geometry.index?o.geometry.index.count:o.geometry.attributes.position.count)/3;o.castShadow=o.receiveShadow=true;}});
Object.assign(info,{triangulos:tri,mallas:meshes,materiales:mats.size});if(tri>150000)bad.push("Más de 150000 triángulos");if(meshes>60)bad.push("Más de 60 mallas: une las del mismo material dentro de cada nodo");
const s=new T.Scene();s.add(g);const pm=new T.PMREMGenerator(r);s.environment=pm.fromScene(new RoomEnvironment(),0.04).texture;s.environmentIntensity=.55;
const sun=new T.DirectionalLight(0xffffff,2.2);sun.position.set(-350,-600,900);sun.castShadow=true;sun.shadow.mapSize.set(4096,4096);Object.assign(sun.shadow.camera,{left:-500,right:500,top:600,bottom:-500,near:10,far:2500});sun.shadow.bias=-.0004;s.add(sun);
const floor=new T.Mesh(new T.PlaneGeometry(4000,4000),new T.MeshStandardMaterial({roughness:1}));floor.receiveShadow=true;s.add(floor);
g.updateMatrixWorld(true);
if(!bad.length){const F=n("plate").position.z;info.altura_cama=F;
 const local=k=>{const o=n(k),inv=o.matrixWorld.clone().invert(),b=new T.Box3(),v=new T.Vector3(),ps=[];o.traverse(m=>{if(m.isMesh){const p=m.geometry.attributes.position,M=inv.clone().multiply(m.matrixWorld);for(let i=0;i<p.count;i++){v.fromBufferAttribute(p,i).applyMatrix4(M);b.expandByPoint(v);ps.push(v.clone());}}});return[b,ps]};
 const L=Object.fromEntries(parts.map(k=>[k,local(k)]));for(const k of parts)info[k]=[L[k][0].min.toArray().map(x=>+x.toFixed(1)),L[k][0].max.toArray().map(x=>+x.toFixed(1))];
 for(const k of ["head","beam"])if(Math.abs(n(k).position.z-F)>.01||n(k).position.x||n(k).position.y)bad.push(k+" debe estar en (0,0,altura de la cama)");
 const P=L.plate[0];if(Math.abs(P.max.z)>.05&&L.plate[1].some(v=>v.z>.05&&Math.abs(v.x)<hx&&Math.abs(v.y)<hy))bad.push("Algo de plate sobresale por encima de z=0 dentro de la zona de impresión");
 if(P.min.x>-hx||P.max.x<hx||P.min.y>-hy||P.max.y<hy)bad.push("La cama no cubre "+BW+" x "+BD);
 if(Math.abs(L.head[0].min.z)>.05)bad.push("El punto más bajo de head debe ser la punta de la boquilla en z=0");
 if(L.head[1].some(v=>v.z<C.boquilla-.06&&Math.hypot(v.x,v.y)>6))bad.push("Hay algo del cabezal por debajo de z="+C.boquilla+" aparte de la boquilla");
 if(L.beam[0].min.z<C.barra)bad.push("La barra baja de z="+C.barra);
 if(L.base[0].min.z<-.05)bad.push("base se hunde en el suelo");
 if(L.base[1].some(v=>v.z>F+P.min.z+.5-(fall?BH:0)&&v.z<F+(fall?0:30)&&v.x>P.min.x&&v.x<P.max.x&&v.y>P.min.y-(fall?0:hy)&&v.y<P.max.y+(fall?0:hy)))bad.push("La cama choca con base en su recorrido");
 const h=L.head[0];if(L.base[1].some(v=>v.z>F+5&&v.x>h.min.x-hx&&v.x<h.max.x+hx&&v.y>h.min.y-(fall?hy:0)&&v.y<h.max.y+(fall?hy:0)&&v.z<F+(fall?0:BH)+h.max.z))bad.push("El cabezal choca con base en su recorrido");
}
const F0=n("plate")?.position.z,big=new T.Box3().setFromObject(g).getSize(new T.Vector3()).length()/720;
const pose=(x,y,z)=>{x*=BW/256;y*=BD/256;z*=BH/256;if(fall){n("plate").position.z=F0-z;n("head").position.set(x,y,F0);n("beam").position.y=y;return}const F=F0;n("plate").position.y=-y;n("head").position.set(x,0,F+z);n("beam").position.z=F+z;};
const shot=(p,t,f,dark)=>{const c=new T.PerspectiveCamera(f,W/H,1,6000);c.position.set(...p);c.lookAt(...t);if(!t.near){c.position.multiplyScalar(big);c.lookAt(t[0]*big,t[1]*big,t[2]*big)};s.background=new T.Color(dark?0x171a1d:0xe9ecef);floor.material.color.set(dark?0x1d2124:0xdfe3e6);r.toneMappingExposure=1;r.render(s,c);return r.domElement};
const sheet=(cols,rows,list)=>{const c=document.createElement("canvas");c.width=W*cols;c.height=H*rows;const x=c.getContext("2d");list.forEach((f,i)=>x.drawImage(f(),(i%cols)*W,Math.floor(i/cols)*H));return c.toDataURL("image/jpeg",.9)};
if(parts.every(n)){const F=n("plate").position.z;
await send("/vistas",sheet(3,2,[()=>{pose(20,10,60);return shot([620,-900,620],[0,0,190],32)},()=>{pose(-128,-128,0);return shot([0,-1250,330],[0,0,200],28)},()=>{pose(128,128,256);return shot([1200,-120,330],[0,0,210],30)},()=>{pose(20,10,60);return shot([-620,-900,520],[0,0,190],32,1)},()=>{pose(0,0,120);return shot([-650,850,560],[0,0,190],32)},()=>{pose(0,0,120);return shot([0,-60,1400],[0,0,0],26)}]));
await send("/detalle",sheet(2,1,[()=>{pose(20,10,40);const o=n("head").position,t=[o.x,o.y,o.z+35];t.near=1;return shot([o.x+170,o.y-300,o.z+90],t,30)},()=>{pose(20,10,40);return shot([-420,-560,260],[0,-90,60],26,1)}]));}
await send("/fin",JSON.stringify({fallos:bad,info}));
}catch(e){await send("/fin",JSON.stringify({fallos:["Error: "+(e.stack||e)],info:{}}))}
</script>`;
const user = mkdtempSync(join(tmpdir(), "ver-")); let proc;
const end = (code) => { proc?.kill(); server.close(); setTimeout(() => { try { rmSync(user, { recursive: true, force: true, maxRetries: 5 }); } catch {} process.exit(code); }, 600); };
const server = createServer((q, a) => {
  if (q.method === "POST") { let b = ""; q.on("data", (d) => (b += d)); q.on("end", () => { a.end();
    if (q.url === "/fin") { const r = JSON.parse(b); r.info.kB = Math.round(statSync(glb).size / 1024); if (r.info.kB > 6000) r.fallos.push("Pesa más de 6 MB"); console.log(JSON.stringify(r, null, 1)); console.log(r.fallos.length ? "NO CUMPLE" : "CUMPLE"); end(r.fallos.length ? 1 : 0); }
    else writeFileSync(join(out, q.url.slice(1) + ".jpg"), Buffer.from(b.split(",")[1], "base64")); }); return; }
  if (q.url === "/") { a.setHeader("content-type", "text/html; charset=utf-8"); return a.end(page); }
  if (q.url === "/m.glb") return a.end(readFileSync(glb));
  const f = normalize(join(root, decodeURIComponent(q.url.split("?")[0])));
  if (!f.startsWith(join(root, "node_modules")) || !existsSync(f)) { a.statusCode = 404; return a.end(); }
  a.setHeader("content-type", "text/javascript"); a.end(readFileSync(f));
}).listen(0, "127.0.0.1", () => { proc = spawn(chrome, ["--headless=new", "--user-data-dir=" + user, "--no-first-run", "http://127.0.0.1:" + server.address().port + "/"], { stdio: "ignore" }); });
setTimeout(() => { console.error("Tardó más de 60 s"); end(2); }, 60000);
