"""Ingestor MQTT resiliente hacia MySQL (TODO 8 — temas de 4 niveles)."""
import argparse
import json

import paho.mqtt.client as mqtt

import db
import proyecto
from validacion import validar_registro


def crear_parser():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--grupo",
        default="g1",
        help="usuario/grupo; los temas son utp/ds8/<grupo>/<TEMA>/...",
    )
    parser.add_argument("--broker", default=proyecto.MQTT_BROKER)
    parser.add_argument("--puerto", type=int, default=proyecto.MQTT_PORT)
    parser.add_argument("--usuario", default=proyecto.MQTT_USER)
    parser.add_argument("--clave", default=proyecto.MQTT_PASS)
    parser.add_argument("--db", default=None, help="nombre de base MySQL (opcional)")
    return parser


def main(argv=None):
    args = crear_parser().parse_args(argv)
    base = "utp/ds8/%s/%s" % (args.grupo, proyecto.TEMA)
    tema_datos = base + "/" + proyecto.TEMA_DATOS
    tema_estado = base + "/estado"

    conexion = None
    guardados = 0

    def cerrar_conexion():
        nonlocal conexion
        if conexion is not None:
            try:
                conexion.close()
            except db.Error as error_cierre:
                print("Error cerrando MySQL:", error_cierre)
            conexion = None

    def obtener_conexion():
        nonlocal conexion
        if conexion is None:
            conexion = db.conectar(args.db)
        conexion.ping(reconnect=True, attempts=3, delay=1)
        return conexion

    def persistir(operacion):
        nonlocal conexion
        try:
            return operacion(obtener_conexion())
        except db.Error as error:
            print("Error MySQL (el ingestor continua activo):", error)
            cerrar_conexion()
            return None

    def al_conectar(cliente, _datos, _banderas, codigo, _propiedades=None):
        if codigo == 0:
            cliente.subscribe([(tema_datos, 1), (tema_estado, 1)])
            print("Conectado al broker; escuchando", base)
        else:
            print("El broker rechazo la conexion (%s): revisa --usuario y --clave" % codigo)

    def al_mensaje(_cliente, _datos, mensaje):
        nonlocal guardados
        try:
            texto = mensaje.payload.decode("utf-8").strip()
        except UnicodeDecodeError as error:
            detalle = "UTF-8 invalido: %s" % error
            persistir(lambda con: db.registrar_evento(con, "DATO_RECHAZADO", detalle))
            print("DATO_RECHAZADO:", detalle)
            return

        if mensaje.topic == tema_estado:
            persistir(lambda con: db.registrar_evento(con, "ESTADO", texto))
            print("ESTADO:", texto[:60])
            return

        if mensaje.topic != tema_datos:
            print("Mensaje en", mensaje.topic, ":", texto[:60])
            return

        try:
            registro = json.loads(texto)
        except json.JSONDecodeError as error:
            detalle = "JSON invalido: %s" % error.msg
            persistir(lambda con: db.registrar_evento(con, "DATO_RECHAZADO", detalle))
            print("DATO_RECHAZADO:", detalle)
            return

        valido, resultado = validar_registro(registro)
        if not valido:
            persistir(
                lambda con: db.registrar_evento(con, "DATO_RECHAZADO", resultado)
            )
            print("DATO_RECHAZADO (%s): %s" % (resultado, texto[:60]))
            return

        id_nuevo = persistir(lambda con: db.insertar(con, resultado))
        if id_nuevo is not None:
            guardados += 1
            print("Guardado #%d (sesion: %d): %s" % (id_nuevo, guardados, texto[:60]))

    try:
        conexion = db.conectar(args.db)
    except db.Error as error:
        print("MySQL no disponible al iniciar; se reintentara al recibir mensajes:", error)
        cerrar_conexion()

    cliente = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id="ingestor-" + args.grupo,
    )
    if args.usuario:
        cliente.username_pw_set(args.usuario, args.clave)
    cliente.on_connect = al_conectar
    cliente.on_message = al_mensaje

    try:
        cliente.connect(args.broker, args.puerto)
    except OSError as error:
        raise SystemExit(
            "No se pudo conectar al broker %s:%d (%s)"
            % (args.broker, args.puerto, error)
        )

    try:
        cliente.loop_forever()
    except KeyboardInterrupt:
        print("Fin. Registros guardados en esta sesion:", guardados)
    finally:
        cerrar_conexion()
        cliente.disconnect()


if __name__ == "__main__":
    main()