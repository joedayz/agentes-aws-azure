# Agentic AI Engineering

**Arquitectura, desarrollo, seguridad y operación de agentes inteligentes con AWS y Microsoft Azure**

José Amadeo Díaz

> *Deterministic where possible, agentic where necessary, defensible whenever consequential.*

## Para quién es

Software Architects, Cloud Architects, AI Engineers, Backend Developers, Tech Leads y Engineering Managers que necesitan decidir, construir y operar sistemas con agentes, y justificar esas decisiones ante un CTO.

## Qué enseña

Los frameworks cambian, los servicios cloud evolucionan y los modelos se reemplazan. Este libro enseña a tomar decisiones de ingeniería:

- ¿Cuándo necesito un agente y cuándo un workflow?
- ¿Cuándo necesito varios agentes?
- ¿Cómo limito su autonomía?
- ¿Cómo evito que una instrucción maliciosa provoque una acción?
- ¿Cómo demuestro que el agente funciona?
- ¿Cómo recupero una ejecución fallida?
- ¿Cómo controlo los costos?
- ¿Cómo justifico la arquitectura ante un CTO?

## El principio rector

| Parte del principio | Significa | Cómo se comprueba en el libro |
|---|---|---|
| **Deterministic where possible** | Si una regla, una consulta o un flujo fijo resuelve el problema, se usa eso | Cada capítulo compara la solución con agente contra una sin agente |
| **Agentic where necessary** | La autonomía se introduce solo donde aporta algo que se puede medir | La mejora se demuestra con evidencia, no se supone |
| **Defensible whenever consequential** | Toda acción con consecuencias tiene límites, controles y trazabilidad | Pruebas automatizadas que fallan si el control desaparece |

## Formato de cada capítulo

Cada capítulo termina con tres entregables:

| Entregable | Qué es | Dónde está |
|---|---|---|
| **Decisión** | Qué opciones había, cuál se eligió y por qué | Sección "Decisión" del capítulo y, cuando aplica, un ADR (`docs/adr-template.md`) |
| **Control** | Una prueba automatizada que protege la decisión | `tests/` (sin nube, corre en segundos) |
| **Evidencia** | La salida real de ejecutar el laboratorio, con fecha y modelo | `evidence.md` en la carpeta del capítulo |

Una afirmación del libro debe apuntar a una evidencia generada al ejecutar el laboratorio, no a un número recordado.

## Estructura

```mermaid
flowchart LR
    P1[Parte I<br/>Fundamentos de ingeniería<br/>cap. 1-8<br/>sin nube obligatoria] --> P2[Parte II<br/>Implementación en cloud<br/>cap. 9-24<br/>AWS y Azure]
    P2 --> P3[Parte III<br/>Ingeniería de producción<br/>cap. 25-32]
    P1 -. núcleo agentlab .-> P3
```

La Parte I y la Parte III enseñan lo que sobrevive a un cambio de proveedor. La Parte II enseña cada plataforma. Por eso los fundamentos usan `agentlab`, un núcleo pequeño y neutral, y los conceptos se pueden demostrar con cualquier modelo.

### Parte I. Fundamentos de Agentic AI Engineering

Estado: completa. 8 capítulos con laboratorio, evidencia y controles (`pytest`, 337 pruebas).

| Cap. | Título | Decisión principal | Carpeta |
|---|---|---|---|
| 1 | Agente o no | Agente, workflow, RAG o aplicación tradicional | `part-1/ch01-agente-o-no` |
| 2 | Modelos fundacionales | Qué modelo, a qué costo y con qué latencia | `part-1/ch02-modelos` |
| 3 | Prompts como artefactos | Cómo versionar y probar un prompt | `part-1/ch03-prompts` |
| 4 | RAG | Cuándo recuperar, cuándo abstenerse | `part-1/ch04-rag` |
| 5 | Herramientas | Qué contrato debe cumplir una herramienta | `part-1/ch05-herramientas` |
| 6 | Patrones de arquitectura | Router, supervisor, reflexión; uno o varios agentes | `part-1/ch06-patrones` |
| 7 | Memoria y estado | Qué recordar, cuánto y por cuánto tiempo | `part-1/ch07-memoria` |
| 8 | Seguridad y evaluación básicas | Qué controles son deterministas y cómo se mide | `part-1/ch08-seguridad-evaluacion` |

### Parte II. Implementación en cloud

Son las lecciones del curso, cada una con `start/`, `solution/`, diagramas y limpieza. Se mantienen en sus carpetas originales porque sus scripts dependen entre sí.

| Cap. | Título | Carpeta |
|---|---|---|
| 9 | Bedrock y Converse API | `aws/01-bedrock-modelos` |
| 10 | Prompts y Guardrails | `aws/02-bedrock-prompt-guardrails` |
| 11 | Knowledge Bases | `aws/03-bedrock-knowledge-bases` |
| 12 | Agente con Converse, Lambda y Knowledge Base | `aws/04-agente-converse-lambda-kb` |
| 13 | Strands Agents | `aws/05-strands-agents-sdk` |
| 14 | AgentCore | `aws/06-agentcore-runtime` |
| 15 | Multiagente en AWS | `aws/07-multi-agente` |
| 16 | Observabilidad, evaluación e IaC en AWS | `aws/08-observabilidad-evals-iac` |
| 17 | Azure OpenAI en Foundry | `azure/01-azure-openai-foundry` |
| 18 | Content Safety | `azure/02-content-safety` |
| 19 | Azure AI Search | `azure/03-ai-search-rag` |
| 20 | Foundry Agent Service | `azure/04-foundry-agent-service` |
| 21 | Microsoft Agent Framework | `azure/05-agent-framework` |
| 22 | Functions y Logic Apps | `azure/06-functions-logic-apps` |
| 23 | Multiagente en Azure | `azure/07-multi-agente` |
| 24 | Observabilidad, evaluación e IaC en Azure | `azure/08-observabilidad-evals-iac` |

### Parte III. Production-Grade Agent Engineering

Completa: capítulos 25 a 32. Los laboratorios usan el núcleo `agentlab` con adaptadores para Bedrock y Azure OpenAI.

| Cap. | Título | Carpeta |
|---|---|---|
| 25 | [Arquitectura empresarial de agentes y de soluciones](part-3/ch25-architecture/README.md) | `part-3/ch25-architecture` |
| 26 | [Agent Security Engineering](part-3/ch26-security/README.md) | `part-3/ch26-security` |
| 27 | [Agent Evaluation & Testing Engineering](part-3/ch27-evaluation/README.md) | `part-3/ch27-evaluation` |
| 28 | [State, Memory & Durable Execution](part-3/ch28-durable/README.md) | `part-3/ch28-durable` |
| 29 | [Enterprise Integration & Interoperability](part-3/ch29-interop/README.md) | `part-3/ch29-interop` |
| 30 | [AgentOps, SRE & Production Engineering](part-3/ch30-agentops/README.md) | `part-3/ch30-agentops` |
| 31 | [AI Governance, Risk & Compliance](part-3/ch31-governance/README.md) | `part-3/ch31-governance` |
| 32 | [Enterprise Agentic Support Platform (capstone)](part-3/ch32-platform/README.md) | `part-3/ch32-platform` |

Las tres referencias se incorporan como controles de los laboratorios, citando la versión leída en la fuente:

- OWASP Top 10 for Agentic Applications 2026 (capítulos 26 y 31);
- NIST AI 600-1 y las 72 subcategorías de NIST AI RMF 1.0 (capítulo 31);
- OpenTelemetry GenAI Semantic Conventions v0.1.0 (capítulo 30).

El proyecto final (capítulo 32) pasa los 8 escenarios de aceptación en local, en AWS y en Azure.

## Competencias al terminar

| Competencia | Resultado esperado |
|---|---|
| Diseño | Diseñar arquitecturas agentic |
| Implementación | Programar agentes y herramientas |
| RAG | Construir sistemas basados en conocimiento |
| Orquestación | Implementar flujos single y multi-agent |
| Seguridad | Proteger agentes y controlar su autonomía |
| Evaluación | Medir y validar su comportamiento |
| Integración | Conectar agentes con sistemas empresariales |
| Operación | Desplegar, monitorear y mantener agentes |
| Gobernanza | Gestionar riesgos y auditoría |
| Arquitectura | Justificar decisiones técnicas y económicas |

## Cómo trabajar con el libro

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e "book[dev,ops,interop]"
cd book && pytest            # los controles: 523 pruebas, sin nube, en segundos
cd part-1/ch01-agente-o-no && python lab.py   # un laboratorio con Amazon Bedrock (centavos)
```

Los laboratorios de la Parte I usan Amazon Bedrock (Nova) porque no requiere crear recursos: solo credenciales y acceso al modelo. El núcleo incluye un adaptador para Azure OpenAI con la misma interfaz.

## Manual en PDF

[`dist/agentic-ai-engineering.pdf`](dist/agentic-ai-engineering.pdf) reúne los 32 capítulos con el formato de los manuales de JoeDayz Academy: portada, contenido, una apertura por capítulo, "Qué aprenderás", teoría, resumen, preguntas de repaso, laboratorio con pasos numerados y apéndices (ADR, glosario y respuestas).

El texto sale de los README de cada capítulo; `manual/chapters/chNN.yaml` añade los objetivos, el resumen, las preguntas y el recuadro del laboratorio. Para regenerarlo:

```bash
pip install -e "book[manual]"                 # y la CLI de Mermaid: npm install -g @mermaid-js/mermaid-cli
python book/manual/build.py                   # unos 70 s la primera vez; los diagramas quedan en caché
```
