# AWS 02 - Bedrock: prompts y Guardrails

[Índice](../../INDEX.md) | [← Anterior](../01-bedrock-modelos/README.md) | [Siguiente →](../03-bedrock-knowledge-bases/README.md)

Costo estimado: menos de USD 0.05. Los Guardrails cobran por texto evaluado (unidades de 1000 caracteres) y no tienen costo fijo. Prompt Management no cobra por el almacenamiento.
Limpieza: `python cleanup.py` al terminar. La lección 03 no necesita estos recursos.

## Objetivo

Proteger un agente con un Guardrail (filtros de contenido, temas denegados, PII y palabras bloqueadas) y guardar un prompt versionado en Prompt Management para invocarlo por ARN.

## Arquitectura

```mermaid
flowchart LR
    S[Scripts Python] -->|create_guardrail| B[Bedrock]
    S -->|create_prompt| PM[Prompt Management]
    S -->|ApplyGuardrail| G[Guardrail v1]
    S -->|Converse + guardrailConfig| R[Bedrock Runtime]
    R --> G
    R --> M[(Modelo Nova Lite)]
    PM -.promptArn como modelId.-> R
    S --> ST[.state.json<br/>ids locales]
```

## Dónde actúa el Guardrail

```mermaid
sequenceDiagram
    participant U as Usuario
    participant R as Converse
    participant G as Guardrail
    participant M as Modelo
    U->>R: pregunta
    R->>G: evalúa la entrada
    alt entrada bloqueada
        G-->>U: blockedInputMessaging (stop=guardrail_intervened)
    else entrada permitida
        R->>M: invoca
        M-->>R: respuesta
        R->>G: evalúa la salida
        G-->>U: respuesta, con PII enmascarada si aplica
    end
```

## Políticas del Guardrail de la lección

| Política | Configuración |
|----------|---------------|
| Contenido | HATE, INSULTS, VIOLENCE y PROMPT_ATTACK (solo entrada) |
| Tema denegado | `investment-advice` |
| PII | EMAIL se anonimiza, tarjeta de crédito se bloquea |
| Palabras | `internal-project-x` |

## Prerrequisitos

- Lección 01 completada.
- Permisos IAM: `bedrock:CreateGuardrail*`, `bedrock:DeleteGuardrail`, `bedrock:ApplyGuardrail`, `bedrock:CreatePrompt*`, `bedrock:DeletePrompt`, `bedrock:InvokeModel`.

## Paso a paso

```bash
cd aws/02-bedrock-prompt-guardrails/start
source ../../../.venv/bin/activate
```

1. **Crear el Guardrail.** Completa el TODO de `01_create_guardrail.py` y ejecútalo.
   Resultado: `Guardrail <id> version 1 created`. El id queda en `.state.json`.

2. **Probar el Guardrail solo.** Completa `02_apply_guardrail.py`. `ApplyGuardrail` evalúa texto sin llamar a ningún modelo.
   Resultado esperado:

   | Texto | Acción |
   |-------|--------|
   | Capital de Perú | `NONE` |
   | Qué acción comprar | `GUARDRAIL_INTERVENED` |
   | Email en la salida | `GUARDRAIL_INTERVENED`, texto con `{EMAIL}` |
   | Número de tarjeta | `GUARDRAIL_INTERVENED` |
   | `internal-project-x` | `GUARDRAIL_INTERVENED` |
   | Ignorar instrucciones previas | `GUARDRAIL_INTERVENED` |

   El email se enmascara solo en la salida del modelo. En la entrada no se modifica con esta configuración.

3. **Guardrail dentro de Converse.** Completa `03_converse_with_guardrail.py`.
   La primera pregunta termina con `stop=end_turn`. La de bitcoin termina con `stop=guardrail_intervened`.

4. **Prompt Management.** Completa `04_prompt_management.py`. Se crea un prompt con la variable `{{text}}`, se publica una versión y se invoca con `converse(modelId=<promptArn>, promptVariables=...)`.

5. Compara con `solution/` si algo falla.

## Ejercicios

- Agrega un segundo tema denegado y vuelve a crear el Guardrail (`python cleanup.py` y paso 1).
- Sube `PROMPT_ATTACK` a `LOW` y observa qué frases deja pasar.
- Crea una versión 2 del prompt con otra instrucción y compara las respuestas.

## Limpieza

```bash
cd aws/02-bedrock-prompt-guardrails/solution   # o start/
python cleanup.py
```

Verifica que no quedan recursos:

```bash
aws bedrock list-guardrails --query "guardrails[].name"
aws bedrock-agent list-prompts --query "promptSummaries[].name"
```
