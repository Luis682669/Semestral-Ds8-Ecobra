import time
import json
import random
import paho.mqtt.client as mqtt

MQTT_BROKER = "10.112.177.38"
MQTT_PORT   = 1883
MQTT_USER   = "g1"
MQTT_PASS   = "123g1"
NODO_ID     = "g1"

TOPIC_TELEMETRIA = f"utp/ds8/{NODO_ID}/telemetria"
TOPIC_ESTADO     = f"utp/ds8/{NODO_ID}/estado"
TOPIC_ORDENES    = f"utp/ds8/{NODO_ID}/ordenes"

umbral_polvo = 250.0
panico = False
estado_actuador = "OFF"

def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("[NODO G1] Conectado al broker local del profesor.")
        client.publish(TOPIC_ESTADO, json.dumps({"nodo": NODO_ID, "estado": "ONLINE"}), qos=1, retain=True)
        client.subscribe(TOPIC_ORDENES, qos=1)

def on_message(client, userdata, msg):
    global umbral_polvo, panico, estado_actuador
    try:
        data = json.loads(msg.payload.decode("utf-8"))
        print("[ORDEN RECIBIDA]", data)
        if "umbral_polvo" in data and isinstance(data["umbral_polvo"], (int, float)):
            if 20.0 <= float(data["umbral_polvo"]) <= 350.0:
                umbral_polvo = float(data["umbral_polvo"])
        if data.get("desactivar_panico") is True:
            panico = False
    except Exception as e:
        print("[ERROR ORDEN]", e)

cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="nodo_simulado_g1")
cliente.username_pw_set(MQTT_USER, MQTT_PASS)
cliente.will_set(TOPIC_ESTADO, json.dumps({"nodo": NODO_ID, "estado": "OFFLINE"}), qos=1, retain=True)
cliente.on_connect = on_connect
cliente.on_message = on_message

cliente.connect(MQTT_BROKER, MQTT_PORT, keepalive=6)
cliente.loop_start()

try:
    while True:
        polvo = round(random.uniform(35.0, 120.0), 1)
        gas = round(random.uniform(20.0, 60.0), 1)
        estado_actuador = "ON" if (polvo >= umbral_polvo or panico) else "OFF"
        nivel = "CRITICO" if estado_actuador == "ON" else "SEGURO"

        payload = json.dumps({
            "nodo": NODO_ID,
            "polvo": "texto jjj", # enviando con texto fijo para que el evaluador lo rechace y se vea la validación
            "gas": gas,
            "estado_actuador": estado_actuador,
            "actuador": estado_actuador,
            "nivel": nivel,
            "panico": panico,
            "umbral_polvo": umbral_polvo
        })
        cliente.publish(TOPIC_TELEMETRIA, payload, qos=1)
        print("[TELEMETRÍA ENVIADA]", payload)
        time.sleep(2.0)
except KeyboardInterrupt:
    cliente.loop_stop()