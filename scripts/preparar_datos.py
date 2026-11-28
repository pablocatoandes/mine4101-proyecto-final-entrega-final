# -*- coding: utf-8 -*-
"""
preparar_datos.py · De los CSV de extracción a parquets (originales y anonimizados) + validación
-----------------------------------------------------------------------------------------------
Toma la carpeta donde quedaron los CSV de la extracción (SO_, INV_, SIP_, TO_ por mes y los DIM_*)
y genera:

  <salida>/parquet_original/   datos reales, tipados y consolidados (solo para ti, no compartir)
  <salida>/parquet_anonimo/    mismos datos con cifras escaladas por factores secretos y códigos/nombres seudonimizados
  <salida>/privado/            factores, clave secreta y tabla de equivalencias (NUNCA compartir)
  <salida>/reporte_validacion.md  totales, integridad entre tablas y primeros controles de calidad

Uso:
    python preparar_datos.py --entrada C:\\Extraccion_CO --salida C:\\Proyecto_CO
    python preparar_datos.py --entrada ... --salida ... --sin-panel      # no arma el panel tienda×SKU×mes

Requisitos: pip install pandas pyarrow
"""

import os
import re
import sys
import glob
import json
import hmac
import hashlib
import secrets
import argparse
import random
from collections import defaultdict

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# ==============================================================================
# ESPECIFICACIÓN DE LOS DATOS
# ==============================================================================
# Renombre de columnas: nombre en el CSV -> nombre canónico
RENOMBRE = {
    "Year": "anio", "Month Number": "mes", "MonthNum": "mes",
    "SK_ChainID": "sk_cadena", "SK_StoreID": "sk_tienda", "SK_MaterialID": "sk_producto",
    "sold_to": "sold_to", "Period Type": "tipo_periodo",
    "SO_Unidades": "so_unidades", "SO_Valor": "so_valor", "SO_Valor_PrecioFacturado": "so_valor_precio_facturado",
    "INV_Tienda_Unid": "inv_tienda_unid", "INV_Transito_Unid": "inv_transito_unid", "INV_CD_Unid": "inv_cd_unid",
    "INV_Tienda_Valor": "inv_tienda_valor",
    "customer_sold_to_code": "sold_to", "chain_code": "cod_cadena",
    "SI_Unidades": "si_unidades", "SI_Facturado": "si_facturado",
    "Division": "division", "Sold to code": "sold_to", "EAN Code": "ean", "Material Code": "material",
    "TO_Unidades": "to_unidades", "TO_VentaBruta": "to_venta_bruta", "TO_VentaFacturada": "to_venta_facturada",
    "TO_VentaNetaConsolidada": "to_venta_neta",
    # complementos de Turnover
    "Sales Order Type Code": "tipo_pedido_cod", "Sales Order Type": "tipo_pedido",
    "Order Reason code": "motivo_pedido_cod", "Order Reason": "motivo_pedido", "Flag returns": "es_devolucion",
    "Signature": "signature", "Brand": "marca",
    "TO_Pedidas_Unid": "to_pedidas_unid", "TO_Disrupcion_Unid": "to_disrupcion_unid",
    "TO_Meta_Unid": "to_meta_unid", "TO_Meta_VentaBruta": "to_meta_venta_bruta", "TO_Meta_CNS": "to_meta_venta_neta",
}

UNIDADES = {"so_unidades", "inv_tienda_unid", "inv_transito_unid", "inv_cd_unid", "si_unidades", "to_unidades",
            "to_pedidas_unid", "to_disrupcion_unid", "to_meta_unid"}
DINERO = {"so_valor", "so_valor_precio_facturado", "inv_tienda_valor", "si_facturado",
          "to_venta_bruta", "to_venta_facturada", "to_venta_neta", "to_meta_venta_bruta", "to_meta_venta_neta"}

# Bloques de hechos: columnas llave y tipo
BLOQUES = {
    "SO":  {"nombre": "sellout",    "llaves": ["anio", "mes", "sk_cadena", "sk_tienda", "sk_producto", "sold_to", "tipo_periodo"]},
    "INV": {"nombre": "inventario", "llaves": ["anio", "mes", "sk_cadena", "sk_tienda", "sk_producto"]},
    "SIP": {"nombre": "puente_sellin_solar", "llaves": ["anio", "mes", "sold_to", "cod_cadena"]},
    "TO":  {"nombre": "sellin_turnover", "llaves": ["anio", "mes", "division", "sold_to", "ean", "material"]},
    "TODOC":  {"nombre": "sellin_documentos", "llaves": ["anio", "mes", "sold_to", "tipo_pedido_cod", "tipo_pedido",
                                                         "motivo_pedido_cod", "motivo_pedido", "es_devolucion"]},
    "TOSRV":  {"nombre": "sellin_servicio", "llaves": ["anio", "mes", "sold_to", "ean"]},
    "TOMETA": {"nombre": "sellin_metas", "llaves": ["anio", "mes", "sold_to", "signature", "marca"]},
}

# Seudonimización: columna canónica -> (espacio de nombres, prefijo)
# El mismo espacio de nombres en distintos archivos produce el mismo seudónimo => las llaves siguen cruzando.
SEUDO_HECHOS = {
    "sk_cadena": ("cadena_sk", "CAD"), "sk_tienda": ("tienda_sk", "TDA"), "sk_producto": ("producto_sk", "PRD"),
    "sold_to": ("soldto", "CLI"), "cod_cadena": ("cadena_cod", "CDC"), "ean": ("ean", "EAN"), "material": ("material", "MAT"),
    "signature": ("signature", "SIG"), "marca": ("marca", "MRC"),
}

# Dimensiones: archivo -> {columna original: acción}. Acciones: keep | drop | ("seudo", espacio, prefijo)
# Lo no listado se conserva tal cual. 'normalizar' indica códigos donde se quitan ceros a la izquierda.
DIMENSIONES = {
    "DIM_tienda": {
        "renombre": {"SK_StoreID": "sk_tienda"},
        "acciones": {"sk_tienda": ("seudo", "tienda_sk", "TDA"), "Store_Key": ("seudo", "tienda_key", "TDK"),
                     "Store_Name": "drop", "chain_code": ("seudo", "cadena_cod", "CDC"), "chain_name": "drop",
                     "Banner": ("seudo", "banner", "BAN"), "shopping_center": ("seudo", "centro_comercial", "CCO"),
                     "Latitude": "drop", "Longitude": "drop"},
    },
    "DIM_producto": {
        "renombre": {"SK_MaterialID": "sk_producto"},
        "acciones": {"sk_producto": ("seudo", "producto_sk", "PRD"), "Material": ("seudo", "material", "MAT"),
                     "EAN": ("seudo", "ean", "EAN"), "Descripcion": "drop", "Signature": ("seudo", "signature", "SIG"),
                     "Brand": ("seudo", "marca", "MRC"), "Sub_Brand": ("seudo", "submarca", "SUB"),
                     "Franchise": ("seudo", "franquicia", "FRQ")},
    },
    "DIM_cadena": {
        "renombre": {"SK_ChainID": "sk_cadena"},
        "acciones": {"sk_cadena": ("seudo", "cadena_sk", "CAD"), "Chain_Code": ("seudo", "cadena_cod", "CDC"),
                     "Chain_Name": "drop", "Grupo1": ("seudo", "grupo_cadena", "GRP"), "Grupo0": ("seudo", "grupo_cadena", "GRP")},
    },
    "DIM_building_blocks": {
        "renombre": {"SK_MaterialID": "sk_producto"},
        "acciones": {"sk_producto": ("seudo", "producto_sk", "PRD"), "ean_code": ("seudo", "ean", "EAN")},
        "filtro_pais": "country",
    },
    "DIM_pos_ceran": {
        "renombre": {},
        "acciones": {"pos_id": ("seudo", "tienda_key", "TDK"), "retailer_store_code": ("seudo", "tienda_cod_cadena", "TDC"),
                     "chain_id": ("seudo", "cadena_cod", "CDC"), "chain_name": "drop", "pos_name": "drop", "store_name": "drop",
                     "shopping_center": ("seudo", "centro_comercial", "CCO"), "sap_client": ("seudo", "soldto", "CLI"),
                     "sap_code": ("seudo", "soldto", "CLI"), "store_manager": "drop", "sales_manager": "drop",
                     "supervisor": "drop", "salesperson": "drop", "advisor": "drop"},
        "filtro_pais": "country_name",
    },
    "TO_DIM_producto": {
        "renombre": {},
        "acciones": {"EAN Code": ("seudo", "ean", "EAN"), "Material Code": ("seudo", "material", "MAT"),
                     "Product description": "drop", "Signature": ("seudo", "signature", "SIG"),
                     "Brand": ("seudo", "marca", "MRC"), "Sub Brand": ("seudo", "submarca", "SUB"),
                     "Reference": ("seudo", "referencia", "REF"), "TO_Unidades": "drop"},
    },
    "TO_DIM_bom": {
        "renombre": {},
        "acciones": {"BOM Header EAN Code": ("seudo", "ean", "EAN"), "BOM Header Material Number": ("seudo", "material", "MAT"),
                     "BOM Header Description": "drop", "EAN Code": ("seudo", "ean", "EAN"), "TO_Unidades": "drop", "TO_BOM_Unid": "drop"},
    },
    "TO_DIM_cliente": {
        "renombre": {"Sold to code": "sold_to"},
        "acciones": {"sold_to": ("seudo", "soldto", "CLI"), "Sold to": "drop", "TO_Unidades": "drop",
                     "Customer level 1 code": ("seudo", "cliente_nivel", "NIV"), "Customer level 1": "drop",
                     "Customer level 2 code": ("seudo", "cliente_nivel", "NIV"), "Customer level 2": "drop",
                     "Customer level 3 code": ("seudo", "cliente_nivel", "NIV"), "Customer level 3": "drop",
                     "Customer level 4 code": ("seudo", "cliente_nivel", "NIV"), "Customer level 4": "drop"},
    },
}

PATRON_HECHOS = re.compile(r"^(SO|INV|SIP|TO|TODOC|TOSRV|TOMETA)_(\d{4})_(\d{2})(?:_([ab]))?\.csv$", re.I)


# ==============================================================================
# UTILIDADES
# ==============================================================================
def log(msg=""):
    print(msg, flush=True)


def limpiar_nombre(c):
    """'03 - Date (All)'[Year] -> Year ; [SO_Unidades] -> SO_Unidades"""
    c = str(c).strip().strip('"')
    m = re.search(r"\[([^\]]+)\]$", c)
    return m.group(1) if m else c


def leer_csv(path):
    df = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""], encoding="utf-8-sig")
    df.columns = [limpiar_nombre(c) for c in df.columns]
    return df


def normalizar_codigo(serie):
    """Texto limpio; si es numérico, sin ceros a la izquierda ni '.0' (para que SAP '0000123' = '123')."""
    s = serie.astype("string").str.strip()
    s = s.str.replace(r"\.0+$", "", regex=True)
    num = s.str.fullmatch(r"\d+").fillna(False)
    s = s.where(~num, s.str.lstrip("0").replace("", "0"))
    return s


def tipar_hechos(df):
    df = df.rename(columns={c: RENOMBRE.get(c, c) for c in df.columns})
    for c in df.columns:
        if c in ("anio", "mes"):
            df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int16")
        elif c in UNIDADES or c in DINERO:
            df[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
        else:
            df[c] = normalizar_codigo(df[c])
    return df


# ==============================================================================
# ANONIMIZACIÓN
# ==============================================================================
class Anonimizador:
    def __init__(self, carpeta_privada):
        self.carpeta = carpeta_privada
        os.makedirs(carpeta_privada, exist_ok=True)
        self.ruta_cfg = os.path.join(carpeta_privada, "config_anonimizacion.json")
        if os.path.exists(self.ruta_cfg):
            cfg = json.load(open(self.ruta_cfg, encoding="utf-8"))
            log("Usando factores y clave existentes (privado/config_anonimizacion.json).")
        else:
            rnd = random.SystemRandom()
            cfg = {"clave_hmac": secrets.token_hex(32),
                   "factor_unidades": round(rnd.uniform(float(os.environ["FACTOR_MIN"]), float(os.environ["FACTOR_MAX"])), 6),
                   "factor_dinero": round(rnd.uniform(float(os.environ["FACTOR_MIN"]), float(os.environ["FACTOR_MAX"])), 6)}
            json.dump(cfg, open(self.ruta_cfg, "w", encoding="utf-8"), indent=2)
            log("Generé factores y clave nuevos en privado/config_anonimizacion.json (guárdalo; sin él no se puede revertir).")
        self.clave = bytes.fromhex(cfg["clave_hmac"])
        self.fu, self.fm = cfg["factor_unidades"], cfg["factor_dinero"]
        self.mapa = defaultdict(dict)   # espacio -> {original: seudónimo}

    def seudo(self, serie, espacio, prefijo):
        vals = serie.dropna().unique()
        m = self.mapa[espacio]
        for v in vals:
            if v not in m:
                h = hmac.new(self.clave, f"{espacio}|{v}".encode("utf-8"), hashlib.sha256).hexdigest()[:10].upper()
                m[v] = f"{prefijo}-{h}"
        return serie.map(m).astype("string")

    def hechos(self, df):
        out = df.copy()
        for c, (esp, pre) in SEUDO_HECHOS.items():
            if c in out.columns:
                out[c] = self.seudo(out[c], esp, pre)
        for c in out.columns:
            if c in UNIDADES:
                out[c] = out[c] * self.fu
            elif c in DINERO:
                out[c] = out[c] * self.fm
        return out

    def guardar_llave(self):
        filas = [(esp, o, s) for esp, m in self.mapa.items() for o, s in m.items()]
        pd.DataFrame(filas, columns=["espacio", "original", "seudonimo"]).to_csv(
            os.path.join(self.carpeta, "llave_seudonimos.csv"), index=False, encoding="utf-8-sig")
        colisiones = sum(len(m) - len(set(m.values())) for m in self.mapa.values())
        return len(filas), colisiones


# ==============================================================================
# ESCRITURA PARQUET POR AÑO (incremental, poca memoria)
# ==============================================================================
class Escritor:
    def __init__(self, raiz):
        self.raiz = raiz
        self.writers, self.schemas = {}, {}

    def escribir(self, dataset, anio, df):
        if df.empty:
            return
        carpeta = os.path.join(self.raiz, dataset)
        os.makedirs(carpeta, exist_ok=True)
        clave = (dataset, int(anio))
        tabla = pa.Table.from_pandas(df, preserve_index=False)
        if dataset in self.schemas:
            tabla = tabla.cast(self.schemas[dataset], safe=False)
        else:
            self.schemas[dataset] = tabla.schema
        if clave not in self.writers:
            self.writers[clave] = pq.ParquetWriter(os.path.join(carpeta, f"{dataset}_{int(anio)}.parquet"),
                                                   self.schemas[dataset], compression="snappy")
        self.writers[clave].write_table(tabla)

    def cerrar(self):
        for w in self.writers.values():
            w.close()


# ==============================================================================
# PROCESO
# ==============================================================================
def es_colombia(serie):
    s = serie.astype("string").str.lower()
    return s.str.contains("colom", na=False) | s.str.fullmatch("col", na=False) | s.str.fullmatch("co", na=False)


def procesar_dimensiones(entrada, an, esc_o, esc_a, rep):
    ids = {}
    for nombre, spec in DIMENSIONES.items():
        rutas = glob.glob(os.path.join(entrada, f"{nombre}.csv"))
        if not rutas:
            rep["dims"].append((nombre, "NO ENCONTRADO", 0, 0))
            log(f"  [AVISO] Falta {nombre}.csv")
            continue
        df = leer_csv(rutas[0]).rename(columns=spec["renombre"])
        n0 = len(df)
        if spec.get("filtro_pais") and spec["filtro_pais"] in df.columns:
            df = df[es_colombia(df[spec["filtro_pais"]])]
        # códigos normalizados (para cruzar con hechos)
        for col, acc in spec["acciones"].items():
            if isinstance(acc, tuple) and col in df.columns:
                df[col] = normalizar_codigo(df[col])
        df = df.drop_duplicates()
        if nombre == "DIM_tienda":
            ids["tienda"] = set(df["sk_tienda"].dropna())
        if nombre == "DIM_producto":
            ids["producto"] = set(df["sk_producto"].dropna())
            ids["ean"] = set(df["EAN"].dropna()) if "EAN" in df.columns else set()
        if nombre == "DIM_cadena":
            ids["cadena"] = set(df["sk_cadena"].dropna())
        os.makedirs(os.path.join(esc_o.raiz, "dimensiones"), exist_ok=True)
        df.to_parquet(os.path.join(esc_o.raiz, "dimensiones", f"{nombre.lower()}.parquet"), index=False)
        anon = df.copy()
        for col, acc in spec["acciones"].items():
            if col not in anon.columns:
                continue
            if acc == "drop":
                anon = anon.drop(columns=[col])
            elif isinstance(acc, tuple):
                anon[col] = an.seudo(anon[col], acc[1], acc[2])
        os.makedirs(os.path.join(esc_a.raiz, "dimensiones"), exist_ok=True)
        anon.to_parquet(os.path.join(esc_a.raiz, "dimensiones", f"{nombre.lower()}.parquet"), index=False)
        rep["dims"].append((nombre, "ok", n0, len(df)))
        log(f"  {nombre}: {n0:,} filas leídas, {len(df):,} conservadas")
    return ids


def listar_hechos(entrada):
    archivos = defaultdict(list)
    for p in glob.glob(os.path.join(entrada, "*.csv")):
        m = PATRON_HECHOS.match(os.path.basename(p))
        if m:
            archivos[(m.group(1).upper(), int(m.group(2)), int(m.group(3)))].append(p)
    return archivos


def leer_mes(rutas, bloque):
    partes = [tipar_hechos(leer_csv(p)) for p in sorted(rutas)]
    df = pd.concat(partes, ignore_index=True) if len(partes) > 1 else partes[0]
    if len(partes) > 1:   # mes partido en quincenas: se suman los registros de la misma llave
        llaves = [c for c in BLOQUES[bloque]["llaves"] if c in df.columns]
        medidas = [c for c in df.columns if c in UNIDADES or c in DINERO]
        df = df.groupby(llaves, dropna=False, as_index=False)[medidas].sum(min_count=1)
    return df


def panel_mes(so, inv):
    llave = ["anio", "mes", "sk_cadena", "sk_tienda", "sk_producto"]
    a = None
    if so is not None and not so.empty:
        med = [c for c in so.columns if c in UNIDADES or c in DINERO]
        a = so.groupby(llave, dropna=False, as_index=False).agg(
            **{c: (c, lambda s: s.sum(min_count=1)) for c in med},
            tipo_periodo=("tipo_periodo", "first"), n_sold_to=("sold_to", "nunique"))
    b = None
    if inv is not None and not inv.empty:
        med = [c for c in inv.columns if c in UNIDADES or c in DINERO]
        b = inv.groupby(llave, dropna=False, as_index=False)[med].sum(min_count=1)
    if a is None and b is None:
        return pd.DataFrame()
    if a is None:
        p = b
    elif b is None:
        p = a
    else:
        p = a.merge(b, on=llave, how="outer")
    p["tiene_so"] = p["so_unidades"].notna() if "so_unidades" in p.columns else False
    p["tiene_inv"] = p["inv_tienda_unid"].notna() if "inv_tienda_unid" in p.columns else False
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", required=True, help="Carpeta con los CSV de la extracción")
    ap.add_argument("--salida", required=True, help="Carpeta donde se crean los parquets")
    ap.add_argument("--sin-panel", action="store_true", help="No construir el panel tienda×SKU×mes")
    args = ap.parse_args()

    os.makedirs(args.salida, exist_ok=True)
    an = Anonimizador(os.path.join(args.salida, "privado"))
    esc_o = Escritor(os.path.join(args.salida, "parquet_original"))
    esc_a = Escritor(os.path.join(args.salida, "parquet_anonimo"))
    rep = {"dims": [], "meses": [], "tot": defaultdict(lambda: defaultdict(float)), "integ": defaultdict(lambda: defaultdict(float)),
           "neg": defaultdict(lambda: defaultdict(int)), "soldto_so": set(), "soldto_sip": set(), "to_soldto": defaultdict(float)}

    log("=" * 70 + "\n1) Dimensiones\n" + "=" * 70)
    ids = procesar_dimensiones(args.entrada, an, esc_o, esc_a, rep)

    log("=" * 70 + "\n2) Hechos mes a mes\n" + "=" * 70)
    archivos = listar_hechos(args.entrada)
    if not archivos:
        sys.exit("No encontré archivos SO_/INV_/SIP_/TO_AAAA_MM.csv en la carpeta de entrada.")
    meses = sorted({(a, m) for (_, a, m) in archivos})
    for (anio, mes) in meses:
        datos = {}
        for bloque in BLOQUES:
            rutas = archivos.get((bloque, anio, mes))
            if not rutas:
                continue
            df = leer_mes(rutas, bloque)
            datos[bloque] = df
            nombre = BLOQUES[bloque]["nombre"]
            esc_o.escribir(nombre, anio, df)
            dfa = an.hechos(df)
            esc_a.escribir(nombre, anio, dfa)
            rep["meses"].append((bloque, anio, mes, len(df), len(rutas)))
            # totales (original y anonimizado) por año
            for c in df.columns:
                if c in UNIDADES or c in DINERO:
                    rep["tot"][(bloque, c)][("orig", anio)] += float(df[c].sum(skipna=True))
                    rep["tot"][(bloque, c)][("anon", anio)] += float(dfa[c].sum(skipna=True))
            # controles de calidad e integridad
            if bloque in ("SO", "INV"):
                med = "so_unidades" if bloque == "SO" else "inv_tienda_unid"
                if med in df.columns:
                    rep["neg"][bloque]["negativos"] += int((df[med] < 0).sum())
                    rep["neg"][bloque]["ceros"] += int((df[med] == 0).sum())
                    rep["neg"][bloque]["filas"] += len(df)
                    for dim, col in (("tienda", "sk_tienda"), ("producto", "sk_producto"), ("cadena", "sk_cadena")):
                        if dim in ids and col in df.columns:
                            fuera = ~df[col].isin(ids[dim])
                            rep["integ"][(bloque, dim)]["total"] += float(df[med].abs().sum(skipna=True))
                            rep["integ"][(bloque, dim)]["sin_match"] += float(df.loc[fuera, med].abs().sum(skipna=True))
                if bloque == "SO" and "sold_to" in df.columns:
                    rep["soldto_so"].update(df["sold_to"].dropna().unique())
            if bloque == "SIP" and "sold_to" in df.columns:
                rep["soldto_sip"].update(df["sold_to"].dropna().unique())
            if bloque == "TO":
                if "ean" in ids and "ean" in df.columns:
                    rep["integ"][("TO", "ean")]["total"] += float(df["to_venta_neta"].abs().sum(skipna=True))
                    rep["integ"][("TO", "ean")]["sin_match"] += float(df.loc[~df["ean"].isin(ids["ean"]), "to_venta_neta"].abs().sum(skipna=True))
                g = df.groupby("sold_to", dropna=False)["to_venta_neta"].sum()
                for k, v in g.items():
                    rep["to_soldto"][k] += float(v) if pd.notna(v) else 0.0
        if not args.sin_panel and ("SO" in datos or "INV" in datos):
            p = panel_mes(datos.get("SO"), datos.get("INV"))
            esc_o.escribir("panel_tienda", anio, p)
            esc_a.escribir("panel_tienda", anio, an.hechos(p))
        log(f"  {anio}-{mes:02d}: " + ", ".join(f"{b}={len(d):,}" for b, d in datos.items()))
    esc_o.cerrar()
    esc_a.cerrar()
    n_llave, colisiones = an.guardar_llave()

    # ------------------------------------------------------------------ reporte
    log("=" * 70 + "\n3) Reporte de validación\n" + "=" * 70)
    L = ["# Reporte de validación de la preparación de datos", "",
         f"- Factores (privados): unidades y dinero guardados en `privado/config_anonimizacion.json`.",
         f"- Seudónimos generados: {n_llave:,} · colisiones: {colisiones} (debe ser 0).", ""]
    L += ["## Dimensiones", "| Archivo | Estado | Filas leídas | Filas conservadas (Colombia) |", "|---|---|---|---|"]
    L += [f"| {a} | {b} | {c:,} | {d:,} |" for a, b, c, d in rep["dims"]]
    L += ["", "## Totales por año (original vs anonimizado)",
          "La razón anonimizado/original debe ser exactamente el factor de unidades o de dinero en todas las filas.", "",
          "| Bloque | Medida | Año | Original | Anonimizado | Razón |", "|---|---|---|---|---|---|"]
    for (bloque, c), d in sorted(rep["tot"].items()):
        for anio in sorted({a for (_, a) in d}):
            o, a = d[("orig", anio)], d[("anon", anio)]
            L.append(f"| {bloque} | {c} | {anio} | {o:,.2f} | {a:,.2f} | {a / o if o else 0:.6f} |")
    L += ["", "## Integridad entre hechos y dimensiones",
          "Porcentaje del volumen (en valor absoluto) cuyo código no aparece en la dimensión correspondiente.", "",
          "| Bloque | Dimensión | % del volumen sin match |", "|---|---|---|"]
    for (bloque, dim), d in sorted(rep["integ"].items()):
        pct = 100 * d["sin_match"] / d["total"] if d["total"] else 0
        L.append(f"| {bloque} | {dim} | {pct:.2f}% |")
    tot_to = sum(abs(v) for v in rep["to_soldto"].values())
    ligados_so = sum(abs(v) for k, v in rep["to_soldto"].items() if k in rep["soldto_so"])
    ligados_any = sum(abs(v) for k, v in rep["to_soldto"].items() if k in rep["soldto_so"] or k in rep["soldto_sip"])
    L += ["", "## Puente sell-in ↔ sell-out",
          f"- Sold-to distintos en Turnover: {len(rep['to_soldto']):,}; en el sell-out de SOLAR: {len(rep['soldto_so']):,}; en el sell-in de SOLAR (puente): {len(rep['soldto_sip']):,}.",
          f"- Venta neta de Turnover cuyo sold-to aparece en el sell-out: **{100 * ligados_so / tot_to if tot_to else 0:.1f}%**; en el sell-out o en el puente: **{100 * ligados_any / tot_to if tot_to else 0:.1f}%**.",
          "", "## Primeros controles de calidad", "| Bloque | Filas | Filas con unidades negativas | Filas con unidades en cero |", "|---|---|---|---|"]
    for bloque, d in rep["neg"].items():
        L.append(f"| {bloque} | {d['filas']:,} | {d['negativos']:,} ({100 * d['negativos'] / max(d['filas'], 1):.2f}%) | {d['ceros']:,} ({100 * d['ceros'] / max(d['filas'], 1):.2f}%) |")
    L += ["", "## Filas por bloque y mes", "| Bloque | Año | Mes | Filas | Archivos |", "|---|---|---|---|---|"]
    L += [f"| {b} | {a} | {m:02d} | {n:,} | {k} |" for b, a, m, n, k in rep["meses"]]
    ruta_rep = os.path.join(args.salida, "reporte_validacion.md")
    open(ruta_rep, "w", encoding="utf-8").write("\n".join(L) + "\n")
    log(f"Reporte: {ruta_rep}")
    log("\nListo.\n  parquet_original/  → solo para ti\n  parquet_anonimo/   → el que se comparte\n  privado/           → NUNCA compartir (factores, clave y equivalencias)")


if __name__ == "__main__":
    main()

