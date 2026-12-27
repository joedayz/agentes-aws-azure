# AWS 08 - Observabilidad, evaluaciones e IaC (Terraform)

[Índice](../../INDEX.md) | [← Anterior](../07-multi-agente/README.md) | [Siguiente →](../../azure/01-azure-openai-foundry/README.md)

Costo estimado: menos de USD 0.05. Nova Lite para las pruebas, cuatro métricas personalizadas de CloudWatch (unos USD 0.30 por métrica y mes si las dejas activas) y un dashboard (los 3 primeros son gratis).
Limpieza: `terraform destroy`. Las evaluaciones y las métricas no crean recursos.

## Objetivo

Tres prácticas que separan una demo de un agente en producción:

1. **Evaluar** el agente con un conjunto de casos que se ejecuta antes de cada cambio.
2. **Observar** latencia, tokens y llamadas a herramientas en CloudWatch.
3. **Desplegar con código** (Terraform) la Lambda, el dashboard y la alarma, para poder repetirlos y destruirlos.

```mermaid
flowchart LR
    DEV[Cambio en prompt, modelo o herramientas] --> EV[01 Evaluación<br/>casos + juez LLM]
    EV -->|tasa >= 80%| TF[03 Terraform apply]
    EV -->|tasa < 80%<br/>exit code 1| STOP[Se bloquea el cambio]
    TF --> RUN[Agente en ejecución]
    RUN --> MET[02 Métricas<br/>CloudWatch]
    MET --> DASH[Dashboard + alarma]
    DASH -->|alarma| DEV
```

## Arquitectura

```mermaid
flowchart LR
    A[Agente Strands] -->|Converse| B[Bedrock]
    A -->|put_metric_data| CW[(CloudWatch<br/>namespace CourseAgents)]
    B -->|métricas automáticas| BM[(AWS/Bedrock<br/>tokens, latencia)]
    B -.opcional.-> LG[(Logs de invocación<br/>en CloudWatch Logs)]
    L[Lambda tools] --> LM[(AWS/Lambda)]
    CW --> D[Dashboard]
    BM --> D
    LM --> D
    CW --> AL[Alarma OutputTokens por hora]
    TF[Terraform] -. crea .-> L
    TF -.-> D
    TF -.-> AL
    TF -.-> LG
```

## Qué mide cada fuente

| Fuente | Cómo se obtiene | Qué ofrece |
|--------|-----------------|-----------|
| `AWS/Bedrock` | Automática, sin configurar | Tokens de entrada y salida, invocaciones y latencia por `ModelId`. No distingue qué agente llamó |
| `CourseAgents` | `02_publish_metrics.py` con `put_metric_data` | Métricas por agente: latencia de extremo a extremo, tokens, llamadas a herramientas |
| `AWS/Lambda` | Automática | Invocaciones y errores de las herramientas |
| Logs de invocación | Opcional, con Terraform | Registro de cada llamada al modelo. **Puede guardar el texto del prompt** |

Para trazas completas paso a paso, AgentCore ofrece `agentcore traces` y `agentcore logs` (lección 06).

## Prerrequisitos

- Lección 05 completada (Strands instalado) y Terraform 1.9 o superior.
- Permisos IAM para CloudWatch, Lambda e IAM. Para el logging opcional también `bedrock:PutModelInvocationLoggingConfiguration`.

## Paso a paso

```bash
cd aws/08-observabilidad-evals-iac/start
source ../../../.venv/bin/activate
```

### Parte 1: evaluaciones

1. Lee `dataset.json`: seis casos con la pregunta, las herramientas que debe usar y los textos que debe contener la respuesta. Uno es una pregunta fuera de alcance que no debe usar herramientas.

2. En `01_eval_agent.py` completa dos TODO: la comprobación de herramientas y datos, y la llamada al juez con `structured_output_model=Judgement`. Ejecuta:

   ```bash
   python 01_eval_agent.py; echo "exit=$?"
   ```

   Resultado esperado con el agente sano:

   ```
   PASS order-status     tools=ok facts=ok judge=5 (...)
   ...
   pass rate: 100% (6/6), threshold 80%
   exit=0
   ```

3. Simula una mala versión (herramientas sin registrar):

   ```bash
   BREAK_AGENT=1 python 01_eval_agent.py; echo "exit=$?"
   ```

   Resultado esperado: `pass rate: 17% (1/6)` y `exit=1`. En una canalización de CI, ese código de salida detiene el despliegue.

   Observa que el juez LLM dio 4 de 5 a respuestas del tipo "no tengo esa información". Solo con el juez no se habría detectado la regresión. Las comprobaciones explícitas de herramientas y datos son necesarias.

### Parte 2: métricas

4. Completa el TODO de `02_publish_metrics.py` y ejecútalo. Publica `LatencyMs`, `InputTokens`, `OutputTokens` y `ToolCalls` de tres preguntas.

   ```bash
   aws cloudwatch list-metrics --namespace CourseAgents --query "Metrics[].MetricName"
   ```

### Parte 3: Terraform

5. Completa `terraform/main.tf`: la alarma y el dashboard. Los demás archivos ya están. Mira la estructura:

   | Archivo | Contenido |
   |---------|-----------|
   | `versions.tf` | Versiones de Terraform y proveedores, región y etiquetas por defecto |
   | `variables.tf` | Región, prefijo, umbral de la alarma, modelo y el interruptor del logging |
   | `main.tf` | Lambda, rol, grupo de logs, logging opcional, alarma y dashboard |
   | `outputs.tf` | Nombre de la Lambda, URL del dashboard y nombre de la alarma |

6. Inicializa, revisa el plan y aplica:

   ```bash
   cd terraform
   terraform init
   terraform plan -out=tfplan
   terraform apply tfplan
   ```

   Resultado esperado: `Apply complete! Resources: 6 added` (la Lambda, su rol y política, el grupo de logs, el dashboard y la alarma) y la URL del dashboard. Con el logging opcional activado son 10.

7. Prueba la Lambda y genera datos para el dashboard:

   ```bash
   aws lambda invoke --function-name course-agent-tf-tools --cli-binary-format raw-in-base64-out \
     --payload '{"tool":"get_order_status","input":{"order_id":"1001"}}' /dev/stdout
   cd .. && python 02_publish_metrics.py
   ```

   Abre la URL del dashboard. Las métricas de `CourseAgents` y `AWS/Bedrock` aparecen en uno a tres minutos.

### Parte 4: logs de invocación (opcional)

8. Actívalos y consulta los registros:

   ```bash
   cd terraform && terraform apply -var enable_invocation_logging=true
   cd .. && python 03_read_invocation_logs.py
   ```

   Los registros tardan unos minutos en aparecer. Resultado esperado: una línea por llamada con modelo, operación y tokens.

   Cuidado con la privacidad. En esta prueba las llamadas `Converse` guardaron el texto del prompt (`prompt_text_stored: True`) y las `ConverseStream` que usa Strands no guardaron el cuerpo. No dependas de esa diferencia: trata el logging como si guardara prompts y respuestas. Además es una configuración única por cuenta y región: reemplaza la que exista.

9. Compara con `solution/` si algo falla.

## Buenas prácticas

- Corre las evaluaciones en cada cambio de prompt, modelo o herramientas, y usa su código de salida en CI.
- Combina comprobaciones explícitas (herramientas, datos) con un juez LLM. Cada una detecta fallos distintos.
- Pon un límite de gasto: la alarma de tokens y, a nivel de cuenta, AWS Budgets.
- Define todo en Terraform y destruye al terminar. El estado local (`terraform.tfstate`) no se sube al repositorio.
- No guardes prompts de usuarios en logs sin una razón y una política de retención.

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| `filter_log_events` devuelve lista vacía con datos presentes | Una sola llamada puede devolver una página vacía | Usa el paginador, como en `03_read_invocation_logs.py` |
| Los logs de invocación no aparecen | Entrega con retraso de unos minutos | Espera y repite |
| Con `text_data_delivery_enabled = false` no hay registros de texto | Bedrock registra por tipo de dato | Actívalo, sabiendo que guarda texto |
| `terraform validate` falla en `outputs.tf` | Faltan el dashboard o la alarma del `start` | Completa los TODO |
| Dashboard vacío | Las métricas tardan en llegar | Genera tráfico y espera unos minutos |
| El juez da notas altas a todo | Un juez LLM es indulgente con respuestas educadas | Añade comprobaciones explícitas, como en el paso 3 |

## Ejercicios

- Agrega un caso al dataset que el agente falle hoy y corrígelo con el prompt.
- Cambia el umbral de la alarma a `100` y dispárala con `02_publish_metrics.py`.
- Añade una acción de alarma con un tema SNS y un correo.
- Mueve el estado de Terraform a un bucket S3 con bloqueo.
- Implementa la misma evaluación contra el agente de AgentCore de la lección 06.

## Limpieza

```bash
cd terraform
terraform destroy          # añade -var enable_invocation_logging=true si lo activaste
```

Verifica:

```bash
aws bedrock get-model-invocation-logging-configuration     # debe estar vacío
aws lambda list-functions --query "Functions[?starts_with(FunctionName,'course-')].FunctionName"
aws cloudwatch list-dashboards --dashboard-name-prefix course
aws cloudwatch describe-alarms --alarm-name-prefix course --query "MetricAlarms[].AlarmName"
```

Las métricas de `CourseAgents` no se pueden borrar. Caducan solas, y sin datos nuevos no generan cargo.
