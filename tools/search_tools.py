"""Step 5a — Free web & news search tool using DuckDuckGo (`ddgs`).

Flow:
  query -> DuckDuckGo NEWS search (falls back to web search if empty)
  -> extract domain -> deduplicate URLs -> tag reliability (high/medium/low)
  -> return clean list of source dicts

Setup (free, no API key):
  pip install ddgs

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
) -> list[dict[str, str]]:
    """Turn raw DuckDuckGo entries into consistent dicts and drop duplicate URLs."""
    cleaned: list[dict[str, str]] = []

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

        entry = {
            "title": (item.get("title") or "").strip(),
            "url": url,
            "domain": domain,
            "source": (item.get("source") or domain).strip(),
            # Regular web results usually don't include a publish date.
            "date": (item.get("date") or "unknown").strip(),
            "snippet": (item.get("body") or "").strip(),
            "reliability": reliability,
            "search_type": search_type,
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
) -> list[dict[str, str]]:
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
    results: list[dict[str, str]] = []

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
) -> list[dict[str, str]]:
    """Run several queries and merge them into one duplicate-free list."""
    combined: list[dict[str, str]] = []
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


# Only runs when I run this file directly (not when imported by research_agent.py).
if __name__ == "__main__":
    sample_queries = [
        "Microsoft CapEx AI data center spending",
        "Apple recent regulatory news EU antitrust",
    ]
    articles = search_multiple_queries(sample_queries, max_results_per_query=4, debug=True)

    print("\n=== FINAL CLEAN SEARCH RESULTS ===")
    for i, a in enumerate(articles, start=1):
        print(f"\n{i}. [{a['reliability'].upper()}] {a['title']}")
        print(f"   Source: {a['source']} | Date: {a['date']} | Type: {a['search_type']}")
        print(f"   URL:    {a['url']}")
        print(f"   Note:   {a['snippet'][:180]}...")
