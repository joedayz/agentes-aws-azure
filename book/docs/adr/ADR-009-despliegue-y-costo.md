# ADR-009: Despliegue serverless de pago por uso, con el núcleo independiente del proveedor

- **Estado:** propuesta
- **Fecha:** 2026-12-30
- **Responsables:** arquitectura de la plataforma de soporte
- **Capítulo o componente:** capítulo 25; despliegue de referencia

## Contexto

El tráfico previsto va de 10,000 a 1,000,000 turnos al mes. Un turno dura en promedio 1.46 s, casi todo esperando al modelo. Hay que desplegar en AWS y poder hacerlo en Azure.

## Opciones consideradas

| Opción | A favor | En contra | Evidencia |
|---|---|---|---|
| AWS: Lambda + DynamoDB on-demand + CloudWatch + HTTP API + Bedrock (Nova Lite) | USD 21.36 al mes con 100,000 turnos; la infraestructura es el 11% | Atado a Bedrock en la capa de modelo | [capítulo 25](../../part-3/ch25-architecture/evidence.md) |
| Azure: Functions Flex + Cosmos DB serverless + Log Analytics + API Management Consumption + gpt-5-mini | Equivalente funcional | USD 98.92 al mes con 100,000 turnos, sobre todo por el modelo (supuesto: los mismos tokens que Nova Lite) | [capítulo 25](../../part-3/ch25-architecture/evidence.md) |
| Contenedores siempre encendidos | Latencia estable | Paga por inactividad con poco tráfico | No medido |

## Decisión

Serverless de pago por uso en AWS como despliegue de referencia, con el núcleo (`agentlab`) sin SDK de proveedor y los adaptadores aislados, para poder desplegar en Azure con la misma lógica.

## Motivo

El modelo es entre el 89% y el 94% del costo. La infraestructura de pago por uso cuesta menos de USD 3 al mes con 100,000 turnos en AWS. La comparación entre nubes depende sobre todo del modelo elegido, no de la infraestructura.

## Consecuencias

- Con poco tráfico, las sondas sintéticas y la evaluación nocturna (36,720 turnos al mes) superan al tráfico de usuarios: su frecuencia debe escalar con el volumen.
- Los tokens de entrada (1,912 por turno, sobre todo el prompt del sistema y los esquemas de herramientas que se reenvían en cada llamada) son la siguiente palanca de costo.
- El costo de Azure con gpt-5-mini es un supuesto hasta medir sus tokens reales.

## Control

`tests/test_ch25_architecture.py::test_the_core_does_not_import_provider_sdks_at_module_level`, `tests/test_ch25_architecture.py::test_every_model_in_the_code_has_a_price`

## Cuándo revisarla

Por encima de 1 millón de turnos al mes (comparar con capacidad reservada o contenedores), cuando se midan los tokens de gpt-5-mini, o si cambian los precios.
