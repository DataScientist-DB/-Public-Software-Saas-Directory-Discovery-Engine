from __future__ import annotations

from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


def _same_host(a: str, b: str) -> bool:
    try:
        return urlparse(a).netloc == urlparse(b).netloc
    except Exception:
        return False


def discover_listing_links(seed_url: str, html: str, directory_key: str) -> list[str]:
    """
    Discover candidate listing URLs from a directory seed page.
    Always returns a list (never None).
    """
    soup = BeautifulSoup(html or "", "lxml")

    links: list[str] = []

    for a in soup.select("a[href]"):
        href = (a.get("href") or "").strip()
        if not href:
            continue
        if href.startswith("#") or href.startswith("javascript:"):
            continue

        full = urljoin(seed_url, href)

        # stay on same host
        if not _same_host(seed_url, full):
            continue

        path = urlparse(full).path.lower()

        # ---- AlternativeTo strict rule ----
        if directory_key == "alternativeto":
            # only accept real software pages
            # examples:
            #   /software/zoho-crm/
            #   /software/zoho-crm/about/
            if path.startswith("/software/"):
                # normalize to base software URL (no /about/)
                base = full.rstrip("/")
                if base.endswith("/about"):
                    base = base[:-6]
                links.append(base)
            continue  # IMPORTANT: continue is INSIDE the for-loop ✔

        # ---- SaaSHub & generic fallback ----
        if any(k in path for k in (
            "/product", "/products",
            "/software",
            "/tool", "/tools",
            "/app", "/apps",
        )):
            links.append(full)

    # de-duplicate, keep order
    seen = set()
    out: list[str] = []
    for u in links:
        if u not in seen:
            seen.add(u)
            out.append(u)

    return out
