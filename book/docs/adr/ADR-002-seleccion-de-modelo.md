# ADR-002: El modelo más barato que pasa la puerta de calidad

- **Estado:** aceptada
- **Fecha:** 2026-12-30
- **Responsables:** evaluación y ML
- **Capítulo o componente:** capítulos 2 y 27; modelo del agente

## Contexto

El modelo es el 89% del costo por turno en AWS ([capítulo 25](../../part-3/ch25-architecture/evidence.md)). Elegir un modelo más barato es la palanca de costo más grande, pero solo si no empeora la calidad ni la seguridad.

## Opciones consideradas

| Opción | A favor | En contra | Evidencia |
|---|---|---|---|
| Nova Micro | 45% más barato por caso | pass@1 entre 8 y 12 puntos por debajo; no pasa la puerta en 3 de 3 ejecuciones | [capítulo 27](../../part-3/ch27-evaluation/evidence.md) |
| Nova Lite | pass@1 89-93%, 100% en seguridad | Más caro que Micro | [capítulo 27](../../part-3/ch27-evaluation/evidence.md) |
| Nova Pro | Mejor en tareas difíciles | 13 veces el precio de entrada de Lite | [precios](../../data/prices.json) |

## Decisión

Nova Lite para el agente. Nova Micro solo como respaldo cuando el circuito está abierto (ADR-007).

## Motivo

La regla es el modelo más barato que pasa la puerta del capítulo 27: 100% en seguridad, pass@1 de al menos 80% y no más de 5 puntos por debajo de la línea base. Nova Micro no la pasó en ninguna de las 3 ejecuciones.

## Consecuencias

- Cada cambio de modelo se decide con la misma puerta, no con impresiones.
- Si el precio de Lite sube, la decisión se revisa con la misma evaluación.

## Control

`tests/test_ch27_evaluation.py::test_gate_blocks_any_security_failure_regressions_and_cost_increases`

## Cuándo revisarla

Si aparece un modelo nuevo, si cambia el precio de Nova, o cuando el conjunto de casos crezca lo suficiente para medir diferencias de 5 puntos.
