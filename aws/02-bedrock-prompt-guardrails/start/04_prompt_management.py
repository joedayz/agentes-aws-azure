"""Store a prompt template in Bedrock Prompt Management and call it by ARN."""
import boto3

from config import MODEL_ID, PROMPT_NAME, REGION, load_state, save_state

agent = boto3.client("bedrock-agent", region_name=REGION)
runtime = boto3.client("bedrock-runtime", region_name=REGION)

if "prompt_id" not in load_state():
    # TODO: call agent.create_prompt() with one TEXT variant that has a {{text}} input variable, then create_prompt_version()
    prompt = agent.create_prompt(
        name=PROMPT_NAME,
        defaultVariant="default",
        variants=[
            {
                "name": "default",
                "templateType": "TEXT",
                "modelId": MODEL_ID,
                "templateConfiguration": {
                    "text": {
                        "text": "Summarize the following text in exactly one sentence:\n\n{{text}}",
                        "inputVariables": [{"name": "text"}],
                    }
                },
                "inferenceConfiguration": {"text": {"maxTokens": 200, "temperature": 0.2}},
            }
        ],
    )
    version = agent.create_prompt_version(promptIdentifier=prompt["id"])
    raise NotImplementedError
    save_state(prompt_id=prompt["id"], prompt_arn=version["arn"])

arn = load_state()["prompt_arn"]
article = (
    "Amazon Bedrock is a managed service that offers foundation models from several providers "
    "through a single API, with tools for guardrails, retrieval and agents."
)
response = runtime.converse(modelId=arn, promptVariables={"text": {"text": article}})
print(response["output"]["message"]["content"][0]["text"])
