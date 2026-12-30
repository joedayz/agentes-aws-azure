# ADR-005: Ejecución durable con diario y claves de idempotencia del sistema

- **Estado:** aceptada
- **Fecha:** 2026-12-30
- **Responsables:** SRE
- **Capítulo o componente:** capítulo 28; Memory Service y orquestación

## Contexto

Un proceso puede morir entre que la escritura ocurre y que su paso queda registrado. Las aprobaciones de un supervisor pueden tardar horas.

## Opciones consideradas

| Opción | A favor | En contra | Evidencia |
|---|---|---|---|
| Reiniciar desde cero | Simple | 7 de 8 caídas duplicaron el reembolso; 5 llamadas al modelo por conversación frente a 3 | [capítulo 28](../../part-3/ch28-durable/evidence.md) |
| Diario sin claves | Reanuda sin repetir llamadas al modelo | 8 de 8 caídas duplicaron el reembolso | [capítulo 28](../../part-3/ch28-durable/evidence.md) |
| Diario con claves `<run>/<step>` | 0 duplicados en 9 caídas | El sistema que recibe la escritura debe deduplicar | [capítulo 28](../../part-3/ch28-durable/evidence.md) |

## Decisión

Toda ejecución con escrituras es durable: cada llamada externa es un paso grabado, se reanuda por reproducción, y las escrituras llevan una clave de idempotencia que genera el sistema. Las aprobaciones se guardan fuera del proceso, con los argumentos congelados, caducidad y separación de funciones.

## Motivo

El diario solo no evita el duplicado en la ventana entre el efecto y el registro; la clave sí. La reproducción además ahorra las llamadas al modelo ya hechas.

## Consecuencias

- Cada paso escribe en el almacén de estado: 6.4 escrituras por turno según la medición del capítulo 25.
- En producción el diario lo aportan Lambda durable functions, Step Functions o Durable Functions.

## Control

`tests/test_ch28_durable.py::test_resume_after_a_crash_in_the_window_refunds_once`, `tests/test_ch28_durable.py::test_separation_of_duties`

## Cuándo revisarla

Si un sistema destino no acepta claves de idempotencia (hay que poner delante una tabla de deduplicación), o al migrar a un servicio gestionado.
