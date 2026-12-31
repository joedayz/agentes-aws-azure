# Capítulo 25. Arquitectura empresarial de agentes y de soluciones

[Libro](../../README.md) | [← Anterior: Parte II, cap. 24](../../../azure/08-observabilidad-evals-iac/README.md) | [Siguiente →](../ch26-security/README.md)

## La pregunta del capítulo

¿Qué piezas tiene una plataforma de agentes de nivel empresarial? ¿Cómo justifico cada una, y cuánto cuesta al mes?

Este capítulo abre la Parte III y se escribió al final, cuando los capítulos 26 a 31 ya habían medido cada decisión. Reúne esas decisiones en una arquitectura de referencia, las registra como ADR, convierte las reglas de la arquitectura en pruebas que se ejecutan en CI y estima el costo mensual con lo que consume un turno real y con las listas de precios oficiales.

## Arquitectura de referencia

```mermaid
flowchart TB
    subgraph Edge["Entrada"]
        API[API / canal] --> ID[Identidad<br/>tokens por audiencia]
    end
    subgraph Agents["Agentes"]
        SUP[Supervisor / enrutador<br/>código primero]
        KA[Knowledge Agent<br/>RAG con abstención]
        CA[Customer Agent<br/>pedidos y reembolsos]
        OA[Operations Agent<br/>tickets y aprobaciones]
    end
    subgraph Control["Plano de control"]
        DET[Detector de entrada<br/>patrones + guardrail]
        GW[Security Gateway]
        PE[Policy Engine<br/>ABAC, deny por defecto]
        KS[Kill switch]
    end
    subgraph State["Estado"]
        J[(Diario durable<br/>y aprobaciones)]
        MEM[(Memory Service<br/>hechos con política)]
        AUD[(Auditoría encadenada)]
    end
    subgraph Ext["Sistemas"]
        T[Herramientas internas]
        MCP[Servidores MCP<br/>manifiesto fijado]
        A2A[Otros agentes A2A]
    end
    subgraph Ops["Calidad y operación"]
        EV[Evaluation Service<br/>casos, pass^k, juez calibrado]
        OBS[Observability<br/>OTel GenAI, SLO, circuito]
        GOV[Gobernanza como código]
    end
    ID --> DET --> SUP
    SUP -->|determinista| T
    SUP --> KA & CA & OA
    KA & CA & OA -->|propuesta de llamada| GW
    GW --> PE
    GW --> KS
    GW --> T & MCP
    GW --> AUD
    CA & OA --> J
    KA --> MEM
    A2A -->|token intercambiado| ID
    Agents -.-> OBS
    EV -.->|puerta de release| Agents
    GOV -.->|verifica| Control & Ops
```

| Componente | Qué decide | En el libro (`agentlab`) | AWS | Azure | ADR |
|---|---|---|---|---|---|
| Supervisor / enrutador | Qué va a código y qué al agente | Router del capítulo 6 | Lambda | Functions | [ADR-001](../../docs/adr/ADR-001-arquitectura-hibrida.md) |
| Knowledge Agent | Responder solo con el manual, o abstenerse | `rag.py`, umbral 0.230 | Bedrock + Knowledge Bases (Parte II) | Foundry + AI Search (Parte II) | [ADR-002](../../docs/adr/ADR-002-seleccion-de-modelo.md) |
| Customer / Operations Agent | Pedidos, reembolsos, tickets | `support.py` | Bedrock (Nova Lite) | Foundry (gpt-5-mini) | [ADR-002](../../docs/adr/ADR-002-seleccion-de-modelo.md) |
| Security Gateway + Policy Engine | Quién puede hacer qué, con qué recurso | `security.py`, `data/policy.json` | Lambda; Verified Permissions como alternativa | Functions; API Management | [ADR-003](../../docs/adr/ADR-003-autorizacion-fuera-del-modelo.md) |
| Detector de entrada | Mensajes con instrucciones, en cualquier idioma | `guards.py`, `bedrock_guardrail.py` | Bedrock Guardrails | AI Content Safety, Prompt Shields | [ADR-003](../../docs/adr/ADR-003-autorizacion-fuera-del-modelo.md) |
| Diario durable y aprobaciones | Reanudar sin duplicar; esperar a un humano | `durable.py` | Lambda durable functions o Step Functions; DynamoDB | Durable Functions; Cosmos DB | [ADR-005](../../docs/adr/ADR-005-ejecucion-durable.md) |
| Memory Service | Qué hechos se guardan y por cuánto tiempo | `memory.py` | DynamoDB; AgentCore Memory (Parte II) | Cosmos DB | [ADR-005](../../docs/adr/ADR-005-ejecucion-durable.md) |
| Integración | Herramientas de terceros y otros agentes | `mcp_bridge.py`, `federation.py` | AgentCore Gateway | API Management | [ADR-006](../../docs/adr/ADR-006-integracion-mcp-a2a.md) |
| Evaluation Service | Si un cambio se despliega | `agent_evals.py` | CI + Bedrock | CI + Foundry | [ADR-004](../../docs/adr/ADR-004-puerta-de-calidad.md) |
| Observability | Si se cumplen los SLO; qué hacer si falla el proveedor | `telemetry.py`, `slo.py`, `resilience.py` | CloudWatch (Transaction Search) | Application Insights | [ADR-007](../../docs/adr/ADR-007-operacion.md) |
| Gobernanza | Qué riesgo cubre cada control, con qué evidencia | `governance.py`, `governance/` | CI | CI | [ADR-008](../../docs/adr/ADR-008-gobernanza-como-codigo.md) |

El capítulo 32 implementa esta arquitectura completa y la prueba con los 8 escenarios del proyecto final.

## Decisiones registradas

[`docs/adr/`](../../docs/adr/) tiene 9 ADR con la [plantilla](../../docs/adr-template.md) del libro. Cada una compara opciones con números de un `evidence.md`, nombra la prueba que falla si la decisión deja de cumplirse y dice cuándo hay que revisarla:

| ADR | Decisión | Evidencia principal |
|---|---|---|
| 001 | Enrutador en código con un agente como último recurso | El supervisor cuesta 3.3 veces el enrutador sin ganar exactitud medible |
| 002 | El modelo más barato que pasa la puerta: Nova Lite | Nova Micro no pasó la puerta en 3 de 3 ejecuciones |
| 003 | Autorización en un gateway con política ABAC | 0% de éxito de ataques frente a entre 47% y 73% con los hooks |
| 004 | Puerta de calidad sobre efectos, pass^k y juez calibrado | Un ticket anunciado que no se creó, detectado por los efectos |
| 005 | Diario durable con claves de idempotencia | 0 duplicados en 9 caídas, frente a 8 de 8 sin claves |
| 006 | MCP con manifiesto fijado; intercambio de tokens | *Rug pull* con éxito en 3 de 9 sin manifiesto, 0 con él |
| 007 | OTel GenAI sin contenido; circuito con respaldo | 100% de disponibilidad frente a 60% con reintentos |
| 008 | Gobernanza como código | 8 de 8 mutaciones detectadas |
| 009 | Serverless de pago por uso; núcleo sin SDK de proveedor (propuesta) | El modelo es el 89% del costo |

## La arquitectura como pruebas (fitness functions)

Un diagrama no impide que alguien llame a una herramienta saltándose el gateway. Las pruebas de [`tests/test_ch25_architecture.py`](../../tests/test_ch25_architecture.py) sí:

| Regla | Falla si... |
|---|---|
| Toda herramienta con efecto tiene una regla de política | Se añade una escritura sin política |
| El agente solo llega a las herramientas por el gateway | El registro que ve el modelo no es el del gateway |
| El núcleo no importa SDK de proveedores | `security.py`, `durable.py`, `support.py` u otros 13 módulos del núcleo importan `boto3`, `botocore`, `openai` o `azure` |
| Todo modelo del código tiene precio | Se usa un modelo cuyo costo nadie ve |
| Cada capítulo de la Parte III tiene README, laboratorio, evidencia y controles | Falta alguna de esas piezas |
| Cada ADR sigue la plantilla y su sección Control nombra una prueba existente | Una decisión queda sin control |
| El modelo de costo es lineal y usa los precios del archivo | El cálculo se separa de los datos |

La regla de precios encontró un hueco real: el modelo de embeddings (`amazon.titan-embed-text-v2:0`) se usaba desde el capítulo 4 y no tenía precio en `data/prices.json`. `tools/fetch_prices.py` lo obtiene ahora de la AWS Price List API: USD 0.00002 por cada 1,000 tokens.

## Costo: medido por turno, por precio de lista

```bash
python tools/fetch_infra_prices.py          # AWS Price List API + Azure Retail Prices API
cd part-3/ch25-architecture && python lab.py  # 3 pasadas por los 24 casos; Nova Lite; unos USD 0.01
```

El laboratorio pasa los 24 casos del capítulo 27 por el agente real tres veces:

1. Con telemetría, para medir tokens, llamadas, duración y bytes de spans.
2. Con ejecución durable, para medir escrituras y lecturas de estado y su tamaño.
3. Con telemetría que incluye el contenido de los mensajes, para medir lo que cuesta activarlo.

Los precios salen de las APIs oficiales ([`data/infra-prices.json`](../../data/infra-prices.json), consultado el 2026-12-30): AWS en us-east-1 y Azure en eastus2, sin capas gratuitas, porque son por cuenta y no por sistema. Lo que no es una medición ni un precio de lista se declara como supuesto junto al resultado.

**Medido por turno** (de [`evidence.md`](evidence.md)):

| Medida | Valor |
|---|---|
| Tokens de entrada / salida | 1,912 / 101 |
| Llamadas al modelo / a herramientas | 1.79 / 0.83 |
| Duración media / p95 | 1.46 s / 2.10 s |
| Escrituras de estado (pasos del diario, auditoría, registro de la ejecución) | 6.42, con 0.26 KB de media |
| Telemetría, sin contenido / con contenido | 3,682 / 5,302 bytes |

**Supuestos**:

| Supuesto | Valor | Motivo |
|---|---|---|
| Memoria de la función | 0.5 GB | Elección de diseño |
| RU por escritura de 1 KB en Cosmos DB | 6 | Cosmos DB no publica un valor fijo: depende del indexado; una lectura puntual de 1 KB cuesta 1 RU |
| Tokens de gpt-5-mini | Los mismos que Nova Lite | No medidos: otro tokenizador, y gpt-5-mini genera tokens de razonamiento |

**Costo mensual en USD**, con 36,720 turnos fijos al mes de operación: sondas sintéticas cada 15 minutos (capítulo 30) y evaluación nocturna (capítulo 27).

| Turnos de usuario / mes | Nube | Modelo | Cómputo | Estado | Telemetría | API | **Total** | Parte del modelo |
|---|---|---|---|---|---|---|---|---|
| 10,000 | AWS | 6.49 | 0.46 | 0.21 | 0.09 | 0.05 | **7.30** | 89% |
| 10,000 | Azure | 31.77 | 0.91 | 0.49 | 0.47 | 0.16 | **33.80** | 94% |
| 100,000 | AWS | 19.00 | 1.36 | 0.61 | 0.25 | 0.14 | **21.36** | 89% |
| 100,000 | Azure | 92.96 | 2.65 | 1.44 | 1.39 | 0.48 | **98.92** | 94% |
| 1,000,000 | AWS | 144.06 | 10.30 | 4.62 | 1.91 | 1.04 | **161.93** | 89% |
| 1,000,000 | Azure | 704.93 | 20.10 | 10.91 | 10.54 | 3.63 | **750.10** | 94% |

**Sensibilidad con 100,000 turnos al mes:**

| Cambio | AWS | Azure |
|---|---|---|
| Base | 21.36 | 98.92 |
| Contenido de los mensajes en la telemetría | 21.47 | 99.53 |
| Función con 2 GB en vez de 0.5 GB | 25.35 | 106.71 |
| gpt-5-mini usa el doble de tokens (razonamiento) | 21.36 | 191.88 |
| Escrituras de Cosmos DB a 12 RU por KB | 21.36 | 100.24 |

Lo que muestran los datos:

- **El modelo es el costo.** Entre el 89% (AWS) y el 94% (Azure) en todos los volúmenes. La infraestructura completa (cómputo, estado, telemetría y API) cuesta USD 2.36 al mes en AWS con 100,000 turnos. Optimizar la infraestructura antes que los tokens es optimizar el 11%.
- **La diferencia entre nubes es la del modelo elegido.** gpt-5-mini cuesta USD 0.25 y 2.00 por millón de tokens de entrada y de salida, frente a 0.06 y 0.24 de Nova Lite: unas 4 y 8 veces más. Con los mismos tokens, Azure sale 4.6 veces más caro. Si gpt-5-mini genera razonamiento, la sensibilidad lo lleva a 9 veces. Esta comparación no dice qué nube es más barata: dice que el modelo decide el costo, y que hay que medir los tokens reales de cada modelo antes de comparar.
- **Los tokens de entrada son la siguiente palanca.** 1,912 tokens de entrada frente a 101 de salida por turno, porque el prompt del sistema y los esquemas de las 6 herramientas se reenvían en cada una de las 1.79 llamadas. El caché de prompts y exponer solo las herramientas necesarias reducen esa parte.
- **Con poco tráfico, la operación cuesta más que los usuarios.** Con 10,000 turnos de usuario al mes, las sondas y la evaluación nocturna suman 36,720 turnos: el 79% del total. La frecuencia de las sondas debe escalar con el volumen.
- **Desactivar el contenido en la telemetría es por privacidad, no por costo.** Activarlo sube los bytes un 44%, pero el total solo un 0.5%.

### Medido después en el capítulo 32

El capítulo 32 desplegó la plataforma en las dos nubes y midió en su telemetría lo que aquí era un supuesto: gpt-5-mini usó **825 tokens de entrada por turno**, frente a 1,676 de Nova Lite. El costo de modelo por turno quedó en USD 0.000131 en AWS y USD 0.000360 en Azure, **2.75 veces** y no 4.6. Con 100,000 turnos al mes: USD 20.27 en AWS y USD 55.18 en Azure ([`cost.md`](../ch32-platform/cost.md)). La Lambda usó como máximo 127 MB de los 512 MB, así que el supuesto de 0.5 GB es holgado.

## Decisión

Las del capítulo están en los ADR 001 a 009. La de despliegue, [ADR-009](../../docs/adr/ADR-009-despliegue-y-costo.md), quedó como propuesta hasta que el capítulo 32 la desplegara y midiera los tokens de gpt-5-mini, y ahora está **aceptada**.

## Control

```bash
cd book && pytest -q tests/test_ch25_architecture.py
```

## Ejercicios

1. Activa el caché de prompts de Bedrock para el prompt del sistema y los esquemas de herramientas, vuelve a ejecutar el laboratorio y compara el costo del modelo.
2. Ejecuta los 24 casos con `AzureOpenAIModel` y gpt-5-mini, sustituye el supuesto `azure_tokens_factor` por la medición y vuelve a calcular la tabla.
3. Añade una fitness function: ninguna herramienta con efecto `external` se puede usar sin un manifiesto fijado.
4. Escribe el ADR-010 para la decisión que tomes en el ejercicio 1, con su control.
