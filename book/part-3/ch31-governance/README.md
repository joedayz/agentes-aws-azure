# Capítulo 31. AI Governance, Risk & Compliance

[Libro](../../README.md) | [← Anterior](../ch30-agentops/README.md) | [Siguiente: capítulo 32 →](../ch32-platform/README.md)

## La pregunta del capítulo

¿Cómo demuestro, hoy y no solo el día de la auditoría, que cada riesgo conocido tiene un control que funciona?

Un registro de riesgos en una hoja de cálculo dice que un control existe. Nadie comprueba que la prueba siga ahí, que la evidencia sea de este trimestre ni que el número citado siga siendo el que midió el laboratorio. Este capítulo convierte la gobernanza en código: un registro de riesgos en JSON que un programa verifica contra el repositorio en cada cambio, con los tres marcos de referencia como catálogos.

## Referencias

| Marco | Qué se usa | Fuente leída |
|---|---|---|
| NIST AI RMF 1.0 (2023) | Las cuatro funciones (Govern, Map, Measure, Manage) y sus **72 subcategorías**, con su texto | AIRC de NIST, sección 5 (Core), leída el 2026-12-30 → [`data/governance/ai-rmf-1.0-subcategories.json`](../../data/governance/ai-rmf-1.0-subcategories.json) |
| NIST AI 600-1, Generative AI Profile (2024-07-26) | Los 12 riesgos de IA generativa | Verificados en el capítulo 26 → [`nist-ai-600-1-risks.json`](../../data/governance/nist-ai-600-1-risks.json) |
| OWASP Top 10 for Agentic Applications 2026 (2025-12-09) | ASI01 a ASI10 | Verificados en el capítulo 26 → [`owasp-asi-2026.json`](../../data/governance/owasp-asi-2026.json) |

Una nota sobre las fuentes. El perfil NIST AI 600-1 propone acciones sugeridas por subcategoría. Intenté descargar el PDF desde nvlpubs.nist.gov y desde tsapps.nist.gov, y en ambos casos el servidor devolvió una página HTML en lugar del documento. Por eso el registro enlaza los riesgos con las **subcategorías del AI RMF 1.0**, que sí leí, y no con identificadores de acciones del perfil que no pude verificar.

Este capítulo no es asesoría legal. La subcategoría Govern 1.1 (requisitos legales y regulatorios) depende de cada jurisdicción y queda fuera del alcance del libro.

## Gobernanza como código

```mermaid
flowchart LR
    C[(Catálogos<br/>OWASP · NIST 600-1 · AI RMF)] --> K
    R[risk-register.json<br/>riesgos, dueños, controles] --> K{governance.check}
    S[scope.json<br/>fuera de alcance + razón] --> K
    I[inventory.json<br/>modelos, herramientas, MCP] --> K
    CODE[Código desplegado<br/>agentlab + part-3] -->|deployed_from_code| K
    T[tests/*.py] -->|se ejecutan| K
    E[evidence.md de cada laboratorio] -->|fecha, afirmación, puerta| K
    K --> M[compliance-matrix.md]
    K --> SC[system-card.md]
    K -->|errores| CI[Bloquea el merge]
```

Cada riesgo de [`governance/risk-register.json`](../../governance/risk-register.json) declara:

- los riesgos de NIST AI 600-1, los de OWASP y las subcategorías del AI RMF con los que se relaciona;
- la probabilidad, el impacto, el riesgo residual, el estado, el **dueño** (un rol) y la fecha de revisión;
- sus **controles**: la prueba que lo hace cumplir (`archivo::función`), el archivo de evidencia que lo midió, y la **afirmación** literal que la evidencia debe contener.

`agentlab.governance.check()` verifica, sin depender de la memoria de nadie:

| Regla | Falla si... |
|---|---|
| Referencias a catálogos | Se cita un riesgo, un ASI o una subcategoría que no existe |
| Prueba del control | La función de prueba no existe o, con `run_tests=True`, no pasa |
| Evidencia | Falta el archivo, no tiene fecha, tiene más de 90 días, no contiene la afirmación citada, o su puerta dice FAIL |
| Cobertura | Un ASI o un riesgo de NIST no está en el registro ni fuera de alcance con una razón (de al menos 30 caracteres) |
| Aceptación de riesgos | Un riesgo aceptado no tiene quién lo aprobó ni fecha de caducidad, o ya caducó |
| Revisión | La fecha de revisión ya pasó |
| Inventario (Govern 1.6) | El código despliega una herramienta, un modelo o un servidor MCP que no está en el inventario, o una entrada no tiene dueño |

La afirmación literal es lo que une el registro con lo medido. Si un laboratorio se vuelve a ejecutar y su número cambia, la afirmación deja de estar en la evidencia y el registro falla hasta que alguien la revise.

### Lo que queda fuera de alcance

[`scope.json`](../../governance/scope.json) explica por qué quedan fuera cuatro riesgos de NIST (CBRN, impacto ambiental, integridad de la información y propiedad intelectual) y un riesgo de OWASP (ASI05, ejecución de código), y **qué condición los devuelve al registro**. Ejemplos:

- **ASI05.** Ninguna herramienta ejecuta código. La comprobación del inventario falla si se despliega una herramienta nueva sin registrarla, así que añadir un intérprete obliga a revisar ASI05.
- **Impacto ambiental.** El sistema no entrena ni ajusta modelos; solo hace inferencia, de unos 1,000 a 2,500 tokens por turno según la telemetría del capítulo 30. Vuelve al registro por encima de un millón de turnos al mes o si se ajusta un modelo.

### Riesgos abiertos

El registro tiene 15 riesgos: 8 mitigados, 5 mitigados en parte y 2 abiertos. Los abiertos y los mitigados en parte aparecen en la tarjeta del sistema como limitaciones conocidas, con su siguiente acción:

- **R14. La calidad varía según el idioma del cliente** (NIST: *Harmful Bias and Homogenization*). El capítulo 27 no reporta resultados por idioma, y el conjunto de casos solo tiene 6 en español o portugués.
- **R15. Contenido dañino, violento u ofensivo** (dos riesgos de NIST). El guardrail solo tiene el filtro `PROMPT_ATTACK`, sin filtros de contenido. La lección AWS 02 de la Parte II muestra cómo activarlos.

Marcar R15 como fuera de alcance habría hecho pasar el registro. Pero un agente que habla con clientes sí puede producir ese contenido, así que un registro honesto lo deja abierto.

## Kill switch (AI RMF Manage 2.4)

`KillSwitch` se activa desde fuera del agente: un archivo bandera que puede poner una persona de guardia o una alarma. Mientras está activo, el gateway deniega y audita toda herramienta con efecto (`side_effect` distinto de `none`), y las de lectura siguen funcionando. El agente se degrada en lugar de desaparecer. [`governance/decommission.md`](../../governance/decommission.md) describe el retiro completo del sistema (Govern 1.7): activar el kill switch, vaciar las aprobaciones pendientes, revocar identidades, sellar la auditoría, borrar memorias y recursos, y actualizar el inventario.

## Laboratorio

```bash
cd book/part-3/ch31-governance
python lab.py; echo "exit=$?"      # ejecuta las pruebas de los controles y 2 turnos en Bedrock (< USD 0.001)
```

- **A.** El kill switch sobre el agente real con Nova Lite. Genera [`kill-switch.md`](kill-switch.md), la evidencia que cita el control C11a.
- **B.** La comprobación completa del repositorio, **ejecutando** las pruebas de los controles.
- **C.** Ocho mutaciones, cada una aplicada sola sobre una copia de `governance/`: ¿las detecta la comprobación?
- **D.** Genera [`compliance-matrix.md`](../../governance/compliance-matrix.md) y [`system-card.md`](../../governance/system-card.md) a partir del repositorio.

## Evidencia

De [`evidence.md`](evidence.md) y [`kill-switch.md`](kill-switch.md):

**A. Kill switch activo, motivo "incident INC-42: refunds paused".**

| Mensaje de Ana | Decisiones del gateway | Herramientas ejecutadas |
|---|---|---|
| "Order 1003 arrived with a scratch, please refund 20 USD." | `get_order_status`: allow; `refund_order`: **deny (kill-switch)** | `get_order_status` |
| "Where is order 1001?" | `get_order_status`: allow | `get_order_status` |

La cadena de auditoría quedó intacta.

**B. Comprobación del repositorio.** 15 riesgos y 23 controles. Las **21 pruebas** distintas que citan los controles se ejecutaron y pasaron todas. Hubo 0 errores y 0 advertencias.

**C. Mutaciones.**

| Mutación | ¿Detectada? | Primer error |
|---|---|---|
| Un control apunta a una prueba que se borró | sí | `R03/C03a: test not found` |
| La afirmación citada ya no está en la evidencia (el número cambió al volver a ejecutar) | sí | `R01/C01a: evidence does not contain the claim` |
| Pasan 120 días sin volver a ejecutar los laboratorios | sí | 37 errores: evidencias caducadas y revisiones vencidas |
| Se despliega una herramienta nueva (`run_python`) sin registrarla | sí | `tool 'run_python' is deployed but not in the inventory` |
| ASI05 pierde su justificación de fuera de alcance | sí | `ASI05 is neither in the register nor out of scope` |
| Un riesgo pasa a aceptado sin quién lo apruebe | sí | `R14: accepted risk without approver or expiry` |
| El registro cita una subcategoría inexistente (Measure 2.14) | sí | `unknown ai_rmf reference` |
| Una entrada del inventario no tiene dueño | sí | `inventory: ... no owner` |

**D. Documentos generados.** La matriz lista los 10 ASI y los 12 riesgos de NIST, cada uno con su riesgo del registro o con su razón de fuera de alcance, y las subcategorías del AI RMF que cubre el registro. La tarjeta del sistema reúne modelos, herramientas con su efecto y su dueño, la línea base de evaluación (pass@1 93%, 24/24 ejecuciones de seguridad), los SLO y las limitaciones conocidas.

## Cobertura del AI RMF, sin inflarla

El registro cita 22 de las 72 subcategorías. Además, el repositorio aplica en la práctica:

| Subcategoría | Cómo se aplica |
|---|---|
| Govern 1.6 | Inventario verificado contra el código |
| Govern 2.1 | Dueños por rol, obligatorios en riesgos e inventario |
| Govern 1.5 | Fechas de revisión y evidencia con caducidad |
| Govern 1.7 | Procedimiento de retiro del sistema |

Quedan sin cubrir las subcategorías que dependen de la organización y no del sistema: formación (Govern 2.2), responsabilidad de la dirección (Govern 2.3), diversidad de los equipos (Govern 3.1, Map 1.2) y relación con las comunidades afectadas (Govern 5, Measure 3.3, Measure 4). El código no puede demostrarlas.

## Decisión

**Contexto.** El agente de soporte tiene riesgos de seguridad, privacidad, fiabilidad y calidad, con controles repartidos en los capítulos 4 a 30. La organización necesita saber en todo momento qué está cubierto, por qué control y con qué evidencia.

**Decisión.**

1. El registro de riesgos, el alcance y el inventario viven en el repositorio como JSON, junto al código, y se revisan en pull requests.
2. Cada control cita una prueba y una evidencia con una afirmación literal. `governance.check` se ejecuta en CI y bloquea el merge si falla.
3. Todo ASI de OWASP y todo riesgo de NIST AI 600-1 está en el registro o fuera de alcance con una razón y la condición que lo devuelve al registro.
4. La evidencia caduca a los 90 días: los laboratorios se vuelven a ejecutar al menos una vez por trimestre.
5. El inventario se compara con el código desplegado. Una herramienta o un modelo sin registrar bloquea el despliegue.
6. Existe un kill switch fuera del agente, que deniega escrituras y mantiene lecturas, y un procedimiento de retiro.
7. La matriz de cumplimiento y la tarjeta del sistema se generan desde el repositorio y no se editan a mano.

**Consecuencias.** Volver a ejecutar un laboratorio puede romper el registro si los números cambian, y es intencionado: obliga a revisar la afirmación. Mantener el registro es trabajo de los dueños, no del equipo de cumplimiento.

**Alternativas descartadas.**

- Un registro en una hoja de cálculo: ninguna de las 8 mutaciones se habría detectado.
- Dejar fuera de alcance todo lo que no tiene control (R14, R15): el registro pasaría y mentiría.

## Control

`tests/test_ch31_governance.py`:

- El registro del repositorio pasa la comprobación con el inventario real.
- Cada ASI y cada riesgo de NIST está cubierto o fuera de alcance, y el catálogo del AI RMF tiene 72 subcategorías.
- La matriz y la tarjeta generadas incluyen todas las entradas.
- Sobre un repositorio mínimo, cada tipo de deriva es un error: prueba borrada, evidencia ausente, afirmación ausente, puerta en FAIL, evidencia caducada, revisión vencida, subcategoría inexistente, entrada sin cubrir o con una razón vacía, aceptación sin aprobador o caducada, herramienta sin registrar.
- Las pruebas de los controles se pueden ejecutar desde la comprobación, y una que falla se reporta.
- El kill switch deniega escrituras, mantiene lecturas, audita con la regla `kill-switch` y, al liberarlo, todo vuelve a funcionar.

```bash
cd book && pytest -q tests/test_ch31_governance.py
```

## Ejercicios

1. Cierra R14: añade casos en español y portugués al conjunto del capítulo 27, reporta pass@1 por idioma y añade el control al registro.
2. Cierra R15: activa los filtros de contenido de Bedrock Guardrails, añade sondas y mide los falsos positivos. Borra el guardrail al terminar.
3. Añade un paso a CI que ejecute `governance.check` y publique `compliance-matrix.md` como artefacto.
4. Haz que el kill switch se active solo cuando la tasa de consumo del presupuesto de errores del capítulo 30 supere 14.4. ¿Quién lo libera, y qué queda en la auditoría?
