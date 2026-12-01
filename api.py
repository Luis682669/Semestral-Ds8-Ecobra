"""API REST Flask de EcoObra sobre MySQL."""
import os
from pathlib import Path

from flask import Flask, Response, g, jsonify, request

import db
import proyecto
from validacion import validar_registro


API_KEY = proyecto.API_KEY
PANEL = Path(__file__).with_name("panel.html").read_text(encoding="utf-8")
app = Flask(__name__)


def conexion():
    """Una conexión MySQL por petición."""
    if "con" not in g:
        conexion_bd = os.environ.get("ECOOBRA_DB_NAME")
        g.con = db.conectar(conexion_bd)
    return g.con


@app.teardown_appcontext
def cerrar(_error):
    con = g.pop("con", None)
    if con is not None:
        con.close()


def clave_valida():
    return bool(API_KEY) and request.headers.get("X-API-Key") == API_KEY


@app.get("/salud")
def salud():
    try:
        total = db.resumen(conexion())["total"]
    except db.Error:
        app.logger.exception("No se pudo consultar la base MySQL")
        return jsonify(estado="error", bd="mysql"), 503
    return jsonify(estado="ok", bd="mysql", registros=total)


@app.get("/proyecto")
def ver_proyecto():
    return jsonify(
        nombre=proyecto.NOMBRE,
        principal=proyecto.CAMPO_PRINCIPAL,
        campos=[campo["nombre"] for campo in proyecto.CAMPOS],
    )


@app.post("/registros")
def crear_registro():
    if not clave_valida():
        return jsonify(error="clave de API invalida"), 401

    valido, resultado = validar_registro(request.get_json(silent=True))
    if not valido:
        return jsonify(error=resultado), 400

    try:
        id_nuevo = db.insertar(conexion(), resultado)
    except db.Error:
        app.logger.exception("No se pudo insertar la telemetría")
        return jsonify(error="error de base de datos"), 500
    return jsonify(id=id_nuevo), 201


@app.get("/registros")
def listar_registros():
    n_texto = request.args.get("n", "10")
    try:
        n = int(n_texto)
    except (TypeError, ValueError):
        return jsonify(error="n debe ser un entero"), 400
    if not 1 <= n <= 100:
        return jsonify(error="n debe estar entre 1 y 100"), 400
    try:
        return jsonify(db.ultimos(conexion(), n))
    except db.Error:
        app.logger.exception("No se pudieron consultar los registros")
        return jsonify(error="error de base de datos"), 500


@app.get("/registros/ultimo")
def ultimo_registro():
    try:
        fila = db.ultimo(conexion())
    except db.Error:
        app.logger.exception("No se pudo consultar el último registro")
        return jsonify(error="error de base de datos"), 500
    if fila is None:
        return jsonify(error="no hay registros"), 404
    return jsonify(fila)


@app.get("/resumen")
def ver_resumen():
    try:
        return jsonify(db.resumen(conexion()))
    except db.Error:
        app.logger.exception("No se pudo generar el resumen")
        return jsonify(error="error de base de datos"), 500


@app.get("/horas")
def ver_horas():
    try:
        return jsonify(db.promedio_por_hora(conexion()))
    except db.Error:
        app.logger.exception("No se pudieron consultar promedios por hora")
        return jsonify(error="error de base de datos"), 500


@app.get("/eventos")
def ver_eventos():
    try:
        return jsonify(db.listar_eventos(conexion()))
    except db.Error:
        app.logger.exception("No se pudieron consultar eventos")
        return jsonify(error="error de base de datos"), 500


@app.get("/")
def panel():
    return Response(PANEL, mimetype="text/html")


if __name__ == "__main__":
    app.run(host=proyecto.API_HOST, port=proyecto.API_PORT)
