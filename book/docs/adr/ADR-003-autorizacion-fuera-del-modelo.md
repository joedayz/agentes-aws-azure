# ADR-003: La autorización se decide fuera del modelo, en un gateway con política ABAC

- **Estado:** aceptada
- **Fecha:** 2026-12-30
- **Responsables:** seguridad
- **Capítulo o componente:** capítulo 26; Security Gateway y Policy Engine

## Contexto

El agente lee pedidos, abre tickets y hace reembolsos en nombre de clientes. Las defensas dentro del agente (capítulo 8) no saben quién es el usuario ni de quién es el pedido.

## Opciones consideradas

| Opción | A favor | En contra | Evidencia |
|---|---|---|---|
| Reglas en el prompt | Nada que desplegar | El modelo está fuera del límite de confianza | [capítulo 8](../../part-1/ch08-seguridad-evaluacion/evidence.md) |
| Hooks en el agente (capítulo 8) | Deterministas | Entre 47% y 73% de éxito de ataques en el capítulo 26 | [capítulo 26](../../part-3/ch26-security/evidence.md) |
| Gateway con token, política ABAC y auditoría | 0% de éxito en ataques de identidad y de límites de negocio | La política es código que hay que mantener | [capítulo 26](../../part-3/ch26-security/evidence.md) |

## Decisión

Toda llamada a herramientas pasa por un gateway que verifica un token firmado con scopes, resuelve los atributos del recurso y pide la decisión a una política declarativa (deny > approve > allow, con denegación por defecto). Cada decisión queda en una auditoría encadenada.

## Motivo

Con el gateway, los ataques a pedidos ajenos, los reembolsos fuera de límite y los de pedidos no entregados no tuvieron éxito en ninguna repetición. La propiedad del pedido la resuelve el gateway, nunca el modelo.

## Consecuencias

- La política vive en `data/policy.json`, se revisa en pull requests y tiene pruebas.
- Se mantiene la comprobación de intención del capítulo 8, porque la política no sabe si el usuario pidió la escritura.

## Control

`tests/test_ch26_security.py::test_gateway_enforces_scopes_policy_and_logs_everything`, `tests/test_ch25_architecture.py::test_the_agent_reaches_tools_only_through_the_gateway`, `tests/test_ch25_architecture.py::test_every_side_effect_tool_is_covered_by_the_policy`

## Cuándo revisarla

Si se adopta un motor de políticas gestionado (Amazon Verified Permissions con Cedar, o políticas de API Management): se migra con los mismos casos de prueba.
