# AWS 04 - Agente con Converse + Lambda + Knowledge Base

[Índice](../../INDEX.md) | [← Anterior](../03-bedrock-knowledge-bases/README.md) | [Siguiente →](../05-strands-agents-sdk/README.md)

Costo estimado: menos de USD 0.01. Lambda y los pocos tokens de Nova Lite caben en la capa gratuita o cuestan centavos.
Limpieza: `python cleanup.py` borra la Lambda y su rol. **Las lecciones 05 y 06 reutilizan la Lambda y la Knowledge Base de la 03**, así que se conservan hasta terminar la 06.

## Por qué no usamos Bedrock Agents

Amazon Bedrock Agents (ahora "Classic") dejó de aceptar clientes nuevos el 30 de julio de 2026. En una cuenta sin uso previo, `CreateAgent` devuelve `AccessDeniedException: Bedrock Agents is in Maintenance Mode`. AWS recomienda migrar a AgentCore, que veremos en la lección 06. Referencia: [documentación oficial](https://docs.aws.amazon.com/bedrock/latest/userguide/agents-classic-maintenance-mode.html).

Esta lección construye el agente directamente sobre la Converse API. Así se ve cómo funciona un agente por dentro, y es el mismo patrón que luego automatizan Strands y AgentCore.

## Objetivo

Un agente de soporte con tres herramientas y memoria de conversación:

| Herramienta | Dónde corre | Para qué |
|-------------|-------------|----------|
| `get_order_status` | Lambda | Estado de un pedido |
| `create_support_ticket` | Lambda | Abrir un ticket |
| `search_policies` | Knowledge Base (lección 03) | Políticas de la empresa |

## Arquitectura

```mermaid
flowchart LR
    U[Usuario] --> A[agent.py<br/>bucle del agente]
    A -->|Converse + toolConfig| M[Nova Lite]
    M -->|toolUse| A
    A -->|lambda.invoke| L[Lambda<br/>course-agent-tools]
    A -->|Retrieve| KB[Knowledge Base<br/>lección 03]
    KB --> V[(S3 Vectors)]
    L -. rol .-> R[IAM role Lambda]
```

## Bucle del agente

```mermaid
sequenceDiagram
    participant U as Usuario
    participant A as agent.py
    participant M as Nova Lite
    participant T as Lambda / Knowledge Base
    U->>A: ¿Estado del pedido 1001?
    loop hasta stopReason distinto de tool_use, máx. 6 pasos
        A->>M: messages + toolConfig
        M-->>A: toolUse(get_order_status, 1001)
        A->>T: ejecuta la herramienta
        T-->>A: {status: shipped, eta: 2 days}
        Note over A: agrega toolResult a messages
    end
    M-->>A: texto final
    A-->>U: El pedido 1001 fue enviado, llega en 2 días
```

La lista `messages` es la memoria de corto plazo. Al reutilizarla entre preguntas, el agente responde "¿cuál fue el primer pedido que consulté?".

## Prerrequisitos

- Lecciones 01 y 03 completadas. La Knowledge Base de la 03 debe seguir activa.
- Permisos IAM: `lambda:*` sobre la función, `iam:CreateRole`, `iam:AttachRolePolicy`, `iam:DeleteRole`.

## Paso a paso

```bash
cd aws/04-agente-converse-lambda-kb/start
source ../../../.venv/bin/activate
```

1. **Lambda de herramientas.** `lambda_function.py` ya está escrito: recibe `{"tool": ..., "input": {...}}` y devuelve JSON. Completa los dos TODO de `01_create_lambda.py` (rol y función) y ejecútalo.
   Resultado: `lambda: arn:aws:lambda:...:function:course-agent-tools`.

2. **Ejecutar de una herramienta a mano** (opcional):

   ```bash
   aws lambda invoke --function-name course-agent-tools \
     --cli-binary-format raw-in-base64-out \
     --payload '{"tool":"get_order_status","input":{"order_id":"1001"}}' /dev/stdout
   ```

3. **Herramientas y bucle.** En `agent.py` completa tres TODO:
   1. `run_tool`: `search_policies` llama a `retrieve`, las demás invocan la Lambda.
   2. La llamada a `converse` con `system`, `messages` y `toolConfig`.
   3. Ejecutar cada bloque `toolUse` y devolver todos los resultados en un solo mensaje de usuario.

4. **Conversar.** Ejecuta `python 02_run_agent.py`. Resultado esperado:

   ```
   Q: What is the status of order 1001?
      tool: get_order_status({'order_id': '1001'})
   A: ... shipped ... 2 days
   Q: How many vacation days do I have per year?
      tool: search_policies({'query': 'vacation days'})
   A: ... 30 calendar days ...
   Q: Open a ticket: my invoice is wrong.
      tool: create_support_ticket({...})
   Q: And what was the first order I asked about, and is it still on its way?
      tool: get_order_status({'order_id': '1001'})
   ```

   La cuarta pregunta demuestra la memoria. En la quinta (salario del CEO) el agente no usa herramientas y dice que no tiene esa información.

5. Compara con `solution/` si algo falla.

## Nota sobre la Lambda

`lambda_function.py` acepta dos formatos: la llamada directa de esta lección (`{"tool": ..., "input": ...}`) y la que hace AgentCore Gateway en la lección 06, donde el evento trae los argumentos y el nombre de la herramienta viene en el contexto. También incluye `search_policies`, que usa la lección 06 y necesita `KB_ID` y un permiso `bedrock:Retrieve` que esa lección agrega.

## Buenas prácticas del código

- El modelo decide los argumentos de las herramientas, así que son entrada no confiable. La Lambda captura argumentos inválidos y devuelve `{"error": ...}` en lugar de fallar.
- `max_steps` evita bucles infinitos y costos inesperados.
- El rol de la Lambda solo tiene `AWSLambdaBasicExecutionRole`. No puede leer S3 ni llamar a Bedrock.
- El prompt del sistema ordena responder "no sé" si ninguna herramienta tiene la respuesta. Revisa siempre las respuestas sin herramienta: el modelo puede inventar justificaciones.

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| `No Knowledge Base found` | La lección 03 fue limpiada | Repite la 03 o define `KB_ID` |
| `ResourceConflictException` en `create_function` | La Lambda ya existe | Ejecuta `cleanup.py` y repite |
| `The role defined for the function cannot be assumed` | El rol IAM aún no se propaga | Espera 10 segundos y repite |
| `ValidationException` en el segundo `converse` | Faltó un `toolResult` por cada `toolUse` | Devuelve todos los resultados en un solo mensaje |

## Ejercicios

- Agrega la herramienta `cancel_order` en la Lambda y en `TOOL_CONFIG`.
- Pregunta por dos pedidos en una sola frase y observa cómo el modelo pide dos herramientas a la vez.
- Aplica el Guardrail de la lección 02 con `guardrailConfig` en `converse`.

## Limpieza

Al terminar la lección 06:

```bash
python cleanup.py
aws lambda list-functions --query "Functions[?starts_with(FunctionName,'course-agent')].FunctionName"
aws iam list-roles --query "Roles[?starts_with(RoleName,'course-agent')].RoleName"
```

Las dos comprobaciones deben salir vacías. Después ejecuta `cleanup.py` de la lección 03.
