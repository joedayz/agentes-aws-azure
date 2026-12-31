# ADR-009: Despliegue serverless de pago por uso, con el núcleo independiente del proveedor

- **Estado:** aceptada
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
- Medido en el capítulo 32 ([`cost.md`](../../part-3/ch32-platform/cost.md)): gpt-5-mini usó 825 tokens de entrada por turno frente a 1,676 de Nova Lite, así que el costo de modelo por turno es 2.75 veces el de AWS (USD 0.000360 frente a 0.000131), no 4.6 como suponía esta ADR. Con 100,000 turnos al mes: USD 20.27 en AWS y USD 55.18 en Azure.
- La misma plataforma pasó los 8 escenarios en AWS y en Azure cambiando solo los adaptadores (almacenes, modelos y embeddings con su umbral recalibrado).
- La Lambda usó como máximo 127 MB de los 512 MB asignados: la memoria puede bajar.

## Control

`tests/test_ch25_architecture.py::test_the_core_does_not_import_provider_sdks_at_module_level`, `tests/test_ch25_architecture.py::test_every_model_in_the_code_has_a_price`

## Cuándo revisarla

Por encima de 1 millón de turnos al mes (comparar con capacidad reservada o contenedores), si cambian los precios, o si la latencia p95 en Azure (6.28 s medida, frente a 3.03 s en AWS) incumple el SLO de 8 s.
