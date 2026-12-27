import os

REGION = os.getenv("AWS_REGION", "us-east-1")
# Cross-region inference profile (prefix "us."). Change it to try other models.
MODEL_ID = os.getenv("MODEL_ID", "us.amazon.nova-lite-v1:0")
