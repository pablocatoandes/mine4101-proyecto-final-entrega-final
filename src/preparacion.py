"""Pipeline reproducible de preparación de datos para la línea base orgánica.

Reproduce de forma idéntica las transformaciones de `notebooks/03_preparacion_datos.ipynb`
para que los datos nuevos se preparen igual que los de entrenamiento.

Dos etapas:

1. `ConstructorPanel`: convierte las fuentes crudas (sell-out, maestro de productos y sell-in)
   en el panel cadena × marca × mes con la variable objetivo y las variables explicativas.
   En `fit` aprende, solo con meses de entrenamiento, el precio de lista, el umbral de tamaño,
   los límites del índice de precio y el eje de cada marca. `transform` aplica esas reglas
   aprendidas a cualquier periodo, y `filas_para_estimar` construye las filas de meses futuros
   que todavía no tienen venta, para que el modelo calcule su línea base.
2. `crear_preprocesador`: pipeline de scikit-learn (recorte de atípicos, escalado, imputación y
   codificación) que se ajusta dentro de cada pipeline de modelo.

Regla de rezago: toda variable del mes t usa información hasta t - 3, salvo las de efecto base
(`crec_lag12` y `estacionalidad_marca_lag12`), que miran el mismo mes del año anterior y sus vecinos
(t - 7 a t - 17), también conocidos antes de diseñar la campaña.
"""

import os

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.model_selection import KFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler, TargetEncoder

CLAVES = ["sk_cadena", "Brand"]
NUMERICAS = ["crec_lag3", "crec_3m_lag3", "crec_6m_lag3", "crec_12m_lag3", "aceleracion_lag3",
             "volatilidad_crec_6m_lag3", "cv_unidades_6m_lag3", "log_tamano_lag3", "crec_lag12",
             "precio_relativo_lag3", "cambio_precio_lag3", "pct_lanzamientos_lag3",
             "crec_marca_3m_lag3", "crec_cadena_3m_lag3", "estacionalidad_marca_lag12"]
CATEGORICAS = ["division", "eje", "mes", "sk_cadena", "Brand"]
COLUMNAS_SALIDA = ["sk_cadena", "Brand", "periodo", "t", "so_unidades", "unidades_anio_anterior", "y"] + NUMERICAS + ["division", "eje", "mes"]


def periodo_a_t(periodo):
    """Convierte AAAAMM en un índice mensual consecutivo."""
    return (periodo // 100) * 12 + periodo % 100 - 1


def _positivo(serie):
    return serie.where(serie > 0)


def cargar_fuentes(ruta, hasta_periodo=None):
    """Lee las fuentes anonimizadas. `hasta_periodo` simula la información disponible en una fecha."""
    if not os.path.isdir(f"{ruta}/sellout"):
        raise FileNotFoundError(f"No se encuentra '{ruta}/sellout'. Copie la carpeta parquet_anonimo en la raíz del repositorio (ver README).")
    sellout = pd.read_parquet(f"{ruta}/sellout", columns=["anio", "mes", "sk_cadena", "sk_tienda", "sk_producto", "tipo_periodo", "so_unidades", "so_valor"])
    productos = pd.read_parquet(f"{ruta}/dimensiones/dim_producto.parquet", columns=["sk_producto", "EAN", "Brand", "DIVISION", "Axe"])
    sellin = pd.read_parquet(f"{ruta}/sellin_turnover", columns=["anio", "mes", "ean", "to_unidades", "to_venta_bruta"])
    if hasta_periodo is not None:
        sellout = sellout[sellout["anio"].astype(int) * 100 + sellout["mes"].astype(int) <= hasta_periodo]
        sellin = sellin[sellin["anio"].astype(int) * 100 + sellin["mes"].astype(int) <= hasta_periodo]
    return {"sellout": sellout, "productos": productos, "sellin": sellin}


class ConstructorPanel(BaseEstimator):
    """Construye el panel cadena × marca × mes a partir de las fuentes crudas.

    Parámetros aprendidos en `fit` (solo con meses objetivo anteriores a `inicio_prueba`, es decir, entrenamiento):
    `precio_lista_`, `umbral_tamano_`, `limites_indice_`, `eje_marca_` y `division_marca_`.
    """

    def __init__(self, inicio_prueba=202601, rezago=3, percentil_umbral=0.20,
                 percentiles_indice=(0.01, 0.99), anio_precio_lista=2024):
        self.inicio_prueba = inicio_prueba
        self.rezago = rezago
        self.percentil_umbral = percentil_umbral
        self.percentiles_indice = percentiles_indice
        self.anio_precio_lista = anio_precio_lista

    # Limpieza determinista (no aprende de los datos)
    def _limpiar(self, fuentes):
        so = fuentes["sellout"].copy()
        productos = fuentes["productos"]
        so[["sk_cadena", "sk_tienda", "sk_producto", "tipo_periodo"]] = so[["sk_cadena", "sk_tienda", "sk_producto", "tipo_periodo"]].astype("category")
        so["periodo"] = so["anio"].astype(int) * 100 + so["mes"].astype(int)
        so["t"] = periodo_a_t(so["periodo"])
        so["Brand"] = so["sk_producto"].map(productos.set_index("sk_producto")["Brand"]).astype("category")
        so.loc[so["so_valor"] <= 0, "so_valor"] = np.nan
        return so[so["Brand"].notna()]

    # Tiendas comparables y panel (no aprende de los datos)
    def _panel(self, so):
        tienda_mes = so.groupby(["sk_tienda", "periodo"], observed=True)["so_unidades"].sum().reset_index()
        activas = tienda_mes[tienda_mes["so_unidades"] > 0][["sk_tienda", "periodo"]]
        comparables = activas.merge(activas.assign(periodo=activas["periodo"] + 100), on=["sk_tienda", "periodo"])
        tienda_marca = so.groupby(["sk_cadena", "sk_tienda", "Brand", "periodo"], observed=True)["so_unidades"].sum().reset_index()
        actual = tienda_marca.merge(comparables, on=["sk_tienda", "periodo"])
        anterior = (tienda_marca.assign(periodo=tienda_marca["periodo"] + 100)
                    .merge(comparables, on=["sk_tienda", "periodo"])
                    .rename(columns={"so_unidades": "unidades_anio_anterior"}))
        panel = (actual.merge(anterior, on=["sk_cadena", "sk_tienda", "Brand", "periodo"], how="outer")
                 .fillna({"so_unidades": 0, "unidades_anio_anterior": 0})
                 .groupby(["sk_cadena", "Brand", "periodo"], observed=True)[["so_unidades", "unidades_anio_anterior"]].sum()
                 .reset_index())
        panel["t"] = periodo_a_t(panel["periodo"])
        panel[CLAVES] = panel[CLAVES].astype(str)
        return panel

    def _indice_precio(self, so):
        precio = so["sk_producto"].map(self.productos_ean_).map(self.precio_lista_).astype(float)
        con_precio = so["so_valor"].notna() & precio.notna() & (so["so_unidades"] > 0)
        base = so.loc[con_precio, CLAVES + ["t", "so_unidades", "so_valor"]].assign(valor_lista=so.loc[con_precio, "so_unidades"] * precio[con_precio])
        indice = base.groupby(CLAVES + ["t"], observed=True)[["so_valor", "valor_lista"]].sum().reset_index()
        indice["indice"] = indice["so_valor"] / indice["valor_lista"]
        indice[CLAVES] = indice[CLAVES].astype(str)
        return indice[CLAVES + ["t", "indice"]]

    def fit(self, fuentes, y=None):
        so = self._limpiar(fuentes)
        t_prueba = periodo_a_t(self.inicio_prueba)

        sellin = fuentes["sellin"]
        sellin = sellin[(sellin["anio"].astype(int) == self.anio_precio_lista) & (sellin["to_unidades"] > 0) & (sellin["to_venta_bruta"] > 0)]
        self.precio_lista_ = sellin.groupby("ean")["to_venta_bruta"].sum() / sellin.groupby("ean")["to_unidades"].sum()
        self.productos_ean_ = fuentes["productos"].set_index("sk_producto")["EAN"]

        panel = self._panel(so)
        activas = panel[(panel["so_unidades"] > 0) & (panel["unidades_anio_anterior"] > 0) & (panel["periodo"] < self.inicio_prueba)]
        self.umbral_tamano_ = activas["unidades_anio_anterior"].quantile(self.percentil_umbral)

        indice = self._indice_precio(so)
        self.limites_indice_ = indice.loc[indice["t"] + self.rezago < t_prueba, "indice"].quantile(list(self.percentiles_indice)).to_numpy()

        productos = fuentes["productos"].set_index("sk_producto")
        entrenamiento = so[so["t"] < t_prueba]
        eje = (entrenamiento.assign(Axe=entrenamiento["sk_producto"].map(productos["Axe"]))
               .groupby(["Brand", "Axe"], observed=True)["so_unidades"].sum().reset_index()
               .sort_values("so_unidades").drop_duplicates("Brand", keep="last").set_index("Brand")["Axe"])
        eje.index = eje.index.astype(str)
        self.eje_marca_ = eje
        self.division_marca_ = fuentes["productos"].dropna(subset=["Brand"]).groupby("Brand")["DIVISION"].agg(lambda s: s.mode().iloc[0])
        return self

    def _variables(self, so, panel, filas):
        """Agrega a `filas` (CLAVES + t + periodo) las variables con información hasta t - rezago."""
        r = self.rezago
        llaves = CLAVES + ["t"]

        # Historia de la combinación: inercia, medias móviles, volatilidad y tamaño
        historia = filas[llaves].drop_duplicates()
        for k in range(r, r + 12):
            historia = historia.merge(panel[llaves + ["so_unidades", "unidades_anio_anterior"]]
                                      .assign(t=panel["t"] + k)
                                      .rename(columns={"so_unidades": f"u_{k}", "unidades_anio_anterior": f"a_{k}"}),
                                      on=llaves, how="left")
        for nombre, largo in [("crec_lag3", 1), ("crec_3m_lag3", 3), ("crec_6m_lag3", 6), ("crec_12m_lag3", 12)]:
            meses = range(r, r + largo)
            historia[nombre] = np.log(_positivo(historia[[f"u_{k}" for k in meses]].sum(axis=1, min_count=largo))
                                      / _positivo(historia[[f"a_{k}" for k in meses]].sum(axis=1, min_count=largo)))
        historia["aceleracion_lag3"] = historia["crec_3m_lag3"] - historia["crec_6m_lag3"]
        crec_mensual = pd.concat([np.log(_positivo(historia[f"u_{k}"]) / _positivo(historia[f"a_{k}"])) for k in range(r, r + 6)], axis=1)
        historia["volatilidad_crec_6m_lag3"] = crec_mensual.std(axis=1).where(crec_mensual.notna().sum(axis=1) >= 4)
        unidades_6m = historia[[f"u_{k}" for k in range(r, r + 6)]]
        historia["cv_unidades_6m_lag3"] = (unidades_6m.std(axis=1) / unidades_6m.mean(axis=1)).where(unidades_6m.notna().sum(axis=1) >= 4)
        historia["log_tamano_lag3"] = np.log(_positivo(historia[[f"u_{r}", f"u_{r + 1}", f"u_{r + 2}"]].mean(axis=1)))
        variables_historia = ["crec_lag3", "crec_3m_lag3", "crec_6m_lag3", "crec_12m_lag3", "aceleracion_lag3",
                              "volatilidad_crec_6m_lag3", "cv_unidades_6m_lag3", "log_tamano_lag3"]
        filas = filas.merge(historia[llaves + variables_historia], on=llaves, how="left")

        # Efecto base: crecimiento del mismo mes del año anterior
        activas = panel[(panel["so_unidades"] > 0) & (panel["unidades_anio_anterior"] > 0)]
        filas = filas.merge(activas.assign(crec_lag12=np.log(activas["so_unidades"] / activas["unidades_anio_anterior"]),
                                           t=activas["t"] + 12)[llaves + ["crec_lag12"]], on=llaves, how="left")

        # Precio: índice frente al precio de lista, recortado con límites de entrenamiento
        indice = self._indice_precio(so)
        indice["indice"] = indice["indice"].clip(self.limites_indice_[0], self.limites_indice_[1])
        indice = indice.merge(indice.assign(t=indice["t"] + 12).rename(columns={"indice": "indice_anio_anterior"}), on=llaves, how="left")
        indice["cambio_precio_lag3"] = np.log(indice["indice"] / indice["indice_anio_anterior"])
        indice["precio_relativo_lag3"] = np.log(indice["indice"] / indice.groupby(["Brand", "t"])["indice"].transform("median"))
        filas = filas.merge(indice[llaves + ["precio_relativo_lag3", "cambio_precio_lag3"]].assign(t=indice["t"] + r), on=llaves, how="left")

        # Contexto de mercado: marca en todas las cadenas y cadena con todas las marcas
        for nivel, nombre in [("Brand", "crec_marca_3m_lag3"), ("sk_cadena", "crec_cadena_3m_lag3")]:
            total = panel.groupby([nivel, "t"])[["so_unidades", "unidades_anio_anterior"]].sum().reset_index()
            filas_nivel = filas[[nivel, "t"]].drop_duplicates()
            for k in range(r, r + 3):
                filas_nivel = filas_nivel.merge(total.assign(t=total["t"] + k).rename(columns={"so_unidades": f"u_{k}", "unidades_anio_anterior": f"a_{k}"}),
                                                on=[nivel, "t"], how="left")
            filas_nivel[nombre] = np.log(_positivo(filas_nivel[[f"u_{k}" for k in range(r, r + 3)]].sum(axis=1, min_count=3))
                                         / _positivo(filas_nivel[[f"a_{k}" for k in range(r, r + 3)]].sum(axis=1, min_count=3)))
            filas = filas.merge(filas_nivel[[nivel, "t", nombre]], on=[nivel, "t"], how="left")

        # Estacionalidad de la marca: mismo mes del año anterior frente a los meses cercanos
        marca_mes = panel.groupby(["Brand", "t"])["so_unidades"].sum().reset_index()
        filas_marca = filas[["Brand", "t"]].drop_duplicates()
        for k in range(7, 18):
            filas_marca = filas_marca.merge(marca_mes.assign(t=marca_mes["t"] + k).rename(columns={"so_unidades": f"s_{k}"}), on=["Brand", "t"], how="left")
        filas_marca["estacionalidad_marca_lag12"] = np.log(_positivo(filas_marca["s_12"]) / _positivo(filas_marca[[f"s_{k}" for k in range(7, 18)]].mean(axis=1)))
        filas = filas.merge(filas_marca[["Brand", "t", "estacionalidad_marca_lag12"]], on=["Brand", "t"], how="left")

        # Portafolio: participación de lanzamientos
        primera_venta = so[so["so_unidades"] > 0].groupby("sk_producto", observed=True)["t"].min()
        inicio_datos = so["t"].min()
        primera = so["sk_producto"].map(primera_venta).astype(float)
        lanzamiento = ((primera >= inicio_datos + 3) & (so["t"] - primera < 12)).to_numpy()
        unidades = so["so_unidades"].clip(lower=0)
        grupos = [so[c] for c in CLAVES] + [so["t"]]
        lanzamientos = (unidades.where(lanzamiento, 0).groupby(grupos, observed=True).sum()
                        / unidades.groupby(grupos, observed=True).sum()).rename("pct_lanzamientos_lag3").reset_index()
        lanzamientos[CLAVES] = lanzamientos[CLAVES].astype(str)
        filas = filas.merge(lanzamientos.assign(t=lanzamientos["t"] + r), on=CLAVES + ["t"], how="left")

        filas["division"] = filas["Brand"].map(self.division_marca_)
        filas["eje"] = filas["Brand"].map(self.eje_marca_).fillna("Sin eje")
        filas["mes"] = (filas["periodo"] % 100).astype(str)
        return filas

    def transform(self, fuentes):
        """Panel de meses con venta observada: variable objetivo y variables, con las reglas aprendidas."""
        so = self._limpiar(fuentes)
        panel = self._panel(so)
        filas = panel[(panel["so_unidades"] > 0) & (panel["unidades_anio_anterior"] > 0)].copy()
        filas["y"] = np.log(filas["so_unidades"] / filas["unidades_anio_anterior"])
        filas = filas[filas["unidades_anio_anterior"] >= self.umbral_tamano_]
        filas = self._variables(so, panel, filas)
        return filas[COLUMNAS_SALIDA].sort_values(["periodo", "sk_cadena", "Brand"]).reset_index(drop=True)

    def fit_transform(self, fuentes, y=None):
        return self.fit(fuentes).transform(fuentes)

    def filas_para_estimar(self, fuentes, periodos):
        """Filas de meses futuros (sin venta observada) para calcular la línea base.

        La base de comparación son las unidades del mismo mes del año anterior en las tiendas que
        vendieron ese mes y siguen vendiendo en t - rezago, el último mes que se conoce al diseñar
        la campaña.
        """
        so = self._limpiar(fuentes)
        panel = self._panel(so)
        filas = []
        for periodo in periodos:
            t = periodo_a_t(periodo)
            periodo_base, periodo_origen = periodo - 100, so.loc[so["t"] == t - self.rezago, "periodo"].max()
            activas_origen = set(so.loc[(so["periodo"] == periodo_origen) & (so["so_unidades"] > 0), "sk_tienda"].unique())
            base = so[(so["periodo"] == periodo_base) & so["sk_tienda"].isin(activas_origen)]
            base = base.groupby(CLAVES, observed=True)["so_unidades"].sum().rename("unidades_anio_anterior").reset_index()
            base[CLAVES] = base[CLAVES].astype(str)
            filas.append(base.assign(periodo=periodo, t=t))
        filas = pd.concat(filas, ignore_index=True)
        filas = filas[filas["unidades_anio_anterior"] >= self.umbral_tamano_]
        filas = self._variables(so, panel, filas)
        return filas[["sk_cadena", "Brand", "periodo", "t", "unidades_anio_anterior"] + NUMERICAS + ["division", "eje", "mes"]].reset_index(drop=True)


class RecortePercentiles(BaseEstimator, TransformerMixin):
    """Recorta columnas numéricas a percentiles aprendidos en `fit` (con entrenamiento)."""

    def __init__(self, columnas=None, inferior=0.01, superior=0.99):
        self.columnas = columnas
        self.inferior = inferior
        self.superior = superior

    def fit(self, X, y=None):
        columnas = self.columnas or list(X.columns)
        self.limites_ = X[columnas].quantile([self.inferior, self.superior]).T
        self.limites_.columns = ["inferior", "superior"]
        self.feature_names_in_ = np.array(X.columns)
        return self

    def transform(self, X):
        X = X.copy()
        for c in self.limites_.index:
            X[c] = X[c].clip(self.limites_.loc[c, "inferior"], self.limites_.loc[c, "superior"])
        return X

    def get_feature_names_out(self, input_features=None):
        return self.feature_names_in_


class SinHistoria(BaseEstimator, TransformerMixin):
    """Neutraliza columnas sin historia suficiente en los datos de ajuste.

    En la validación con origen móvil, el primer bloque se ajusta solo con 2024, cuando las
    variables de efecto base y las ventanas largas todavía no existen. Una columna con menos de
    `minimo` valores observados en `fit` se reemplaza por 0 en `fit` y en `transform`: el modelo
    no puede aprender de ella, y así no extrapola un coeficiente que nunca estimó.
    """

    def __init__(self, columnas=None, minimo=50):
        self.columnas = columnas
        self.minimo = minimo

    def fit(self, X, y=None):
        columnas = self.columnas or list(X.columns)
        self.sin_historia_ = [c for c in columnas if X[c].notna().sum() < self.minimo]
        self.feature_names_in_ = np.array(X.columns)
        return self

    def transform(self, X):
        X = X.copy()
        for c in self.sin_historia_:
            X[c] = 0.0
        return X

    def get_feature_names_out(self, input_features=None):
        return self.feature_names_in_


def crear_preprocesador(tipo="lineal", extras=None):
    """Preprocesador según el tipo de modelo.

    - "lineal": recorte, escalado, imputación con indicador, one-hot y target encoding.
    - "arboles": recorte y codificación ordinal de las categóricas, para modelos de árboles
      (el Gradient Boosting basado en histogramas las trata como categorías nativas y maneja vacíos).
    `extras`: columnas adicionales al final (por ejemplo, la marca de campaña). En el modelo lineal un vacío
    se codifica como 0 con su indicador; en los árboles pasa como vacío.
    """
    if tipo == "lineal":
        columnas = ColumnTransformer([
            ("numericas", Pipeline([("escalar", StandardScaler()), ("imputar", SimpleImputer(strategy="median", add_indicator=True))]), NUMERICAS),
            ("nominales", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["division", "eje", "mes"]),
            ("cadena", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=50, sparse_output=False), ["sk_cadena"]),
            ("marca", TargetEncoder(target_type="continuous", cv=KFold(5, shuffle=True, random_state=42)), ["Brand"]),
        ] + ([("extras", SimpleImputer(strategy="constant", fill_value=0, add_indicator=True), extras)] if extras else []), verbose_feature_names_out=False)
    elif tipo == "arboles":
        columnas = ColumnTransformer([
            ("numericas", "passthrough", NUMERICAS),
            ("categoricas", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan), CATEGORICAS),
        ] + ([("extras", "passthrough", extras)] if extras else []), verbose_feature_names_out=False)
    else:
        raise ValueError("tipo debe ser 'lineal' o 'arboles'")
    return Pipeline([("historia", SinHistoria(NUMERICAS)), ("recorte", RecortePercentiles(NUMERICAS)), ("columnas", columnas)])
