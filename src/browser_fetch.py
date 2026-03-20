from __future__ import annotations

from apify import Actor
from playwright.async_api import async_playwright


async def render_html(url: str, timeout_ms: int = 60000, proxy_server: str | None = None) -> str | None:
    """
    Render a page in Chromium and return HTML.
    Includes browser-like settings + logs so we can see what happens.
    Optional proxy_server like: "http://user:pass@host:port" or "http://host:port".
    """
    Actor.log.info(f"[PW] Rendering: {url}")

    launch_kwargs = {"headless": True}
    if proxy_server:
        launch_kwargs["proxy"] = {"server": proxy_server}

    async with async_playwright() as p:
        browser = await p.chromium.launch(**launch_kwargs)

        context = await browser.new_context(
            viewport={"width": 1365, "height": 900},
            locale="en-US",
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
        )

        page = await context.new_page()

        # Make it look like a real navigation
        await page.set_extra_http_headers({
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Upgrade-Insecure-Requests": "1",
        })

        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            status = resp.status if resp else None
            Actor.log.info(f"[PW] goto status={status} url={url}")

            # Wait a bit for client-side rendering if any
            await page.wait_for_timeout(1500)

            html = await page.content()
            Actor.log.info(f"[PW] html_len={len(html)} url={url}")

            # If we got a block page, log title for debugging
            title = await page.title()
            Actor.log.info(f"[PW] title={title!r}")

            return html

        except Exception as e:
            Actor.log.warning(f"[PW][ERROR] {type(e).__name__}: {e}")
            return None
        finally:
            await context.close()
            await browser.close()
