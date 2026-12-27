"""Delete every resource created in this lesson. Safe to run more than once."""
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


if "kb_id" in state:
    if "data_source_id" in state:
        step("data source", lambda: agent.delete_data_source(
            knowledgeBaseId=state["kb_id"], dataSourceId=state["data_source_id"]))
    step("knowledge base", lambda: agent.delete_knowledge_base(knowledgeBaseId=state["kb_id"]))
step("vector index", lambda: vectors.delete_index(vectorBucketName=VECTOR_BUCKET, indexName=VECTOR_INDEX))
step("vector bucket", lambda: vectors.delete_vector_bucket(vectorBucketName=VECTOR_BUCKET))
step("docs bucket", lambda: (s3.Bucket(DOCS_BUCKET).objects.all().delete(), s3.Bucket(DOCS_BUCKET).delete()))
step("role policy", lambda: iam.delete_role_policy(RoleName=ROLE_NAME, PolicyName="kb-access"))
step("role", lambda: iam.delete_role(RoleName=ROLE_NAME))
STATE_FILE.unlink(missing_ok=True)
