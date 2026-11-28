# Preparación de datos · Colombia

## 1. Descargar las dimensiones (PowerShell, una sola vez)
El script de PowerShell que va en el chat descarga los 6 archivos `DIM_*.csv` y `TO_DIM_cliente.csv` en la misma carpeta de la extracción (`C:\Extraccion_CO`).

## 2. Generar los parquets
```
pip install pandas pyarrow
python preparar_datos.py --entrada C:\Extraccion_CO --salida C:\Proyecto_CO
```

Crea:

| Carpeta | Contenido | ¿Se comparte? |
|---|---|---|
| `parquet_original/` | Datos reales tipados: `sellout`, `inventario`, `sellin_turnover`, `puente_sellin_solar`, `panel_tienda` (un archivo por año) y `dimensiones` | **No.** Solo para ti |
| `parquet_anonimo/` | Mismos datos, con cifras escaladas y códigos/nombres seudonimizados | Sí: es el que se usa en el proyecto |
| `privado/` | `config_anonimizacion.json` (clave y factores) y `llave_seudonimos.csv` (equivalencias) | **Nunca.** Guárdalo aparte: sin él no se puede revertir |
| `reporte_validacion.md` | Totales original vs anonimizado, integridad entre tablas, puente sell-in ↔ sell-out, negativos y ceros, filas por mes | Sí (no trae cifras reales: solo porcentajes y totales que puedes revisar antes) |

**Si vuelves a correr el script,** reutiliza los mismos factores y la misma clave de `privado/`, así los seudónimos no cambian entre versiones. No borres esa carpeta.

## Qué hace la anonimización
- **Cifras:** todas las unidades se multiplican por un mismo factor secreto, y todos los valores en dinero por otro distinto. Así se conservan crecimientos, proporciones, estacionalidad y la relación entre sell-in, sell-out e inventario, y el precio implícito también queda oculto.
- **Códigos:** tienda, cadena, producto, EAN, material, sold-to, marca, submarca, signature, franquicia, banner, grupo de cadena, centro comercial y niveles de cliente se reemplazan por un **hash con clave secreta** (HMAC-SHA256), por ejemplo `TDA-230397D192`. El mismo código da el mismo seudónimo en todos los archivos, así que las llaves siguen cruzando. No es una numeración consecutiva, así que no deja ver el orden ni el tamaño.
- **Se eliminan:** nombres de tiendas, cadenas, clientes y productos, coordenadas, y nombres de personas (gerentes, vendedores, supervisores).
- **Se conservan:** fechas, ciudad, departamento, región, canal, clusters, categoría y ejes de producto, división, estado de venta, fechas de lanzamiento.
- **Normalización de códigos:** se quitan los ceros a la izquierda de los códigos numéricos (SAP guarda `0000123456` y SOLAR `123456`) para que sold-to, EAN y material crucen entre SOLAR y Turnover.

## El panel tienda × SKU × mes
Une sell-out (sumado por tienda, SKU y mes) con inventario de cierre de mes, y marca `tiene_so` y `tiene_inv`. **Todavía no incluye el sell-in.** Antes de pegarlo hay que revisar en el reporte qué tan bien cruza el sold-to de Turnover con las tiendas y cadenas, y decidir cómo tratar los sold-to que atienden varias cadenas. Esa decisión es parte del análisis de calidad.
