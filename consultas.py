import argparse
import db

ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)

p_ult = sub.add_parser("ultimos")
p_ult.add_argument("-n", type=int, default=10)

sub.add_parser("resumen")
sub.add_parser("horas")

p_csv = sub.add_parser("csv")
p_csv.add_argument("--salida", default="datos.csv")

args = ap.parse_args()
con = db.conectar()
try:
    if args.cmd == "ultimos":
        for f in db.ultimos(con, args.n):
            print(dict(f))
    elif args.cmd == "resumen":
        print(dict(db.resumen(con)))
    elif args.cmd == "horas":
        for f in db.promedio_por_hora(con):
            print(dict(f))
    elif args.cmd == "csv":
        n = db.exportar_csv(con, args.salida)
        print("Exportadas %d filas en %s" % (n, args.salida))
finally:
    con.close()