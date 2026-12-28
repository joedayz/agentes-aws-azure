"""Middleware: code that runs around every tool call. Used here for an audit log and a safety guard."""
import asyncio
import re
import time

from agent_framework import Agent, FunctionInvocationContext, function_middleware

from config import make_client, tools_used
from tools import create_support_ticket, get_order_status

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
audit_log: list[dict] = []


# >>> SOLUTION: a function middleware that times each call (before and after await call_next()) and appends name, arguments and duration to audit_log
@function_middleware
async def audit(context: FunctionInvocationContext, call_next) -> None:
    start = time.perf_counter()
    await call_next()  # runs the tool (and any later middleware)
    audit_log.append({
        "tool": context.function.name,
        "arguments": dict(context.arguments),
        "ms": round((time.perf_counter() - start) * 1000, 1),
    })
# <<< SOLUTION


# >>> SOLUTION: a function middleware that, for create_support_ticket, refuses summaries with an email address by setting context.result and NOT calling call_next()
@function_middleware
async def no_pii_in_tickets(context: FunctionInvocationContext, call_next) -> None:
    if context.function.name == "create_support_ticket" and EMAIL.search(str(context.arguments.get("summary", ""))):
        context.result = {"error": "Rejected: ticket summaries must not contain email addresses. Remove it and retry."}
        return  # call_next() is never called, so the tool does not run
    await call_next()
# <<< SOLUTION


async def main() -> None:
    agent = Agent(
        client=make_client(),
        instructions="You are a support assistant. Use the tools. Copy the user's words into ticket summaries. Be brief.",
        tools=[get_order_status, create_support_ticket],
        middleware=[audit, no_pii_in_tickets],  # order matters: audit wraps the guard
    )
    for question in [
        "Where is order 1002?",
        "Open a ticket with this exact summary: 'refund to ana@example.com for order 1002'.",
    ]:
        response = await agent.run(question)
        print(f"Q: {question}\n   tools: {tools_used(response)}\n   A: {response.text}\n")

    print("audit log:")
    for entry in audit_log:
        print("  ", entry)


if __name__ == "__main__":
    asyncio.run(main())
