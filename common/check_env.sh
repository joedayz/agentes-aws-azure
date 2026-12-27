#!/usr/bin/env bash
# Checks that the local tools and cloud sessions required by the course are ready.
set -u

ok()   { printf "  [ok]   %s\n" "$1"; }
warn() { printf "  [warn] %s\n" "$1"; }

echo "Tools"
for tool in python3 aws az terraform; do
  if command -v "$tool" >/dev/null 2>&1; then ok "$tool found"; else warn "$tool not found"; fi
done

echo "AWS"
if aws sts get-caller-identity --query Arn --output text >/dev/null 2>&1; then
  ok "identity: $(aws sts get-caller-identity --query Arn --output text)"
  ok "region: $(aws configure get region || echo 'not set')"
else
  warn "no valid AWS credentials"
fi
if aws bedrock help >/dev/null 2>&1; then ok "aws cli supports 'bedrock'"; else warn "aws cli too old: update to the latest v2"; fi

echo "Azure"
if az account show >/dev/null 2>&1; then
  ok "account: $(az account show --query user.name -o tsv)"
  ok "subscription: $(az account show --query name -o tsv)"
else
  warn "run 'az login'"
fi
