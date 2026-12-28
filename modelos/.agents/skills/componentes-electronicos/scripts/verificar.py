"""Abre cada dirección de datos-oficiales y busca en ella la frase citada. No guarda nada de lo descargado.

Uso: verificar.py CARPETA informe.json [TIPO ...]. Los PDF se leen con `pdftotext` si está instalado.
"""
import collections
import gzip
import html
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor

DIR = pathlib.Path(sys.argv[1])
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) verificador-de-fuentes", "Accept": "text/html,application/pdf,*/*", "Accept-Language": "en"}
norm = lambda s: re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", s).lower())
def fetch(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
            raw = r.read(30_000_000)
        if raw[:2] == b"\x1f\x8b": raw = gzip.decompress(raw)
        if raw[:5] == b"%PDF-":
            if not shutil.which("pdftotext"): return "PDF sin pdftotext", []
            with tempfile.TemporaryDirectory() as tmp:
                pdf = pathlib.Path(tmp) / "hoja.pdf"
                pdf.write_bytes(raw)
                texts = []
                for mode in (["-layout"], ["-raw"], []):
                    subprocess.run([shutil.which("pdftotext"), *mode, str(pdf), str(pdf.with_suffix(".txt"))], capture_output=True, timeout=90, check=False)
                    texts.append(norm(pdf.with_suffix(".txt").read_text("latin-1")))
            return "200", texts
        text = raw.decode("utf-8", "replace")
        text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", text)))
        return "200", [norm(text), norm(raw.decode("utf-8", "replace"))]
    except Exception as exc:  # noqa: BLE001 - cualquier fallo de red o de lectura se informa por dirección
        return f"{type(exc).__name__} {getattr(exc, 'code', '')}".strip(), []
rows = []
files = [f for f in sorted(DIR.glob("*.json")) if not sys.argv[3:] or f.stem in sys.argv[3:]]
for f in files:
    d = json.loads(f.read_text("utf-8-sig"))
    for section in ("pines", "cifras", "protocolo"):
        for x in d.get(section, []):
            if x.get("url"): rows.append((f.stem, section, x.get("nombre") or x.get("campo") or str(x.get("dato"))[:40], x["url"], x.get("cita") or ""))
urls = sorted({r[3] for r in rows})
with ThreadPoolExecutor(8) as pool: got = dict(zip(urls, pool.map(fetch, urls)))
def found(cita, texts):
    parts = [norm(p) for p in re.split(r"\||\.\.\.|…|\[\.\.\.\]|;|\n", cita)]
    parts = [p for p in parts if len(p) >= 8] or [norm(cita)]
    return sum(any(p in t for t in texts) for p in parts) / len(parts) if texts else 0
report = [{"tipo": t, "donde": s, "que": q, "url": u, "http": got[u][0], "cita": c, "hallada": round(found(c, got[u][1]), 2)} for t, s, q, u, c in rows]
pathlib.Path(sys.argv[2]).write_text(json.dumps(report, ensure_ascii=False, indent=1), "utf-8")
bad_urls = [u for u in urls if got[u][0] != "200"]
print(f"tipos {len(files)} | direcciones {len(urls)} | no abren {len(bad_urls)}")
for u in bad_urls: print("  ", got[u][0], u)
full = sum(r["hallada"] >= 0.99 for r in report); none = sum(r["hallada"] == 0 and r["http"] == "200" for r in report)
print(f"datos {len(report)} | cita entera {full} | a medias {sum(0 < r['hallada'] < 0.99 for r in report)} | no hallada {none}")

for t, n in collections.Counter(r["tipo"] for r in report if r["hallada"] == 0).most_common(): print("   sin hallar", t, n)
