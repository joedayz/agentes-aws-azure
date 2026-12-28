"""Delete every resource created in this lesson. Safe to run more than once."""
import time

import boto3
from botocore.exceptions import ClientError

from config import DOCS_BUCKET, REGION, ROLE_NAME, STATE_FILE, VECTOR_BUCKET, VECTOR_INDEX, load_state

state = load_state()
agent = boto3.client("bedrock-agent", region_name=REGION)
s3 = boto3.resource("s3", region_name=REGION)
vectors = boto3.client("s3vectors", region_name=REGION)
iam = boto3.client("iam")


def step(label, fn):
    try:
        fn()
        print("deleted:", label)
    except ClientError as e:
        print(f"skip {label}: {e.response['Error']['Code']}")


def wait_until_gone(get, label, timeout=300):
    """Deletions are asynchronous: wait until the resource no longer exists before deleting what it depends on."""
    for _ in range(timeout // 5):
        try:
            status = get()
        except ClientError as e:
            if e.response["Error"]["Code"] == "ResourceNotFoundException":
                return
            raise
        if status == "DELETE_UNSUCCESSFUL":
            raise SystemExit(f"{label} could not be deleted. Check its failureReasons in the console.")
        time.sleep(5)
    raise SystemExit(f"timeout waiting for {label} to be deleted")


if "kb_id" in state:
    kb_id = state["kb_id"]
    if "data_source_id" in state:
        ds_id = state["data_source_id"]
        try:  # older runs created the data source with DELETE; switch to RETAIN before deleting
            ds = agent.get_data_source(knowledgeBaseId=kb_id, dataSourceId=ds_id)["dataSource"]
            agent.update_data_source(knowledgeBaseId=kb_id, dataSourceId=ds_id, name=ds["name"],
                                     dataSourceConfiguration=ds["dataSourceConfiguration"], dataDeletionPolicy="RETAIN")
        except ClientError:
            pass
        step("data source", lambda: agent.delete_data_source(knowledgeBaseId=kb_id, dataSourceId=ds_id))
        wait_until_gone(lambda: agent.get_data_source(knowledgeBaseId=kb_id, dataSourceId=ds_id)["dataSource"]["status"],
                        "data source")
    step("knowledge base", lambda: agent.delete_knowledge_base(knowledgeBaseId=kb_id))
    wait_until_gone(lambda: agent.get_knowledge_base(knowledgeBaseId=kb_id)["knowledgeBase"]["status"], "knowledge base")
step("vector index", lambda: vectors.delete_index(vectorBucketName=VECTOR_BUCKET, indexName=VECTOR_INDEX))
step("vector bucket", lambda: vectors.delete_vector_bucket(vectorBucketName=VECTOR_BUCKET))
step("docs bucket", lambda: (s3.Bucket(DOCS_BUCKET).objects.all().delete(), s3.Bucket(DOCS_BUCKET).delete()))
step("role policy", lambda: iam.delete_role_policy(RoleName=ROLE_NAME, PolicyName="kb-access"))
step("role", lambda: iam.delete_role(RoleName=ROLE_NAME))
STATE_FILE.unlink(missing_ok=True)
