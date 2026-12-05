"""Persistencia MySQL para telemetría y auditoría de EcoObra (TODO 1 a 6)."""
import csv
import re
import threading
from datetime import datetime, timezone

import mysql.connector

import proyecto
from proyecto import CAMPOS, TABLA, CAMPO_PRINCIPAL


TIPOS_SQL = {"entero": "INT", "real": "DOUBLE", "texto": "VARCHAR(255)"}
COLUMNAS = [campo["nombre"] for campo in CAMPOS]
Error = mysql.connector.Error

_ESQUEMAS_INICIALIZADOS = set()
_LOCK_ESQUEMA = threading.Lock()


def _identificador(valor):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", valor):
        raise ValueError("Identificador SQL no valido: %r" % valor)
    return "`%s`" % valor


def literal(valor):
    """Valor fijo de proyecto.py (nunca de un usuario) escrito en una restricción CHECK."""
    if isinstance(valor, str):
        return "'" + valor.replace("'", "''") + "'"
    return str(valor)


def definicion_columna(campo):
    """TODO 1: Genera una columna SQL con NOT NULL y CHECK a partir de proyecto.py."""
    nombre = campo["nombre"]
    partes = [_identificador(nombre), TIPOS_SQL[campo["tipo"]]]
    if campo.get("obligatorio"):
        partes.append("NOT NULL")

    condiciones = []
    tiene_min = campo.get("minimo") is not None
    tiene_max = campo.get("maximo") is not None
    if tiene_min and tiene_max:
        condiciones.append(
            "%s BETWEEN %s AND %s"
            % (_identificador(nombre), campo["minimo"], campo["maximo"])
        )
    elif tiene_min:
        condiciones.append("%s >= %s" % (_identificador(nombre), campo["minimo"]))
    elif tiene_max:
        condiciones.append("%s <= %s" % (_identificador(nombre), campo["maximo"]))

    if campo.get("permitidos"):
        valores = ", ".join(literal(valor) for valor in campo["permitidos"])
        condiciones.append("%s IN (%s)" % (_identificador(nombre), valores))

    if condiciones:
        partes.append("CHECK (%s)" % " AND ".join(condiciones))

    return " ".join(partes)


def _sentencias_esquema():
    columnas = [
        "`id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY",
        "`fecha` VARCHAR(25) NOT NULL",
    ]
    columnas.extend(definicion_columna(campo) for campo in CAMPOS)
    columnas.append("KEY `idx_%s_fecha` (`fecha`)" % TABLA)
    return (
        "CREATE TABLE IF NOT EXISTS %s (\n  %s\n) "
        "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
        % (_identificador(TABLA), ",\n  ".join(columnas)),
        "CREATE TABLE IF NOT EXISTS `eventos` (\n"
        "  `id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,\n"
        "  `fecha` VARCHAR(25) NOT NULL,\n"
        "  `tipo` VARCHAR(32) NOT NULL,\n"
        "  `detalle` TEXT NOT NULL,\n"
        "  KEY `idx_eventos_fecha` (`fecha`)\n"
        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4",
    )


def esquema():
    """Devuelve el DDL completo como un único texto SQL."""
    return ";\n".join(_sentencias_esquema()) + ";\n"


def ahora():
    """Fecha y hora UTC en formato ISO 8601 (ej. 2026-12-04T18:30:05Z)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _crear_esquema(con):
    with con.cursor() as cursor:
        for sentencia in _sentencias_esquema():
            cursor.execute(sentencia)
    con.commit()


def conectar(database=None):
    """Conecta a MySQL, crea la base si no existe y asegura tablas e índices."""
    nombre_bd = database or proyecto.DB_CONFIG["database"]
    if isinstance(nombre_bd, str) and (
        nombre_bd.endswith(".db") or "/" in nombre_bd or "\\" in nombre_bd
    ):
        nombre_bd = proyecto.DB_CONFIG["database"]

    _identificador(nombre_bd)
    configuracion = dict(proyecto.DB_CONFIG)
    configuracion.pop("database", None)
    configuracion.pop("charset", None)
    configuracion["charset"] = "utf8mb4"

    with _LOCK_ESQUEMA:
        if nombre_bd not in _ESQUEMAS_INICIALIZADOS:
            con = mysql.connector.connect(**configuracion)
            try:
                with con.cursor() as cursor:
                    cursor.execute(
                        "CREATE DATABASE IF NOT EXISTS %s "
                        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                        % _identificador(nombre_bd)
                    )
                con.commit()
            finally:
                con.close()

            configuracion["database"] = nombre_bd
            con = mysql.connector.connect(**configuracion)
            try:
                _crear_esquema(con)
                _ESQUEMAS_INICIALIZADOS.add(nombre_bd)
            except Exception:
                con.close()
                raise
        else:
            configuracion["database"] = nombre_bd
            con = mysql.connector.connect(**configuracion)
    return con


def insertar(con, datos):
    """TODO 2: Inserta telemetría validada con parámetros %s y devuelve el id generado."""
    columnas = ["fecha"] + COLUMNAS
    sql = "INSERT INTO %s (%s) VALUES (%s)" % (
        _identificador(TABLA),
        ", ".join(_identificador(nombre) for nombre in columnas),
        ", ".join(["%s"] * len(columnas)),
    )
    valores = [ahora()] + [datos.get(nombre) for nombre in COLUMNAS]
    with con.cursor() as cursor:
        cursor.execute(sql, valores)
        id_nuevo = cursor.lastrowid
    con.commit()
    return id_nuevo


def registrar_evento(con, tipo, detalle=""):
    """Registra eventos de auditoría ('ESTADO' o 'DATO_RECHAZADO')."""
    with con.cursor() as cursor:
        cursor.execute(
            "INSERT INTO `eventos` (`fecha`, `tipo`, `detalle`) VALUES (%s, %s, %s)",
            (ahora(), tipo, str(detalle)[:1000]),
        )
    con.commit()


def ultimos(con, n=10):
    """TODO 3: Últimos n registros ordenados del más reciente al más antiguo."""
    sql = "SELECT * FROM %s ORDER BY `id` DESC LIMIT %%s" % _identificador(TABLA)
    with con.cursor(dictionary=True) as cursor:
        cursor.execute(sql, (int(n),))
        return cursor.fetchall()


def ultimo(con):
    """Devuelve el registro más reciente o None si la tabla está vacía."""
    filas = ultimos(con, 1)
    return filas[0] if filas else None


def promedio_por_hora(con):
    """TODO 4: Promedio del campo principal (1 decimal) y cantidad n agrupados por hora."""
    sql = (
        "SELECT SUBSTR(`fecha`, 1, 13) AS `hora`, "
        "ROUND(AVG(%s), 1) AS `promedio`, COUNT(*) AS `n` "
        "FROM %s GROUP BY SUBSTR(`fecha`, 1, 13) "
        "ORDER BY SUBSTR(`fecha`, 1, 13)"
        % (_identificador(CAMPO_PRINCIPAL), _identificador(TABLA))
    )
    with con.cursor(dictionary=True) as cursor:
        cursor.execute(sql)
        return cursor.fetchall()


def resumen(con):
    """TODO 5: Total, mínimo, máximo y promedio (1 decimal) del campo principal."""
    campo = _identificador(CAMPO_PRINCIPAL)
    sql = (
        "SELECT COUNT(*) AS `total`, MIN(%s) AS `minimo`, "
        "MAX(%s) AS `maximo`, ROUND(AVG(%s), 1) AS `promedio` "
        "FROM %s"
        % (campo, campo, campo, _identificador(TABLA))
    )
    with con.cursor(dictionary=True) as cursor:
        cursor.execute(sql)
        return cursor.fetchone()


def listar_eventos(con, n=15):
    """Devuelve los últimos n eventos de auditoría."""
    with con.cursor(dictionary=True) as cursor:
        cursor.execute(
            "SELECT `id`, `fecha`, `tipo`, `detalle` FROM `eventos` "
            "ORDER BY `id` DESC LIMIT %s",
            (int(n),),
        )
        return cursor.fetchall()


def exportar_csv(con, ruta):
    """TODO 6: Exporta todos los registros en orden de id y devuelve el total de filas."""
    columnas = ["fecha"] + COLUMNAS
    sql = "SELECT %s FROM %s ORDER BY `id`" % (
        ", ".join(_identificador(nombre) for nombre in columnas),
        _identificador(TABLA),
    )
    with con.cursor(dictionary=True) as cursor:
        cursor.execute(sql)
        filas = cursor.fetchall()
    with open(ruta, "w", newline="", encoding="utf-8") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(columnas)
        for fila in filas:
            escritor.writerow([fila[nombre] for nombre in columnas])
    return len(filas)


if __name__ == "__main__":
    conexion = conectar()
    conexion.close()
    print("[DB] Esquema MySQL '%s' verificado correctamente." % proyecto.DB_CONFIG["database"])