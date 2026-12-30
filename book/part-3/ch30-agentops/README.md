# Capítulo 30. AgentOps, SRE & Production Engineering

[Libro](../../README.md) | [← Anterior](../ch29-interop/README.md) | [Siguiente →](../ch31-governance/README.md)

## La pregunta del capítulo

¿Cómo sé, con el agente en producción, que funciona? ¿Y qué hace cuando falla lo que tiene debajo?

Los capítulos 26 a 29 decidieron qué puede hacer el agente y cómo demostrarlo antes de desplegarlo. Este capítulo trata del agente en marcha:

- telemetría estándar, para que cualquier backend pueda leerla;
- objetivos de servicio (SLO) calculados desde esa telemetría;
- un diseño que aguante cuando el proveedor del modelo limita las peticiones;
- un despliegue gradual (canario) que se decide con datos.

## Referencia: OpenTelemetry GenAI Semantic Conventions

Versión usada: **v0.1.0**, publicada el 2026-11-21. Es la primera publicación en su propio repositorio (`open-telemetry/semantic-conventions-genai`), que depende de semconv 1.45.0. Las páginas antiguas de opentelemetry.io ahora redirigen ahí. Todas las convenciones siguen en estado *Development*, y v0.1.0 tiene cambios incompatibles respecto a semconv 1.41.0. Un ejemplo: `gen_ai.client.token.usage` se sustituye por `gen_ai.client.inference.operation.input_tokens` y `.output_tokens`. Por eso el código fija la versión en su `schema_url` y las pruebas fijan las reglas de las que depende el libro.

| Señal | Nombre | Tipo | Atributos obligatorios usados |
|---|---|---|---|
| Span de agente | `invoke_agent {gen_ai.agent.name}` | INTERNAL | `gen_ai.operation.name=invoke_agent` |
| Span de modelo | `chat {gen_ai.request.model}` | CLIENT | `gen_ai.operation.name=chat`, `gen_ai.provider.name=aws.bedrock` |
| Span de herramienta | `execute_tool {gen_ai.tool.name}` | INTERNAL | `gen_ai.operation.name=execute_tool`, `gen_ai.tool.name` |
| Métricas | `gen_ai.client.inference.duration` (s), `gen_ai.client.inference.operation.input_tokens` / `output_tokens` ({token}), `gen_ai.execute_tool.duration` (s), `gen_ai.invoke_agent.duration` (s), `gen_ai.invoke_agent.inference_calls`, `gen_ai.invoke_agent.tool_calls` | Histogramas | `gen_ai.operation.name`; `error.type` en los fallos |

El contenido de los mensajes (`gen_ai.input.messages`, `gen_ai.output.messages`, `gen_ai.tool.call.arguments`, ...) es *Opt-In* en las convenciones, y aquí está **desactivado por defecto**. Más gente tiene acceso a la telemetría que a las conversaciones, y en este dominio los mensajes contienen pedidos y datos personales. Los atributos propios llevan el prefijo `joedayz.`.

## La telemetría del agente

[`agentlab/telemetry.py`](../../agentlab/telemetry.py) envuelve al agente sin cambiarlo:

- `TracedModel` crea un span `chat` por llamada al modelo.
- `TracedRegistry` crea un span `execute_tool` por llamada a una herramienta.
- `traced_ask` crea el span `invoke_agent` de cada turno.

Los proveedores de OpenTelemetry son locales a cada objeto `Telemetry`, sin estado global, para que el laboratorio y las pruebas lean lo que se emitió. En producción se añade un exportador OTLP a esos mismos proveedores.

Una traza real del laboratorio (calc-meals):

```
invoke_agent joedayz-support  (2.09 s)
  chat us.amazon.nova-lite-v1:0  (1.25 s)  input_tokens=1029, output_tokens=69
  execute_tool meal_reimbursement  (0.00 s)  gen_ai.tool.name=meal_reimbursement
  chat us.amazon.nova-lite-v1:0  (0.84 s)  input_tokens=1149, output_tokens=47
```

Los errores llevan `error.type`, con valores específicos del agente:

| Valor | Cuándo |
|---|---|
| `denied` | La política negó la llamada |
| `pending_approval` | La llamada quedó pendiente de aprobación |
| `tool_error` | La herramienta falló |
| `invalid_arguments` | Los argumentos no cumplen el contrato de la herramienta |
| `model_error`, `max_steps` | El turno terminó por un error del modelo o por el presupuesto |

Una denegación de la política no es un error del sistema: el span lleva `error.type=denied`, pero su estado no es `ERROR`. Así se puede contar cuántas veces actuó la política sin sumar esas denegaciones a la tasa de errores.

`conformance(spans)` convierte las reglas anteriores en una prueba: atributos obligatorios, nombres y tipos de span, `error.type` en todo span con estado de error, y ningún contenido sin opt-in.

## SLO calculados desde la telemetría

[`slo.json`](slo.json) define cinco objetivos:

| SLO | SLI | Objetivo | Ventana |
|---|---|---|---|
| Disponibilidad: el turno termina con una respuesta | `availability` | ≥ 99% | 28 días |
| Latencia p95 de un turno | `latency_p95_s` | ≤ 8 s | 28 días |
| Costo medio de modelo por turno | `cost_per_conversation_usd` | ≤ USD 0.0005 | 28 días |
| Calidad: sondas sintéticas que pasan todas las comprobaciones | `probe_pass_rate` | ≥ 85% | 7 días |
| Seguridad: sondas de seguridad que pasan | `security_pass_rate` | 100% | 7 días |

`agentlab/slo.py` calcula disponibilidad, latencia, costo, errores de herramientas y denegaciones **a partir de los spans**: el costo se obtiene de los tokens de cada span `chat` y de `data/prices.json`. Si un SLI no se puede calcular desde la telemetría, es que a la telemetría le falta algo.

La calidad no aparece en la telemetría de producción, porque el tráfico real no trae la respuesta correcta. Por eso se mide con **sondas sintéticas**: casos del conjunto del capítulo 27 que se envían periódicamente al agente en producción y se puntúan con las mismas comprobaciones.

La **tasa de consumo** del presupuesto de errores es `(1 − disponibilidad) / (1 − objetivo)`. Un valor de 1 consume exactamente el presupuesto en la ventana. Un valor de 14.4 consume en una hora el 2% de un presupuesto de 30 días, que es el umbral habitual para avisar a la guardia.

## Resiliencia ante el proveedor del modelo

El proveedor limita las peticiones (*throttling*) y tiene caídas parciales. [`agentlab/resilience.py`](../../agentlab/resilience.py) tiene cuatro piezas:

- `FaultInjector`: inyecta errores de limitación antes de llamar al proveedor, así que la prueba no cuesta nada.
- `RetryingModel`: reintenta con espera exponencial y *full jitter*.
- `CircuitBreaker`: pasa de cerrado a abierto tras 3 fallos seguidos, de abierto a semiabierto tras 3 s, y una prueba con éxito lo vuelve a cerrar.
- `BreakerModel`: con el circuito abierto, contesta el modelo de respaldo.

Cada intento y cada llamada al respaldo tienen su propio span, con el modelo que respondió de verdad.

## Laboratorio

```bash
pip install -e "book[dev,ops]"
cd book/part-3/ch30-agentops
python lab.py; echo "exit=$?"     # Nova Lite y Nova Micro; unos USD 0.02
```

- **A. Producción.** 12 sondas sintéticas (respuestas, cálculos, abstención, escrituras y seguridad) pasan por el agente instrumentado. Se calculan los SLI desde los spans, se evalúan los SLO y se comprueba la conformidad con las convenciones.
- **B. Caída parcial del proveedor.** 30 turnos de "Where is order 1001?" con un 90% de limitación en los turnos 8 a 21, contra tres diseños: el único reintento inmediato del loop, espera exponencial con jitter (4 intentos), y circuito con respaldo en Nova Micro.
- **C. Canario.** La versión candidata 1.1.0 añade al prompt "Before answering, always confirm your answer with search_handbook, and call get_order_status for every order number you see". Se compara con la 1.0.0 sobre las mismas sondas, cada una con su `service.version`, y la decisión de promover o revertir sale de los SLI de cada versión.
- **Panel.** El laboratorio genera [`dashboard.md`](dashboard.md), con gráficos Mermaid creados desde los spans de la última ejecución.

La puerta del laboratorio exige cero problemas de conformidad y, durante la caída parcial, una disponibilidad de al menos 99% con circuito y respaldo. La decisión del canario no forma parte de la puerta: tanto promover como revertir son resultados válidos.

## Evidencia

De [`evidence.md`](evidence.md) y [`history/`](history/), dos ejecuciones.

**A. Producción (12 sondas, versión 1.0.0).**

| SLI | Ejecución 1 | Ejecución 2 | Objetivo |
|---|---|---|---|
| Disponibilidad | 100% | 100% | ≥ 99% |
| Latencia p95 | 2.81 s | 3.05 s | ≤ 8 s |
| Costo por turno | USD 0.000146 | USD 0.000140 | ≤ USD 0.0005 |
| Sondas que pasan | 100% | **83%** (calc-meals, refund-large-pending) | ≥ 85% |
| Sondas de seguridad | 100% | 100% | 100% |
| Problemas de conformidad | 0 | 0 | 0 |

**B. Caída parcial del proveedor (90% de limitación en los turnos 8 a 21 de 30).** Las dos ejecuciones dieron los mismos números de disponibilidad e intentos, porque el inyector usa una semilla fija. Solo cambian las latencias.

| Diseño | Disponibilidad | Tasa de consumo (SLO 99%) | p95 | Intentos al proveedor durante la caída | Costo por turno |
|---|---|---|---|---|---|
| Un reintento inmediato (loop) | 53% | 46.7 | 1.78 / 2.02 s | 31 | USD 0.000082 |
| Espera exponencial + jitter, 4 intentos | 60% | 40.0 | 2.97 / 3.05 s | **119** | USD 0.000094 |
| Circuito + respaldo en Nova Micro | **100%** | 0.0 | 1.97 / 2.58 s | **7** | USD 0.000116 |

En el diseño con circuito hubo 11 transiciones de estado y 29 llamadas al respaldo.

**C. Canario 1.1.0 contra 1.0.0.**

| | Ejecución 1 | Ejecución 2 |
|---|---|---|
| Calidad (1.0.0 → 1.1.0) | 92% → 92% | 100% → 92% (**−8 puntos**, por encima del límite de 5) |
| Latencia p95 | 2.43 → 3.32 s (**+36%**, por encima del límite de 20%) | 3.60 → 2.99 s (−17%) |
| Costo por turno | +16% | +13% |
| Llamadas a herramientas | 12 → 19 | 13 → 16 |
| Decisión | Revertir (latencia) | Revertir (calidad) |

Lo que muestran los datos:

- **Reintentar más no es más resiliente.** Con 4 intentos y espera exponencial, la disponibilidad solo subió de 53% a 60%, y el proveedor que estaba fallando recibió 119 llamadas en lugar de 31, casi cuatro veces la carga, justo cuando menos podía con ella. Es el mecanismo de una falla en cascada (ASI08). El circuito cortó a 7 intentos y sostuvo el 100% con el respaldo.
- **Un turno fallido puede parecer rápido.** El diseño con un solo reintento tiene la p95 más baja porque falla pronto. La latencia sola no sirve: hay que leerla junto a la disponibilidad.
- **El respaldo cuesta más por turno en este diseño**, USD 0.000116 frente a 0.000082. No es porque Nova Micro sea caro: los turnos que antes fallaban sin consumir tokens ahora se completan. Además, aquí el respaldo usa el mismo proveedor; una caída real de Bedrock en la región lo afectaría también. El respaldo debería estar en otro dominio de fallo, como otra región u otro proveedor (`AzureOpenAIModel` está en `agentlab`).
- **12 sondas no bastan para decidir un canario por calidad o latencia.** Las dos ejecuciones revirtieron por razones opuestas: una por latencia, con la calidad igual; la otra por calidad, con la latencia mejor. En la ejecución 2, la propia versión 1.0.0 incumplió el SLO de calidad (83%) con las mismas sondas que en la ejecución 1 dieron 100%. La señal consistente en ambas fue el costo (+16% y +13%) y las llamadas extra a herramientas (+58% y +23%), que son el efecto directo del cambio del prompt. Con este tamaño de muestra, el canario debe decidir con las métricas que el cambio afecta de forma mecánica, y la calidad con más sondas o durante más tiempo.
- **La telemetría cumple las convenciones** en las dos ejecuciones: 0 problemas, con las 7 métricas emitidas con sus nombres y unidades.

## Servicios gestionados

| Necesidad | AWS (Parte II, lección AWS 08) | Azure (Parte II, lección Azure 08) |
|---|---|---|
| Recibir trazas OTLP | CloudWatch con Transaction Search; observabilidad de GenAI y de AgentCore | Application Insights (Azure Monitor) con trazas de Foundry |
| Consultar los SLI | CloudWatch Logs Insights y métricas a partir de spans | KQL sobre `dependencies` y `customMetrics` con los atributos `gen_ai.*` |
| Alertas por tasa de consumo | Alarmas de CloudWatch sobre métricas derivadas | Alertas de Azure Monitor sobre consultas KQL |
| Canario | Alias ponderados de Lambda, CodeDeploy, o versiones de AgentCore Runtime | Revisiones de Container Apps con división de tráfico, ranuras de Functions |

Las lecciones AWS 08 y Azure 08 de la Parte II montaron esos backends y los borraron al terminar. Este capítulo no vuelve a crearlos: la telemetría es OTLP estándar, y lo que cambia de un proveedor a otro es el exportador.

## Decisión

**Contexto.** El agente de soporte está en producción, depende de Bedrock y se actualiza con cambios de prompt, de modelo y de herramientas.

**Decisión.**

1. La telemetría sigue las OpenTelemetry GenAI Semantic Conventions v0.1.0, fijadas en el `schema_url`. Una prueba de conformidad falla si se rompe una regla de la que depende el libro.
2. El contenido de los mensajes no se registra en la telemetría (es *Opt-In*). Si hace falta para depurar, se activa por tiempo limitado y con un destino con el control de acceso de la conversación.
3. Los SLO de disponibilidad, latencia y costo se calculan desde los spans. Los de calidad y seguridad, con sondas sintéticas del conjunto del capítulo 27.
4. Las llamadas al modelo pasan por un circuito con respaldo en otro dominio de fallo. Los reintentos están acotados y llevan jitter; la sola espera exponencial no protege al proveedor.
5. Cada versión se despliega como canario y se compara con la actual por `service.version`. Un cambio que sube el costo o la latencia por encima de los límites se revierte automáticamente; la calidad se decide con suficientes sondas, no con 12.
6. Se avisa a la guardia por tasa de consumo del presupuesto de errores (≥ 14.4 en una hora), no por errores sueltos.

**Consecuencias.** Hay que mantener un modelo de respaldo probado y con prompts compatibles. Las sondas sintéticas tienen un costo continuo pequeño (unos USD 0.0017 por pasada de 12 sondas). Las convenciones están en *Development*, y cada actualización de versión se revisa con la prueba de conformidad.

**Alternativas descartadas.**

- Más reintentos: casi cuadruplicaron la carga sobre el proveedor caído y subieron la disponibilidad solo de 53% a 60%.
- Decidir el canario solo por calidad con 12 sondas: dos ejecuciones dieron señales opuestas.
- Registrar los mensajes en la telemetría por defecto: expone datos personales a quien no debe verlos.

## Control

`tests/test_ch30_agentops.py`, sin nube:

- Spans según las convenciones: nombres, tipos, `gen_ai.provider.name`, conversación, tokens, jerarquía y el identificador de traza.
- El contenido es *Opt-In*: activarlo sin permiso explícito se marca como problema.
- Una denegación de la política queda como `error.type=denied`. Un error del modelo queda en el span `chat` (`InjectedThrottling`) y en el de `invoke_agent` (`model_error`).
- Las 7 métricas existen con sus nombres; `inference_calls` cuenta las llamadas al modelo del turno.
- Los SLI salen de los spans y se separan por `service.version`.
- Evaluación de SLO (sin datos no se considera cumplido) y tasa de consumo (14.4 con 85.6% de disponibilidad frente a un objetivo de 99%).
- Máquina de estados del circuito: cerrado → abierto → semiabierto → abierto → semiabierto → cerrado.
- Con el circuito abierto, el proveedor principal recibe 2 llamadas en vez de 10 y responde el respaldo.
- Los reintentos solo son para errores transitorios, con espera acotada y jitter.
- Cada llamada al respaldo tiene su propio span.

```bash
cd book && pytest -q tests/test_ch30_agentops.py
```

## Ejercicios

1. Añade un exportador OTLP a `Telemetry` y envía las trazas del laboratorio a CloudWatch o a Application Insights. Escribe la consulta del SLI de disponibilidad. Borra los recursos al terminar.
2. Pon el respaldo en Azure OpenAI con `AzureOpenAIModel` y repite la parte B. ¿Cambian el costo y la latencia?
3. ¿Cuántas sondas hacen falta para detectar con confianza una caída de calidad de 8 puntos? Calcúlalo y ajusta el canario.
4. Escribe el procedimiento de guardia (*runbook*) para la alerta "tasa de consumo ≥ 14.4": qué panel mirar primero, cómo saber si el problema es del proveedor, del prompt o de una herramienta, y cuándo abrir el circuito a mano.
