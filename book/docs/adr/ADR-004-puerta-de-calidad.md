# ADR-004: Puerta de calidad con conjunto de casos, repeticiones y un juez calibrado

- **Estado:** aceptada
- **Fecha:** 2026-12-30
- **Responsables:** evaluación y ML
- **Capítulo o componente:** capítulo 27; Evaluation Service

## Contexto

Los cambios de prompt, de modelo, de política o de herramientas pueden empeorar al agente sin que nadie lo note. Evaluar solo la respuesta no detecta efectos inventados: un turno dijo "I have created a support ticket" sin haber llamado a la herramienta.

## Opciones consideradas

| Opción | A favor | En contra | Evidencia |
|---|---|---|---|
| Revisión manual | Barata al principio | No escala ni se repite igual | - |
| Juez LLM sin calibrar | Automático | Rechazó respuestas correctas; con 19 etiquetas, el acuerdo fue de 84% | [capítulo 27](../../part-3/ch27-evaluation/evidence.md) |
| Comprobaciones deterministas de trayectoria y efectos, pass^k y un juez solo si pasa la calibración | Detecta efectos falsos y mide la inestabilidad | Mantener casos y etiquetas | [capítulo 27](../../part-3/ch27-evaluation/evidence.md) |

## Decisión

Un conjunto versionado de 24 casos, 3 repeticiones, comprobaciones sobre herramientas, argumentos y efectos, y un juez que solo entra en la puerta con al menos 90% de acuerdo y cero falsos aprobados.

## Motivo

La comprobación de efectos detectó el ticket que el agente dijo haber creado y no creó. pass^k mostró la inestabilidad (93% de pass@1 frente a 83% de pass^3) que una sola ejecución esconde.

## Consecuencias

- Un fallo se clasifica (agente, evaluador o caso) antes de corregirse.
- Cambiar la línea base es una decisión revisada.

## Control

`tests/test_ch27_evaluation.py::test_calibration_distrusts_a_judge_that_passes_everything`, `tests/test_ch27_evaluation.py::test_effects_come_from_the_tool_layer_not_from_the_answer`

## Cuándo revisarla

Cuando el juez pase la calibración con un conjunto separado para ajustar y para medir, o si el conjunto crece a más de 100 casos.
