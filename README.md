# Línea base de crecimiento orgánico para medir el ROI de A&P

MINE-4101 Ciencia de Datos Aplicada, Universidad de los Andes. Proyecto final con una compañía del sector de consumo masivo; piloto en Colombia.

## Integrantes
- Pablo Andrés Casas Tovar
- Julio Cesar Cardenas Ortiz
- Iván Herrera Pinto

## Video de la exposición
[https://youtu.be/cxkYMJoXsXk](https://youtu.be/cxkYMJoXsXk)

## Alcance
Modelo que estima cuánto habría crecido el sell-out de una combinación cadena × marca sin campaña. Esa línea base separa el crecimiento orgánico del incremental: incremental = crecimiento real − crecimiento orgánico.

## Estrategia de partición y validación
- **Variable objetivo:** crecimiento interanual comparable en logaritmo. Como el sell-out empieza en enero de 2023, los primeros 12 meses solo sirven de base y hay 30 meses objetivo (enero de 2024 a junio de 2026).
- **Entrenamiento:** enero de 2024 a diciembre de 2025 (24 meses).
- **Validación:** cruzada con origen móvil dentro de entrenamiento; cuatro bloques trimestrales de 2025, cada uno evaluado con un modelo ajustado solo con los meses anteriores (12, 15, 18 y 21 meses de ajuste).
- **Selección:** menor error promedio en los cuatro bloques, con la regla de un error estándar sobre diferencias pareadas; confirmación en prueba con bootstrap pareado (B = 1.000) y umbral de relevancia de 0,005.
- **Prueba:** enero a junio de 2026 (6 meses, 20% de la historia), el mismo corte de la primera entrega. Se usa una sola vez, con el modelo reentrenado sobre los 24 meses.
- Toda variable del mes *t* usa información hasta *t − 3*, el horizonte con que se diseña una campaña.

## Resultados principales
- El modelo elegido (Random Forest con 15 variables de inercia, efecto base, precio, mercado y lanzamientos, todas con información hasta *t − 3*) reduce el error de la línea base nacional en prueba de 16,5% a 12,1% de WAPE frente a suponer crecimiento cero, con sesgo de −1,5% y rangos P10–P90 que cubren cerca del 80% de los casos.
- En prueba, la regresión de Huber tuvo menor error que el modelo elegido en validación; se reporta sin cambiar la elección (`04_modelado`, sección 9.1).
- Los meses de inversión alta en medios no muestran un efecto mensual distinguible en el sell-out (−1,3%, IC 90% de −5,7% a +3,1%).
- Medido por firma y trimestre, el modelo reduce el A&P en riesgo de evaluarse mal de 43% a 21% de la inversión.

## Organización del repositorio
| Carpeta | Contenido |
|---|---|
| `notebooks/` | `00_ejecutar_todo` (corre todo el proyecto), `01_calidad_datos`, `02_eda` (primera entrega), `03_preparacion_datos` (preparación, selección de variables y pipeline) y `04_modelado` (validación, tres algoritmos, evaluación, interpretabilidad y prueba con incrementos sintéticos) |
| `src/preparacion.py` | Pipeline reproducible: `ConstructorPanel` (fuentes crudas → panel con variables) y `crear_preprocesador` (recorte, escalado, imputación y codificación) |
| `parquet_anonimo/` | Datos anonimizados: cifras escaladas por factores secretos y códigos seudonimizados. Incluye `ap_mensual/`, la inversión mensual en A&P por firma seudonimizada |
| `datos_preparados/` | Salida de `03_preparacion_datos`: `panel_modelo.parquet`, insumo de `04_modelado` |
| `modelos/` | Salida de `04_modelado`: modelo final, modelos de cuantiles, calibración y rangos (`linea_base.joblib`) y predicciones de prueba |
| `scripts/` | `preparar_datos.py` (anonimización de las fuentes de la primera entrega), `perfilar_diccionario.py` y `anonimizar_ap.py` (reporte de A&P a tabla seudonimizada). Requieren la llave privada, que no se publica; los notebooks no los necesitan |
| `docs/` | Diccionario de datos y guía de negocio de las fuentes |
| `reportes/figuras/` | Figuras de los reportes, incluido el diagrama de bloques de la preparación |

## Ejecución
1. Clonar el repositorio. La carpeta `parquet_anonimo/` debe quedar en la raíz, al mismo nivel de `notebooks/` y `src/`; los notebooks la leen como `../parquet_anonimo` y se detienen con un mensaje claro si no la encuentran.
2. `pip install -r requirements.txt` (probado con Python 3.12 y 3.13, pandas 3.0 y scikit-learn 1.9). Los archivos de `datos_preparados/` y `modelos/` ya vienen generados, así que `04_modelado` también puede correrse sin ejecutar antes los demás.
3. Abrir Jupyter desde la carpeta `notebooks/` y correr `00_ejecutar_todo.ipynb`, que ejecuta los cuatro notebooks en orden, cada uno en un proceso propio, guarda sus resultados y verifica que se generaron `datos_preparados/` y `modelos/`. También se pueden abrir y correr uno por uno: `01_calidad_datos` → `02_eda` → `03_preparacion_datos` → `04_modelado`. Los dos primeros son independientes; `03` genera `datos_preparados/` y `04` genera `modelos/`.
4. Cada notebook necesita unos 7 GB de memoria libre. `03_preparacion_datos` tarda unos dos minutos y `04_modelado` unos nueve (búsqueda de hiperparámetros con validación cruzada).

## Uso de IA
Ver `USO_IA.md`.
