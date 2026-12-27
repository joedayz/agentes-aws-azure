# AWS 07 - Multi-agente

[Índice](../../INDEX.md) | [← Anterior](../06-agentcore-runtime/README.md) | [Siguiente →](../08-observabilidad-evals-iac/README.md)

Costo estimado: menos de USD 0.01. No crea recursos en AWS, solo llama a Nova Lite. Los datos son locales.
Limpieza: no hay nada que destruir.

## Objetivo

Dividir un agente grande en varios agentes pequeños y coordinarlos con tres patrones de Strands. Tras el retiro de Bedrock Agents Classic, estos patrones reemplazan a su "multi-agent collaboration". Los agentes resultantes se pueden desplegar en AgentCore Runtime como en la lección 06.

## Los tres patrones

```mermaid
flowchart TB
    subgraph P1[1. Agente como herramienta]
        S[Supervisor] -->|tool| a1[Envíos]
        S -->|tool| a2[Facturación]
        S -->|tool| a3[Políticas]
    end
    subgraph P2[2. Grafo: flujo fijo]
        t[triage] --> r[responder] --> v[reviewer]
    end
    subgraph P3[3. Swarm: traspasos]
        f[front_desk] <--> o[order_agent]
        f <--> b[billing_agent]
        o <--> b
    end
```

| Patrón | Quién decide el siguiente paso | Úsalo cuando |
|--------|--------------------------------|--------------|
| Agente como herramienta | El supervisor, con el modelo | Hay un punto de entrada y especialistas independientes. Es el patrón que AWS recomienda para AgentCore |
| Grafo | El código, con aristas fijas | El proceso es conocido y debe ser predecible y auditable |
| Swarm | Cada agente, mediante traspasos | El camino no se conoce de antemano y los agentes colaboran |

## Patrón 1: supervisor con especialistas

```mermaid
sequenceDiagram
    participant U as Usuario
    participant S as Supervisor
    participant E as shipping_specialist
    participant B as billing_specialist
    participant P as policy_specialist
    U->>S: ¿Dónde está el pedido 1002, me cobraron bien y cuántos días remotos tengo?
    S->>E: ¿Cuál es el estado del pedido 1002?
    E-->>S: En proceso, llega en 5 días
    S->>B: ¿Se cobró correctamente el pedido 1002?
    B-->>S: Cobrado dos veces, reembolso pendiente
    S->>P: ¿Cuántos días de trabajo remoto por semana?
    P-->>S: Hasta 3 días
    S-->>U: Respuesta combinada
```

Cada especialista es un `Agent` con su propio prompt y sus propias herramientas. Se envuelve en una función `@tool` y el supervisor la ve como cualquier otra herramienta. El especialista no ve la conversación, por eso el supervisor debe incluir el número de pedido en cada pregunta.

## Patrón 2: grafo

```mermaid
flowchart LR
    I([Entrada]) --> T[triage<br/>clasifica y reformula]
    T --> R[responder<br/>consulta herramientas]
    R --> V[reviewer<br/>tono amable, mismos datos]
    V --> O([Respuesta])
```

## Patrón 3: swarm

```mermaid
sequenceDiagram
    participant U as Usuario
    participant F as front_desk
    participant B as billing_agent
    U->>F: Me cobraron dos veces el pedido 1002
    Note over F: decide traspasar
    F->>B: handoff con el contexto
    B->>B: lookup_invoice(1002)
    B-->>U: Cobro duplicado, reembolso pendiente
```

## Prerrequisitos

- Lección 05 completada (Strands instalado). No necesita recursos de las lecciones anteriores.

## Paso a paso

```bash
cd aws/07-multi-agente/start
source ../../../.venv/bin/activate
```

1. **Especialistas.** Lee `specialists.py`: tres agentes (`order_agent`, `billing_agent`, `policy_agent`) con datos locales. Ya está escrito.

2. **Supervisor.** Completa el TODO de `01_agent_as_tool.py`: tres funciones `@tool`, una por especialista. Ejecuta `python 01_agent_as_tool.py`. Resultado esperado:

   ```
   Q: Where is order 1002?
      specialists called: ['shipping_specialist']
   Q: Where is order 1002, was I charged correctly, and how many remote days do I get per week?
      specialists called: ['shipping_specialist', 'billing_specialist', 'policy_specialist']
   ```

   La primera pregunta usa un solo especialista y la segunda usa los tres.

3. **Grafo.** Completa `02_graph.py` con `GraphBuilder`: nodos, aristas y punto de entrada. Resultado esperado:

   ```
   status: Status.COMPLETED
   execution order: ['triage', 'responder', 'reviewer']
   ```

   El orden siempre es el mismo.

4. **Swarm.** Completa `03_swarm.py` con `Swarm([...], entry_point=front_desk, max_handoffs=6)`. Resultado esperado: `agents involved: ['front_desk', 'billing_agent']`. En otras ejecuciones el recorrido puede variar.

5. Compara con `solution/` si algo falla.

## Buenas prácticas

- Límites siempre: `max_handoffs` en el swarm, `set_max_node_executions` y `set_execution_timeout` en el grafo. Sin ellos un bucle de agentes puede gastar tokens sin control.
- Cada especialista debe tener pocas herramientas y un prompt corto. Un agente con tres herramientas decide mejor que uno con treinta.
- Los especialistas no comparten memoria con el supervisor. Pasa todo lo necesario en la pregunta.
- Más agentes significan más llamadas al modelo y más tokens, porque cada especialista es una conversación aparte. Mídelo con el último ejercicio y usa varios agentes solo cuando la separación aporta.

## Errores frecuentes

| Problema | Causa | Solución |
|----------|-------|----------|
| El especialista pide el número de pedido | El supervisor no lo incluyó en la pregunta | Indícalo en el prompt del supervisor |
| `UserWarning: graph has no max_node_executions` | Grafo sin límites | `set_max_node_executions` y `set_execution_timeout` |
| El swarm no termina | Traspasos en círculo | Reduce `max_handoffs` y mejora las descripciones de cada agente |
| Respuesta con `<thinking>` | Nova Lite devuelve su razonamiento | Usa `clean()` de `specialists.py` |

## Ejercicios

- Agrega un cuarto especialista `shipping_returns` y observa si el supervisor lo usa bien.
- En el grafo, añade una arista condicional para saltar al revisor cuando la clasificación sea `policy`.
- Despliega el supervisor en AgentCore Runtime siguiendo la lección 06.
- Mide los tokens de `result.metrics.accumulated_usage` en los tres patrones con la misma pregunta.

## Limpieza

No hay recursos que destruir.
