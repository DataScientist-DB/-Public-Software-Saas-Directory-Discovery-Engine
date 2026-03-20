#!/usr/bin/env bash
set -e
cd ~/PycharmProjects/public-software-saas-directory-discovery-engine
source .venv/bin/activate

command rm -f output.json output.csv output.xlsx STATS.json 2>/dev/null || true
find storage/datasets/default -type f -delete 2>/dev/null || true
find storage/key_value_stores/default -type f -delete 2>/dev/null || true

apify run --input='{
  "mode": "saas_directories",
  "query": "CRM",
  "expandQueries": false,
  "maxListings": 5,
  "useProxy": false,
  "debug": true
}'

command ls -la -- output.json output.csv output.xlsx STATS.json
