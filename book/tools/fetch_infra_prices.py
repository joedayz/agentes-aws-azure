"""Refresh data/infra-prices.json from the AWS Price List API and the Azure Retail Prices API (public, no auth).

    python tools/fetch_infra_prices.py

Only on-demand, pay-per-use prices of the services in the chapter 25 reference architecture, in us-east-1 and
eastus2. Free tiers are recorded separately and not applied by the cost model (they are per account, not per
system). Prices in USD.
"""
from __future__ import annotations

import datetime
import json
import time
from pathlib import Path

import boto3
import httpx

OUT = Path(__file__).parent.parent / "data" / "infra-prices.json"

AWS = {  # key: (service code, usagetype, unit divisor, description)
    "lambda_request": ("AWSLambda", "Request-ARM", 1, "per request (Arm)"),
    "lambda_gb_second": ("AWSLambda", "Lambda-GB-Second-ARM", 1, "per GB-second (Arm, first tier)"),
    "dynamodb_write_request_unit": ("AmazonDynamoDB", "WriteRequestUnits", 1, "per write request unit (on-demand)"),
    "dynamodb_read_request_unit": ("AmazonDynamoDB", "ReadRequestUnits", 1, "per read request unit (on-demand)"),
    "cloudwatch_logs_ingested_gb": ("AmazonCloudWatch", "USE1-DataProcessing-Bytes", 1, "per GB of logs ingested (Standard)"),
    "http_api_request": ("AmazonApiGateway", "USE1-ApiGatewayHttpRequest", 1, "per HTTP API request (first 300 M)"),
}
AZURE = {  # key: (OData filter, meter name, unit divisor, description)
    "functions_flex_gb_second": ("serviceName eq 'Functions' and armRegionName eq 'eastus2' and skuName eq 'On Demand'",
                                 "On Demand Execution Time", 1, "per GB-second (Flex Consumption, on demand)"),
    "functions_flex_execution": ("serviceName eq 'Functions' and armRegionName eq 'eastus2' and skuName eq 'On Demand'",
                                 "On Demand Total Executions", 10, "per execution (Flex Consumption)"),
    "cosmos_serverless_ru": ("serviceName eq 'Azure Cosmos DB' and armRegionName eq 'eastus2' and productName eq 'Azure Cosmos DB serverless'",
                             "1M RUs", 1_000_000, "per request unit (serverless)"),
    "log_analytics_ingested_gb": ("serviceName eq 'Log Analytics' and armRegionName eq 'eastus2'",
                                  "Analytics Logs Data Ingestion", 1, "per GB ingested (Analytics Logs)"),
    "apim_consumption_call": ("serviceName eq 'API Management' and armRegionName eq 'eastus2' and skuName eq 'Consumption'",
                              "Consumption Calls", 10_000, "per call (Consumption tier)"),
    "gpt-5-mini_input_1k": ("armRegionName eq 'eastus2' and productName eq 'Azure OpenAI GPT5'",
                            "GPT 5 Mini Inpt Glbl 1M Tokens", 1000, "per 1K input tokens (Global Standard)"),
    "text-embedding-3-small_1k": ("armRegionName eq 'eastus2' and productName eq 'Azure OpenAI'",
                                  "text-embedding-3-small-regional Tokens", 1, "per 1K tokens (Standard, regional)"),
    "gpt-5-mini_output_1k": ("armRegionName eq 'eastus2' and productName eq 'Azure OpenAI GPT5'",
                             "GPT 5 Mini outpt Glbl 1M Tokens", 1000, "per 1K output tokens (Global Standard)"),
}


def aws_prices() -> dict:
    pricing = boto3.client("pricing", region_name="us-east-1")
    out = {}
    for key, (service, usage, divisor, desc) in AWS.items():
        r = pricing.get_products(ServiceCode=service, Filters=[
            {"Type": "TERM_MATCH", "Field": "regionCode", "Value": "us-east-1"},
            {"Type": "TERM_MATCH", "Field": "usagetype", "Value": usage}])
        dims = [d for raw in r["PriceList"] for t in json.loads(raw)["terms"]["OnDemand"].values()
                for d in t["priceDimensions"].values()]
        paid = sorted((float(d["beginRange"]), float(d["pricePerUnit"]["USD"])) for d in dims if float(d["pricePerUnit"]["USD"]) > 0)
        out[key] = {"usd": paid[0][1] / divisor, "unit": desc, "source": f"AWS Price List {service} {usage} us-east-1"}
    return out


def azure_prices() -> dict:
    out = {}
    for key, (flt, meter, divisor, desc) in AZURE.items():
        flt = f"{flt} and meterName eq '{meter}'"            # narrow the query: large products are paginated
        items, url, params = [], "https://prices.azure.com/api/retail/prices", {"$filter": flt}
        while url:
            for attempt in range(6):                     # the public API rate-limits bursts (429)
                r = httpx.get(url, params=params, timeout=30)
                if r.status_code != 429:
                    break
                time.sleep(2 ** attempt)
            data = r.raise_for_status().json()
            items += data["Items"]
            url, params = data.get("NextPageLink"), None
        paid = sorted((i.get("tierMinimumUnits", 0), i["retailPrice"]) for i in items
                      if i["meterName"] == meter and i["retailPrice"] > 0 and i["type"] == "Consumption")
        free = [i.get("tierMinimumUnits") for i in items if i["meterName"] == meter and i["retailPrice"] > 0]
        out[key] = {"usd": paid[0][1] / divisor, "unit": desc, "source": f"Azure Retail Prices '{meter}' eastus2",
                    "paid_from_units": min(free) if free else 0}
    return out


if __name__ == "__main__":
    doc = {"_retrieved": datetime.date.today().isoformat(),
           "_doc": "Pay-per-use prices, USD. Free tiers are not applied by the cost model.",
           "aws": aws_prices(), "azure": azure_prices()}
    OUT.write_text(json.dumps(doc, indent=2) + "\n")
    # The agent cost model (agentlab.costs) reads data/prices.json: add the Azure chat model there too.
    models = Path(__file__).parent.parent / "data" / "prices.json"
    table = json.loads(models.read_text())
    table["gpt-5-mini"] = {"input": doc["azure"]["gpt-5-mini_input_1k"]["usd"],
                           "output": doc["azure"]["gpt-5-mini_output_1k"]["usd"],
                           "_source": "Azure Retail Prices API, Global Standard, eastus2, " + doc["_retrieved"]}
    table["text-embedding-3-small"] = {"input": doc["azure"]["text-embedding-3-small_1k"]["usd"], "output": 0.0,
                                       "_source": "Azure Retail Prices API, Standard regional, eastus2, " + doc["_retrieved"]}
    models.write_text(json.dumps(table, indent=2) + "\n")
    print(json.dumps(doc, indent=2))
