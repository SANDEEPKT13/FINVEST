"""Step 5a — Free web & news search + full-article reader using DuckDuckGo (`ddgs`).

Flow:
  query -> DuckDuckGo NEWS search (falls back to web search if empty)
  -> extract domain -> deduplicate URLs -> tag reliability (high/medium/low)
  -> optionally fetch full cleaned article text for top reliable URLs
     (keeping short snippet alongside full_text, falling back cleanly if blocked!)

Setup (free, no API key):
  pip install ddgs beautifulsoup4

Test it directly (with debug=True so you can inspect every result):
  python -m tools.search_tools
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

# Trusted domains for financial research.
# Keep these as plain root domains so subdomains like "news.microsoft.com" also match.
HIGH_RELIABILITY_DOMAINS = (
    "sec.gov",
    "reuters.com",
    "bloomberg.com",
    "wsj.com",
    "ft.com",
    "cnbc.com",
    "apnews.com",
    "microsoft.com",
    "apple.com",
    "nvidia.com",
    "tesla.com",
    "alphabet.com",
    "abc.xyz",
)

MEDIUM_RELIABILITY_DOMAINS = (
    "yahoo.com",
    "marketwatch.com",
    "forbes.com",
    "barrons.com",
    "investing.com",
    "investopedia.com",
    "techcrunch.com",
    "theverge.com",
    "businessinsider.com",
    "seekingalpha.com",
    "fool.com",
)

# Used to rank which articles we bother downloading full text for first.
_RELIABILITY_RANK = {"high": 0, "medium": 1, "low": 2}

# Friendly browser-like header so normal news sites don't drop default Python requests.
_FETCH_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}


def extract_domain(url: str) -> str:
    """Pull just the domain from a full URL, e.g. 'https://www.cnbc.com/2026/a' -> 'cnbc.com'."""
    # urlparse splits a URL into scheme ("https"), netloc ("www.cnbc.com"), path ("/2026/a").
    netloc = urlparse(url).netloc.lower()
    # Remove leading "www." if present (using removeprefix, NOT lstrip — lstrip trims individual chars!).
    return netloc.removeprefix("www.")


def score_source_reliability(domain: str) -> str:
    """Label a domain 'high', 'medium', or 'low' based on our trust lists."""
    # Check exact match OR true subdomain match (e.g. "finance.yahoo.com" ends with ".yahoo.com").
    # Checking the dot avoids a sneaky fake site like "notreuters.com" matching "reuters.com"!
    if any(domain == d or domain.endswith("." + d) for d in HIGH_RELIABILITY_DOMAINS):
        return "high"
    if any(domain == d or domain.endswith("." + d) for d in MEDIUM_RELIABILITY_DOMAINS):
        return "medium"
    return "low"


def _clean_results(
    raw_results: list[dict[str, Any]],
    search_type: str,
    seen_urls: set[str],
    debug: bool = False,
) -> list[dict[str, Any]]:
    """Turn raw DuckDuckGo entries into consistent dicts and drop duplicate URLs."""
    cleaned: list[dict[str, Any]] = []

    for item in raw_results:
        # News search uses "url"; regular web search uses "href" — handle both!
        url = (item.get("url") or item.get("href") or "").strip()
        if not url:
            continue

        # set lookup is instant and prevents keeping the exact same article twice.
        if url in seen_urls:
            if debug:
                print(f"[debug]   Skipped duplicate URL: {url}")
            continue
        seen_urls.add(url)

        domain = extract_domain(url)
        reliability = score_source_reliability(domain)

        entry: dict[str, Any] = {
            "title": (item.get("title") or "").strip(),
            "url": url,
            "domain": domain,
            "source": (item.get("source") or domain).strip(),
            # Regular web results usually don't include a publish date.
            "date": (item.get("date") or "unknown").strip(),
            "snippet": (item.get("body") or "").strip(),
            "reliability": reliability,
            "search_type": search_type,
            # Filled in later if we call enrich_articles_with_full_text().
            "full_text": None,
            "content_type": "snippet",
        }
        cleaned.append(entry)

        if debug:
            print(
                f"[debug]   [{reliability.upper():6s}] {entry['date'][:10]:10s} | "
                f"{domain} | {entry['title'][:65]}"
            )

    return cleaned


def search_company_news(
    query: str,
    max_results: int = 5,
    debug: bool = False,
) -> list[dict[str, Any]]:
    """Search recent news for a company/topic; fall back to web search if news is empty."""
    # Import inside the function so importing this file gives a clear install hint if missing.
    try:
        from ddgs import DDGS
    except ImportError as exc:
        raise ImportError(
            "The `ddgs` package is not installed. Run: pip install ddgs"
        ) from exc

    if debug:
        print(f"\n[debug] --- DuckDuckGo NEWS search: '{query}' (max={max_results}) ---")

    seen_urls: set[str] = set()
    results: list[dict[str, Any]] = []

    # `with DDGS() as ddgs:` opens and cleanly closes the search session.
    with DDGS() as ddgs:
        # 1. Try news search first (gives publish dates & source names!).
        raw_news = list(ddgs.news(query, max_results=max_results))
        if debug:
            print(f"[debug] Raw news results received: {len(raw_news)}")
        results.extend(_clean_results(raw_news, "news", seen_urls, debug=debug))

        # 2. If news returned nothing, fall back to normal web search so we still get context.
        if not results:
            if debug:
                print(f"[debug] News empty — falling back to WEB search: '{query}'")
            raw_web = list(ddgs.text(query, max_results=max_results))
            if debug:
                print(f"[debug] Raw web results received: {len(raw_web)}")
            results.extend(_clean_results(raw_web, "web", seen_urls, debug=debug))

    if debug:
        print(f"[debug] Returning {len(results)} unique cleaned result(s)")
    return results


def search_multiple_queries(
    queries: list[str],
    max_results_per_query: int = 4,
    debug: bool = False,
) -> list[dict[str, Any]]:
    """Run several queries and merge them into one duplicate-free list."""
    combined: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for q in queries:
        batch = search_company_news(q, max_results=max_results_per_query, debug=debug)
        for item in batch:
            # Deduplicate again across queries (same article often matches 2 queries).
            if item["url"] not in seen_urls:
                seen_urls.add(item["url"])
                combined.append(item)

    if debug:
        print(f"\n[debug] Combined total across {len(queries)} queries: {len(combined)} unique article(s)")
    return combined


def fetch_article_text(
    url: str,
    max_chars: int = 15_000,
    timeout: int = 10,
    debug: bool = False,
) -> str | None:
    """Download a webpage and return clean paragraph text (or None if blocked/too short)."""
    # Local imports keep error messages helpful if beautifulsoup4 isn't installed yet.
    try:
        import requests
        from bs4 import BeautifulSoup
    except ImportError as exc:
        raise ImportError(
            "Install required packages first: pip install requests beautifulsoup4"
        ) from exc

    if debug:
        print(f"[debug]   Fetching full article: {url}")

    # News sites often block scrapers (403), put up paywalls, or time out.
    # Catch errors here so one blocked URL never crashes the whole agent!
    try:
        response = requests.get(url, headers=_FETCH_HEADERS, timeout=timeout)
        response.raise_for_status()
    except Exception as exc:
        if debug:
            print(f"[debug]   -> Could not fetch ({type(exc).__name__}: {exc}); keeping snippet")
        return None

    # Parse raw HTML into a searchable tree using Python's built-in "html.parser".
    soup = BeautifulSoup(response.text, "html.parser")

    # Strip noisy page parts so we don't feed menus, ads, or JS code to the LLM.
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript", "form"]):
        tag.decompose()

    # Keep only meaningful paragraphs (skip tiny junk like "Share", "Sign in", "Ad").
    paragraphs: list[str] = []
    for p in soup.find_all("p"):
        text = " ".join(p.get_text(" ", strip=True).split())
        if len(text) >= 40:
            paragraphs.append(text)

    full_text = "\n\n".join(paragraphs)

    # Very short output usually means a paywall, cookie wall, or JS-only page.
    if len(full_text) < 200:
        if debug:
            print(f"[debug]   -> Too short ({len(full_text)} chars, likely paywall/JS); keeping snippet")
        return None

    # Generous cap (15,000 chars ~= full normal news article) blocks giant junk pages.
    if len(full_text) > max_chars:
        if debug:
            print(f"[debug]   -> Trimmed from {len(full_text)} to {max_chars} chars")
        full_text = full_text[:max_chars]

    if debug:
        print(f"[debug]   -> OK! Extracted {len(full_text)} chars ({len(paragraphs)} paragraphs)")
    return full_text


def enrich_articles_with_full_text(
    articles: list[dict[str, Any]],
    max_articles: int = 3,
    max_chars: int = 15_000,
    debug: bool = False,
) -> list[dict[str, Any]]:
    """Fetch full_text for the top N most reliable articles while keeping every snippet."""
    # Make shallow copies so we don't silently modify the caller's original list.
    enriched = [dict(a) for a in articles]

    # Sort indices by trust tier (high -> medium -> low) without losing the list order.
    ranked_indices = sorted(
        range(len(enriched)),
        key=lambda i: _RELIABILITY_RANK.get(enriched[i].get("reliability", "low"), 2),
    )

    if debug:
        print(
            f"\n[debug] --- Enriching up to {max_articles} full article(s) "
            f"(high reliability first, max_chars={max_chars}) ---"
        )

    fetched_count = 0
    for idx in ranked_indices:
        if fetched_count >= max_articles:
            break
        text = fetch_article_text(enriched[idx]["url"], max_chars=max_chars, debug=debug)
        if text:
            enriched[idx]["full_text"] = text
            enriched[idx]["content_type"] = "full_article"
            fetched_count += 1
        # If blocked (text is None), full_text stays None and content_type stays "snippet".

    if debug:
        print(f"[debug] Enriched {fetched_count}/{len(enriched)} article(s) with full text")
    return enriched


# Only runs when I run this file directly (not when imported by research_agent.py).
if __name__ == "__main__":
    sample_queries = [
        "Microsoft CapEx AI data center spending",
        "Apple recent regulatory news EU antitrust",
    ]
    articles = search_multiple_queries(sample_queries, max_results_per_query=4, debug=True)
    articles = enrich_articles_with_full_text(articles, max_articles=3, debug=True)

    print("\n=== FINAL CLEAN SEARCH RESULTS ===")
    for i, a in enumerate(articles, start=1):
        text_len = len(a["full_text"]) if a["full_text"] else 0
        print(f"\n{i}. [{a['reliability'].upper()}] {a['title']}")
        print(
            f"   Source: {a['source']} | Date: {a['date']} | "
            f"Type: {a['content_type']} ({text_len} full chars)"
        )
        print(f"   URL:     {a['url']}")
        print(f"   Snippet: {a['snippet'][:160]}...")
        if a["full_text"]:
            print(f"   Full[0]: {a['full_text'][:220]}...")
