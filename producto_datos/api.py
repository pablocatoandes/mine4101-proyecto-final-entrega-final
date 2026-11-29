from pathlib import Path
from typing import Optional
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query

app = FastAPI(
    title="API Línea Base A&P - Crecimiento Orgánico Sell-Out",
    description="Servicio REST para consultar la línea base orgánica, rango P10-P90 e incremental de campañas.",
    version="1.0.0",
)

RUTA_BASE = Path(__file__).resolve().parent.parent
RUTA_PARQUET = RUTA_BASE / "predicciones_prueba.parquet"


def cargar_datos() -> pd.DataFrame:
    if not RUTA_PARQUET.exists():
        raise FileNotFoundError(f"No se encontró el archivo en: {RUTA_PARQUET}")
    df = pd.read_parquet(RUTA_PARQUET)
    df["Brand"] = df["Brand"].astype(str)
    df["sk_cadena"] = df["sk_cadena"].astype(str)
    df["division"] = df["division"].astype(str)
    df["periodo"] = df["periodo"].astype(int)
    return df


@app.get("/health")
def health():
    existe = RUTA_PARQUET.exists()
    return {"status": "ok", "parquet_encontrado": existe, "ruta": str(RUTA_PARQUET)}


@app.get("/catalogo")
def catalogo():
    try:
        df = cargar_datos()
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return {
        "divisiones": sorted(df["division"].dropna().unique().tolist()),
        "marcas": sorted(df["Brand"].dropna().unique().tolist()),
        "cadenas": sorted(df["sk_cadena"].dropna().unique().tolist()),
        "periodos": sorted(df["periodo"].dropna().unique().tolist()),
        "total_registros": int(len(df)),
    }


@app.get("/linea-base")
def consultar_linea_base(
    nivel: str = Query("Nacional por marca", description="Nacional por marca o Cadena x marca"),
    division: Optional[str] = Query(None),
    marca: Optional[str] = Query(None),
    cadena: Optional[str] = Query(None),
    periodo_desde: Optional[int] = Query(None),
    periodo_hasta: Optional[int] = Query(None),
    crecimiento_real_pct: Optional[float] = Query(
        None, description="Crecimiento real interanual ingresado por el usuario (%)"
    ),
):
    try:
        df = cargar_datos()
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    filtro = df.copy()
    if division and division != "Todas":
        filtro = filtro[filtro["division"] == division]
    if marca and marca != "Todas":
        filtro = filtro[filtro["Brand"] == marca]
    if cadena and cadena != "Todas":
        filtro = filtro[filtro["sk_cadena"] == cadena]
    if periodo_desde is not None:
        filtro = filtro[filtro["periodo"] >= periodo_desde]
    if periodo_hasta is not None:
        filtro = filtro[filtro["periodo"] <= periodo_hasta]

    if filtro.empty:
        raise HTTPException(status_code=404, detail="No hay registros para los filtros seleccionados.")

    if nivel == "Cadena x marca":
        agrupado = (
            filtro.groupby(["periodo", "division", "Brand", "sk_cadena"], as_index=False)[
                ["so_unidades", "unidades_anio_anterior", "esperada"]
            ]
            .sum()
        )
        # Rango aproximado en crecimiento a partir de p10 y p90 en logaritmo
        p10_prom = float(np.expm1(filtro["p10"].mean()) * 100)
        p90_prom = float(np.expm1(filtro["p90"].mean()) * 100)
    else:
        # Nacional por marca (o agregado de las marcas/divisiones filtradas)
        agrupado = (
            filtro.groupby(["periodo", "division", "Brand"], as_index=False)[
                ["so_unidades", "unidades_anio_anterior", "esperada"]
            ]
            .sum()
        )
        # Error logarítmico nacional por marca-periodo para estimar rango P10-P90
        err_log = np.log(
            np.clip(agrupado["so_unidades"], 1e-6, None)
            / np.clip(agrupado["esperada"], 1e-6, None)
        )
        p10_prom = float(np.expm1(np.percentile(err_log, 10)) * 100)
        p90_prom = float(np.expm1(np.percentile(err_log, 90)) * 100)

    base_total = float(agrupado["unidades_anio_anterior"].sum())
    esperada_total = float(agrupado["esperada"].sum())
    real_total = float(agrupado["so_unidades"].sum())

    crec_esperado_pct = float(((esperada_total / base_total) - 1) * 100) if base_total > 0 else 0.0
    crec_observado_pct = float(((real_total / base_total) - 1) * 100) if base_total > 0 else 0.0

    crec_comparado_pct = (
        float(crecimiento_real_pct) if crecimiento_real_pct is not None else crec_observado_pct
    )
    incremental_pts = round(crec_comparado_pct - crec_esperado_pct, 2)

    if crec_comparado_pct > p90_prom:
        estado_rango = "Por encima del rango orgánico"
    elif crec_comparado_pct < p10_prom:
        estado_rango = "Por debajo del rango orgánico"
    else:
        estado_rango = "Dentro del rango: no distinguible de la base"

    serie = (
        agrupado.groupby("periodo", as_index=False)[
            ["so_unidades", "unidades_anio_anterior", "esperada"]
        ]
        .sum()
        .sort_values("periodo")
    )
    serie["crec_real_pct"] = ((serie["so_unidades"] / serie["unidades_anio_anterior"]) - 1) * 100
    serie["crec_base_pct"] = ((serie["esperada"] / serie["unidades_anio_anterior"]) - 1) * 100
    serie["rango_p10_pct"] = p10_prom
    serie["rango_p90_pct"] = p90_prom

    return {
        "nivel": nivel,
        "crecimiento_organico_esperado_pct": round(crec_esperado_pct, 2),
        "rango_p10_pct": round(p10_prom, 2),
        "rango_p90_pct": round(p90_prom, 2),
        "crecimiento_real_pct": round(crec_comparado_pct, 2),
        "incremental_atribuible_pts": incremental_pts,
        "estado_rango": estado_rango,
        "serie_mensual": serie.round(2).to_dict(orient="records"),
    }