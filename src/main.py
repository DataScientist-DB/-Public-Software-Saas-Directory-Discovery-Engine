from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import urlparse

from apify import Actor

from .fetcher import Fetcher
from .utils import coerce_seed_urls, detect_directory_key
from .discover import discover_listing_links
from .extractors.base import extract_listing_basic


async def main() -> None:
    async with Actor:
        inp = await Actor.get_input() or {}
        query = (inp.get("query") or "").strip()
        expand = bool(inp.get("expandQueries", True))

        mode = (inp.get("mode") or "saas_directories").strip()
        seed_urls = coerce_seed_urls(inp)

        if query and expand:
            from .query_expand import expand_queries
            from urllib.parse import quote_plus

            expanded = expand_queries(query)
            seed_urls = [f"https://alternativeto.net/browse/search/?q={quote_plus(x)}" for x in expanded]

        max_pages = int(inp.get("maxPages", 1))
        max_listings = int(inp.get("maxListings", 50))
        use_proxy = bool(inp.get("useProxy", False))
        debug = bool(inp.get("debug", False))

        stats = {
            "mode": mode,
            "maxPages": max_pages,
            "maxListings": max_listings,
            "directory_scanned": 0,
            "seed_blocked": 0,
            "seed_failed": 0,
            "listing_discovered": 0,
            "listing_detail_fetched": 0,
            "listing_extracted": 0,
            "listing_blocked": 0,
            "listing_failed": 0,
        }

        fetcher = Fetcher(use_proxy=use_proxy)
        await fetcher.ainit()

        extracted_total = 0

        try:
            for seed in seed_urls:
                if extracted_total >= max_listings:
                    break

                stats["directory_scanned"] += 1
                Actor.log.info(f"[SEED] Fetching: {seed}")

                seed_html, seed_status = await fetcher.get_html(seed)
                if seed_html is None:
                    if seed_status in (403, 429):
                        stats["seed_blocked"] += 1
                        Actor.log.warning(f"[SEED][BLOCKED] {seed_status} {seed}")
                    else:
                        stats["seed_failed"] += 1
                        Actor.log.warning(f"[SEED][FAILED] {seed_status} {seed}")
                    continue

                directory_key = detect_directory_key(seed)
                listing_urls = discover_listing_links(seed, seed_html, directory_key=directory_key)

                stats["listing_discovered"] += len(listing_urls)
                Actor.log.info(f"[SEED] Discovered {len(listing_urls)} candidate listing URLs")

                for listing_url in listing_urls:
                    if extracted_total >= max_listings:
                        break

                    fetch_url = listing_url
                    if directory_key == "alternativeto":
                        fetch_url = listing_url.rstrip("/") + "/about/"

                    detail_html, detail_status = await fetcher.get_html(fetch_url)
                    if detail_html is None:
                        if detail_status in (403, 429):
                            stats["listing_blocked"] += 1
                            Actor.log.warning(f"[LISTING][BLOCKED] {detail_status} {fetch_url}")
                        else:
                            stats["listing_failed"] += 1
                            Actor.log.warning(f"[LISTING][FAILED] {detail_status} {fetch_url}")
                        continue

                    stats["listing_detail_fetched"] += 1

                    extracted = extract_listing_basic(
                        listing_url=fetch_url,
                        html=detail_html,
                        directory_key=directory_key,
                    )

                    if not isinstance(extracted, dict):
                        stats["listing_failed"] += 1
                        Actor.log.warning(f"[LISTING][EXTRACT_BAD_TYPE] {type(extracted).__name__} {fetch_url}")
                        if debug:
                            Actor.log.info(f"[DEBUG] html_head={detail_html[:200]!r}")
                        continue  # ✅ important

                    if debug:
                        Actor.log.info(
                            f"[DEBUG] extracted name={extracted.get('name','')!r} "
                            f"website={extracted.get('website','')!r} "
                            f"rating={extracted.get('rating','')!r} reviews={extracted.get('reviews_count','')!r} "
                            f"pricing={extracted.get('pricing','')!r} category={extracted.get('category','')!r} "
                            f"country={extracted.get('country','')!r}"
                        )

                    item = {
                        "name": extracted.get("name", ""),
                        "website": extracted.get("website", ""),
                        "website_type": extracted.get("website_type", ""),
                        "description": extracted.get("description", ""),
                        "category": extracted.get("category", ""),
                        "pricing": extracted.get("pricing", ""),
                        "rating": extracted.get("rating", ""),
                        "reviews_count": extracted.get("reviews_count", ""),
                        "country": extracted.get("country", ""),
                        "directory": directory_key,

                        "mode": mode,
                        "seed_url": seed,
                        "listing_url": listing_url,
                        "discovered_from": urlparse(seed).netloc,

                        "is_internal_directory_page": not bool(extracted.get("website")),
                        "is_external_vendor_site": extracted.get("website_type", "") == "official",

                        "extracted_at": datetime.now(timezone.utc).isoformat(),
                        "confidence": "medium",
                        "notes": "",
                    }

                    await Actor.push_data(item)
                    stats["listing_extracted"] += 1
                    extracted_total += 1

        finally:
            await fetcher.aclose()
            await Actor.set_value("STATS", stats)
            Actor.log.info(f"[DONE] {stats}")

            # ✅ Local convenience exports (only when running locally)
            if not Actor.is_at_home():
                try:
                    import json, glob, csv
                    from pathlib import Path
                    from openpyxl import Workbook

                    # STATS.json
                    Path("STATS.json").write_text(
                        json.dumps(stats, ensure_ascii=False, indent=2),
                        encoding="utf-8"
                    )

                    # ================= EXPORT =================
                    try:
                        ds_files = sorted(glob.glob("storage/datasets/default/[0-9]*.json"))
                        if not ds_files:
                            Actor.log.info("[EXPORT] No dataset files found")
                        else:
                            items = [json.load(open(p, "r", encoding="utf-8")) for p in ds_files]

                            # ensure source_url always exists
                            for it in items:
                                if isinstance(it, dict):
                                    it.setdefault("source_url", it.get("listing_url") or it.get("url") or "")

                            Path("output.json").write_text(
                                json.dumps(items, ensure_ascii=False, indent=2),
                                encoding="utf-8"
                            )

                            cols = [
                                "name", "website", "website_type", "description",
                                "rating", "reviews_count", "pricing", "category",
                                "country", "region",
                                "directory_key",
                                "source_url",
                            ]

                            extra = sorted({k for it in items for k in it.keys()} - set(cols))
                            cols = cols + extra

                            # CSV
                            with open("output.csv", "w", newline="", encoding="utf-8") as f:
                                w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
                                w.writeheader()
                                for it in items:
                                    w.writerow(it)

                            # XLSX
                            wb = Workbook()
                            ws = wb.active
                            ws.title = "output"
                            ws.append(cols)
                            for it in items:
                                ws.append([it.get(c, "") for c in cols])
                            wb.save("output.xlsx")

                            Actor.log.info(f"[EXPORT] Wrote output.json/output.csv/output.xlsx rows={len(items)}")

                    except Exception as e:
                        Actor.log.warning(f"[EXPORT][FAILED] {type(e).__name__}: {e}")
                    # ================= END EXPORT =================

                except Exception as e:
                    Actor.log.warning(f"[LOCAL_EXPORT][FAILED] {type(e).__name__}: {e}")
