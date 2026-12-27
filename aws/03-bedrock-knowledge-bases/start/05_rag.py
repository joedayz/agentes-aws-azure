"""RAG: retrieve and generate an answer with citations."""
import boto3

from config import GEN_MODEL_ID, REGION, load_state

runtime = boto3.client("bedrock-agent-runtime", region_name=REGION)
kb_id = load_state()["kb_id"]

# TODO: call runtime.retrieve_and_generate() with type KNOWLEDGE_BASE and the generation model ARN
response = runtime.retrieve_and_generate(
    input={"text": "How many days per week can I work remotely and how much is the internet stipend?"},
    retrieveAndGenerateConfiguration={
        "type": "KNOWLEDGE_BASE",
        "knowledgeBaseConfiguration": {
            "knowledgeBaseId": kb_id,
            "modelArn": f"arn:aws:bedrock:{REGION}:{boto3.client('sts').get_caller_identity()['Account']}:inference-profile/{GEN_MODEL_ID}",
        },
    },
)
raise NotImplementedError
print(response["output"]["text"])
for citation in response["citations"]:
    for ref in citation["retrievedReferences"]:
        print("source:", ref["location"]["s3Location"]["uri"])
