# ADR-007: Telemetría OpenTelemetry GenAI sin contenido, SLO desde spans y circuito con respaldo

- **Estado:** aceptada
- **Fecha:** 2026-12-30
- **Responsables:** SRE
- **Capítulo o componente:** capítulo 30; Observability

## Contexto

El agente depende de un proveedor de modelos que limita peticiones y tiene caídas parciales, y se actualiza a menudo. Hace falta saber si cumple sus objetivos y reaccionar sin intervención manual.

## Opciones consideradas

| Opción | A favor | En contra | Evidencia |
|---|---|---|---|
| Registrar mensajes completos en la telemetría | Depurar es más fácil | Expone datos personales; 5,302 bytes por turno frente a 3,682 | [capítulo 25](../../part-3/ch25-architecture/evidence.md) |
| Más reintentos con espera exponencial | Simple | Disponibilidad de 60% y 119 llamadas al proveedor caído | [capítulo 30](../../part-3/ch30-agentops/evidence.md) |
| Circuito con respaldo | 100% de disponibilidad con 7 llamadas al proveedor caído | Mantener un modelo de respaldo probado | [capítulo 30](../../part-3/ch30-agentops/evidence.md) |

## Decisión

Telemetría según las OpenTelemetry GenAI Semantic Conventions v0.1.0, con el contenido de los mensajes desactivado. Los SLO de disponibilidad, latencia y costo se calculan desde los spans, y la calidad con sondas sintéticas. Las llamadas al modelo pasan por un circuito con respaldo en otro dominio de fallo. Los canarios se deciden por los SLI de cada `service.version`.

## Motivo

Los reintentos multiplicaron la carga sobre el proveedor caído sin recuperar la disponibilidad; el circuito la sostuvo. Con el contenido desactivado, la telemetría cuesta USD 0.0000018 por turno en CloudWatch.

## Consecuencias

- Hoy el respaldo usa el mismo proveedor; el riesgo R09 queda mitigado en parte hasta moverlo a otra región u otro proveedor.
- Las convenciones están en *Development*: cada versión se revisa con la prueba de conformidad.

## Control

`tests/test_ch30_agentops.py::test_content_is_opt_in`, `tests/test_ch30_agentops.py::test_breaker_sends_traffic_to_the_fallback_and_stops_hitting_the_primary`

## Cuándo revisarla

Con cada versión de las convenciones, o si el respaldo pasa a otro proveedor.
