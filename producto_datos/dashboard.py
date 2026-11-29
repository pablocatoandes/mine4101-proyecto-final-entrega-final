import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

from calculo import RUTA_PARQUET, calcular_linea_base, cargar_predicciones

st.set_page_config(
    page_title="Línea Base A&P · Crecimiento Orgánico Sell-Out",
    layout="wide",
)

API_URL = "http://127.0.0.1:8000"


@st.cache_data
def cargar_parquet_local() -> pd.DataFrame:
    return cargar_predicciones()


def calcular_directo(
    df: pd.DataFrame,
    nivel: str,
    division: str,
    marca: str,
    cadena: str,
    p_desde: int,
    p_hasta: int,
    crec_real_manual: float | None,
) -> dict:
    # Mismo cálculo que la API (calculo.py), usado cuando la API no está levantada
    return calcular_linea_base(df, nivel, division, marca, cadena, p_desde, p_hasta, crec_real_manual)



st.title("Línea base A&P · Crecimiento orgánico del sell-out")
st.caption(
    "Prototipo funcional del producto de datos (Modelo ML + API REST FastAPI + Dashboard Streamlit). "
    "Cifras calculadas sobre datos anonimizados y seudonimizados."
)

if not RUTA_PARQUET.exists():
    st.error(f"No se encontró `predicciones_prueba.parquet` en: `{RUTA_PARQUET}`")
    st.stop()

df = cargar_parquet_local()
periodos = sorted(df["periodo"].unique().tolist())

col_izq, col_der = st.columns([1, 2.5], gap="large")

with col_izq:
    st.subheader("1. Nivel de campaña")
    nivel = st.radio(
        "Selecciona el nivel",
        ["Nacional por marca", "Cadena x marca"],
        help="La marca nacional se construye agregando las predicciones por cadena y marca.",
    )

    st.subheader("2. ¿Qué se intervino?")
    divisiones = ["Todas"] + sorted(df["division"].unique().tolist())
    division = st.selectbox("División", divisiones)

    df_div = df if division == "Todas" else df[df["division"] == division]
    marcas = ["Todas"] + sorted(df_div["Brand"].unique().tolist())
    marca = st.selectbox("Marca", marcas)

    cadena = "Todas"
    if nivel == "Cadena x marca":
        df_mar = df_div if marca == "Todas" else df_div[df_div["Brand"] == marca]
        cadenas = ["Todas"] + sorted(df_mar["sk_cadena"].unique().tolist())
        cadena = st.selectbox("Cadena", cadenas)

    st.subheader("3. Periodo de campaña")
    p_desde, p_hasta = st.select_slider(
        "Rango de periodos (AAAAMM)",
        options=periodos,
        value=(min(periodos), max(periodos)),
    )

    st.subheader("Resultado observado (opcional)")
    usar_manual = st.checkbox("Ingresar crecimiento real interanual (%)")
    crec_manual = (
        st.number_input("Crecimiento real sell-out (%)", value=14.0, step=0.5)
        if usar_manual
        else None
    )

    usar_api = st.checkbox("Consultar vía API REST (FastAPI)", value=True)
    st.button("Calcular línea base", type="primary", use_container_width=True)

with col_der:
    resultado = None
    if usar_api:
        try:
            params = {
                "nivel": nivel,
                "division": division,
                "marca": marca,
                "cadena": cadena if nivel == "Cadena x marca" else "Todas",
                "periodo_desde": p_desde,
                "periodo_hasta": p_hasta,
            }
            if crec_manual is not None:
                params["crecimiento_real_pct"] = crec_manual
            resp = requests.get(f"{API_URL}/linea-base", params=params, timeout=3)
            if resp.status_code == 200:
                resultado = resp.json()
            else:
                st.warning(f"La API respondió con estado {resp.status_code}; se usa cálculo local directo.")
        except requests.exceptions.RequestException:
            st.info(
                "API FastAPI no iniciada en el puerto 8000: mostrando cálculo directo desde el parquet. "
                "Para probar la API activa, corre `python -m uvicorn api:app --reload` en otra terminal."
            )

    if resultado is None:
        resultado = calcular_directo(
            df, nivel, division, marca, cadena, p_desde, p_hasta, crec_manual
        )

    if not resultado:
        st.warning("No hay datos disponibles para la combinación seleccionada.")
    else:
        tab1, tab2 = st.tabs(["Resultado y gráfica", "Explicación y descarga"])

        with tab1:
            st.markdown(f"### {nivel} · `{division}` · `{marca}` ({p_desde}–{p_hasta})")
            m1, m2, m3 = st.columns(3)
            m1.metric(
                "Crecimiento orgánico esperado",
                f"{resultado['crecimiento_organico_esperado_pct']:+.1f}%",
                f"Rango P10–P90: {resultado['rango_p10_pct']:+.1f}% a {resultado['rango_p90_pct']:+.1f}%",
            )
            m2.metric(
                "Crecimiento real",
                f"{resultado['crecimiento_real_pct']:+.1f}%",
                "Sell-out comparable",
            )
            m3.metric(
                "Incremental atribuible",
                f"{resultado['incremental_atribuible_pts']:+.1f} pts",
                resultado["estado_rango"],
            )

            serie_df = pd.DataFrame(resultado["serie_mensual"])
            if not serie_df.empty:
                serie_df["periodo_str"] = serie_df["periodo"].astype(str)
                fig = go.Figure()
                fig.add_trace(
                    go.Scatter(
                        x=serie_df["periodo_str"],
                        y=serie_df["rango_p90_pct"],
                        mode="lines",
                        line=dict(width=0),
                        showlegend=False,
                    )
                )
                fig.add_trace(
                    go.Scatter(
                        x=serie_df["periodo_str"],
                        y=serie_df["rango_p10_pct"],
                        mode="lines",
                        line=dict(width=0),
                        fill="tonexty",
                        fillcolor="rgba(46, 139, 87, 0.18)",
                        name="Rango P10–P90",
                    )
                )
                fig.add_trace(
                    go.Scatter(
                        x=serie_df["periodo_str"],
                        y=serie_df["crec_base_pct"],
                        mode="lines+markers",
                        name="Línea base orgánica (%)",
                        line=dict(dash="dash", color="#1f77b4"),
                    )
                )
                fig.add_trace(
                    go.Scatter(
                        x=serie_df["periodo_str"],
                        y=serie_df["crec_real_pct"],
                        mode="lines+markers",
                        name="Crecimiento real (%)",
                        line=dict(color="#d95f02", width=3),
                    )
                )
                fig.update_xaxes(type="category")
                fig.update_layout(
                    title="Crecimiento interanual mensual: real frente a línea base (%)",
                    xaxis_title="Periodo",
                    yaxis_title="Crecimiento (%)",
                    height=380,
                )
                st.plotly_chart(fig, use_container_width=True)

        with tab2:
            st.markdown(
                """
                - **Uso ejecutivo:** Este resultado es un insumo analítico; la decisión presupuestal final recae en los equipos de negocio y finanzas.
                - **Privacidad y anonimización:** Se emplean ventas agregadas con códigos seudonimizados y factores de anonimización sin exponer información sensible entre cadenas.
                - **Disponibilidad de datos:** En este entorno se cargan las predicciones del periodo de prueba (`predicciones_prueba.parquet`) generadas por el modelo ganador (Random Forest).
                """
            )
            serie_df = pd.DataFrame(resultado["serie_mensual"])
            csv_bytes = serie_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="Descargar resultado (CSV)",
                data=csv_bytes,
                file_name=f"linea_base_{division}_{marca}_{p_desde}_{p_hasta}.csv",
                mime="text/csv",
                use_container_width=False,
            )