import json, runpy, tempfile, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qsl
import mujoco
from build123d import export_stl, export_step

def modelo(q):
    m = runpy.run_path("pieza.py")          # se relee en cada cambio
    p = {k: float(q.get(k, v)) for k, v in m["PARAMS"].items()}
    return m["PARAMS"], p, m["build"](**p)

def stl(pieza):
    ruta = os.path.join(tempfile.mkdtemp(), "p.stl")
    export_stl(pieza, ruta)
    return ruta

def simular(pieza):
    """Deja caer la pieza inclinada desde 10 cm. MuJoCo usa la envolvente convexa."""
    xml = f"""<mujoco><option timestep="0.001"/>
    <asset><mesh name="m" file="{stl(pieza)}" scale="0.001 0.001 0.001"/></asset>
    <worldbody><geom type="plane" size="1 1 .1"/>
    <body name="p" pos="0 0 0.1" euler="35 20 0"><freejoint/>
    <geom type="mesh" mesh="m" density="1240"/></body></worldbody></mujoco>"""
    mod = mujoco.MjModel.from_xml_string(xml)
    d = mujoco.MjData(mod)
    cuadros = []
    for i in range(1500):
        mujoco.mj_step(mod, d)
        if i % 16 == 0:
            b = d.body("p")
            # posicion del origen de la pieza (mm) y cuaternion w,x,y,z
            cuadros.append([*(b.xpos * 1000).tolist(), *b.xquat.tolist()])
    return cuadros

HTML = """<!doctype html><meta charset="utf-8"><title>Mini CAD</title>
<style>body{margin:0;font:14px sans-serif}#ui{position:fixed;top:8px;left:8px;background:#fff;padding:10px;border:1px solid #ccc}</style>
<div id="ui"><div id="s"></div><button id="sim">Simular caída</button>
<a id="step" href="/step">Descargar STEP</a><pre id="info"></pre></div>
<script type="importmap">{"imports":{
"three":"https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js",
"three/addons/":"https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/"}}</script>
<script type="module">
import * as THREE from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
import {STLLoader} from "three/addons/loaders/STLLoader.js";
const r = new THREE.WebGLRenderer({antialias:true});
r.setSize(innerWidth, innerHeight); document.body.append(r.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color(0xf2f2f2);
const cam = new THREE.PerspectiveCamera(45, innerWidth/innerHeight, 1, 5000);
cam.up.set(0,0,1); cam.position.set(120,-160,120);
new OrbitControls(cam, r.domElement);
const luz = new THREE.DirectionalLight(0xffffff, 2); luz.position.set(1,-2,3);
scene.add(luz, new THREE.AmbientLight(0xffffff, 1));
const grid = new THREE.GridHelper(300, 30); grid.rotation.x = Math.PI/2; scene.add(grid);
const mesh = new THREE.Mesh(new THREE.BufferGeometry(),
  new THREE.MeshStandardMaterial({color:0x3b82c4, flatShading:true}));
scene.add(mesh);
let cuadros = [], n = 0, ultimo = 0;
const q = () => new URLSearchParams([...document.querySelectorAll("#s input")].map(i => [i.name, i.value]));
async function cargar(){
  cuadros = []; mesh.position.set(0,0,0); mesh.quaternion.identity();
  const res = await fetch("/stl?" + q());
  if(!res.ok){ info.textContent = await res.text(); return; }
  info.textContent = res.headers.get("X-Info");
  mesh.geometry.dispose(); mesh.geometry = new STLLoader().parse(await res.arrayBuffer());
  step.href = "/step?" + q();
}
const params = await (await fetch("/params")).json();
for(const [k,v] of Object.entries(params)){
  const l = document.createElement("label"); l.style.display = "block";
  l.innerHTML = `<input type="range" name="${k}" min="${v/2}" max="${v*2}" step="0.5" value="${v}"> ${k}: <b>${v}</b>`;
  l.firstChild.oninput = e => l.querySelector("b").textContent = e.target.value;
  l.firstChild.onchange = cargar; s.append(l);
}
sim.onclick = async () => {
  const res = await fetch("/sim?" + q());
  if(!res.ok){ info.textContent = await res.text(); return; }
  cuadros = await res.json(); n = 0;
};
cargar();
r.setAnimationLoop(t => {
  if(n < cuadros.length && t - ultimo > 16){
    const [x,y,z,w,a,b,c] = cuadros[n++]; ultimo = t;
    mesh.position.set(x,y,z); mesh.quaternion.set(a,b,c,w);
  }
  r.render(scene, cam);
});
</script>"""

class H(BaseHTTPRequestHandler):
    def enviar(self, datos, tipo, codigo=200, extra={}):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        for k, v in extra.items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(datos)

    def do_GET(self):
        u = urlparse(self.path); q = dict(parse_qsl(u.query))
        try:
            if u.path == "/":
                return self.enviar(HTML.encode(), "text/html; charset=utf-8")
            base, p, pieza = modelo(q)
            if u.path == "/params":
                self.enviar(json.dumps(base).encode(), "application/json")
            elif u.path == "/stl":
                t = pieza.bounding_box().size
                info = f"{t.X:.1f} x {t.Y:.1f} x {t.Z:.1f} mm | {pieza.volume/1000:.2f} cm3 | solidos: {len(pieza.solids())}"
                self.enviar(open(stl(pieza), "rb").read(), "model/stl", extra={"X-Info": info})
            elif u.path == "/sim":
                self.enviar(json.dumps(simular(pieza)).encode(), "application/json")
            elif u.path == "/step":
                ruta = os.path.join(tempfile.mkdtemp(), "pieza.step")
                export_step(pieza, ruta)
                self.enviar(open(ruta, "rb").read(), "application/step",
                            extra={"Content-Disposition": "attachment; filename=pieza.step"})
            else:
                self.enviar(b"no existe", "text/plain", 404)
        except Exception as e:
            self.enviar(f"Error: {e}".encode(), "text/plain; charset=utf-8", 500)

if __name__ == "__main__":
    print("Abre http://127.0.0.1:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), H).serve_forever()
