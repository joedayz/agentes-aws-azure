# Azure 07 - Multi-agente con Agent Framework

[Índice](../../INDEX.md) | [← Anterior](../06-functions-logic-apps/README.md) | [Siguiente →](../08-observabilidad-evals-iac/README.md)

Costo estimado: menos de USD 0.05 en tokens de `gpt-5-mini`. Cada patrón hace varias llamadas al modelo, una por agente y paso. No crea recursos en Azure.
Limpieza: no hay nada que destruir.

## Objetivo

Coordinar varios agentes especializados con los cuatro patrones de `agent-framework-orchestrations` y saber cuándo usar cada uno. Es el equivalente de la lección AWS 07 (Strands): mismos datos y mismos especialistas, para comparar.

## Los cuatro patrones

```mermaid
flowchart TB
    subgraph P1[1. Agente como herramienta]
        S[Supervisor] -->|as_tool| a1[order_agent]
        S -->|as_tool| a2[billing_agent]
        S -->|as_tool| a3[policy_agent]
    end
    subgraph P2[2. Secuencial]
        t[triage] --> r[responder] --> v[reviewer]
    end
    subgraph P3[3. Concurrente]
        q((pregunta)) --> c1[order_agent]
        q --> c2[billing_agent]
        q --> c3[policy_agent]
        c1 --> ag[agregador]
        c2 --> ag
        c3 --> ag
    end
    subgraph P4[4. Traspaso]
        f[front_desk] --> h1[order_agent]
        f --> h2[billing_agent]
        f --> h3[policy_agent]
        h1 <--> h2
        h2 <--> h3
        h1 <--> h3
    end
```

| Patrón | Quién decide el siguiente paso | En Strands (AWS 07) | Úsalo cuando |
|--------|--------------------------------|---------------------|--------------|
| Agente como herramienta | El supervisor | `@tool` que llama al especialista | Una pregunta con varias partes y una respuesta combinada |
| Secuencial | El código: orden fijo | Grafo con aristas fijas | Un proceso conocido: clasificar, responder, revisar |
| Concurrente | Nadie: todos responden a la vez | Grafo con ramas en paralelo | Varias opiniones independientes, menor latencia total |
| Traspaso | Cada agente, pasando el control | Swarm | Enrutar al experto adecuado y que este siga la conversación con el usuario |

## Patrón 1: supervisor

```mermaid
sequenceDiagram
    participant U as Usuario
    participant S as Supervisor
    participant O as shipping_specialist
    participant B as billing_specialist
    participant P as policy_specialist
    U->>S: ¿Dónde está el 1002, me cobraron bien y cuántos días remotos tengo?
    S->>O: task: estado del pedido 1002
    O-->>S: processing, 5 días
    S->>B: task: facturación del pedido 1002
    B-->>S: cobrado dos veces, reembolso pendiente
    S->>P: task: días de trabajo remoto
    P-->>S: hasta 3 por semana
    S-->>U: respuesta combinada
```

`agent.as_tool()` convierte un agente en una herramienta con un parámetro `task`. Cada especialista corre con su propio historial y no ve la conversación del supervisor.

## Patrón 3: concurrente con agregador

```mermaid
sequenceDiagram
    participant W as Workflow
    participant O as order_agent
    participant B as billing_agent
    participant P as policy_agent
    participant A as merge()
    par en paralelo
        W->>O: pregunta
        W->>B: pregunta
        W->>P: pregunta
    end
    O-->>A: processing, 5 días
    B-->>A: cobrado dos veces
    P-->>A: NOT MY AREA
    A->>A: descarta NOT MY AREA y resume
    A-->>W: respuesta final
```

## Prerrequisitos

- Lección 05 completada (Agent Framework) y lección 01 (`gpt-5-mini`).
- `agent-framework-orchestrations` (se instala con Agent Framework):

  ```bash
  pip install agent-framework-orchestrations
  ```

## Paso a paso

```bash
cd azure/07-multi-agente/start
source ../../../.venv/bin/activate
```

1. **Especialistas.** Lee `specialists.py`: tres agentes con datos locales. Cada uno responde solo su parte y devuelve `NOT MY AREA` si la pregunta no le corresponde. Ya está escrito.

2. **Supervisor.** Completa el TODO de `01_agent_as_tool.py` con `as_tool(name=..., description=...)`. Resultado esperado:

   ```
   Q: Where is order 1002?
      specialists called: ['shipping_specialist']
   Q: Where is order 1002, was I charged correctly, and how many remote days do I get per week?
      specialists called: ['shipping_specialist', 'billing_specialist', 'policy_specialist']
   ```

3. **Secuencial.** Completa el TODO de `02_sequential.py`. Resultado esperado:

   ```
   [triage] Billing — My order #1002 was charged twice; what happened?
   [responder] ... The order (1002) was charged twice and a refund is pending ...
   [reviewer] (final) Thanks — I looked up your invoice: order 1002 was charged twice ...
   ```

   Por defecto el workflow solo devuelve la salida del último agente. Con `intermediate_output_from="all_other"` devuelve también los pasos anteriores, pero entonces hay que indicar `output_from=[reviewer]` o la salida final queda vacía.

4. **Concurrente.** Completa los dos TODO de `03_concurrent.py`. Resultado esperado:

   ```
   specialist answers:
      order_agent    Shipping: processing — expected to arrive in 5 days.
      billing_agent  Order 1002: charged twice; refund pending.
      policy_agent   NOT MY AREA
   final (13.6s): Shipping: processing — expected to arrive in 5 days. Order 1002: charged twice; refund pending.
   ```

   Todos los especialistas reciben la pregunta completa, también los que no tienen nada que aportar. Antes de añadir la regla `NOT MY AREA`, el especialista de políticas contestaba con consejos genéricos y en una de las ejecuciones el resumen final terminó pidiendo datos al usuario en lugar de dar la respuesta.

5. **Traspaso.** Completa el TODO de `04_handoff.py`. Resultado esperado:

   ```
   Q: I was charged twice for order 1002, can you check the invoice?
      handoff  front_desk -> billing_agent
      answer   ... charged twice — a refund is pending.
      waiting for the user: True
   Q: How many vacation days do I get per year?
      handoff  front_desk -> policy_agent
      answer   Company policy: You get 30 paid vacation days per year ...
   ```

   Requisitos del patrón: todos los participantes necesitan `require_per_service_call_history_persistence=True`, y cada agente que deba pasar el control necesita un `add_handoff`. Sin autonomía, el workflow se detiene tras cada respuesta y espera el siguiente mensaje del usuario (`waiting for the user: True`). Los workflows guardan estado: crea uno por conversación (`build_workflow()`).

6. Compara con `solution/` si algo falla.

## Lo que mostró el traspaso con una pregunta mixta

Con "¿Dónde está el pedido 1001 y cuántos días remotos tengo?" los especialistas se pasaron el control de ida y vuelta (`order_agent -> policy_agent -> order_agent`) y la parte de políticas quedó sin responder. El traspaso deja hablar a un solo agente a la vez: sirve para enrutar, no para combinar. Para preguntas con varias partes usa el supervisor o el concurrente.

## Buenas prácticas

- Más agentes significan más llamadas al modelo. El concurrente tardó unos 14 segundos con cuatro llamadas en total (tres especialistas y el resumen).
- Da a cada especialista un alcance explícito y una salida para "no es lo mío". Sin eso, los modelos responden igual con algo genérico.
- Los especialistas no comparten memoria. Pasa los datos que necesitan, como el número de pedido, en cada tarea.
- Limita rondas y traspasos (`with_termination_condition`, `turn_limits` en `with_autonomous_mode`) para evitar bucles y costos.

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| `Handoff workflows require ... require_per_service_call_history_persistence=True` | Falta la opción en algún agente | Pásala al crear cada participante |
| `No handoff configuration found for agent ...` | El agente no puede pasar el control a nadie | Añade `add_handoff` para ese agente |
| `'AgentResponse' object is not iterable` | La salida es un `AgentResponse`, no una lista de mensajes | Usa `.text` y `.messages` |
| `IndexError` en `get_outputs()` | Pediste intermedios sin indicar `output_from` | Añade `output_from=[último agente]` |
| `received a fresh message while ... request_info event(s) are still pending` | Reutilizaste el workflow de otra conversación | Crea un workflow nuevo por conversación |
| El resumen concurrente pide datos al usuario | Un especialista respondió fuera de su área | Regla `NOT MY AREA` y filtro en el agregador |

## Ejercicios

- Activa `with_autonomous_mode()` en el traspaso y mira si los especialistas resuelven la pregunta mixta.
- Prueba `GroupChatBuilder` con un orquestador que elige quién habla en cada ronda.
- Prueba `MagenticBuilder`, que planifica la tarea y asigna pasos a cada agente.
- Mide con `time.perf_counter()` el patrón secuencial frente al concurrente con la misma pregunta.

## Limpieza

No hay recursos que destruir.
