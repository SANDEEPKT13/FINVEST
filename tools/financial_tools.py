"""Step 3 — Pull real annual financials from SEC EDGAR (free, no API key).

Flow:
  ticker ("AAPL") -> 10-digit CIK ("0000320193") -> SEC companyfacts JSON
  -> filter to clean yearly 10-K numbers -> return dict in $ Billions

Test it directly (with debug=True so you can see everything retrieved):
  python -m tools.financial_tools
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import requests

from config import settings

# SEC doesn't need an API key, just wants to know who is calling (app + email).
SEC_HEADERS = {"User-Agent": settings.sec_user_agent}

# Simple in-memory cache so we don't re-download the huge ticker list every call.
_TICKER_TO_CIK_CACHE: dict[str, dict[str, str]] = {}

# Map our clean metric names -> (is_flow, list of US-GAAP tags to try).
# is_flow = True  -> Income / Cash Flow (number covers ~12 months, has start + end date)
# is_flow = False -> Balance Sheet (snapshot on one date, only has end date)
# Multiple tags are listed because companies don't always use the exact same XBRL label.
METRIC_TAGS: dict[str, tuple[bool, list[str]]] = {
    "revenue": (
        True,
        [
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "Revenues",
            "SalesRevenueNet",
            "SalesRevenueGoodsNet",
        ],
    ),
    "gross_profit": (True, ["GrossProfit"]),
    "operating_income": (True, ["OperatingIncomeLoss"]),
    "net_income": (True, ["NetIncomeLoss"]),
    "operating_cash_flow": (
        True,
        [
            "NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        ],
    ),
    "capex": (True, ["PaymentsToAcquirePropertyPlantAndEquipment"]),
    "total_assets": (False, ["Assets"]),
    "total_liabilities": (False, ["Liabilities"]),
    "total_equity": (
        False,
        [
            "StockholdersEquity",
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        ],
    ),
    "long_term_debt": (
        False,
        ["LongTermDebtNoncurrent", "LongTermDebt"],
    ),
    "short_term_debt": (
        False,
        ["LongTermDebtCurrent", "ShortTermBorrowings", "DebtCurrent"],
    ),
}


def _load_ticker_map(debug: bool = False) -> dict[str, dict[str, str]]:
    """Download SEC's ticker -> CIK + name map once and save it in cache."""
    # If we already downloaded it earlier in this run, just reuse it.
    if _TICKER_TO_CIK_CACHE:
        if debug:
            print(f"[debug] Ticker map cache HIT ({len(_TICKER_TO_CIK_CACHE)} tickers in memory)")
        return _TICKER_TO_CIK_CACHE

    url = "https://www.sec.gov/files/company_tickers.json"
    if debug:
        print(f"[debug] GET {url}")
    response = requests.get(url, headers=SEC_HEADERS, timeout=20)
    # Fail loudly right here if SEC returns 403 / 404 / 500 instead of crashing later.
    response.raise_for_status()

    # .values() skips the numeric string keys ("0", "1", "2"...) in SEC's JSON.
    for entry in response.json().values():
        ticker = entry["ticker"].upper()
        # SEC gives CIK as a plain int like 320193, but the URL needs 10 digits.
        # zfill(10) adds zeros in front: "320193" -> "0000320193"
        cik = str(entry["cik_str"]).zfill(10)
        _TICKER_TO_CIK_CACHE[ticker] = {
            "cik": cik,
            "name": entry["title"],
        }

    if debug:
        print(f"[debug] Loaded {len(_TICKER_TO_CIK_CACHE)} SEC tickers (HTTP {response.status_code})")
    return _TICKER_TO_CIK_CACHE


def get_company_info(ticker: str, debug: bool = False) -> dict[str, str]:
    """Turn a ticker like 'aapl' into {'cik': '0000320193', 'name': 'Apple Inc.'}."""
    # Clean spaces and lowercase input, e.g. " aapl " -> "AAPL"
    ticker_upper = ticker.strip().upper()
    ticker_map = _load_ticker_map(debug=debug)

    if ticker_upper not in ticker_map:
        raise ValueError(
            f"Ticker '{ticker_upper}' not found in SEC EDGAR. "
            "SEC EDGAR only covers US publicly listed companies."
        )
    info = ticker_map[ticker_upper]
    if debug:
        print(f"[debug] Resolved {ticker_upper} -> CIK {info['cik']} ({info['name']})")
    return info


def fetch_company_facts(cik: str, debug: bool = False) -> dict[str, Any]:
    """Fetch the full raw XBRL facts JSON for one company from SEC."""
    # Example URL: https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    if debug:
        print(f"[debug] GET {url}")
    response = requests.get(url, headers=SEC_HEADERS, timeout=30)
    response.raise_for_status()
    data = response.json()
    if debug:
        tag_count = len(data.get("facts", {}).get("us-gaap", {}))
        print(f"[debug] Received companyfacts JSON (HTTP {response.status_code}, {tag_count} us-gaap tags)")
    return data


def _is_full_year_period(start_str: str, end_str: str) -> bool:
    """Check if start -> end is roughly one full year (340 to 385 days)."""
    # Turn date strings like "2024-09-28" into real Python dates so we can subtract them.
    start_date = datetime.strptime(start_str, "%Y-%m-%d")
    end_date = datetime.strptime(end_str, "%Y-%m-%d")
    days = (end_date - start_date).days
    # Not checking `== 365` because some companies use 52/53-week calendars (364 or 371 days).
    return 340 <= days <= 385


def _extract_annual_values(
    us_gaap_facts: dict[str, Any],
    tags: list[str],
    is_flow: bool,
    years: int,
    metric_name: str = "",
    debug: bool = False,
) -> tuple[dict[int, float], dict[int, str]]:
    """Pull out clean yearly values (in $ Billions) from a list of fallback XBRL tags."""
    # Stores best entry found for each year:
    # { year: (filed_date, priority_rank, value_in_billions, end_date, tag_used) }
    best_by_year: dict[int, tuple[str, int, float, str, str]] = {}
    tags_found: list[str] = []
    entries_kept_10k = 0

    # enumerate gives both index (0, 1, 2...) and tag name.
    # Lower index = tag we trust first if two tags have the same filed date.
    for priority_rank, tag in enumerate(tags):
        tag_data = us_gaap_facts.get(tag)
        if not tag_data:
            continue
        tags_found.append(tag)

        # Safely walk nested dicts: units -> USD -> list of reported values.
        usd_entries = tag_data.get("units", {}).get("USD", [])
        for entry in usd_entries:
            # Skip quarterly (10-Q) and event (8-K) numbers; only want annual 10-K.
            if entry.get("form") != "10-K":
                continue

            end_str = entry.get("end")
            filed_str = entry.get("filed", "")
            val = entry.get("val")
            if not end_str or val is None:
                continue

            # For Income & Cash Flow metrics, make sure the number covers ~12 months
            # (sometimes 10-K also contains 3-month numbers we don't want).
            if is_flow:
                start_str = entry.get("start")
                if not start_str or not _is_full_year_period(start_str, end_str):
                    continue

            entries_kept_10k += 1

            # Grab the year from end date ("2022-09-24" -> 2022), NOT entry["fy"].
            # Big SEC gotcha: inside the 2024 10-K, even old 2022 numbers get fy=2024!
            period_year = int(end_str[:4])

            # Raw SEC numbers are in single dollars, so divide by 1e9 for $ Billions.
            val_billions = round(float(val) / 1_000_000_000, 2)

            existing = best_by_year.get(period_year)
            # Tuple comparison checks left-to-right:
            #   1st: newer filed_date wins (picks up restatements / corrections).
            #   2nd: if same filed_date, lower priority_rank wins (using minus flips > to <).
            if existing is None or (filed_str, -priority_rank) > (existing[0], -existing[1]):
                best_by_year[period_year] = (filed_str, priority_rank, val_billions, end_str, tag)

    # Sort years oldest -> newest, then slice [-years:] to keep only the latest N years.
    selected_years = sorted(best_by_year.keys())[-years:]
    # Pull just the value (index 2) and end date (index 3) out of each saved tuple.
    values = {yr: best_by_year[yr][2] for yr in selected_years}
    end_dates = {yr: best_by_year[yr][3] for yr in selected_years}

    if debug:
        if not selected_years:
            print(f"[debug]   {metric_name:20s}: MISSING (tried tags {tags})")
        else:
            details = ", ".join(
                f"{yr}=${best_by_year[yr][2]}B (tag={best_by_year[yr][4]}, end={best_by_year[yr][3]}, filed={best_by_year[yr][0]})"
                for yr in selected_years
            )
            print(
                f"[debug]   {metric_name:20s}: matched {tags_found} | "
                f"{entries_kept_10k} annual 10-K rows -> {details}"
            )

    return values, end_dates


def get_annual_financials(
    ticker: str,
    years: int = 3,
    debug: bool = False,
) -> dict[str, Any]:
    """Main function: fetch clean 10-K financials for a US ticker in $ Billions."""
    if debug:
        print(f"\n[debug] --- Starting SEC fetch for {ticker.upper()} (years={years}) ---")

    info = get_company_info(ticker, debug=debug)
    facts_json = fetch_company_facts(info["cik"], debug=debug)
    us_gaap = facts_json.get("facts", {}).get("us-gaap", {})

    metrics: dict[str, dict[int, float]] = {}
    period_end_dates: dict[int, str] = {}

    if debug:
        print("[debug] Extracting metrics from us-gaap:")

    for metric_name, (is_flow, tags) in METRIC_TAGS.items():
        values, end_dates = _extract_annual_values(
            us_gaap_facts=us_gaap,
            tags=tags,
            is_flow=is_flow,
            years=years,
            metric_name=metric_name,
            debug=debug,
        )
        metrics[metric_name] = values
        # setdefault only adds yr -> date if that year isn't saved yet
        # (so earlier metrics like revenue set the main period end dates).
        for yr, date_str in end_dates.items():
            period_end_dates.setdefault(yr, date_str)

    return {
        "ticker": ticker.strip().upper(),
        "company_name": info["name"],
        "cik": info["cik"],
        "currency": "USD",
        "scale": "billions",
        "source": "SEC EDGAR Company Facts API (10-K)",
        # dict(sorted(...)) keeps the years in order: 2024, 2025, 2026
        "period_end_dates": dict(sorted(period_end_dates.items())),
        "metrics": metrics,
    }


# Only runs when I run this file directly (not when another file imports it).
if __name__ == "__main__":
    for sample_ticker in ("AAPL", "MSFT"):
        data = get_annual_financials(sample_ticker, years=3, debug=True)
        print(f"\n=== FINAL CLEAN OUTPUT: {data['company_name']} ({data['ticker']}) ===")
        print(f"CIK: {data['cik']} | Period end dates: {data['period_end_dates']}")
        for name, by_year in data["metrics"].items():
            # `:20s` pads the name to 20 characters so all colons line up nicely.
            print(f"  {name:20s}: {by_year}")
