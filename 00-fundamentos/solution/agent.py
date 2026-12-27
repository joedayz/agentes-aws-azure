"""Minimal agent loop (ReAct style) with a fake LLM. No cloud account needed."""

import ast
import operator
import re
from datetime import datetime, timezone

# ---------- Tools ----------

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def calculator(expression: str) -> str:
    """Safely evaluate a basic arithmetic expression."""

    def _eval(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
        raise ValueError("unsupported expression")

    return str(_eval(ast.parse(expression, mode="eval").body))


def get_time() -> str:
    """Return the current UTC time."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


TOOLS = {"calculator": calculator, "get_time": get_time}


# ---------- Fake LLM ----------

def fake_llm(messages: list[dict]) -> dict:
    """Stand-in for a real model. Returns either a tool call or a final answer.

    Real models (Bedrock, Azure OpenAI) return the same two kinds of output.
    """
    last = messages[-1]

    if last["role"] == "tool":
        return {"type": "final", "text": f"The result is: {last['content']}"}

    question = last["content"]
    if "time" in question.lower():
        return {"type": "tool_call", "name": "get_time", "args": {}}

    match = re.search(r"\d+(?:\s*[-+*/]\s*\d+)+", question)
    if match:
        return {"type": "tool_call", "name": "calculator", "args": {"expression": match.group()}}

    return {"type": "final", "text": "I can only do math and tell the time."}


# ---------- Agent loop ----------

def run_agent(question: str, max_steps: int = 5) -> str:
    messages = [{"role": "user", "content": question}]

    for step in range(1, max_steps + 1):
        decision = fake_llm(messages)

        if decision["type"] == "final":
            return decision["text"]

        name, args = decision["name"], decision["args"]
        print(f"  step {step}: model asks for tool '{name}' with {args}")
        result = TOOLS[name](**args)
        messages.append({"role": "tool", "name": name, "content": result})

    return "Stopped: max steps reached."


if __name__ == "__main__":
    for q in ["What is 12 * 7 + 4?", "What time is it?", "Tell me a joke"]:
        print(f"Q: {q}")
        print(f"A: {run_agent(q)}\n")
