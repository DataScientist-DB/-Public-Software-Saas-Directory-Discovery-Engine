from __future__ import annotations

import re
import warnings
from urllib.parse import urlparse

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)


# -------------------------
# URL / Website helpers
# -------------------------

def _is_social(url: str) -> bool:
    if not url:
        return False

    u = str(url).strip()
    low = u.lower()

    # scheme guards
    if low.startswith(("mailto:", "javascript:")):
        return True

    try:
        p = urlparse(u)
        host = (p.netloc or "").lower()
    except Exception:
        return False

    if host.startswith("www."):
        host = host[4:]

    SOCIAL_HOSTS = {
        "twitter.com", "x.com",
        "facebook.com", "fb.com",
        "instagram.com",
        "linkedin.com",
        "youtube.com", "youtu.be",
        "tiktok.com",
        "reddit.com",
        "discord.gg", "discord.com",
        "slack.com",
        "t.me", "telegram.me",
        "whatsapp.com",
        "mas.to", "mastodon.social",
    }
    return host in SOCIAL_HOSTS


def _looks_like_acceptable_website(url: str) -> bool:
    """
    Allow external destinations we may want to output (official site, repo, app store, community),
    but block obvious junk + internal directory/share/social destinations.
    """
    if not url:
        return False

    u = str(url).strip()
    if not u:
        return False

    low = u.lower()

    if low.startswith(("mailto:", "javascript:")):
        return False

    # hard-block AlternativeTo anywhere in URL
    if "alternativeto.net" in low:
        return False

    try:
        p = urlparse(u)
        if p.scheme not in ("http", "https"):
            return False
        if not p.netloc:
            return False
        host = (p.netloc or "").lower()
    except Exception:
        return False

    if host.startswith("www."):
        host = host[4:]

    # host-level blocks (socials handled separately via _is_social)
    bad_hosts = {
        "alternativeto.net",
        "mas.to",

        # shorteners / trackers
        "t.co", "bit.ly", "tinyurl.com", "lnkd.in",

        # the one you saw in logs:
        "go.zoho.com",
    }
    if host in bad_hosts:
        return False

    # social/community never counts as "website"
    if _is_social(u):
        return False

    # path-based junk
    bad_substrings = [
        "reddit.com/submit",
        "discord.com/invite",
    ]
    if any(b in low for b in bad_substrings):
        return False

    return True


def _clean_website_url(url: str) -> str:
    """
    Final safety filter for 'website' field.
    - strips query/fragment (keeps scheme+host+path)
    - blocks socials, shorteners, AlternativeTo, etc. via _looks_like_acceptable_website
    """
    if not url:
        return ""

    u = str(url).strip()
    if not u:
        return ""

    # Strip query/fragment to reduce tracking links
    try:
        p = urlparse(u)
        if p.scheme in ("http", "https") and p.netloc:
            u = f"{p.scheme}://{p.netloc}{p.path}".rstrip("/")
    except Exception:
        pass

    return u if _looks_like_acceptable_website(u) else ""


def _classify_website(url: str) -> str:
    """
    Categorize destination for better output quality.
    """
    if not url:
        return ""
    low = url.lower()

    if any(x in low for x in ["sourceforge.net", "github.com", "gitlab.com", "bitbucket.org"]):
        return "repo"
    if any(x in low for x in ["apps.apple.com", "play.google.com", "chrome.google.com/webstore",
                             "addons.mozilla.org", "microsoft.com/store"]):
        return "app_store"
    if any(x in low for x in ["discord.gg", "discord.com", "slack.com", "community"]):
        return "community"

    return "official"


def _looks_like_official_site(url: str) -> bool:
    return _looks_like_acceptable_website(url) and _classify_website(url) == "official"

# Optional debug flag (set True only when debugging locally)
DEBUG_EXTRACT = False


def _extract_section_bullets(soup: BeautifulSoup, heading_text: str) -> list[str]:
    """
    Find heading (h2/h3/h4) with exact text and return bullet items from following ul/ol.
    """
    target = (heading_text or "").strip().lower()
    if not target:
        return []

    for h in soup.find_all(["h2", "h3", "h4"]):
        ht = (h.get_text(" ", strip=True) or "").strip().lower()
        if ht != target:
            continue

        ul = h.find_next(["ul", "ol"])
        if not ul:
            return []

        items: list[str] = []
        for li in ul.find_all("li"):
            t = (li.get_text(" ", strip=True) or "").strip()
            if t:
                items.append(t)
        return items

    return []


def _extract_alternativeto_category_fallback(soup: BeautifulSoup) -> list[str]:
    """
    Fallback when "Application type" bullets are missing:
    - try JSON-LD keys: applicationCategory, applicationSubCategory, category
    - try category/tag/platform chip links
    """
    out: list[str] = []

    # ---- JSON-LD ----
    for s in soup.select('script[type="application/ld+json"]'):
        raw = (s.string or "").strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue

        nodes = data if isinstance(data, list) else [data]
        for node in nodes:
            if not isinstance(node, dict):
                continue
            for key in ("applicationCategory", "applicationSubCategory", "category"):
                v = node.get(key)
                if isinstance(v, str) and v.strip():
                    out.append(v.strip())
                elif isinstance(v, list):
                    for x in v:
                        if isinstance(x, str) and x.strip():
                            out.append(x.strip())

    # ---- chip/tag links ----
    for a in soup.select('a[href*="/category/"], a[href*="/tag/"], a[href*="/platform/"]'):
        t = (a.get_text(" ", strip=True) or "").strip()
        if t and 2 <= len(t) <= 60:
            out.append(t)

    # de-dup keep order
    seen = set()
    cleaned: list[str] = []
    for x in out:
        if x in seen:
            continue
        seen.add(x)
        cleaned.append(x)

    return cleaned


def _extract_alternativeto_rating_and_reviews(soup: BeautifulSoup) -> tuple[str, str]:
    """
    rating: looks for "<number> avg rating"
    reviews_count:
      - "No reviews" => 0
      - "written X comments and reviews" => X
    """
    text = soup.get_text(" ", strip=True)

    rating = ""
    reviews = ""

    m = re.search(r"(\d+(?:\.\d+)?)\s+avg rating", text, re.IGNORECASE)
    if m:
        rating = m.group(1)

    if re.search(r"\bNo reviews\b", text, re.IGNORECASE):
        reviews = "0"

    m2 = re.search(r"written\s+(\d{1,5})\s+comments\s+and\s+reviews", text, re.IGNORECASE)
    if m2:
        reviews = m2.group(1)

    return rating, reviews

# -------------------------
# AlternativeTo extractors
# -------------------------

def _extract_alternativeto_official_website(soup: BeautifulSoup) -> str:
    """
    Prefer 'Official Website' block on /about/ pages.
    Returns ONLY a likely official external website (never social/shorteners/AlternativeTo).
    """

    # 1) Strong signal: explicit "Official Website" label
    for a in soup.select("a[href]"):
        href = (a.get("href") or "").strip()
        if not href.startswith(("http://", "https://")):
            continue

        txt = (a.get_text(" ", strip=True) or "").strip().lower()

        if txt in ("official website", "website", "homepage", "official site", "visit website") or "official website" in txt:
            href2 = _clean_website_url(href)
            # enforce official-only here
            if href2 and _looks_like_official_site(href2):
                return href2

    # 2) Fallback: score only acceptable outbound links, keep only "official"
    candidates: list[tuple[int, str]] = []
    for a in soup.select("a[href]"):
        href = (a.get("href") or "").strip()
        if not href.startswith(("http://", "https://")):
            continue

        href2 = _clean_website_url(href)
        if not href2:
            continue

        # only accept "official" class here
        if _classify_website(href2) != "official":
            continue

        text = (a.get_text(" ", strip=True) or "").lower()
        score = 0
        if any(k in text for k in ["official", "website", "visit", "homepage", "site"]):
            score += 10
        if any(k in text for k in ["privacy", "terms", "login", "sign in", "share", "reddit"]):
            score -= 10

        candidates.append((score, href2))

    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        return candidates[0][1]

    return ""


# -------------------------
# Other helpers used below
# -------------------------

def make_soup(text: str):
    t = (text or "").lstrip()
    if t.startswith(("<?xml", "<rss", "<feed", "<urlset")):
        return BeautifulSoup(text, "xml")
    return BeautifulSoup(text, "html.parser")


def _norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def _first_nonempty(*vals: str) -> str:
    for v in vals:
        if v and v.strip():
            return v.strip()
    return ""


def _to_float_or_empty(x):
    try:
        if x is None:
            return ""
        s = str(x).strip()
        if not s:
            return ""
        return float(s)
    except Exception:
        return ""


def _to_int_or_empty(x):
    try:
        if x is None:
            return ""
        s = str(x).strip()
        if not s:
            return ""
        return int(float(s))
    except Exception:
        return ""


def _split_country_region(raw: str) -> tuple[str, str]:
    if not raw:
        return "", ""
    parts = [p.strip() for p in str(raw).split("/") if p.strip()]
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " / ".join(parts[1:])


# NOTE: you already have these in your file; keep your existing implementations:
# - _extract_section_bullets
# - _extract_alternativeto_category_fallback
# - _extract_alternativeto_rating_and_reviews


def extract_listing_basic(listing_url: str, html: str, directory_key: str) -> dict:
    """
    Best-effort extraction from a single listing/detail page.
    MUST ALWAYS return a dict.
    """
    try:
        source_url = listing_url
        soup = make_soup(html)

        # ---- NAME ----
        og_title = soup.select_one('meta[property="og:title"]')
        meta_title = og_title.get("content") if og_title else ""

        h1 = soup.select_one("h1")
        h1_text = h1.get_text(" ", strip=True) if h1 else ""

        title_tag = soup.select_one("title")
        title_text = title_tag.get_text(" ", strip=True) if title_tag else ""

        name = _first_nonempty(_norm(meta_title), _norm(h1_text), _norm(title_text))

        if directory_key == "alternativeto" and name:
            name = name.replace("| AlternativeTo", "").strip()
            name = name.split(":", 1)[0].strip()
            name = name.split(" - ", 1)[0].strip()

        # ---- DESCRIPTION ----
        meta_desc = soup.select_one('meta[name="description"]')
        meta_desc_text = meta_desc.get("content") if meta_desc else ""

        og_desc = soup.select_one('meta[property="og:description"]')
        og_desc_text = og_desc.get("content") if og_desc else ""

        p = soup.select_one("p")
        p_text = p.get_text(" ", strip=True) if p else ""

        description = _first_nonempty(_norm(meta_desc_text), _norm(og_desc_text), _norm(p_text))

        # ---- DEFAULTS ----
        website = ""
        website_type = "missing"
        rating = ""
        reviews_count = ""
        category = ""
        pricing = ""
        country_raw = ""
        country = ""
        region = ""

        if directory_key == "alternativeto":
            # pricing
            cost_items = _extract_section_bullets(soup, "Cost / License")
            if cost_items:
                pricing = " / ".join(cost_items)

            # category/type
            app_type_items = []
            for heading in [
                "Application type",
                "Application type / category",
                "Category",
                "Categories",
                "Type",
            ]:
                items = _extract_section_bullets(soup, heading)
                if items:
                    app_type_items = items
                    break

            if not app_type_items:
                app_type_items = _extract_alternativeto_category_fallback(soup)

            if app_type_items:
                seen = set()
                cleaned = []
                for x in app_type_items:
                    x = (x or "").strip()
                    if not x or x in seen:
                        continue
                    seen.add(x)
                    cleaned.append(x)
                category = " / ".join(cleaned[:3])

            # origin (country/region)
            origin_items = _extract_section_bullets(soup, "Origin")
            if origin_items:
                country_raw = " / ".join(origin_items)

            # website (STRICT)
            website = _extract_alternativeto_official_website(soup) or ""
            website = _clean_website_url(website)

            # enforce official-only for AlternativeTo output
            if website and _classify_website(website) == "official":
                website_type = "official"
            else:
                website = ""
                website_type = "missing"

            # rating + reviews
            rating, reviews_count = _extract_alternativeto_rating_and_reviews(soup)

        else:
            # generic mode: score outbound links
            candidates = []
            for a in soup.select("a[href]"):
                href = (a.get("href") or "").strip()
                if not href.startswith(("http://", "https://")):
                    continue
                href2 = _clean_website_url(href)
                if not href2:
                    continue

                text = (a.get_text(" ", strip=True) or "").lower()
                score = 0
                if any(k in text for k in ["official", "website", "visit", "homepage", "site"]):
                    score += 10
                if any(k in text for k in ["privacy", "terms", "login", "sign in", "share"]):
                    score -= 8
                if _classify_website(href2) == "official":
                    score += 5

                candidates.append((score, href2))

            if candidates:
                candidates.sort(key=lambda x: x[0], reverse=True)
                website = candidates[0][1]
                website_type = _classify_website(website) if website else "missing"
            else:
                website = ""
                website_type = "missing"

        # ---- country split ----
        if country_raw:
            country, region = _split_country_region(country_raw)

        # ---- numeric normalization ----
        rating = _to_float_or_empty(rating)
        reviews_count = _to_int_or_empty(reviews_count)

        return {
            "directory_key": directory_key,
            "source_url": source_url,
            "name": name,
            "description": description,
            "website": website,
            "website_type": website_type,
            "category": category,
            "pricing": pricing,
            "rating": rating,
            "reviews_count": reviews_count,
            "country": country,
            "region": region,
        }


    except Exception as e:

        if globals().get("DEBUG_EXTRACT", False):
            import traceback

            print(

                "[EXTRACT][ERROR]",

                "directory_key=", directory_key if "directory_key" in locals() else "",

                "url=", listing_url if "listing_url" in locals() else "",

                "html_len=", len(html) if "html" in locals() and html else 0,

                "error=", type(e).__name__,

            )

            traceback.print_exc()

        return {

            "directory_key": directory_key if "directory_key" in locals() else "",

            "source_url": listing_url if "listing_url" in locals() else "",

            "name": "",

            "description": "",

            "website": "",

            "website_type": "missing",

            "category": "",

            "pricing": "",

            "rating": "",

            "reviews_count": "",

            "country": "",

            "region": "",

        }
