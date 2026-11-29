# Producto de Datos — Línea Base A&P (Crecimiento Orgánico Sell-Out)

Prototipo funcional desarrollado para el **Punto 11** del proyecto final de *MINE-4101: Ciencia de Datos Aplicada* (Universidad de los Andes)[cite: 1, 4].

## Componentes implementados
1. **Modelo de Machine Learning:** Modelo Random Forest entrenado en `04_modelado.ipynb` con corrección de sesgo por división y rangos `P10–P90` conformalizados (`modelos/linea_base.joblib` y `predicciones_prueba.parquet`)[cite: 16, 22, 23, 24, 37, 58].
2. **API REST (`api.py`):** Servicio construido con **FastAPI** que expone `/health`, `/catalogo` y `/linea-base` para calcular crecimiento orgánico esperado, rango `P10–P90`, incremental atribuible y serie mensual[cite: 62].
3. **Aplicación Web / Dashboard (`dashboard.py`):** Interfaz interactiva construida con **Streamlit** y **Plotly** para filtrar nivel, división, marca y periodo, ingresar crecimiento real opcional, visualizar la serie frente a la línea base y descargar resultados en CSV[cite: 14, 15, 62].

## Arquitectura y despliegue local
El flujo consulta los resultados precalculados del conjunto de prueba (`predicciones_prueba.parquet`) a través de la API FastAPI (con respaldo directo al archivo si la API no está levantada) y los presenta en el dashboard web[cite: 37, 58].

### Pasos de ejecución en local
1. Ubica `predicciones_prueba.parquet` en la carpeta raíz del proyecto (o ajusta la ruta en `api.py` y `dashboard.py` según la ubicación en tu entorno)[cite: 37, 58].
2. Abre una terminal en la carpeta `producto_datos` e instala las dependencias[cite: 62]:
   ```bash
   python -m pip install -r requirements.txt
