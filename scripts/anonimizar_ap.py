"""Convierte el reporte mensual de A&P (cubo P&L por firma) en una tabla larga y seudonimizada.

Uso:
    python scripts/anonimizar_ap.py "ruta/al/ap_mensual.xlsx" "ruta/a/privado/llave_seudonimos.csv" "ruta/a/parquet_anonimo"

- Lee la hoja del cubo (filas: firma × línea de A&P; columnas: periodo × país × medida).
- Reemplaza el nombre de cada firma por el mismo seudónimo SIG-... del sell-out, usando
  privado/llave_seudonimos.csv. Ningún nombre de firma sale del equipo.
- Escribe parquet_anonimo/ap_mensual/ap_mensual.parquet con: signature, linea, periodo, pais,
  valor (inversión), pct_ventas y ventas_pyg (ventas netas implícitas = valor / pct_ventas).
- Se detiene si alguna firma no encuentra su seudónimo, para corregir la equivalencia a mano.
"""
import os
import sys
import unicodedata

import pandas as pd

# Si el nombre del reporte no coincide con el del maestro, agregar aquí: {"Nombre en reporte": "Nombre en maestro"}
EQUIVALENCIAS = {}


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return "".join(c for c in texto.lower() if c.isalnum())


def leer_cubo(ruta):
    d = pd.read_excel(ruta, header=None)
    fila_periodo = d.index[d.iloc[:, 1].astype(str).str.strip() == "PERIOD"][0]
    fila_pais, fila_medida = fila_periodo + 1, fila_periodo + 2
    periodos, paises, medidas = d.iloc[fila_periodo, 2:], d.iloc[fila_pais, 2:], d.iloc[fila_medida, 2:]
    filas = []
    for i in range(fila_medida + 1, len(d)):
        firma = str(d.iat[i, 0]).replace("++++", "").strip()
        linea = str(d.iat[i, 1]).strip()
        for j, (p, g, m) in enumerate(zip(periodos, paises, medidas), start=2):
            filas.append((firma, linea, str(p), str(g).replace("(MC)", "").strip(), str(m).strip(), d.iat[i, j]))
    largo = pd.DataFrame(filas, columns=["firma", "linea", "periodo", "pais", "medida", "valor"])
    largo["valor"] = pd.to_numeric(largo["valor"], errors="coerce")
    ancho = (largo.pivot_table(index=["firma", "linea", "periodo", "pais"], columns="medida", values="valor", aggfunc="first")
             .reset_index().rename(columns={"Input value": "valor", "% Sales": "pct_ventas"}))
    ancho["periodo"] = ancho["periodo"].str.replace("-", "").astype(int)
    return ancho


def main(ruta_excel, ruta_llave, ruta_parquet):
    salida = os.path.join(ruta_parquet, "ap_mensual")
    ap = leer_cubo(ruta_excel)
    llave = pd.read_csv(ruta_llave, encoding="utf-8-sig")
    llave = llave[llave["espacio"] == "signature"]
    seudonimo = {normalizar(o): s for o, s in zip(llave["original"], llave["seudonimo"])}
    firmas = ap["firma"].drop_duplicates()
    mapa = {f: seudonimo.get(normalizar(EQUIVALENCIAS.get(f, f))) for f in firmas}
    sin_par = [f for f, s in mapa.items() if s is None]
    print(f"Firmas en el reporte: {len(firmas)} | con seudónimo: {len(firmas) - len(sin_par)}")
    if sin_par:
        print("Sin seudónimo (agregar a EQUIVALENCIAS o confirmar que no tienen sell-out):", sin_par)
        print("Nombres disponibles en la llave:", sorted(llave["original"].astype(str)))
        if input("¿Continuar y descartar esas firmas? (s/n): ").strip().lower() != "s":
            sys.exit(1)
    ap["signature"] = ap["firma"].map(mapa)
    ap = ap.dropna(subset=["signature"]).drop(columns="firma")
    total = ap["linea"] == "Total A&P Expenses"
    ap.loc[total & (ap["pct_ventas"] > 0), "ventas_pyg"] = ap["valor"] / ap["pct_ventas"]
    os.makedirs(salida, exist_ok=True)
    ap[["signature", "linea", "periodo", "pais", "valor", "pct_ventas", "ventas_pyg"]].to_parquet(os.path.join(salida, "ap_mensual.parquet"), index=False)
    print(f"Escrito {salida}/ap_mensual.parquet: {len(ap):,} filas, periodos {ap['periodo'].min()} a {ap['periodo'].max()}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
