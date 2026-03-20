from __future__ import annotations

import random
import asyncio
from typing import Optional, Tuple
import httpx
from apify import Actor
from urllib.parse import urlparse
from .browser_fetch import render_html



DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/122.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
}


class Fetcher:
    """
    httpx compatibility-safe fetcher:
    - Some httpx versions do NOT allow `proxies=` per request.
    - So we apply proxies at client construction time when needed.
    """

    def __init__(self, use_proxy: bool = False, timeout_s: float = 25.0):
        self.use_proxy = bool(use_proxy)
        self.timeout = httpx.Timeout(timeout_s)
        self.client = httpx.AsyncClient(
            headers=DEFAULT_HEADERS,
            follow_redirects=True,
            timeout=self.timeout,
        )
        self.proxy_config = None

    async def ainit(self) -> None:
        """Call once after Actor init, inside `async with Actor:`."""
        if not self.use_proxy:
            return

        try:
            self.proxy_config = await Actor.create_proxy_configuration()
            Actor.log.info("[FETCHER] Proxy enabled via Actor.create_proxy_configuration()")
        except Exception as e:
            # Local runs or accounts without "Proxy external access" must not crash the Actor.
            Actor.log.warning(f"[FETCHER][PROXY_DISABLED] {type(e).__name__}: {e}")
            self.use_proxy = False
            self.proxy_config = None

    async def _new_proxy_url(self) -> Optional[str]:
        if not self.proxy_config:
            return None
        try:
            return await self.proxy_config.new_url()
        except Exception:
            return None

    async def get_html(self, url: str, max_retries: int = 3, use_playwright_fallback: bool = True) -> Tuple[
        Optional[str], int]:

        last_status = 0

        for attempt in range(1, max_retries + 1):
            await asyncio.sleep(random.uniform(0.2, 0.7))  # jitter
            proxy_url = await self._new_proxy_url() if self.use_proxy else None

            try:
                if proxy_url:
                    proxies = {"http://": proxy_url, "https://": proxy_url}
                    async with httpx.AsyncClient(
                        headers=DEFAULT_HEADERS,
                        follow_redirects=True,
                        timeout=self.timeout,
                        proxies=proxies,  # proxy at client creation
                    ) as proxied:
                        r = await proxied.get(url)
                else:
                    r = await self.client.get(url)

                last_status = r.status_code

                if r.status_code == 200 and r.text:
                    return r.text, r.status_code

                if r.status_code in (403, 429):
                    # Some sites (notably AlternativeTo) block plain HTTP frequently.
                    host = (urlparse(url).netloc or "").lower()
                    if host.startswith("www."):
                        host = host[4:]
                    is_alternativeto = host.endswith("alternativeto.net")

                    # PW-first for AlternativeTo; otherwise only if fallback enabled
                    if is_alternativeto or use_playwright_fallback:
                        Actor.log.info(f"[FETCH] HTTP blocked {r.status_code} {url} -> using Playwright")
                        try:
                            html = await render_html(url)
                            if html:
                                return html, 200
                        except Exception as e:
                            Actor.log.warning(f"[FETCH][PW_ERROR] {type(e).__name__}: {e}")

                    # If still blocked / PW didn't help, retry loop continues
                    continue

                return None, r.status_code

            except httpx.RequestError as e:
                Actor.log.warning(f"[FETCH][ERROR] {type(e).__name__}: {e} (attempt {attempt}/{max_retries})")
                continue

        return None, last_status or 0

    async def aclose(self) -> None:
        await self.client.aclose()
