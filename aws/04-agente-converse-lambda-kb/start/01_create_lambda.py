"""Package and deploy the tools Lambda."""
import io
import json
import time
import zipfile

import boto3

from config import HERE, LAMBDA_NAME, LAMBDA_ROLE, REGION, save_state

iam = boto3.client("iam")
lam = boto3.client("lambda", region_name=REGION)

# TODO: create the Lambda execution role (trust lambda.amazonaws.com) and attach AWSLambdaBasicExecutionRole
raise NotImplementedError
time.sleep(10)  # IAM is eventually consistent

buffer = io.BytesIO()
with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(HERE / "lambda_function.py", "lambda_function.py")

# TODO: create_function with runtime python3.12 and handler lambda_function.lambda_handler
raise NotImplementedError
lam.get_waiter("function_active_v2").wait(FunctionName=LAMBDA_NAME)
save_state(lambda_arn=function["FunctionArn"])
print("lambda:", function["FunctionArn"])
