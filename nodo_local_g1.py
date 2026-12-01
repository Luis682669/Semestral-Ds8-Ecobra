import json
import random
import time
import paho.mqtt.client as mqtt
from proyecto import (
    EJEMPLO,
    MQTT_BROKER,
    MQTT_PASS,
    MQTT_PORT,
    MQTT_USER,
    TOPIC_ESTADO,
    TOPIC_TELEMETRIA,
)

ZONA_DEFECTO = EJEMPLO.get("zona", "Frente_A")

cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="simulador_ecoobra_g1")
if MQTT_USER:
    cliente.username_pw_set(MQTT_USER, MQTT_PASS)
cliente.will_set(TOPIC_ESTADO, "offline", qos=1, retain=True)

cliente.connect(MQTT_BROKER, MQTT_PORT, keepalive=15)
cliente.loop_start()
cliente.publish(TOPIC_ESTADO, "online", qos=1, retain=True)

try:
    while True:
        payload = json.dumps({
            "polvo_pm10": round(random.uniform(25.0, 280.0), 2),
            "gas_voc": round(random.uniform(15.0, 120.0), 2),
            "ruido_db": round(random.uniform(48.0, 92.0), 2),
            "panico": 0,
            "zona": ZONA_DEFECTO
        })
        cliente.publish(TOPIC_TELEMETRIA, payload, qos=1)
        print("[SIMULADOR TX]", payload)
        time.sleep(3.0)
except KeyboardInterrupt:
    cliente.publish(TOPIC_ESTADO, "offline", qos=1, retain=True)
    cliente.loop_stop()
    cliente.disconnect()