"""Persistencia MySQL para telemetría y auditoría de EcoObra."""
import csv
import re
import threading
from datetime import datetime, timezone

import mysql.connector

import proyecto
from proyecto import CAMPOS, TABLA, CAMPO_PRINCIPAL


TIPOS_SQL = {"entero": "INT", "real": "DOUBLE", "texto": "VARCHAR(255)"}
COLUMNAS = [campo["nombre"] for campo in CAMPOS]
_ESQUEMAS_INICIALIZADOS = set()
_LOCK_ESQUEMA = threading.Lock()


def _identificador(valor):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", valor):
        raise ValueError("Identificador SQL no válido: %r" % valor)
    return "`%s`" % valor


def _literal_esquema(valor):
    if isinstance(valor, str):
        return "'" + valor.replace("'", "''") + "'"
    return str(valor)


def definicion_columna(campo):
    """Genera una columna con restricciones derivadas únicamente de proyecto.py."""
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
        valores = ", ".join(_literal_esquema(valor) for valor in campo["permitidos"])
        condiciones.append("%s IN (%s)" % (_identificador(nombre), valores))

    if condiciones:
        partes.append("CHECK (%s)" % " AND ".join(condiciones))
    return " ".join(partes)


def esquema():
    columnas = [
        "`id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY",
        "`fecha` VARCHAR(20) NOT NULL",
    ]
    columnas.extend(definicion_columna(campo) for campo in CAMPOS)
    columnas.append("KEY `idx_registros_fecha` (`fecha`)")
    return (
        "CREATE TABLE IF NOT EXISTS %s (\n  %s\n) "
        "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
        % (_identificador(TABLA), ",\n  ".join(columnas)),
        "CREATE TABLE IF NOT EXISTS `eventos` ("
        "`id` BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY, "
        "`fecha` VARCHAR(20) NOT NULL, "
        "`tipo` VARCHAR(32) NOT NULL, "
        "`detalle` TEXT NOT NULL, "
        "KEY `idx_eventos_fecha` (`fecha`)"
        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4",
    )


def ahora():
    """Devuelve fecha UTC ISO 8601 con sufijo Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _crear_esquema(con):
    with con.cursor() as cursor:
        for sentencia in esquema():
            cursor.execute(sentencia)
    con.commit()


def conectar(database=None):
    """Conecta a MySQL, crea la base configurada si hace falta y asegura las tablas."""
    nombre_bd = database or proyecto.DB_CONFIG["database"]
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
    """Inserta una telemetría ya validada y devuelve su identificador."""
    columnas = ["fecha"] + COLUMNAS
    sql = "INSERT INTO %s (%s) VALUES (%s)" % (
        _identificador(TABLA),
        ", ".join(_identificador(nombre) for nombre in columnas),
        ", ".join(["%s"] * len(columnas)),
    )
    valores = [ahora()] + [datos[nombre] for nombre in COLUMNAS]
    with con.cursor() as cursor:
        cursor.execute(sql, valores)
        id_nuevo = cursor.lastrowid
    con.commit()
    return id_nuevo


def registrar_evento(con, tipo, detalle=""):
    with con.cursor() as cursor:
        cursor.execute(
            "INSERT INTO `eventos` (`fecha`, `tipo`, `detalle`) VALUES (%s, %s, %s)",
            (ahora(), tipo, detalle),
        )
    con.commit()


def ultimos(con, n=10):
    sql = "SELECT * FROM %s ORDER BY `id` DESC LIMIT %%s" % _identificador(TABLA)
    with con.cursor(dictionary=True) as cursor:
        cursor.execute(sql, (n,))
        return cursor.fetchall()


def ultimo(con):
    filas = ultimos(con, 1)
    return filas[0] if filas else None


def promedio_por_hora(con):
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
    with con.cursor(dictionary=True) as cursor:
        cursor.execute(
            "SELECT `id`, `fecha`, `tipo`, `detalle` FROM `eventos` "
            "ORDER BY `id` DESC LIMIT %s",
            (n,),
        )
        return cursor.fetchall()


def exportar_csv(con, ruta):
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


Error = mysql.connector.Error
