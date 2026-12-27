"""Create the IAM role that the Knowledge Base assumes."""
import json
import time

import boto3

from config import (ACCOUNT_ID, DOCS_BUCKET, EMBED_MODEL_ID, REGION, ROLE_NAME, load_state, save_state)

iam = boto3.client("iam")
state = load_state()

# TODO: trust policy for bedrock.amazonaws.com limited to this account, and a least-privilege inline policy
raise NotImplementedError

time.sleep(10)  # IAM is eventually consistent
save_state(role_arn=role["Role"]["Arn"])
print("role:", role["Role"]["Arn"])
