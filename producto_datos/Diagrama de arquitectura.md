flowchart LR
    A["Artefactos del Modelo (linea_base.joblib / predicciones_prueba.parquet)"] --> B["API REST · FastAPI (api.py)"]
    B --> C["Web / Dashboard · Streamlit (dashboard.py)"]
    A -. "Modo respaldo directo" .-> C
    C --> D["Usuarios de Negocio (Finanzas, Controllers y Marketing)"]
