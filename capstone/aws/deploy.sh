#!/usr/bin/env bash
# Deploy the AWS capstone with Terraform and index the documents in the knowledge base.
set -euo pipefail
cd "$(dirname "$0")/infra"

terraform init -input=false >/dev/null
terraform apply -input=false -auto-approve

KB="$(terraform output -raw knowledge_base_id)"; DS="$(terraform output -raw data_source_id)"; REGION="$(terraform output -raw region)"
JOB="$(aws bedrock-agent start-ingestion-job --region "$REGION" --knowledge-base-id "$KB" --data-source-id "$DS" \
  --query ingestionJob.ingestionJobId --output text)"
echo "Indexing documents (job $JOB)..."
while true; do
  STATUS="$(aws bedrock-agent get-ingestion-job --region "$REGION" --knowledge-base-id "$KB" --data-source-id "$DS" \
    --ingestion-job-id "$JOB" --query ingestionJob.status --output text)"
  case "$STATUS" in COMPLETE|FAILED|STOPPED) break ;; esac
  sleep 5
done
aws bedrock-agent get-ingestion-job --region "$REGION" --knowledge-base-id "$KB" --data-source-id "$DS" \
  --ingestion-job-id "$JOB" --query "ingestionJob.{status:status,indexed:statistics.numberOfNewDocumentsIndexed,failed:statistics.numberOfDocumentsFailed}"
[ "$STATUS" = "COMPLETE" ]
