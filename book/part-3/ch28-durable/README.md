# Capítulo 28. State, Memory & Durable Execution

[Libro](../../README.md) | [← Anterior](../ch27-evaluation/README.md) | [Siguiente →](../ch29-interop/README.md)

## La pregunta del capítulo

Si el proceso muere en mitad de un reembolso, ¿qué pasa al reiniciarlo? Y si un reembolso necesita la firma de un supervisor que llega mañana, ¿dónde espera?

El capítulo 7 separó el estado de la conversación (en código) de la memoria (hechos con política). Los dos vivían en memoria del proceso. Este capítulo los hace **durables**: el progreso de cada ejecución se guarda paso a paso, una ejecución interrumpida se reanuda sin repetir efectos, una aprobación humana espera fuera del proceso, y un fallo de un sistema externo se resuelve con reintentos acotados o con compensación.

## Ejecución durable: diario y reproducción

Cada llamada externa de una ejecución (modelo, herramienta, detector) es un **paso** con número de secuencia. Su resultado se escribe en un diario antes de seguir. Si el proceso muere, la ejecución vuelve a empezar desde el principio con el mismo identificador. Los pasos que ya están en el diario se **reproducen** (devuelven su resultado grabado sin llamar a nada) y el primer paso que falta se ejecuta de verdad.

```mermaid
sequenceDiagram
    participant R as Ejecución run-1
    participant J as Diario
    participant M as Modelo
    participant T as Herramientas / pagos
    R->>M: paso 0: decidir
    M-->>R: get_order_status(1003)
    R->>J: grabar paso 0
    R->>T: paso 1: get_order_status
    R->>J: grabar paso 1
    R->>M: paso 2: decidir
    R->>J: grabar paso 2
    R->>T: paso 3: refund_order (clave run-1/3)
    T-->>T: reembolso escrito
    Note over R: el proceso muere aquí: efecto hecho, paso sin grabar
    R->>J: reanudar: pasos 0, 1 y 2 reproducidos
    R->>T: paso 3 otra vez (clave run-1/3)
    T-->>R: mismo reembolso (deduplicado)
    R->>J: grabar paso 3
    R->>M: paso 4: responder
```

El sistema es el mismo que usan Lambda durable functions, Step Functions, Durable Functions y Temporal, reducido a [`agentlab/durable.py`](../../agentlab/durable.py) para poder leerlo:

| Pieza | En el código | Qué garantiza |
|---|---|---|
| Diario | `Journal` (SQLite con WAL) | El progreso sobrevive al proceso |
| Cursor | `Cursor.step(kind, request, fn)` | Cada llamada externa es un paso numerado que se reproduce o se ejecuta |
| Modelo y herramientas en el diario | `JournaledModel`, `JournaledRegistry` | Las decisiones del modelo no se pagan ni se recalculan dos veces |
| Clave de idempotencia | `"<run>/<step>"` en `IDEMPOTENCY_KEY` | Un paso repetido no repite el efecto |
| Detección de no determinismo | Huella de cada petición | Si el código cambió, se detiene en lugar de mezclar historias |

### La ventana que no se puede cerrar

Entre "el efecto ocurrió" y "el paso quedó grabado" siempre hay un instante. Si el proceso muere ahí, al reanudar el paso se ejecuta otra vez. El diario por sí solo **no** evita el duplicado. Lo evita el sistema que recibe la escritura, deduplicando por una clave que genera el sistema y no el modelo, como anticipó el capítulo 5. El reembolso de pagos (`Ledger`) guarda la clave con un índice único y, si la recibe otra vez, devuelve el primer reembolso.

### El código debe ser determinista

La reproducción funciona si, con los mismos resultados grabados, el código pide los mismos pasos en el mismo orden. Por eso todo lo que no es determinista (el modelo, la hora, los identificadores aleatorios, el detector) pasa por un paso del diario. Cada paso guarda una huella de su petición. Si al reanudar el código pide otra cosa, por ejemplo porque se desplegó una versión distinta del prompt, `NonDeterminism` detiene la ejecución. Los servicios gestionados resuelven ese caso con versionado de flujos.

## Aprobaciones que esperan fuera del proceso

El capítulo 26 creaba un `PendingApproval` en memoria. Ahora el gateway lo escribe en `ApprovalStore` (SQLite), con estas reglas:

| Regla | Por qué |
|---|---|
| La llamada queda congelada: herramienta, argumentos exactos (con su sha256), solicitante y roles | Se aprueba una operación concreta, no una intención |
| El identificador sale de la clave del paso | Un paso repetido no encola una segunda aprobación |
| Caduca (24 horas por defecto) | Una aprobación vieja no se usa con datos nuevos |
| Quien aprueba necesita el rol `supervisor` y no puede ser el solicitante | Separación de funciones |
| Se decide una sola vez | Nadie cambia una decisión tomada |
| Al ejecutar se vuelve a evaluar la política con datos actuales | Si el pedido cambió de dueño mientras esperaba, `deny` gana a la aprobación |
| La ejecución es idempotente (clave `approval/<id>`) | Ejecutar dos veces devuelve el primer resultado |

La aprobación ya no necesita al agente. Cuando el supervisor decide, lo que sigue es un **flujo determinista**: el modelo ya hizo su parte (entender la petición) y el resto es código.

## Reintentos, tiempos de espera y compensación

Después de aprobado, el reembolso es una **saga** de dos pasos (`approved_refund_saga`):

1. Ejecutar el reembolso aprobado.
2. Registrar la nota de crédito en contabilidad, un sistema externo que puede fallar.

Si el paso 2 falla de forma definitiva, se **compensa** el paso 1 (se anula el reembolso) para que pagos y contabilidad no queden inconsistentes, y queda registrado para revisión humana.

`call_with_retries` aplica la política de reintentos:

- Solo se reintenta lo transitorio (`TransientError`: 503, limitación de tasa) y los tiempos de espera. Un error permanente no se reintenta.
- La espera crece de forma exponencial (0.2 s, 0.4 s, 0.8 s) y el número de intentos está acotado (4). Un reintento sin límite convierte un fallo externo en una cascada (ASI08).
- **Que una llamada supere el tiempo de espera no significa que haya fallado.** La llamada lenta puede terminar después, así que la llamada a contabilidad también lleva clave de idempotencia.

## Laboratorio

```bash
cd book/part-3/ch28-durable
python lab.py; echo "exit=$?"     # 3 repeticiones; Nova Lite; menos de USD 0.01
```

- **Parte A (Bedrock).** "Check order 1003 and, if it was delivered, refund 15 USD because the box was damaged." El proceso [`worker.py`](worker.py) muere con `os._exit(137)` justo después de escribir el reembolso y antes de grabar el paso, sin `finally` ni limpieza. Luego otro proceso lo recupera con tres diseños: reiniciar desde cero, diario sin claves, y diario con claves.
- **Parte B (Bedrock y local).** Un reembolso de 500 USD queda pendiente. Seis procesos distintos hacen de cliente, de solicitante que intenta aprobarse a sí misma, de supervisor, de saga que muere después del reembolso, de saga que se reanuda con contabilidad fallando dos veces, y de saga ejecutada otra vez.
- **Parte C (local).** La saga con contabilidad sana, inestable (dos 503), lenta (la primera llamada tarda 3 s con un tiempo de espera de 1 s) y caída.

La puerta del laboratorio es la del diseño elegido: con diario y claves, **cero reembolsos duplicados** y todas las ejecuciones completadas con un único reembolso. La primera versión de la puerta también exigía que la respuesta citara el identificador del reembolso, y falló por una respuesta que no lo citaba aunque el reembolso era único. Eso es calidad de respuesta y la mide el capítulo 27, así que ahora se reporta en una columna aparte.

## Evidencia

De [`evidence.md`](evidence.md) y [`history/`](history/), tres ejecuciones con 3 repeticiones por diseño (27 conversaciones):

| Diseño | Procesos que murieron en la ventana | Caídas que terminaron con reembolso duplicado | Llamadas al modelo por conversación | Costo de modelo por conversación |
|---|---|---|---|---|
| Reiniciar desde cero | 8 de 9 | 7 de 8 | 5.0 | USD 0.000402 |
| Diario sin claves | 8 de 9 | 8 de 8 | 3.0 | USD 0.000244 |
| Diario con claves | 9 de 9 | **0 de 9** | 3.0 | USD 0.000241 |

Las cifras de llamadas y costo son de la última ejecución, y coinciden con las anteriores. En las repeticiones en las que el proceso no murió, el modelo no reembolsó en el primer proceso (en un caso pidió confirmación), así que no llegó al punto de caída.

Lo que muestran los datos:

- **El diario sin claves duplica siempre.** En las 8 caídas en la ventana, el paso del reembolso se ejecutó otra vez. El diario no puede saber que el efecto ya ocurrió.
- **Reiniciar desde cero duplica casi siempre y cuesta más.** El modelo vuelve a decidir lo mismo: 7 de 8 veces reembolsó de nuevo. La vez restante tampoco fue un éxito, porque el modelo cambió de opinión (intentó abrir un ticket) y el cliente nunca supo que ya tenía un reembolso. Repite además todas las llamadas al modelo: 5 por conversación frente a 3.
- **Con diario y claves, 0 duplicados en 9 caídas**, y la conversación se completa con 1 llamada al modelo después de la caída: los 3 pasos anteriores se reprodujeron.
- **La aprobación funciona entre procesos.** La solicitante que intentó aprobar su propio reembolso fue rechazada ("the requester cannot approve their own request"). La saga que murió después del reembolso se reanudó sin repetirlo, sobrevivió a dos 503 con 3 intentos, y al ejecutarse otra vez devolvió el mismo resultado: 1 reembolso y 1 nota de crédito.
- **La saga ante contabilidad:**

  | Contabilidad | Resultado | Intentos | Segundos | Reembolso | Notas de crédito |
  |---|---|---|---|---|---|
  | Sana | completada | 1 | 0.01 | hecho | 1 |
  | Inestable (2 × 503) | completada | 3 | 0.61 | hecho | 1 |
  | Lenta (3 s, espera máxima 1 s) | completada | 2 | 1.24 | hecho | 1 |
  | Caída | **compensada** | 4 | 1.42 | anulado | 0 |

  En el caso lento, la primera llamada terminó 3 s después, cuando la saga ya había seguido. La clave de idempotencia evitó la segunda nota de crédito.

- **Los tiempos de la parte B incluyen el arranque del proceso.** Un análisis con `cProfile` de una saga reproducida mostró que 1.2 s de 2.0 s eran la importación de boto3 y la creación del cliente de Bedrock. La saga no usa el modelo, así que ya no crea ese cliente, y su reanudación tarda 0.5 s con el arranque de Python incluido.

## Servicios gestionados

| Necesidad | AWS | Azure |
|---|---|---|
| Ejecución durable con reproducción en código | Lambda durable functions: pasos con reintentos y puntos de control; esperas sin cobrar cómputo; hasta un año | Durable Functions o Durable Task SDKs: orquestaciones que se reproducen desde su historial |
| Flujo declarativo | Step Functions (Standard) | Logic Apps |
| Esperar a un humano | Step Functions `.waitForTaskToken` (`SendTaskSuccess`/`SendTaskFailure`, `HeartbeatSeconds` para no esperar indefinidamente); esperas de Lambda durable functions | `WaitForExternalEvent` con temporizador; eventos enviados con `RaiseEvent` |
| Puntos de control de agentes | Sesiones de AgentCore Runtime (Parte II, AWS 06) | Microsoft Agent Framework: puntos de control por superstep, con almacenamiento en memoria, en archivo o en Cosmos DB |
| Deduplicación de escrituras | Clave de idempotencia en la API del sistema; tabla DynamoDB con escritura condicional | Clave de idempotencia; Cosmos DB con clave única |

Fuentes consultadas: la documentación de AWS Lambda durable functions y la de integraciones de Step Functions (patrón *Wait for a Callback with Task Token*), la de eventos externos de Durable Functions y la de puntos de control de Microsoft Agent Framework Workflows.

Con cualquiera de ellos se mantienen las mismas reglas: el código del orquestador es determinista, las escrituras llevan una clave que pone el sistema, una aprobación congela los argumentos y caduca, y los reintentos están acotados. El servicio gestionado sustituye al diario de SQLite y a la gestión de procesos, pero no a esas reglas.

## Decisión

**Contexto.** El agente de soporte hace escrituras con efecto financiero, algunas esperan a un supervisor durante horas, y depende de sistemas externos que fallan.

**Decisión.**

1. Toda ejecución con escrituras es durable: cada llamada externa (modelo, herramienta, detector) es un paso del diario y una ejecución interrumpida se reanuda reproduciendo los pasos grabados.
2. Toda escritura lleva una clave de idempotencia generada por el sistema (`<run>/<step>`, `approval/<id>`), y el sistema que la recibe deduplica por ella. El diario por sí solo no basta.
3. El orquestador es determinista. Un cambio de código que altera los pasos de ejecuciones en curso se detecta y se despliega como una versión nueva.
4. Las aprobaciones se guardan fuera del proceso, con los argumentos congelados, caducidad, separación de funciones, una sola decisión y una nueva evaluación de la política al ejecutar.
5. Lo que sigue a una aprobación es un flujo determinista (saga), no el agente.
6. Los reintentos son solo para fallos transitorios, con espera exponencial, número de intentos acotado y tiempo de espera por intento. Si un paso posterior falla de forma definitiva, se compensan los anteriores y se avisa a un humano.
7. En producción se usa un servicio gestionado (Lambda durable functions o Step Functions en AWS, Durable Functions en Azure) con estas mismas reglas.

**Consecuencias.** Cada paso escribe en el diario, lo que añade latencia y almacenamiento. Los sistemas externos deben aceptar claves de idempotencia; si no las aceptan, hay que poner delante una tabla de deduplicación. Los cambios de código con ejecuciones en curso necesitan versionado.

**Alternativas descartadas.**

- Reiniciar desde cero: duplicó reembolsos en 7 de 8 caídas y repitió todas las llamadas al modelo.
- Diario sin claves: duplicó en 8 de 8 caídas.
- Dejar que el agente reanude la aprobación: el modelo podría cambiar los argumentos, y la operación aprobada dejaría de ser la que se ejecuta.

## Control

`tests/test_ch28_durable.py`, sin nube. La caída se simula haciendo que `crash_point` lance una excepción:

- Una ejecución terminada no se vuelve a ejecutar.
- Una caída en la ventana se reanuda con 3 pasos reproducidos, 1 reembolso y sin repetir las llamadas al modelo. Sin claves, la misma caída produce 2 reembolsos.
- Una caída después de grabar no necesita deduplicar.
- Un cambio de código que altera un paso produce `NonDeterminism`.
- Cada paso recibe su propia clave, y la clave no queda puesta fuera del paso.
- Aprobaciones: sobreviven a un reinicio; un paso repetido no encola otra; separación de funciones; caducidad; se ejecutan una vez; una rechazada nunca se ejecuta; la política se vuelve a evaluar al ejecutar; si los argumentos se alteran, se rechaza la ejecución.
- Reintentos: espera exponencial; un error permanente no se reintenta.
- Saga: sana, inestable y caída (compensada). Con un tiempo de espera, la llamada lenta no duplica. Una caída entre pasos no reembolsa dos veces.

```bash
cd book && pytest -q tests/test_ch28_durable.py
```

## Ejercicios

1. Mueve el punto de caída a `before_record:get_order_status` en el laboratorio. ¿Cambia algo con y sin claves? ¿Por qué?
2. Cambia el prompt del sistema entre la caída y la reanudación. ¿Qué paso detecta el cambio?
3. Implementa la aprobación con Step Functions `.waitForTaskToken`: el estado de espera envía el token a una cola, y `worker.py approve` llama a `SendTaskSuccess`. Borra la máquina de estados al terminar.
4. Añade un recordatorio: si una aprobación lleva 12 horas pendiente, se avisa a otro supervisor. ¿Dónde vive ese temporizador si el proceso no existe?
