"""Sequential workflow: a fixed pipeline triage -> responder -> reviewer."""
import asyncio

from agent_framework import Agent
from agent_framework.orchestrations import SequentialBuilder

from config import make_client
from specialists import lookup_invoice, lookup_order, lookup_policy


async def main() -> None:
    triage = Agent(client=make_client(), name="triage",
                   instructions="Classify the message as shipping, billing or policy and restate it in one sentence.")
    responder = Agent(client=make_client(), name="responder",
                      instructions="Answer the request with your tools. Be brief.",
                      tools=[lookup_order, lookup_invoice, lookup_policy])
    reviewer = Agent(client=make_client(), name="reviewer",
                     instructions="Rewrite the previous answer in a friendly tone, at most two sentences. Keep every fact.")

    # >>> SOLUTION: build the workflow with SequentialBuilder(participants=[...]); output_from=[reviewer] is the final answer and intermediate_output_from="all_other" returns the other steps
    workflow = SequentialBuilder(participants=[triage, responder, reviewer],
                                 output_from=[reviewer], intermediate_output_from="all_other").build()
    # <<< SOLUTION

    result = await workflow.run("My order 1002 was charged twice. What is going on?")
    for step in result.get_intermediate_outputs():  # triage and responder
        print(f"[{step.messages[-1].author_name}] {step.text}\n")
    final = result.get_outputs()[-1]                # reviewer
    print(f"[{final.messages[-1].author_name}] (final) {final.text}")


if __name__ == "__main__":
    asyncio.run(main())
