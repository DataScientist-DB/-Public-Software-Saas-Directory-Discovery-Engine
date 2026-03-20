from __future__ import annotations

from urllib.parse import urlparse


from urllib.parse import quote_plus, urlparse

def _is_http_url(s: str) -> bool:
    try:
        p = urlparse(s)
        return p.scheme in ("http", "https") and bool(p.netloc)
    except Exception:
        return False

from urllib.parse import quote_plus, urlparse


def _is_http_url(s: str) -> bool:
    try:
        p = urlparse(s)
        return p.scheme in ("http", "https") and bool(p.netloc)
    except Exception:
        return False


def coerce_seed_urls(inp: dict) -> list[str]:
    """
    Input options:
      - query: "CRM for nonprofits"  -> creates AlternativeTo search URL(s)
      - seedUrls: ["https://alternativeto.net/browse/search/?q=CRM"] -> uses as-is
      - seedUrls: ["CRM"] -> treated as query text (same as query)
    """
    raw_seed = inp.get("seedUrls") or inp.get("seed_urls") or []
    query = (inp.get("query") or "").strip()

    # Normalize raw_seed to list[str]
    if isinstance(raw_seed, str):
      seed_list = [raw_seed]
    elif isinstance(raw_seed, list):
      seed_list = raw_seed
    else:
      seed_list = []

    # If user gave explicit URLs, keep them
    urls = []
    for s in seed_list:
      if not s:
        continue
      t = str(s).strip()
      if t.startswith("http://") or t.startswith("https://"):
        urls.append(t)

    # If URLs exist, they win
    if urls:
      return urls

    # Otherwise derive from query OR from seed text
    base_query = query
    if not base_query and seed_list:
      base_query = str(seed_list[0]).strip()

    if not base_query:
      # default query if user gives nothing (keeps Actor auto-test alive)
      base_query = "CRM"

    # Default source is AlternativeTo (stable, already working with Playwright)
    q = quote_plus(base_query)
    return [f"https://alternativeto.net/browse/search/?q={q}"]


def detect_directory_key(url: str) -> str:
    host = urlparse(url).netloc.lower().replace("www.", "")

    mapping = {
        "g2.com": "g2",
        "capterra.com": "capterra",
        "getapp.com": "getapp",
        "appsumo.com": "appsumo",
        "alternativeto.net": "alternativeto",
        "saashub.com": "saashub",
        "sourceforge.net": "sourceforge",
        "producthunt.com": "producthunt",
        "indiehackers.com": "indiehackers",
        "yellowpages.com": "yellowpages",
        "jasminedirectory.com": "jasminedirectory",
        "apify.com": "apify",
        "github.com": "github",
    }

    for k, v in mapping.items():
        if host.endswith(k):
            return v

    return host or "unknown"
