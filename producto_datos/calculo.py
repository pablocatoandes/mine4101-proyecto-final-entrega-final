"""Cálculo de la línea base, su rango P10–P90 y el incremental, compartido por la API y el dashboard.

El rango sale de los artefactos del modelo (modelos/linea_base.joblib), calibrados en validación
en 04_modelado, igual que en el notebook:
- Nacional por marca: error nacional fuera de muestra por tamaño de marca (rango_nacional, cortes_tamano),
  aplicado alrededor de la venta esperada de cada marca y mes.
- Cadena x marca: cuantiles P10 y P90 de cada combinación (ya conformalizados), en logaritmo.
Al agregar varias marcas o meses se suman los límites de cada uno, una aproximación conservadora
(los cuantiles no se suman exactamente), que da un rango algo más ancho que el real.
"""
import sys
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

RUTA_BASE = Path(__file__).resolve().parent.parent
RUTA_PARQUET = RUTA_BASE / "modelos" / "predicciones_prueba.parquet"
RUTA_MODELO = RUTA_BASE / "modelos" / "linea_base.joblib"

# Nombres genéricos de las divisiones: las siglas internas de origen no se muestran (acuerdo de anonimización).
NOMBRES_DIVISION = {"CPD": "Consumo masivo", "LDB": "Dermocosmética", "PPD": "Profesionales"}


def cargar_predicciones() -> pd.DataFrame:
    if not RUTA_PARQUET.exists():
        raise FileNotFoundError(f"No se encontró el archivo en: {RUTA_PARQUET}")
    df = pd.read_parquet(RUTA_PARQUET)
    df["Brand"] = df["Brand"].astype(str)
    df["sk_cadena"] = df["sk_cadena"].astype(str)
    df["division"] = df["division"].astype(str).replace(NOMBRES_DIVISION)
    df["periodo"] = df["periodo"].astype(int)
    return df


@lru_cache(maxsize=1)
def rango_nacional() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cortes de tamaño y errores P10/P90 (log) por tamaño de marca, aprendidos en validación."""
    # El modelo serializado referencia el módulo src/preparacion.py
    sys.path.insert(0, str(RUTA_BASE / "src"))
    artefactos = joblib.load(RUTA_MODELO)
    tabla = artefactos["rango_nacional"]
    return (
        np.asarray(artefactos["cortes_tamano"], dtype=float),
        tabla["p10_error_log"].to_numpy(dtype=float),
        tabla["p90_error_log"].to_numpy(dtype=float),
    )


def _limites(filtro: pd.DataFrame, nivel: str) -> pd.DataFrame:
    """Unidades del año anterior, esperadas, reales y límites P10/P90 en unidades, por fila agregada."""
    columnas = ["so_unidades", "unidades_anio_anterior", "esperada"]
    if nivel == "Cadena x marca":
        g = filtro.copy()
        g["inferior"] = g["unidades_anio_anterior"] * np.exp(g["p10"])
        g["superior"] = g["unidades_anio_anterior"] * np.exp(g["p90"])
        return g[["periodo"] + columnas + ["inferior", "superior"]]

    g = filtro.groupby(["periodo", "Brand"], as_index=False)[columnas].sum()
    cortes, p10_err, p90_err = rango_nacional()
    tamano = np.digitize(g["unidades_anio_anterior"], cortes)
    g["inferior"] = g["esperada"] * np.exp(p10_err[tamano])
    g["superior"] = g["esperada"] * np.exp(p90_err[tamano])
    return g


def _pct(numerador, base):
    return np.where(base > 0, (numerador / base - 1) * 100, 0.0)


def calcular_linea_base(
    df: pd.DataFrame,
    nivel: str,
    division: str | None,
    marca: str | None,
    cadena: str | None,
    periodo_desde: int | None,
    periodo_hasta: int | None,
    crecimiento_real_pct: float | None,
) -> dict:
    filtro = df
    if division and division != "Todas":
        filtro = filtro[filtro["division"] == division]
    if marca and marca != "Todas":
        filtro = filtro[filtro["Brand"] == marca]
    if nivel == "Cadena x marca" and cadena and cadena != "Todas":
        filtro = filtro[filtro["sk_cadena"] == cadena]
    if periodo_desde is not None:
        filtro = filtro[filtro["periodo"] >= periodo_desde]
    if periodo_hasta is not None:
        filtro = filtro[filtro["periodo"] <= periodo_hasta]
    if filtro.empty:
        return {}

    filas = _limites(filtro, nivel)
    total = filas[["so_unidades", "unidades_anio_anterior", "esperada", "inferior", "superior"]].sum()
    base = total["unidades_anio_anterior"]

    esperado_pct = float(_pct(total["esperada"], base))
    observado_pct = float(_pct(total["so_unidades"], base))
    p10_pct = float(_pct(total["inferior"], base))
    p90_pct = float(_pct(total["superior"], base))
    real_pct = float(crecimiento_real_pct) if crecimiento_real_pct is not None else observado_pct

    if real_pct > p90_pct:
        estado = "Por encima del rango orgánico"
    elif real_pct < p10_pct:
        estado = "Por debajo del rango orgánico"
    else:
        estado = "Dentro del rango: no distinguible de la base"

    serie = filas.groupby("periodo", as_index=False).sum(numeric_only=True).sort_values("periodo")
    serie["crec_real_pct"] = _pct(serie["so_unidades"], serie["unidades_anio_anterior"])
    serie["crec_base_pct"] = _pct(serie["esperada"], serie["unidades_anio_anterior"])
    serie["rango_p10_pct"] = _pct(serie["inferior"], serie["unidades_anio_anterior"])
    serie["rango_p90_pct"] = _pct(serie["superior"], serie["unidades_anio_anterior"])
    serie = serie[["periodo", "so_unidades", "unidades_anio_anterior", "esperada",
                   "crec_real_pct", "crec_base_pct", "rango_p10_pct", "rango_p90_pct"]]

    return {
        "nivel": nivel,
        "crecimiento_organico_esperado_pct": round(esperado_pct, 2),
        "rango_p10_pct": round(p10_pct, 2),
        "rango_p90_pct": round(p90_pct, 2),
        "crecimiento_real_pct": round(real_pct, 2),
        "incremental_atribuible_pts": round(real_pct - esperado_pct, 2),
        "estado_rango": estado,
        "serie_mensual": serie.round(2).to_dict(orient="records"),
    }
