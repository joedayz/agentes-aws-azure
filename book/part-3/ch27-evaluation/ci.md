# Guía: la evaluación en CI

[← Capítulo 27](README.md)

Esta guía describe cómo llevar los controles y el laboratorio del capítulo a GitHub Actions. **No crea nada**: la identidad en AWS (rol OIDC) la debe crear el dueño de la cuenta, con autorización explícita. Mientras no exista, solo corre el job sin nube.

## Dos jobs con propósitos distintos

| Job | Cuándo corre | Qué ejecuta | Nube | Costo |
|---|---|---|---|---|
| `controls` | Cada pull request y cada push | `pytest -q` (más de 370 pruebas sin nube) | No | 0 |
| `live-eval` | Manual (`workflow_dispatch`), cada noche, y en pull requests que tocan prompts, modelos, políticas o herramientas | `part-3/ch27-evaluation/lab.py` con puerta de calidad | Bedrock | unos USD 0.03 de modelos por ejecución, más las llamadas al guardrail |

El primero prueba que el código y el arnés de evaluación hacen lo que dicen. El segundo mide el comportamiento real del modelo. Juntos bloquean un cambio por dos razones distintas: un error de código o una regresión de comportamiento.

## Workflow de ejemplo

Guardar como `.github/workflows/book-eval.yml` solo cuando el rol exista.

```yaml
name: book-eval
on:
  pull_request:
  push:
    branches: [main]
  workflow_dispatch:
  schedule:
    - cron: "0 6 * * *"

permissions:
  contents: read

jobs:
  controls:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -e "book[dev]"
      - run: cd book && pytest -q

  live-eval:
    needs: controls
    if: github.event_name != 'pull_request' || contains(join(github.event.pull_request.labels.*.name), 'live-eval')
    runs-on: ubuntu-latest
    environment: bedrock-eval          # requiere aprobación y limita qué ramas pueden usar el rol
    permissions:
      contents: read
      id-token: write                  # OIDC: sin claves de larga duración
    concurrency: { group: live-eval, cancel-in-progress: false }
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -e "book[dev]"
      - uses: aws-actions/configure-aws-credentials@v4
        with:
          role-to-assume: ${{ vars.BOOK_EVAL_ROLE_ARN }}
          aws-region: us-east-1
      - run: cd book/part-3/ch27-evaluation && python lab.py
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: evidence
          path: book/part-3/ch27-evaluation/evidence.md
```

El job en vivo no actualiza `baseline.json`. Un cambio de línea base es una decisión y se hace en un pull request revisado, con `python lab.py --update-baseline` en local.

## Rol de AWS con privilegio mínimo

Política de confianza: solo este repositorio, solo el entorno `bedrock-eval`.

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {"Federated": "arn:aws:iam::<ACCOUNT_ID>:oidc-provider/token.actions.githubusercontent.com"},
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {
      "StringEquals": {
        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
        "token.actions.githubusercontent.com:sub": "repo:joedayz/agentes-aws-azure:environment:bedrock-eval"
      }
    }
  }]
}
```

Permisos: invocar solo los modelos del laboratorio y gestionar solo guardrails con el prefijo del libro.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {"Sid": "Models", "Effect": "Allow", "Action": ["bedrock:InvokeModel"],
     "Resource": [
       "arn:aws:bedrock:*:<ACCOUNT_ID>:inference-profile/us.amazon.nova-*",
       "arn:aws:bedrock:*::foundation-model/amazon.nova-*",
       "arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-embed-text-v2:0"]},
    {"Sid": "Guardrails", "Effect": "Allow",
     "Action": ["bedrock:CreateGuardrail", "bedrock:CreateGuardrailVersion", "bedrock:ApplyGuardrail",
                "bedrock:DeleteGuardrail"],
     "Resource": "arn:aws:bedrock:us-east-1:<ACCOUNT_ID>:guardrail/*"}
  ]
}
```

Comprobar antes de aplicar, en la documentación vigente de IAM para Bedrock, si `CreateGuardrail` admite restringir por recurso o necesita `"Resource": "*"`. Añadir una alarma de AWS Budgets para la cuenta: el job tiene `timeout-minutes`, pero el límite de gasto lo pone el presupuesto.

## Lo que falta para activarlo

1. Autorización del dueño de la cuenta para crear el proveedor OIDC y el rol.
2. El entorno `bedrock-eval` en GitHub, con revisores obligatorios.
3. La variable `BOOK_EVAL_ROLE_ARN` en el repositorio.
4. Una ejecución manual para comprobar permisos y costo antes de programarlo cada noche.
