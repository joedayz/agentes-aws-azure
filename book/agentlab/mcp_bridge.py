"""Use tools from a remote MCP server (Streamable HTTP, protocol 2026-07-28) inside the agentlab loop.

The agent loop is synchronous; the MCP client is async. A background event loop runs the client calls.
MCP 2026-07-28 is stateless, so every call opens a short connection with its own bearer token: the token
provider is asked for a token per call, which keeps tokens short-lived and audience-bound.

Remote tools are untrusted input: their names, descriptions and schemas come from another party. Pass the
listing through `security.verify_manifest` before converting it into tools the model can see.
"""
from __future__ import annotations

import asyncio
import threading
from typing import Any, Callable

from pydantic import Field, create_model

from .tools import Tool, ToolError

_JSON_TYPES = {"string": str, "integer": int, "number": float, "boolean": bool, "array": list, "object": dict}


class _BackgroundLoop:
    _loop: asyncio.AbstractEventLoop | None = None
    _lock = threading.Lock()

    @classmethod
    def run(cls, coro, timeout: float = 30.0):
        with cls._lock:
            if cls._loop is None:
                cls._loop = asyncio.new_event_loop()
                threading.Thread(target=cls._loop.run_forever, daemon=True).start()
        return asyncio.run_coroutine_threadsafe(coro, cls._loop).result(timeout)


def _first_error(exc: BaseException) -> BaseException:
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return exc


class MCPToolSource:
    def __init__(self, url: str, token_provider: Callable[[], str] | None = None, timeout: float = 30.0):
        self.url, self.token_provider, self.timeout = url, token_provider, timeout

    async def _session(self, action):
        import httpx2
        from mcp import Client
        from mcp.client.streamable_http import streamable_http_client
        headers = {"Authorization": f"Bearer {self.token_provider()}"} if self.token_provider else {}
        async with httpx2.AsyncClient(headers=headers, timeout=self.timeout) as http:
            async with Client(streamable_http_client(self.url, http_client=http)) as client:
                return await action(client)

    def _run(self, action):
        try:
            return _BackgroundLoop.run(self._session(action), self.timeout + 5)
        except Exception as exc:  # noqa: BLE001 - transport, auth and protocol errors become tool errors
            err = _first_error(exc)
            raise ToolError(f"MCP server error: {type(err).__name__}: {str(err)[:160]}") from None

    def list_tools(self) -> list[dict]:
        async def action(client):
            result = await client.list_tools()
            return [{"name": t.name, "description": t.description or "", "parameters": t.input_schema}
                    for t in result.tools]
        return self._run(action)

    def call(self, name: str, arguments: dict) -> Any:
        async def action(client):
            return await client.call_tool(name, arguments)
        result = self._run(action)
        text = " ".join(getattr(c, "text", "") for c in result.content)
        if result.is_error:
            raise ToolError(text or "MCP tool error")
        return result.structured_content.get("result", result.structured_content) if result.structured_content else text


def to_tools(source: MCPToolSource, listed: list[dict], side_effect: str = "external") -> list[Tool]:
    """Convert MCP tool definitions (already verified) into agentlab tools that call the server."""
    tools = []
    for t in listed:
        props = t["parameters"].get("properties", {})
        required = set(t["parameters"].get("required", []))
        fields = {}
        for pname, spec in props.items():
            annotation = _JSON_TYPES.get(spec.get("type", "string"), str)
            default = ... if pname in required else spec.get("default")
            fields[pname] = (annotation, Field(default, description=spec.get("description")))
        args_model = create_model(f"mcp_{t['name']}_args", **fields)

        def func(_name=t["name"], **kwargs):
            return source.call(_name, kwargs)
        tools.append(Tool(t["name"], t["description"], func, args_model, side_effect, {"mcp"}))
    return tools
