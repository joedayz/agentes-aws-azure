"""Create the Knowledge Base, the S3 data source, and run the first ingestion."""
import time

import boto3

from config import (DOCS_BUCKET, EMBED_MODEL_ID, KB_NAME, REGION, load_state, save_state)

agent = boto3.client("bedrock-agent", region_name=REGION)
state = load_state()

# >>> SOLUTION: create_knowledge_base with type VECTOR, Titan embeddings and storage type S3_VECTORS
kb = agent.create_knowledge_base(
    name=KB_NAME,
    roleArn=state["role_arn"],
    knowledgeBaseConfiguration={
        "type": "VECTOR",
        "vectorKnowledgeBaseConfiguration": {
            "embeddingModelArn": f"arn:aws:bedrock:{REGION}::foundation-model/{EMBED_MODEL_ID}"
        },
    },
    storageConfiguration={
        "type": "S3_VECTORS",
        "s3VectorsConfiguration": {"indexArn": state["index_arn"]},
    },
)["knowledgeBase"]
# <<< SOLUTION
save_state(kb_id=kb["knowledgeBaseId"])
while agent.get_knowledge_base(knowledgeBaseId=kb["knowledgeBaseId"])["knowledgeBase"]["status"] != "ACTIVE":
    time.sleep(3)

# >>> SOLUTION: create_data_source of type S3 pointing to the docs/ prefix of the docs bucket, with dataDeletionPolicy="RETAIN"
ds = agent.create_data_source(
    knowledgeBaseId=kb["knowledgeBaseId"],
    name="handbook-docs",
    # The cleanup deletes the whole vector index, so Bedrock must not try to delete vectors one by one.
    # With the default (DELETE) the knowledge base ends in DELETE_UNSUCCESSFUL once the index is gone.
    dataDeletionPolicy="RETAIN",
    dataSourceConfiguration={
        "type": "S3",
        "s3Configuration": {"bucketArn": f"arn:aws:s3:::{DOCS_BUCKET}", "inclusionPrefixes": ["docs/"]},
    },
)["dataSource"]
# <<< SOLUTION
save_state(data_source_id=ds["dataSourceId"])

job = agent.start_ingestion_job(knowledgeBaseId=kb["knowledgeBaseId"], dataSourceId=ds["dataSourceId"])["ingestionJob"]
while True:
    job = agent.get_ingestion_job(
        knowledgeBaseId=kb["knowledgeBaseId"], dataSourceId=ds["dataSourceId"],
        ingestionJobId=job["ingestionJobId"])["ingestionJob"]
    if job["status"] in ("COMPLETE", "FAILED"):
        break
    time.sleep(4)
print("ingestion:", job["status"], job.get("statistics"))
