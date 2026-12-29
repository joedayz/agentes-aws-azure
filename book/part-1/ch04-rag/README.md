# Capítulo 4. RAG

[Libro](../../README.md) | [← Anterior](../ch03-prompts/README.md) | [Siguiente →](../ch05-herramientas/README.md)

## La pregunta del capítulo

¿Cuándo recupero documentos, cómo los recupero y cuándo me callo? RAG tiene dos mitades que fallan de forma distinta: **recuperar** el texto correcto y **responder** solo con él. Hay que medirlas por separado, porque se corrigen en sitios distintos.

```mermaid
flowchart LR
    Q[Pregunta] --> R[Recuperar<br/>BM25, embeddings o híbrido]
    R --> T{¿Puntuación del mejor<br/>pasaje ≥ umbral?}
    T -->|no| A[I do not know<br/>sin llamar al modelo]
    T -->|sí| G[Responder solo con<br/>los pasajes, citándolos]
    G --> V{¿La respuesta trae<br/>los datos y condiciones?}
```

## Decisiones de diseño

| Decisión | Opciones | Qué mide el laboratorio |
|---|---|---|
| Cómo recuperar | Palabras clave (BM25), embeddings, híbrido (RRF) | hit@1 y hit@3 por tipo de pregunta |
| Cuándo abstenerse | Siempre preguntar al modelo, o un umbral antes | Si las puntuaciones separan preguntas con respuesta de preguntas sin respuesta |
| Cómo responder | Prompt de fundamentación estricto o que admite sinónimos | Aciertos de extremo a extremo |

La abstención determinista vale mucho: una pregunta sin respuesta en los documentos no gasta tokens y no le da al modelo ocasión de inventar.

## Laboratorio

18 preguntas sobre los 6 documentos del manual (`data/docs`):

| Tipo | Casos | Ejemplo |
|---|---|---|
| Léxicas | 6 | "¿Cuántos días a la semana puedo trabajar desde casa?" (el documento dice "work from home") |
| Sinónimos | 6 | "¿Me cubren la cena en un viaje?" (el documento dice "meals" y "traveling") |
| Paráfrasis | 2 | "¿Qué días tengo que ir a la oficina?" |
| Fuera del corpus | 4 | Salario del CEO, estacionamiento, permiso parental, opciones sobre acciones |

```bash
cd book/part-1/ch04-rag
python lab.py      # Titan Embeddings v2 (con caché local) y Nova Lite; unos USD 0.005 la primera vez
```

## Evidencia

De [`evidence.md`](evidence.md).

**Recuperación** (14 preguntas con respuesta):

| Recuperador | Léxicas hit@1 | Sinónimos hit@1 | Sinónimos hit@3 | Paráfrasis hit@1 |
|---|---|---|---|---|
| BM25 | 6/6 | 2/6 | 4/6 | 1/2 |
| Embeddings | 6/6 | 6/6 | 6/6 | 2/2 |
| Híbrido (RRF) | 6/6 | 4/6 | 6/6 | 2/2 |

**Abstención** (puntuación del mejor pasaje):

| Recuperador | Con respuesta | Sin respuesta | Umbral calibrado | Separación |
|---|---|---|---|---|
| BM25 | 0.000 a 8.272 | 0.000 a 2.449 | 0.000 | 78%: no separa, nunca se abstiene |
| Embeddings | 0.230 a 0.775 | 0.068 a 0.201 | 0.230 | 100% |
| Híbrido (coseno) | 0.092 a 0.775 | 0.068 a 0.145 | 0.149 | 94% |

**De extremo a extremo** (Nova Lite, umbral calibrado):

| Recuperador | Fundamentación v1 (estricta) | Fundamentación v2 (sinónimos) |
|---|---|---|
| BM25 | 13/18 | 12/18 |
| Embeddings | 15/18 | **16/18** |
| Híbrido | 14/18 | 14/18 |

Qué dice la evidencia:

1. **Las palabras clave no entienden sinónimos.** BM25 encontró el documento correcto en primer lugar en 2 de 6 preguntas con sinónimos; los embeddings, en 6 de 6.
2. **Solo los embeddings permiten abstenerse con un umbral.** Sus puntuaciones de "con respuesta" y "sin respuesta" no se solapan. Las de BM25 sí, y su mejor umbral es 0, es decir, no abstenerse nunca.
3. **El híbrido no gana siempre.** Con 12 fragmentos, BM25 aporta más ruido que señal y empeora el primer puesto en preguntas con sinónimos (4/6 frente a 6/6). En corpus grandes, con códigos o nombres propios, el resultado puede invertirse: hay que medirlo con tus datos.
4. **Recuperar bien no basta.** Con el documento correcto delante, el modelo respondió "I do not know" a "cena" (el texto dice "meals"), a "holidays" e incluso a "vacation days" (el texto dice "paid time off"). La instrucción "responde SOLO con las fuentes" lo volvió demasiado literal.
5. **El prompt v2 corrige parte, y crea otro fallo.** Admitir términos equivalentes subió los embeddings a 16/18, pero aparecieron respuestas incompletas: "¿Pagan mi wifi?" → "Sí" sin los 80 USD. "¿Premium economy en un viaje largo?" → "Sí" sin la condición de más de 6 horas. Una respuesta sobre una política sin sus condiciones puede ser peor que no responder.
6. **Una ejecución varía.** Embeddings con v1 sacó 14/18 en una ejecución y 15/18 en otra.

Límite del laboratorio: los umbrales se calibran sobre las mismas 18 preguntas con las que se puntúan, así que la separación del 100% es optimista. Con datos reales se calibra con un conjunto y se mide con otro distinto.

## Decisión

| Elemento | Elección | Motivo |
|---|---|---|
| Recuperación | Embeddings | 14/14 en primer lugar; el híbrido no aportó con este corpus |
| Abstención | Umbral de coseno 0.230, antes de llamar al modelo | Separación del 100% en este conjunto; preguntas sin respuesta a costo cero |
| Fundamentación | Prompt v2, con una regla más pendiente | Resuelve sinónimos; las respuestas deben incluir importes y condiciones (ejercicio 1) |

El mismo criterio vale en la nube: la lección AWS 03 usa Knowledge Bases con S3 Vectors y la Azure 03 usa AI Search híbrido con reranker semántico. Allí también hay que medir antes de suponer que el híbrido gana.

## Control

`tests/test_ch04.py`, sin llamadas a la nube (embeddings simulados):

- RRF premia los documentos que aparecen en las dos listas e ignora la escala de las puntuaciones.
- Los embeddings resuelven un sinónimo que las palabras clave no ven.
- El híbrido devuelve puntuaciones de coseno, para que el umbral siga teniendo sentido.
- La calibración elige el umbral que mejor separa.
- Una pregunta fuera del corpus se abstiene sin llamar al modelo.

## Ejercicios

1. Escribe `grounded/v3` exigiendo "incluye importes y condiciones" y mide si corrige wifi y premium economy sin romper lo demás.
2. Divide las preguntas en dos mitades: calibra el umbral con una y mide con la otra.
3. Añade 20 documentos de relleno y comprueba si el híbrido supera a los embeddings.
4. Cambia `dimensions=512` por 256 y 1024 y compara recuperación y costo.
