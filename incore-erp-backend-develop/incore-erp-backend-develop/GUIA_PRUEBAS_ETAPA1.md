# Guía de Pruebas Manuales - ETAPA 1: Creación de Productos al Aceptar Cotizaciones

## Requisitos Previos

1. Base de datos PostgreSQL accesible
2. Servidor Django ejecutándose
3. Usuario de prueba con permisos
4. Datos de prueba en las tablas:
   - CuentaComercial
   - ProductoCategoria (ej: "Bolsas", "Bobinas")
   - Recursos necesarios (Diseno, Equipo, etc.)

## Casos de Prueba

### Caso 1: Producto Nuevo con Viabilidad Favorable

**Objetivo**: Verificar que se crea un nuevo producto cuando no existe equivalente.

**Datos previos**:
```sql
-- Crear cuenta comercial
INSERT INTO cuenta_comercial (razon_social, codigo_cliente) 
VALUES ('Cliente Test 1', 100);

-- Crear categoría de producto
INSERT INTO producto_categoria (nombre) VALUES ('Bolsas');
```

**Pasos**:
1. Crear solicitud comercial con especificación de bolsa
2. Formalizar cotización desde la solicitud
3. Ejecutar evaluación de viabilidad (resultado: viable, estado_aprobacion: aprobada)
4. Aceptar la cotización

**Resultado esperado**:
- Se crea un nuevo registro en `producto` con:
  - `estado = True`
  - `estado_homologacion = 'pendiente'`
  - `codigo` formato: PROD-YYYYMMDD-XXXXXXXXXX (24 caracteres)
  - `numero_homologacion = NULL`
  - `homologado_por = NULL`
  - `fecha_homologacion = NULL`
- Se crea un nuevo `ProductoVersion` con:
  - `numero_version = 1`
  - `estado = 'activa'`
- Se crea `EspecificacionBolsa` vinculada a la versión
- `PedidoDetalle` tiene `producto_version` vinculado Y `especificacion_producto_solicitado_version` para trazabilidad

**Verificación en base de datos**:
```sql
SELECT p.codigo, p.estado, p.estado_homologacion, p.numero_homologacion
FROM producto p 
ORDER BY id DESC LIMIT 1;

SELECT pv.numero_version, pv.estado 
FROM producto_version pv 
ORDER BY id DESC LIMIT 1;

SELECT * FROM pedido_detalle pd 
JOIN pedido p ON pd.pedido_id = p.id 
ORDER BY p.id DESC LIMIT 1;
```

---

### Caso 2: Producto Existente Equivalente (Reutilización)

**Objetivo**: Verificar que se reutiliza un producto existente cuando hay coincidencia 100%.

**Datos previos**:
```sql
-- Crear producto equivalente en catálogo
INSERT INTO producto (categoria_id, codigo, nombre, unidad_medida, estado, estado_homologacion)
VALUES (1, 'PROD-TEST-EQUIV', 'Producto Equivalente', 'unidad', true, 'pendiente');

-- Obtener el ID del producto creado (ej: 10)
INSERT INTO producto_version (producto_id, material, capas, micraje, numero_version, estado)
VALUES (10, 'PEAD', 'monocapa', 25.00, 1, 'activa');

-- Obtener el ID de la versión (ej: 5)
INSERT INTO especificacion_bolsa (producto_version_id, ancho_doblado, largo_doblado, fuelle, tipo_sello)
VALUES (5, 35.00, 50.00, false, 'fondo');
```

**Pasos**:
1. Crear solicitud comercial con especificación **idéntica** al producto existente:
   - material: PEAD
   - capas: monocapa
   - micraje: 25.00
   - bolsa: ancho_doblado=35.00, largo_doblado=50.00, fuelle=false, tipo_sello='fondo'
2. Formalizar cotización
3. Ejecutar evaluación de viabilidad favorable
4. Aceptar la cotización

**Resultado esperado**:
- **NO** se crea nuevo producto
- Se reutiliza el `ProductoVersion` existente (ID 5)
- `PedidoDetalle.producto_version` = 5
- `PedidoDetalle.especificacion_producto_solicitado_version` = versión de la solicitud (trazabilidad)

**Verificación en base de datos**:
```sql
-- Verificar que no se creó nuevo producto
SELECT COUNT(*) FROM producto WHERE codigo LIKE 'PROD-2026%';
-- Debe ser 0 (si solo existe el de prueba manual)

-- Verificar que se reutilizó la versión existente
SELECT pd.producto_version_id, pd.especificacion_producto_solicitado_version_id
FROM pedido_detalle pd
JOIN pedido p ON pd.pedido_id = p.id
ORDER BY p.id DESC LIMIT 1;
-- producto_version_id debe ser 5 (o el ID de tu producto de prueba)
```

---

### Caso 3: Producto Seleccionado en Cotización

**Objetivo**: Verificar que se reutiliza el producto_version seleccionado explícitamente.

**Datos previos**:
```sql
-- Usar el producto creado en Caso 2 (ID 10, versión ID 5)
```

**Pasos**:
1. Crear solicitud comercial
2. Formalizar cotización seleccionando **directamente** el producto del catálogo (no especificación)
3. Aceptar la cotización

**Resultado esperado**:
- Se reutiliza el `ProductoVersion` seleccionado
- No se crea nada nuevo

**Verificación en base de datos**:
```sql
SELECT pd.producto_version_id, pd.especificacion_producto_solicitado_version_id
FROM pedido_detalle pd
JOIN pedido p ON pd.pedido_id = p.id
ORDER BY p.id DESC LIMIT 1;
-- producto_version_id debe tener valor
-- especificacion_producto_solicitado_version_id debe ser NULL
```

---

### Caso 4: Viabilidad Desfavorable Bloquea Creación

**Objetivo**: Verificar que falta de viabilidad impida crear producto y aceptar cotización.

**Pasos**:
1. Crear solicitud comercial con especificación
2. Formalizar cotización
3. **NO** ejecutar evaluación de viabilidad (o dejarla pendiente/rechazada)
4. Intentar aceptar la cotización

**Resultado esperado**:
- La aceptación de cotización falla con error
- **NO** se crea pedido
- **NO** se crea producto
- Cotización permanece en estado anterior (no se cambia a ACEPTADA)

**Verificación en base de datos**:
```sql
-- Verificar que no se creó pedido
SELECT COUNT(*) FROM pedido WHERE created_at > NOW() - INTERVAL '1 hour';
-- Debe ser 0

-- Verificar que la cotización no está aceptada
SELECT estado FROM cotizacion_version ORDER BY id DESC LIMIT 1;
-- No debe ser 'aceptada'
```

---

### Caso 5: Reintento de Aceptación (Idempotencia)

**Objetivo**: Verificar que reintentar no cree duplicados.

**Pasos**:
1. Realizar Caso 1 (crear producto nuevo)
2. Intentar aceptar la misma cotización nuevamente

**Resultado esperado**:
- Retorna el pedido existente
- **NO** se crea nuevo pedido
- **NO** se crea nuevo producto

**Verificación en base de datos**:
```sql
-- Contar pedidos creados en la última hora
SELECT COUNT(*) FROM pedido WHERE created_at > NOW() - INTERVAL '1 hour';
-- Debe ser 1 (solo el primer intento)

-- Contar productos creados en la última hora
SELECT COUNT(*) FROM producto WHERE created_at > NOW() - INTERVAL '1 hour';
-- Debe ser 1 (solo el primer intento)
```

---

### Caso 6: Error Durante Creación (Rollback)

**Objetivo**: Verificar que un error cause rollback completo.

**Preparación**: Modificar temporalmente el código para forzar un error después de crear el producto (ej: lanzar excepción después de crear ProductoVersion)

**Pasos**:
1. Aceptar cotización con especificación nueva
2. Observar que ocurra el error forzado

**Resultado esperado**:
- La transacción hace rollback
- **NO** se crea pedido
- **NO** quedan productos huérfanos en catálogo
- Cotización permanece en estado anterior

**Verificación en base de datos**:
```sql
-- Verificar que no se creó pedido
SELECT COUNT(*) FROM pedido WHERE created_at > NOW() - INTERVAL '1 minute';
-- Debe ser 0

-- Verificar que no se creó producto
SELECT COUNT(*) FROM producto WHERE created_at > NOW() - INTERVAL '1 minute';
-- Debe ser 0
```

**Limpieza**: Restaurar el código original después de la prueba.

---

### Caso 7: Verificación de Código de Producto

**Objetivo**: Verificar formato y longitud del código generado.

**Pasos**:
1. Realizar Caso 1 (crear producto nuevo)
2. Consultar el código del producto creado

**Resultado esperado**:
- Formato: `PROD-YYYYMMDD-XXXXXXXXXX`
- Longitud total: 24 caracteres
- Últimos 10 caracteres: hexadecimales (0-9, A-F) en mayúscula
- Ejemplo: `PROD-20261022-A3F7B2C9D1`

**Verificación en base de datos**:
```sql
SELECT codigo, LENGTH(codigo) as longitud
FROM producto 
ORDER BY id DESC LIMIT 1;
-- longitud debe ser 24
-- codigo debe coincidir con regex ^PROD-\d{8}-[A-Z0-9]{10}$
```

---

### Caso 8: Trazabilidad de Especificación

**Objetivo**: Verificar que PedidoDetalle conserve la referencia a la especificación solicitada.

**Pasos**:
1. Realizar Caso 1 (crear producto nuevo desde especificación)
2. Consultar el detalle del pedido creado

**Resultado esperado**:
- `PedidoDetalle.producto_version` tiene valor (el producto creado)
- `PedidoDetalle.especificacion_producto_solicitado_version` tiene valor (la versión de la especificación original)
- Ambos campos tienen valores simultáneamente

**Verificación en base de datos**:
```sql
SELECT 
    pd.producto_version_id,
    pd.especificacion_producto_solicitado_version_id,
    pv.codigo as producto_codigo,
    esp.version as especificacion_version
FROM pedido_detalle pd
LEFT JOIN producto_version pv ON pd.producto_version_id = pv.id
LEFT JOIN especificacion_producto_solicitado_version esp ON pd.especificacion_producto_solicitado_version_id = esp.id
JOIN pedido p ON pd.pedido_id = p.id
ORDER BY p.id DESC LIMIT 1;
-- Ambos IDs deben tener valores (no NULL)
```

---

### Caso 9: Homologación No Se Genera Automáticamente

**Objetivo**: Verificar que NO se asigne número de homologación ni se marque como homologado.

**Pasos**:
1. Realizar Caso 1 (crear producto nuevo)
2. Consultar el producto creado

**Resultado esperado**:
- `numero_homologacion = NULL`
- `homologado_por = NULL`
- `fecha_homologacion = NULL`
- `estado_homologacion = 'pendiente'`

**Verificación en base de datos**:
```sql
SELECT 
    estado_homologacion,
    numero_homologacion,
    homologado_por_id,
    fecha_homologacion
FROM producto 
ORDER BY id DESC LIMIT 1;
-- Todos deben ser NULL excepto estado_homologacion = 'pendiente'
```

---

### Caso 10: Diferencias Técnicas Impiden Reutilización Incorrecta

**Objetivo**: Verificar que productos con diferencias técnicas NO se consideren equivalentes.

**Datos previos**:
```sql
-- Crear producto con características diferentes
INSERT INTO producto (categoria_id, codigo, nombre, unidad_medida, estado, estado_homologacion)
VALUES (1, 'PROD-TEST-DIFERENTE', 'Producto Diferente', 'unidad', true, 'pendiente');

-- Supongamos ID 11
INSERT INTO producto_version (producto_id, material, capas, micraje, numero_version, estado)
VALUES (11, 'PEBD', 'monocapa', 30.00, 1, 'activa');

-- Supongamos versión ID 6
INSERT INTO especificacion_bolsa (producto_version_id, ancho_doblado, largo_doblado, fuelle, tipo_sello)
VALUES (6, 40.00, 50.00, false, 'fondo');
```

**Pasos**:
1. Crear solicitud con especificación diferente:
   - material: PEAD (diferente al PEBD del catálogo)
   - micraje: 25.00 (diferente al 30.00 del catálogo)
   - ancho_doblado: 35.00 (diferente al 40.00 del catálogo)
2. Formalizar cotización
3. Ejecutar viabilidad favorable
4. Aceptar cotización

**Resultado esperado**:
- Se crea **NUEVO** producto (no se reutiliza el diferente)
- El producto del catálogo (PROD-TEST-DIFERENTE) permanece sin cambios

**Verificación en base de datos**:
```sql
-- Debe haber 2 productos: el diferente y el nuevo
SELECT codigo FROM producto WHERE codigo LIKE 'PROD-TEST%' OR codigo LIKE 'PROD-2026%';
-- Debe ser 2

-- El pedido debe usar el nuevo producto, no el diferente
SELECT pv.codigo 
FROM pedido_detalle pd
JOIN producto_version pv ON pd.producto_version_id = pv.id
JOIN pedido p ON pd.pedido_id = p.id
ORDER BY p.id DESC LIMIT 1;
-- Debe ser el código nuevo (PROD-2026...), no PROD-TEST-DIFERENTE
```

---

## Comandos para Ejecutar Tests Automatizados

Desde el directorio `Backend`:

```bash
# Ejecutar todos los tests de la etapa 1
venv\Scripts\python.exe manage.py test apps.comercial.tests_pedido_producto -v 2

# Ejecutar un test específico
venv\Scripts\python.exe manage.py test apps.comercial.tests_pedido_producto.TestCreacionProductoDesdeCotizacion.test_generar_codigo_producto_unico -v 2

# Ejecutar con detalle de output
venv\Scripts\python.exe manage.py test apps.comercial.tests_pedido_producto -v 2 --debug-mode
```

---

## Verificación de Integridad Post-Pruebas

Después de ejecutar las pruebas, verificar:

```sql
-- Limpiar datos de prueba si es necesario
DELETE FROM pedido_detalle WHERE pedido_id IN (SELECT id FROM pedido WHERE created_at > NOW() - INTERVAL '1 day');
DELETE FROM pedido WHERE created_at > NOW() - INTERVAL '1 day';
DELETE FROM producto WHERE codigo LIKE 'PROD-TEST%' OR codigo LIKE 'PROD-2026%';
DELETE FROM producto_version WHERE producto_id IN (SELECT id FROM producto WHERE codigo LIKE 'PROD-TEST%' OR codigo LIKE 'PROD-2026%');
DELETE FROM especificacion_bolsa WHERE producto_version_id IN (SELECT id FROM producto_version WHERE producto_id IN (SELECT id FROM producto WHERE codigo LIKE 'PROD-TEST%' OR codigo LIKE 'PROD-2026%'));
```

---

## Observaciones y Atributos No Comparados

**IMPORTANTE**: La equivalencia técnica actual NO compara los siguientes campos que existen en `EspecificacionProductoSolicitadoVersion` pero NO en `ProductoVersion`:

- `opacidad` (alta/media/baja)
- `posicion_impresion` (centrada/personalizada)
- `distancia_impresion_superior/inferior/izquierda/derecha`
- `otras_caracteristicas` (texto libre)
- `tratamientos_acabados_especiales` (aromatizado, oxobiodegradable, perforada, precorte)
- `archivo_color_impresion` (archivo de referencia)

**Impacto**: Si dos especificaciones difieren SOLO en estos campos, se considerarán equivalentes y se reutilizará el producto incorrectamente.

**Decisión**: Estos campos no se agregaron a ProductoVersion en esta ETAPA 1 para evitar migraciones extensas. Se recomienda agregarlos en una ETAPA posterior de "enriquecimiento del catálogo" si se requiere distinción por estos atributos.
