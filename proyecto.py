"""Ficha y configuración central de EcoObra IoT (Lab 13-14 + MySQL)."""
import os

NOMBRE = "EcoObra IoT"
TABLA = "registros"
TEMA = "ecoobra"
TEMA_DATOS = "telemetria"

CAMPOS = [
    {"nombre": "polvo_pm10", "tipo": "real", "obligatorio": True, "minimo": 0, "maximo": 1000},
    {"nombre": "gas_voc", "tipo": "real", "obligatorio": True, "minimo": 0, "maximo": 1000},
    {"nombre": "ruido_db", "tipo": "real", "obligatorio": True, "minimo": 30, "maximo": 140},
    {"nombre": "panico", "tipo": "entero", "obligatorio": True, "permitidos": [0, 1]},
    {"nombre": "zona", "tipo": "texto", "obligatorio": True},
]

CAMPO_PRINCIPAL = "polvo_pm10"

EJEMPLO = {
    "polvo_pm10": 48.5,
    "gas_voc": 22.0,
    "ruido_db": 64.5,
    "panico": 0,
    "zona": "Frente_A",
}

# --- BASE DE DATOS MYSQL ---
DB_CONFIG = {
    "host": os.environ.get("ECOOBRA_DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("ECOOBRA_DB_PORT", 3306)),
    "user": os.environ.get("ECOOBRA_DB_USER", "root"),
    "password": os.environ.get("ECOOBRA_DB_PASS", ""),
    "database": os.environ.get("ECOOBRA_DB_NAME", "proyecto_ds8"),
}
DB = DB_CONFIG["database"]

# --- MQTT Y API REST ---
MQTT_BROKER = os.environ.get("ECOOBRA_MQTT_BROKER", "127.0.0.1")
MQTT_PORT = int(os.environ.get("ECOOBRA_MQTT_PORT", 1883))
MQTT_USER = os.environ.get("ECOOBRA_MQTT_USER", None)
MQTT_PASS = os.environ.get("ECOOBRA_MQTT_PASS", None)
TOPIC_TELEMETRIA = "utp/ds8/g1/%s/%s" % (TEMA, TEMA_DATOS)
TOPIC_ESTADO = "utp/ds8/g1/%s/estado" % TEMA

API_HOST = "0.0.0.0"
API_PORT = 5000
API_KEY = os.environ.get("API_KEY") or os.environ.get("ECOOBRA_API_KEY") or "clave-curso"


# --- Comprobación automática del laboratorio (no modificar) ---
def _comprobar():
    import re
    if not CAMPOS:
        raise SystemExit("proyecto.py: CAMPOS esta vacio. Completa la ficha del proyecto")
    nombres = []
    for c in CAMPOS:
        n = c.get("nombre", "")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", n):
            raise SystemExit("proyecto.py: el nombre de campo %r no es valido" % n)
        if n in ("id", "fecha") or n in nombres:
            raise SystemExit("proyecto.py: el nombre %r esta repetido o reservado" % n)
        if c.get("tipo") not in ("entero", "real", "texto"):
            raise SystemExit("proyecto.py: el campo %s tiene un tipo desconocido" % n)
        nombres.append(n)
    if not re.fullmatch(r"[a-z][a-z0-9_]*", TABLA):
        raise SystemExit("proyecto.py: TABLA no es un nombre valido")
    principal = [c for c in CAMPOS if c["nombre"] == CAMPO_PRINCIPAL]
    if not principal or principal[0]["tipo"] == "texto":
        raise SystemExit("proyecto.py: CAMPO_PRINCIPAL debe ser un campo numerico de CAMPOS")
    faltan = [
        n for n in nombres
        if n not in EJEMPLO and next(c for c in CAMPOS if c["nombre"] == n).get("obligatorio")
    ]
    if faltan:
        raise SystemExit("proyecto.py: EJEMPLO no tiene los campos obligatorios " + ", ".join(faltan))


_comprobar()