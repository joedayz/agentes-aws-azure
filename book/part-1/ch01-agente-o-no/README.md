# Capítulo 1. Agente o no

[Libro](../../README.md) | [Siguiente: Modelos fundacionales →](../ch02-modelos/README.md)

> *Deterministic where possible, agentic where necessary, defensible whenever consequential.*

## La pregunta del capítulo

¿Este problema necesita un agente? Casi siempre la respuesta correcta es "solo una parte". Este capítulo da un criterio para decidirlo y lo comprueba resolviendo las mismas 8 peticiones de soporte de cuatro maneras.

## Cuatro arquitecturas

| Arquitectura | Quién decide el siguiente paso | Ejemplo |
|---|---|---|
| Aplicación tradicional | El código, siempre | Una expresión regular extrae el número de pedido y se consulta la base de datos |
| Workflow con LLM | El código; el modelo solo interpreta o redacta | Un modelo clasifica la intención y el código ejecuta el camino correspondiente |
| RAG | El código; el modelo responde con documentos recuperados | Se buscan los pasajes relevantes y el modelo responde citándolos |
| Agente | El modelo, en un bucle | El modelo elige herramientas, lee sus resultados y decide cuándo terminar |

```mermaid
flowchart LR
    subgraph T[Tradicional]
        t1[regla] --> t2[consulta] --> t3[plantilla]
    end
    subgraph W[Workflow]
        w1[LLM clasifica] --> w2{código enruta} --> w3[camino fijo]
    end
    subgraph R[RAG]
        r1[buscar] --> r2[LLM responde con fuentes]
    end
    subgraph A[Agente]
        a1[LLM decide] --> a2[herramienta] --> a1
        a1 --> a3[respuesta]
    end
```

Lo que cambia de izquierda a derecha es **quién controla el flujo**. Cada paso hacia la derecha gana flexibilidad y pierde previsibilidad, costo bajo y facilidad para auditar.

## Árbol de decisión

```mermaid
flowchart TB
    Q1{¿Las entradas y los pasos<br/>se pueden enumerar?} -->|sí| TR[Aplicación tradicional]
    Q1 -->|no, hay lenguaje natural| Q2{¿El camino es fijo una vez<br/>que se entiende la petición?}
    Q2 -->|sí| WF[Workflow:<br/>el LLM interpreta, el código decide]
    Q2 -->|no| Q3{¿Solo hace falta<br/>responder con documentos?}
    Q3 -->|sí| RAG[RAG con abstención]
    Q3 -->|no, hay que combinar<br/>herramientas o pasos variables| Q4{¿Hay acciones con<br/>consecuencias?}
    Q4 -->|no| AG[Agente con límites]
    Q4 -->|sí| AGC[Agente con límites,<br/>autorización y aprobación<br/>Parte III]
```

Señales de que **no** necesitas un agente:

- Puedes dibujar el diagrama de flujo completo de antemano.
- Un error de interpretación cuesta más que un formulario.
- Necesitas el mismo resultado cada vez para la misma entrada (auditoría, regulación).
- La latencia objetivo está por debajo de lo que tardan dos o tres llamadas al modelo.

Señales de que **sí** aporta:

- Las peticiones combinan intenciones ("¿dónde está mi pedido y cuántas vacaciones tengo?").
- El vocabulario del usuario no coincide con el de tus sistemas.
- El número de pasos depende de lo que devuelven las herramientas.

## Laboratorio

El laboratorio resuelve las mismas 8 peticiones con los cuatro enfoques (`approaches.py`) y mide aciertos, llamadas al modelo, latencia y costo. Cada enfoque se ejecuta 3 veces porque las respuestas de un modelo varían.

| Petición | Qué pone a prueba |
|---|---|
| `order`, `policy` | El caso fácil |
| `policy-synonym` | "Cena" y "viaje" frente a "meals" y "traveling" en el documento |
| `ticket` | Una acción con efecto (crear un ticket) |
| `unknown` | Información que no existe |
| `mixed` | Dos intenciones en una frase |
| `missing-id`, `bad-id` | Datos incompletos o inválidos |

```bash
pip install -e "book[dev]"          # una vez, desde la raíz del repositorio
cd book/part-1/ch01-agente-o-no
python lab.py                        # unos USD 0.003 en Amazon Bedrock
```

## Evidencia

Resultado de la ejecución registrada en [`evidence.md`](evidence.md) (3 ejecuciones de 8 peticiones, Nova Micro para clasificar y Nova Lite para responder):

| Enfoque | Aciertos por ejecución | Llamadas al modelo | Latencia media | Costo por ejecución |
|---|---|---|---|---|
| Tradicional | 5, 5, 5 | 0 | 0 ms | USD 0 |
| Workflow | 6, 6, 6 | 10 | 773 ms | USD 0.00006 |
| RAG | 2, 2, 2 | 5 | 350 ms | USD 0.00006 |
| Agente | 6, 8, 6 | 14.3 | 1624 ms | USD 0.00083 |

Qué dice la evidencia:

- **El agente es el único que llega a 8/8, y también el único que varía.** En tres ejecuciones sacó 6, 8 y 6.
- **El agente cuesta unas 13 veces más que el workflow** (USD 0.000833 frente a 0.000064 por ejecución) y tarda el doble. Con 10 000 peticiones al día son unos USD 31 al mes frente a unos USD 2.4. Con Nova Lite el costo absoluto es bajo; la proporción es lo que importa al cambiar a un modelo más caro (capítulo 2).
- **Los fallos del agente son de otra clase.** En las ejecuciones registradas:
  - inventó el pedido 1001 cuando el usuario no dio ninguno;
  - pidió más detalles en lugar de abrir el ticket;
  - devolvió dos veces una respuesta vacía;
  - una vez escribió la llamada a la herramienta como texto.
  El workflow no puede inventar un pedido: si no hay número, el código lo pide.
- **El workflow falla siempre en lo mismo:** sinónimos y peticiones mixtas. Es un fallo previsible, y por eso se puede corregir.
- **RAG solo no sirve para soporte:** no consulta pedidos ni crea tickets. Responde "no lo sé" de forma correcta, pero inútil.

Durante el laboratorio también aparecieron dos defectos de las comprobaciones, no de los modelos: "being processed" no contenía "processing" y "4-digit" no coincidía con "4 digits". Se corrigieron en `requests.json`. Una evaluación también es código y también tiene errores.

## Decisión

Para el soporte de Joedayz Cloud:

| Parte del sistema | Arquitectura | Motivo |
|---|---|---|
| Estado de pedido con número | Tradicional | Determinista, gratuito, instantáneo |
| Clasificación de la petición | Workflow (modelo pequeño) | Entender lenguaje natural, sin ceder el control |
| Preguntas de políticas | RAG con abstención | Responder solo con documentos (capítulo 4 corrige los sinónimos) |
| Peticiones mixtas o ambiguas | Agente con límites | Es donde el agente aporta aciertos que se pueden medir |
| Crear tickets y cualquier escritura | Nunca solo con el agente | Requiere controles (capítulos 5, 8 y Parte III) |

Es una arquitectura híbrida: el agente es el último recurso, no el punto de entrada. El patrón para combinarlos (router con caída al agente) se construye en el capítulo 6.

## Control

`tests/test_ch01.py` protege lo que hace valioso al camino determinista:

- El enfoque tradicional da la misma respuesta en 5 ejecuciones y no llama al modelo.
- El workflow pide el número de pedido en lugar de inventarlo.
- El límite del workflow con peticiones mixtas queda documentado como prueba: si alguien "arregla" el workflow, la prueba obliga a revisar la decisión.

```bash
cd book && pytest tests/test_ch01.py
```

## Ejercicios

1. Añade una petición con dos pedidos ("¿dónde están el 1001 y el 1002?") y mide los cuatro enfoques.
2. Cambia el agente a Nova Pro (`BedrockModel("us.amazon.nova-pro-v1:0")`) y compara aciertos frente a costo.
3. Implementa el router híbrido de la tabla de decisión y compáralo con el agente puro.
