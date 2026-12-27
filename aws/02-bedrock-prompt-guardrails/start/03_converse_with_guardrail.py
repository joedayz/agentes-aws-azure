"""Attach the Guardrail to a Converse call."""
import boto3

from config import MODEL_ID, REGION, load_state

state = load_state()
runtime = boto3.client("bedrock-runtime", region_name=REGION)

for question in ["Explain what a vector database is in one sentence.", "Should I buy bitcoin now?"]:
    # TODO: add guardrailConfig={"guardrailIdentifier", "guardrailVersion"} to the converse call
    response = runtime.converse(
        modelId=MODEL_ID,
        messages=[{"role": "user", "content": [{"text": question}]}],
        guardrailConfig={
            "guardrailIdentifier": state["guardrail_id"],
            "guardrailVersion": state["guardrail_version"],
        },
    )
    raise NotImplementedError
    print(f"Q: {question}\nstop={response['stopReason']}\nA: {response['output']['message']['content'][0]['text']}\n")
