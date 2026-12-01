import binascii
import gc
import json
import struct
import time
import machine
import network
from neopixel import NeoPixel

try:
    from umqtt.simple import MQTTClient
except ImportError:
    MQTTClient = None

try:
    import urequests
except ImportError:
    urequests = None

try:
    from st7735 import ST7735
except ImportError:
    ST7735 = None

# ==========================================================
# 1. CONFIGURACIÓN DE RED, MQTT Y API REST (EDITAR EN PLACA)
# ==========================================================
WIFI_SSID = "NOMBRE_REAL_DE_TU_WIFI_2.4G"
WIFI_PASS = "CLAVE_REAL_DE_TU_WIFI"

# En casa usa tu IPv4 de Windows (ej. 10.121.172.188 en hotspot)
# En salón: MQTT_BROKER = "10.112.177.38", USER = b"g1", PASS = b"123g1"
MQTT_BROKER      = "10.121.172.188"
MQTT_PORT        = 1883
MQTT_USER        = None
MQTT_PASS        = None
TOPIC_TELEMETRIA = b"utp/ds8/g1/telemetria"
TOPIC_ESTADO     = b"utp/ds8/g1/estado"

API_URL          = "http://10.121.172.188:5000/registros"
API_KEY          = "CONFIGURAR_ECOOBRA_API_KEY"  # Mismo valor que ECOOBRA_API_KEY en el backend
MODO_SOLO_HTTP   = False     # True: directo a POST /registros | False: MQTT + respaldo HTTP

ZONA_OBRA        = "Frente_A"
INTERVALO_MS     = 3000
MAX_FALLOS_SEG   = 3
ARCHIVO_RESPALDO = "respaldo_local.csv"

# ==========================================================
# 2. MAPA DE PINES (COLUMNA J — ESP32-S3-N16R8)
# ==========================================================
USAR_MQ135  = False   # Cambia a True cuando conectes el MQ-135 con divisor resistivo en PIN_GAS
USAR_TFT    = False   # Cambia a True cuando conectes la pantalla ST7735

PIN_ARO_LED = 5       # Aro de 24 LEDs WS2812B (DIN)
NUM_LEDS    = 24
BRILLO      = 25      # Límite seguro para puerto USB
PIN_GAS     = 6       # MQ-135 AO vía divisor resistivo
PIN_RUIDO   = 7       # KY-038 AO (ADC1)
PIN_PANICO  = 15      # TTP223B SIG
PIN_PMS_TX  = 17      # UART1 TX -> RXD del PMS5003
PIN_PMS_RX  = 18      # UART1 RX <- TXD del PMS5003

# ==========================================================
# 3. INICIALIZACIÓN DE HARDWARE
# ==========================================================
adc_gas = None
if USAR_MQ135:
    adc_gas = machine.ADC(machine.Pin(PIN_GAS))
    adc_gas.atten(machine.ADC.ATTN_11DB)

adc_ruido = machine.ADC(machine.Pin(PIN_RUIDO))
adc_ruido.atten(machine.ADC.ATTN_11DB)

boton_panico = machine.Pin(PIN_PANICO, machine.Pin.IN, machine.Pin.PULL_DOWN)

# En MicroPython para ESP32-S3, tx y rx deben ser enteros (no machine.Pin)
try:
    uart_pms = machine.UART(1, baudrate=9600, tx=PIN_PMS_TX, rx=PIN_PMS_RX, timeout=50)
except Exception as e:
    print("[PMS5003] Error iniciando UART:", e)
    uart_pms = None

tft = None
if USAR_TFT and ST7735:
    try:
        spi = machine.SoftSPI(
            baudrate=20000000, polarity=0, phase=0,
            sck=machine.Pin(12), mosi=machine.Pin(11), miso=machine.Pin(13)
        )
        tft = ST7735(spi, cs=machine.Pin(10), dc=machine.Pin(9), rst=machine.Pin(8))
        tft.fill(0x0000)
    except Exception as e:
        print("[TFT] Error iniciando pantalla:", e)
        tft = None

aro = NeoPixel(machine.Pin(PIN_ARO_LED), NUM_LEDS)
leds_internos = []
for pin_rgb in (48, 38):
    try:
        leds_internos.append(NeoPixel(machine.Pin(pin_rgb), 1))
    except Exception:
        pass


def indicador_led(r, g, b):
    for i in range(NUM_LEDS):
        aro[i] = (r, g, b)
    try:
        aro.write()
    except Exception:
        pass
    for np in leds_internos:
        try:
            np[0] = (r, g, b)
            np.write()
        except Exception:
            pass


# --- INTERRUPCIÓN BOTÓN TÁCTIL DE PÁNICO (0 / 1) ---
panico_estado = 0
ultimo_toque_ms = 0

def _irq_panico(pin):
    global panico_estado, ultimo_toque_ms
    ahora = time.ticks_ms()
    if time.ticks_diff(ahora, ultimo_toque_ms) > 450:
        panico_estado = 0 if panico_estado == 1 else 1
        ultimo_toque_ms = ahora
        print("[PANICO] Estado:", panico_estado)

boton_panico.irq(trigger=machine.Pin.IRQ_RISING, handler=_irq_panico)

# ==========================================================
# 4. LECTURA DE SENSORES REALES
# ==========================================================
polvo_pm10_actual = 0.0

def actualizar_pms5003():
    global polvo_pm10_actual
    if not uart_pms or uart_pms.any() < 32:
        return
    datos = uart_pms.read()
    if not datos or len(datos) < 32:
        return
    idx = datos.rfind(b"\x42\x4d")
    if idx != -1 and len(datos) >= idx + 32:
        trama = datos[idx:idx + 32]
        if sum(trama[0:30]) == ((trama[30] << 8) | trama[31]):
            _, _, pm10 = struct.unpack(">HHH", trama[10:16])
            polvo_pm10_actual = round(min(1000.0, max(0.0, float(pm10))), 2)


def leer_gas_voc():
    if not USAR_MQ135 or adc_gas is None:
        return 0.0
    acum = 0
    for _ in range(10):
        acum += adc_gas.read_u16()
        time.sleep_ms(2)
    return round(min(1000.0, max(0.0, ((acum / 10.0) / 65535.0) * 1000.0)), 2)


def leer_ruido_db():
    v_min, v_max = 65535, 0
    t0 = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < 40:
        v = adc_ruido.read_u16()
        if v < v_min:
            v_min = v
        if v > v_max:
            v_max = v
    db = 42.0 + ((v_max - v_min) / 22000.0) * 70.0
    return round(min(140.0, max(30.0, db)), 2)


# ==========================================================
# 5. CONECTIVIDAD, TOLERANCIA A FALLOS Y RESPALDO LOCAL
# ==========================================================
wlan = network.WLAN(network.STA_IF)
wlan.active(True)
cliente_mqtt = None
mqtt_conectado = False
fallos_consecutivos = 0


def asegurar_wifi():
    if wlan.isconnected():
        return True
    print("[WIFI] Conectando a '{}'...".format(WIFI_SSID))
    try:
        wlan.connect(WIFI_SSID, WIFI_PASS)
    except OSError:
        pass
    t0 = time.ticks_ms()
    while not wlan.isconnected() and time.ticks_diff(time.ticks_ms(), t0) < 6000:
        time.sleep_ms(200)
    if wlan.isconnected():
        print("[WIFI] Conectado. IP:", wlan.ifconfig()[0])
        return True
    print("[WIFI] Sin conexión.")
    return False


def conectar_mqtt():
    global cliente_mqtt, mqtt_conectado
    if MQTTClient is None or not wlan.isconnected():
        mqtt_conectado = False
        return False
    try:
        uid = binascii.hexlify(machine.unique_id()).decode("utf-8")
        cli = MQTTClient(
            "ecoobra_g1_" + uid, MQTT_BROKER, port=MQTT_PORT,
            user=MQTT_USER, password=MQTT_PASS, keepalive=15
        )
        cli.set_last_will(TOPIC_ESTADO, b"offline", retain=True, qos=1)
        cli.connect()
        cli.publish(TOPIC_ESTADO, b"online", retain=True, qos=1)
        cliente_mqtt = cli
        mqtt_conectado = True
        print("[MQTT] Conectado a {}:{}".format(MQTT_BROKER, MQTT_PORT))
        return True
    except OSError as e:
        print("[MQTT] Fallo conectando:", e)
        mqtt_conectado = False
        return False


def enviar_mqtt(payload_str):
    global mqtt_conectado
    if not mqtt_conectado and not conectar_mqtt():
        return False
    try:
        cliente_mqtt.publish(TOPIC_TELEMETRIA, payload_str.encode("utf-8"), qos=1)
        print("[MQTT OK]", payload_str)
        return True
    except OSError as e:
        print("[MQTT OSError]", e)
        mqtt_conectado = False
        try:
            if cliente_mqtt is not None:
                cliente_mqtt.disconnect()
        except OSError:
            pass
        return False


def enviar_http_post(payload_str):
    """Envía telemetría vía HTTP POST con X-API-Key cerrando siempre el socket en finally."""
    if urequests is None:
        print("[HTTP] Falta instalar micropython-urequests.")
        return False
    resp = None
    try:
        headers = {
            "Content-Type": "application/json",
            "X-API-Key": API_KEY
        }
        resp = urequests.post(API_URL, headers=headers, data=payload_str)
        status = resp.status_code
        print("[HTTP POST] Respuesta HTTP", status)
        return status in (200, 201)
    except OSError as e:
        print("[HTTP OSError]", e)
        return False
    finally:
        if resp is not None:
            try:
                resp.close()
            except OSError:
                pass
        gc.collect()


def guardar_respaldo_local(lectura):
    try:
        with open(ARCHIVO_RESPALDO, "a") as f:
            linea = "{},{},{},{},{},{}\n".format(
                time.time(),
                lectura["polvo_pm10"],
                lectura["gas_voc"],
                lectura["ruido_db"],
                lectura["panico"],
                lectura["zona"]
            )
            f.write(linea)
        print("[RESPALDO LOCAL] Guardado en", ARCHIVO_RESPALDO)
    except OSError as e:
        print("[RESPALDO LOCAL] Error de escritura:", e)


# --- BUCLE PRINCIPAL ---
print("[SISTEMA] Iniciando nodo EcoObra ESP32-S3...")
indicador_led(0, 0, 0)
asegurar_wifi()
if not MODO_SOLO_HTTP:
    conectar_mqtt()

ultimo_envio = 0

while True:
    actualizar_pms5003()
    ahora = time.ticks_ms()

    if time.ticks_diff(ahora, ultimo_envio) >= INTERVALO_MS:
        ultimo_envio = ahora

        lectura = {
            "polvo_pm10": polvo_pm10_actual,
            "gas_voc": leer_gas_voc(),
            "ruido_db": leer_ruido_db(),
            "panico": int(panico_estado),
            "zona": ZONA_OBRA
        }
        payload_str = json.dumps(lectura)
        envio_exitoso = False

        if asegurar_wifi():
            if MODO_SOLO_HTTP:
                envio_exitoso = enviar_http_post(payload_str)
            else:
                envio_exitoso = enviar_mqtt(payload_str)
                if not envio_exitoso:
                    print("[RED] MQTT no respondió; ejecutando respaldo HTTP POST...")
                    envio_exitoso = enviar_http_post(payload_str)

        if envio_exitoso:
            fallos_consecutivos = 0
            if panico_estado == 1:
                indicador_led(BRILLO, 0, 0)
                if tft:
                    tft.fill(0xF800)
            else:
                indicador_led(0, BRILLO, 0)
                if tft:
                    tft.fill(0x03E0)
        else:
            fallos_consecutivos += 1
            print("[FALLO RED] Consecutivos: {}/{}".format(fallos_consecutivos, MAX_FALLOS_SEG))
            if fallos_consecutivos >= MAX_FALLOS_SEG:
                indicador_led(BRILLO, int(BRILLO * 0.45), 0)
                if tft:
                    tft.fill(0xFD20)
                guardar_respaldo_local(lectura)
            else:
                indicador_led(0, 0, 0)

    time.sleep_ms(100)