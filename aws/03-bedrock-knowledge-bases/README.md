# AWS 03 - Bedrock Knowledge Bases (RAG con S3 Vectors)

[Índice](../../INDEX.md) | [← Anterior](../02-bedrock-prompt-guardrails/README.md) | [Siguiente →](../04-agente-converse-lambda-kb/README.md)

Costo estimado: menos de USD 0.05 para la lección completa. S3 Vectors cobra por almacenamiento y por consulta, sin costo fijo mensual. Con 3 documentos pequeños el costo en reposo es prácticamente cero.
Limpieza: `python cleanup.py`. **Las lecciones 04, 05 y 06 reutilizan esta Knowledge Base**, así que se conserva hasta terminar la 06.

## Objetivo

Crear una Knowledge Base que indexa documentos de S3 en un vector store barato (S3 Vectors) y consultarla de dos formas: solo búsqueda (`Retrieve`) y respuesta con citas (`RetrieveAndGenerate`).

## Arquitectura

```mermaid
flowchart LR
    D[docs/*.md] -->|upload| S3[(S3 docs bucket)]
    S3 -->|ingestion job| KB[Knowledge Base]
    KB -->|chunks| E[Titan Embeddings v2<br/>1024 dim]
    E -->|vectores| V[(S3 Vectors<br/>index docs-index)]
    KB -. assume .-> R[IAM role<br/>course-kb-role]
    U[Tu código] -->|Retrieve| KB
    U -->|RetrieveAndGenerate| KB
    KB -->|contexto| G[Nova Lite]
```

## Flujo de una consulta RAG

```mermaid
sequenceDiagram
    participant U as Usuario
    participant KB as Knowledge Base
    participant V as S3 Vectors
    participant M as Nova Lite
    U->>KB: pregunta
    KB->>KB: embedding de la pregunta
    KB->>V: búsqueda por similitud (coseno)
    V-->>KB: mejores chunks
    KB->>M: pregunta + chunks como contexto
    M-->>KB: respuesta
    KB-->>U: respuesta + citas (archivo de S3)
```

## Orden de creación y destrucción

```mermaid
flowchart TB
    subgraph Crear
        direction LR
        c1[S3 + documentos] --> c2[Vector bucket + índice] --> c3[Rol IAM] --> c4[Knowledge Base] --> c5[Data source + ingesta]
    end
    subgraph Destruir
        direction LR
        d1[Data source] --> d2[Knowledge Base] --> d3[Índice y vector bucket] --> d4[S3 docs] --> d5[Rol IAM]
    end
    Crear --> Destruir
```

## Prerrequisitos

- Lecciones 01 y 02 completadas.
- Acceso a `amazon.titan-embed-text-v2:0` (se comprueba en el paso 1).
- Permisos IAM para S3, `s3vectors:*`, `bedrock:*` y `iam:CreateRole`, `iam:PutRolePolicy`, `iam:DeleteRole`, `iam:DeleteRolePolicy`.
- boto3 1.40 o superior (S3 Vectors y el tipo de almacenamiento `S3_VECTORS`).

## Paso a paso

```bash
cd aws/03-bedrock-knowledge-bases/start
source ../../../.venv/bin/activate
```

1. **Comprobar embeddings.** Debe devolver 1024.

   ```bash
   python -c "import boto3,json;r=boto3.client('bedrock-runtime',region_name='us-east-1');print(len(json.loads(r.invoke_model(modelId='amazon.titan-embed-text-v2:0',body=json.dumps({'inputText':'hi','dimensions':1024}))['body'].read())['embedding']))"
   ```

2. **Almacenamiento.** Completa los dos TODO de `01_create_storage.py` y ejecútalo.
   Crea el bucket de documentos (con acceso público bloqueado), sube los 3 archivos de `docs/`, crea el vector bucket y el índice.
   La dimensión del índice (1024) debe coincidir con la del modelo de embeddings.

3. **Rol IAM.** Completa `02_create_role.py`. El rol confía solo en `bedrock.amazonaws.com` desde tu cuenta y solo permite lo necesario: invocar el modelo de embeddings, leer el bucket de documentos y usar el índice de vectores.

4. **Knowledge Base.** Completa los dos TODO de `03_create_kb.py`. Resultado esperado:

   ```
   ingestion: COMPLETE {... 'numberOfNewDocumentsIndexed': 3 ... 'numberOfDocumentsFailed': 0 ...}
   ```

5. **Retrieve.** Completa `04_retrieve.py`. Cada pregunta devuelve 2 chunks con su `score` y el archivo de origen. La pregunta de vacaciones debe traer `vacation-policy.md` primero.

6. **RAG.** Completa `05_rag.py`. Resultado esperado: una respuesta con "3 days per week" y "80 USD", seguida de la fuente `remote-work.md`.

7. Compara con `solution/` si algo falla.

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| `AccessDeniedException` al crear la KB | El rol no se propagó | Espera 10 segundos y repite el paso 4 |
| `dimension` no coincide | Índice con otra dimensión | Usa 1024 en el índice y en el modelo |
| Ingesta `FAILED` | El rol no puede leer S3 o usar el índice | Revisa la política en `02_create_role.py` |
| KB en `DELETE_UNSUCCESSFUL` | El data source se creó con la política `DELETE` y el índice ya no existía | Crea el data source con `dataDeletionPolicy="RETAIN"`. `cleanup.py` lo cambia y espera a cada borrado |
| `ConflictException` al crear el bucket | Nombre ya usado | Los nombres incluyen tu Account ID. Ejecuta `cleanup.py` y repite |

## Ejercicios

- Agrega un cuarto documento, sube el archivo y ejecuta otra ingesta con `start_ingestion_job`.
- Cambia `numberOfResults` a 5 y observa cómo bajan los scores.
- Haz una pregunta que no esté en los documentos y mira cómo responde el modelo.

## Limpieza

Hazlo al terminar la lección 06, que usa esta Knowledge Base.

```bash
python cleanup.py
aws bedrock-agent list-knowledge-bases --query "knowledgeBaseSummaries[].name"
aws s3vectors list-vector-buckets --query "vectorBuckets[].vectorBucketName"
aws s3 ls | grep course-kb
```

Las tres comprobaciones deben salir vacías.
