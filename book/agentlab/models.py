"""Provider-neutral model interface.

A model receives messages and tool schemas and returns either text or tool calls. The rest of the
library only depends on this interface, so a lab can switch between a scripted model (tests, no cloud),
Amazon Bedrock or Azure OpenAI without changing the agent code.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class Message:
    role: str                                   # "system" | "user" | "assistant" | "tool"
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None             # for role == "tool"


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(self.input_tokens + other.input_tokens, self.output_tokens + other.output_tokens)


@dataclass
class ModelResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
    latency_ms: float = 0.0
    model_id: str = ""


class Model(Protocol):
    model_id: str

    def complete(self, messages: list[Message], tools: list[dict] | None = None, max_tokens: int = 800,
                 temperature: float | None = None, tool_choice: str | None = None) -> ModelResponse: ...
    # tool_choice: None lets the model decide; a tool name forces that tool (structured output).


# ---------- Scripted model: deterministic, for tests and offline labs ----------

class ScriptedModel:
    """Returns pre-defined responses. A rule receives the messages and returns a ModelResponse or None.

    Rules are tried in order; the first that answers wins. Token usage is estimated as words.
    """

    def __init__(self, rules: list[Callable[[list[Message]], ModelResponse | None]], model_id: str = "scripted"):
        self.rules = rules
        self.model_id = model_id
        self.calls = 0

    def complete(self, messages, tools=None, max_tokens=800, temperature=None, tool_choice=None) -> ModelResponse:
        self.calls += 1
        for rule in self.rules:
            response = rule(messages)
            if response is not None:
                words_in = sum(len(m.content.split()) for m in messages)
                response.usage = Usage(words_in, len(response.text.split()) + 5 * len(response.tool_calls))
                response.model_id = self.model_id
                return response
        return ModelResponse(text="I do not know.", model_id=self.model_id)


# ---------- Amazon Bedrock (Converse API) ----------

class BedrockModel:
    """Adapter for the Bedrock Converse API. Credentials come from the standard AWS chain (no keys in code)."""

    def __init__(self, model_id: str = "us.amazon.nova-lite-v1:0", region: str = "us-east-1", client=None):
        import boto3

        self.model_id = model_id
        self.client = client or boto3.client("bedrock-runtime", region_name=region)

    @staticmethod
    def _to_bedrock(messages: list[Message]) -> tuple[list[dict], list[dict]]:
        system = [{"text": m.content} for m in messages if m.role == "system"]
        out: list[dict] = []
        for m in messages:
            if m.role == "system":
                continue
            if m.role == "tool":
                block = {"toolResult": {"toolUseId": m.tool_call_id, "content": [{"text": m.content}]}}
                if out and out[-1]["role"] == "user" and all("toolResult" in b for b in out[-1]["content"]):
                    out[-1]["content"].append(block)     # all results of one turn go in one user message
                else:
                    out.append({"role": "user", "content": [block]})
            elif m.role == "assistant":
                content = [{"text": m.content}] if m.content else []
                content += [{"toolUse": {"toolUseId": c.id, "name": c.name, "input": c.arguments}} for c in m.tool_calls]
                out.append({"role": "assistant", "content": content})
            else:
                out.append({"role": "user", "content": [{"text": m.content}]})
        return system, out

    def complete(self, messages, tools=None, max_tokens=800, temperature=None, tool_choice=None) -> ModelResponse:
        system, converse_messages = self._to_bedrock(messages)
        request: dict[str, Any] = {"modelId": self.model_id, "messages": converse_messages,
                                   "inferenceConfig": {"maxTokens": max_tokens}}
        if temperature is not None:
            request["inferenceConfig"]["temperature"] = temperature
        if system:
            request["system"] = system
        if tools:
            request["toolConfig"] = {"tools": [{"toolSpec": {"name": t["name"], "description": t["description"],
                                                             "inputSchema": {"json": t["parameters"]}}} for t in tools]}
            if tool_choice:
                request["toolConfig"]["toolChoice"] = {"tool": {"name": tool_choice}}
        start = time.perf_counter()
        raw = self.client.converse(**request)
        latency = (time.perf_counter() - start) * 1000
        blocks = raw["output"]["message"]["content"]
        text = "".join(b.get("text", "") for b in blocks)
        calls = [ToolCall(b["toolUse"]["toolUseId"], b["toolUse"]["name"], b["toolUse"]["input"])
                 for b in blocks if "toolUse" in b]
        usage = Usage(raw["usage"]["inputTokens"], raw["usage"]["outputTokens"])
        return ModelResponse(text=_strip_reasoning(text), tool_calls=calls, usage=usage, latency_ms=latency,
                             model_id=self.model_id)


# ---------- Azure OpenAI (chat completions) ----------

class AzureOpenAIModel:
    """Adapter for Azure OpenAI chat completions with Entra ID (no API keys)."""

    def __init__(self, endpoint: str, deployment: str, api_version: str = "2025-04-01-preview", client=None,
                 reasoning_effort: str | None = None):
        """reasoning_effort: for reasoning models (gpt-5 family) the hidden reasoning tokens count against
        max_completion_tokens and are billed as output; "minimal" or "low" keeps them small."""
        self.reasoning_effort = reasoning_effort
        self.reasoning_tokens = 0
        if client is None:
            from azure.identity import DefaultAzureCredential, get_bearer_token_provider
            from openai import AzureOpenAI

            token = get_bearer_token_provider(DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default")
            client = AzureOpenAI(azure_endpoint=endpoint, azure_ad_token_provider=token, api_version=api_version)
        self.client = client
        self.model_id = deployment

    @staticmethod
    def _to_openai(messages: list[Message]) -> list[dict]:
        out = []
        for m in messages:
            if m.role == "tool":
                out.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": m.content})
            elif m.role == "assistant" and m.tool_calls:
                out.append({"role": "assistant", "content": m.content or None, "tool_calls": [
                    {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": json.dumps(c.arguments)}}
                    for c in m.tool_calls]})
            else:
                out.append({"role": m.role, "content": m.content})
        return out

    def complete(self, messages, tools=None, max_tokens=800, temperature=None, tool_choice=None) -> ModelResponse:
        request: dict[str, Any] = {"model": self.model_id, "messages": self._to_openai(messages),
                                   "max_completion_tokens": max_tokens}
        if tools:
            request["tools"] = [{"type": "function", "function": t} for t in tools]
            if tool_choice:
                request["tool_choice"] = {"type": "function", "function": {"name": tool_choice}}
        if temperature is not None:
            request["temperature"] = temperature
        if self.reasoning_effort:
            request["reasoning_effort"] = self.reasoning_effort
        start = time.perf_counter()
        raw = self.client.chat.completions.create(**request)
        details = getattr(raw.usage, "completion_tokens_details", None)
        self.reasoning_tokens += getattr(details, "reasoning_tokens", 0) or 0
        latency = (time.perf_counter() - start) * 1000
        message = raw.choices[0].message
        calls = [ToolCall(c.id, c.function.name, json.loads(c.function.arguments or "{}")) for c in message.tool_calls or []]
        return ModelResponse(text=message.content or "", tool_calls=calls,
                             usage=Usage(raw.usage.prompt_tokens, raw.usage.completion_tokens),
                             latency_ms=latency, model_id=self.model_id)


def _strip_reasoning(text: str) -> str:
    """Some models (Nova) wrap their reasoning in <thinking> tags and the answer in <response> tags."""
    import re

    text = re.sub(r"<thinking>.*?</thinking>", "", text, flags=re.S)
    return re.sub(r"</?response>", "", text).strip()
