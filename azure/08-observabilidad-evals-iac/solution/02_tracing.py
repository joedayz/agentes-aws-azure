"""Send OpenTelemetry traces of the agent to Application Insights."""
import asyncio
import logging

from agent_framework.observability import enable_instrumentation
from azure.monitor.opentelemetry import configure_azure_monitor
from opentelemetry import metrics, trace

from agent_under_test import make_agent
from config import insights_connection_string, tools_used

# >>> SOLUTION: configure_azure_monitor(connection_string=...) and then enable_instrumentation() (without sensitive data)
configure_azure_monitor(
    connection_string=insights_connection_string(),
    disable_logging=True,  # traces and metrics only; Python logs are not exported
)
enable_instrumentation(enable_sensitive_data=False)  # spans, tokens and timings; no prompt or answer text
# <<< SOLUTION

tracer = trace.get_tracer("agents-course")


async def main() -> None:
    agent = make_agent()
    for question in ["Where is order 1001?", "How many vacation days do I have?", "Where is order 1002?"]:
        # One parent span per user request groups the agent, model and tool spans in a single trace.
        with tracer.start_as_current_span("support-request") as span:
            span.set_attribute("course.question_id", question[:30])
            response = await agent.run(question)
            span.set_attribute("course.tools", ",".join(tools_used(response)))
            print(f"trace {format(span.get_span_context().trace_id, '032x')}  tools={tools_used(response)}  {question}")
    # Send pending telemetry and stop the exporters before the interpreter exits. Without this,
    # the exporters try to start threads during shutdown and print "can't create new thread".
    for provider in (trace.get_tracer_provider(), metrics.get_meter_provider()):
        provider.shutdown()
    root = logging.getLogger()  # an OpenTelemetry logging handler may remain attached to the root logger
    for handler in [h for h in root.handlers if type(h).__module__.startswith("opentelemetry")]:
        root.removeHandler(handler)


if __name__ == "__main__":
    asyncio.run(main())
