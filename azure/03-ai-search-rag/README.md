# Azure 03 - Azure AI Search y RAG

[Índice](../../INDEX.md) | [← Anterior](../02-content-safety/README.md) | [Siguiente →](../04-foundry-agent-service/README.md)

Costo estimado: USD 0 con el nivel Free de AI Search. Los embeddings y las respuestas cuestan centavos por tokens. Si ya tienes un servicio Free en la suscripción, usa `SKU=basic` (unos USD 75 al mes, cerca de USD 0.10 por hora) y destrúyelo el mismo día.
Limpieza: `./cleanup.sh` borra el servicio de búsqueda y el despliegue de embeddings. **La lección 04 puede reutilizar este índice**, así que se conserva hasta terminarla. El nivel Free no cobra en reposo.

## Objetivo

Construir RAG con Azure AI Search: indexar documentos con vectores, comparar cuatro modos de búsqueda y responder con citas usando `gpt-5-mini`.

## Arquitectura

```mermaid
flowchart LR
    D[docs/*.md<br/>6 documentos] -->|trozos| C[chunk]
    C -->|texto| E[text-embedding-3-small<br/>1536 dim]
    E -->|vectores| I[(Índice handbook<br/>AI Search)]
    C -->|texto| I
    Q[Pregunta] --> H[Búsqueda híbrida<br/>palabras + vectores]
    H --> I
    I -->|mejores trozos| RR[Reranker semántico]
    RR -->|contexto numerado| M[gpt-5-mini]
    M -->|respuesta con citas| U[Usuario]
    subgraph Foundry[Recurso Foundry lección 01]
        E
        M
    end
```

## Los cuatro modos de búsqueda

```mermaid
flowchart TB
    Q[Pregunta]
    Q --> K[Palabras clave<br/>BM25]
    Q --> V[Vectorial<br/>similitud coseno]
    K --> RRF[Híbrida<br/>fusión RRF]
    V --> RRF
    RRF --> S[Híbrida + semántica<br/>reranker de Microsoft]
```

| Modo | Fortaleza | Debilidad |
|------|-----------|-----------|
| Palabras clave (BM25) | Términos exactos, códigos, nombres | No entiende sinónimos: "holidays" no encuentra "vacation" |
| Vectorial | Significado y sinónimos | Puede subir un tema cercano pero equivocado |
| Híbrida | Combina ambas con fusión RRF | Con pocos documentos las puntuaciones quedan casi empatadas |
| Híbrida + semántica | Un modelo reordena los mejores resultados por relevancia | Cuesta más y tiene cuota |

Las puntuaciones de cada modo no se comparan entre sí: BM25 usa su propia escala, la vectorial va de 0 a 1, la híbrida (RRF) da valores cercanos a 0.03 y el reranker usa de 0 a 4.

## Pipeline de ingesta y consulta

```mermaid
sequenceDiagram
    participant S as Scripts
    participant O as Embeddings (Foundry)
    participant A as AI Search
    participant M as gpt-5-mini
    Note over S,A: Ingesta (una vez)
    S->>A: crear índice (campos + HNSW + configuración semántica)
    S->>O: embeddings de todos los trozos
    S->>A: upload_documents(trozos + vectores)
    Note over S,M: Consulta
    S->>O: embedding de la pregunta
    S->>A: búsqueda híbrida + reranker
    A-->>S: 3 trozos
    S->>M: "Responde SOLO con estas fuentes" + trozos
    M-->>S: respuesta con [1], [2]
```

## Prerrequisitos

- Lección 01 completada (`.azure.env`).
- Cuota de `text-embedding-3-small` (la suscripción tenía 1000 en `GlobalStandard`).
- Paquete `azure-search-documents` (ya en `requirements.txt`).

## Paso a paso

```bash
cd azure/03-ai-search-rag/start
source ../../../.venv/bin/activate
```

1. **Crear servicio, embeddings y roles.** Completa los tres TODO de `01_create_search.sh` y ejecútalo:

   ```bash
   ./01_create_search.sh
   ```

   Resultado: `Ready: https://agentscoursesearch<hex>.search.windows.net (free, Central US).`
   - El servicio se crea con `--disable-local-auth true`: solo acepta Entra ID, sin claves de API.
   - La capacidad del nivel Free varía. En la prueba `eastus2` no tenía capacidad y el script avanza por una lista de regiones hasta que una funciona (en este caso `centralus`). La búsqueda puede estar en otra región que Foundry.
   - Los roles son `Search Service Contributor` (administrar índices) y `Search Index Data Contributor` (leer y escribir documentos). Pueden tardar unos minutos en aplicarse.

2. **Índice.** Completa los dos TODO de `02_create_index.py` (campos y configuración vectorial y semántica) y ejecútalo: `index 'handbook' ready with 5 fields`.

   El campo `content_vector` debe tener la misma dimensión que el modelo (1536). El índice también define un **vectorizador** que apunta al despliegue de embeddings: permite que el propio servicio convierta en vector una consulta de texto. Lo necesita el agente de la lección 04. Usa la identidad administrada del servicio de búsqueda, que recibe su rol en `00_setup.sh` de la lección 04. En esta lección los vectores se calculan en tu código, así que el vectorizador no interviene todavía.

3. **Cargar documentos.** Completa los dos TODO de `03_upload_docs.py`: embeddings de todos los trozos en una sola llamada y `upload_documents`. Resultado: `uploaded 6 chunks from 6 documents`.

4. **Comparar los modos.** Completa el TODO de `04_search_modes.py`. Resultado de la prueba:

   ```
   How many holidays am I entitled to annually?
     keyword            Equipment policy (0.09) | Remote work policy (0.09) | Vacation policy (0.09)
     vector             Vacation policy (0.61) | ...
     hybrid             Equipment policy (0.03) | Vacation policy (0.03) | ...
     hybrid+semantic    Vacation policy (1.92) | ...
   reimbursement for dinner when on a business trip
     keyword            Remote work policy (3.97) | ...
     vector             Travel and expenses (0.70) | ...
     hybrid             Remote work policy (0.03) | Travel and expenses (0.03) | ...
     hybrid+semantic    Travel and expenses (2.61) | ...
   ```

   Lo que enseña: en estas dos preguntas ni la búsqueda por palabras ni la híbrida sin reranker acertaron en primer lugar. Solo la híbrida con reranker semántico acertó en las dos. Con un corpus tan pequeño, la fusión híbrida casi empata. No asumas que híbrida es siempre mejor.

   El último bloque aplica un filtro `category eq 'expenses'`: los filtros se combinan con la búsqueda y reducen el espacio antes de ordenar.

5. **RAG con citas.** Completa el TODO de `05_rag.py`. Resultado esperado:

   ```
   Q: How many days a week can I work from home and is internet paid?
   A: You can work from home up to 3 days per week ... USD 80/month ... [1]
   Q: What is the CEO's salary?
   A: I do not know — the provided sources do not include ...
   ```

   La instrucción "responde SOLO con las fuentes numeradas" evita que el modelo invente datos cuando la respuesta no está en los documentos. Las fuentes mostradas son los trozos recuperados, no lo que el modelo realmente citó.

6. Compara con `solution/` si algo falla.

## Decisiones de diseño

- **Seguridad:** autenticación solo con Entra ID y roles de datos mínimos. No hay claves en el código.
- **Campo `url`:** cada trozo guarda un enlace a su documento para que los agentes puedan citarlo.
- **Trozos:** se parte por frases hasta 400 caracteres. Con documentos reales usa trozos de 500 a 1000 tokens con solapamiento, o la habilidad de división del indexador.
- **Modo push:** el código sube los documentos. En producción lo habitual es un indexador sobre Blob Storage con vectorización integrada, que mantiene el índice sincronizado. Es el primer ejercicio.

## Errores frecuentes

| Error | Causa | Solución |
|-------|-------|----------|
| `InsufficientResourcesAvailable` al crear el servicio | La región no tiene capacidad del nivel Free | Prueba otra región. El script ya lo hace |
| Solo se permite un servicio Free por suscripción | Ya existe uno | Usa `SKU=basic ./01_create_search.sh` y destrúyelo el mismo día |
| `403 Forbidden` al crear el índice | Los roles aún no se propagaron, o falta `Search Service Contributor` | Espera unos minutos y repite |
| `403` al subir documentos | Falta `Search Index Data Contributor` | Asigna el rol |
| Error de dimensión del vector | El índice y el modelo difieren | Usa 1536 en ambos |
| `SEARCH_ENDPOINT is not set` | Falta `.search.env` | Ejecuta `01_create_search.sh` |

## Ejercicios

- Añade un documento nuevo, vuelve a ejecutar `03_upload_docs.py` y pregunta por él.
- Crea un contenedor de Blob Storage y un indexador con vectorización integrada, con identidad administrada.
- Pregunta con un filtro por `category` desde `retrieve()`.
- Mide el efecto de `k_nearest_neighbors` y `top` en la calidad de las respuestas.
- Compara los trozos de 200, 400 y 1000 caracteres con las mismas preguntas.

## Limpieza

Al terminar la lección 04:

```bash
./cleanup.sh
az search service list -g rg-agents-course --query "[].name" -o tsv                                   # vacío
az cognitiveservices account deployment list -g rg-agents-course -n <cuenta> --query "[].name" -o tsv  # solo gpt-5-mini
```
