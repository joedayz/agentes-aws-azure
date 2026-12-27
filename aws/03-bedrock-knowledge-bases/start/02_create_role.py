"""Create the IAM role that the Knowledge Base assumes."""
import json
import time

import boto3

from config import (ACCOUNT_ID, DOCS_BUCKET, EMBED_MODEL_ID, REGION, ROLE_NAME, load_state, save_state)

iam = boto3.client("iam")
state = load_state()

# TODO: trust policy for bedrock.amazonaws.com limited to this account, and a least-privilege inline policy
trust = {
    "Version": "2012-10-17",
    "Statement": [{
        "Effect": "Allow",
        "Principal": {"Service": "bedrock.amazonaws.com"},
        "Action": "sts:AssumeRole",
        "Condition": {
            "StringEquals": {"aws:SourceAccount": ACCOUNT_ID},
            "ArnLike": {"aws:SourceArn": f"arn:aws:bedrock:{REGION}:{ACCOUNT_ID}:knowledge-base/*"},
        },
    }],
}
policy = {
    "Version": "2012-10-17",
    "Statement": [
        {"Effect": "Allow", "Action": "bedrock:InvokeModel",
         "Resource": f"arn:aws:bedrock:{REGION}::foundation-model/{EMBED_MODEL_ID}"},
        {"Effect": "Allow", "Action": ["s3:GetObject", "s3:ListBucket"],
         "Resource": [f"arn:aws:s3:::{DOCS_BUCKET}", f"arn:aws:s3:::{DOCS_BUCKET}/*"],
         "Condition": {"StringEquals": {"aws:ResourceAccount": ACCOUNT_ID}}},
        {"Effect": "Allow",
         "Action": ["s3vectors:GetIndex", "s3vectors:QueryVectors", "s3vectors:PutVectors",
                    "s3vectors:GetVectors", "s3vectors:DeleteVectors"],
         "Resource": state["index_arn"]},
    ],
}
role = iam.create_role(RoleName=ROLE_NAME, AssumeRolePolicyDocument=json.dumps(trust))
iam.put_role_policy(RoleName=ROLE_NAME, PolicyName="kb-access", PolicyDocument=json.dumps(policy))
raise NotImplementedError

time.sleep(10)  # IAM is eventually consistent
save_state(role_arn=role["Role"]["Arn"])
print("role:", role["Role"]["Arn"])
