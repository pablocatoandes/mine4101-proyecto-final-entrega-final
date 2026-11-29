# Producto de Datos — Línea Base A&P (Crecimiento Orgánico Sell-Out)
Prototipo funcional desarrollado para el **Punto 11** del proyecto final de *MINE-4101: Ciencia de Datos Aplicada* (Universidad de los Andes).

## Componentes implementados
1. **Modelo de Machine Learning:** Modelo Random Forest entrenado en `04_modelado.ipynb` con corrección de sesgo por división y rangos `P10–P90` conformalizados (`modelos/linea_base.joblib` y `predicciones_prueba.parquet`).

2. **API REST (`api.py`):** Servicio construido con **FastAPI** que expone `/health`, `/catalogo` y `/linea-base` para calcular crecimiento orgánico esperado, rango `P10–P90`, incremental atribuible y serie mensual.

3. **Aplicación Web / Dashboard (`dashboard.py`):** Interfaz interactiva construida con **Streamlit** y **Plotly** para filtrar nivel, división, marca y periodo, ingresar crecimiento real opcional, visualizar la serie frente a la línea base y descargar resultados en CSV.

## Arquitectura y mecanismo de despliegue local

El flujo consulta los resultados precalculados del conjunto de prueba (`predicciones_prueba.parquet`) a través de la API FastAPI (con respaldo directo al archivo si la API no está levantada) y los presenta en el dashboard web. El cálculo vive en `calculo.py`, compartido por la API y el dashboard: el rango P10–P90 nacional se lee de `modelos/linea_base.joblib` (error fuera de muestra por tamaño de marca, calibrado en validación) y se aplica alrededor de la línea base de cada marca y mes. A nivel cadena x marca se usan los cuantiles conformalizados de cada combinación. Al agregar varias marcas o meses se suman los límites, una aproximación conservadora.

### Pasos de ejecución en local

**1. Ubicación de los datos**

No requiere ningún paso: `api.py` y `dashboard.py` leen `modelos/predicciones_prueba.parquet`, que ya viene en el repositorio (lo genera `04_modelado.ipynb`).

**2. Instalación de dependencias**

Abrir una terminal en la carpeta `producto_datos` y ejecutar:

```bash
python -m pip install -r requirements.txt
```

**3. Ejecución de la API REST (FastAPI)**

Desde la carpeta `producto_datos`, ejecutar:

```bash
python -m uvicorn api:app --reload
```

La documentación interactiva de los endpoints estará disponible en:

[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

**4. Ejecución del dashboard (Streamlit)**

Abrir una segunda terminal en VS Code, ingresar a la carpeta `producto_datos` y ejecutar:

```bash
python -m streamlit run dashboard.py
```

La aplicación se abrirá en el navegador, por defecto en:

[http://localhost:8501](http://localhost:8501)

Si durante el primer arranque se solicita un correo electrónico, basta con presionar Enter para continuar.

## Alcance y criterios de uso

- **Niveles disponibles:** Nacional por marca (agregado de las predicciones por cadena y marca) y Cadena x marca.
- **Privacidad y anonimización:** Se trabaja sobre ventas agregadas con códigos seudonimizados y factores de anonimización, sin exponer información confidencial entre cadenas.
- **Apoyo a la decisión:** Los resultados son un insumo analítico; la decisión presupuestal final recae en los equipos de negocio y finanzas.

  
