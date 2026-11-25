import os
import csv
import json
import time
import threading
from collections import deque
from datetime import datetime
from flask import Flask, jsonify, request, send_from_directory
import paho.mqtt.client as mqtt
import psycopg2

# ==========================================================
# 1. CONFIGURACIÓN MQTT Y POSTGRESQL (AJUSTA AQUÍ)
# ==========================================================
# En casa: usa tu IPv4 de 'ipconfig' (o "localhost") y pon USER/PASS = None
# En salón: usa "10.112.177.38", "g1" y "123g1"
MQTT_BROKER  = "192.168.40.93"
MQTT_PORT    = 1883
MQTT_USER    = None
MQTT_PASS    = None
NODO_DEFECTO = "g1"

DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "database": "ecoobra_db",
    "user": "postgres",
    "password": "TU_CONTRASEÑA_AQUI"
}

TOPICS_SUSCRIPCION = [
    ("utp/ds8/+/telemetria", 1),
    ("utp/ds8/+/estado", 1),
    ("ecoobra/+/telemetria", 1),
    ("ecoobra/+/estado", 1)
]

UMBRAL_SILENCIO_SEG = 7.0
ARCHIVO_TELEMETRIA_CSV = "telemetria_ecoobra.csv"
ARCHIVO_EVENTOS_CSV    = "eventos_ecoobra.csv"

lock_estado = threading.Lock()
estado_nodos = {NODO_DEFECTO: "OFFLINE"}
ultima_telemetria_ts = {}
ultima_lectura = {}
historial_lecturas = deque(maxlen=40)
historial_eventos  = deque(maxlen=30)
mqtt_listo = False
db_lista   = False
total_rechazados = 0

cliente_mqtt = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="backend_ecoobra_g1")
app = Flask(__name__)


def obtener_conexion_db():
    return psycopg2.connect(**DB_CONFIG)


def inicializar_db_y_csv():
    global db_lista
    if not os.path.exists(ARCHIVO_TELEMETRIA_CSV):
        with open(ARCHIVO_TELEMETRIA_CSV, mode="w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([
                "timestamp", "nodo", "polvo", "gas", "ruido",
                "temperatura", "humedad", "estado_actuador", "nivel", "panico"
            ])

    if not os.path.exists(ARCHIVO_EVENTOS_CSV):
        with open(ARCHIVO_EVENTOS_CSV, mode="w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(["fecha", "tipo", "gravedad", "detalle"])

    try:
        with obtener_conexion_db() as conn:
            with conn.cursor() as cur:
                cur.execute("ALTER TABLE telemetria ADD COLUMN IF NOT EXISTS temperatura NUMERIC(5,2) DEFAULT 0.00;")
                cur.execute("ALTER TABLE telemetria ADD COLUMN IF NOT EXISTS humedad NUMERIC(5,2) DEFAULT 0.00;")
                cur.execute("ALTER TABLE telemetria ADD COLUMN IF NOT EXISTS ruido NUMERIC(5,2) DEFAULT 0.00;")
                cur.execute(
                    """
                    INSERT INTO nodos (id_nodo, ubicacion, estado_actual, umbral_polvo)
                    VALUES (%s, 'Frente de Obra - Grupo 1', 'OFFLINE', 250.00)
                    ON CONFLICT (id_nodo) DO NOTHING;
                    """,
                    (NODO_DEFECTO,)
                )
                cur.execute(
                    """
                    SELECT fecha_hora, id_nodo, polvo, gas, ruido, temperatura, humedad,
                           estado_actuador, nivel_alerta, panico
                    FROM telemetria
                    ORDER BY fecha_hora DESC
                    LIMIT 25;
                    """
                )
                for row in reversed(cur.fetchall()):
                    reg = {
                        "timestamp": row[0].strftime("%Y-%m-%d %H:%M:%S"),
                        "nodo": row[1],
                        "polvo": float(row[2] or 0.0),
                        "gas": float(row[3] or 0.0),
                        "mq135_activo": False,
                        "ruido": float(row[4] or 0.0),
                        "temperatura": float(row[5] or 0.0),
                        "humedad": float(row[6] or 0.0),
                        "estado_actuador": row[7],
                        "nivel": row[8],
                        "modo": "AUTO",
                        "panico": bool(row[9]),
                        "umbral_polvo": 250.0,
                        "umbral_temp": 34.0,
                        "umbral_ruido": 85.0
                    }
                    historial_lecturas.appendleft(reg)
                    ultima_lectura[row[1]] = reg

                cur.execute(
                    """
                    SELECT fecha, id_nodo, tipo, gravedad, detalle
                    FROM eventos_comunicacion
                    ORDER BY fecha DESC
                    LIMIT 15;
                    """
                )
                for row in reversed(cur.fetchall()):
                    historial_eventos.appendleft({
                        "fecha": row[0].strftime("%Y-%m-%d %H:%M:%S"),
                        "nodo": row[1],
                        "tipo": row[2],
                        "gravedad": row[3],
                        "detalle": row[4]
                    })
        db_lista = True
        print(f"[DB] Conectado a PostgreSQL ({DB_CONFIG['database']}).")
    except Exception as e:
        db_lista = False
        print(f"[ERROR DB] No se pudo conectar a PostgreSQL: {e}")


def asegurar_nodo_db(cur, nodo, estado=None, umbral=None):
    cur.execute(
        """
        INSERT INTO nodos (id_nodo, estado_actual, umbral_polvo, ultima_actualizacion)
        VALUES (%s, %s, %s, CURRENT_TIMESTAMP)
        ON CONFLICT (id_nodo) DO UPDATE SET
            estado_actual = COALESCE(%s, nodos.estado_actual),
            umbral_polvo = COALESCE(%s, nodos.umbral_polvo),
            ultima_actualizacion = CURRENT_TIMESTAMP;
        """,
        (nodo, estado or "ONLINE", umbral if umbral is not None else 250.00, estado, umbral)
    )


def registrar_evento(nodo, tipo_evento, gravedad, detalle, nuevo_estado=None):
    fecha_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with lock_estado:
        historial_eventos.appendleft({
            "fecha": fecha_str,
            "nodo": nodo,
            "tipo": tipo_evento,
            "gravedad": gravedad,
            "detalle": detalle
        })

    print(f"[MONITOR] {fecha_str} | {tipo_evento} | {gravedad} | {detalle}")

    try:
        with open(ARCHIVO_EVENTOS_CSV, mode="a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([fecha_str, tipo_evento, gravedad, detalle])
    except Exception as e:
        print("[ERROR CSV EVENTOS]:", e)

    try:
        with obtener_conexion_db() as conn:
            with conn.cursor() as cur:
                asegurar_nodo_db(cur, nodo, estado=nuevo_estado)
                cur.execute(
                    "INSERT INTO eventos_comunicacion (id_nodo, tipo, gravedad, detalle) VALUES (%s, %s, %s, %s);",
                    (nodo, tipo_evento, gravedad, detalle)
                )
    except Exception as e:
        print("[ERROR DB EVENTOS]:", e)


def registrar_cambio_estado(nodo, nuevo_estado, motivo):
    with lock_estado:
        estado_anterior = estado_nodos.get(nodo, "DESCONOCIDO")
        if estado_anterior == nuevo_estado:
            return
        estado_nodos[nodo] = nuevo_estado

    tipo_evento = f"CAMBIO_ESTADO_{nuevo_estado}"
    gravedad = "INFO" if nuevo_estado == "ONLINE" else ("ADVERTENCIA" if nuevo_estado == "SIN_DATOS" else "CRITICO")
    detalle = f"Nodo {nodo}: {estado_anterior} -> {nuevo_estado} ({motivo})"
    registrar_evento(nodo, tipo_evento, gravedad, detalle, nuevo_estado=nuevo_estado)


def es_numero_en_rango(valor, minimo, maximo):
    return (not isinstance(valor, bool)) and isinstance(valor, (int, float)) and (minimo <= float(valor) <= maximo)


def validar_telemetria(data):
    if not isinstance(data, dict):
        return False, "Payload no es objeto JSON."
    if "polvo" not in data or not es_numero_en_rango(data["polvo"], 0.0, 350.0):
        return False, f"'polvo' inválido o fuera de rango (0-350): {data.get('polvo')}"
    if "gas" not in data or not es_numero_en_rango(data["gas"], 0.0, 350.0):
        return False, f"'gas' requerido o fuera de rango (0-350): {data.get('gas')}"
    if "ruido" in data and not es_numero_en_rango(data["ruido"], 0.0, 140.0):
        return False, f"'ruido' fuera de rango: {data.get('ruido')}"
    if "temperatura" in data and not es_numero_en_rango(data["temperatura"], -20.0, 80.0):
        return False, f"'temperatura' fuera de rango: {data.get('temperatura')}"
    if "humedad" in data and not es_numero_en_rango(data["humedad"], 0.0, 100.0):
        return False, f"'humedad' fuera de rango: {data.get('humedad')}"
    return True, "OK"


def guardar_telemetria(nodo, data):
    global db_lista
    ahora_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    polvo = round(float(data["polvo"]), 2)
    gas   = round(float(data["gas"]), 2)
    mq135_activo = bool(data.get("mq135_activo", False))
    ruido = round(float(data.get("ruido", 0.0)), 2)
    temp  = round(float(data.get("temperatura", 0.0)), 2)
    hum   = round(float(data.get("humedad", 0.0)), 2)
    actuador = str(data.get("estado_actuador", data.get("actuador", "OFF"))).upper()[:15]
    nivel    = str(data.get("nivel", "SEGURO")).upper()[:20]
    modo     = str(data.get("modo", "AUTO")).upper()
    panico   = bool(data.get("panico", False))
    umbral_p = float(data["umbral_polvo"]) if es_numero_en_rango(data.get("umbral_polvo"), 20.0, 350.0) else 250.0

    registro = {
        "timestamp": ahora_str,
        "nodo": nodo,
        "polvo": polvo,
        "gas": gas,
        "mq135_activo": mq135_activo,
        "ruido": ruido,
        "temperatura": temp,
        "humedad": hum,
        "estado_actuador": actuador,
        "nivel": nivel,
        "modo": modo,
        "panico": panico,
        "umbral_polvo": umbral_p,
        "umbral_temp": float(data.get("umbral_temp", 34.0)),
        "umbral_ruido": float(data.get("umbral_ruido", 85.0))
    }

    with lock_estado:
        ultima_lectura[nodo] = registro
        historial_lecturas.appendleft(registro)

    try:
        with open(ARCHIVO_TELEMETRIA_CSV, mode="a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([ahora_str, nodo, polvo, gas, ruido, temp, hum, actuador, nivel, panico])
    except Exception as e:
        print("[ERROR CSV]:", e)

    try:
        with obtener_conexion_db() as conn:
            with conn.cursor() as cur:
                asegurar_nodo_db(cur, nodo, estado="ONLINE", umbral=umbral_p)
                cur.execute(
                    """
                    INSERT INTO telemetria (id_nodo, polvo, gas, ruido, temperatura, humedad, estado_actuador, nivel_alerta, panico)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s);
                    """,
                    (nodo, polvo, gas, ruido, temp, hum, actuador, nivel, panico)
                )
        db_lista = True
    except Exception as e:
        db_lista = False
        print("[ERROR DB TELEMETRÍA]:", e)


def on_connect(client, userdata, flags, reason_code, properties):
    global mqtt_listo
    mqtt_listo = (reason_code == 0)
    if mqtt_listo:
        print(f"[MQTT] Conectado a {MQTT_BROKER}:{MQTT_PORT}")
        client.subscribe(TOPICS_SUSCRIPCION)
    else:
        print(f"[MQTT] Error de conexión/autenticación: {reason_code}")


def on_disconnect(client, userdata, flags, reason_code, properties):
    global mqtt_listo
    mqtt_listo = False


def on_message(client, userdata, msg):
    global total_rechazados
    partes = msg.topic.split("/")
    tipo_tema = partes[-1]
    nodo_tema = partes[-2] if len(partes) >= 2 else NODO_DEFECTO

    try:
        data = json.loads(msg.payload.decode("utf-8"))
    except Exception:
        total_rechazados += 1
        print(f"[ERROR JSON] Trama corrupta descartada en '{msg.topic}'")
        return

    if tipo_tema == "estado":
        estado_msg = data.get("estado") if isinstance(data, dict) else str(data).strip().upper()
        if estado_msg in ("ONLINE", "OFFLINE"):
            registrar_cambio_estado(nodo_tema, estado_msg, "Last Will" if estado_msg == "OFFLINE" else "Conexión")
            if estado_msg == "ONLINE":
                with lock_estado:
                    ultima_telemetria_ts[nodo_tema] = time.time()
        return

    if tipo_tema == "telemetria":
        valido, motivo = validar_telemetria(data)
        if not valido:
            total_rechazados += 1
            print(f"[VALIDACIÓN RECHAZADA] ({nodo_tema}): {motivo}")
            return

        with lock_estado:
            ultima_telemetria_ts[nodo_tema] = time.time()

        registrar_cambio_estado(nodo_tema, "ONLINE", "Telemetría válida recibida")
        guardar_telemetria(nodo_tema, data)
        print(f"[OK] {nodo_tema} | Polvo={data['polvo']} | Ruido={data.get('ruido')}dB | T={data.get('temperatura')}°C | H={data.get('humedad')}%")


def monitor_silencio():
    while True:
        ahora = time.time()
        en_silencio = []
        with lock_estado:
            for nodo, est in list(estado_nodos.items()):
                ts = ultima_telemetria_ts.get(nodo)
                if est == "ONLINE" and ts is not None and (ahora - ts) > UMBRAL_SILENCIO_SEG:
                    en_silencio.append((nodo, round(ahora - ts, 1)))
        for nodo, segs in en_silencio:
            registrar_cambio_estado(nodo, "SIN_DATOS", f"Silencio por {segs}s")
        time.sleep(0.5)


def hilo_mqtt():
    if MQTT_USER:
        cliente_mqtt.username_pw_set(MQTT_USER, MQTT_PASS)
    cliente_mqtt.on_connect = on_connect
    cliente_mqtt.on_disconnect = on_disconnect
    cliente_mqtt.on_message = on_message

    while True:
        try:
            print(f"[MQTT] Conectando a {MQTT_BROKER}:{MQTT_PORT}...")
            cliente_mqtt.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
            cliente_mqtt.loop_forever()
        except Exception as e:
            print(f"[MQTT] Sin conexión ({e}). Reintentando en 3s...")
            time.sleep(3)


# ==========================================================
# 2. ENDPOINTS HTTP PARA EL DASHBOARD
# ==========================================================
@app.route("/")
def servir_dashboard():
    return send_from_directory(".", "index.html")


@app.route("/api/estado")
def api_estado():
    with lock_estado:
        return jsonify({
            "mqtt_conectado": mqtt_listo,
            "db_conectada": db_lista,
            "broker": f"{MQTT_BROKER}:{MQTT_PORT}",
            "rechazados": total_rechazados,
            "estados": dict(estado_nodos),
            "ultima": ultima_lectura.get(NODO_DEFECTO),
            "historial": list(historial_lecturas),
            "eventos": list(historial_eventos)
        })


@app.route("/api/orden", methods=["POST"])
def api_orden():
    if not mqtt_listo:
        return jsonify({"ok": False, "error": "Backend sin conexión al broker MQTT"}), 503

    datos = request.get_json(silent=True) or {}
    nodo = datos.pop("nodo", NODO_DEFECTO)
    topic = f"utp/ds8/{nodo}/ordenes"
    cliente_mqtt.publish(topic, json.dumps(datos), qos=1)
    registrar_evento(nodo, "ORDEN_REMOTA", "INFO", f"Dashboard envió {datos}")
    return jsonify({"ok": True, "topic": topic, "orden": datos})


if __name__ == "__main__":
    inicializar_db_y_csv()
    threading.Thread(target=monitor_silencio, daemon=True).start()
    threading.Thread(target=hilo_mqtt, daemon=True).start()
    print("[WEB] Dashboard disponible en http://localhost:5000")
    app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=False)