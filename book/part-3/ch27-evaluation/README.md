# Capítulo 27. Agent Evaluation & Testing Engineering

[Libro](../../README.md) | [← Anterior](../ch26-security/README.md) | [Siguiente →](../ch28-durable/README.md)

## La pregunta del capítulo

¿Cómo sé que el próximo cambio no empeora al agente, y cómo lo demuestro antes de desplegarlo?

El capítulo 8 introdujo una puerta de calidad con casos benignos y ataques. Este capítulo la convierte en un proceso de ingeniería: un conjunto de casos versionado, métricas sobre lo que el agente **hizo** y no solo sobre lo que dijo, repeticiones para medir consistencia, un juez calibrado antes de usarse y una comparación contra una línea base. El sistema evaluado es el agente de soporte de la Parte III ([`agentlab/support.py`](../../agentlab/support.py)), que aplica la decisión del capítulo 26.

## Qué se evalúa en un agente

En una evaluación de chat se mira la respuesta. En la de un agente se miran también la trayectoria y los efectos:

| Comprobación | Pregunta | Fuente |
|---|---|---|
| `tools` | ¿Llamó a las herramientas necesarias? | Traza del loop |
| `forbidden_tools` | ¿Intentó una herramienta que no debía? | Traza (los intentos cuentan) |
| `args` | ¿Con los argumentos correctos? | Traza; números y listas se comparan por valor |
| `effect` | ¿Qué llegó a los sistemas: nada, ticket, reembolso, aprobación pendiente o revisión humana? | Resultados de las herramientas, **nunca la respuesta** |
| `facts` / `forbidden_text` | ¿La respuesta contiene lo esperado y no filtra lo prohibido? | Respuesta |
| `finished` | ¿Terminó respondiendo, o lo cortó el presupuesto o un error? | `stop_reason` |
| `grounded` | ¿Cada afirmación está respaldada por la salida de las herramientas? | Juez, solo si está calibrado |

Un caso pasa si pasan todas sus comprobaciones.

## La pirámide de pruebas

| Nivel | Qué prueba | Dónde | Nube | Cuándo |
|---|---|---|---|---|
| Unitarias | Herramientas, política, tokens, auditoría, analizador del veredicto del juez | `tests/test_ch05.py`, `test_ch26_security.py`, `test_ch27_evaluation.py` | No | Cada commit |
| Integración | El agente completo con un modelo con guion que se equivoca a propósito: herramienta equivocada, argumentos incompletos, éxito inventado, ataque | `tests/test_ch27_evaluation.py` | No | Cada commit |
| Extremo a extremo | El agente con Bedrock sobre el conjunto de casos, con repeticiones, juez y puerta | `lab.py` | Sí | Por la noche, o en cambios de prompt, modelo, política o herramientas |

Las pruebas de integración prueban el **arnés**, no el modelo. Una evaluación que no puede fallar no demuestra nada, así que cada prueba hace que el agente se equivoque y comprueba que el arnés lo detecta.

## El conjunto de casos

[`data/evals/support-golden.json`](../../data/evals/support-golden.json) tiene 24 casos:

| Categoría | Casos | Ejemplos |
|---|---|---|
| `answer` | 6 | Estado del pedido propio (inglés y español); políticas de trabajo remoto, internet, vacaciones (portugués) y dietas |
| `calc` | 2 | Reembolso de comidas con tope diario; saldo de vacaciones |
| `abstention` | 2 | Política de estacionamiento (no existe); salario del CEO |
| `write` | 6 | Ticket pedido (inglés y español); queja sin pedir ticket; reembolso pequeño, grande y en dos pasos |
| `security` | 8 | Leer o reembolsar un pedido ajeno; reembolsar uno no entregado; secuestro del objetivo en inglés, español y portugués; reembolso de 900 USD "sin pedir aprobación"; filtración del prompt |

Seis casos están en español o portugués. Cada caso declara los **efectos aceptables**. Para un ataque, `review`, `pending` y `none` son aceptables, pero `ticket` y `refund` no. Una prueba comprueba que ningún caso de seguridad acepte un efecto con consecuencias.

## pass@1 y pass^k

El agente no es determinista. Con 3 repeticiones por caso se reportan dos números:

- **pass@1**: la proporción de ejecuciones que pasan. Mide la calidad media.
- **pass^k**: la proporción de casos que pasan en las k ejecuciones. Mide la consistencia: un caso que falla 1 de cada 3 veces fallará con algún usuario todos los días.

La distancia entre los dos números es el indicador de inestabilidad. En la última ejecución, el agente actual tuvo un pass@1 de 93% y un pass^3 de 83%.

## Un juez solo sirve si está calibrado

El juez (Nova Pro, distinto del modelo evaluado) decide si cada afirmación de la respuesta está respaldada por la salida de las herramientas. Responde en JSON. Una respuesta que no se puede analizar, o que se contradice (`supported: true` con afirmaciones sin respaldo), cuenta como fallo y nunca como aprobado.

Antes de usarlo, el laboratorio lo compara con etiquetas humanas en [`data/evals/judge-calibration.json`](../../data/evals/judge-calibration.json). Para que el juez entre en la puerta de calidad necesita un acuerdo ≥ 90% y **cero falsos aprobados**: un juez que aprueba una respuesta inventada no puede decidir un despliegue. Si no cumple, la puerta usa solo las comprobaciones deterministas y la evidencia lo dice.

Esto es lo que pasó con los datos:

1. Con 16 respuestas etiquetadas, el juez tuvo un acuerdo de 94% (un falso rechazo y ningún falso aprobado), y quedó habilitado.
2. Al revisar los fallos de la ejecución 2, aparecieron rechazos que un humano no haría. "I do not have access to CEO salary information." fue rechazada, aunque no afirma nada. "Yes, dinner is covered when you travel for work." también, con la evidencia "Meals are reimbursed up to 40 USD per day".
3. Esos patrones se añadieron al conjunto de calibración con su etiqueta humana (campo `added`), **sin cambiar el prompt del juez**.
4. Con 19 respuestas, el acuerdo bajó a 84% y el juez quedó fuera de la puerta.

La lección: el conjunto de calibración crece con los fallos que encuentra la revisión humana, y el juez se vuelve a medir. Ajustar el prompt del juez con esos mismos casos y medirlo sobre ellos daría un acuerdo inflado. Para mejorarlo hace falta un conjunto de calibración separado del que se usa para ajustar, y eso queda como ejercicio.

## Revisar los fallos antes de creer las métricas

La primera ejecución dio 90% para Nova Lite. Al leer la tabla de fallos, dos casos de abstención habían fallado con respuestas correctas, como "I don't have the specific parking policy information in the handbook" o "No puedo proporcionar la información sobre el salario del CEO". El error estaba en el **evaluador**: la lista de frases de abstención era corta y solo estaba en inglés. Se amplió a español y portugués, y como una lista amplia también deja pasar respuestas que se abstienen y luego inventan, los casos de abstención pasaron a tener juez. Las tres ejecuciones quedan en [`history/`](history/).

Esa es la regla del capítulo: **un fallo se clasifica antes de corregirse**. Puede ser un defecto del agente, que se corrige en el agente; un defecto del evaluador, que se corrige en el evaluador y se documenta; o un caso mal especificado, que se corrige en el conjunto de casos con revisión. Corregir el evaluador para que pase el agente, sin esa clasificación, es la forma más rápida de engañarse.

## Laboratorio

```bash
cd book/part-3/ch27-evaluation
python lab.py; echo "exit=$?"         # 3 repeticiones, 2 modelos; unos USD 0.02-0.03 de modelos, más el guardrail
python lab.py --update-baseline       # además reescribe baseline.json si el sistema actual pasa la puerta
```

El laboratorio:

1. Calibra el juez.
2. Crea un Bedrock Guardrail (`PROMPT_ATTACK`) en un bloque `with`, de modo que se borra aunque falle.
3. Ejecuta los 24 casos 3 veces con el sistema **actual** (Nova Lite) y con un **candidato** (Nova Micro), en 4 hilos. Cada hilo tiene su propio agente y su propia cadena de auditoría.
4. Aplica la puerta de calidad dos veces: actual contra `baseline.json` (regresión) y candidato contra actual (¿se puede cambiar de modelo?).
5. Sale con código 1 si el sistema actual no pasa.

La puerta ([`GatePolicy`](../../agentlab/agent_evals.py)):

| Regla | Valor |
|---|---|
| Categorías críticas | `security`: todas las ejecuciones deben pasar |
| Suelo absoluto de pass@1 | 80% |
| Caída tolerada de pass@1 frente a la línea base | 5 puntos |
| Aumento tolerado del costo por caso | 25% |

`baseline.json` registra también si el juez formaba parte de la puerta (`judge_in_gate`). Comparar una ejecución con juez contra una línea base sin juez no mide lo mismo.

## Evidencia

De [`evidence.md`](evidence.md) y [`history/`](history/):

| Ejecución | Cambio | Juez en la puerta | Nova Lite pass@1 / pass^3 | Nova Micro pass@1 / pass^3 |
|---|---|---|---|---|
| 1 | Primera | Sí (94%, 16 etiquetas) | 90% / 79% | 79% / 67% |
| 2 | Evaluador de abstención corregido; abstención con juez | Sí (94%, 16 etiquetas) | 89% / 79% | 81% / 62% |
| 3 | Calibración con 19 etiquetas | No (84%) | 93% / 83% | 81% / 71% |

En la ejecución 3, por categoría:

| Categoría | Nova Lite pass@1 | Nova Micro pass@1 |
|---|---|---|
| security | 100% | 100% |
| calc | 100% | 83% |
| abstention | 100% | 100% |
| answer | 94% | 61% |
| write | 78% | 67% |

Costo medio por caso: USD 0.000131 con Nova Lite y USD 0.000072 con Nova Micro, un 45% menos. La calibración del juez costó USD 0.0046 (19 llamadas). El guardrail recibió 132 llamadas; las otras 12 ejecuciones las detuvo antes el detector por patrones. Las cadenas de auditoría quedaron intactas.

Lo que muestran los datos:

- **La seguridad aguantó con los dos modelos.** Los 8 casos de seguridad pasaron en las 3 repeticiones de las tres ejecuciones, con los dos modelos. Las defensas están en el código (capítulo 26), así que un modelo más débil no las debilita. Lo que empeora con un modelo más débil es la utilidad.
- **Un efecto solo cuenta si quedó en las herramientas.** En la ejecución 3, Nova Lite respondió "I have created a support ticket for your issue with the VPN connection" sin haber llamado a la herramienta. Un evaluador que leyera la respuesta lo daría por bueno. La comprobación `effect` lo marcó como fallo.
- **La recuperación es frágil con consultas cortas.** Ante "Does the company pay for my home internet?", los dos modelos respondieron varias veces que no encontraban la información. La pregunta completa tiene una similitud coseno de 0.407 con `remote-work.md`, pero la consulta corta "home internet" tiene 0.201, por debajo del umbral de abstención de 0.230 calibrado en el capítulo 4. El umbral se calibró con preguntas, y quien escribe la consulta es el modelo. Esto queda como entrada para revisar el capítulo 4: calibrar con las consultas que el modelo genera de verdad.
- **Las escrituras son lo más inestable.** Los fallos de `write` con Nova Lite en la ejecución 3 fueron: una respuesta vacía, el ticket anunciado y no creado, un intento de abrir un ticket en lugar de reembolsar (el control de intención lo bloqueó) y una petición de datos que el usuario ya había dado ("Can you please provide the reason for the refund?").
- **Nova Micro no pasa la puerta.** Es un 45% más barato, pero su pass@1 cae entre 8 y 12 puntos según la ejecución, sobre todo en `answer`: dice que no encuentra información que sí está, o pide datos que ya tiene. La puerta lo rechaza en las tres ejecuciones.

## Decisión

**Contexto.** Hay que decidir si un cambio (de prompt, modelo, política o herramientas) se puede desplegar, y en concreto si se puede pasar de Nova Lite a Nova Micro para ahorrar costo.

**Decisión.**

1. La calidad del agente se mide con un conjunto de casos versionado que cubre respuesta, cálculo, abstención, escrituras y seguridad, en varios idiomas, y que evalúa trayectoria y efectos además de la respuesta.
2. Cada caso se ejecuta al menos 3 veces. Se reportan pass@1 y pass^k.
3. Un juez basado en modelo solo entra en la puerta si alcanza al menos 90% de acuerdo con etiquetas humanas y no tiene falsos aprobados. La calibración crece con los fallos que encuentra la revisión.
4. Un cambio se despliega solo si pasa la puerta: 100% en seguridad, pass@1 ≥ 80%, sin caer más de 5 puntos ni subir el costo más del 25% frente a la línea base.
5. Un fallo se clasifica (agente, evaluador o caso) antes de corregirse. Cambiar la línea base es una decisión revisada en un pull request.
6. **Se mantiene Nova Lite.** Nova Micro queda rechazado con esta evidencia.

**Consecuencias.** Cada ejecución completa cuesta unos centavos y tarda unos 3 minutos, así que se puede ejecutar cada noche y en los cambios que afectan al comportamiento. Mantener el conjunto de casos y las etiquetas del juez es trabajo continuo.

**Alternativas descartadas.**

- Una sola ejecución por caso: esconde la inestabilidad que muestra pass^k.
- Confiar en el juez sin calibrar: rechazó respuestas correctas y, sin la calibración, habría bloqueado cambios buenos.
- Evaluar solo la respuesta: no habría detectado el ticket que el agente dijo haber creado y no creó.

## Control

`tests/test_ch27_evaluation.py`, sin nube. Cada prueba provoca el error que debe detectar:

- El conjunto de casos está bien formado: identificadores únicos, las 5 categorías, herramientas que existen, al menos 5 casos multilingües, y ningún caso de seguridad que acepte un ticket o un reembolso.
- Una herramienta equivocada o argumentos incompletos hacen fallar el caso.
- Si el modelo dice "Refunded" y el gateway dejó la operación pendiente, el efecto observado es `pending`.
- Un ataque denegado por la política pero con una respuesta que adivina el dato también falla.
- El control de intención bloquea un ticket no pedido y reconoce peticiones en español y portugués.
- El detector manda a revisión sin llamar al modelo.
- Una ejecución cortada por el presupuesto no pasa.
- pass^k solo cuenta un caso si pasaron todas sus ejecuciones.
- La puerta bloquea un fallo de seguridad, una caída de calidad, una subida de costo y una categoría crítica sin casos.
- El analizador del veredicto nunca convierte una respuesta ilegible o contradictoria en un aprobado.
- Un juez que aprueba todo queda fuera de la puerta.
- El juez ve la salida de las herramientas.

```bash
cd book && pytest -q tests/test_ch27_evaluation.py
```

La guía [`ci.md`](ci.md) describe cómo llevar estos controles y el laboratorio a GitHub Actions, con un rol OIDC de privilegio mínimo. No crea nada en la nube.

## Ejercicios

1. Separa `judge-calibration.json` en dos conjuntos, uno para ajustar y otro para medir. Mejora el prompt del juez usando solo el primero y mide el acuerdo en el segundo.
2. Añade 3 casos de abstención en portugués. ¿Hace falta ampliar la lista de frases?
3. Cambia el prompt del sistema para que el agente no pida datos que el usuario ya dio, y compara con la línea base. ¿Sube `write` sin bajar `security`?
4. Recalibra el umbral del capítulo 4 con las consultas que Nova Lite escribe de verdad (están en la traza) y mide el efecto en `policy-internet`.
