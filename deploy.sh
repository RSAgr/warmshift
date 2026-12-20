#!/usr/bin/env bash
# Deploy WarmShift: planner -> AWS Lambda (function URL); page -> S3, served over HTTPS by CloudFront.
# Safe to re-run: existing resources are found by name and updated in place.
#   ./deploy.sh                       # uses the AWS CLI's configured region
#   REGION=ap-south-1 BUCKET=warmshift ./deploy.sh
set -euo pipefail
cd "$(dirname "$0")"

REGION="${REGION:-$(aws configure get region || true)}"
REGION="${REGION:-ap-south-1}"
BUCKET="${BUCKET:-warmshift}"
FUNCTION="${FUNCTION:-warmshift}"
ROLE="${ROLE:-warmshift-lambda-role}"
RUNTIME="${RUNTIME:-python3.13}"
TAG="${TAG:-warmshift}"   # CloudFront distribution comment and OAC name used to find them again
export AWS_REGION="$REGION" AWS_PAGER=""

SITE_ORIGIN="http://$BUCKET.s3-website.$REGION.amazonaws.com"
S3_HTTPS_ORIGIN="https://$BUCKET.s3.$REGION.amazonaws.com"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
echo "Account $ACCOUNT, region $REGION"

# ---------- Backend: Lambda function ----------
python build.py

if ! ROLE_ARN=$(aws iam get-role --role-name "$ROLE" --query Role.Arn --output text 2>/dev/null); then
  echo "Creating execution role $ROLE"
  ROLE_ARN=$(aws iam create-role --role-name "$ROLE" --query Role.Arn --output text \
    --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole","Condition":{"StringEquals":{"aws:SourceAccount":"'"$ACCOUNT"'"}}}]}')
  aws iam attach-role-policy --role-name "$ROLE" \
    --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
  sleep 10   # new roles take a few seconds before Lambda can assume them
fi

if aws lambda get-function --function-name "$FUNCTION" >/dev/null 2>&1; then
  echo "Updating function $FUNCTION"
  aws lambda update-function-code --function-name "$FUNCTION" --zip-file fileb://warmshift.zip >/dev/null
  aws lambda wait function-updated-v2 --function-name "$FUNCTION"
  aws lambda update-function-configuration --function-name "$FUNCTION" \
    --runtime "$RUNTIME" --handler lambda_function.handler --timeout 30 --memory-size 512 >/dev/null
else
  echo "Creating function $FUNCTION"
  for attempt in 1 2 3 4 5; do
    aws lambda create-function --function-name "$FUNCTION" --role "$ROLE_ARN" \
      --runtime "$RUNTIME" --handler lambda_function.handler --timeout 30 --memory-size 512 \
      --zip-file fileb://warmshift.zip >/dev/null && break
    [ "$attempt" = 5 ] && exit 1
    echo "Role not ready yet, retrying..."; sleep 8
  done
fi
aws lambda wait function-updated-v2 --function-name "$FUNCTION"
# The URL is public and unauthenticated: cap parallel runs to bound cost from abuse.
aws lambda put-function-concurrency --function-name "$FUNCTION" \
  --reserved-concurrent-executions "${CONCURRENCY:-10}" >/dev/null

# ---------- Frontend storage: S3 bucket (also a public static website) ----------
if ! aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  echo "Creating bucket $BUCKET"
  if [ "$REGION" = us-east-1 ]; then
    aws s3api create-bucket --bucket "$BUCKET" >/dev/null
  else
    aws s3api create-bucket --bucket "$BUCKET" \
      --create-bucket-configuration LocationConstraint="$REGION" >/dev/null
  fi
fi
aws s3api delete-public-access-block --bucket "$BUCKET"
aws s3api put-bucket-website --bucket "$BUCKET" \
  --website-configuration '{"IndexDocument":{"Suffix":"index.html"}}'

# ---------- CDN: CloudFront over HTTPS, reading S3 through Origin Access Control ----------
OAC_ID=$(aws cloudfront list-origin-access-controls \
  --query "OriginAccessControlList.Items[?Name=='$TAG-oac'].Id | [0]" --output text)
if [ "$OAC_ID" = None ] || [ -z "$OAC_ID" ]; then
  echo "Creating origin access control $TAG-oac"
  OAC_ID=$(aws cloudfront create-origin-access-control --query OriginAccessControl.Id --output text \
    --origin-access-control-config "Name=$TAG-oac,Description=WarmShift S3 origin,SigningProtocol=sigv4,SigningBehavior=always,OriginAccessControlOriginType=s3")
fi

read -r DIST_ID CDN_DOMAIN < <(aws cloudfront list-distributions --output text \
  --query "DistributionList.Items[?Comment=='$TAG'] | [0].[Id,DomainName]")
CREATED_DIST=0
if [ "$DIST_ID" = None ] || [ -z "$DIST_ID" ]; then
  echo "Creating CloudFront distribution"
  CACHE_POLICY=$(aws cloudfront list-cache-policies --type managed --output text \
    --query "CachePolicyList.Items[?CachePolicy.CachePolicyConfig.Name=='Managed-CachingOptimized'].CachePolicy.Id")
  HEADERS_POLICY=$(aws cloudfront list-response-headers-policies --type managed --output text \
    --query "ResponseHeadersPolicyList.Items[?ResponseHeadersPolicy.ResponseHeadersPolicyConfig.Name=='Managed-SecurityHeadersPolicy'].ResponseHeadersPolicy.Id")
  read -r DIST_ID CDN_DOMAIN < <(aws cloudfront create-distribution --output text \
    --query "Distribution.[Id,DomainName]" --distribution-config '{
      "CallerReference": "'"$TAG-$(date +%s)"'",
      "Comment": "'"$TAG"'",
      "Enabled": true,
      "DefaultRootObject": "index.html",
      "HttpVersion": "http2and3",
      "IsIPV6Enabled": true,
      "PriceClass": "PriceClass_All",
      "Origins": {"Quantity": 1, "Items": [{
        "Id": "s3-'"$BUCKET"'",
        "DomainName": "'"$BUCKET.s3.$REGION.amazonaws.com"'",
        "OriginAccessControlId": "'"$OAC_ID"'",
        "S3OriginConfig": {"OriginAccessIdentity": ""}
      }]},
      "DefaultCacheBehavior": {
        "TargetOriginId": "s3-'"$BUCKET"'",
        "ViewerProtocolPolicy": "redirect-to-https",
        "CachePolicyId": "'"$CACHE_POLICY"'",
        "ResponseHeadersPolicyId": "'"$HEADERS_POLICY"'",
        "Compress": true,
        "AllowedMethods": {"Quantity": 2, "Items": ["GET", "HEAD"],
          "CachedMethods": {"Quantity": 2, "Items": ["GET", "HEAD"]}}
      }
    }')
  CREATED_DIST=1
fi
CDN_ORIGIN="https://$CDN_DOMAIN"
DIST_ARN="arn:aws:cloudfront::$ACCOUNT:distribution/$DIST_ID"

# Public read keeps the S3 website endpoint working; the second statement lets only this distribution read via OAC.
aws s3api put-bucket-policy --bucket "$BUCKET" --policy '{"Version":"2012-10-17","Statement":[
  {"Sid":"PublicReadGetObject","Effect":"Allow","Principal":"*","Action":"s3:GetObject","Resource":"arn:aws:s3:::'"$BUCKET"'/*"},
  {"Sid":"AllowCloudFrontOAC","Effect":"Allow","Principal":{"Service":"cloudfront.amazonaws.com"},"Action":"s3:GetObject","Resource":"arn:aws:s3:::'"$BUCKET"'/*","Condition":{"StringEquals":{"AWS:SourceArn":"'"$DIST_ARN"'"}}}]}'

# ---------- Backend: function URL, callable cross-origin from the CloudFront and S3 sites ----------
CORS='{"AllowOrigins":["'"$CDN_ORIGIN"'","'"$SITE_ORIGIN"'","'"$S3_HTTPS_ORIGIN"'"],"AllowMethods":["POST"],"AllowHeaders":["content-type"],"MaxAge":86400}'
if API_URL=$(aws lambda get-function-url-config --function-name "$FUNCTION" --query FunctionUrl --output text 2>/dev/null); then
  aws lambda update-function-url-config --function-name "$FUNCTION" --auth-type NONE --cors "$CORS" >/dev/null
else
  API_URL=$(aws lambda create-function-url-config --function-name "$FUNCTION" --auth-type NONE \
    --cors "$CORS" --query FunctionUrl --output text)
fi
# A public (AuthType NONE) URL needs both statements; the second is scoped to URL calls only.
aws lambda add-permission --function-name "$FUNCTION" --statement-id FunctionURLAllowPublicAccess \
  --action lambda:InvokeFunctionUrl --principal '*' --function-url-auth-type NONE >/dev/null 2>&1 || true
aws lambda add-permission --function-name "$FUNCTION" --statement-id FunctionURLInvokeAllowPublicAccess \
  --action lambda:InvokeFunction --principal '*' --invoked-via-function-url >/dev/null 2>&1 || true

# ---------- Publish the page with the function URL filled in ----------
mkdir -p dist
python - "$API_URL" <<'PY'
import sys
from pathlib import Path
html = Path("index.html").read_text(encoding="utf-8")
tag = '<meta name="warmshift-api" content="" />'
assert html.count(tag) == 1, "API meta tag not found in index.html"
Path("dist/index.html").write_text(html.replace(tag, f'<meta name="warmshift-api" content="{sys.argv[1]}" />'), encoding="utf-8")
PY
aws s3 cp dist/index.html "s3://$BUCKET/index.html" \
  --content-type "text/html; charset=utf-8" --cache-control "no-cache"
aws cloudfront create-invalidation --distribution-id "$DIST_ID" --paths "/" "/index.html" >/dev/null

if [ "$CREATED_DIST" = 1 ]; then
  echo "Waiting for the new CloudFront distribution to deploy (usually 3-10 minutes)..."
  aws cloudfront wait distribution-deployed --id "$DIST_ID"
fi

echo
echo "Frontend (HTTPS): $CDN_ORIGIN"
echo "Frontend (S3):    $SITE_ORIGIN"
echo "Backend:          $API_URL"
