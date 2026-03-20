#!/usr/bin/env python3
from __future__ import annotations

import json
import glob
from pathlib import Path
from datetime import datetime

from openpyxl import Workbook
from openpyxl.utils import get_column_letter


ROOT = Path(__file__).resolve().parents[1]
STORAGE = ROOT / "storage"
DATASET_DIR = STORAGE / "datasets" / "default"
KVS_DIR = STORAGE / "key_value_stores" / "default"


# ---- Customize these to make it more "Store attractive" ----
ACTOR_NAME = "Public Software & SaaS Directory Discovery Engine"
TAGLINE = "Discover software/SaaS listings from public directories and export structured datasets."
BEST_FOR = [
    "Lead gen & market research (public listings only)",
    "Building software/vendor catalogs",
    "Competitive research & directory monitoring",
]
WHAT_YOU_GET = [
    "• Dataset of discovered listings (name, description, listing URL, vendor website if detectable)",
    "• Run stats (how many discovered/fetched/extracted)",
    "• Reproducible input snapshot (what was used in the run)",
]

LIMITATIONS = [
    "Some directories have internal pages; website may be empty until discovery rules are tuned.",
    "Pricing/rating/country depend on what the directory page contains.",
]


def load_json_files(folder: Path) -> list[dict]:
    files = sorted(folder.glob("0*.json"))
    items = []
    for f in files:
        with f.open("r", encoding="utf-8") as fh:
            items.append(json.load(fh))
    return items


def load_kv_value(key: str) -> dict | str | None:
    # local KV keys may be stored as KEY (no extension) or KEY.json
    p1 = KVS_DIR / key
    p2 = KVS_DIR / f"{key}.json"
    if p1.exists():
        raw = p1.read_text(encoding="utf-8")
    elif p2.exists():
        raw = p2.read_text(encoding="utf-8")
    else:
        return None

    raw_strip = raw.strip()
    if raw_strip.startswith("{") or raw_strip.startswith("["):
        try:
            return json.loads(raw)
        except Exception:
            return raw
    return raw


def autosize_columns(ws, max_width=60):
    for col_idx, col_cells in enumerate(ws.columns, start=1):
        values = []
        for c in col_cells[:200]:  # limit scan
            if c.value is None:
                continue
            values.append(str(c.value))
        if not values:
            continue
        width = min(max(len(v) for v in values) + 2, max_width)
        ws.column_dimensions[get_column_letter(col_idx)].width = width


def build_schema_table(sample_items: list[dict]) -> list[tuple[str, str]]:
    # A Store-friendly schema explanation.
    # You can extend this later as you add more fields.
    explanations = {
        "directory": "Directory key (source), e.g., jasminedirectory",
        "mode": "Run mode (saas_directories or vendor_directories)",
        "seed_url": "The directory/category page used as start",
        "listing_url": "The discovered listing/detail page URL",
        "name": "Extracted listing name/title",
        "website": "Detected external vendor website (may be empty for internal pages)",
        "description": "Best-effort short description",
        "category": "Category from the directory (if detected)",
        "pricing": "Pricing text (if detected)",
        "rating": "Rating text/value (if detected)",
        "country": "Country/region (if detected)",
        "extracted_at": "UTC timestamp when row was created",
    }

    keys = sorted({k for it in sample_items for k in it.keys()})
    rows = []
    for k in keys:
        rows.append((k, explanations.get(k, "Field produced by the Actor (no description yet)")))
    return rows


def main():
    if not DATASET_DIR.exists():
        raise SystemExit(f"Dataset folder not found: {DATASET_DIR}")

    items = load_json_files(DATASET_DIR)
    inp = load_kv_value("INPUT")
    stats = load_kv_value("STATS")

    out_xlsx = ROOT / "COMPREHENSIVE_OUTPUT.xlsx"

    wb = Workbook()

    # --- Overview sheet ---
    ws = wb.active
    ws.title = "Overview"
    ws.append(["Actor", ACTOR_NAME])
    ws.append(["Tagline", TAGLINE])
    ws.append(["Generated at (local)", datetime.now().isoformat(timespec="seconds")])
    ws.append([])
    ws.append(["Best for"])
    for x in BEST_FOR:
        ws.append(["", f"• {x}"])
    ws.append([])
    ws.append(["What you get"])
    for x in WHAT_YOU_GET:
        ws.append(["", x])

    ws.append([])
    ws.append(["Limitations / Notes"])
    for x in LIMITATIONS:
        ws.append(["", f"• {x}"])
    autosize_columns(ws)

    # --- Input sheet ---
    ws = wb.create_sheet("Input Used")
    ws.append(["Key", "Value"])
    if isinstance(inp, dict):
        for k in sorted(inp.keys()):
            ws.append([k, json.dumps(inp[k], ensure_ascii=False) if isinstance(inp[k], (dict, list)) else inp[k]])
    else:
        ws.append(["INPUT", inp if inp is not None else "(missing)"])
    autosize_columns(ws)

    # --- Stats sheet ---
    ws = wb.create_sheet("Run Stats")
    ws.append(["Metric", "Value"])
    if isinstance(stats, dict):
        for k in sorted(stats.keys()):
            ws.append([k, stats[k]])
    else:
        ws.append(["STATS", stats if stats is not None else "(missing)"])
    autosize_columns(ws)

    # --- Output schema sheet ---
    ws = wb.create_sheet("Output Schema")
    ws.append(["Field", "Description"])
    for field, desc in build_schema_table(items):
        ws.append([field, desc])
    autosize_columns(ws, max_width=80)

    # --- Sample data sheet ---
    ws = wb.create_sheet("Sample Data")
    if items:
        # Preferred nice ordering
        preferred = [
            "directory", "mode", "seed_url", "listing_url", "name", "website",
            "description", "category", "pricing", "rating", "country", "extracted_at"
        ]
        keys = []
        for k in preferred:
            if any(k in it for it in items):
                keys.append(k)
        keys += sorted({k for it in items for k in it.keys() if k not in keys})

        ws.append(keys)
        for it in items[:2000]:
            ws.append([it.get(k, "") for k in keys])
    else:
        ws.append(["No dataset items found in storage/datasets/default"])
    autosize_columns(ws)

    wb.save(out_xlsx)
    print(f"[OK] Wrote: {out_xlsx}")


if __name__ == "__main__":
    main()
