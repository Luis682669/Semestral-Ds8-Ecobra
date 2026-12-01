import argparse
import os
import random
import time
import requests
import proyecto

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://127.0.0.1:5000")
ap.add_argument("--cantidad", type=int, default=10)
ap.add_argument("--pausa", type=float, default=1.0)
ap.add_argument("--clave", default=os.environ.get("API_KEY") or os.environ.get("ECOOBRA_API_KEY") or "clave-curso")
args = ap.parse_args()


def generar_muestra():
    d = dict(proyecto.EJEMPLO)
    for c in proyecto.CAMPOS:
        n = c["nombre"]
        if "permitidos" in c and c["permitidos"]:
            d[n] = random.choice(c["permitidos"])
        elif c["tipo"] == "real":
            lo = c.get("minimo", 0)
            hi = c.get("maximo", 100)
            d[n] = round(random.uniform(lo, hi), 1)
        elif c["tipo"] == "entero":
            lo = int(c.get("minimo", 0))
            hi = int(c.get("maximo", 100))
            d[n] = random.randint(lo, hi)
    return d


for i in range(1, args.cantidad + 1):
    cuerpo = generar_muestra()
    try:
        r = requests.post(
            args.url + "/registros",
            json=cuerpo,
            headers={"X-API-Key": args.clave},
            timeout=5,
        )
        print("[%d/%d] HTTP %d -> %s" % (i, args.cantidad, r.status_code, r.text.strip()))
    except requests.RequestException as e:
        print("[%d/%d] Error de red: %s" % (i, args.cantidad, e))
    if i < args.cantidad:
        time.sleep(args.pausa)