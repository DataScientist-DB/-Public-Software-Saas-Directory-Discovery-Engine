#!/usr/bin/env bash
set -euo pipefail

cat > README.md <<'MD'
# SaaS Marketplace Directory Scraper (Generic)

## TL;DR
Discover SaaS products from public software directories by keyword, category, or seed URL.  
Each dataset item = one SaaS/software product (CSV/XLSX/JSON).  
Best for market research, competitive analysis, and company-level lead discovery.

## Quick Start (3 steps)
1) Start small with maxListings: 5  
2) Increase maxListings for deeper analysis  
3) Export dataset and analyze

MD

apify push --force --wait-for-finish=300
