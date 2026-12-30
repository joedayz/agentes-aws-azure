"""Refresh data/prices.json from the AWS Price List API (Bedrock, us-east-1, on-demand standard tier)."""
import datetime
import json
from pathlib import Path

import boto3

MODELS = {"NovaMicro": "us.amazon.nova-micro-v1:0", "NovaLite": "us.amazon.nova-lite-v1:0",
          "NovaPro": "us.amazon.nova-pro-v1:0"}

pricing = boto3.client("pricing", region_name="us-east-1")
prices: dict[str, dict] = {}
pages = pricing.get_paginator("get_products").paginate(
    ServiceCode="AmazonBedrock", Filters=[{"Type": "TERM_MATCH", "Field": "regionCode", "Value": "us-east-1"}])
for page in pages:
    for raw in page["PriceList"]:
        item = json.loads(raw)
        usage = item["product"]["attributes"].get("usagetype", "")
        for code, model_id in MODELS.items():
            for direction in ("input", "output"):
                if usage == f"USE1-{code}-{direction}-tokens":   # standard tier only
                    for term in item["terms"]["OnDemand"].values():
                        for dim in term["priceDimensions"].values():
                            prices.setdefault(model_id, {})[direction] = float(dim["pricePerUnit"]["USD"])
        if usage == "USE1-TitanEmbeddingV2-Text-input-tokens":      # embeddings: input only
            for term in item["terms"]["OnDemand"].values():
                for dim in term["priceDimensions"].values():
                    prices["amazon.titan-embed-text-v2:0"] = {"input": float(dim["pricePerUnit"]["USD"]), "output": 0.0}

path = Path(__file__).parent.parent / "data" / "prices.json"
doc = json.loads(path.read_text())
doc.update(prices)
doc["_retrieved"] = datetime.date.today().isoformat()
path.write_text(json.dumps(doc, indent=2) + "\n")
print(json.dumps(prices, indent=2))
