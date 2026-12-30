# Curso: Agentes de IA en AWS y Azure (de 0 a master)

Ver el [índice del curso](INDEX.md) y el libro [Agentic AI Engineering](book/README.md), que organiza el curso como Parte II y añade los fundamentos de ingeniería (Parte I) y la ingeniería de producción (Parte III).

Curso práctico para construir agentes de IA con los servicios de AWS y Azure.
Las instrucciones están en español. El código, los comentarios y los nombres de recursos están en inglés.

## Estructura de cada lección

```
NN-tema/
├── README.md     # Paso a paso, costo estimado y limpieza
├── start/        # Esqueleto con TODOs para completar
└── solution/     # Código funcionando
```

Cada lección que crea recursos en la nube incluye `cleanup.sh` en `solution/`. Se ejecuta al terminar la lección, salvo que el README indique que la siguiente lección reutiliza los recursos.

## Ruta

| # | AWS | Azure |
|---|-----|-------|
| 00 | `00-fundamentos` (común, sin nube) | |
| 01 | Bedrock: modelos y Converse API | Azure OpenAI en AI Foundry |
| 02 | Bedrock: prompts y Guardrails | Content Safety |
| 03 | Bedrock Knowledge Bases (RAG, S3 Vectors) | AI Search (RAG) |
| 04 | Agente con Converse + Lambda + Knowledge Base | Foundry Agent Service |
| 05 | Strands Agents SDK | Microsoft Agent Framework |
| 06 | AgentCore (Runtime, Memory, Gateway, Identity) | Functions y Logic Apps como tools |
| 07 | Multi-agente | Multi-agente |
| 08 | Observabilidad, evals e IaC (Terraform) | Observabilidad, evals e IaC (Bicep/Terraform) |
| Final | `capstone`: el mismo agente en AWS (Terraform + Strands) y Azure (Bicep + Agent Framework) | |

## Mapa del curso

```mermaid
flowchart LR
    F[00 Fundamentos] --> A1
    F --> Z1
    subgraph AWS
        A1[01 Modelos] --> A2[02 Guardrails] --> A3[03 RAG] --> A4[04 Agente Converse] --> A5[05 Strands] --> A6[06 AgentCore] --> A7[07 Multi-agente] --> A8[08 Observabilidad e IaC]
    end
    subgraph Azure
        Z1[01 Foundry] --> Z2[02 Content Safety] --> Z3[03 AI Search] --> Z4[04 Agent Service] --> Z5[05 Agent Framework] --> Z6[06 Functions] --> Z7[07 Multi-agente] --> Z8[08 Observabilidad e IaC]
    end
    A8 --> C[Capstone]
    Z8 --> C
```

## Ciclo de cada lección

```mermaid
flowchart LR
    R[Leer README] --> S[Completar start/] --> V[Comparar con solution/] --> D[Probar en la nube] --> L{La siguiente lección<br/>reutiliza recursos?}
    L -->|no| X[Ejecutar cleanup.sh]
    L -->|sí| K[Conservar y anotar costo]
```

Cada README de lección incluye un diagrama de arquitectura de los recursos que crea.

## Prerrequisitos

- Python 3.12, Terraform 1.9+ (desde la lección 08), AWS CLI v2 reciente y Azure CLI.
- AWS: credenciales configuradas (`aws configure`), región `us-east-1`.
- Azure: `az login` con una suscripción activa.

Verifica el entorno:

```bash
./common/check_env.sh
```

## Reglas de costos

- Toda lección indica su costo estimado y su paso de limpieza.
- Los recursos de pago por hora (por ejemplo AI Search) se destruyen al terminar la lección.
- Para RAG en AWS se usa S3 Vectors en lugar de OpenSearch Serverless (unos USD 170 al mes).
- Crea un presupuesto con alerta en AWS Budgets y en Azure Cost Management antes de empezar.
- Nunca subas credenciales al repositorio. Usa variables de entorno o `.env` (ignorado por git).

## Entorno de Python

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```
