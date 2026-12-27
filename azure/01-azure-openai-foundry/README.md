# Azure 01 - Azure OpenAI en Microsoft Foundry

[Índice](../../INDEX.md) | [← Anterior](../../aws/08-observabilidad-evals-iac/README.md) | [Siguiente →](../02-content-safety/README.md)

Costo estimado: menos de USD 0.01 por las pruebas. El recurso, el proyecto y el despliegue no cobran en reposo. Se paga por tokens.
Limpieza: `./cleanup.sh`. **Las lecciones 02 a 08 de Azure reutilizan este recurso**, así que se conserva hasta el final de la serie.

## Objetivo

Crear un recurso de Microsoft Foundry con un proyecto, desplegar un modelo de OpenAI y llamarlo con Python. Se cubre chat, streaming, razonamiento, llamada a funciones y salida estructurada, sin usar claves de API.

## Arquitectura

```mermaid
flowchart LR
    U[Tu código Python<br/>openai + azure-identity] -->|token Entra ID| E[Entra ID]
    U -->|HTTPS| R
    subgraph RG[Grupo de recursos rg-agents-course]
        R[Recurso Foundry<br/>AIServices S0] --> P[Proyecto<br/>support-agents]
        R --> D[Despliegue gpt-5-mini<br/>GlobalStandard]
    end
    ROLE[Roles de datos<br/>OpenAI User + Foundry User] -. autorizan .-> U
```

| Pieza | Para qué sirve |
|-------|----------------|
| Grupo de recursos | Contenedor. Borrarlo elimina todo lo que tiene dentro |
| Recurso Foundry (`AIServices`) | Cuenta que aloja modelos y, en lecciones siguientes, Content Safety, agentes y búsqueda |
| Proyecto | Espacio de trabajo del Foundry Agent Service (lección 04) |
| Despliegue | Instancia con nombre de un modelo. Tu código llama al **nombre del despliegue**, no al modelo |

## Autenticación sin claves

```mermaid
sequenceDiagram
    participant C as Tu código
    participant A as DefaultAzureCredential
    participant E as Entra ID
    participant O as Endpoint Foundry
    C->>A: get_bearer_token_provider(scope cognitiveservices)
    A->>E: usa la sesión de az login
    E-->>A: token de acceso
    C->>O: chat.completions.create + Authorization: Bearer
    O->>O: comprueba el rol de datos del usuario
    O-->>C: respuesta
```

Se usan dos roles de datos con alcance solo al recurso: `Cognitive Services OpenAI User` (modelos) y `Foundry User` (agentes, lección 04). Ser Owner de la suscripción no da acceso a los datos del modelo. Es otro plano.

## Prerrequisitos

- Azure CLI con sesión iniciada (`az login`) en una suscripción donde seas Owner o puedas asignar roles.
- Proveedores registrados: `Microsoft.CognitiveServices` (`az provider register -n Microsoft.CognitiveServices`).
- Cuota del modelo. Compruébala:

  ```bash
  az cognitiveservices usage list -l eastus2 \
    --query "[?name.value=='OpenAI.GlobalStandard.gpt-5-mini'].{used:currentValue,limit:limit}" -o table
  ```

  Si `limit` es 0 o el modelo no aparece, solicita cuota en el portal de Foundry (Management center, Quota) o usa otra región.

- Paquetes Python (ya en `requirements.txt`): `openai`, `azure-identity`, `azure-ai-projects`.

## Elección del modelo

| Modelo | Estado en esta suscripción | Decisión |
|--------|----------------------------|----------|
| `gpt-4.1-mini` | Sin cuota en `eastus2` | No usable |
| `gpt-4o-mini` | Cuota 2000, en retiro (deprecación 2027-04-14) | Evitar para un curso nuevo |
| `gpt-5-mini` | Cuota 1000, disponible general | **Elegido** |

`gpt-5-mini` es un modelo de razonamiento: genera tokens de "pensamiento" ocultos que cuentan dentro de `max_completion_tokens` y se cobran. Por eso los ejemplos usan límites generosos y el parámetro `max_completion_tokens` en lugar de `max_tokens`. No acepta `temperature`.

## Paso a paso

```bash
cd azure/01-azure-openai-foundry/start
source ../../../.venv/bin/activate
az account show --query "{user:user.name,sub:name}" -o table
```

1. **Crear los recursos.** Completa los tres TODO de `01_create_resources.sh` y ejecútalo:

   ```bash
   ./01_create_resources.sh
   ```

   Resultado: `Ready: https://agentscourse<hex>.cognitiveservices.azure.com/ (deployment gpt-5-mini)`. El script guarda los datos en `.azure.env` (ignorado por git). Es idempotente: si lo repites reutiliza los recursos. Los roles pueden tardar un minuto en aplicarse.

2. **Cliente autenticado.** Completa el TODO de `config.py`: el proveedor de tokens con `DefaultAzureCredential` y el alcance `https://cognitiveservices.azure.com/.default`.

3. **Chat, streaming y razonamiento.** Completa los dos TODO de `02_chat.py` y ejecútalo. Resultado esperado:

   ```
   An AI agent is a system that perceives its environment ...
   tokens: prompt=27 completion=173 (reasoning=128)
   --- streaming ---
   ...
   --- reasoning effort ---
   minimal  ... reasoning_tokens=0
   high     ... reasoning_tokens=320
   ```

   Observa que 128 de 173 tokens de salida fueron razonamiento y que `reasoning_effort` controla ese gasto.

4. **Llamada a funciones.** Completa `03_tool_calling.py` y ejecútalo:

   ```
   finish_reason: tool_calls
   model asked for: get_order_status {'order_id': '1002'}
   Order 1002 is currently listed as "processing" ...
   ```

   Es el mismo ciclo de la lección AWS 01: el modelo pide la herramienta, tu código la ejecuta y devuelve el resultado con rol `tool`.

   ```mermaid
   sequenceDiagram
       participant C as Tu código
       participant M as gpt-5-mini
       C->>M: messages + tools
       M-->>C: finish_reason=tool_calls (get_order_status 1002)
       Note over C: ejecuta la función local
       C->>M: messages + mensaje role=tool con el resultado
       M-->>C: respuesta final
   ```

5. **Salida estructurada.** Completa `04_structured_output.py`. Resultado: un objeto `TicketTriage` con `category`, `priority` y `summary`.

6. Compara con `solution/` si algo falla.

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| `Role 'Azure AI User' doesn't exist` | El rol se llama ahora `Foundry User` | Usa `Foundry User` |
| `401` o `PermissionDenied` justo después de crear | Los roles tardan hasta unos minutos | Espera y repite |
| `DeploymentNotFound` | Usaste el nombre del modelo en lugar del despliegue | `model=` debe ser el nombre del despliegue |
| `Unsupported parameter: max_tokens` | Los modelos de razonamiento usan `max_completion_tokens` | Cambia el parámetro |
| Respuesta vacía con `finish_reason=length` | El razonamiento consumió todo el límite | Sube `max_completion_tokens` o baja `reasoning_effort` |
| `InsufficientQuota` | Sin cuota del modelo en la región | Solicita cuota o cambia de región o modelo |
| Nombre de cuenta ya usado tras borrar | La cuenta queda en borrado lógico | `az cognitiveservices account purge` (lo hace `cleanup.sh`) |

## Ejercicios

- Despliega `gpt-4o-mini` además de `gpt-5-mini` y compara latencia y tokens.
- Cambia `reasoning_effort` a `low` y `medium` y grafica los tokens de razonamiento.
- Lista los modelos disponibles: `az cognitiveservices account list-models -g rg-agents-course -n <cuenta> -o table`.
- Haz la llamada con la API de Responses (`client.responses.create`) y compara el formato.

## Limpieza

No la ejecutes aún: las lecciones 02 a 08 usan este recurso. Cuando termines la serie:

```bash
./cleanup.sh
```

Borra el grupo de recursos y purga la cuenta eliminada. Verifica:

```bash
az group exists -n rg-agents-course                  # false
az cognitiveservices account list-deleted -o table   # sin entradas de la cuenta
```
