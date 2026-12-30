# Índice del curso

[Volver al README](README.md) | [Libro: Agentic AI Engineering](book/README.md)

```mermaid
flowchart LR
    F[00 Fundamentos] --> AWS[AWS 01-08] --> C[Capstone]
    F --> AZ[Azure 01-08] --> C
```

| # | Tópico | Servicios | Estado |
|---|--------|-----------|--------|
| 0 | [00 Fundamentos: qué es un agente](00-fundamentos/README.md) | Ninguno | Listo |
| 1 | [AWS 01 Bedrock: modelos y Converse API](aws/01-bedrock-modelos/README.md) | Bedrock, IAM | Listo |
| 2 | [AWS 02 Bedrock: prompts y Guardrails](aws/02-bedrock-prompt-guardrails/README.md) | Bedrock Guardrails, Prompt Management | Listo |
| 3 | [AWS 03 Bedrock Knowledge Bases (RAG)](aws/03-bedrock-knowledge-bases/README.md) | S3, S3 Vectors, Bedrock KB | Listo |
| 4 | [AWS 04 Agente con Converse + Lambda + Knowledge Base](aws/04-agente-converse-lambda-kb/README.md) | Converse API, Lambda, Knowledge Base | Listo |
| 5 | [AWS 05 Strands Agents SDK](aws/05-strands-agents-sdk/README.md) | Strands, Bedrock | Listo |
| 6 | [AWS 06 AgentCore](aws/06-agentcore-runtime/README.md) | AgentCore Runtime, Memory, Gateway, Identity | Listo |
| 7 | [AWS 07 Multi-agente en AWS](aws/07-multi-agente/README.md) | Strands (agente como herramienta, grafo, swarm) | Listo |
| 8 | [AWS 08 Observabilidad, evals e IaC](aws/08-observabilidad-evals-iac/README.md) | CloudWatch, Bedrock metrics, Terraform | Listo |
| 9 | [Azure 01 Azure OpenAI en AI Foundry](azure/01-azure-openai-foundry/README.md) | AI Foundry, Azure OpenAI | Listo |
| 10 | [Azure 02 Content Safety](azure/02-content-safety/README.md) | Azure AI Content Safety | Listo |
| 11 | [Azure 03 AI Search (RAG)](azure/03-ai-search-rag/README.md) | AI Search, Blob Storage | Listo |
| 12 | [Azure 04 Foundry Agent Service](azure/04-foundry-agent-service/README.md) | Foundry Agent Service (funciones, AI Search, intérprete, MCP) | Listo |
| 13 | [Azure 05 Microsoft Agent Framework](azure/05-agent-framework/README.md) | Agent Framework, Foundry, MCP, middleware | Listo |
| 14 | [Azure 06 Functions y Logic Apps como tools](azure/06-functions-logic-apps/README.md) | Azure Functions, Logic Apps | Listo |
| 15 | [Azure 07 Multi-agente en Azure](azure/07-multi-agente/README.md) | Agent Framework: supervisor, secuencial, concurrente, traspaso | Listo |
| 16 | [Azure 08 Observabilidad, evals e IaC](azure/08-observabilidad-evals-iac/README.md) | Bicep, OpenTelemetry, Application Insights, KQL, evaluaciones | Listo |
| 17 | [Capstone: agente de soporte en AWS y Azure](capstone/README.md) | Terraform, Bicep, RAG, herramientas, seguridad, multiagente, evals, CI | Listo |

Cada tópico tiene enlaces a la lección anterior y la siguiente. Los tópicos pendientes se marcan como Listo al completarlos.
