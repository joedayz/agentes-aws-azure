# Azure 06 - Azure Functions y Logic Apps como herramientas

[Índice](../../INDEX.md) | [← Anterior](../05-agent-framework/README.md) | [Siguiente →](../07-multi-agente/README.md)

Costo estimado: menos de USD 0.05 si destruyes todo el mismo día. Flex Consumption cobra por ejecución y memoria usada, el Logic App de consumo por acción ejecutada y el Storage por GB. Application Insights incluye 5 GB de ingesta gratis al mes.
Limpieza: `./cleanup.sh`. Ninguna lección siguiente usa estos recursos.

## Objetivo

Sacar las herramientas del agente a servicios reales de Azure, con dos patrones de integración:

| Servicio | Patrón | Herramientas en esta lección |
|----------|--------|------------------------------|
| Azure Functions (Flex Consumption) | API propia en Python, sin servidores | `get_order_status`, `create_support_ticket` |
| Logic Apps (Consumption) | Flujo declarativo con conectores, sin código | `escalate_ticket`: decide la cola según la prioridad |

Es el equivalente en Azure de la Lambda de las lecciones AWS 04 y 06.

## Arquitectura

```mermaid
flowchart LR
    U[Usuario] --> A[Agent Framework<br/>03_agent.py]
    A -->|Entra ID| M[gpt-5-mini<br/>Foundry]
    A -->|HTTPS + x-functions-key| F[Function App<br/>Flex Consumption]
    A -->|HTTPS + URL firmada| LA[Logic App<br/>agents-course-escalation]
    F --> ST[(Storage<br/>paquete de despliegue)]
    F --> AI[Application Insights]
    AI --> LW[(Log Analytics<br/>agents-course-logs)]
    subgraph RG[rg-agents-course]
        F
        LA
        ST
        AI
        LW
    end
```

## Una petición con dos servicios

```mermaid
sequenceDiagram
    participant U as Usuario
    participant A as Agente
    participant F as Function App
    participant L as Logic App
    U->>A: Me cobraron dos veces el pedido 1002
    A->>F: POST /api/tickets {summary}
    F->>F: valida el resumen (5 a 300 caracteres)
    F-->>A: 201 {ticket_id: TCK-4140}
    A->>L: POST trigger {ticket_id, priority: high, reason}
    L->>L: valida el esquema y evalúa la condición
    L-->>A: 202 {escalated: true, queue: on-call, sla: 1 hour}
    A-->>U: Ticket abierto y escalado al equipo de guardia
```

## El flujo del Logic App

```mermaid
flowchart TB
    T[Disparador HTTP<br/>validación de esquema] --> C{priority == high}
    C -->|sí| R1[Respuesta 202<br/>queue on-call, SLA 1 hora]
    C -->|no| R2[Respuesta 200<br/>queue standard, SLA 2 días]
```

## Seguridad

| Punto | Decisión | Por qué |
|-------|----------|---------|
| Function App | `AuthLevel.FUNCTION`: sin la clave responde `401` | Evita que cualquiera en internet invoque las herramientas |
| Clave de la función | Se lee en tiempo de ejecución con `az functionapp keys list` y solo vive en memoria | No queda en el código ni en archivos |
| URL del Logic App | Contiene una firma SAS (`sig=`). Se guarda en `.func.env` con permisos `600` y git lo ignora | Quien tenga la URL puede disparar el flujo |
| Entrada del agente | La función valida el `order_id` (4 dígitos) y la longitud del resumen. El Logic App valida el esquema (`EnableSchemaValidation`) | Los argumentos los genera el modelo: son entrada no confiable |
| Storage | Sin acceso público a blobs y TLS 1.2 mínimo | Mínimo privilegio |

Para producción, sustituye la clave de función por autenticación de Entra ID (App Service Authentication) y la URL SAS del Logic App por API Management delante de ambos. Ver ejercicios.

## Prerrequisitos

- Lección 01 completada (`.azure.env`, `gpt-5-mini`) y lección 05 (Agent Framework instalado).
- Azure Functions Core Tools 4 (`func`), sin `sudo`:

  ```bash
  npm install -g --prefix ~/.local azure-functions-core-tools@4 --unsafe-perm true
  export PATH="$HOME/.local/bin:$PATH"
  func --version
  ```

- Extensiones de Azure CLI:

  ```bash
  az extension add --name logic
  az extension add --name application-insights
  ```

- Región con Flex Consumption: `az functionapp list-flexconsumption-locations --query "[].name" -o tsv`.

## Paso a paso

```bash
cd azure/06-functions-logic-apps/start
source ../../../.venv/bin/activate
```

1. **La función.** Abre `function_app/function_app.py`. La ruta `GET orders/{order_id}` ya está escrita. Completa el TODO: la ruta `POST tickets` con su validación.

   Prueba local opcional, con [Azurite](https://learn.microsoft.com/azure/storage/common/storage-use-azurite) o una cuenta de Storage: `cd function_app && func start`.

2. **Crear y publicar.** Completa los tres TODO de `01_create_function.sh` y ejecútalo:

   ```bash
   ./01_create_function.sh
   ```

   Crea el Storage, un workspace de Log Analytics, Application Insights y la Function App, y publica el código con compilación remota. Tarda unos 4 minutos. Resultado: `Ready: https://<app>.azurewebsites.net/api`.

   El script crea el workspace y Application Insights **dentro** del grupo del curso. Sin `--app-insights`, `az functionapp create` crea por su cuenta un `DefaultWorkspace-<suscripción>-<región>` en otro grupo de recursos, y borrar el grupo del curso no lo elimina.

3. **Probar la función con curl:**

   ```bash
   source .func.env
   KEY=$(az functionapp keys list -g rg-agents-course -n $FUNCAPP --query functionKeys.default -o tsv)
   curl -s -o /dev/null -w "%{http_code}\n" $FUNCTIONS_BASE_URL/orders/1001            # 401
   curl -s -H "x-functions-key: $KEY" $FUNCTIONS_BASE_URL/orders/1001                  # {"order_id": "1001", "status": "shipped", ...}
   curl -s -H "x-functions-key: $KEY" $FUNCTIONS_BASE_URL/orders/abc                   # 400
   ```

4. **El Logic App.** Lee `escalation-workflow.json`: un disparador HTTP con esquema, una condición y dos respuestas. Completa los dos TODO de `02_create_logic_app.sh` y ejecútalo. Prueba:

   ```bash
   source .func.env
   curl -s -X POST -H "Content-Type: application/json" \
     -d '{"ticket_id":"TCK-1852","priority":"high","reason":"double charge"}' "$ESCALATION_URL"
   # {"escalated":true,"queue":"on-call","escalation_id":"ESC-...","sla":"1 hour"}
   curl -s -X POST -H "Content-Type: application/json" -d '{"ticket_id":"TCK-1"}' "$ESCALATION_URL"
   # {"error":{"code":"TriggerInputSchemaMismatch", ...}}
   ```

   Sin `"operationOptions": "EnableSchemaValidation"` el disparador acepta cualquier cuerpo y responde `200`.

5. **Las herramientas.** Completa los tres TODO de `tools.py`. Cada herramienta llama a un servicio con `httpx` y nunca lanza una excepción al agente: si el servicio responde con error, devuelve `{"error": ..., "status": ...}` para que el modelo lo explique.

6. **El agente.** Completa el TODO de `03_agent.py` y ejecútalo. Resultado esperado:

   ```
   Q: Where is order 1002?
      tools: ['get_order_status']
   Q: I was charged twice for order 1002. Please fix it.
      tools: ['create_support_ticket', 'escalate_ticket']
      A: I've opened ticket TCK-4140 and escalated it as high priority (on-call). Expected SLA: 1 hour.
   Q: Where is order 12?
      tools: ['get_order_status']
      A: I couldn't find order 0012 ...
   ```

   En la tercera pregunta el modelo rellenó "12" como "0012" para cumplir la descripción "4 digits" y la función respondió que no existe. Si el modelo hubiera enviado "12", la validación de la función habría devuelto `400`.

7. Compara con `solution/` si algo falla.

## Functions o Logic Apps

| Necesitas | Usa |
|-----------|-----|
| Lógica propia, validaciones, acceso a tus datos | Azure Functions |
| Conectar SaaS (Outlook, Teams, SharePoint, Salesforce) sin escribir código | Logic Apps, con sus más de 1000 conectores |
| Flujos con aprobaciones humanas o esperas largas | Logic Apps |
| Latencia baja y control del código | Azure Functions |

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| El script se queda parado en `Do you want to install it now? (Y/n)` | Falta la extensión `application-insights` | `az extension add --name application-insights`. En segundo plano usa `< /dev/null` para que falle en lugar de esperar |
| `FUNCTIONS_BASE_URL=https:///api` | En apps Flex, `az functionapp show` anida las propiedades | Lee el host con `az resource show ... --query properties.defaultHostName` |
| `parse error near '&'` al hacer `source .func.env` | La URL del Logic App contiene `&` | Guárdala entre comillas simples |
| `401` desde la función | Falta la cabecera `x-functions-key` | Envía la clave de la función |
| Primera llamada lenta | Arranque en frío | Timeout de 30 segundos en `httpx` |
| Aparece `DefaultResourceGroup-<región>` en la suscripción | La Function App se creó sin `--app-insights` | Crea Application Insights en tu grupo y pásalo al crear la app |
| `az resource delete` falla con nombres con espacios | El bucle `for` separa "Application Insights Smart Detection" | Lee los ids con `while IFS= read -r` |

## Ejercicios

- Activa App Service Authentication con Entra ID en la Function App y llama con un token en lugar de la clave.
- Añade al Logic App un conector de Outlook o Teams que avise al equipo de guardia.
- Expón la función como herramienta OpenAPI en el Foundry Agent Service de la lección 04.
- Consulta en Application Insights las peticiones y la latencia de la función.

## Limpieza

```bash
./cleanup.sh
az resource list -g rg-agents-course --query "[].type" -o tsv   # solo quedan la cuenta y el proyecto de Foundry
```
