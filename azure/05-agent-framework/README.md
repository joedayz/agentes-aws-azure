# Azure 05 - Microsoft Agent Framework

[Índice](../../INDEX.md) | [← Anterior](../04-foundry-agent-service/README.md) | [Siguiente →](../06-functions-logic-apps/README.md)

Costo estimado: menos de USD 0.02 en tokens de `gpt-5-mini`. No crea recursos en Azure. El servidor MCP de Microsoft Learn es gratuito.
Limpieza: no hay nada que destruir.

## Objetivo

Construir el agente de soporte en código con Microsoft Agent Framework, el SDK de código abierto que Microsoft presenta como sucesor de Semantic Kernel y AutoGen. Es el equivalente en Azure de Strands (lección AWS 05): el bucle del agente corre en tu proceso y tú controlas herramientas, memoria y middleware.

## Agent Framework frente a Foundry Agent Service

```mermaid
flowchart LR
    subgraph L04[Lección 04: Foundry Agent Service]
        C1[Tu código] -->|responses.create| F[Agente en Foundry<br/>guarda versiones e historial]
        F --> T1[Herramientas integradas<br/>Search, intérprete, MCP]
    end
    subgraph L05[Lección 05: Agent Framework]
        C2[Tu proceso<br/>Agent + session] -->|cada vuelta del bucle| M[gpt-5-mini<br/>vía FoundryChatClient]
        C2 --> T2[Tus herramientas @tool<br/>MCP local y remoto<br/>middleware]
    end
```

| | Foundry Agent Service (04) | Agent Framework (05) |
|---|---|---|
| Dónde corre el bucle | En Foundry | En tu proceso |
| Definición del agente | Recurso versionado en el proyecto | Objeto `Agent` en código |
| Historial | Conversación guardada en el servicio | `AgentSession` en memoria (o un almacén propio) |
| Herramientas propias | Funciones: tu código las ejecuta entre llamadas | `@tool`: el framework las ejecuta solo |
| Control fino (auditoría, filtros) | Limitado | Middleware alrededor de cada llamada |
| Despliegue | Ya está en Foundry | Lo hospedas tú (o como hosted agent en Foundry) |

## Equivalencias con AWS 05 (Strands) y Semantic Kernel

| Concepto | Strands (AWS 05) | Agent Framework | Semantic Kernel |
|----------|------------------|-----------------|-----------------|
| Agente | `Agent(model, tools)` | `Agent(client, instructions, tools)` | `ChatCompletionAgent(kernel, ...)` |
| Herramienta | `@tool` + docstring | `@tool` + `Annotated[..., Field(...)]` | `@kernel_function` en un plugin |
| Memoria de la conversación | El mismo objeto `agent` | `agent.create_session()` | `ChatHistoryAgentThread` |
| MCP | `MCPClient` | `MCPStdioTool`, `MCPStreamableHTTPTool` | Plugin MCP |
| Salida tipada | `structured_output_model=` | `options={"response_format": ...}` | `response_format` en los ajustes |
| Llamadas | Síncronas | `async` | `async` |

Si tienes código en Semantic Kernel, Microsoft publica una guía de migración a Agent Framework. Los conceptos se corresponden casi uno a uno.

## Arquitectura

```mermaid
flowchart LR
    U[Usuario] --> A[Agent<br/>support-agent]
    A <--> S[(AgentSession<br/>historial)]
    A -->|FoundryChatClient<br/>Entra ID| M[gpt-5-mini<br/>proyecto support-agents]
    A --> MW[Middleware<br/>audit + no_pii_in_tickets]
    MW --> T[get_order_status<br/>create_support_ticket<br/>lookup_policy]
    A -->|stdio| L[mcp_server.py<br/>proceso local]
    A -->|HTTPS| W[MCP Microsoft Learn]
```

## Middleware alrededor de una herramienta

```mermaid
sequenceDiagram
    participant A as Agent
    participant AU as audit
    participant G as no_pii_in_tickets
    participant T as create_support_ticket
    A->>AU: llamada (summary con email)
    AU->>G: call_next()
    alt el resumen tiene un email
        G-->>AU: context.result = error (no llama a call_next)
    else resumen limpio
        G->>T: call_next()
        T-->>G: ticket creado
        G-->>AU: resultado
    end
    AU->>AU: registra herramienta, argumentos y duración
    AU-->>A: resultado o error
```

## Prerrequisitos

- Lección 01 completada (`.azure.env`, proyecto `support-agents`, `gpt-5-mini` y el rol `Foundry User`).
- `pip install -r requirements.txt` instala `agent-framework-core` y `agent-framework-foundry`. El metapaquete `agent-framework` instala más de 30 conectores y no hace falta.

## Paso a paso

```bash
cd azure/05-agent-framework/start
source ../../../.venv/bin/activate
```

1. **Herramientas.** En `tools.py` completa el TODO: decora las tres funciones con `@tool`. La descripción de cada parámetro sale de `Annotated[str, Field(description=...)]` y la de la herramienta, del docstring.

2. **Agente y sesión.** Completa los dos TODO de `01_agent.py` y ejecútalo. Resultado esperado:

   ```
   Q: What is the status of order 1001?
      tools: ['get_order_status']
   Q: How many vacation days do I have per year?
      tools: ['lookup_policy']
   Q: Open a ticket: my invoice is wrong.
      tools: ['create_support_ticket']
   Q: And what was the first order I asked about?
      tools: []
      A: You first asked about order 1001.
   --- streaming ---
   You asked about order 1001 ...
   ```

   La cuarta pregunta se responde sin herramientas porque la sesión guarda el historial. Sin `session=session`, cada `run` empieza de cero.

   En streaming solo se imprimen las actualizaciones de tipo delta (`is_text_delta` en `config.py`). Con `agent-framework-foundry` 2.1 el stream emite además el evento de cierre `response.output_text.done`, que repite el texto completo. Sin el filtro, la respuesta aparece dos veces. `stream.get_final_response()` devuelve la respuesta completa al terminar.

3. **MCP local y remoto.** Completa el TODO de `02_mcp_tools.py`. Resultado esperado:

   ```
   Q: Who delivers order 1002 and what is its tracking URL?
      tools: ['get_carrier', 'get_tracking_url']
   Q: Which Azure CLI command creates a resource group?
      tools: ['microsoft_docs_search']
      A: Use az group create ...
   ```

   El mismo agente usa un servidor MCP que corre en un proceso hijo y otro remoto por HTTPS. A diferencia de la lección 04, aquí la llamada al servidor MCP sale de tu máquina, no de Foundry.

4. **Salida estructurada.** Completa `03_structured_output.py`. Resultado: `TicketTriage {'category': 'billing', 'priority': 'high', ...}` en `response.value`.

5. **Middleware.** Completa los dos TODO de `04_middleware.py`. Resultado esperado:

   ```
   Q: Open a ticket with this exact summary: 'refund to ana@example.com for order 1002'.
      tools: ['create_support_ticket']
      A: The system rejected the ticket: "Rejected: ticket summaries must not contain email addresses ..."
   audit log:
      {'tool': 'get_order_status', 'arguments': {'order_id': '1002'}, 'ms': 0.6}
      {'tool': 'create_support_ticket', 'arguments': {'summary': 'refund to ana@example.com ...'}, 'ms': 0.0}
   ```

   El filtro no llama a `call_next()`, así que la herramienta nunca se ejecuta y el modelo recibe el error como resultado. El registro de auditoría envuelve al filtro y por eso también registra la llamada rechazada. El orden de la lista `middleware` importa.

6. Compara con `solution/` si algo falla.

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| La respuesta en streaming sale duplicada | El evento `output_text.done` repite el texto | Imprime solo las actualizaciones delta (`is_text_delta`) |
| `RuntimeError: ... event loop` | Llamaste a `agent.run` sin `await` | Todo es `async`: usa `asyncio.run(main())` |
| El agente no recuerda nada | Faltó `session=` en `run` | Crea una sesión y pásala en cada llamada |
| `MCP ... not connected` | Usaste la herramienta MCP fuera de `async with` | Abre las herramientas MCP con `async with` |
| `ModuleNotFoundError: mcp.server.fastmcp` | `mcp` 2.x renombró `FastMCP` | `from mcp.server.mcpserver import MCPServer` |
| `PermissionDenied` del proyecto | Falta `Foundry User` o el rol aún no se aplicó | Revisa los roles de la lección 01 |
| Conflicto de dependencias de `opentelemetry` al instalar | Strands y Agent Framework fijan versiones distintas | El aviso de pip no impidió que ambos funcionaran en las pruebas. Si falla, usa un entorno virtual por proveedor |

## Ejercicios

- Añade un middleware que pida confirmación por teclado antes de `create_support_ticket`.
- Cambia `approval_mode="always_require"` en la herramienta MCP de Microsoft Learn y atiende la solicitud de aprobación.
- Guarda la sesión en un archivo y continúa la conversación en otra ejecución.
- Escribe el mismo agente con Semantic Kernel (`ChatCompletionAgent` con un plugin) y compara las líneas de código.

## Limpieza

No hay recursos que destruir. El recurso Foundry y `gpt-5-mini` se conservan para las lecciones 06 a 08.
