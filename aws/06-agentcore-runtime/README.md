# AWS 06 - AgentCore: Runtime, Gateway, Memory e Identity

[Índice](../../INDEX.md) | [← Anterior](../05-strands-agents-sdk/README.md) | [Siguiente →](../07-multi-agente/README.md)

Costo estimado: menos de USD 0.10 si destruyes todo el mismo día. AgentCore cobra por uso (CPU y memoria de sesión, llamadas al Gateway, eventos y registros de Memory). No hay cuota fija mensual por los recursos de esta lección.
Limpieza: `./cleanup.sh`. Esta lección es el cierre de las lecciones 03 y 04: **al terminar se destruyen también la Lambda y la Knowledge Base**.

## Objetivo

Llevar el agente de soporte a producción en AgentCore:

| Servicio | Qué hace en esta lección |
|----------|--------------------------|
| Runtime | Ejecuta el agente Strands en un entorno aislado por sesión, sin servidores ni Docker (`CodeZip`) |
| Gateway | Expone la Lambda de la lección 04 como herramientas MCP con autenticación IAM |
| Memory | Guarda la conversación (corto plazo) y extrae hechos del usuario (largo plazo) |
| Identity | Controla quién invoca el Gateway y el Runtime (IAM) y guarda credenciales de terceros |

## Arquitectura

```mermaid
flowchart LR
    U[Cliente<br/>boto3 / CLI] -->|InvokeAgentRuntime<br/>SigV4| R[AgentCore Runtime<br/>agente Strands]
    R -->|Converse| M[Nova Lite]
    R -->|eventos y hechos| MEM[(AgentCore Memory<br/>SEMANTIC + EPISODIC)]
    R -->|MCP + SigV4| G[AgentCore Gateway<br/>SupportTools]
    G -->|invoke| L[Lambda<br/>course-agent-tools]
    L -->|Retrieve| KB[Knowledge Base<br/>lección 03]
    CF[CloudFormation + CDK] -. despliega .-> R
    CF -.-> MEM
    CF -.-> G
```

## Una pregunta de principio a fin

```mermaid
sequenceDiagram
    participant C as chat.py
    participant R as Runtime
    participant MEM as Memory
    participant M as Nova Lite
    participant G as Gateway
    participant L as Lambda
    C->>R: invoke_agent_runtime(sesión, actorId, prompt)
    R->>MEM: recupera historial y hechos del actor
    R->>G: list_tools (MCP)
    G-->>R: get_order_status, create_support_ticket, search_policies
    R->>M: prompt + herramientas
    M-->>R: toolUse(orders___get_order_status)
    R->>G: call_tool
    G->>L: invoke (argumentos + nombre en el contexto)
    L-->>G: {status: shipped, eta: 2 days}
    G-->>R: resultado
    R->>M: toolResult
    M-->>R: respuesta final
    R->>MEM: guarda eventos de la conversación
    R-->>C: stream de la respuesta
    Note over MEM: en segundo plano extrae hechos del usuario (SEMANTIC)
```

## Memoria de corto y largo plazo

```mermaid
flowchart TB
    subgraph S1[Sesión 1]
        e1[Eventos de la conversación]
    end
    e1 -->|extracción en segundo plano, ~1 min| F[(Hechos del actor<br/>/users/ana/facts)]
    F -->|retrieve_memory_records| S2
    subgraph S2[Sesión nueva, mismo actorId]
        q[¿Qué pedido consulté antes?] --> a[Pedido 1001, enviado]
    end
```

## Identity: dos direcciones

```mermaid
flowchart LR
    subgraph Entrada[Inbound: quién puede llamar]
        C1[Tu código con credenciales IAM] -->|SigV4| RT[Runtime]
        RT2[Runtime] -->|SigV4| GW[Gateway AWS_IAM]
    end
    subgraph Salida[Outbound: credenciales hacia terceros]
        RT3[Runtime] -->|agentcore add credentials| CP[Proveedor de credenciales<br/>API key u OAuth]
        CP --> EXT[API externa]
    end
```

En esta lección se usa la parte inbound con IAM: el Runtime se invoca firmado con tus credenciales y el Gateway tiene `AWS_IAM` como autorizador, por lo que el agente lo llama con SigV4 (`mcp-proxy-for-aws`). Las credenciales outbound (`agentcore add credentials api-key` u `oauth`) se muestran como ejercicio y no se despliegan aquí.

## Cambios en la cuenta que hace esta lección

- **Stack `CDKToolkit`** (bootstrap de CDK): un bucket S3, un repositorio ECR y roles IAM de despliegue. Es de la cuenta, no de la lección. `cleanup.sh` lo conserva.
- **CloudWatch Transaction Search**: el CLI lo activa para tener trazas del agente.
- **Stack `AgentCore-SupportAgent-default`**: contiene Runtime, Memory, Gateway y sus roles. Este sí se destruye con `cleanup.sh`.

## Prerrequisitos

- Lecciones 03 y 04 con sus recursos activos (Lambda y Knowledge Base).
- Node.js 20.12 o superior y Python 3.10 o superior.
- AgentCore CLI y `uv`:

  ```bash
  npm install -g @aws/agentcore      # o: npm install -g --prefix ~/.local @aws/agentcore
  pip install uv
  agentcore --version
  agentcore config telemetry.enabled false   # opcional
  ```

- Permisos IAM amplios (crea roles y stacks de CloudFormation). En una cuenta de pruebas se usa un usuario administrador.

## Paso a paso

```bash
cd aws/06-agentcore-runtime/start
source ../../../.venv/bin/activate
```

1. **Preparar la Lambda.** Gateway invoca la Lambda con los argumentos como evento y el nombre de la herramienta en `context.client_context.custom["bedrockAgentCoreToolName"]` (formato `destino___herramienta`). La Lambda de la lección 04 ya entiende ese formato y tiene la herramienta `search_policies`. Falta darle permiso para consultar la Knowledge Base. Completa el TODO de `01_prepare_lambda.py` y ejecútalo.
   Resultado: `search_policies -> {"passages": ["# Vacation policy ...`.

2. **Crear el proyecto** (nombre solo alfanumérico):

   ```bash
   agentcore create --name SupportAgent --template agent-python-strands --skip-git
   cd SupportAgent
   ```

   Esto genera el Runtime `agent` y un recurso Memory con estrategias SEMANTIC y EPISODIC.

3. **Cambiar el modelo.** El modelo por defecto de la plantilla puede no estar disponible en tu cuenta. En `app/agent/model/load.py` usa `us.amazon.nova-lite-v1:0`.

4. **Escribir el agente.** Agrega la dependencia y reemplaza `app/agent/main.py` por `../main.py` de esta carpeta, completando sus dos TODO:

   ```bash
   (cd app/agent && uv add mcp-proxy-for-aws)
   cp ../main.py app/agent/main.py
   ```

5. **Crear el Gateway y el destino Lambda:**

   ```bash
   mkdir -p app/gateway && cp ../lambda-tools.json app/gateway/
   agentcore add gateway --name SupportTools --authorizer-type AWS_IAM
   ARN=$(aws lambda get-function --function-name course-agent-tools --query Configuration.FunctionArn --output text)
   agentcore add gateway-target --gateway SupportTools --target-configuration \
     "{\"name\":\"orders\",\"targetType\":\"lambdaFunctionArn\",\"lambdaFunctionArn\":{\"lambdaArn\":\"$ARN\",\"toolSchemaFile\":\"app/gateway/lambda-tools.json\"}}"
   ```

   El CLI inyecta la URL del Gateway al Runtime como `AGENTCORE_GATEWAY_SUPPORTTOOLS_URL`.

6. **Desplegar.** La primera vez crea el stack de bootstrap (`CDKToolkit`) y tarda unos minutos.

   ```bash
   agentcore deploy
   agentcore status
   ```

   Resultado esperado: `runtime`, `memory`, `gateway` y `gateway-target` en estado `deployed`.

7. **Conversar.** Completa el TODO de `../chat.py` y ejecútalo:

   ```bash
   cd .. && python chat.py
   ```

   Resultado esperado (las herramientas llevan el prefijo del destino):

   ```
   Q: What is the status of order 1001?
      tools: ['orders___get_order_status']
   Q: Open a ticket: my invoice is wrong.
      tools: ['orders___create_support_ticket']
   Q: What was the number of the first order I asked about?
      tools: []                     <- responde desde la memoria de la sesión
   Q: How many vacation days do employees get?
      tools: ['orders___search_policies']
   ```

8. **Inspeccionar Memory.** Completa los dos TODO de `02_memory.py` y ejecútalo. Verás eventos por sesión, los hechos que extrajo la estrategia SEMANTIC y cómo una sesión nueva del mismo `actorId` recuerda el pedido 1001. La extracción de hechos corre en segundo plano y puede tardar cerca de un minuto.

9. Compara con `solution/` si algo falla.

## Qué no funcionó y por qué

| Intento | Resultado | Solución usada |
|---------|-----------|----------------|
| Conector `bedrock-knowledge-bases` del Gateway | Falla con `Retrieve is not supported for this knowledge base type`: no admite Knowledge Bases con S3 Vectors. CloudFormation revierte el despliegue | Herramienta `search_policies` en la Lambda |
| Modelo por defecto de la plantilla | `AccessDeniedException ... is not available for this account` | Nova Lite en `model/load.py` |
| `agentcore invoke "texto"` | `too many arguments` | `agentcore invoke --runtime agent --payload '{"prompt":"..."}'` |

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| `Project name must start with a letter and contain only alphanumeric characters` | Nombre con guiones | Usa `SupportAgent` |
| `Stack ... is not stable (UPDATE_ROLLBACK...)` | Un despliegue anterior falló y aún revierte | Espera unos segundos y repite `agentcore deploy` |
| El agente responde sin usar herramientas | No existe `AGENTCORE_GATEWAY_SUPPORTTOOLS_URL` | Revisa el nombre del Gateway en `agentcore.json` y redespliega |
| `AccessDenied` al llamar al Gateway | El rol del Runtime no puede invocarlo | Revisa que el Gateway use `AWS_IAM` y que se haya desplegado en el mismo stack |
| Memory sin hechos | La extracción es asíncrona | Espera un minuto y repite `02_memory.py` |

## Ejercicios

- Agrega una credencial con `agentcore add credentials api-key` y define una herramienta que la use con `@requires_api_key`.
- Cambia el autorizador del Gateway a `CUSTOM_JWT` con un User Pool de Cognito.
- Consulta las trazas con `agentcore traces` y los logs con `agentcore logs`.
- Cambia `MODEL_ID` a `us.anthropic.claude-haiku-4-5-20251001-v1:0` y compara las respuestas.

## Limpieza

```bash
./cleanup.sh        # Runtime, Memory y Gateway (conserva los archivos del proyecto)
cd ../../04-agente-converse-lambda-kb/solution && python cleanup.py   # Lambda y roles
cd ../../03-bedrock-knowledge-bases/solution && python cleanup.py     # Knowledge Base, S3 y vectores
```

`cleanup.sh` ejecuta `agentcore remove all` y `agentcore deploy --yes`, que borra el stack de CloudFormation. Verifica:

```bash
aws bedrock-agentcore-control list-agent-runtimes --query "length(agentRuntimes)"
aws bedrock-agentcore-control list-gateways --query "length(items)"
aws bedrock-agentcore-control list-memories --query "length(memories)"
aws lambda list-functions --query "Functions[?starts_with(FunctionName,'course-agent')].FunctionName"
```

Todos deben dar `0` o vacío. El stack `CDKToolkit` es de la cuenta. Si ya no vas a usar CDK, elimínalo desde CloudFormation después de vaciar su bucket S3 y su repositorio ECR.
