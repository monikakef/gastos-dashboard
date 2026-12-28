"""Restaura una copia de seguridad. No toca nada por sí solo: prepara archivos en la carpeta «restaurado».

  python restaurar.py gastos-AAAA-MM-DD.json
      Pide la contraseña del dashboard y deja una web local con esos datos y un CSV por cada Tricount.
      Para verla:  python -m http.server 8000 --directory restaurado/web   y abrir http://localhost:8000

  python restaurar.py inversiones-AAAA-MM-DD.json [--sobrescribir]
      Crea restaurado/restaurar.sql, para pegar en Supabase → SQL Editor.
      Sin --sobrescribir solo vuelve a crear lo que falte; con él, además deja lo existente como estaba en la copia.
      No borra nada creado después de la copia.

Sirve también para «gastos» de las copias de GitHub y para «inversiones» del botón «Descargar copia».
"""
import base64, csv, getpass, json, os, shutil, sys

TABLAS = {  # en este orden: ingresos y patrimonio apuntan a fondos
    "fondos": "id nombre isin aporte periodicidad aporte_desde aporte_hasta base_fecha base_aportado base_valor rent_anual persona inicial inicial_fecha clase ref_isin historico",
    "ingresos": "id fecha concepto importe categoria persona tipo periodicidad fecha_fin rent_anual fondo_id",
    "patrimonio": "id tipo nombre banco orden importe fondo_id coste pagado pendiente actualizado cuota origen pendiente_pago",
}


def sentencia(tabla, origen, sobrescribir=False, esquema="public"):
    """origen: expresión SQL que da un jsonb con la lista de filas."""
    cols = TABLAS[tabla].split()
    lista = ", ".join(cols)
    conflicto = "do nothing" if not sobrescribir else "do update set " + ", ".join(f"{c} = excluded.{c}" for c in cols[1:])
    return (f"insert into {esquema}.{tabla} ({lista})\nselect {lista} from jsonb_populate_recordset(null::{esquema}.{tabla}, {origen})\n"
            f"on conflict (id) {conflicto};")


def sql(datos, sobrescribir=False):
    faltan = [t for t in TABLAS if not isinstance(datos.get(t), list)]
    if faltan:
        sys.exit("A la copia le faltan: " + ", ".join(faltan))
    partes = ["begin;"]
    for t, cols in TABLAS.items():
        if datos[t] and not set(cols.split()) <= set(datos[t][0]):
            sys.exit(f"Formato de «{t}» no reconocido (¿copia antigua del botón?)")
        texto = json.dumps(datos[t], ensure_ascii=False)
        marca = "$copia$"
        if marca in texto:
            sys.exit("La copia contiene un texto que impide generar el SQL")
        partes.append(sentencia(t, f"{marca}{texto}{marca}::jsonb", sobrescribir))
    partes.append("commit;")
    partes.append("select (select count(*) from public.fondos) fondos, (select count(*) from public.ingresos) ingresos, (select count(*) from public.patrimonio) patrimonio;")
    return "\n\n".join(partes) + "\n"


def descifrar(j, password):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    d = base64.b64decode
    clave = PBKDF2HMAC(hashes.SHA256(), 32, d(j["salt"]), j["iter"]).derive(password.encode())
    return json.loads(AESGCM(clave).decrypt(d(j["iv"]), d(j["ct"]), None))


def gastos(origen, payload, destino="restaurado"):
    web = os.path.join(destino, "web")
    os.makedirs(web, exist_ok=True)
    aqui = os.path.dirname(os.path.abspath(__file__))
    for f in ("index.html", "icon.svg", "icon-192.png", "icon-512.png", "apple-touch-icon.png", "manifest.webmanifest"):
        if os.path.exists(os.path.join(aqui, f)):
            shutil.copy(os.path.join(aqui, f), web)
    shutil.copy(origen, os.path.join(web, "data.json"))
    for nombre, bloque in (("gastos", payload), ("sagunto", payload.get("sagunto")), ("boda", payload.get("boda"))):
        if not bloque:
            continue
        filas = bloque["transactions"]
        campos = list(dict.fromkeys(k for f in filas for k in f))
        with open(os.path.join(destino, nombre + ".csv"), "w", encoding="utf-8-sig", newline="") as out:
            w = csv.DictWriter(out, campos, delimiter=";")
            w.writeheader()
            for f in filas:
                w.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k, v in f.items()})
        print(f"{nombre}: {len(filas)} movimientos")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    origen = sys.argv[1]
    datos = json.load(open(origen, encoding="utf-8"))
    if "ct" in datos:
        password = os.environ.get("DASH_PASSWORD") or getpass.getpass("Contraseña del dashboard: ")
        try:
            payload = descifrar(datos, password.strip())
        except Exception:
            sys.exit("No se puede abrir: contraseña incorrecta (usa la que tenías el día de la copia) o archivo dañado")
        print("Copia del", payload.get("generated"))
        gastos(origen, payload)
    else:
        os.makedirs("restaurado", exist_ok=True)
        with open(os.path.join("restaurado", "restaurar.sql"), "w", encoding="utf-8") as out:
            out.write(sql(datos, "--sobrescribir" in sys.argv))
        print("Creado restaurado/restaurar.sql:", ", ".join(f"{len(datos[t])} {t}" for t in TABLAS))


if __name__ == "__main__":
    main()
