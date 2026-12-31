"""Step 3 — Fetch real historical financials from SEC EDGAR (100% free, no key).

WHY THIS FILE EXISTS:
Before an AI agent can analyze Apple or Microsoft, it needs trustworthy,
official numbers — not numbers guessed from LLM memory. SEC EDGAR is the
US government's primary database of public company filings.

How this file works:
  1. Translate stock ticker ("AAPL") -> 10-digit SEC CIK ("0000320193").
  2. Download the company's official `companyfacts` JSON from SEC EDGAR.
  3. Filter messy XBRL data into clean annual (`10-K`) values per fiscal year.
  4. Return a simple Python dict (values in $ Billions) ready for Step 2 math!

Run this file directly to see Apple's real last 3 fiscal years:
    python -m tools.financial_tools
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import requests

from config import settings

# SEC requires a descriptive User-Agent header ("AppName contact@email.com").
SEC_HEADERS = {"User-Agent": settings.sec_user_agent}

# Cache ticker -> CIK map in memory so we only download it once per run.
_TICKER_TO_CIK_CACHE: dict[str, dict[str, str]] = {}

# Each metric maps to:
#   is_flow: True for Income/Cash Flow (must span ~12 months),
#            False for Balance Sheet (single-day snapshot, no `start` date).
#   tags:    US-GAAP XBRL tag names to check (companies sometimes switch tags!).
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


def _load_ticker_map() -> dict[str, dict[str, str]]:
    """Download SEC's official ticker -> (CIK, company name) mapping once."""
    if _TICKER_TO_CIK_CACHE:
        return _TICKER_TO_CIK_CACHE

    url = "https://www.sec.gov/files/company_tickers.json"
    response = requests.get(url, headers=SEC_HEADERS, timeout=20)
    response.raise_for_status()

    for entry in response.json().values():
        ticker = entry["ticker"].upper()
        # Pad CIK with leading zeros so it is always 10 digits (e.g. "0000320193").
        cik = str(entry["cik_str"]).zfill(10)
        _TICKER_TO_CIK_CACHE[ticker] = {
            "cik": cik,
            "name": entry["title"],
        }

    return _TICKER_TO_CIK_CACHE


def get_company_info(ticker: str) -> dict[str, str]:
    """Look up a company's permanent 10-digit CIK and official SEC name."""
    ticker_upper = ticker.strip().upper()
    ticker_map = _load_ticker_map()
    if ticker_upper not in ticker_map:
        raise ValueError(
            f"Ticker '{ticker_upper}' not found in SEC EDGAR. "
            "Note: SEC EDGAR covers US publicly listed companies."
        )
    return ticker_map[ticker_upper]


def fetch_company_facts(cik: str) -> dict[str, Any]:
    """Download the raw XBRL Company Facts JSON for a 10-digit CIK."""
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    response = requests.get(url, headers=SEC_HEADERS, timeout=30)
    response.raise_for_status()
    return response.json()


def _is_full_year_period(start_str: str, end_str: str) -> bool:
    """Return True if start->end spans roughly one full fiscal year (~340-385 days).

    Why not check `== 365`? Companies like Apple use 52/53-week calendars, so a
    full fiscal year can be 364 or 371 days!
    """
    start_date = datetime.strptime(start_str, "%Y-%m-%d")
    end_date = datetime.strptime(end_str, "%Y-%m-%d")
    days = (end_date - start_date).days
    return 340 <= days <= 385


def _extract_annual_values(
    us_gaap_facts: dict[str, Any],
    tags: list[str],
    is_flow: bool,
    years: int,
) -> tuple[dict[int, float], dict[int, str]]:
    """Extract clean annual values (in $ Billions) from US-GAAP XBRL tags.

    Returns:
        (values_by_year, end_dates_by_year)
    """
    # year -> (filed_date, priority_rank, value_billions, end_date)
    best_by_year: dict[int, tuple[str, int, float, str]] = {}

    for priority_rank, tag in enumerate(tags):
        tag_data = us_gaap_facts.get(tag)
        if not tag_data:
            continue

        usd_entries = tag_data.get("units", {}).get("USD", [])
        for entry in usd_entries:
            # 1. Keep ONLY annual 10-K filings (skip quarterly 10-Q reports!).
            if entry.get("form") != "10-K":
                continue

            end_str = entry.get("end")
            filed_str = entry.get("filed", "")
            val = entry.get("val")
            if not end_str or val is None:
                continue

            # 2. Flow metrics (Income/Cash Flow) MUST span ~12 months.
            #    Snapshot metrics (Balance Sheet) only have an `end` date.
            if is_flow:
                start_str = entry.get("start")
                if not start_str or not _is_full_year_period(start_str, end_str):
                    continue

            # 3. Use the period `end` date's year — NOT `entry["fy"]`!
            #    Gotcha: inside a FY2024 10-K, SEC stamps comparative 2022 data
            #    with fy=2024. The `end` date ("2022-09-24") gives the TRUE year!
            period_year = int(end_str[:4])
            val_billions = round(float(val) / 1_000_000_000, 2)

            existing = best_by_year.get(period_year)
            # Keep the most recently filed value (handles restatements!).
            # If filed dates tie, prefer the higher-priority tag (lower rank).
            if existing is None or (filed_str, -priority_rank) > (existing[0], -existing[1]):
                best_by_year[period_year] = (filed_str, priority_rank, val_billions, end_str)

    # Keep only the most recent `years` fiscal years, sorted oldest -> newest.
    selected_years = sorted(best_by_year.keys())[-years:]
    values = {yr: best_by_year[yr][2] for yr in selected_years}
    end_dates = {yr: best_by_year[yr][3] for yr in selected_years}
    return values, end_dates


def get_annual_financials(ticker: str, years: int = 3) -> dict[str, Any]:
    """Fetch clean, annual SEC EDGAR financials for a US ticker (in $ Billions).

    Example return shape:
        {
            "ticker": "AAPL",
            "company_name": "Apple Inc.",
            "cik": "0000320193",
            "currency": "USD",
            "scale": "billions",
            "period_end_dates": {2022: "2022-09-24", 2023: "2023-09-30", 2024: "2024-09-28"},
            "metrics": {
                "revenue": {2022: 394.33, 2023: 383.29, 2024: 391.04},
                ...
            },
        }
    """
    info = get_company_info(ticker)
    facts_json = fetch_company_facts(info["cik"])
    us_gaap = facts_json.get("facts", {}).get("us-gaap", {})

    metrics: dict[str, dict[int, float]] = {}
    period_end_dates: dict[int, str] = {}

    for metric_name, (is_flow, tags) in METRIC_TAGS.items():
        values, end_dates = _extract_annual_values(
            us_gaap_facts=us_gaap,
            tags=tags,
            is_flow=is_flow,
            years=years,
        )
        metrics[metric_name] = values
        # Record representative fiscal year end dates (revenue is usually populated).
        for yr, date_str in end_dates.items():
            period_end_dates.setdefault(yr, date_str)

    return {
        "ticker": ticker.strip().upper(),
        "company_name": info["name"],
        "cik": info["cik"],
        "currency": "USD",
        "scale": "billions",
        "source": "SEC EDGAR Company Facts API (10-K)",
        "period_end_dates": dict(sorted(period_end_dates.items())),
        "metrics": metrics,
    }


# Quick test — runs ONLY when you execute: `python -m tools.financial_tools`
if __name__ == "__main__":
    for sample_ticker in ("AAPL", "MSFT"):
        print(f"\n=== {sample_ticker} (Last 3 Fiscal Years, $ Billions) ===")
        data = get_annual_financials(sample_ticker, years=3)
        print(f"Company: {data['company_name']} | CIK: {data['cik']}")
        print(f"Period end dates: {data['period_end_dates']}")
        for name, by_year in data["metrics"].items():
            print(f"  {name:20s}: {by_year}")
