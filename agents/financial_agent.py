"""Step 4 — Financial Agent (connects Step 3 + Step 2 + Step 1).

Job:
  1. Fetch real 10-K numbers from SEC EDGAR  (tools/financial_tools.py)
  2. Calculate exact margins, growth, FCF, D/E, CAGR in Python (tools/calculation_tools.py)
  3. Send those verified numbers to Gemini for plain-English analysis (services/llm.py)

Test it directly:
  python -m agents.financial_agent
"""

from __future__ import annotations

from typing import Any

from services.llm import extract_text, get_gemini
from tools.calculation_tools import (
    calculate_cagr,
    calculate_debt_to_equity,
    calculate_free_cash_flow,
    calculate_profit_margin,
    calculate_yoy_growth,
)
from tools.financial_tools import get_annual_financials


def _sum_debt(long_term: float | None, short_term: float | None) -> float | None:
    """Add long-term and short-term debt, handling missing pieces cleanly."""
    if long_term is None and short_term is None:
        return None
    # Treat a missing half as 0 only when the other half exists.
    return round((long_term or 0.0) + (short_term or 0.0), 2)


def compute_financial_metrics(raw_data: dict[str, Any]) -> dict[str, Any]:
    """Run all Step 2 Python formulas on the dict returned by SEC EDGAR."""
    m = raw_data["metrics"]
    # Sort fiscal years oldest -> newest (e.g. [2024, 2025, 2026]).
    years = sorted(raw_data["period_end_dates"].keys())

    # Dictionaries keyed by fiscal year so it's easy to read and print.
    gross_margin: dict[int, float | None] = {}
    operating_margin: dict[int, float | None] = {}
    net_margin: dict[int, float | None] = {}
    revenue_yoy: dict[int, float | None] = {}
    net_income_yoy: dict[int, float | None] = {}
    free_cash_flow: dict[int, float | None] = {}
    total_debt: dict[int, float | None] = {}
    debt_to_equity: dict[int, float | None] = {}

    for i, yr in enumerate(years):
        # .get(yr) returns None instead of crashing if a metric is missing for a year.
        rev = m["revenue"].get(yr)
        gross = m["gross_profit"].get(yr)
        op_inc = m["operating_income"].get(yr)
        net = m["net_income"].get(yr)
        ocf = m["operating_cash_flow"].get(yr)
        capex = m["capex"].get(yr)
        equity = m["total_equity"].get(yr)

        gross_margin[yr] = calculate_profit_margin(gross, rev)
        operating_margin[yr] = calculate_profit_margin(op_inc, rev)
        net_margin[yr] = calculate_profit_margin(net, rev)
        free_cash_flow[yr] = calculate_free_cash_flow(ocf, capex)

        debt = _sum_debt(m["long_term_debt"].get(yr), m["short_term_debt"].get(yr))
        total_debt[yr] = debt
        debt_to_equity[yr] = calculate_debt_to_equity(debt, equity)

        # YoY needs a previous year, so skip the very first year (i == 0).
        if i == 0:
            revenue_yoy[yr] = None
            net_income_yoy[yr] = None
        else:
            prev_yr = years[i - 1]
            revenue_yoy[yr] = calculate_yoy_growth(rev, m["revenue"].get(prev_yr))
            net_income_yoy[yr] = calculate_yoy_growth(net, m["net_income"].get(prev_yr))

    # Multi-year CAGR needs at least 2 years (e.g. 2024 -> 2026 means span = 2 years).
    rev_cagr = None
    ni_cagr = None
    if len(years) >= 2:
        first_yr, last_yr = years[0], years[-1]
        span = last_yr - first_yr
        rev_cagr = calculate_cagr(
            m["revenue"].get(first_yr), m["revenue"].get(last_yr), span
        )
        ni_cagr = calculate_cagr(
            m["net_income"].get(first_yr), m["net_income"].get(last_yr), span
        )

    return {
        "gross_margin_pct": gross_margin,
        "operating_margin_pct": operating_margin,
        "net_margin_pct": net_margin,
        "revenue_yoy_pct": revenue_yoy,
        "net_income_yoy_pct": net_income_yoy,
        "free_cash_flow_b": free_cash_flow,
        "total_debt_b": total_debt,
        "debt_to_equity_x": debt_to_equity,
        "revenue_cagr_pct": rev_cagr,
        "net_income_cagr_pct": ni_cagr,
    }


def _build_prompt(
    raw_data: dict[str, Any],
    calculated: dict[str, Any],
    question: str,
) -> str:
    """Turn raw + calculated dicts into a clean text summary for Gemini."""
    m = raw_data["metrics"]
    return f"""You are a careful financial analyst inside FINVEST AI.

Answer the user's question about {raw_data['company_name']} ({raw_data['ticker']}).

STRICT RULES:
1. Use ONLY the verified numbers given below (source: {raw_data['source']}).
2. Do NOT do new math, round differently, or guess missing facts.
3. If a value is None, mention it honestly as unavailable.
4. Keep the answer clear, structured, and easy for a learner to follow:
   - Quick Overview
   - Growth & Profitability (revenue, margins, YoY, CAGR)
   - Cash Flow & CapEx (mention if CapEx jumped sharply!)
   - Balance Sheet & Debt (note: short_term_debt may exclude items like commercial paper)
   - Direct Answer to the User's Question

User Question: {question}

Fiscal Period End Dates: {raw_data['period_end_dates']}
All dollar values are in USD Billions.

--- Raw SEC 10-K Figures ---
Revenue:             {m['revenue']}
Gross Profit:        {m['gross_profit']}
Operating Income:    {m['operating_income']}
Net Income:          {m['net_income']}
Operating Cash Flow: {m['operating_cash_flow']}
CapEx:               {m['capex']}
Total Assets:        {m['total_assets']}
Total Liabilities:   {m['total_liabilities']}
Total Equity:        {m['total_equity']}
Long-Term Debt:      {m['long_term_debt']}
Short-Term Debt:     {m['short_term_debt']}

--- Python-Calculated Metrics (Verified) ---
Gross Margin (%):      {calculated['gross_margin_pct']}
Operating Margin (%):  {calculated['operating_margin_pct']}
Net Margin (%):        {calculated['net_margin_pct']}
Revenue YoY (%):       {calculated['revenue_yoy_pct']}
Net Income YoY (%):    {calculated['net_income_yoy_pct']}
Free Cash Flow ($B):   {calculated['free_cash_flow_b']}
Total Debt ($B):       {calculated['total_debt_b']}
Debt-to-Equity (x):    {calculated['debt_to_equity_x']}
Revenue CAGR (%):      {calculated['revenue_cagr_pct']}
Net Income CAGR (%):   {calculated['net_income_cagr_pct']}
"""


def run_financial_agent(
    ticker: str,
    question: str = "Analyze this company's financial performance over the last 3 fiscal years.",
    years: int = 3,
) -> dict[str, Any]:
    """Run the full 3-step pipeline: fetch -> calculate -> Gemini explains."""
    # Step 3: pull real 10-K numbers from SEC EDGAR
    raw_data = get_annual_financials(ticker, years=years)

    # Step 2: compute exact ratios & growth in Python (zero LLM arithmetic!)
    calculated = compute_financial_metrics(raw_data)

    # Step 1: send verified numbers to Gemini and extract clean plain text
    prompt = _build_prompt(raw_data, calculated, question)
    reply = get_gemini().invoke(prompt)
    analysis = extract_text(reply)

    return {
        "ticker": raw_data["ticker"],
        "company_name": raw_data["company_name"],
        "raw_financials": raw_data,
        "calculated_metrics": calculated,
        "analysis": analysis,
    }


# Only runs when I run this file directly (not when imported by LangGraph later).
if __name__ == "__main__":
    result = run_financial_agent(
        ticker="MSFT",
        question="How did Microsoft perform over the last 3 fiscal years, and what stands out about cash flow and CapEx?",
        years=3,
    )
    print(f"=== {result['company_name']} ({result['ticker']}) ===")
    print("\n--- Verified Python Metrics ---")
    for key, val in result["calculated_metrics"].items():
        print(f"  {key:22s}: {val}")
    print("\n--- Gemini Analysis ---")
    print(result["analysis"])
