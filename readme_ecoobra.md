# EcoObra IoT

Sistema de monitoreo ambiental y de seguridad para obras de construcción con
ESP32-S3, MicroPython, MQTT, Flask y MySQL.

## Plan de integración

1. `proyecto.py` define los metadatos, los cinco campos comunes y la
   configuración de MySQL, MQTT y API.
2. `validacion.py` centraliza estructura, campos obligatorios, tipos estrictos,
   finitud numérica, rangos y valores permitidos.
3. `db.py` crea `proyecto_ds8`, las tablas `registros` y `eventos`, restricciones
   e índice; las inserciones y consultas de valores son parametrizadas.
4. `ingestor.py` recibe telemetría y estado MQTT, audita mensajes inválidos y
   recupera conexiones MySQL.
5. `api.py` ofrece POST autenticado y consultas JSON. `panel.html` actualiza
   cada 3 segundos y renderiza los datos mediante `textContent`.
6. `main.py` envía lecturas con MQTT y HTTP de respaldo, anuncia su estado con
   LWT y guarda respaldo local tras tres fallos consecutivos.

## Campos de telemetría

| Campo | Tipo | Regla |
|---|---|---|
| `polvo_pm10` | real | obligatorio, 0–1000; principal para resúmenes |
| `gas_voc` | real | obligatorio, 0–1000 |
| `ruido_db` | real | obligatorio, 30–140 |
| `panico` | entero | obligatorio, 0 o 1 |
| `zona` | texto | obligatorio, no vacío |

## Instalación y configuración

Use Python 3.10+ y MySQL 8+ (o MariaDB con soporte para restricciones `CHECK`).
Instale las dependencias desde el directorio del proyecto:

```powershell
python -m pip install -r requirements.txt
```

Configure antes de iniciar el backend; no almacene contraseñas reales en el
repositorio:

```powershell
$env:ECOOBRA_DB_HOST = "127.0.0.1"
$env:ECOOBRA_DB_PORT = "3306"
$env:ECOOBRA_DB_USER = "root"
$env:ECOOBRA_DB_PASS = "su_clave_mysql"
$env:ECOOBRA_DB_NAME = "proyecto_ds8"
$env:ECOOBRA_MQTT_BROKER = "127.0.0.1"
$env:ECOOBRA_API_KEY = "una-clave-compartida"
```

La cuenta MySQL necesita permiso para crear la base y tablas. En el ESP32,
configure SSID/contraseña Wi-Fi, dirección del broker y API, y el mismo valor
de `ECOOBRA_API_KEY` en `API_KEY` de `main.py`. El MQ-135 debe conectarse con
divisor resistivo al pin configurado; la escala de gas es una lectura ADC
normalizada y requiere calibración para representar ppm reales.

## Ejecución

Inicie el ingestor MQTT y la API Flask en terminales separadas:

```powershell
python ingestor.py --grupo g1
python api.py
```

El topic esperado por defecto es `utp/ds8/g1/telemetria`; el topic de estado es
`utp/ds8/g1/estado`. La API y el panel se sirven en `http://localhost:5000/`.
Para una instalación directa por HTTP, establezca `MODO_SOLO_HTTP = True` en el
firmware. La validación y autenticación de la API son las mismas.

## API

- `POST /registros`: requiere `X-API-Key`; responde `201` con el ID, `400` ante
  telemetría inválida, `401` si la clave es incorrecta y `500` ante error MySQL.
- `GET /registros?n=10`: últimos 1–100 registros.
- `GET /registros/ultimo`: último registro o `404` cuando no hay datos.
- `GET /resumen`, `GET /horas`, `GET /salud`, `GET /proyecto`.
- `GET /eventos`: auditoría reciente (`ESTADO` y `DATO_RECHAZADO`).

## Firmware y tolerancia a fallos

El firmware lee PMS5003, MQ-135, KY-038 y el botón táctil, usando los nombres
del modelo central. Publica el Last Will `offline` y estado `online`; usa QoS 1
para telemetría MQTT. HTTP acepta únicamente `200`/`201` como envío exitoso y
cierra la respuesta en `finally`. Si MQTT y HTTP fallan, se incrementa el
contador; al tercer fallo se activa la alerta local y se anexa la lectura a
`respaldo_local.csv`.

`backend_ecoobra.py`, `index.html` y `app.js` corresponden al backend/dashboard
anterior (PostgreSQL y esquema de telemetría distinto). La integración actual
se ejecuta con `ingestor.py`, `api.py` y `panel.html`.
