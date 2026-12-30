"""Tools with a schema derived from type hints, argument validation and explicit side-effect metadata.

The model chooses the arguments, so arguments are untrusted input: every call is validated against the
schema before the function runs, and errors are returned to the model instead of raising.
"""
from __future__ import annotations

import contextvars
import inspect
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Literal, get_type_hints

from pydantic import BaseModel, ValidationError, create_model


class ToolError(Exception):
    """An expected failure that the model should read (for example: order not found)."""


@dataclass
class Tool:
    name: str
    description: str
    func: Callable[..., Any]
    args_model: type[BaseModel]
    side_effect: Literal["none", "write", "external"] = "none"   # used by policies in later chapters
    tags: set[str] = field(default_factory=set)

    @property
    def schema(self) -> dict:
        params = self.args_model.model_json_schema()
        params.pop("title", None)
        for prop in params.get("properties", {}).values():
            prop.pop("title", None)
        params["additionalProperties"] = False
        return {"name": self.name, "description": self.description, "parameters": params}

    def invoke(self, arguments: dict[str, Any]) -> dict:
        """Validate and run. Always returns a JSON-serializable dict: {"ok": ..., "result" | "error": ...}."""
        try:
            args = self.args_model.model_validate(arguments)
        except ValidationError as error:
            fields = [".".join(map(str, e["loc"])) or "arguments" for e in error.errors()]
            return {"ok": False, "error": f"invalid arguments: {', '.join(fields)}"}
        try:
            return {"ok": True, "result": self.func(**args.model_dump())}
        except ToolError as error:
            return {"ok": False, "error": str(error)}


def tool(_func=None, *, name: str | None = None, side_effect: str = "none", tags: set[str] | None = None):
    """Decorator. The docstring first paragraph is the description; `Args:` lines describe the parameters."""

    def wrap(func):
        hints = get_type_hints(func, include_extras=True)
        doc = inspect.getdoc(func) or ""
        description = doc.split("\n\n")[0].strip()
        arg_docs = {}
        if "Args:" in doc:
            for line in doc.split("Args:", 1)[1].splitlines():
                if ":" in line:
                    key, _, text = line.strip().partition(":")
                    arg_docs[key.strip()] = text.strip()
        fields = {}
        for pname, param in inspect.signature(func).parameters.items():
            annotation = hints.get(pname, str)
            default = ... if param.default is inspect.Parameter.empty else param.default
            from pydantic import Field
            fields[pname] = (annotation, Field(default, description=arg_docs.get(pname)))
        args_model = create_model(f"{func.__name__}_args", **fields)
        return Tool(name or func.__name__, description, func, args_model, side_effect, set(tags or ()))

    return wrap(_func) if _func else wrap


# The idempotency key of the current call, set by the system that runs the call (chapter 28: the durable
# runner sets "<run>/<step>"), never chosen by the model. Write tools that talk to real systems pass it on.
IDEMPOTENCY_KEY: contextvars.ContextVar[str | None] = contextvars.ContextVar("idempotency_key", default=None)


def current_idempotency_key() -> str | None:
    return IDEMPOTENCY_KEY.get()


class IdempotencyStore:
    """Remembers the result of a write by key, so a retried call returns the first result instead of acting twice."""

    def __init__(self):
        self._results: dict[str, Any] = {}
        self.duplicates = 0

    def run(self, key: str, action: Callable[[], Any]) -> Any:
        if key in self._results:
            self.duplicates += 1
            return self._results[key]
        result = action()
        self._results[key] = result
        return result


def idempotent(t: Tool, store: IdempotencyStore, key_fields: list[str] | None = None) -> Tool:
    """Wrap a write tool: calls with the same key fields (all arguments by default) run only once."""

    def func(**kwargs):
        fields = key_fields or sorted(kwargs)
        key = t.name + ":" + json.dumps({f: kwargs.get(f) for f in fields}, sort_keys=True, default=str)
        return store.run(key, lambda: t.func(**kwargs))

    return Tool(t.name, t.description, func, t.args_model, t.side_effect, t.tags | {"idempotent"})


class ToolRegistry:
    def __init__(self, tools: list[Tool] | None = None):
        self._tools: dict[str, Tool] = {}
        for t in tools or []:
            self.add(t)

    def add(self, t: Tool) -> None:
        if t.name in self._tools:
            raise ValueError(f"duplicate tool name: {t.name}")
        self._tools[t.name] = t

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def __iter__(self):
        return iter(self._tools.values())

    def __len__(self):
        return len(self._tools)

    def schemas(self) -> list[dict]:
        return [t.schema for t in self._tools.values()]

    def invoke(self, name: str, arguments: dict) -> dict:
        t = self._tools.get(name)
        if t is None:
            return {"ok": False, "error": f"unknown tool: {name}"}   # models do invent tool names
        return t.invoke(arguments)


def to_text(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False, default=str)
