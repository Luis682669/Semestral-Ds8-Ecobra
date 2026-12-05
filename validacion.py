"""Validación estricta de mensajes según proyecto.py (TODO 7)."""
import math
from proyecto import CAMPOS


def validar(d):
    """Devuelve un texto con el problema, o None si el mensaje es válido."""
    if not isinstance(d, dict):
        return "no es un objeto JSON"

    for c in CAMPOS:
        nombre = c["nombre"]
        obligatorio = c.get("obligatorio", False)

        if nombre not in d or d[nombre] is None:
            if obligatorio:
                return "falta el campo %s" % nombre
            continue

        valor = d[nombre]
        tipo = c["tipo"]

        if tipo == "texto":
            if not isinstance(valor, str) or not valor.strip():
                return "el campo %s debe ser texto no vacio" % nombre
        elif tipo == "entero":
            if isinstance(valor, bool) or not isinstance(valor, int):
                return "el campo %s debe ser entero" % nombre
            if not math.isfinite(valor):
                return "el campo %s debe ser finito" % nombre
        elif tipo == "real":
            if isinstance(valor, bool) or not isinstance(valor, (int, float)):
                return "el campo %s debe ser numerico" % nombre
            if not math.isfinite(valor):
                return "el campo %s debe ser finito" % nombre

        if "minimo" in c and c["minimo"] is not None and valor < c["minimo"]:
            return "el campo %s es menor que el minimo (%s)" % (nombre, c["minimo"])
        if "maximo" in c and c["maximo"] is not None and valor > c["maximo"]:
            return "el campo %s supera el maximo (%s)" % (nombre, c["maximo"])
        if "permitidos" in c and c["permitidos"] and valor not in c["permitidos"]:
            return "el campo %s no esta en los valores permitidos %s" % (nombre, c["permitidos"])

    return None


def validar_registro(d):
    """Envoltorio que retorna (True, registro_limpio) o (False, mensaje_error)."""
    error = validar(d)
    if error is not None:
        return False, error

    limpio = {}
    for c in CAMPOS:
        nombre = c["nombre"]
        if nombre in d and d[nombre] is not None:
            valor = d[nombre]
            limpio[nombre] = valor.strip() if c["tipo"] == "texto" else valor
    return True, limpio