"""Chat completions: a single call, a streamed call, and the cost of reasoning."""
from config import DEPLOYMENT, get_client

client = get_client()

# >>> SOLUTION: call client.chat.completions.create() with a system and a user message and max_completion_tokens=500
response = client.chat.completions.create(
    model=DEPLOYMENT,  # in Azure this is the DEPLOYMENT name, not the model name
    messages=[
        {"role": "system", "content": "You are a concise assistant. Answer in one sentence."},
        {"role": "user", "content": "What is an AI agent?"},
    ],
    max_completion_tokens=500,  # reasoning models count their hidden thinking inside this limit
)
# <<< SOLUTION
print(response.choices[0].message.content)
usage = response.usage
print(f"\ntokens: prompt={usage.prompt_tokens} completion={usage.completion_tokens} "
      f"(reasoning={usage.completion_tokens_details.reasoning_tokens})")

print("\n--- streaming ---")
# >>> SOLUTION: repeat the call with stream=True and print each chunk's delta.content
stream = client.chat.completions.create(
    model=DEPLOYMENT,
    messages=[{"role": "user", "content": "Write a 3-line poem about the cloud."}],
    max_completion_tokens=800,
    stream=True,
)
for chunk in stream:
    if chunk.choices and chunk.choices[0].delta.content:
        print(chunk.choices[0].delta.content, end="", flush=True)
# <<< SOLUTION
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
