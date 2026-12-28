# Azure 08 - Observabilidad, evaluaciones e IaC (Bicep)

[Índice](../../INDEX.md) | [← Anterior](../07-multi-agente/README.md) | [Siguiente →](../../capstone/README.md)

Costo estimado: menos de USD 0.10. Application Insights y Log Analytics incluyen 5 GB de ingesta gratis al mes, y esta lección envía unos pocos KB. El modelo cobra por tokens.
Limpieza: `./cleanup.sh` borra el grupo `rg-agents-course-iac` y purga la cuenta. Ninguna lección posterior lo usa.

## Objetivo

Las mismas tres prácticas de la lección AWS 08, ahora en Azure:

1. **IaC:** desplegar Foundry, el proyecto, el modelo, Application Insights y los roles con un solo archivo Bicep.
2. **Observabilidad:** enviar las trazas de Agent Framework a Application Insights con OpenTelemetry y consultarlas con KQL.
3. **Evaluaciones:** un conjunto de casos con comprobaciones explícitas y un juez LLM, con un código de salida que bloquea un despliegue.

```mermaid
flowchart LR
    B[01 Bicep<br/>what-if + deploy] --> R[Agente en<br/>rg-agents-course-iac]
    R --> T[02 Trazas OTel]
    T --> AI[(Application Insights)]
    AI --> Q[03 Consulta KQL]
    DEV[Cambio de prompt<br/>modelo o herramientas] --> E[04 Evaluación]
    E -->|tasa >= 80%| B
    E -->|tasa < 80%, exit 1| STOP[Se bloquea]
```

## Arquitectura desplegada con Bicep

```mermaid
flowchart LR
    subgraph RG[rg-agents-course-iac]
        A[Cuenta Foundry<br/>AIServices S0<br/>disableLocalAuth] --> P[Proyecto<br/>support-agents]
        A --> M[Despliegue gpt-5-mini<br/>GlobalStandard 50K TPM]
        LW[(Log Analytics<br/>30 días)] --- AI[Application Insights]
        RA[Roles: Foundry User<br/>+ OpenAI User] -.-> A
    end
    U[Tu código] -->|Entra ID| P
    U -->|OTLP / Azure Monitor| AI
```

| Recurso Bicep | Detalle |
|---------------|---------|
| `account` | `disableLocalAuth: true`: las claves de API quedan desactivadas y solo funciona Entra ID |
| `project` | Identidad administrada, igual que el proyecto de la lección 01 |
| `model` | `dependsOn: [project]`: la cuenta acepta una escritura a la vez |
| `roleAssignments` | Bucle sobre los dos roles de datos, con alcance solo a la cuenta. `guid()` hace el nombre determinista e idempotente |
| `logs` e `insights` | Application Insights basado en el workspace del mismo grupo |

## Qué contiene una traza

```mermaid
flowchart TB
    S[support-request<br/>span propio, 7.2 s] --> IA[invoke_agent support-agent<br/>360 tokens in, 125 out]
    IA --> C1[chat gpt-5-mini<br/>4.8 s, 145 in, 51 out]
    C1 --> H1[POST .../openai/v1/responses]
    IA --> T[execute_tool lookup_order<br/>1 ms]
    IA --> C2[chat gpt-5-mini<br/>2.4 s, 215 in, 74 out]
    C2 --> H2[POST .../openai/v1/responses]
```

Son valores reales de la prueba. La herramienta tardó 1 ms: casi todo el tiempo fue el modelo. Los spans del modelo guardan modelo, tokens (incluidos los de razonamiento) y motivo de fin. Con `enable_sensitive_data=False` no guardan el texto del prompt ni de la respuesta, como se comprobó listando sus atributos.

## Prerrequisitos

- Azure CLI con Bicep actualizado (`az bicep upgrade`). Con una versión antigua aparece el aviso `BCP081 ... does not have types available` y Bicep no valida las propiedades.
- Extensión `application-insights` (`az extension add --name application-insights`).
- Cuota de `gpt-5-mini`: el despliegue usa 50K TPM además de los de la lección 01.
- `pip install azure-monitor-opentelemetry` (ya en `requirements.txt`).

## Paso a paso

```bash
cd azure/08-observabilidad-evals-iac/start
source ../../../.venv/bin/activate
```

1. **Bicep.** Completa los tres TODO de `infra/main.bicep` (cuenta, proyecto y modelo) y comprueba que compila:

   ```bash
   az bicep build --file infra/main.bicep --stdout > /dev/null && echo ok
   ```

2. **Desplegar.** Completa el TODO de `01_deploy.sh` y ejecútalo. Primero muestra el `what-if` con lo que se va a crear, y después despliega:

   ```
   Changes that the deployment will make:
     Create  Microsoft.CognitiveServices/accounts/aic<x>
     Create  Microsoft.CognitiveServices/accounts/aic<x>/deployments/gpt-5-mini
     Create  Microsoft.CognitiveServices/accounts/aic<x>/projects/support-agents
     ...
   Ready: https://aic<x>.services.ai.azure.com/api/projects/support-agents
   ```

   Bicep es declarativo: si lo vuelves a ejecutar, Azure compara el estado actual con el archivo y solo aplica las diferencias.

3. **Trazas.** Completa el TODO de `02_tracing.py` y ejecútalo. Resultado:

   ```
   trace 7e2bea54...  tools=['lookup_order']   Where is order 1001?
   trace eac250a4...  tools=['lookup_policy']  How many vacation days do I have?
   trace 15c64d1d...  tools=['lookup_order']   Where is order 1002?
   ```

   El script configura Azure Monitor y activa la instrumentación de Agent Framework. Cada pregunta abre un span propio, `support-request`, que agrupa todo en una traza. Al final apaga los proveedores de OpenTelemetry para enviar lo pendiente.

4. **Consultar con KQL.** Espera de 2 a 5 minutos, completa el TODO de `03_query_traces.py` y ejecútalo:

   ```
   question                            latency model    in   out  tools
   Where is order 1001?                 5574ms     2   360    71  ["lookup_order"]
   How many vacation days do I ha       4119ms     2   450   304  ["lookup_policy"]
   ```

   La misma consulta se puede pegar en el portal (Application Insights, Logs). También puedes abrir una traza en Transaction search con el identificador que imprimió el paso 3.

5. **Evaluar.** Completa los dos TODO de `04_eval_agent.py`:

   ```bash
   python 04_eval_agent.py; echo "exit=$?"                  # pass rate: 100% (6/6), exit=0
   BREAK_AGENT=1 python 04_eval_agent.py; echo "exit=$?"    # pass rate: 17% (1/6), exit=1
   ```

   Los casos corren en paralelo con `asyncio.gather`.

6. Compara con `solution/` si algo falla.

## Lo que enseñó la evaluación

- **El juez necesita los resultados de las herramientas.** En la primera versión el juez solo veía la pregunta y la respuesta. Puso un 1 a "30 días de vacaciones" por considerarlo "inventado", y el agente sano sacó 17%. Con los resultados de las herramientas en el prompt del juez, el agente sano saca 100%.
- **El juez solo no basta.** Con `BREAK_AGENT=1` el juez dio de 3 a 5 a respuestas tipo "no tengo acceso a esa información" porque son honestas. Las detectaron las comprobaciones de herramientas y datos.
- **Revisa tus casos.** El caso `unknown-order` exigía la palabra "not" y el modelo escribió "wasn't found". El caso fallaba por cómo estaba escrito, no por el agente.

## Comparación con AWS 08

| | AWS 08 | Azure 08 |
|---|---|---|
| IaC | Terraform | Bicep (`what-if` antes de desplegar) |
| Métricas del modelo | `AWS/Bedrock` automáticas + métricas propias | Atributos `gen_ai.*` de cada span |
| Trazas | `agentcore traces` (lección 06) | OpenTelemetry a Application Insights |
| Consulta | CloudWatch | KQL |
| Texto de los prompts | Lo guardan los logs de invocación de Bedrock si los activas | No se guarda con `enable_sensitive_data=False` |

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| `RequestConflict: Another operation is in progress` | Proyecto y modelo se crearon en paralelo | `dependsOn: [project]` en el modelo |
| `BCP081 ... does not have types available` | Bicep anterior a la versión de la API | `az bicep upgrade` |
| `RuntimeError: can't create new thread at interpreter shutdown` | Exportadores de OpenTelemetry vaciándose al cerrar | Apaga los proveedores al final, `disable_logging=True` y quita los manejadores de logging de OpenTelemetry |
| `03_query_traces.py` sin filas | La ingesta tarda | Espera de 2 a 5 minutos |
| La tabla de `what-if` sale sin tipo de cambio | El `sed` de macOS no entiende `\t` | Usa `awk -F'\t'` como en el script |
| El agente sano suspende la evaluación | El juez no ve los resultados de las herramientas | Pásaselos en el prompt |

## Ejercicios

- Añade a `main.bicep` una alerta de Azure Monitor sobre la latencia de los spans `chat`.
- Escribe el mismo despliegue en Terraform con el proveedor `azurerm` y compara con la lección AWS 08.
- Activa `enable_sensitive_data=True` en una prueba y busca el texto de los prompts en los spans. Después piensa qué política de retención necesitarías.
- Ejecuta `04_eval_agent.py` en GitHub Actions con identidad federada.

## Limpieza

```bash
./cleanup.sh
az group exists -n rg-agents-course-iac                               # false
az cognitiveservices account list-deleted --query "[].name" -o tsv    # sin la cuenta aic<x>
```
