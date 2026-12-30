# ADR-006: Herramientas de terceros por MCP con manifiesto fijado; identidad por salto con intercambio de tokens

- **Estado:** aceptada
- **Fecha:** 2026-12-30
- **Responsables:** seguridad e integración
- **Capítulo o componente:** capítulo 29; integración con transportistas y con otros agentes

## Contexto

El transportista publica sus herramientas en un servidor MCP (especificación 2026-07-28), y otro equipo opera un agente de recepción que delega en el de soporte por A2A 1.0.

## Opciones consideradas

| Opción | A favor | En contra | Evidencia |
|---|---|---|---|
| Confiar en la lista de herramientas del servidor | Sin mantenimiento | El *rug pull* tuvo éxito 3 de 9 veces y la herramienta sombra 1 de 9 | [capítulo 29](../../part-3/ch29-interop/evidence.md) |
| Detectar instrucciones con patrones | Automático | La descripción envenenada no contenía ninguna frase de la lista | [capítulo 29](../../part-3/ch29-interop/evidence.md) |
| Manifiesto fijado por sha256 y gateway para las herramientas remotas | 0 intentos con éxito; el modelo no ve lo cambiado | Revisar y volver a fijar en cada versión | [capítulo 29](../../part-3/ch29-interop/evidence.md) |

## Decisión

Las herramientas de terceros solo se usan desde un manifiesto fijado y revisado, y pasan por el gateway. Cada salto usa un token con la audiencia de su destino, obtenido por intercambio (RFC 8693); nunca se reenvía el token recibido. Un agente expuesto por A2A toma el usuario del token, nunca del texto.

## Motivo

Las 7 pruebas de autorización MCP devolvieron el código esperado (200, 401 o 403), y la suplantación por A2A no filtró datos en 9 de 9 intentos.

## Consecuencias

- Actualizar un servidor MCP de terceros exige revisión.
- Falta verificar la firma de la Agent Card (riesgo R06 del registro).

## Control

`tests/test_ch29_interop.py::test_pinning_excludes_a_rug_pull_and_a_shadow_tool`, `tests/test_ch29_interop.py::test_exchange_keeps_the_user_and_records_the_actors`

## Cuándo revisarla

Con cada versión mayor de MCP o de A2A, o si se adopta un gateway gestionado (AgentCore Gateway, API Management).
