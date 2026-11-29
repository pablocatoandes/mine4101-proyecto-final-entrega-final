from typing import Optional

from fastapi import FastAPI, HTTPException, Query

from calculo import RUTA_MODELO, RUTA_PARQUET, calcular_linea_base, cargar_predicciones, rango_nacional

app = FastAPI(
    title="API Línea Base A&P - Crecimiento Orgánico Sell-Out",
    description="Servicio REST para consultar la línea base orgánica, rango P10-P90 e incremental de campañas.",
    version="1.1.0",
)


def cargar_datos():
    try:
        return cargar_predicciones()
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.on_event("startup")
def precargar_modelo():
    # Carga una sola vez los rangos calibrados del modelo
    if RUTA_MODELO.exists():
        rango_nacional()


@app.get("/health")
def health():
    return {
        "status": "ok",
        "parquet_encontrado": RUTA_PARQUET.exists(),
        "modelo_encontrado": RUTA_MODELO.exists(),
        "ruta": str(RUTA_PARQUET),
    }


@app.get("/catalogo")
def catalogo():
    df = cargar_datos()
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
    resultado = calcular_linea_base(
        cargar_datos(), nivel, division, marca, cadena, periodo_desde, periodo_hasta, crecimiento_real_pct
    )
    if not resultado:
        raise HTTPException(status_code=404, detail="No hay registros para los filtros seleccionados.")
    return resultado
