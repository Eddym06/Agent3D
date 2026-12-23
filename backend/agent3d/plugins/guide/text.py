"""La guía entera en texto, para leerla sin interfaz."""

from __future__ import annotations

from typing import Any

TITLES = {"buy": "Qué comprar", "print": "Qué imprimir", "cut": "Qué cortar", "make": "Qué hacer de otro modo", "undecided": "Sin decidir"}
VERB = {"buy": "comprar", "print": "imprimir", "cut": "cortar", "make": "hacer de otro modo"}
DONE = {"all": "[x]", "some": "[-]", "changed": "[!]", "none": "[ ]"}


def n(v: float, digits: int = 1) -> str:
    text = f"{v:.{digits}f}"
    return (text.rstrip("0").rstrip(".") if "." in text else text).replace(".", ",")


def size(v: list[float]) -> str:
    return " × ".join(n(x) for x in v) + " mm"


def _row(r: dict[str, Any]) -> list[str]:
    bits = [r["material"] or "sin material", size(r["size_mm"]), f"{'≈ ' if r['assumed'] else ''}{n(r['total_g'])} g"]
    if r["steps"]:
        bits.append("paso " + ", ".join(map(str, r["steps"])))
    out = [f"- {DONE[r['done']]} {r['quantity']} × {r['name']} ({'; '.join(bits)})"]
    if (p := r["purchase"]) and r["supply"] == "buy":
        found = [p["spec"], f"Proveedor: {p['supplier']}" if p["supplier"] else "", f"Ref.: {p['reference']}" if p["reference"] else "", p["url"] or ""]
        if any(found):
            out.append("  " + ". ".join(x for x in found if x))
    if "spec" in r["missing"]:
        out.append("  FALTA: qué comprar exactamente.")
    if r["proposal"]:
        out.append(f"  PROPUESTA, sin confirmar: {VERB[r['proposal']['supply']]}. {r['proposal']['reason']}")
    out += [f"  Aviso: {x}" for x in r["issues"]]
    if r["done"] == "changed":
        out.append("  OJO: se marcó como hecha y después cambió.")
    return out


def render(g: dict[str, Any]) -> str:
    s, e = g["summary"], g["edition"]
    out = [f"# {g['name']}: guía de construcción", "",
           f"Edición {e['code']}. {s['pieces']} piezas de {s['kinds']} tipos, {s['steps']} pasos, {'≈ ' if s['mass_assumed'] else ''}{n(s['mass_kg'], 3)} kg."]
    if e["stale"]:
        out += ["", f"AVISO: la copia impresa (edición {e['issued']['code']}, {e['issued']['when'][:10]}) quedó desfasada:"] + [f"- {c['text']}" for c in e["changes"]]
    if g["intro"]:
        out += ["", "## Antes de empezar", g["intro"]]
    if g["missing"]:
        out += ["", "## Falta por resolver"] + [f"- {m['text']}" for m in g["missing"]]
    for kind, title in TITLES.items():
        if g["groups"][kind]:
            out += ["", f"## {title}"] + [line for r in g["groups"][kind] for line in _row(r)]
    if g["cables"]:
        out += ["", "## Cables y mangueras"]
        for c in g["cables"]:
            out.append(f"- {DONE[c['done']]} {c['name']}: Ø{n(c['diameter'], 2)} mm, " + (f"cortar a {n(c['cut_mm'], 0)} mm" if c["cut_mm"] else "largo sin calcular") + (f". {c['spec']}" if c["spec"] else ""))
            out += [f"  Aviso: {w}" for w in c["warnings"]]
    if g["tools"]:
        out += ["", "## Herramientas"] + [f"- {t['name']} (paso {', '.join(map(str, t['steps']))})" for t in g["tools"]]
    if g["steps"]:
        out += ["", "## Armado"]
        for x in g["steps"]:
            out += ["", f"### {DONE[x['done']]} {x['number']}. {x['title']}"]
            if x["description"]:
                out.append(x["description"])
            out.append("Piezas: " + ("; ".join(f"{r['quantity']} × {r['name']}" for r in x["parts"]) or "ninguna"))
            if x["cables"]:
                out.append("Cables: " + ", ".join(c["name"] for c in x["cables"]))
            if x["tool"]:
                out.append(f"Herramienta: {x['tool']}")
            out += [f"Aviso: {w}" for w in [*x["warnings"], *x["collisions"]]]
    if g["fits"]:
        out += ["", "## Ajustes medidos"] + [f"- Ajuste {f['name']}: {n(f['clearance'], 3)} mm por lado, en {f['printer'] or 'impresora sin nombre'}, {f['material'].upper()}, capa de {n(f['layer_height'], 2)} mm" for f in g["fits"]]
    if (f := g["findings"]) and f["items"]:
        out += ["", "## Verificación geométrica"] + (["Las piezas cambiaron después: vuelve a ejecutar verify.run."] if f["stale"] else [])
        for x in f["items"]:
            out.append(f"- {x['message']}" + (f" ({x['count']} veces)" if x["count"] > 1 else "") + (f" Dado por bueno{': ' + x['reason'] if x['reason'] else ''}." if x["accepted"] else ""))
        out.append(f["note"])
    if g["notes"]:
        out += ["", "## Notas pendientes"] + [f"- {x['text']}" + (f" ({x['part']})" if x["part"] else "") for x in g["notes"]]
    return "\n".join(out) + "\n"
