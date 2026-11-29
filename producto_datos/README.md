
# Producto de Datos — Línea Base A&P (Crecimiento Orgánico Sell-Out)

Prototipo funcional desarrollado para el **Punto 11** del proyecto final de *MINE-4101: Ciencia de Datos Aplicada* (Universidad de los Andes).

## Componentes implementados

1. **Modelo de Machine Learning:** Modelo Random Forest entrenado en `04_modelado.ipynb` con corrección de sesgo por división y rangos `P10–P90` conformalizados (`modelos/linea_base.joblib` y `predicciones_prueba.parquet`).

2. **API REST (`api.py`):** Servicio construido con **FastAPI** que expone `/health`, `/catalogo` y `/linea-base` para calcular crecimiento orgánico esperado, rango `P10–P90`, incremental atribuible y serie mensual.

3. **Aplicación Web / Dashboard (`dashboard.py`):** Interfaz interactiva construida con **Streamlit** y **Plotly** para filtrar nivel, división, marca y periodo, ingresar crecimiento real opcional, visualizar la serie frente a la línea base y descargar resultados en CSV.

## Arquitectura y despliegue local

El flujo consulta los resultados precalculados del conjunto de prueba (`predicciones_prueba.parquet`) a través de la API FastAPI (con respaldo directo al archivo si la API no está levantada) y los presenta en el dashboard web.

### Pasos de ejecución en local

1. Ubica `predicciones_prueba.parquet` en la carpeta raíz del proyecto (o ajusta la ruta en `api.py` y `dashboard.py` según la ubicación en tu entorno).

2. Abre una terminal en la carpeta `producto_datos` e instala las dependencias:

   ```bash
   python -m pip install -r requirements.txt
   ```

3. Levanta la API REST (FastAPI) desde la carpeta `producto_datos`:

   ```bash
   python -m uvicorn api:app --reload
   ```

   Puedes revisar la documentación interactiva de los endpoints en [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

4. Abre una segunda terminal en VS Code, entra a `producto_datos` y levanta el dashboard (Streamlit):

   ```bash
   python -m streamlit run dashboard.py
   ```

   La aplicación se abrirá en el navegador (por defecto en [http://localhost:8501](http://localhost:8501)). Si en el primer arranque solicita correo, basta con presionar Enter para continuar.

## Alcance y criterios de uso

- **Niveles disponibles:** Nacional por marca (agregado de las predicciones por cadena y marca) y Cadena x marca.
- **Privacidad y anonimización:** Se trabaja sobre ventas agregadas con códigos seudonimizados y factores de anonimización sin exponer información confidencial entre cadenas.
- **Apoyo a la decisión:** Los resultados son un insumo analítico; la decisión presupuestal final recae en los equipos de negocio y finanzas.
  
