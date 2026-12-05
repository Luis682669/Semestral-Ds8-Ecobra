# 🌿 EcoObra IoT — Guía Rápida de Despliegue

Sistema de monitoreo ambiental para obras (Polvo PM10, Gas VOC, Ruido y Botón de Pánico) basado en **ESP32-S3 (MicroPython)**, **MQTT**, **Flask REST API**, **MySQL** y panel web en tiempo real.

---

## 🛠️ 1. Requisitos Previos e Instalación Rápida

### Herramientas necesarias
* **Python 3.10+** (con `pip` y `venv`).
* **MySQL Server 8.0+** en ejecución (servicio activo en el puerto `3306`).
* **Broker MQTT** (ej. Mosquitto en el puerto `[PUERTO_MQTT]`, por defecto `1883`).
* **Thonny IDE** (solo para el Modo 3 con ESP32-S3 físico).
* **Wokwi** (web o extensión de VS Code, solo para el Modo 1).

### Instalación en un solo bloque (Windows PowerShell)
Ejecuta esto una sola vez en la raíz del proyecto para crear el entorno virtual, instalar dependencias y verificar las tablas en MySQL:

```bash
pip install -r requirements.txt; $env:ECOOBRA_DB_PASS="07280408luis"; python db.py
```

> **Resultado esperado:** `[DB] Esquema MySQL 'proyecto_ds8' verificado correctamente.`

*(En Linux/macOS sustituye la activación por `source .venv/bin/activate` y la variable por `export ECOOBRA_DB_PASS="07280408luis"`).*

---

## 🚀 2. Guía de Ejecución (3 Modos)

### Modo 1: 🌐 Simulación en Wokwi
Ideal para probar la lógica de sensores, alertas LED y envíos HTTP sin hardware físico.

1. Abre tu proyecto en Wokwi y verifica que contiene **`diagram.json`**, **`red.py`** y **`main_wokwi.py`** (guardado como `main.py` dentro de Wokwi).
2. En `main.py` (Wokwi), verifica las constantes de conexión:
   ```python
   URL = "[https://httpbin.org/post](https://httpbin.org/post)"  
   API_KEY = "clave-curso"           # Por defecto: clave-curso
   ```
3. *(Opcional, si envías a tu backend)* Inicia **`api.py`** en tu PC en el puerto `5000` (por defecto `5000`).
4. Presiona **Start Simulation (Play)** en Wokwi, mueve los potenciómetros y pulsa el botón de pánico.
   * **Obtienes:** respuestas `HTTP 200/201` en el monitor serial, LED de estado encendido en verde/rojo y pantalla OLED actualizada cada 10 s.

---

### Modo 2: 💻 Nodo Local (Sin Hardware ni Wokwi)
Ejecuta todo el ecosistema (API + Panel + Ingestor MQTT + Simulador) directamente en tu PC. Abre **3 terminales** con el entorno `.venv` activo (o usa el script de la Sección 3):

1. **Terminal 1 — API REST y Panel Web:**
   ```bash
   $env:ECOOBRA_DB_PASS="[TU_CLAVE_MYSQL]"; $env:API_KEY="[TU_API_KEY]"; python api.py
   ```
   * **Obtienes:** servidor activo y dashboard disponible en `http://127.0.0.1:[PUERTO_API]/`.

2. **Terminal 2 — Ingestor MQTT hacia MySQL:**
   ```bash
   $env:ECOOBRA_DB_PASS="[TU_CLAVE_MYSQL]"; python ingestor.py --grupo g1 --broker 127.0.0.1
   ```
   * **Obtienes:** `Conectado al broker; escuchando utp/ds8/g1/ecoobra`.

3. **Terminal 3 — Simulador de Telemetría Local:**
   ```bash
   python nodo_local_g1.py
   ```
   * **Obtienes:** publicaciones `[SIMULADOR TX]` cada 3 s, filas guardadas en MySQL y gráficas animadas en tiempo real en `panel.html`.

---

### Modo 3: 🔌 Hardware Físico con Thonny (ESP32-S3)

#### Pines activos de referencia
| Módulo | Señal | Alimentación |
| :--- | :--- | :--- |
| **PMS5003 (Polvo PM10)** | `RXD → GPIO 17` / `TXD → GPIO 18` | `5V` y `GND` |
| **KY-038 (Ruido)** | `AO → GPIO 7` | `3V3` y `GND` |
| **TTP223B (Pánico)** | `SIG → GPIO 15` | `3V3` y `GND` |
| **Aro LED NeoPixel** | `DI/DIN → GPIO 4` | `5V` y `GND` |

#### Pasos rápidos de arranque
1. Obtén la IP local de tu PC en tu red Wi-Fi 2.4 GHz:
   ```bash
   ipconfig | findstr IPv4
   ```
2. Arranca **`api.py`** e **`ingestor.py`** en tu PC (pasos 1 y 2 del Modo 2).
3. Conecta la **ESP32-S3** por USB, abre **Thonny** y selecciona el intérprete **MicroPython (ESP32)** en `[PUERTO_COM]`.
4. Guarda **`boot.py`** y **`main.py`** dentro del microcontrolador y edita las líneas de red en `main.py`:
   ```python
   WIFI_SSID   = "[TU_WIFI_2.4G]"
   WIFI_PASS   = "[TU_CLAVE_WIFI]"
   MQTT_BROKER = "[TU_IPV4_LOCAL]"
   API_URL     = "http://[TU_IPV4_LOCAL]:[PUERTO_API]/registros"
   API_KEY     = "[TU_API_KEY]"
   ```
5. Guarda (`Ctrl + S`) y presiona **F5** en Thonny.
   * **Obtienes:** `[WIFI] Conectado` → `[MQTT OK]` cada 3 s, aro LED en verde (rojo al tocar el botón de pánico) y datos reales en `http://127.0.0.1:[PUERTO_API]/`.

---

## ⚡ 3. Automatización (Cero Comandos Largos)

Crea un archivo llamado **`iniciar_ecoobra.bat`** en la raíz del proyecto (junto a `api.py`), rellena `[TU_CLAVE_MYSQL]` y haz **doble clic** cada vez que quieras trabajar:

```bat
@echo off
chcp 65001 >nul
title EcoObra IoT - Lanzador Rapido

:: === CONFIGURACION (Edita una sola vez) ===
set "ECOOBRA_DB_PASS=[TU_CLAVE_MYSQL]"
set "API_KEY=clave-curso"
set "PUERTO_API=5000"
set "PY=.venv\Scripts\python.exe"

if not exist "%PY%" (
    echo [ERROR] No se encontro .venv. Ejecuta primero la instalacion de la Seccion 1.
    pause
    exit /b 1
)

cls
echo ==================================================
echo        ECOOBRA IoT - MENU DE ARRANQUE RAPIDO
echo ==================================================
echo  [1] Modo Hardware / Wokwi (API + Ingestor + Panel)
echo  [2] Modo Local Completo   (API + Ingestor + Simulador + Panel)
echo  [3] Ejecutar Pruebas API  (verificar_api.py)
echo ==================================================
set /p OPCION="Elige una opcion (1-3): "

if "%OPCION%"=="1" goto MODO_BASE
if "%OPCION%"=="2" goto MODO_LOCAL
if "%OPCION%"=="3" goto PRUEBAS
exit /b 0

:MODO_BASE
start "EcoObra - API Flask" cmd /k "%PY% api.py"
timeout /t 2 >nul
start "EcoObra - Ingestor MQTT" cmd /k "%PY% ingestor.py --grupo g1 --broker 127.0.0.1"
start "" "[http://127.0.0.1](http://127.0.0.1):%PUERTO_API%/"
exit /b 0

:MODO_LOCAL
start "EcoObra - API Flask" cmd /k "%PY% api.py"
timeout /t 2 >nul
start "EcoObra - Ingestor MQTT" cmd /k "%PY% ingestor.py --grupo g1 --broker 127.0.0.1"
timeout /t 1 >nul
start "EcoObra - Nodo Simulado" cmd /k "%PY% nodo_local_g1.py"
start "" "[http://127.0.0.1](http://127.0.0.1):%PUERTO_API%/"
exit /b 0

:PRUEBAS
"%PY%" verificar_api.py
pause
exit /b 0
```

---

## 🩺 4. Pruebas Rápidas de la API (Health Check)

Con `api.py` encendido, ejecuta estas pruebas para confirmar que el sistema responde correctamente. *(En Windows PowerShell usa `curl.exe` en lugar de `curl`).*

### 1. Verificar salud del servidor y conexión MySQL
```bash
curl.exe -s [http://127.0.0.1](http://127.0.0.1):[5000]/salud
```
**Respuesta esperada:**
```json
{"bd":"mysql","estado":"ok","registros":22}
```

### 2. Enviar una lectura simulada (`POST /registros`)
```bash
curl.exe -X POST [http://127.0.0.1](http://127.0.0.1):[5000]/registros ^
  -H "Content-Type: application/json" ^
  -H "X-API-Key: [TU_API_KEY]" ^
  -d "{\"polvo_pm10\":48.5,\"gas_voc\":22.0,\"ruido_db\":64.5,\"panico\":0,\"zona\":\"Frente_A\"}"
```
**Respuesta esperada (`HTTP 201`):**
```json
{"id":23}
```

### 3. Consultar la última lectura y estadísticas
```bash
curl.exe -s [http://127.0.0.1](http://127.0.0.1):[5000]/registros/ultimo
curl.exe -s [http://127.0.0.1](http://127.0.0.1):[5000]/resumen
```

### 4. Suite automatizada completa (17 comprobaciones)
```bash
python verificar_api.py
```
> **Para Thunder Client / Postman:** crea un `POST` a `http://127.0.0.1:[5000]/registros`, agrega el header `X-API-Key: [TU_API_KEY]` y pega en el Body (`JSON`) el objeto del paso 2.

---

## 🔧 5. Solución de Problemas Comunes (Troubleshooting)

| Error / Síntoma | Causa más probable | Solución directa |
| :--- | :--- | :--- |
| **`Address already in use` / Puerto `[PUERTO_API]` ocupado** | Ya existe otra instancia de `api.py` (o Mosquitto en `1883`) corriendo en segundo plano. | Ejecuta `netstat -ano \| findstr :5000` para obtener el PID y ciérralo con `taskkill /PID [PID] /F` (o cambia `API_PORT` en `proyecto.py`). |
| **ESP32 no conecta a Wi-Fi o arroja `OSError` / timeout MQTT** | Red de 5 GHz (ESP32 solo usa 2.4 GHz), IP local desactualizada o Firewall de Windows bloqueando puertos. | Conecta ambos a Wi-Fi **2.4 GHz**, actualiza `[TU_IPV4_LOCAL]` en `main.py` con `ipconfig` y permite tráfico entrante TCP en los puertos **`1883`** y **`5000`** en el Firewall de Windows. |
| **`ModuleNotFoundError` o `Access denied for user 'root'`** | Terminal sin entorno `.venv` activado, contraseña de MySQL vacía o servicio MySQL detenido. | Activa el entorno (`.\.venv\Scripts\Activate.ps1`), corre `pip install -r requirements.txt`, inicia el servicio MySQL y define `$env:ECOOBRA_DB_PASS="[TU_CLAVE_MYSQL]"`. |