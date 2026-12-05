"""API REST Flask para EcoObra IoT (TODO 9 a 14)."""
from decimal import Decimal
import os
from flask import Flask, Response, g, jsonify, request

import db
import proyecto
from validacion import validar_registro

API_KEY = proyecto.API_KEY
RUTA_PANEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel.html")
HTML = open(RUTA_PANEL, encoding="utf-8").read()

app = Flask(__name__)


def conexion():
    """Una conexión MySQL por petición HTTP."""
    if "con" not in g:
        g.con = db.conectar(os.environ.get("PROYECTO_DB"))
    return g.con


@app.teardown_appcontext
def cerrar(_exc):
    con = g.pop("con", None)
    if con is not None:
        try:
            con.close()
        except db.Error:
            pass


def fila_a_dict(fila):
    if fila is None:
        return None
    salida = {}
    for k, v in dict(fila).items():
        salida[k] = float(v) if isinstance(v, Decimal) else v
    return salida


def clave_valida():
    """TODO 9: Verdadero solo si el encabezado X-API-Key coincide con API_KEY."""
    return request.headers.get("X-API-Key") == API_KEY


@app.get("/salud")
def salud():
    try:
        res = fila_a_dict(db.resumen(conexion()))
        return jsonify(estado="ok", registros=res["total"], bd="mysql")
    except db.Error as error:
        return jsonify(estado="error", detalle=str(error)), 500


@app.get("/proyecto")
def ver_proyecto():
    return jsonify(
        nombre=proyecto.NOMBRE,
        principal=proyecto.CAMPO_PRINCIPAL,
        campos=[c["nombre"] for c in proyecto.CAMPOS],
    )


@app.post("/registros")
def crear_registro():
    """TODO 10: Valida clave, JSON, esquema y persiste en MySQL."""
    if not clave_valida():
        return jsonify(error="clave de API invalida"), 401

    datos = request.get_json(silent=True)
    if datos is None:
        return jsonify(error="cuerpo JSON invalido o vacio"), 400

    valido, resultado = validar_registro(datos)
    if not valido:
        return jsonify(error=resultado), 400

    try:
        id_nuevo = db.insertar(conexion(), resultado)
    except db.Error as error:
        return jsonify(error="error de base de datos: %s" % error), 500

    return jsonify(id=id_nuevo), 201


@app.get("/registros")
def listar_registros():
    """TODO 11: Lee n (10 por defecto); valida entero en [1, 100]."""
    raw_n = request.args.get("n", "10")
    try:
        n = int(raw_n)
    except ValueError:
        return jsonify(error="n debe ser un numero entero"), 400

    if n < 1 or n > 100:
        return jsonify(error="n debe estar entre 1 y 100"), 400

    try:
        filas = db.ultimos(conexion(), n)
    except db.Error as error:
        return jsonify(error="error de base de datos: %s" % error), 500

    return jsonify([fila_a_dict(f) for f in filas])


@app.get("/registros/ultimo")
def ultimo_registro():
    """TODO 12: Devuelve el registro más reciente o 404 si no hay datos."""
    try:
        fila = db.ultimo(conexion())
    except db.Error as error:
        return jsonify(error="error de base de datos: %s" % error), 500

    if fila is None:
        return jsonify(error="no hay registros"), 404

    return jsonify(fila_a_dict(fila))


@app.get("/resumen")
def ver_resumen():
    """TODO 13: Devuelve total, mínimo, máximo y promedio del campo principal."""
    try:
        return jsonify(fila_a_dict(db.resumen(conexion())))
    except db.Error as error:
        return jsonify(error="error de base de datos: %s" % error), 500


@app.get("/horas")
def ver_horas():
    """TODO 14: Devuelve el promedio por hora como lista JSON."""
    try:
        filas = db.promedio_por_hora(conexion())
        return jsonify([fila_a_dict(f) for f in filas])
    except db.Error as error:
        return jsonify(error="error de base de datos: %s" % error), 500


@app.get("/eventos")
def ver_eventos():
    """Devuelve los últimos eventos de auditoría (ESTADO y DATO_RECHAZADO)."""
    try:
        n = int(request.args.get("n", "15"))
    except ValueError:
        n = 15
    n = max(1, min(100, n))
    try:
        filas = db.listar_eventos(conexion(), n)
        return jsonify([fila_a_dict(f) for f in filas])
    except db.Error as error:
        return jsonify(error="error de base de datos: %s" % error), 500


@app.get("/")
def panel():
    return Response(HTML, mimetype="text/html")


if __name__ == "__main__":
    app.run(host=proyecto.API_HOST, port=proyecto.API_PORT)