"""List the foundation models available in the region."""
import boto3

from config import REGION

bedrock = boto3.client("bedrock", region_name=REGION)

# TODO: call bedrock.list_foundation_models(byOutputModality="TEXT") and keep 'modelSummaries'
models = bedrock.list_foundation_models(byOutputModality="TEXT")["modelSummaries"]
raise NotImplementedError

for m in sorted(models, key=lambda m: (m["providerName"], m["modelId"])):
    print(f"{m['providerName']:<12} {m['modelId']}")
print(f"\n{len(models)} text models in {REGION}")
