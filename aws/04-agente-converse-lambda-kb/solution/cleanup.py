"""Delete the Lambda and its role. The lesson 03 Knowledge Base is NOT touched."""
import boto3
from botocore.exceptions import ClientError

from config import LAMBDA_NAME, LAMBDA_ROLE, REGION, STATE_FILE

lam = boto3.client("lambda", region_name=REGION)
iam = boto3.client("iam")


def step(label, fn):
    try:
        fn()
        print("deleted:", label)
    except ClientError as e:
        print(f"skip {label}: {e.response['Error']['Code']}")


step("lambda", lambda: lam.delete_function(FunctionName=LAMBDA_NAME))
step("kb-retrieve policy", lambda: iam.delete_role_policy(RoleName=LAMBDA_ROLE, PolicyName="kb-retrieve"))  # added in lesson 06
step("role policy", lambda: iam.detach_role_policy(
    RoleName=LAMBDA_ROLE, PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"))
step("role", lambda: iam.delete_role(RoleName=LAMBDA_ROLE))
STATE_FILE.unlink(missing_ok=True)
