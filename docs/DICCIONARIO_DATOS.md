# Diccionario de datos · Proyecto de crecimiento comercial (Colombia)

Este documento explica **qué datos usa el proyecto**, de dónde salen, cómo están protegidos y cómo se cruzan entre sí. Está escrito para quien no conoce el negocio ni los sistemas de origen.

> **Todos los datos de este repositorio están anonimizados.** Las cifras están escaladas por un factor secreto y los códigos de clientes, tiendas, productos y marcas están reemplazados por seudónimos. Los nombres comerciales se eliminaron. Ver la sección 2.

---

## 1. El negocio en un minuto

La compañía fabrica productos de consumo masivo y **no vende directamente al consumidor**. Les vende a cadenas, distribuidores y mayoristas (sus *clientes*), y ellos les venden a las personas en sus puntos de venta.

| Concepto | Qué es | Dónde está |
|---|---|---|
| **Sell-in** | Lo que la compañía le **factura a su cliente**. Se registra a nivel de cliente (*sold-to*), **no de tienda** | `sellin_*` |
| **Sell-out** | Lo que el punto de venta **le vende al consumidor final**. Lo reportan las cadenas, tienda por tienda | `sellout` |
| **Inventario** | Unidades disponibles en la tienda o en camino hacia ella al cierre del mes | `inventario` |
| **Sold-to** | Código del cliente que recibe la factura. Un sold-to puede atender una o varias cadenas | `sold_to` |
| **Cadena** | Cliente minorista dueño de las tiendas (supermercado, droguería, tienda por departamentos…) | `sk_cadena`, `cod_cadena` |
| **Tienda / PDV** | Punto de venta físico de una cadena | `sk_tienda` |
| **SKU / EAN / Material** | Producto individual. EAN = código de barras; Material = código interno del sistema de facturación | `sk_producto`, `ean`, `material` |
| **Signature → Marca → Submarca** | Jerarquía de marca, de la más amplia a la más específica | dimensiones de producto |
| **Venta bruta / facturada / neta** | Bruta = a precio de lista. Facturada = bruta menos descuentos en factura. Neta = facturada menos descuentos fuera de factura, devoluciones y otras provisiones (cifra oficial) | `to_venta_*` |
| **Kit / BOM** | Producto compuesto (cofre o combo) que agrupa varios SKU | `to_dim_bom` |

**Por qué importan ambas fuentes:** el sell-out muestra la demanda real del consumidor en cada tienda. El sell-in muestra lo que la compañía vende y le factura a cada cliente. Para estimar cuánto debería crecer un cliente o un punto de venta hay que mirar las dos y entender cómo se conectan (sección 4).

**Fuentes de origen** (dos modelos semánticos internos de Power BI):
- **Fuente SO** · modelo de sell-out e inventario, a nivel de tienda. Tablas: `sellout`, `inventario`, `puente_sellin_solar`, `panel_tienda` y las dimensiones `dim_*`.
- **Fuente SI** · modelo de facturación (sell-in), a nivel de cliente. Tablas: `sellin_turnover`, `sellin_documentos`, `sellin_servicio`, `sellin_metas` y las dimensiones `to_dim_*`.

---

## 2. Cómo están protegidos los datos (y qué implica para el análisis)

### Qué se hizo
| Elemento | Tratamiento |
|---|---|
| **Unidades** | Todas multiplicadas por un **mismo factor secreto** constante |
| **Dinero** | Todo multiplicado por **otro factor secreto** constante, distinto al de unidades |
| **Códigos** (tienda, cadena, cliente, producto, EAN, material, marca, signature, submarca, franquicia, banner, centro comercial, niveles de cliente) | Reemplazados por un **seudónimo** de la forma `PREFIJO-XXXXXXXXXX` (hash con clave secreta). El mismo código original da siempre el mismo seudónimo en **todas** las tablas, así que los cruces funcionan |
| **Nombres** de tiendas, cadenas, clientes y productos; coordenadas; nombres de personas | **Eliminados** |
| Fechas, geografía (ciudad, departamento, región), canal, clusters, categoría, eje de producto, estado del producto | Se conservan tal cual |

Los seudónimos no son consecutivos: no revelan orden, tamaño ni antigüedad.

**Prefijos de los seudónimos**

| Prefijo | Representa | Prefijo | Representa |
|---|---|---|---|
| `CAD` | Cadena (llave interna de la fuente SO) | `SIG` | Signature (marca paraguas) |
| `CDC` | Código comercial de la cadena | `MRC` | Marca |
| `TDA` | Tienda (llave interna de la fuente SO) | `SUB` | Submarca |
| `TDK` | Tienda (llave de negocio) | `FRQ` | Franquicia |
| `TDC` | Código de la tienda en el sistema de la cadena | `REF` | Referencia de producto |
| `PRD` | Producto (llave interna de la fuente SO) | `BAN` | Banner o formato comercial |
| `EAN` | Código de barras | `GRP` | Grupo de cadenas |
| `MAT` | Código de material | `CCO` | Centro comercial |
| `CLI` | Cliente facturado (sold-to) | `NIV` | Nivel de la jerarquía de clientes |

### Qué se conserva y qué no
| Se puede analizar sin problema | Cuidado |
|---|---|
| Crecimientos (% mes contra mes, año contra año) | Los **niveles absolutos** no son reales: no reportar "se vendieron X unidades" como cifra del negocio |
| Participaciones (% de una tienda, marca o cadena sobre el total) | El **precio** (`valor / unidades`) queda multiplicado por una constante desconocida. Sirven los precios **relativos** y sus variaciones, no el nivel |
| Estacionalidad, tendencias, rankings, correlaciones, forma de las distribuciones | **No combinar** una medida en unidades con una en dinero esperando una magnitud real |
| Razones entre medidas en unidades de cualquier tabla: sell-through (sell-out ÷ sell-in), cobertura de inventario (inventario ÷ venta), nivel de servicio, cumplimiento de meta en unidades | Transformación logarítmica: `log(x·f) = log(x) + log(f)`, solo desplaza el intercepto |
| Razones entre medidas en dinero (neta ÷ bruta, cumplimiento de meta en valor) | |

---

## 3. Mapa de las tablas

Todas las tablas son **mensuales**. Los hechos vienen en un archivo parquet por año: `parquet_anonimo/<tabla>/<tabla>_<año>.parquet`. Las dimensiones están en `parquet_anonimo/dimensiones/`.

| Tabla | Fuente | Grano (una fila por…) | Periodo disponible | Filas por mes (aprox.) |
|---|---|---|---|---|
| `sellout` | SO | año, mes, cadena, tienda, producto, sold-to, tipo de periodo | ene-2023 → jun-2026 | 220 mil – 350 mil |
| `inventario` | SO | año, mes, cadena, tienda, producto | ene-2023 → jun-2026 | 180 mil – 330 mil; **530 mil – 700 mil desde ago-2025** |
| `panel_tienda` | SO (derivada) | año, mes, cadena, tienda, producto | ene-2023 → jun-2026 | unión de las dos anteriores |
| `puente_sellin_solar` | SO | año, mes, sold-to, código de cadena | ene-2024 → dic-2025 | 3 mil – 5 mil |
| `sellin_turnover` | SI | año, mes, división, sold-to, EAN, material | ene-2024 → sep-2026 | 130 mil – 275 mil |
| `sellin_documentos` | SI | año, mes, sold-to, tipo de pedido, motivo, devolución | ene-2024 → sep-2026 | 6 mil – 10 mil |
| `sellin_servicio` | SI | año, mes, sold-to, EAN | ene-2024 → sep-2026 | 125 mil – 235 mil |
| `sellin_metas` | SI | año, mes, sold-to, signature, marca | ene-2024 → sep-2026 | 11 mil – 17 mil |

**Periodo de análisis del proyecto:** desde enero de 2024. Los datos de 2023 solo sirven para calcular rezagos de 12 meses en el sell-out.

### Cómo se conectan

```mermaid
erDiagram
    dim_cadena ||--o{ sellout : "sk_cadena"
    dim_tienda ||--o{ sellout : "sk_tienda"
    dim_producto ||--o{ sellout : "sk_producto"
    dim_tienda ||--o{ inventario : "sk_tienda"
    dim_producto ||--o{ inventario : "sk_producto"
    dim_cadena ||--o{ puente_sellin_solar : "Chain_Code = cod_cadena"
    puente_sellin_solar }o--o{ sellin_turnover : "sold_to"
    sellout }o--o{ sellin_turnover : "sold_to"
    dim_producto ||--o{ sellin_turnover : "EAN = ean"
    to_dim_producto ||--o{ sellin_turnover : "EAN Code = ean"
    to_dim_cliente ||--o{ sellin_turnover : "sold_to"
    to_dim_cliente ||--o{ sellin_metas : "sold_to"
    to_dim_cliente ||--o{ sellin_servicio : "sold_to"
    to_dim_cliente ||--o{ sellin_documentos : "sold_to"
    dim_tienda ||--o| dim_pos_ceran : "Store_Key = pos_id"
    to_dim_bom }o--|| to_dim_producto : "EAN Code"
```

---

## 4. Tablas de hechos

Convenciones: **U** = unidades (escaladas por el factor de unidades), **$** = pesos colombianos (escalados por el factor de dinero), **Seud.** = seudonimizada. Los campos `anio` y `mes` son enteros; los códigos son texto; las medidas son decimales.

### 4.1 `sellout` · venta al consumidor por tienda
| Columna | Tipo | Descripción |
|---|---|---|
| `anio`, `mes` | entero | Año y mes de la venta |
| `sk_cadena` | texto · Seud. `CAD` | Cadena a la que pertenece la tienda |
| `sk_tienda` | texto · Seud. `TDA` | Punto de venta |
| `sk_producto` | texto · Seud. `PRD` | Producto (SKU) |
| `sold_to` | texto · Seud. `CLI` | Cliente al que se le factura el sell-in asociado a esa venta. Permite unir sell-out con sell-in |
| `tipo_periodo` | texto | Granularidad con que la cadena reporta: `Daily`, `Weekly` o `Monthly`. Ya viene sumado al mes |
| `so_unidades` | decimal · U | Unidades vendidas al consumidor |
| `so_valor` | decimal · $ | Venta al precio de venta al público reportado por la cadena. Cambia según la cadena |
| `so_valor_precio_facturado` | decimal · $ | Las mismas unidades valorizadas al **precio que factura la compañía**, igual para todas las cadenas. **Es la medida recomendada para comparar y modelar** |

### 4.2 `inventario` · stock por tienda al cierre de mes
| Columna | Tipo | Descripción |
|---|---|---|
| `anio`, `mes`, `sk_cadena`, `sk_tienda`, `sk_producto` | | Igual que en `sellout` |
| `inv_tienda_unid` | decimal · U | Unidades físicas en la tienda |
| `inv_transito_unid` | decimal · U | Unidades en camino del centro de distribución de la cadena a la tienda |
| `inv_cd_unid` | decimal · U | Unidades en el centro de distribución de la cadena. Parece no estar integrado para Colombia (viene en cero; por validar) |
| `inv_tienda_valor` | decimal · $ | Valor del inventario en tienda |

> El inventario es una **foto** del cierre de mes: no se suma entre meses. Para un trimestre se usa el último mes o el promedio.

### 4.3 `panel_tienda` · base de modelado tienda × producto × mes
Une `sellout` (sumado por tienda, producto y mes) con `inventario`. Si una combinación tiene venta pero no inventario, o al revés, igual aparece.

| Columna | Descripción |
|---|---|
| `anio`, `mes`, `sk_cadena`, `sk_tienda`, `sk_producto` | Llave |
| `so_unidades`, `so_valor`, `so_valor_precio_facturado` | Sell-out del mes (vacío si no hubo reporte) |
| `tipo_periodo` | Granularidad de reporte de la cadena |
| `n_sold_to` | Cuántos sold-to distintos aparecen para esa tienda, producto y mes (normalmente 1) |
| `inv_tienda_unid`, `inv_transito_unid`, `inv_cd_unid`, `inv_tienda_valor` | Inventario de cierre (vacío si no hubo reporte) |
| `tiene_so`, `tiene_inv` | Verdadero si hubo reporte de sell-out o de inventario |

**Todavía no incluye el sell-in**, a propósito: primero hay que validar en el análisis de calidad cómo se reparte el sell-in de un cliente entre sus cadenas y tiendas.

### 4.4 `puente_sellin_solar` · qué cliente factura para qué cadena
Sell-in registrado en la fuente SO. Su uso principal es de **puente**: dice qué sold-to le compra a la compañía para abastecer cada cadena.

| Columna | Tipo | Descripción |
|---|---|---|
| `anio`, `mes` | entero | |
| `sold_to` | texto · Seud. `CLI` | Cliente facturado |
| `cod_cadena` | texto · Seud. `CDC` | Cadena abastecida. Cruza con `dim_cadena.Chain_Code` y `dim_tienda.chain_code` |
| `si_unidades` | decimal · U | Unidades facturadas |
| `si_facturado` | decimal · $ | Valor facturado |

### 4.5 `sellin_turnover` · facturación por cliente y producto (fuente principal de sell-in)
| Columna | Tipo | Descripción |
|---|---|---|
| `anio`, `mes` | entero | Mes de facturación |
| `division` | texto | División de negocio a la que pertenece la venta |
| `sold_to` | texto · Seud. `CLI` | Cliente facturado |
| `ean` | texto · Seud. `EAN` | Código de barras del producto. Cruza con `dim_producto.EAN` (sell-out) y `to_dim_producto` |
| `material` | texto · Seud. `MAT` | Código de material del producto |
| `to_unidades` | decimal · U | Unidades vendidas (facturadas, netas de devoluciones) |
| `to_venta_bruta` | decimal · $ | Venta bruta (precio de lista) |
| `to_venta_facturada` | decimal · $ | Venta facturada (bruta menos descuentos en factura) |
| `to_venta_neta` | decimal · $ | Venta neta consolidada (cifra oficial de ventas) |

### 4.6 `sellin_documentos` · facturación por tipo de pedido y devoluciones
| Columna | Tipo | Descripción |
|---|---|---|
| `anio`, `mes`, `sold_to` | | Como arriba |
| `tipo_pedido_cod`, `tipo_pedido` | texto | Tipo de documento de venta (pedido normal, devolución, nota, etc.) |
| `motivo_pedido_cod`, `motivo_pedido` | texto | Motivo registrado en el pedido |
| `es_devolucion` | texto | Indicador de si el movimiento es una devolución |
| `to_unidades` | decimal · U | Unidades |
| `to_venta_bruta` | decimal · $ | Venta bruta |
| `to_venta_neta` | decimal · $ | Venta neta consolidada |

### 4.7 `sellin_servicio` · lo pedido contra lo entregado
| Columna | Tipo | Descripción |
|---|---|---|
| `anio`, `mes`, `sold_to`, `ean` | | Como arriba |
| `to_pedidas_unid` | decimal · U | Unidades que pidió el cliente |
| `to_disrupcion_unid` | decimal · U | Unidades pedidas que no se pudieron atender (faltantes) |
| `to_unidades` | decimal · U | Unidades efectivamente vendidas |

Nivel de servicio ≈ `to_unidades / to_pedidas_unid`. Sirve para separar **falta de demanda** de **falta de producto**.

### 4.8 `sellin_metas` · metas comerciales y real
| Columna | Tipo | Descripción |
|---|---|---|
| `anio`, `mes`, `sold_to` | | Como arriba |
| `signature` | texto · Seud. `SIG` | Marca paraguas |
| `marca` | texto · Seud. `MRC` | Marca |
| `to_meta_unid` | decimal · U | Meta en unidades |
| `to_meta_venta_bruta` | decimal · $ | Meta en venta bruta |
| `to_meta_venta_neta` | decimal · $ | Meta en venta neta |
| `to_unidades`, `to_venta_bruta` | decimal · U / $ | Real del mismo mes, para calcular cumplimiento |

---

## 5. Dimensiones

Todas las columnas de las dimensiones vienen como **texto**: hay que convertir fechas, banderas y números al cargarlas. Las columnas con nombre en inglés se dejaron como vienen de la fuente.

### 5.1 `dim_tienda` · puntos de venta (fuente SO)
| Columna | Descripción |
|---|---|
| `sk_tienda` (Seud. `TDA`) | Llave que cruza con `sellout` e `inventario` |
| `Store_Key` (Seud. `TDK`) | Llave de negocio de la tienda. Cruza con `dim_pos_ceran.pos_id` (por validar) |
| `country_name` | País |
| `chain_code` (Seud. `CDC`) | Código comercial de la cadena |
| `Banner` (Seud. `BAN`) | Formato o bandera comercial dentro de la cadena |
| `City`, `State`, `region`, `zone` | Ciudad, departamento, región y zona |
| `Store_Type` | Tipo de tienda |
| `channel_type`, `channel_category`, `channel_desc`, `sub_channel_desc` | Canal comercial (droguería, supermercado, etc.) en distintos niveles |
| `Cluster1`, `Cluster2`, `Cluster3`, `final_cluster` | Segmentaciones de la tienda definidas por el negocio |
| `TOP` | Marca de tienda prioritaria |
| `pyramid` | Nivel de la tienda en la pirámide de importancia (según su participación en la venta) |
| `shopping_center` (Seud. `CCO`) | Centro comercial donde está la tienda |
| `market` | Mercado |
| `is_DC` | Indica si el registro es un centro de distribución y no una tienda |
| `active_pdv` | Tienda activa |
| `primera_venta` | Fecha del primer reporte de venta. Sirve para identificar tiendas nuevas |

### 5.2 `dim_cadena` · cadenas (fuente SO)
| Columna | Descripción |
|---|---|
| `sk_cadena` (Seud. `CAD`) | Llave que cruza con `sellout` e `inventario` |
| `Chain_Code` (Seud. `CDC`) | Código comercial de la cadena. Cruza con `puente_sellin_solar.cod_cadena` |
| `Grupo0`, `Grupo1` (Seud. `GRP`) | Grupo empresarial al que pertenece la cadena |
| `Clasificacion` | Clasificación de la cadena |
| `Rating` | Calificación de la cadena (por confirmar su significado) |
| `Disponibilidad_Dato` | Con qué frecuencia o rezago la cadena entrega información |
| `Dias_Factura` | Días de rezago de facturación (por confirmar) |

### 5.3 `dim_producto` · productos (fuente SO)
| Columna | Descripción |
|---|---|
| `sk_producto` (Seud. `PRD`) | Llave que cruza con `sellout` e `inventario` |
| `Material` (Seud. `MAT`), `EAN` (Seud. `EAN`) | Códigos del producto. `EAN` cruza con `sellin_turnover.ean` |
| `DIVISION` | División de negocio |
| `Signature` (`SIG`), `Brand` (`MRC`), `Sub_Brand` (`SUB`), `Franchise` (`FRQ`) | Jerarquía de marca |
| `Category`, `Sub_Category`, `Axe`, `Sub_Axe`, `Metier` | Jerarquía de producto (por ejemplo: cuidado del cabello → coloración) |
| `Product_Class`, `Product_Type` | Clase y tipo de producto |
| `Lanzamiento_Local`, `Clasif_Lanzamiento` | Fecha y tipo de lanzamiento en Colombia. Sirve para identificar productos nuevos |
| `Sales_Status`, `Activo` | Estado comercial del producto |
| `ABC` | Clasificación ABC por importancia en ventas |
| `Hero` | Producto prioritario de la marca |
| `Kit` | Si el producto es un kit o cofre |
| `Contenido`, `Contenido_Unidad` | Tamaño del producto y su unidad (ml, g…) |

### 5.4 `dim_building_blocks` · bloque de portafolio mensual (fuente SO)
`country`, `DIVISION`, `sk_producto` (`PRD`), `ean_code` (`EAN`), `Year`, `month`, `building_block`: clasificación de cada producto, mes a mes, en un bloque estratégico del portafolio.

### 5.5 `dim_pos_ceran` · maestro comercial de puntos de venta
Atributos comerciales adicionales de las tiendas: `pos_id` (`TDK`), `region_name`, `country_name`, `chain_id` (`CDC`), `retailer_store_code` (`TDC`), `district`, `department`, `state`, `zone`, `sales_channel`, `shopping_center` (`CCO`), `division`, `distribution_channel`, `format`, `market`, `store_cluster`, `store_segmentation`, `active_store`, `sap_client` y `sap_code` (`CLI`, cruzan con `sold_to`), `store_service`, `client_pyramid_category`.

### 5.6 `to_dim_cliente` · clientes facturados (fuente SI)
| Columna | Descripción |
|---|---|
| `sold_to` (Seud. `CLI`) | Llave que cruza con todas las tablas `sellin_*` |
| `Distribution channel` | Canal de distribución |
| `Customer level 1 code` … `Customer level 4 code` (Seud. `NIV`) | Jerarquía comercial del cliente, de grupo a cliente individual |
| `Customer group code`, `Customer Group Description` | Grupo de clientes |
| `Sales District` | Distrito de ventas |
| `Price Group` | Grupo de precios |
| `ABC Classification` | Clasificación ABC del cliente |

Un mismo `sold_to` puede aparecer en más de una fila (por validar en el EDA).

### 5.7 `to_dim_producto` · productos (fuente SI)
`EAN Code` (`EAN`), `Material Code` (`MAT`), `Signature` (`SIG`), `Brand` (`MRC`), `Sub Brand` (`SUB`), `Reference` (`REF`), `Axis`, `Sub Axis`, `Metier`, `Sub Metier`.

### 5.8 `to_dim_bom` · composición de kits (fuente SI)
`BOM Flag`; `BOM Header EAN Code` (`EAN`) y `BOM Header Material Number` (`MAT`) = el kit; `EAN Code` (`EAN`) = cada componente. Sirve para descomponer un kit en sus productos individuales.

---

## 6. Recetas de cruce

| Quiero… | Cómo |
|---|---|
| Atributos de la tienda en el sell-out | `sellout.sk_tienda = dim_tienda.sk_tienda` |
| Marca o categoría del producto vendido | `sellout.sk_producto = dim_producto.sk_producto` |
| Sell-out y sell-in del mismo cliente y producto | Sell-out → `dim_producto` (para obtener `EAN`) y agrupar por `sold_to`, `EAN`, mes. Luego unir con `sellin_turnover` por `sold_to`, `ean`, `anio`, `mes` |
| Qué cadenas abastece un cliente | `puente_sellin_solar` (sold-to × código de cadena) o los pares `sold_to` × `sk_cadena` del `sellout` |
| Atributos del cliente en el sell-in | `sold_to` de cualquier tabla `sellin_*` = `to_dim_cliente.sold_to` |

---

## 7. Limitaciones conocidas (a revisar en el análisis de calidad)

1. **Periodos distintos.** El sell-out y el inventario llegan hasta **junio de 2026**. El sell-in va de **enero de 2024 a septiembre de 2026**: no hay rezago de 12 meses para el sell-in sino a partir de 2025.
2. **Salto en el inventario desde agosto de 2025.** Las filas casi se triplican; puede ser una cadena nueva o un cambio de carga. El inventario es la fuente menos confiable.
3. **Granularidad mixta en el sell-out.** Algunas cadenas reportan diario, otras semanal y otras mensual (`tipo_periodo`). Un mes con semanas partidas puede quedar sub o sobrerepresentado.
4. **Sell-in a nivel cliente, sell-out a nivel tienda.** Un sold-to puede abastecer varias cadenas, y el sell-in no se puede atribuir directamente a una tienda.
5. **Cobertura parcial de productos.** La fuente SO tiene cerca de 4.600 productos y la SI cerca de 3.700. No todos los EAN cruzan.
6. **Valores negativos o en cero.** Hay devoluciones y ajustes en ambas fuentes.
7. **Kits.** Un kit puede aparecer como un producto en una fuente y como sus componentes en otra.
8. **Picos de filas en el sell-in** en abril de 2024 y julio de 2025.
9. **Campañas de marketing:** todavía no están en estos datos; llegarán de una fuente externa.

---

## 8. Cómo cargar los datos

```python
import pandas as pd

# Un año de una tabla de hechos
so_2025 = pd.read_parquet("parquet_anonimo/sellout/sellout_2025.parquet")

# Todos los años de una tabla
so = pd.read_parquet("parquet_anonimo/sellout/")

# Una dimensión
tiendas = pd.read_parquet("parquet_anonimo/dimensiones/dim_tienda.parquet")
```

Para tablas grandes conviene **DuckDB**, que consulta los parquet sin cargarlos completos en memoria:

```python
import duckdb
duckdb.sql("""
    SELECT anio, mes, SUM(so_unidades) AS unidades
    FROM 'parquet_anonimo/sellout/*.parquet'
    GROUP BY anio, mes
    ORDER BY anio, mes
""").df()
```
