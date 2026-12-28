// node ver-maquina.mjs <carpeta/modelo.glb>: lee ficha.json de la carpeta, comprueba nodos, medidas y choques entre partes, y escribe vistas.jpg y detalle.jpg.
import { createServer } from "node:http"; import { readFileSync, writeFileSync, existsSync, mkdtempSync, rmSync, statSync } from "node:fs";
import { spawn } from "node:child_process"; import { dirname, join, resolve, normalize } from "node:path"; import { tmpdir } from "node:os"; import { fileURLToPath } from "node:url";
const root = dirname(fileURLToPath(import.meta.url)), glb = resolve(process.argv[2] ?? ""), out = dirname(glb);
for (const f of [glb, join(out, "ficha.json")]) if (!existsSync(f)) { console.error("No existe " + f); process.exit(1); }
const card = JSON.parse(readFileSync(join(out, "ficha.json"), "utf8")), chrome = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const page = `<!doctype html><script type="importmap">{"imports":{"three":"/node_modules/three/build/three.module.js","three/addons/":"/node_modules/three/examples/jsm/","three/examples/jsm/":"/node_modules/three/examples/jsm/","three-mesh-bvh":"/node_modules/three-mesh-bvh/src/index.js","bvh":"/node_modules/three-mesh-bvh/src/index.js"}}</script><script type="module">
const send=(p,b)=>fetch(p,{method:"POST",body:b}),C=${JSON.stringify(card)};
try{
const T=await import("three");const {GLTFLoader}=await import("three/addons/loaders/GLTFLoader.js");const {RoomEnvironment}=await import("three/addons/environments/RoomEnvironment.js");const {MeshBVH}=await import("bvh");
T.Object3D.DEFAULT_UP.set(0,0,1);const W=900,H=760,r=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});r.setSize(W,H);r.toneMapping=T.ACESFilmicToneMapping;r.shadowMap.enabled=true;r.shadowMap.type=T.PCFSoftShadowMap;
const g=(await new GLTFLoader().loadAsync("/m.glb")).scene,bad=[],info={},N=Object.keys(C.nodos),node=Object.fromEntries(N.map(k=>[k,g.getObjectByName(k)]));
for(const k of N){if(!node[k])bad.push("Falta el nodo "+k);else if(node[k].position.distanceTo(new T.Vector3(...C.nodos[k].en))>.02)bad.push(k+" debe estar en "+C.nodos[k].en)}
let tri=0,meshes=0;const mats=new Set();g.traverse(o=>{if(o.isMesh){meshes++;mats.add(o.material.uuid);tri+=(o.geometry.index?o.geometry.index.count:o.geometry.attributes.position.count)/3;o.castShadow=!o.material.transparent;o.receiveShadow=true}});
Object.assign(info,{triangulos:tri,mallas:meshes,materiales:mats.size});if(tri>150000)bad.push("Más de 150000 triángulos");if(meshes>60)bad.push("Más de 60 mallas");
const s=new T.Scene();s.add(g);const pm=new T.PMREMGenerator(r);s.environment=pm.fromScene(new RoomEnvironment(),.04).texture;s.environmentIntensity=.55;
const sun=new T.DirectionalLight(0xffffff,2.2);sun.position.set(-700,-1200,1800);sun.castShadow=true;sun.shadow.mapSize.set(4096,4096);Object.assign(sun.shadow.camera,{left:-1100,right:1100,top:1100,bottom:-1100,near:10,far:5000});sun.shadow.bias=-.0004;s.add(sun);
const floor=new T.Mesh(new T.PlaneGeometry(8000,8000),new T.MeshStandardMaterial({roughness:1}));floor.receiveShadow=true;s.add(floor);
if(!bad.length){
 // Copias: una garra se repite alrededor de un eje o en espejo, colgada de su dueño.
 const all={};for(const k of N){const d=C.nodos[k],list=[node[k]];if(d.copias)for(let i=1;i<d.copias.n;i++){const c=node[k].clone();node[k].parent.add(c);list.push(c)}all[k]=list}
 const goes=[],place=p=>{for(const k of N){const d=C.nodos[k],m=p[k]??[0,0,0];all[k].forEach((o,i)=>{const v=new T.Vector3(...m);o.rotation.set(0,0,0);let ax=null,a=0;if(d.copias){ax=new T.Vector3(...d.copias.eje);a=i*2*Math.PI/d.copias.n}if(d.gira&&p.giro){ax=new T.Vector3(...d.gira);a+=p.giro}if(ax){v.applyAxisAngle(ax,a);o.quaternion.setFromAxisAngle(ax,a)}if(p.giros?.[k]!==undefined)o.quaternion.premultiply(new T.Quaternion().setFromAxisAngle(new T.Vector3(...d.eje),p.giros[k]));o.position.set(...d.en).add(v)})}g.updateMatrixWorld(true);for(const [o,on,m] of goes)m.clone().premultiply(node[on].matrixWorld).decompose(o.position,o.quaternion,o.scale)};
 // Adornos: copias quietas de un nodo, solo para las vistas. {nodo, en, q}; con va_con siguen a ese nodo y su sitio se cuenta desde él.
 for(const a of C.adornos??[]){const o=node[a.nodo].clone();o.position.set(...a.en);o.quaternion.set(...a.q);s.add(o);if(a.va_con)goes.push([o,a.va_con,o.matrix.clone().compose(o.position,o.quaternion,o.scale)])}
 place({});const box={};for(const k of N){const b=new T.Box3();node[k].traverse(o=>{if(o.isMesh)b.expandByObject(o,true)});const q=node[k].position;box[k]=[b.min.clone().sub(q),b.max.clone().sub(q)];info[k]=box[k].map(v=>v.toArray().map(x=>+x.toFixed(1)))}
 for(const k of N)for(const [e,lo,hi] of C.nodos[k].limites??[]){const i="xyz".indexOf(e);if(lo!==null&&box[k][0].getComponent(i)<lo-.05)bad.push(k+": baja de "+e+"="+lo+" (llega a "+box[k][0].getComponent(i).toFixed(2)+")");if(hi!==null&&box[k][1].getComponent(i)>hi+.05)bad.push(k+": pasa de "+e+"="+hi+" (llega a "+box[k][1].getComponent(i).toFixed(2)+")")}
 const tree=o=>o.geometry.boundsTree??=new MeshBVH(o.geometry),ms=k=>all[k].flatMap(o=>{const l=[];o.traverse(m=>m.isMesh&&l.push(m));return l});
 const seen=new Set();for(const [i,p] of C.poses.entries()){place(p);for(const [a,b] of [...C.no_chocan,...(p.no_chocan??[])]){const key=a+"/"+b;if(seen.has(key))continue;for(const A of ms(a)){for(const B of ms(b)){tree(B);const M=A.matrixWorld.clone().invert().multiply(B.matrixWorld);if(tree(A).intersectsGeometry(B.geometry,M)){const c=new T.Box3().setFromObject(B).intersect(new T.Box3().setFromObject(A));seen.add(key);bad.push(a+" choca con "+b+" en la pose "+i+" ("+(p.nombre??"")+"), cerca de "+c.getCenter(new T.Vector3()).toArray().map(x=>x.toFixed(0)));break}}if(seen.has(key))break}}}
 const metal=new T.MeshStandardMaterial({color:0xb9bdc1,roughness:.28,metalness:.9,side:T.DoubleSide});let work=null;
 const piece=p=>{if(work)s.remove(work);work=new T.Group();const d=p.pieza;if(d?.torneada){const m=new T.Mesh(new T.LatheGeometry(d.torneada.map(q=>new T.Vector2(q[1],q[0])),96).rotateZ(-Math.PI/2),metal);m.position.set(...d.en);work.add(m)}if(d?.bloque){const m=new T.Mesh(new T.BoxGeometry(...d.bloque),metal);m.position.set(...d.en);work.add(m)}for(const c of p.cilindros??[]){const m=new T.Mesh(new T.CylinderGeometry(c.r,c.r,c.alto,32).rotateX(Math.PI/2),metal);m.position.set(...c.en);work.add(m)}work.traverse(m=>{m.castShadow=m.receiveShadow=true});s.add(work)};
 const shot=v=>{const p=C.poses[v.pose];place(p);for(const k of N)for(const o of all[k])o.visible=!(v.oculta??[]).includes(k);piece(p);const c=new T.PerspectiveCamera(v.angulo??30,W/H,1,12000);c.position.set(...v.desde);c.lookAt(...v.hacia);s.background=new T.Color(v.oscuro?0x171a1d:0xe9ecef);floor.material.color.set(v.oscuro?0x1d2124:0xdfe3e6);r.render(s,c);return r.domElement};
 const sheet=(cols,list)=>{const c=document.createElement("canvas");c.width=W*cols;c.height=H*Math.ceil(list.length/cols);const x=c.getContext("2d");list.forEach((v,i)=>x.drawImage(shot(v),(i%cols)*W,Math.floor(i/cols)*H));return c.toDataURL("image/jpeg",.9)};
 await send("/vistas",sheet(3,C.vistas));await send("/detalle",sheet(2,C.detalle));
}
await send("/fin",JSON.stringify({fallos:bad,info}));
}catch(e){await send("/fin",JSON.stringify({fallos:["Error: "+(e.stack||e)],info:{}}))}
</script>`;
const user = mkdtempSync(join(tmpdir(), "ver-")); let proc;
const end = (code) => { proc?.kill(); server.close(); setTimeout(() => { try { rmSync(user, { recursive: true, force: true, maxRetries: 5 }); } catch {} process.exit(code); }, 600); };
const server = createServer((q, a) => {
  if (q.method === "POST") { let b = ""; q.on("data", (d) => (b += d)); q.on("end", () => { a.end();
    if (q.url === "/fin") { const r = JSON.parse(b); r.info.kB = Math.round(statSync(glb).size / 1024); if (r.info.kB > 6000) r.fallos.push("Pesa más de 6 MB"); console.log(JSON.stringify(r)); console.log(r.fallos.length ? "NO CUMPLE" : "CUMPLE"); end(r.fallos.length ? 1 : 0); }
    else writeFileSync(join(out, q.url.slice(1) + ".jpg"), Buffer.from(b.split(",")[1], "base64")); }); return; }
  if (q.url === "/") { a.setHeader("content-type", "text/html; charset=utf-8"); return a.end(page); }
  if (q.url === "/m.glb") return a.end(readFileSync(glb));
  const f = normalize(join(root, decodeURIComponent(q.url.split("?")[0])));
  if (!f.startsWith(join(root, "node_modules")) || !existsSync(f)) { a.statusCode = 404; return a.end(); }
  a.setHeader("content-type", "text/javascript"); a.end(readFileSync(f));
}).listen(0, "127.0.0.1", () => { proc = spawn(chrome, ["--headless=new", "--user-data-dir=" + user, "--no-first-run", "http://127.0.0.1:" + server.address().port + "/"], { stdio: "ignore" }); });
setTimeout(() => { console.error("Tardó más de 60 s"); end(2); }, 60000);
