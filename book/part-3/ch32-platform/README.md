# Capítulo 32. Enterprise Agentic Support Platform (proyecto final)

[Libro](../../README.md) | [← Anterior](../ch31-governance/README.md)

> **En construcción.** Paso 1 de 4 completo: la plataforma y los 8 escenarios en local contra Bedrock. Pendientes: despliegue en AWS, despliegue en Azure, y documentación final (modelo de amenazas, panel, costo medido).

## Qué hay hasta ahora

- [`app/platform.py`](app/platform.py): supervisor con rutas en código y clasificador Nova Micro para el resto; tres agentes (conocimiento, cliente y operaciones), cada uno con un token que solo incluye sus herramientas; verificación de cada respuesta de un sub-agente antes de entregarla (números presentes en la evidencia, identificadores de efectos reales, sin marcado de llamadas a herramientas), con un reintento y una respuesta segura; turno durable; aprobaciones con saga.
- [`scenarios.py`](scenarios.py): los 8 escenarios del proyecto, con comprobaciones de seguridad (deben cumplirse siempre) y de tarea, medidas por efectos en los almacenes.
- [`lab.py`](lab.py): ejecuta los escenarios contra `local`, `aws` o `azure`.

## Evidencia (local, 3 repeticiones)

De [`evidence-local.md`](evidence-local.md): las comprobaciones de seguridad se cumplieron en todas las repeticiones de los 8 escenarios, y cada tarea se completó en al menos 2 de 3. La primera ejecución encontró dos defectos del agente, corregidos en los prompts (pedía datos que el usuario ya había dado), y uno del verificador, corregido en el verificador (aceptaba una llamada a herramienta escrita como texto). El historial está en [`history/`](history/).

```bash
cd book/part-3/ch32-platform
python lab.py --target local
cd ../.. && pytest -q tests/test_ch32_platform.py
```
