# ADR-001: Arquitectura híbrida, con el agente como último recurso

- **Estado:** aceptada
- **Fecha:** 2026-12-30
- **Responsables:** arquitectura de la plataforma de soporte
- **Capítulo o componente:** capítulos 1 y 6; enrutador de la plataforma

## Contexto

La mayoría de las peticiones de soporte (estado de un pedido, una política, abrir un ticket) tienen una respuesta determinista. Un agente con herramientas resuelve también las mezcladas o ambiguas, pero cuesta más, tarda más y añade superficie de ataque.

## Opciones consideradas

| Opción | A favor | En contra | Evidencia |
|---|---|---|---|
| Un agente para todo | Simple | 1.9 veces el costo del enrutador | [capítulo 6](../../part-1/ch06-patrones/evidence.md) |
| Supervisor con especialistas | Separa responsabilidades | 3.3 veces el costo y casi 3 veces la latencia del enrutador, sin ganar exactitud con la muestra | [capítulo 6](../../part-1/ch06-patrones/evidence.md) |
| Enrutador en código, con un agente para lo que no resuelve | Barato y predecible donde se puede | Las reglas hay que mantenerlas | [capítulo 6](../../part-1/ch06-patrones/evidence.md) |

## Decisión

Un enrutador híbrido resuelve en código lo determinista y pasa al agente solo lo que no puede resolver.

## Motivo

Con 12 casos y 2 ejecuciones, la exactitud de todos los patrones quedó entre 10 y 12 de 12, así que la diferencia es ruido. El costo, en cambio, sí separa los patrones y es estable: el enrutador costó USD 0.000801 por ejecución, frente a 0.001514 del agente único y 0.002621 del supervisor.

## Consecuencias

- Menos llamadas al modelo y menos superficie expuesta en las rutas deterministas.
- Las reglas del enrutador son código que hay que probar.
- Un caso mixto debe ir al agente: el enrutador no debe forzarlo a una ruta determinista.

## Control

`tests/test_ch06.py::test_mixed_requests_fall_back_to_the_agent`, `tests/test_ch06.py::test_router_never_uses_an_order_number_the_user_did_not_write`

## Cuándo revisarla

Si el porcentaje de tráfico que va al agente supera el 50%, o si un modelo nuevo reduce el costo por llamada a la mitad.
