"""Dispositivo EcoObra IoT en Wokwi (Parte H: TODO 15 y TODO 16)."""
from machine import Pin, ADC, I2C, PWM
from time import sleep, sleep_ms, ticks_ms, ticks_diff
from red import conectar_wifi

try:
    import urequests as requests
except ImportError:
    import requests

try:
    import ssd1306
except ImportError:
    ssd1306 = None

URL = "https://httpbin.org/post"
API_KEY = "clave-curso"
INTERVALO = 10000

pot_polvo = ADC(Pin(34))
pot_polvo.atten(ADC.ATTN_11DB)

pot_gas = ADC(Pin(35))
pot_gas.atten(ADC.ATTN_11DB)

led_envio = Pin(2, Pin.OUT)
led_envio.value(0)

btn_panico = Pin(4, Pin.IN, Pin.PULL_UP)
buzzer = PWM(Pin(5), freq=1000, duty=0)

oled = None
if ssd1306 is not None:
    try:
        i2c = I2C(0, scl=Pin(22), sda=Pin(21), freq=400000)
        oled = ssd1306.SSD1306_I2C(128, 64, i2c)
    except Exception as e:
        print("OLED no disponible:", e)
        oled = None

panico_estado = 0
ultimo_toque_ms = 0
fallos = 0


def _irq_panico(pin):
    global panico_estado, ultimo_toque_ms
    ahora = ticks_ms()
    if ticks_diff(ahora, ultimo_toque_ms) > 350:
        panico_estado = 0 if panico_estado == 1 else 1
        ultimo_toque_ms = ahora
        print("[PANICO] Estado:", panico_estado)


btn_panico.irq(trigger=Pin.IRQ_FALLING, handler=_irq_panico)


def pitido_alerta(duracion_ms=200):
    buzzer.duty(512)
    sleep_ms(duracion_ms)
    buzzer.duty(0)


def actualizar_oled(cuerpo, estado_txt):
    if oled is None:
        return
    try:
        oled.fill(0)
        oled.text("EcoObra IoT", 0, 0)
        oled.text("PM10: %.1f" % cuerpo["polvo_pm10"], 0, 14)
        oled.text("Gas : %.1f" % cuerpo["gas_voc"], 0, 26)
        oled.text("Ruido: %.1f dB" % cuerpo["ruido_db"], 0, 38)
        oled.text("Pan:%d %s" % (cuerpo["panico"], estado_txt), 0, 52)
        oled.show()
    except Exception:
        pass


def armar_cuerpo():
    polvo_pm10 = round((pot_polvo.read() / 4095.0) * 1000.0, 1)
    gas_voc = round((pot_gas.read() / 4095.0) * 1000.0, 1)
    ruido_db = round(45.0 + (polvo_pm10 / 1000.0) * 55.0, 1)
    return {
        "polvo_pm10": polvo_pm10,
        "gas_voc": gas_voc,
        "ruido_db": ruido_db,
        "panico": int(panico_estado),
        "zona": "Frente_A",
    }


def enviar(cuerpo):
    """TODO 15: POST con X-API-Key, captura OSError y cierra siempre la respuesta."""
    resp = None
    try:
        resp = requests.post(URL, json=cuerpo, headers={"X-API-Key": API_KEY})
        print("HTTP", resp.status_code)
        return resp.status_code in (200, 201)
    except OSError as e:
        print("Error de red:", e)
        return False
    finally:
        if resp is not None:
            resp.close()


if not conectar_wifi():
    print("Sin Wi-Fi: reinicia la simulacion")
else:
    ultimo = ticks_ms() - INTERVALO
    while True:
        if ticks_diff(ticks_ms(), ultimo) >= INTERVALO:
            ultimo = ticks_ms()
            cuerpo = armar_cuerpo()
            print("Enviando", cuerpo)

            # TODO 16: encender LED solo si ok; contar fallos seguidos y avisar al llegar a 3
            ok = enviar(cuerpo)
            led_envio.value(1 if ok else 0)

            if ok:
                fallos = 0
                actualizar_oled(cuerpo, "HTTP OK")
            else:
                fallos += 1
                actualizar_oled(cuerpo, "ERR #%d" % fallos)
                if fallos >= 3:
                    print("AVISO: %d fallos seguidos de envio" % fallos)
                    pitido_alerta()
        sleep(0.1)