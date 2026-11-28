# -*- coding: utf-8 -*-
"""
perfilar_diccionario.py · Llena el perfil de datos del diccionario a partir de los parquet
-----------------------------------------------------------------------------------------
Lee la hoja "Columnas" de Diccionario_Datos_Proyecto.xlsx y, para cada columna que existe en
parquet_anonimo, calcula: valores distintos, % de nulos, mínimo, máximo y valores frecuentes
(o percentiles, en las medidas). Escribe esos resultados en las 5 columnas grises de la hoja y
agrega una hoja "Perfil" con las filas reales de cada tabla.

Uso:
    python perfilar_diccionario.py --diccionario Diccionario_Datos_Proyecto.xlsx --parquet C:\\Proyecto_CO\\parquet_anonimo
    (opcional) --salida Diccionario_Datos_Proyecto_perfilado.xlsx   --top 10

Requisitos: pip install pyarrow openpyxl

Usa pyarrow (no pandas) para que tablas de millones de filas quepan en memoria: lee una columna a la vez.
Correrlo sobre parquet_anonimo deja un resultado compartible. No lo corras sobre parquet_original
si vas a compartir el Excel.
"""
import os
import argparse
from datetime import datetime

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
from openpyxl import load_workbook
from openpyxl.styles import Font, Alignment

F = Font(name="Arial", size=10)
FB = Font(name="Arial", size=10, bold=True)


def ruta_tabla(raiz, tabla):
    dim = os.path.join(raiz, "dimensiones", f"{tabla}.parquet")
    if os.path.isfile(dim):
        return dim
    carpeta = os.path.join(raiz, tabla)
    if os.path.isdir(carpeta) and any(f.endswith(".parquet") for f in os.listdir(carpeta)):
        return carpeta
    return None


def fmt_num(x):
    if x is None:
        return None
    x = float(x)
    if x.is_integer() and abs(x) < 1e15:
        return int(x)
    return round(x, 4)


def perfil_columna(arr, rol, anon, top):
    n = len(arr)
    nulos = arr.null_count
    res = {"distintos": None, "nulos": (nulos / n) if n else None, "min": None, "max": None, "frecuentes": None}
    validos = pc.drop_null(arr)
    if len(validos) == 0:
        res["distintos"] = 0
        res["frecuentes"] = "(columna vacía)"
        return res
    res["distintos"] = pc.count_distinct(validos).as_py()
    tipo = validos.type
    numerico = pa.types.is_integer(tipo) or pa.types.is_floating(tipo)

    if numerico:
        mm = pc.min_max(validos)
        res["min"], res["max"] = fmt_num(mm["min"].as_py()), fmt_num(mm["max"].as_py())
    elif not anon.startswith("Seudónimo") and not pa.types.is_boolean(tipo):
        txt = pc.cast(validos, pa.string())
        mm = pc.min_max(txt)
        res["min"], res["max"] = mm["min"].as_py(), mm["max"].as_py()

    if numerico and rol in ("Medida", "Derivada"):
        q = pc.quantile(validos, q=[0.01, 0.25, 0.5, 0.75, 0.99]).to_pylist()
        neg = pc.sum(pc.cast(pc.less(validos, 0), pa.int64())).as_py() or 0
        cero = pc.sum(pc.cast(pc.equal(validos, 0), pa.int64())).as_py() or 0
        nv = len(validos)
        res["frecuentes"] = ("p01={} · p25={} · p50={} · p75={} · p99={} · negativos {:.1%} · ceros {:.1%}"
                             .format(*[fmt_num(v) for v in q], neg / nv, cero / nv))
    elif anon.startswith("Seudónimo") and res["distintos"] > top:
        res["frecuentes"] = f"{res['distintos']:,} seudónimos distintos".replace(",", ".")
    else:
        vc = pc.value_counts(validos)
        vals, cnts = vc.field("values").to_pylist(), vc.field("counts").to_pylist()
        orden = sorted(zip(vals, cnts), key=lambda t: -t[1])
        nv = len(validos)
        partes = [f"{v} ({c / nv:.1%})" for v, c in orden[:top]]
        extra = len(orden) - top
        res["frecuentes"] = " · ".join(partes) + (f" · … (+{extra} valores más)" if extra > 0 else "")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--diccionario", required=True)
    ap.add_argument("--parquet", required=True, help="Carpeta parquet_anonimo")
    ap.add_argument("--salida", default=None)
    ap.add_argument("--top", type=int, default=10)
    a = ap.parse_args()
    salida = a.salida or a.diccionario.replace(".xlsx", "_perfilado.xlsx")

    wb = load_workbook(a.diccionario)
    ws = wb["Columnas"]
    h = {c.value: c.column for c in ws[1]}
    req = ["Tabla", "Columna", "Rol", "Anonimización", "En parquet_anonimo", "Distintos", "% nulos",
           "Mínimo", "Máximo", "Valores frecuentes (top 10)"]
    falt = [r for r in req if r not in h]
    if falt:
        raise SystemExit(f"Faltan columnas en la hoja Columnas: {falt}")

    datasets, filas_tabla, faltantes = {}, {}, set()
    for r in range(2, ws.max_row + 1):
        tabla = ws.cell(r, h["Tabla"]).value
        col = ws.cell(r, h["Columna"]).value
        if not tabla or not col or ws.cell(r, h["En parquet_anonimo"]).value != "Sí":
            continue
        if tabla not in datasets:
            ruta = ruta_tabla(a.parquet, tabla)
            datasets[tabla] = ds.dataset(ruta, format="parquet") if ruta else None
            if ruta:
                filas_tabla[tabla] = datasets[tabla].count_rows()
                print(f"{tabla}: {filas_tabla[tabla]:,} filas")
            else:
                faltantes.add(tabla)
                print(f"{tabla}: no encontrada en {a.parquet}")
        d = datasets[tabla]
        celda_frec = ws.cell(r, h["Valores frecuentes (top 10)"])
        if d is None:
            celda_frec.value = "(tabla no encontrada en parquet_anonimo)"
            continue
        if col not in d.schema.names:
            celda_frec.value = "(columna no encontrada en el parquet)"
            continue
        arr = d.to_table(columns=[col]).column(col)
        p = perfil_columna(arr, ws.cell(r, h["Rol"]).value or "", ws.cell(r, h["Anonimización"]).value or "", a.top)
        ws.cell(r, h["Distintos"]).value = p["distintos"]
        c = ws.cell(r, h["% nulos"])
        c.value = p["nulos"]
        c.number_format = "0.0%"
        ws.cell(r, h["Mínimo"]).value = p["min"]
        ws.cell(r, h["Máximo"]).value = p["max"]
        celda_frec.value = p["frecuentes"]

    # Hoja de ejecución
    if "Perfil" in wb.sheetnames:
        del wb["Perfil"]
    wp = wb.create_sheet("Perfil")
    wp.column_dimensions["A"].width = 28
    wp.column_dimensions["B"].width = 60
    wp["A1"] = "Perfil de datos"
    wp["A1"].font = Font(name="Arial", size=14, bold=True, color="1F3A5F")
    filas = [("Fecha de ejecución", datetime.now().strftime("%Y-%m-%d %H:%M")),
             ("Carpeta perfilada", os.path.basename(os.path.normpath(a.parquet))), ("", ""), ("Tabla", "Filas")]
    filas += [(t, n) for t, n in filas_tabla.items()]
    filas += [(t, "No encontrada") for t in sorted(faltantes)]
    for i, (k, v) in enumerate(filas, 3):
        wp.cell(i, 1, k).font = FB if k in ("Tabla",) or i < 5 else F
        c = wp.cell(i, 2, v)
        c.font = FB if k == "Tabla" else F
        c.alignment = Alignment(horizontal="left")
        if isinstance(v, int):
            c.number_format = "#,##0"
    wb.save(salida)
    print(f"\nListo: {salida}")


if __name__ == "__main__":
    main()
