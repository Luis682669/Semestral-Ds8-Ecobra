import os
import sys
import requests
import proyecto

URL = os.environ.get("API_URL", "http://127.0.0.1:5000")
API_KEY = os.environ.get("API_KEY") or os.environ.get("ECOOBRA_API_KEY") or "clave-curso"
HEADERS = {"X-API-Key": API_KEY}

campo_principal = next(c for c in proyecto.CAMPOS if c["nombre"] == proyecto.CAMPO_PRINCIPAL)
campo_obligatorio = next(c["nombre"] for c in proyecto.CAMPOS if c.get("obligatorio"))
campo_texto = next((c["nombre"] for c in proyecto.CAMPOS if c["tipo"] == "texto"), None)

pruebas = []


def comprobar(nombre, condicion, detalle=""):
    estado = "OK" if condicion else "FALLO"
    print("[%s] %s%s" % (estado, nombre, (" -> " + detalle) if detalle else ""))
    pruebas.append(bool(condicion))


try:
    r = requests.get(URL + "/salud", timeout=5)
    comprobar("GET /salud devuelve 200 y ok", r.status_code == 200 and r.json().get("estado") == "ok", str(r.status_code))

    r = requests.get(URL + "/proyecto", timeout=5)
    pj = r.json() if r.ok else {}
    comprobar(
        "GET /proyecto devuelve nombre, principal y campos",
        r.status_code == 200 and pj.get("principal") == proyecto.CAMPO_PRINCIPAL and isinstance(pj.get("campos"), list),
        str(r.status_code),
    )

    r = requests.get(URL + "/registros/ultimo", timeout=5)
    comprobar("GET /registros/ultimo en base vacia devuelve 404", r.status_code == 404, "recibido %s (vacia registros si ya tenia datos)" % r.status_code)

    r = requests.post(URL + "/registros", json=proyecto.EJEMPLO, timeout=5)
    comprobar("POST /registros sin clave devuelve 401", r.status_code == 401, str(r.status_code))

    r = requests.post(URL + "/registros", json=proyecto.EJEMPLO, headers={"X-API-Key": "mala"}, timeout=5)
    comprobar("POST /registros con clave mala devuelve 401", r.status_code == 401, str(r.status_code))

    r = requests.post(URL + "/registros", data="no es json", headers={**HEADERS, "Content-Type": "text/plain"}, timeout=5)
    comprobar("POST /registros cuerpo ilegible devuelve 400", r.status_code == 400, str(r.status_code))

    sin_campo = dict(proyecto.EJEMPLO)
    sin_campo.pop(campo_obligatorio, None)
    r = requests.post(URL + "/registros", json=sin_campo, headers=HEADERS, timeout=5)
    comprobar("POST /registros sin campo obligatorio devuelve 400", r.status_code == 400, str(r.status_code))

    fuera_rango = dict(proyecto.EJEMPLO)
    fuera_rango[proyecto.CAMPO_PRINCIPAL] = (campo_principal.get("maximo", 100) + 9999)
    r = requests.post(URL + "/registros", json=fuera_rango, headers=HEADERS, timeout=5)
    comprobar("POST /registros fuera de rango devuelve 400", r.status_code == 400, str(r.status_code))

    tipo_malo = dict(proyecto.EJEMPLO)
    tipo_malo[proyecto.CAMPO_PRINCIPAL] = "texto_invalido"
    r = requests.post(URL + "/registros", json=tipo_malo, headers=HEADERS, timeout=5)
    comprobar("POST /registros con tipo incorrecto devuelve 400", r.status_code == 400, str(r.status_code))

    r = requests.post(URL + "/registros", json=proyecto.EJEMPLO, headers=HEADERS, timeout=5)
    comprobar("POST /registros valido devuelve 201 con id", r.status_code == 201 and "id" in r.json(), str(r.status_code))

    if campo_texto:
        iny = dict(proyecto.EJEMPLO)
        iny[campo_texto] = "x'); DROP TABLE %s; --" % proyecto.TABLA
        r = requests.post(URL + "/registros", json=iny, headers=HEADERS, timeout=5)
        r2 = requests.get(URL + "/registros?n=1", timeout=5)
        comprobar("POST /registros resiste inyeccion SQL", r.status_code == 201 and r2.status_code == 200 and len(r2.json()) == 1, str(r.status_code))

    r = requests.get(URL + "/registros?n=500", timeout=5)
    comprobar("GET /registros?n=500 devuelve 400", r.status_code == 400, str(r.status_code))

    r = requests.get(URL + "/registros?n=abc", timeout=5)
    comprobar("GET /registros?n=abc devuelve 400", r.status_code == 400, str(r.status_code))

    r = requests.get(URL + "/registros?n=5", timeout=5)
    comprobar("GET /registros?n=5 devuelve 200 y lista", r.status_code == 200 and isinstance(r.json(), list) and len(r.json()) >= 1, str(r.status_code))

    r = requests.get(URL + "/registros/ultimo", timeout=5)
    comprobar("GET /registros/ultimo devuelve 200 con datos", r.status_code == 200 and proyecto.CAMPO_PRINCIPAL in r.json(), str(r.status_code))

    r = requests.get(URL + "/resumen", timeout=5)
    res = r.json() if r.ok else {}
    comprobar("GET /resumen devuelve total, minimo, maximo y promedio", r.status_code == 200 and all(k in res for k in ("total", "minimo", "maximo", "promedio")), str(r.status_code))

    r = requests.get(URL + "/horas", timeout=5)
    hrs = r.json() if r.ok else []
    comprobar("GET /horas devuelve lista con hora, promedio y n", r.status_code == 200 and isinstance(hrs, list) and len(hrs) >= 1 and all(k in hrs[0] for k in ("hora", "promedio", "n")), str(r.status_code))
except requests.RequestException as e:
    print("Error conectando con la API en %s: %s" % (URL, e))
    sys.exit(1)

ok = sum(pruebas)
print("\nResultado: %d de %d comprobaciones" % (ok, len(pruebas)))
sys.exit(0 if ok == len(pruebas) else 1)