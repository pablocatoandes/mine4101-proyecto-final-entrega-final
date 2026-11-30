# Declaración sobre el uso de IA

En este proyecto se usaron dos herramientas de inteligencia artificial generativa como apoyo técnico:

- **Microsoft Copilot**, herramienta autorizada por la compañía que facilitó los datos, para resolver errores de ejecución del código en la primera entrega.
- **Claude (Anthropic)**, en la entrega final, para tres tareas:
  - Búsqueda de fuentes y referencias bibliográficas (validación de series de tiempo, tratamiento de datos faltantes, evaluación e interpretabilidad de modelos).
  - Correcion y depuracion de código de los notebooks y del módulo `src/preparacion.py`.
  - Corrección de estilo y redacción de los textos de los notebooks.
- **Gemini**, para tres tareas:
  * Diseño e implementación del prototipo del producto de datos en `producto_datos/` (`api.py` en FastAPI, `dashboard.py` en Streamlit y `requirements.txt`).
  * Resolución de errores de entorno y dependencias en VS Code (`python -m pip`, compatibilidad con Python 3.13 y arranque de servicios).
  * Redacción, ajuste de formato y estructuración del diagrama de arquitectura y documentación (`README.md` y textos de apoyo).
  * para asistencia en código y edición en VS Code durante el desarrollo del prototipo.

Las decisiones lógicas y metodológicas, y la asociación de cada análisis y resultado con el negocio, son de autoría completa de los integrantes del grupo: el planteamiento del problema, las hipótesis, el diseño de la partición y de la validación, la elección de variables y modelos, la interpretación de los resultados, las conclusiones y el alcance del producto. Todo lo producido con apoyo de IA fue revisado, contrastado con las salidas del código y validado por el grupo antes de incluirlo.

Ninguna herramienta de IA tuvo acceso a la llave de seudonimización ni a los datos originales sin anonimizar.
