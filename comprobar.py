"""Frena la publicación si Tricount devuelve muchos menos movimientos de los que ya hay publicados.

Uso: DASH_PASSWORD=... python comprobar.py transactions.json [sagunto.json] [boda.json]
Con FORZAR=true no frena (para cuando se han borrado gastos a propósito).
"""
import base64, json, os, sys, urllib.request
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

URL = "https://monikakef.github.io/gastos-dashboard/data.json"
MARGEN, MINIMO = 0.9, 5  # frena si falta más del 10 % y más de 5 movimientos


def descifrar(j, password):
    d = base64.b64decode
    key = PBKDF2HMAC(hashes.SHA256(), 32, d(j["salt"]), j["iter"]).derive(password.encode())
    return json.loads(AESGCM(key).decrypt(d(j["iv"]), d(j["ct"]), None))


def problemas(nuevo, anterior):
    """nuevo y anterior: {nombre: nº de movimientos}."""
    mal = []
    for nombre, n in nuevo.items():
        antes = anterior.get(nombre, 0)
        if nombre == "gastos" and n == 0:
            mal.append("gastos: llegan 0 movimientos")
        elif antes and (n == 0 or (antes - n > MINIMO and n < antes * MARGEN)):
            mal.append(f"{nombre}: llegan {n} movimientos y había {antes}")
    return mal


def main():
    if os.environ.get("FORZAR") == "true":
        return
    nuevo = {nombre: len(json.load(open(f, encoding="utf-8"))["transactions"])
             for nombre, f in zip(("gastos", "sagunto", "boda"), sys.argv[1:]) if os.path.exists(f)}
    try:
        with urllib.request.urlopen(URL, timeout=30) as r:
            p = descifrar(json.load(r), os.environ["DASH_PASSWORD"].strip())
        anterior = {"gastos": len(p["transactions"])}
        anterior.update({k: len(p[k]["transactions"]) for k in ("sagunto", "boda") if k in p})
    except Exception as e:  # primera publicación, contraseña cambiada o web caída
        print(f"::warning::No se pudo comparar con lo publicado ({type(e).__name__})")
        anterior = {}
    mal = problemas(nuevo, anterior)
    if mal:
        sys.exit("::error::Descarga sospechosa: " + "; ".join(mal))


if __name__ == "__main__":
    main()
