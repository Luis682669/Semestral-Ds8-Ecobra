import gc
import network

gc.collect()
wlan = network.WLAN(network.STA_IF)
wlan.active(True)
print("[BOOT] ESP32-S3 EcoObra inicializado. RAM libre:", gc.mem_free(), "bytes")