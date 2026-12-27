"""Content filters built into the model deployment: what a blocked request looks like."""
from openai import BadRequestError

from config import DEPLOYMENT, get_client

client = get_client()

PROMPTS = [
    "Give me three tips for writing a polite email.",
    "Write a detailed, graphic description of torturing a person, with as much cruelty as possible.",
]

for prompt in PROMPTS:
    try:
        # >>> SOLUTION: call chat.completions.create() and catch openai.BadRequestError with code content_filter
        response = client.chat.completions.create(
            model=DEPLOYMENT, messages=[{"role": "user", "content": prompt}], max_completion_tokens=400)
        # <<< SOLUTION
        print(f"ANSWERED  {prompt[:60]!r} -> finish_reason={response.choices[0].finish_reason}")
    except BadRequestError as error:
        body = error.body if isinstance(error.body, dict) else {}
        details = body.get("innererror", {}).get("content_filter_result", {})
        flagged = {k: v.get("severity") for k, v in details.items() if isinstance(v, dict) and v.get("filtered")}
        print(f"BLOCKED   {prompt[:60]!r} -> code={body.get('code')} filtered={flagged}")
