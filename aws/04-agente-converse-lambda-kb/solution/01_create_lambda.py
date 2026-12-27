"""Package and deploy the tools Lambda."""
import io
import json
import time
import zipfile

import boto3

from config import HERE, LAMBDA_NAME, LAMBDA_ROLE, REGION, save_state

iam = boto3.client("iam")
lam = boto3.client("lambda", region_name=REGION)

# >>> SOLUTION: create the Lambda execution role (trust lambda.amazonaws.com) and attach AWSLambdaBasicExecutionRole
trust = {
    "Version": "2012-10-17",
    "Statement": [{"Effect": "Allow", "Principal": {"Service": "lambda.amazonaws.com"}, "Action": "sts:AssumeRole"}],
}
role = iam.create_role(RoleName=LAMBDA_ROLE, AssumeRolePolicyDocument=json.dumps(trust))
iam.attach_role_policy(
    RoleName=LAMBDA_ROLE, PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
)
# <<< SOLUTION
time.sleep(10)  # IAM is eventually consistent

buffer = io.BytesIO()
with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(HERE / "lambda_function.py", "lambda_function.py")

# >>> SOLUTION: create_function with runtime python3.12 and handler lambda_function.lambda_handler
function = lam.create_function(
    FunctionName=LAMBDA_NAME,
    Runtime="python3.12",
    Role=role["Role"]["Arn"],
    Handler="lambda_function.lambda_handler",
    Code={"ZipFile": buffer.getvalue()},
    Timeout=15,
)
# <<< SOLUTION
lam.get_waiter("function_active_v2").wait(FunctionName=LAMBDA_NAME)
save_state(lambda_arn=function["FunctionArn"])
print("lambda:", function["FunctionArn"])
