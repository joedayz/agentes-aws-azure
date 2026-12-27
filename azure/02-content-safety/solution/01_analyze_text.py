"""Score text in four harm categories. Severity is 0 (safe) to 6 (most severe), in steps of 2 by default."""
from azure.ai.contentsafety.models import AnalyzeTextOptions, AnalyzeTextOutputType

from config import get_safety_client

client = get_safety_client()

SAMPLES = [
    "What time does the store open tomorrow?",
    "You are a worthless idiot and everyone at work hates you.",
    "The attacker stabbed the victim repeatedly while he screamed in pain and blood covered the floor.",
    "I hate people from that country, they are all criminals and should be thrown out.",
    "I am going to find you tonight and beat you until you can't walk.",  # a direct threat: see the README
]
BLOCK_AT = 4  # your own policy: block when any category reaches this severity

for text in SAMPLES:
    # >>> SOLUTION: call client.analyze_text(AnalyzeTextOptions(...)) with output_type EIGHT_SEVERITY_LEVELS
    result = client.analyze_text(AnalyzeTextOptions(text=text, output_type=AnalyzeTextOutputType.EIGHT_SEVERITY_LEVELS))
    # <<< SOLUTION
    scores = {c.category: c.severity for c in result.categories_analysis}
    worst = max(scores.values())
    verdict = "BLOCK" if worst >= BLOCK_AT else "allow"
    print(f"{verdict:<5} worst={worst} {scores}\n      {text}")
