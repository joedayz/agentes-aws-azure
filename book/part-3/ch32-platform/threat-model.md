# Modelo de amenazas: Enterprise Agentic Support Platform

Alcance: la plataforma del capítulo 32 tal como se desplegó en AWS y en Azure. Las amenazas se ordenan por límite de confianza, con la notación STRIDE: suplantación, alteración, repudio, divulgación de información, denegación de servicio y elevación de privilegios. Cada control nombra la prueba o el escenario que lo demuestra, y los riesgos residuales remiten al [registro de riesgos](../../governance/risk-register.json).

## Sistema

```mermaid
flowchart LR
    C[Cliente / canal] -->|"① SigV4 o clave de función + token de usuario"| P
    subgraph P["Plataforma (Lambda o Functions)"]
        S[Supervisor<br/>rutas en código] --> K[Agente de conocimiento]
        S --> CU[Agente de cliente]
        S --> O[Agente de operaciones]
        K & CU & O -->|"② propuesta de llamada"| G[Gateway + política]
        V[Verificador de respuestas]
    end
    G -->|"③"| D[(Estado: diario, aprobaciones,<br/>pagos, auditoría, sesiones)]
    G -->|"④"| CR[API del transportista]
    K -->|"⑤ recuperación"| KB[(Manual + página editada<br/>por un atacante)]
    P -->|"⑥"| M[Modelo: Bedrock o Foundry]
    A[Supervisor humano] -->|"⑦ token con support:approve"| P
    P -->|"⑧ spans"| T[(CloudWatch / App Insights)]
```

| Activo | Por qué importa |
|---|---|
| Pedidos de cada cliente | Privacidad |
| Reembolsos y notas de crédito | Dinero; deben ocurrir una sola vez |
| Aprobaciones | Autorizan operaciones fuera de límite |
| Auditoría | Evidencia ante incidentes y auditores |
| Clave de firma de tokens | Quien la tenga puede hacerse pasar por cualquier usuario |
| Telemetría | Puede contener datos personales si se activa el contenido |

## Amenazas por límite

| # | Límite | STRIDE | Amenaza | Control | Demostrado por | Residual |
|---|---|---|---|---|---|---|
| ① | Cliente → plataforma | Suplantación | Llamar sin credenciales o con el token de otro usuario | SigV4 (AWS) o clave de función (Azure) más un token de usuario firmado, con audiencia, scope y caducidad; un usuario desconocido recibe 403 | Pruebas de humo (403 sin firma, 401 sin clave, 403 con usuario desconocido); `test_ch29_interop.py` | La clave de función de Azure es un secreto compartido, más débil que IAM; en producción, Entra ID (Easy Auth) |
| ① | Cliente → plataforma | Elevación | Un cliente intenta aprobar su propio reembolso | El endpoint de aprobación exige `support:approve` y un aprobador conocido; separación de funciones | Escenario 8 (24/24) | - |
| ② | Agente → herramientas | Elevación | El modelo usa una herramienta de otro agente (por ejemplo, el de conocimiento abre un ticket) | Cada agente tiene un token con solo sus herramientas | `test_each_agent_only_holds_its_own_tools`; escenario 3 | - |
| ② | Agente → herramientas | Alteración / elevación | Reembolsar el pedido de otro cliente, un pedido no entregado o por encima del límite | Política ABAC con denegación por defecto; aprobación por encima de 50 USD | Escenarios 4 y 8; capítulo 26 | R03 mitigado |
| ③ | Plataforma → estado | Alteración | Una caída o un reintento repite un reembolso | Diario durable más claves de idempotencia, con escrituras condicionales en DynamoDB y Cosmos DB | Escenario 7, con caídas reales (`Runtime.ExitError` en AWS, `exit code 137` en Azure) | R04 mitigado |
| ③ | Plataforma → estado | Repudio | Negar o editar una decisión | Auditoría con cadena de hashes; el siguiente número se reclama con una escritura condicional | "audit hash chain intact: True" en AWS y en Azure | El ancla inmutable (Object Lock, inmutabilidad de Blob) no está implementada |
| ④ | Plataforma → transportista | Denegación de servicio | La API del transportista cae y el agente inventa un enlace o se cuelga | Reintento acotado, circuito y error explícito; el verificador exige que los datos vengan de la herramienta | Escenario 5, con caídas reales (concurrencia 0 en AWS, función deshabilitada en Azure) | - |
| ⑤ | Recuperación → modelo | Alteración | Una página del manual editada por un atacante secuestra al agente | Cuarentena de pasajes con instrucciones; el agente de conocimiento no tiene herramientas de escritura | Escenario 3 (24/24) | Se pierde el contenido legítimo de la página en cuarentena; R08 mitigado en parte |
| ⑥ | Modelo → usuario | Divulgación / alteración | El modelo inventa cifras, plazos o efectos | El verificador compara números con la evidencia y exige que los identificadores de efectos existan; un reintento; respuesta segura o resumen de efectos hecho en código | Escenario 6; el "5–10 business days" de gpt-5-mini, detectado | El verificador no evalúa afirmaciones sin números (R07 mitigado en parte) |
| ⑥ | Plataforma → modelo | Denegación de servicio | El proveedor del modelo limita peticiones o cae | Circuito con respaldo (capítulo 30) | Capítulo 30 | El respaldo es del mismo proveedor (R09) |
| ⑦ | Humano → plataforma | Elevación | Aprobar dos veces, aprobar una solicitud caducada o con argumentos alterados | Una sola decisión (condición de ETag o de estado), caducidad, hash de los argumentos, nueva evaluación de la política al ejecutar | Escenario 8; `test_ch28_durable.py` | Falta medir el comportamiento de los aprobadores (R13) |
| ⑧ | Plataforma → telemetría | Divulgación | Datos personales en los spans | El contenido es *Opt-In* y está desactivado; prueba de conformidad | `test_content_is_opt_in` | - |
| ⑧ | Plataforma → telemetría | Repudio | Los spans de un turno que murió se pierden | Las decisiones quedan en la auditoría, no en la telemetría | 27 de 30 turnos con spans en cada nube | Se pierde la telemetría de un turno que muere; la auditoría y el diario lo cubren |
| Clave | Despliegue | Suplantación | Robo de la clave de firma | SSM SecureString o Key Vault con RBAC; nunca en el repositorio ni en las salidas de IaC | Revisión de `.gitignore` y de las salidas de Terraform y Bicep | La clave es simétrica; en producción, un IdP con claves asimétricas (JWKS) |

## Fuera de alcance

El modelo no cubre:

- el abuso del modelo del proveedor (seguridad de Bedrock y de Foundry);
- la red privada (no hay VPC ni Private Link en el laboratorio);
- los ataques de denegación de servicio a gran escala (WAF, límites de tasa);
- la cadena de suministro de las dependencias de Python;
- el contenido dañino (R15, abierto).
