## Para quién es

Software Architects, Cloud Architects, AI Engineers, Backend Developers, Tech Leads y Engineering Managers que necesitan decidir, construir y operar sistemas con agentes, y justificar esas decisiones ante un CTO.

Los frameworks cambian, los servicios cloud evolucionan y los modelos se reemplazan. Por eso el libro enseña a tomar decisiones de ingeniería: cuándo hace falta un agente y cuándo basta un workflow, cómo se limita su autonomía, cómo se demuestra que funciona, cómo se recupera una ejecución fallida y cómo se controlan los costos.

## El principio rector

> *Deterministic where possible, agentic where necessary, defensible whenever consequential.*

| Parte del principio | Significa | Cómo se comprueba en el libro |
|---|---|---|
| **Deterministic where possible** | Si una regla, una consulta o un flujo fijo resuelve el problema, se usa eso | Cada capítulo compara la solución con agente contra una sin agente |
| **Agentic where necessary** | La autonomía se introduce solo donde aporta algo que se puede medir | La mejora se demuestra con evidencia, no se supone |
| **Defensible whenever consequential** | Toda acción con consecuencias tiene límites, controles y trazabilidad | Pruebas automatizadas que fallan si el control desaparece |

## Cómo usar este manual

El manual reúne la teoría y los laboratorios del libro y del curso. Cada capítulo sigue el mismo orden: qué aprenderás, la teoría necesaria, un repaso y su laboratorio.

| Elemento | Qué encontrarás |
|---|---|
| Teoría | Conceptos, decisiones, tablas comparativas y diagramas |
| Decisión, control y evidencia | En los capítulos de las Partes I y III: qué se eligió y por qué, la prueba automatizada que protege la decisión y la salida real del laboratorio |
| Errores frecuentes | Síntomas habituales y su causa probable, en los capítulos de la Parte II |
| Preguntas de repaso | Para comprobar lo aprendido; las respuestas están en el apéndice C |
| Laboratorio | Objetivo, alcance, carpetas, pasos y verificación |
| Apéndices | Registro de decisiones (ADR), glosario y respuestas |

Una afirmación del libro debe apuntar a una evidencia generada al ejecutar el laboratorio, no a un número recordado. Cuando un capítulo cita una cifra, el archivo `evidence.md` de su carpeta tiene la ejecución que la produjo.

## Materiales de prácticas

Los proyectos están en el repositorio del curso. Clónalo una vez y trabaja desde sus carpetas:

```bash
git clone https://github.com/joedayz/agentes-aws-azure.git
cd agentes-aws-azure
```

| Carpeta | Contenido |
|---|---|
| `aws/NN-tema/start` y `azure/NN-tema/start` | Parte II. Punto de partida con `TODO`: trabaja en ella |
| `aws/NN-tema/solution` y `azure/NN-tema/solution` | Parte II. Resultado final, para comparar cuando termines o te atasques |
| `book/part-1/chNN-*` y `book/part-3/chNN-*` | Partes I y III. Laboratorio (`lab.py`), evidencia y documentos del capítulo |
| `book/agentlab` | Núcleo neutral con adaptadores para Amazon Bedrock y Azure OpenAI |
| `book/tests` | Los controles: pruebas sin nube que se ejecutan en segundos |

No copies el código desde el PDF. Al copiar se puede perder el sangrado, que en Python y en YAML forma parte de la sintaxis. Usa los archivos del repositorio.

## Preparación del entorno

| Herramienta | Versión | Para qué |
|---|---|---|
| Python | 3.12 | Laboratorios, núcleo `agentlab` y pruebas |
| AWS CLI | v2 reciente | Credenciales y recursos de AWS, región `us-east-1` |
| Azure CLI | Reciente | `az login` con una suscripción activa |
| Terraform | 1.9 o superior | Infraestructura como código desde el capítulo 16 |
| Git | Reciente | Descargar los proyectos |

Crea el entorno de Python y comprueba la instalación:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e "book[dev,ops,interop]"
./common/check_env.sh
cd book && pytest
```

Los laboratorios de la Parte I usan Amazon Bedrock (Nova) porque no requieren crear recursos: solo credenciales y acceso al modelo. El núcleo incluye un adaptador para Azure OpenAI con la misma interfaz.

## Convenciones

- Las instrucciones están en español y el código en inglés.
- Cada laboratorio indica su costo estimado y su paso de limpieza.
- La salida de los comandos puede variar en versiones, tiempos e identificadores. Las respuestas de un modelo también varían; por eso los laboratorios repiten las ejecuciones.

<div class="callout"><strong>Los recursos en la nube generan costos.</strong> Crea un presupuesto con alerta en AWS Budgets y en Azure Cost Management antes de empezar, y destruye los recursos al terminar cada laboratorio. Nunca subas credenciales al repositorio: usa variables de entorno o un archivo <code>.env</code>, que git ignora.</div>
