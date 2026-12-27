# AWS 05 - Strands Agents SDK

[Índice](../../INDEX.md) | [← Anterior](../04-agente-converse-lambda-kb/README.md) | [Siguiente →](../06-agentcore-runtime/README.md)

Costo estimado: menos de USD 0.01. No crea recursos nuevos en AWS.
Limpieza: no hay nada que destruir aquí. **Esta lección reutiliza la Lambda de la 04 y la Knowledge Base de la 03.** Se conservan hasta terminar la lección 06.

## Objetivo

Reescribir el agente de la lección 04 con Strands Agents, el SDK de código abierto de AWS. Después agregar herramientas desde un servidor MCP y pedir una respuesta con estructura.

## Qué reemplaza Strands

```mermaid
flowchart LR
    subgraph L04[Lección 04: a mano]
        a1[Definir toolSpec JSON] --> a2[Bucle converse] --> a3[Despachar toolUse] --> a4[Armar toolResult] --> a5[Guardar messages]
    end
    subgraph L05[Lección 05: Strands]
        b1["@tool + docstring"] --> b2["Agent(model, tools)"] --> b3["agent(pregunta)"]
    end
    L04 -->|"mismo comportamiento"| L05
```

| | Lección 04 | Lección 05 |
|---|-----------|-----------|
| Schema de herramientas | JSON escrito a mano | Se genera del docstring y de los type hints |
| Bucle del agente | `ask()` con `max_steps` | Lo ejecuta `Agent` |
| Memoria de conversación | Lista `messages` propia | `agent.messages` |
| Métricas y tokens | No | `result.metrics` |
| Líneas del agente | 83 en `agent.py` | 35 en `01_agent.py` y 53 en `tools.py` (incluye 3 herramientas) |

## Arquitectura

```mermaid
flowchart LR
    U[Usuario] --> A[Strands Agent]
    A --> M[BedrockModel<br/>Nova Lite]
    A -->|@tool| L[Lambda<br/>lección 04]
    A -->|@tool| KB[Knowledge Base<br/>lección 03]
    A -->|MCPClient stdio| S[mcp_server.py<br/>get_carrier, get_tracking_url]
```

## Flujo con MCP

```mermaid
sequenceDiagram
    participant C as Tu script
    participant A as Strands Agent
    participant S as MCP server (proceso hijo)
    participant M as Nova Lite
    C->>S: MCPClient inicia el proceso por stdio
    C->>S: list_tools
    S-->>C: get_carrier, get_tracking_url
    C->>A: Agent(tools=herramientas MCP)
    A->>M: pregunta + schemas
    M-->>A: toolUse(get_carrier, 1002)
    A->>S: call_tool
    S-->>A: AirParcel
    A->>M: toolResult
    M-->>A: respuesta final
```

MCP (Model Context Protocol) separa las herramientas del agente. El mismo servidor puede usarlo Strands, un IDE o AgentCore Gateway.

## Prerrequisitos

- Lecciones 03 y 04 con sus recursos activos.
- Python 3.12 y estos paquetes (ya están en `requirements.txt`):

  ```bash
  pip install -r requirements.txt
  ```

  Instala `strands-agents` y `mcp` 2.x.

## Paso a paso

```bash
cd aws/05-strands-agents-sdk/start
source ../../../.venv/bin/activate
```

1. **Herramientas.** En `tools.py` completa el TODO: decora las tres funciones con `@tool`. Strands toma el nombre, el docstring y los type hints para generar el schema. Si falta el docstring de `Args`, el modelo no sabe qué enviar en cada parámetro.

2. **Agente.** En `01_agent.py` completa el TODO: crea `Agent` con `BedrockModel`, las tres herramientas y el prompt. Ejecuta `python 01_agent.py`. Resultado esperado:

   ```
   Q: What is the status of order 1001?
      tools so far: ['get_order_status']
   ...
   Q: And what was the first order I asked about...
   A: ... 1001 ... shipped ...
   tokens: {'inputTokens': ..., 'outputTokens': ..., 'totalTokens': ...}
   ```

   El mismo objeto `agent` conserva la conversación, por eso la cuarta pregunta se resuelve.

3. **MCP.** Mira `mcp_server.py`: es un servidor con dos herramientas. En `02_mcp_tools.py` completa el TODO con `MCPClient(lambda: stdio_client(StdioServerParameters(...)))`. Ejecuta `python 02_mcp_tools.py`. El agente debe responder que `AirParcel` entrega el pedido 1002 y dar la URL de seguimiento.

4. **Salida estructurada.** En `03_structured_output.py` completa el TODO con `structured_output_model=TicketTriage`. Resultado esperado:

   ```
   TicketTriage {'category': 'billing', 'priority': 'high', 'summary': '...'}
   ```

   Es la forma de conectar un agente con código que espera datos tipados.

5. Compara con `solution/` si algo falla.

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| `ModuleNotFoundError: mcp.server.fastmcp` | `mcp` 2.x renombró `FastMCP` a `MCPServer` | Usa `from mcp.server.mcpserver import MCPServer` |
| `pip` falla compilando con Rust en Mac Intel | Falta wheel precompilado y `cargo` es antiguo | `rustup update stable` y repite `pip install` |
| `MCPClientInitializationError` | El servidor MCP falló al arrancar | Ejecuta `python mcp_server.py` solo y lee el error |
| `No Knowledge Base found` | La lección 03 fue limpiada | Repite la 03 o define `KB_ID` |
| Respuesta con `<thinking>` | Nova Lite devuelve su razonamiento | Quita el bloque al mostrarlo, como en `02_mcp_tools.py` |

## Ejercicios

- Agrega una herramienta `get_time` con `@tool` y pregunta la hora.
- Cambia `MODEL_ID` a `us.anthropic.claude-haiku-4-5-20251001-v1:0` y compara los tokens de `result.metrics`.
- Agrega una herramienta al servidor MCP y úsala sin cambiar el agente.

## Limpieza

No hay recursos nuevos. Los de las lecciones 03 y 04 se destruyen al terminar la 06.
