# Capítulo 2. Modelos fundacionales

[Libro](../../README.md) | [← Anterior](../ch01-agente-o-no/README.md) | [Siguiente →](../ch03-prompts/README.md)

## La pregunta del capítulo

¿Qué modelo uso? La pregunta está mal planteada. Un modelo no se mide solo: se mide **con un prompt, para una tarea, contra un requisito**. Y la mejor respuesta a menudo no es un modelo más grande, sino sacar una parte del problema del modelo.

## Lo que un arquitecto necesita saber de un LLM

| Propiedad | Qué significa en la práctica |
|---|---|
| Tokens | Se paga por tokens de entrada y de salida, y la salida suele costar 4 veces más (`data/prices.json`) |
| Ventana de contexto | Todo lo que el modelo "sabe" en una llamada: instrucciones, historial, documentos y herramientas |
| No determinismo | La misma entrada puede dar respuestas distintas, incluso con temperatura 0 |
| Latencia | Crece con los tokens de salida y con el tamaño del modelo |
| Razonamiento | Puede mejorar con espacio para "pensar", que son tokens que pagas |
| Fiabilidad aritmética | Baja. Un cálculo exacto lo debe hacer el código |

```mermaid
flowchart LR
    R[Requisitos<br/>exactitud, p95, costo] --> M[Medir cada modelo<br/>con el prompt real]
    M --> S{¿Alguno cumple?}
    S -->|sí| C[El más barato que cumple]
    S -->|no| A[Cambiar la arquitectura<br/>antes que el modelo]
    A --> M
```

## Laboratorio

Compara Nova Micro, Lite y Pro en 8 tareas de tres tipos, con dos versiones de cada prompt:

| Tipo | Ejemplo | Versión ingenua | Versión trabajada |
|---|---|---|---|
| Extracción | Intención y número de pedido en JSON | Ejemplo ambiguo `"order_id": "..."` | Reglas explícitas: `""` si no hay pedido, nunca `null` |
| Razonamiento | Días de vacaciones con traspaso; reembolso con tope diario | "Responde solo con el número" | Paso a paso y una última línea `Answer: <n>` |
| Respuesta con fuente | Responder solo con el texto dado | Igual en las dos | Igual en las dos |

Cada tarea se ejecuta 3 veces con temperatura 0 y una vez más con temperatura 1.0. La elección la hace una regla (`agentlab.selection.select_model`): **el modelo más barato que cumple exactitud ≥ 90% y p95 ≤ 3 s con los prompts trabajados**.

```bash
cd book/part-1/ch02-modelos
python lab.py           # unos USD 0.02
```

## Evidencia

De [`evidence.md`](evidence.md) (3 ejecuciones por tarea, temperatura 0):

| Modelo | Prompts | Exactitud | Extracción | Razonamiento | Con fuente | p95 | Costo por petición |
|---|---|---|---|---|---|---|---|
| Nova Micro | ingenuos | 71% | 89% | 33% | 100% | 922 ms | USD 0.000004 |
| Nova Micro | trabajados | 62% | 33% | 67% | 100% | 1309 ms | USD 0.000015 |
| Nova Lite | ingenuos | 50% | 33% | 33% | 100% | 921 ms | USD 0.000007 |
| Nova Lite | trabajados | 83% | 100% | 56% | 100% | 1735 ms | USD 0.000028 |
| Nova Pro | ingenuos | 50% | 33% | 33% | 100% | 978 ms | USD 0.000098 |
| Nova Pro | trabajados | 92% | 100% | 78% | 100% | 1940 ms | USD 0.000295 |

Con temperatura 1.0, Nova Lite con prompts trabajados bajó a 79% de exactitud, y solo el 38% de las tareas dio la misma respuesta en las tres ejecuciones.

Qué dice la evidencia:

1. **El prompt pesa más que el modelo.** Con prompts ingenuos, Lite y Pro empatan en 50%. Pro con un prompt ingenuo sale peor que Lite con uno trabajado, y cuesta 3.5 veces más.
2. **Lo que falló en extracción era el prompt, no el modelo.** Los modelos entendían la intención, pero ante `"order_id": "..."` Pro copió los puntos suspensivos y Lite devolvió `null`. El contrato estricto (`""`, nunca `null`) es lo que necesita el código que consume la respuesta.
3. **Una mejora para un modelo puede empeorar otro.** Micro bajó de 89% a 33% en extracción con el prompt trabajado: clasificó todo como `other`, que es justo el valor del ejemplo incluido en el prompt. Los modelos pequeños copian los ejemplos. Por eso un prompt se prueba contra cada modelo que lo va a usar (capítulo 3).
4. **La aritmética es poco fiable en todos los modelos.** En "30 días al año, se traspasan hasta 10; Ana usó 12" la respuesta es 40. Lite respondió 10 y Pro 28. Ni pidiendo pasos se llega al 100%.
5. **La regla elige Pro**, el único por encima del 90%. Cuesta unas 10 veces más que Lite.
6. **El repetir no es opcional.** Con temperatura 0, la proporción de tareas que dieron la misma respuesta en las tres ejecuciones fue del 50% al 100%, según el modelo.

## Decisión

| Opción | Exactitud medida | Costo por petición | Veredicto |
|---|---|---|---|
| Nova Pro con prompts trabajados | 92% | USD 0.000295 | Cumple, pero paga 10 veces más por la aritmética |
| Nova Lite con prompts trabajados | 83% | USD 0.000028 | No cumple: falla solo en aritmética |
| **Nova Lite + cálculo en código** | 100% en extracción y respuestas con fuente | USD 0.000028 | **Elegida** |

La aritmética de políticas (días traspasados, topes de reembolso) se hace con código determinista que el agente invoca como herramienta (capítulo 5). El modelo se queda con lo que sí hace bien: interpretar la petición y redactar la respuesta. Es el principio del libro aplicado a la elección de modelo: *deterministic where possible*.

Plantilla para registrar esta decisión: `docs/adr-template.md`.

## Control

`tests/test_ch02.py`:

- La regla elige el modelo más barato que cumple todos los requisitos. Si se relaja la exactitud al 80%, elige Lite.
- "Ningún modelo cumple" es un resultado explícito con los motivos de cada rechazo.
- El contrato de extracción es estricto: `null` y `"..."` no son `""`.
- La línea `Answer:` se interpreta bien.

## Ejercicios

1. Cambia el ejemplo del prompt de extracción para que no sea `other` y mide de nuevo Nova Micro.
2. Añade una herramienta `vacation_balance(used_days)` y repite las tareas de razonamiento con un agente.
3. Mide el costo de los tokens de "pensar": compara los tokens de salida de los prompts ingenuos y los trabajados.
4. Actualiza los precios con `python tools/fetch_prices.py` y comprueba si cambia la decisión.
