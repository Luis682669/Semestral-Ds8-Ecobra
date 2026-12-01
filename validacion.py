import math
from proyecto import CAMPOS


def validar(d):
    """Devuelve el problema encontrado, o None si el mensaje es válido."""
    if not isinstance(d, dict):
        return "no es un objeto JSON"

    for c in CAMPOS:
        n = c["nombre"]
        if n not in d or d[n] is None:
            if c.get("obligatorio"):
                return "falta el campo %s" % n
            continue

        v = d[n]
        tipo = c["tipo"]

        if tipo == "texto":
            if not isinstance(v, str) or not v.strip():
                return "%s debe ser un texto no vacio" % n
        elif tipo == "entero":
            if isinstance(v, bool) or not isinstance(v, int):
                return "%s debe ser un entero" % n
        elif tipo == "real":
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                return "%s debe ser un numero" % n
            try:
                finito = math.isfinite(v)
            except OverflowError:
                finito = False
            if not finito:
                return "%s debe ser un numero finito" % n

        if "minimo" in c and v < c["minimo"]:
            return "%s es menor que %s" % (n, c["minimo"])
        if "maximo" in c and v > c["maximo"]:
            return "%s es mayor que %s" % (n, c["maximo"])
        if "permitidos" in c and v not in c["permitidos"]:
            return "%s debe ser uno de %s" % (n, c["permitidos"])

    return None


def validar_registro(datos):
    """
    Valida estructura, obligatoriedad, tipos estrictos (sin bool en numéricos),
    finitud (math.isfinite) y rangos/valores permitidos según proyecto.py.
    Retorna: (True, datos_normalizados) o (False, motivo_exacto).
    """
    problema = validar(datos)
    if problema is not None:
        return False, problema

    limpio = {}

    for regla in CAMPOS:
        nombre = regla["nombre"]
        if nombre not in datos or datos[nombre] is None:
            continue

        valor = datos[nombre]
        tipo = regla["tipo"]

        if tipo == "real":
            num = float(valor)
            limpio[nombre] = round(num, 2)

        elif tipo == "entero":
            limpio[nombre] = valor

        elif tipo == "texto":
            limpio[nombre] = valor.strip()

    return True, limpio