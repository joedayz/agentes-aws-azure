# 00 - Fundamentos: qué es un agente

[Índice](../INDEX.md) |  | [Siguiente →](../aws/01-bedrock-modelos/README.md)


Costo: USD 0. No usa AWS ni Azure. Limpieza: no aplica.

## Objetivo

Entender el ciclo de un agente construyendo uno mínimo en Python. Un modelo falso reemplaza al LLM. En las lecciones siguientes lo cambias por Bedrock y Azure OpenAI, y el ciclo es el mismo.

## Conceptos

Un agente es un LLM dentro de un ciclo. En cada vuelta el modelo decide entre responder o pedir una herramienta (tool). El código ejecuta la herramienta y le devuelve el resultado.

```mermaid
flowchart LR
    U[Usuario] -->|pregunta| A[Agente<br/>código Python]
    A -->|mensajes + tools| M[LLM]
    M -->|decisión| A
    A -->|ejecuta| T[Tools<br/>calculator, get_time]
    T -->|resultado| A
    A -->|respuesta final| U
```

## Ciclo paso a paso

```mermaid
sequenceDiagram
    participant U as Usuario
    participant A as Agente
    participant M as LLM
    participant T as Tool
    U->>A: What is 12 * 7 + 4?
    loop hasta respuesta final o max_steps
        A->>M: messages
        alt el modelo pide una tool
            M-->>A: tool_call(calculator, "12 * 7 + 4")
            A->>T: ejecutar
            T-->>A: 88
            Note over A: agrega el resultado a messages
        else el modelo responde
            M-->>A: final("The result is: 88")
        end
    end
    A-->>U: The result is: 88
```

## Componentes

| Pieza | En este código | En las nubes |
|-------|----------------|--------------|
| Modelo | `fake_llm` | Bedrock, Azure OpenAI |
| Tools | `calculator`, `get_time` | Lambda, Functions, APIs |
| Memoria | lista `messages` | AgentCore Memory, threads de Foundry |
| Ciclo | `run_agent` | Bedrock Agents, Foundry Agent Service, Strands |

## Paso a paso

1. Abre `start/agent.py`. Las tools y el modelo falso ya están escritos.
2. Completa los tres TODO dentro de `run_agent`:
   1. Llamar a `fake_llm(messages)`.
   2. Devolver el texto si la decisión es `final`.
   3. Ejecutar la tool pedida y agregar su resultado a `messages`.
3. Ejecuta:

   ```bash
   cd 00-fundamentos/start
   python3 agent.py
   ```

4. Salida esperada:

   ```
   Q: What is 12 * 7 + 4?
     step 1: model asks for tool 'calculator' with {'expression': '12 * 7 + 4'}
   A: The result is: 88
   ```

5. Compara con `solution/agent.py` si algo no coincide.

## Ejercicios

- Agrega una tool `reverse_text` y haz que `fake_llm` la use.
- Baja `max_steps` a 1 y observa qué pasa con la pregunta de la calculadora.
- Cambia `calculator` para que acepte potencias. Revisa por qué se usa `ast` y no `eval`.

## Seguridad

`eval` sobre texto que genera un modelo permite ejecutar código arbitrario. Las tools deben validar sus argumentos, igual que cualquier entrada no confiable.
