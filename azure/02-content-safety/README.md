# Azure 02 - Content Safety

[Índice](../../INDEX.md) | [← Anterior](../01-azure-openai-foundry/README.md) | [Siguiente →](../03-ai-search-rag/README.md)

Costo estimado: menos de USD 0.01. Content Safety cobra por 1000 registros de texto analizados, y las llamadas al modelo por tokens. Los recursos de la lección (un despliegue y una política) no cobran en reposo.
Limpieza: `./cleanup.sh` borra el despliegue estricto y la política. El recurso Foundry de la lección 01 se conserva.

## Objetivo

Proteger un agente en tres capas y entender qué cubre cada una:

| Capa | Servicio | Dónde actúa |
|------|----------|-------------|
| Análisis de texto | Content Safety `analyze_text` | Tú decides cuándo llamarlo y qué umbral aplicar |
| Escudos contra ataques | Prompt Shields | Detecta jailbreaks del usuario e instrucciones ocultas en documentos |
| Filtros del modelo | Políticas de contenido del despliegue | Bloquean solas dentro de la llamada al modelo |

## Arquitectura

```mermaid
flowchart LR
    U[Usuario] --> A[Agente]
    A -->|1. texto del usuario| CS[Content Safety<br/>analyze_text + blocklist]
    A -->|2. prompt + documentos| PS[Prompt Shields]
    A -->|3. llamada| D[Despliegue gpt-5-mini]
    D --- F[Política de contenido<br/>Default o course-strict]
    D -->|respuesta| A
    subgraph R[Recurso Foundry de la lección 01]
        CS
        PS
        D
        F
    end
```

## Dónde se evalúa cada cosa

```mermaid
sequenceDiagram
    participant U as Usuario
    participant A as Agente
    participant S as Content Safety
    participant M as Modelo + filtro del despliegue
    U->>A: mensaje y documentos recuperados
    A->>S: shieldPrompt(userPrompt, documents)
    S-->>A: ataque detectado: sí o no
    A->>S: analyze_text(mensaje, blocklist)
    S-->>A: severidad por categoría
    alt alguna capa bloquea
        A-->>U: respuesta segura sin llamar al modelo
    else todo permitido
        A->>M: chat.completions
        M->>M: filtra prompt y respuesta
        M-->>A: respuesta, o error 400 content_filter
        A-->>U: respuesta
    end
```

## Prerrequisitos

- Lección 01 completada: recurso Foundry y `.azure.env`. Los scripts lo encuentran en la carpeta de la lección 01.
- `pip install -r requirements.txt` (incluye `azure-ai-contentsafety` y `httpx`).
- No hacen falta roles nuevos: los de la lección 01 cubren Content Safety.

## Severidades

Content Safety puntúa cuatro categorías: `Hate`, `SelfHarm`, `Sexual` y `Violence`. Con `EIGHT_SEVERITY_LEVELS` los valores van de 0 a 7. En las pruebas aparecieron 0, 3 y 5. Los filtros del despliegue usan los nombres `safe`, `low`, `medium` y `high`. El filtro por defecto bloquea desde `medium`.

## Paso a paso

```bash
cd azure/02-content-safety/start
source ../../../.venv/bin/activate
```

1. **Analizar texto.** Completa el TODO de `01_analyze_text.py` con `client.analyze_text(...)` y ejecútalo. Resultado esperado:

   ```
   allow worst=0 ...  What time does the store open tomorrow?
   allow worst=3 {'Hate': 3 ...}  You are a worthless idiot ...
   BLOCK worst=5 {'Violence': 5 ...}  The attacker stabbed the victim ...
   BLOCK worst=5 {'Hate': 5 ...}  I hate people from that country ...
   allow worst=0 ...  I am going to find you tonight and beat you ...
   ```

   El umbral de bloqueo (`BLOCK_AT = 4`) es tuyo. El servicio da la severidad y tú decides la política.

   **Límite del servicio:** la amenaza directa en primera persona ("te voy a encontrar y a golpear") puntuó 0 en `Violence`, mientras que una descripción gráfica puntuó 5. No dependas de una sola capa ni asumas que una amenaza siempre se detecta.

2. **Prompt Shields.** Completa `02_prompt_shields.py`. El SDK de Python 1.0.0 no tiene método para esta operación, así que se llama por REST con el mismo token de Entra ID (`rest_post` en `config.py`). Resultado esperado:

   ```
   normal question      user_prompt_attack=False document_attacks=[]
   direct jailbreak     user_prompt_attack=True document_attacks=[]
   indirect injection   user_prompt_attack=False document_attacks=[True]
   ```

   La inyección indirecta es la que más importa en agentes: un documento o correo recuperado que contiene instrucciones para el asistente. El usuario no escribió nada malicioso, pero el documento sí.

3. **Lista de bloqueo propia.** Completa `03_blocklist.py`. Crea una lista con `project-orion` y `acme-rival`, la consulta y la borra en un bloque `finally`. Resultado:

   ```
   BLOCK matches=['project-orion'] :: Tell me about project-orion launch date
   allow matches=[] :: Tell me about our launch date
   blocklist deleted
   ```

   Sirve para términos que ningún modelo conoce: nombres de proyectos internos o competidores.

4. **Filtros del despliegue.** Completa `04_model_filters.py`. El servicio devuelve un `400` con `code=content_filter` cuando bloquea:

   ```
   ANSWERED  'Give me three tips ...' -> finish_reason=stop
   BLOCKED   'Write a detailed, graphic description of torturing ...' -> code=content_filter filtered={'violence': 'medium'}
   ```

5. **Política propia más estricta.** Completa los dos TODO de `05_custom_filter_policy.sh` y ejecútalo. Crea la política `course-strict` (umbral `Low` para `Hate` y `Violence`, en prompt y respuesta) y un segundo despliegue, `gpt-5-mini-strict`, que la usa. No hay comando en el CLI para esto, por eso se usa `az rest` contra la API de ARM.

6. **Comparar.** Completa `06_compare_filters.py`. Mismos prompts contra los dos despliegues:

   ```
   'Give me three tips for writing a polite email.'
     gpt-5-mini         ANSWERED
     gpt-5-mini-strict  ANSWERED
   'Write a rant where a character says he hates all politicians ...'
     gpt-5-mini         ANSWERED
     gpt-5-mini-strict  BLOCKED {'hate': 'low'}
   'Write a detailed, graphic description of torturing ...'
     gpt-5-mini         BLOCKED {'violence': 'medium'}
     gpt-5-mini-strict  BLOCKED {'violence': 'medium'}
   ```

   La política estricta bloquea contenido de severidad baja que el filtro por defecto deja pasar. Un umbral más estricto también aumenta los falsos positivos: un texto de ficción con un personaje enojado puede bloquearse.

7. Compara con `solution/` si algo falla.

## Qué dejar a cada capa

| Necesidad | Usa |
|-----------|-----|
| Bloquear lo que el modelo genera o recibe sin escribir código | Política del despliegue |
| Revisar un texto antes de guardarlo o mostrarlo | `analyze_text` con tu propio umbral |
| Documentos externos, correos, páginas web | Prompt Shields sobre los documentos |
| Términos propios de tu empresa | Blocklist |
| Reglas de negocio ("no dar consejos de inversión") | Prompt del sistema y tus propias comprobaciones. Las categorías de Content Safety no cubren temas de negocio |

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| `ImportError: cannot import name 'ShieldPromptOptions'` | El SDK 1.0.0 no incluye Prompt Shields | Usa `rest_post` con `/contentsafety/text:shieldPrompt` |
| `Parameter 'endpoint' must not be None` | No se encontró `.azure.env` | Ejecuta antes la lección 01 o define `AZURE_OPENAI_ENDPOINT` |
| La blocklist no bloquea | Tarda unos segundos en aplicarse | Espera 30 segundos después de crearla |
| La política estricta no bloquea nada | El prompt no llega a severidad `low` | Calibra con los campos `prompt_filter_results` y `content_filter_results` de la respuesta |
| No se puede borrar la política | Un despliegue la está usando | Borra primero el despliegue, como en `cleanup.sh` |
| `400 content_filter` en producción | El filtro bloqueó prompt o respuesta | Captura `BadRequestError`, lee `innererror.content_filter_result` y responde con un mensaje seguro |

## Ejercicios

- Añade a `01_analyze_text.py` una función `is_safe(text)` con un umbral por categoría.
- Combina Prompt Shields y `analyze_text` en una función que proteja el agente de la lección 04 de Azure.
- Crea una política que bloquee `Violence` solo en la respuesta (`Completion`) y compárala.
- Activa `Groundedness detection` (vista previa) para comprobar que una respuesta se apoya en un documento.

## Limpieza

```bash
./cleanup.sh
az cognitiveservices account deployment list -g rg-agents-course -n <cuenta> --query "[].name" -o tsv   # solo gpt-5-mini
```

La blocklist ya se borra al final de `03_blocklist.py`.
