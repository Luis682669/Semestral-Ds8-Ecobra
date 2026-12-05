"""Simulador MQTT local del nodo EcoObra (para pruebas sin ESP32 físico)."""
import json
import random
import time
import paho.mqtt.client as mqtt
import proyecto

cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="simulador-g1")
if proyecto.MQTT_USER:
    cliente.username_pw_set(proyecto.MQTT_USER, proyecto.MQTT_PASS)

cliente.will_set(proyecto.TOPIC_ESTADO, "offline", qos=1, retain=True)
cliente.connect(proyecto.MQTT_BROKER, proyecto.MQTT_PORT)
cliente.loop_start()
cliente.publish(proyecto.TOPIC_ESTADO, "online", qos=1, retain=True)
print("[SIMULADOR] Conectado a %s:%d -> %s" % (proyecto.MQTT_BROKER, proyecto.MQTT_PORT, proyecto.TOPIC_TELEMETRIA))

try:
    while True:
        payload = {
            "polvo_pm10": round(random.uniform(25.0, 280.0), 1),
            "gas_voc": round(random.uniform(5.0, 150.0), 1),
            "ruido_db": round(random.uniform(45.0, 95.0), 1),
            "panico": 1 if random.random() < 0.1 else 0,
            "zona": proyecto.EJEMPLO["zona"],
        }
        texto = json.dumps(payload)
        cliente.publish(proyecto.TOPIC_TELEMETRIA, texto, qos=1)
        print("[SIMULADOR TX]", texto)
        time.sleep(3)
except KeyboardInterrupt:
    cliente.publish(proyecto.TOPIC_ESTADO, "offline", qos=1, retain=True)
    time.sleep(0.3)
    print("\n[SIMULADOR] Detenido (estado offline publicado).")
finally:
    cliente.loop_stop()
    cliente.disconnect()