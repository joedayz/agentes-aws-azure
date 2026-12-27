"""Semantic search only: return the best chunks without calling a generation model."""
import boto3

from config import REGION, load_state

runtime = boto3.client("bedrock-agent-runtime", region_name=REGION)
kb_id = load_state()["kb_id"]

for question in ["How many vacation days do I get?", "What do I do if I lose my laptop with credentials?"]:
    # TODO: call runtime.retrieve() asking for 2 results
    result = runtime.retrieve(
        knowledgeBaseId=kb_id,
        retrievalQuery={"text": question},
        retrievalConfiguration={"vectorSearchConfiguration": {"numberOfResults": 2}},
    )
    raise NotImplementedError
    print(f"Q: {question}")
    for r in result["retrievalResults"]:
        print(f"  score={r['score']:.2f} {r['location']['s3Location']['uri']}")
        print(f"    {r['content']['text'][:90]!r}")
