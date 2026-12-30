#!/usr/bin/env bash
# Download the five Olist CSV files from public GitHub mirrors and check them
# against data/MANIFEST.json. The originals are on Kaggle (see the manifest).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data/raw
BASE="https://raw.githubusercontent.com/dujiaying/olist/master/data"
for f in olist_marketing_qualified_leads_dataset.csv olist_closed_deals_dataset.csv \
         olist_orders_dataset.csv olist_order_items_dataset.csv olist_sellers_dataset.csv; do
  echo "downloading $f"
  curl -fsSL -o "data/raw/$f" "$BASE/$f"
done
python3 - <<'PY'
import hashlib, json, pathlib, sys
m = json.loads(pathlib.Path("data/MANIFEST.json").read_text())
bad = [f for f, v in m["files"].items()
       if hashlib.sha256(pathlib.Path("data/raw", f).read_bytes()).hexdigest() != v["sha256"]]
print("checksums OK" if not bad else f"checksum mismatch: {bad}")
sys.exit(1 if bad else 0)
PY
