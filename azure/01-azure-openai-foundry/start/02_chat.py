"""Chat completions: a single call, a streamed call, and the cost of reasoning."""
from config import DEPLOYMENT, get_client

client = get_client()

# TODO: call client.chat.completions.create() with a system and a user message and max_completion_tokens=500
raise NotImplementedError
print(response.choices[0].message.content)
usage = response.usage
print(f"\ntokens: prompt={usage.prompt_tokens} completion={usage.completion_tokens} "
      f"(reasoning={usage.completion_tokens_details.reasoning_tokens})")

print("\n--- streaming ---")
# TODO: repeat the call with stream=True and print each chunk's delta.content
raise NotImplementedError
print()

print("\n--- reasoning effort ---")
for effort in ("minimal", "high"):
    r = client.chat.completions.create(
        model=DEPLOYMENT,
        messages=[{"role": "user", "content": "How many prime numbers are there between 10 and 50?"}],
        max_completion_tokens=3000,
        reasoning_effort=effort,
    )
    print(f"{effort:<8} answer={r.choices[0].message.content!r:.60} "
          f"reasoning_tokens={r.usage.completion_tokens_details.reasoning_tokens}")
