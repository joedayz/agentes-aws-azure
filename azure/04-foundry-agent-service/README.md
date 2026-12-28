# Azure 04 - Foundry Agent Service

[Índice](../../INDEX.md) | [← Anterior](../03-ai-search-rag/README.md) | [Siguiente →](../05-semantic-kernel-agent-framework/README.md)

Costo estimado: menos de USD 0.10. Los agentes y las conversaciones no cobran en reposo. Se pagan tokens del modelo, el intérprete de código por sesión y las consultas a AI Search (nivel Free). El servidor MCP de Microsoft Learn es gratuito.
Limpieza: cada script borra su agente, sus conversaciones y sus archivos. `./cleanup.sh` quita la conexión y los roles. Después ejecuta el `cleanup.sh` de la lección 03, que borra el servicio de búsqueda.

## Objetivo

Crear agentes administrados por Foundry: el servicio guarda las instrucciones, las versiones y el historial de cada conversación. Tu código solo envía mensajes. Se cubren cuatro tipos de herramientas:

| Herramienta | Quién la ejecuta | Para qué |
|-------------|------------------|----------|
| Funciones | Tu código | Sistemas propios (pedidos, tickets) |
| Azure AI Search | Foundry, con la identidad del proyecto | Buscar en el índice de la lección 03 y citar fuentes |
| Intérprete de código | Foundry, en un sandbox | Cálculos exactos con Python sobre archivos |
| MCP remoto | Foundry | Servidores MCP externos, como la documentación de Microsoft Learn |

## API nueva y API clásica

Los agentes "classic" (threads, runs y `azure-ai-agents`) se retiran el 31 de marzo de 2027. Esta lección usa la API nueva de `azure-ai-projects` 2.x: el agente se define con `create_version` y se conversa con la API de Responses (`conversations` y `responses.create`). Referencia: [quickstart de Foundry](https://learn.microsoft.com/azure/foundry/quickstarts/get-started-code).

| Concepto | API clásica | API nueva |
|----------|-------------|-----------|
| Agente | `create_agent` | `create_version` con versiones inmutables |
| Historial | Thread | Conversation |
| Ejecución | Run y sondeo de estado | `responses.create` |
| Resultado de función | `submit_tool_outputs` | Item `function_call_output` |

## Arquitectura

```mermaid
flowchart LR
    C[Tu código<br/>azure-ai-projects] -->|create_version| AG[Agente versionado<br/>Foundry Agent Service]
    C -->|conversations + responses| AG
    AG --> M[gpt-5-mini]
    AG -->|function_call| C
    AG -->|identidad del proyecto| S[(AI Search<br/>índice handbook)]
    S -->|vectorizador<br/>identidad del Search| E[text-embedding-3-small]
    AG --> CI[Sandbox<br/>intérprete de código]
    AG --> MCP[MCP remoto<br/>Microsoft Learn]
    subgraph P[Proyecto support-agents]
        AG
        CONN[Conexión course-search<br/>Entra ID]
    end
    CONN -.-> S
```

## Ciclo de una función

```mermaid
sequenceDiagram
    participant C as Tu código
    participant F as Foundry Agent Service
    participant M as gpt-5-mini
    C->>F: responses.create(conversation, "¿Dónde está el pedido 1002?")
    F->>M: historial + definición del agente
    M-->>F: function_call get_order_status(1002)
    F-->>C: output con function_call y call_id
    Note over C: ejecuta get_order_status
    C->>F: responses.create(conversation, function_call_output con el mismo call_id)
    F->>M: resultado
    M-->>F: respuesta final
    F-->>C: output_text
```

Las herramientas integradas (Search, intérprete y MCP) no pasan por tu código: Foundry las ejecuta y devuelve la respuesta final.

## Identidades y permisos

```mermaid
flowchart LR
    U[Tu usuario<br/>Foundry User] -->|crea agentes y conversa| P[Proyecto]
    P -->|identidad administrada<br/>del PROYECTO| S[AI Search<br/>Index Data + Service Contributor]
    S -->|identidad administrada<br/>del SEARCH| O[Foundry<br/>OpenAI User]
```

| Identidad | Rol | Sobre | Lo necesita |
|-----------|-----|-------|-------------|
| Tu usuario | `Foundry User` | Recurso Foundry | Crear agentes y conversar (lección 01) |
| Identidad del proyecto | `Search Index Data Contributor`, `Search Service Contributor` | Servicio de búsqueda | La herramienta Azure AI Search |
| Identidad del servicio de búsqueda | `Cognitive Services OpenAI User` | Recurso Foundry | El vectorizador del índice |

La herramienta de búsqueda usa la identidad del **proyecto**, no la de la cuenta Foundry. Con los roles en la identidad de la cuenta, la llamada falla con `400 A user error occurred while executing a tool call`.

## Prerrequisitos

- Lección 01 (recurso, proyecto `support-agents`, `gpt-5-mini`, rol `Foundry User`).
- Lección 03 con su servicio de búsqueda e índice activos.
- `pip install -r requirements.txt` (`azure-ai-projects` 2.x).

## Paso a paso

```bash
cd azure/04-foundry-agent-service/start
source ../../../.venv/bin/activate
```

1. **Preparar conexión y permisos.** Completa los tres TODO de `00_setup.sh` y ejecútalo. Después vuelve a crear el índice de la lección 03, que ahora incluye un vectorizador y el campo `url`:

   ```bash
   ./00_setup.sh
   (cd ../../03-ai-search-rag/solution && python 02_create_index.py && python 03_upload_docs.py)
   ```

   El vectorizador permite que el servicio de búsqueda convierta en vector el texto de la consulta del agente. Sin él, los modos `vector` e híbrido del agente fallan.

2. **Agente básico, conversación y versiones.** Completa los tres TODO de `01_agent_basics.py`. Resultado esperado:

   ```
   created course-basic-agent version 1
   turn 1: Hi Ana, I see order #1001 ...
   turn 2: Your name is Ana and your order number is 1001.
   new conversation: I don't know your name because you haven't told me.
   version 2: Un agente de IA es un sistema ...
   versions: ['2', '1']
   agent deleted
   ```

   El servicio guarda el historial de cada conversación. Una conversación nueva empieza vacía. Cada `create_version` publica una versión inmutable y las conversaciones usan la última.

3. **Funciones.** Completa los dos TODO de `02_function_tools.py`. Resultado esperado:

   ```
   Q: Where is order 1002?
      functions: ['get_order_status']
   Q: Open a ticket: my invoice is wrong.
      functions: ['create_support_ticket']
   Q: And is order 1001 on its way too?
      functions: ['get_order_status']
   ```

   El bucle `while` atiende varias llamadas seguidas. `strict=True` con `additionalProperties: false` obliga al modelo a respetar el esquema.

4. **Azure AI Search.** Completa el TODO de `03_ai_search_tool.py`. Resultado esperado:

   ```
   Q: How many holidays am I entitled to annually?
      tools: ['azure_ai_search']
      A: You're entitled to 30 calendar days of paid time off per year ...
      sources: ['Vacation policy']
   Q: What is the CEO's salary?
      A: I don't know — the handbook search returned only policy docs ...
   ```

   Es el mismo RAG de la lección 03, pero el agente decide cuándo buscar y Foundry ejecuta la búsqueda. `tool_choice="required"` obliga a usar la herramienta.

5. **Intérprete de código.** Completa el TODO de `04_code_interpreter.py`. El agente escribe y ejecuta Python sobre el CSV subido:

   ```
   tools: ['code_interpreter', 'code_interpreter', 'code_interpreter']
   answer: Feb had the highest revenue per order (50.0). Total revenue = 30,010.
   check : best month Feb (50.00 per order), total revenue 30010
   ```

   La línea `check` calcula el resultado en local para comprobar que el agente no adivinó.

6. **MCP remoto.** Completa el TODO de `05_mcp_tool.py`. El agente consulta el servidor MCP público de Microsoft Learn y responde `az group create --name ... --location ...`.

   `require_approval="never"` solo es aceptable para servidores de lectura. Con herramientas que cambian datos usa `"always"`: el servicio devuelve un `mcp_approval_request` y tu código aprueba o rechaza cada llamada.

7. Compara con `solution/` si algo falla.

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| `400 A user error occurred while executing a tool call` (Search) | La identidad del proyecto no tiene roles en el servicio de búsqueda | Ejecuta `00_setup.sh` y espera unos minutos |
| El mismo error solo con `vector_semantic_hybrid` | El índice no tiene vectorizador | Vuelve a crear el índice de la lección 03 |
| `Connection type is required` o `Target Property can't be empty` | Formato del archivo de conexión | Usa el JSON plano de `00_setup.sh` con `type` y `target` |
| La cita muestra la URL del servicio de búsqueda | La anotación trae el título del documento, no su URL | Usa `annotation.title` |
| `PermissionDenied` al crear el agente | Falta `Foundry User` | Repite la asignación de roles de la lección 01 |
| La respuesta no usa la herramienta | El modelo decidió no buscar | `tool_choice="required"` o instrucciones más claras |
| `Run expired` en funciones | Pasaron más de 10 minutos | Devuelve los resultados enseguida |

## Ejercicios

- Une funciones y búsqueda en un mismo agente y pregunta por un pedido y una política a la vez.
- Cambia `require_approval` a `"always"` en `05_mcp_tool.py` y aprueba la llamada con un item `mcp_approval_response`.
- Pide al intérprete que genere un gráfico y descarga el archivo desde la anotación `container_file_citation`.
- Prueba el agente en el portal de Foundry (Build, Agents) y revisa las trazas.

## Limpieza

```bash
./cleanup.sh                                  # conexión, roles y agentes huérfanos
cd ../../03-ai-search-rag/solution && ./cleanup.sh   # servicio de búsqueda y despliegue de embeddings
```

Verifica:

```bash
az search service list -g rg-agents-course --query "[].name" -o tsv      # vacío
az cognitiveservices account project connection list -g rg-agents-course -n <cuenta> --project-name support-agents --query "[].name" -o tsv
```

El recurso Foundry y `gpt-5-mini` se conservan para las lecciones 05 a 08.
