# AWS 01 - Bedrock: modelos y Converse API

[Índice](../../INDEX.md) | [← Anterior](../../00-fundamentos/README.md) | [Siguiente →](../02-bedrock-prompt-guardrails/README.md)

Costo estimado: menos de USD 0.01 (unos pocos cientos de tokens con Nova Lite). Limpieza: no se crean recursos, `cleanup.sh` no es necesario.

## Objetivo

Listar los modelos disponibles, invocar uno con la Converse API, recibir la respuesta en streaming y completar un ciclo de tool use. Ese ciclo es la base de todos los agentes que siguen.

## Arquitectura

```mermaid
flowchart LR
    S[Scripts Python<br/>boto3] -->|credenciales IAM| B[Bedrock<br/>control plane]
    S -->|Converse / ConverseStream| R[Bedrock Runtime]
    B -.lista.-> M[(Modelos<br/>Nova, Claude, ...)]
    R --> P[Inference profile us.*]
    P --> M
```

## Tool use con Converse

```mermaid
sequenceDiagram
    participant C as Tu código
    participant B as Bedrock Converse
    C->>B: messages + toolConfig(get_weather)
    B-->>C: stopReason=tool_use, toolUse(city=Lima)
    Note over C: ejecuta get_weather("Lima")
    C->>B: messages + toolResult(json)
    B-->>C: stopReason=end_turn, texto final
```

## Prerrequisitos

- AWS CLI v2 reciente y credenciales válidas (`aws sts get-caller-identity`).
- Entorno de Python del README raíz (`pip install -r requirements.txt`).
- Permisos IAM: `bedrock:ListFoundationModels`, `bedrock:InvokeModel*` y `bedrock:Converse*`.

## Paso a paso

1. Verifica la CLI y el acceso a Bedrock:

   ```bash
   aws --version
   aws bedrock list-foundation-models --region us-east-1 --query "length(modelSummaries)"
   ```

2. Entra a la carpeta de trabajo y activa el entorno:

   ```bash
   cd aws/01-bedrock-modelos/start
   source ../../../.venv/bin/activate
   ```

3. **Listar modelos.** En `01_list_models.py` completa el TODO. Ejecuta `python 01_list_models.py`.
   Resultado esperado: una lista de proveedores y `modelId`, con un total de unos 100 modelos de texto.

4. **Converse.** Completa `02_converse.py`. Ejecuta `python 02_converse.py`.
   Resultado esperado: una frase y una línea con tokens de entrada, de salida y `stop=end_turn`.

5. **Streaming.** Completa `03_stream.py`. El texto aparece por partes. Observa `contentBlockDelta`.

6. **Tool use.** Completa `04_tool_use.py`. Verás `stopReason: tool_use`, la herramienta pedida por el modelo y la respuesta final con el clima.

7. Compara con `solution/` si algo falla.

## Cambiar de modelo

```bash
MODEL_ID=us.anthropic.claude-haiku-4-5-20251001-v1:0 python 02_converse.py
```

Los `modelId` con prefijo `us.` son inference profiles entre regiones. Algunos modelos solo se pueden invocar mediante un profile. Si ves `ResourceNotFoundException`, el modelo ya no está activo (por ejemplo Claude 3.5 Haiku).

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| `invalid choice: 'bedrock'` | AWS CLI antigua | Actualiza a la v2 actual |
| `AccessDeniedException` | Sin permisos IAM o modelo sin acceso | Revisa la política IAM y el acceso al modelo en la consola |
| `ValidationException` sobre on-demand | El modelo exige inference profile | Usa el ID con prefijo `us.` |
| `ResourceNotFoundException` | Modelo retirado | Elige otro con `01_list_models.py` |
| `AccessDeniedException ... INVALID_PAYMENT_INSTRUMENT` | Los modelos de terceros (Anthropic, etc.) se contratan en AWS Marketplace y la cuenta no tiene un medio de pago válido | Añade un medio de pago en Billing, o usa los modelos Nova de Amazon |

## Ejercicios

- Compara la salida y los tokens de Nova Micro, Nova Lite y Claude Haiku 4.5 con la misma pregunta.
- Cambia `temperature` a 0 y a 1 y repite tres veces.
- Agrega una segunda tool `get_time` y mira cómo el modelo elige.

## Limpieza

No hay recursos que destruir.
