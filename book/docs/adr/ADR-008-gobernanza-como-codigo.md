# ADR-008: Gobernanza como código, verificada en CI

- **Estado:** aceptada
- **Fecha:** 2026-12-30
- **Responsables:** seguridad, cumplimiento y dueños de cada riesgo
- **Capítulo o componente:** capítulo 31; registro de riesgos e inventario

## Contexto

Los controles están repartidos en los capítulos 4 a 30. Hace falta saber en todo momento qué riesgo cubre cada control, con qué prueba y con qué evidencia, contra OWASP ASI 2026, NIST AI 600-1 y AI RMF 1.0.

## Opciones consideradas

| Opción | A favor | En contra | Evidencia |
|---|---|---|---|
| Registro en una hoja de cálculo | Familiar | No detecta ninguna deriva | [capítulo 31](../../part-3/ch31-governance/evidence.md) |
| Registro JSON verificado por un programa | 8 de 8 mutaciones detectadas; 21 pruebas de control ejecutadas | Mantenerlo es trabajo de los dueños | [capítulo 31](../../part-3/ch31-governance/evidence.md) |

## Decisión

El registro de riesgos, el alcance y el inventario viven en el repositorio. `governance.check` verifica en CI las referencias, las pruebas, la vigencia de la evidencia y las afirmaciones citadas, la cobertura, las aceptaciones y el inventario frente al código. Existe un kill switch y un procedimiento de retiro.

## Motivo

Un control solo cuenta si su prueba existe y pasa y si su evidencia dice lo que el registro afirma. El programa lo comprueba en cada cambio.

## Consecuencias

- Volver a ejecutar un laboratorio puede romper el registro si sus números cambian, y es intencionado.
- La evidencia caduca a los 90 días.

## Control

`tests/test_ch31_governance.py::test_the_repository_register_passes_the_check`, `tests/test_ch31_governance.py::test_kill_switch_denies_writes_keeps_reads_and_audits`

## Cuándo revisarla

Con cada versión nueva de OWASP ASI o de NIST, o si la organización adopta una herramienta de GRC que pueda leer el registro.
