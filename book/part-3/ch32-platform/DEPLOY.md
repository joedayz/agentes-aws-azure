# Despliegue de la plataforma

Los dos despliegues son de laboratorio: crean recursos de pago por uso, ejecutan los escenarios y se destruyen. `CHAOS=1` habilita la inyección de fallos de los escenarios 6 y 7, y **debe ser `0` fuera del laboratorio**.

## AWS (Terraform)

Requisitos: AWS CLI con credenciales, Terraform 1.6 o posterior, acceso a Nova Lite, Nova Micro y Titan Text Embeddings v2 en us-east-1.

```bash
cd book/part-3/ch32-platform/deploy/aws
./run_lab.sh          # build.py -> terraform apply -> lab.py --target aws -> terraform destroy (trap)
```

| Recurso | Para qué |
|---|---|
| Lambda `joedayz-platform-<sufijo>` (arm64, Python 3.12, 512 MB, 120 s) | La plataforma |
| Function URL con autorización `AWS_IAM` | Entrada; sin acceso público |
| Lambda `...-carrier` (128 MB) | La API del transportista; concurrencia reservada 0 = caída |
| 5 tablas DynamoDB `PAY_PER_REQUEST` | Diario, aprobaciones, pagos, auditoría, sesiones |
| SSM SecureString | La clave que firma los tokens de usuario |
| Roles IAM | Logs propios, las 5 tablas, invocar Nova y Titan, leer el parámetro, invocar al transportista |
| CloudWatch Logs, 1 día de retención | Un JSON por span |

`build.py` empaqueta `agentlab`, `app` y los datos con dependencias para Linux arm64, y precalcula los embeddings del manual para que un arranque en frío no llame a Titan por cada fragmento.

## Azure (Bicep + CLI)

Requisitos: Azure CLI con sesión iniciada, Azure Functions Core Tools 4, cuota de gpt-5-mini (GlobalStandard) y text-embedding-3-small (Standard) en eastus2.

```bash
cd book/part-3/ch32-platform/deploy/azure
./deploy.sh                                   # main.bicep -> calibrate.py -> Function App + roles.bicep -> publish
cd ../.. && python lab.py --target azure
az group delete -n rg-joedayz-platform --yes
az keyvault purge -n <vault> -l eastus2        # Key Vault queda con borrado temporal
```

| Recurso | Para qué |
|---|---|
| Foundry (AIServices, `disableLocalAuth`) con gpt-5-mini y text-embedding-3-small | Modelos; solo Entra ID |
| Cosmos DB NoSQL serverless (`disableLocalAuth`), 5 contenedores | Estado; solo Entra ID |
| Key Vault (RBAC) | La clave de los tokens; la Function App la lee con una referencia de Key Vault |
| Function App Flex Consumption (Python 3.12, 512 MB, identidad del sistema) | La plataforma y la ruta del transportista |
| `roles.bicep` | La identidad de la función: OpenAI User, Cosmos DB Data Contributor (solo la base `platform`), Key Vault Secrets User |
| Application Insights + Log Analytics | Spans con el exportador de Azure Monitor |

`calibrate.py` calcula el umbral de abstención del modelo de embeddings de Azure con las preguntas del capítulo 4 (0.375 frente a 0.230 de Titan) y precalcula los embeddings del manual.

## Diferencias operativas que encontraron los escenarios

| Situación | AWS | Azure |
|---|---|---|
| Después de una caída del proceso | Lambda atiende la siguiente petición con un entorno nuevo | El host reinicia el proceso de Python, y las peticiones de ese intervalo reciben 500 |
| Cambio de configuración | Cambiar la concurrencia es inmediato | Cambiar un ajuste de la aplicación reinicia las instancias poco a poco; algunas peticiones se pierden sin respuesta y otras llegan a instancias con la configuración anterior |
| Respuesta del cliente | Reintenta los 5xx con el mismo `run_id` | Reintenta los 5xx y los tiempos agotados con el mismo `run_id`, y espera 10 respuestas seguidas en el estado nuevo antes de dar por aplicada una caída |

Los reintentos son seguros porque el turno es durable: repetir un `run_id` reproduce los pasos ya registrados y no repite los efectos.
