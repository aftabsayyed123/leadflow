#!/usr/bin/env bash
# Builds .env from SSM Parameter Store. The server's IAM role allows reading /leadflow/* only.
# Usage: ./deploy/fetch_secrets.sh <domain>      e.g. ./deploy/fetch_secrets.sh 13-200-10-20.sslip.io
set -euo pipefail
DOMAIN="${1:?Pass the domain, e.g. 13-200-10-20.sslip.io}"
REGION="${AWS_REGION:-ap-south-1}"

get() {
  aws ssm get-parameter --region "$REGION" --name "/leadflow/$1" --with-decryption \
      --query Parameter.Value --output text
}

umask 077                                   # the new file is readable by this user only
{
  echo "OPENAI_API_KEY=$(get OPENAI_API_KEY)"
  echo "LEADFLOW_API_KEY=$(get LEADFLOW_API_KEY)"
  echo "MODEL=gpt-4o-mini"
  echo "LLM_MODE=openai"
  echo "DOMAIN=${DOMAIN}"
} > .env
echo "Wrote .env with: $(cut -d= -f1 .env | tr '\n' ' ')"
