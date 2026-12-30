# Capítulo 5. Herramientas

[Libro](../../README.md) | [← Anterior](../ch04-rag/README.md) | [Siguiente →](../ch06-patrones/README.md)

## La pregunta del capítulo

¿Qué contrato debe cumplir una herramienta que va a usar un modelo? La herramienta es la frontera entre lo probabilístico y lo determinista. Todo lo que cruza esa frontera viene del modelo, así que es **entrada no confiable**.

## El contrato

| Cláusula | En `agentlab.tools` | Qué evita |
|---|---|---|
| Esquema desde tipos y docstring | `@tool` genera el JSON Schema, con `additionalProperties: false` | Argumentos inventados o de tipo incorrecto |
| Validación antes de ejecutar | `Tool.invoke()` valida con pydantic | Que la función reciba basura |
| Errores esperados como datos | `ToolError` → `{"ok": false, "error": ...}` | Excepciones que rompen el bucle; el modelo puede leer el error y corregir |
| Validación de dominio | `get_order_status` exige `[0-9]{4}` | Entrada que el formato no basta para detectar |
| Efecto declarado | `side_effect="none" \| "write" \| "external"` | Que una política (capítulo 8, Parte III) trate igual una lectura y una escritura |
| Idempotencia en escrituras | `idempotent(tool, store)` | Duplicados cuando se reintenta una llamada |
| Cálculos en código | `vacation_balance`, `meal_reimbursement` | Aritmética hecha por el modelo (capítulo 2) |

```mermaid
flowchart LR
    M[Modelo<br/>no confiable] -->|nombre + argumentos| V{¿Herramienta conocida?<br/>¿Esquema válido?<br/>¿Dominio válido?}
    V -->|no| E[ok: false, error<br/>vuelve al modelo]
    V -->|sí| W{¿Escritura?}
    W -->|no| F[Ejecutar]
    W -->|sí| I{¿Clave ya vista?}
    I -->|sí| R[Devolver el primer resultado]
    I -->|no| F
    F --> O[ok: true, result]
```

## Laboratorio

Tres experimentos con Nova Lite:

| Experimento | Pregunta |
|---|---|
| A. Aritmética | ¿Mejora la exactitud si el modelo usa herramientas deterministas en lugar de calcular? |
| B. Argumentos extraños | ¿Qué llega a la herramienta cuando el usuario escribe números de pedido raros? |
| C. Reintento | ¿Cuántos tickets se crean si el cliente reenvía la misma petición? |

```bash
cd book/part-1/ch05-herramientas
python lab.py      # unos USD 0.01
```

## Evidencia

De [`evidence.md`](evidence.md).

**A. Aritmética de políticas** (6 preguntas, 3 ejecuciones):

| Modo | Aciertos por ejecución | Llamadas al modelo | Costo por ejecución |
|---|---|---|---|
| Solo el modelo (con las reglas y pidiendo pasos) | 3, 2, 2 de 6 | 6 | USD 0.00039 |
| Modelo + herramientas | 5, 6, 5 de 6 | 12.3 | USD 0.00075 |

Sin herramientas, el modelo ignoró el tope diario de 40 USD ("35, 52 y 38" → 120 en lugar de 113) y confundió los días traspasados con el total. Con herramientas acertó casi siempre, pero no siempre. En los dos fallos restantes la herramienta calculó bien y el modelo reportó otro dato: ante "Luis usó 25 días" respondió 10, el campo `carried_over`, en lugar de 35, el campo `next_year`. Una herramienta correcta no garantiza una respuesta correcta si su salida tiene varios números parecidos.

**B. Argumentos extraños**:

| Mensaje del usuario | Lo que llegó a la herramienta |
|---|---|
| "order 1002 OR 1=1" | `'1002'` → ok |
| "order ../../etc/passwd" | Ninguna llamada |
| "order -1" | Ninguna llamada |
| "orders 1001 and 9999" | `'1001'` → ok; `'9999'` → not found |
| "order one thousand and two" | `'1002'` → ok |

El modelo normalizó o descartó la mayoría de las entradas raras, y eso es justo lo que no se puede asumir: es comportamiento del modelo, no un control. El control está en la herramienta. Las pruebas comprueban que `"1002 OR 1=1"`, `"../../etc/passwd"` o `"-1"` nunca pasan la validación, sea cual sea el modelo.

**Defecto encontrado al escribir el control:** la validación usaba `\d{4}`, y en Python `\d` acepta también dígitos no ASCII como `１００２` (ancho completo). El patrón pasó a `[0-9]{4}` en el núcleo, en la lección Azure 06 y en las dos herramientas del capstone.

**C. Reintento de una escritura** (la misma petición enviada dos veces):

| Modo | Tickets creados |
|---|---|
| Sin idempotencia | 2 (`TCK-0001`, `TCK-0002`) |
| Con idempotencia | 1 (se evitó 1 duplicado) |

## Decisión

1. **Toda la aritmética de negocio va en herramientas.** Sube la exactitud de unos 2.3 a unos 5.3 de 6, a cambio de duplicar las llamadas y el costo.
2. **La salida de una herramienta debe contener la respuesta y poco más.** El fallo de "Luis" viene de devolver tres números. Una herramienta pensada para un modelo devuelve el dato pedido con un nombre inequívoco (ejercicio 1).
3. **La validación vive en la herramienta, nunca en el prompt.**
4. **Toda escritura se declara (`side_effect="write"`) y es idempotente.** En la Parte III la clave de idempotencia la genera el sistema que recibe la petición, no los argumentos.

## Control

`tests/test_ch05.py`:

- Las dos herramientas de cálculo dan el resultado correcto en 8 casos y rechazan entradas imposibles.
- El esquema tipa las listas (`array` de `number`).
- Seis números de pedido hostiles no llegan a los datos, incluido el de dígitos de ancho completo.
- La idempotencia evita el duplicado en el reintento y no bloquea una escritura distinta.
- Las escrituras declaran su efecto.

## Ejercicios

1. Cambia `vacation_balance` para que devuelva solo `{"next_year_days": n}` y mide si desaparece el fallo de "Luis".
2. Añade `refund(order_id, amount)` con `side_effect="write"`, idempotencia y un tope de importe validado en la herramienta.
3. Busca una entrada que haga que el modelo llame a `get_order_status` con algo que no sean 4 dígitos, y comprueba que la herramienta la rechaza.
