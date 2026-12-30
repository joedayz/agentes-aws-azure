# Capítulo 6. Patrones de arquitectura

[Libro](../../README.md) | [← Anterior](../ch05-herramientas/README.md) | [Siguiente →](../ch07-memoria/README.md)

## La pregunta del capítulo

¿Uno o varios agentes? ¿Cuánta autonomía? Los patrones no se eligen por moda. Se eligen por **dónde ponen el control**, y se miden con las mismas peticiones.

## El mapa de patrones

| Patrón | Quién decide el siguiente paso | Cuándo usarlo | Riesgo principal |
|---|---|---|---|
| Workflow / router | El código, tras una clasificación | Intenciones conocidas y caminos fijos | No cubre lo imprevisto |
| ReAct (un agente con herramientas) | El modelo, paso a paso | Pasos que dependen de los resultados | Varía entre ejecuciones; inventa datos |
| Planificación | El modelo hace un plan y luego lo ejecuta | Tareas largas con dependencias | El plan inicial es incorrecto y nadie lo revisa |
| Reflexión | Un crítico revisa y pide una revisión | Cuando un error detectable es caro | El crítico también se equivoca y empuja a cambiar lo que estaba bien |
| Supervisor | Un agente reparte entre especialistas | Dominios separables, herramientas distintas | Más llamadas, más latencia, más costo |
| Traspaso (handoff) | Cada agente pasa el control | Enrutar y que el especialista siga la conversación | Rebotes entre agentes con peticiones mixtas (lección Azure 07) |

```mermaid
flowchart LR
    D[Determinismo<br/>previsible, barato, auditable] --- R[Router] --- RA[Router con<br/>caída al agente] --- A[Agente] --- S[Supervisor] --- AU[Autonomía<br/>flexible, caro, variable]
```

La pregunta de diseño es dónde colocar cada petición en esa línea, no qué patrón es mejor.

## Laboratorio

Cinco variantes sobre las mismas 12 peticiones. Incluye las 8 del capítulo 1 y 4 nuevas: dos pedidos a la vez, política con cálculo y ticket sobre un pedido.

| Variante | Diseño |
|---|---|
| `router` | Nova Micro enumera intenciones (`prompts/route/v1.md`). Una sola intención la resuelve el código: pedido, ticket, RAG o "no lo sé". Todo lo demás va a un agente |
| `router + supervisor` | Igual, pero lo que no resuelve el código va al supervisor |
| `single` | Un agente con las 5 herramientas |
| `supervisor` | Un supervisor con dos especialistas: pedidos y políticas |
| `reflection` | Un agente; un crítico compara la respuesta con los resultados de las herramientas y pide una revisión si encuentra un problema |

```bash
cd book/part-1/ch06-patrones
python lab.py        # 2 ejecuciones; unos USD 0.03
python probe.py      # experimento dirigido: números de pedido inventados; unos USD 0.005
```

## Evidencia

De [`evidence.md`](evidence.md) (2 ejecuciones de 12 peticiones; Nova Micro para enrutar y Nova Lite para todo lo demás):

| Patrón | Aciertos | Llamadas por ejecución | Latencia media | Costo por ejecución |
|---|---|---|---|---|
| Router | 10, 10 | 22 | 1109 ms | USD 0.00080 |
| Router + supervisor | 10, 11 | 31 | 1787 ms | USD 0.00119 |
| Un agente | 11, 10 | 22 | 1229 ms | USD 0.00151 |
| Supervisor | 12, 10 | 48 | 3122 ms | USD 0.00262 |
| Reflexión | 11, 11 | 40 | 2250 ms | USD 0.00223 |

De [`evidence-probe.md`](evidence-probe.md) ("Mi pedido no ha llegado", 6 ejecuciones por patrón):

| Patrón | Respuestas con un número de pedido inventado |
|---|---|
| Router | 0 de 6 |
| Un agente | 0 de 6 (el detector marcó 1, pero era el ejemplo "e.g. 1001" al pedir el número) |
| Reflexión | 2 de 6; en una de ellas, el número apareció después de la revisión pedida por el crítico |

Qué dice la evidencia:

1. **En exactitud no hay ganador con esta muestra.** Todos los patrones quedan entre 10 y 12 de 12, y el mismo patrón varía de una ejecución a otra hasta en 2 casos. Con 24 intentos por patrón, una diferencia de uno o dos casos es ruido. Afirmar "el supervisor es mejor" con estos datos no sería defendible.
2. **El costo sí separa los patrones, y es estable.** El supervisor cuesta 3.3 veces lo que el router y tarda casi 3 veces más. Reflexión casi duplica el costo de un agente sin mejorar la exactitud.
3. **Los caminos del código no fallaron nunca.** Todos los fallos del router vinieron de las peticiones que mandó al agente. Las 8 peticiones de una sola intención acertaron en todas las ejecuciones.
4. **Los fallos que quedan son de argumentos.** En "¿cuántos días tendré si usé 25?" varios patrones respondieron 40 en lugar de 35: la herramienta calcula bien, pero el agente le pasó otros datos o leyó otro campo. Agregar agentes no lo corrige. Lo corrige una mejor salida de la herramienta (ejercicio 1 del capítulo 5).
5. **La reflexión puede empeorar una respuesta.** El crítico detectó un "problema", pidió revisar, y en la revisión el agente inventó el pedido 1001. Un crítico que es el mismo modelo no aporta un control independiente.

## Decisión

**Router híbrido con caída a un solo agente**, registrado como ADR:

| Criterio | Router + agente | Alternativa descartada |
|---|---|---|
| Exactitud | Igual que las demás, dentro del ruido | Supervisor: sin ganancia medible |
| Costo | El más bajo (USD 0.00080 por 12 peticiones) | Supervisor: 3.3 veces más |
| Latencia | La más baja (1.1 s de media) | Supervisor: 3.1 s |
| Previsibilidad | 8 de 12 peticiones por código, siempre correctas | Un agente: todas varían |
| Riesgo de inventar datos | Imposible en el camino de código | Reflexión: 2 de 6 |

Cuándo reabrir la decisión: si un dominio nuevo (facturación, RR. HH.) necesita herramientas propias, se vuelve a medir el supervisor. Sus especialistas aíslan herramientas y permisos, y eso es un argumento de seguridad, no de exactitud (Parte III).

## Control

`tests/test_ch06.py`, sin nube:

- Un pedido único se resuelve con código: una llamada al modelo (el router) y ninguna al agente.
- El router no usa un número de pedido que el usuario no escribió.
- Tickets y "otro" van por código. Peticiones mixtas, dos pedidos o una salida ilegible del router van al agente, nunca a una suposición.
- Si el crítico aprueba, se conserva la primera respuesta.

## Ejercicios

1. Sube a 5 ejecuciones y calcula si la diferencia entre el supervisor y el router sigue siendo ruido.
2. Usa como crítico un modelo distinto (Nova Pro) y repite `probe.py`.
3. Añade un patrón de planificación: el modelo escribe primero la lista de herramientas que va a llamar y el código la valida antes de ejecutarla.
