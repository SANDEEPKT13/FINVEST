"""Step 2 — Deterministic financial calculation tools (pure Python, no LLM).

WHY THIS FILE EXISTS:
LLMs predict words — they do NOT run a real calculator. Asking an LLM to divide
93,736 / 391,035 or compute a 3-year growth rate invites subtle rounding errors
and made-up digits.

In FINVEST AI:
  - Python calculates exact numbers (this file).
  - The LLM interprets what those numbers mean for the company.

Every function uses the same simple pattern:
  1. Check for missing inputs (`None`) or bad denominators (`0`).
  2. Run the exact formula.
  3. Return a clean rounded float (or `None` if it cannot be calculated safely).

Run this file directly to test all 5 formulas with sample numbers:
    python -m tools.calculation_tools
"""

from __future__ import annotations

from typing import Optional


def calculate_yoy_growth(
    current: Optional[float],
    previous: Optional[float],
) -> Optional[float]:
    """Calculate Year-over-Year (YoY) percentage growth.

    Formula: ((current - previous) / abs(previous)) * 100

    Why `abs(previous)`?
    If a company turns from a -$100M loss to a +$50M profit, normal division
    gives -150% (confusing!). Using `abs(previous)` gives +150% (true improvement).
    Returns a percentage value, e.g. `14.29` means `+14.29%`.
    """
    if current is None or previous is None or previous == 0:
        return None
    growth = ((current - previous) / abs(previous)) * 100
    return round(growth, 2)


def calculate_profit_margin(
    profit: Optional[float],
    revenue: Optional[float],
) -> Optional[float]:
    """Calculate a profit margin as a percentage (gross, operating, or net).

    Formula: (profit / revenue) * 100
    Example: profit=93.7, revenue=391.0 -> 23.96 (company keeps $23.96 per $100 sold).
    """
    if profit is None or revenue is None or revenue == 0:
        return None
    margin = (profit / revenue) * 100
    return round(margin, 2)


def calculate_debt_to_equity(
    total_debt: Optional[float],
    total_equity: Optional[float],
) -> Optional[float]:
    """Calculate the Debt-to-Equity ratio.

    Formula: total_debt / total_equity
    Example: 100B debt / 57B equity -> 1.75 (company has $1.75 of debt per $1 of equity).
    Note: If equity is negative (heavy buybacks or accumulated losses), we return
    `None` here so downstream analysis doesn't misread a negative ratio as "low debt".
    """
    if total_debt is None or total_equity is None or total_equity <= 0:
        return None
    ratio = total_debt / total_equity
    return round(ratio, 2)


def calculate_free_cash_flow(
    operating_cash_flow: Optional[float],
    capex: Optional[float],
) -> Optional[float]:
    """Calculate Free Cash Flow (cash left over after capital expenditures).

    Formula: operating_cash_flow - abs(capex)

    Why `abs(capex)`?
    Different data sources report CapEx differently:
      - SEC EDGAR often reports it as a POSITIVE number (e.g., +9.4B).
      - Yahoo Finance often reports it as a NEGATIVE number (e.g., -9.4B).
    Taking `abs(capex)` ensures we ALWAYS subtract spending instead of
    accidentally adding it!
    """
    if operating_cash_flow is None or capex is None:
        return None
    fcf = operating_cash_flow - abs(capex)
    return round(fcf, 2)


def calculate_cagr(
    start_value: Optional[float],
    end_value: Optional[float],
    years: int,
) -> Optional[float]:
    """Calculate Compound Annual Growth Rate (average yearly growth percentage).

    Formula: ((end_value / start_value) ** (1 / years) - 1) * 100
    Requires positive start & end values and `years >= 1` because raising a
    negative ratio to a fractional power produces complex numbers in Python.
    """
    if (
        start_value is None
        or end_value is None
        or years <= 0
        or start_value <= 0
        or end_value <= 0
    ):
        return None
    cagr = ((end_value / start_value) ** (1 / years) - 1) * 100
    return round(cagr, 2)


# Quick self-test — runs ONLY when you execute `python -m tools.calculation_tools`
if __name__ == "__main__":
    # Illustrative numbers (in $ billions) so you can double-check with a calculator
    rev_2022 = 394.33
    rev_2023 = 383.29
    rev_2024 = 391.04
    net_income_2024 = 93.74
    total_debt_2024 = 106.63
    total_equity_2024 = 56.95
    ocf_2024 = 118.25
    capex_2024 = -9.45  # Reported negative on many cash flow statements

    print("=== Sample Financial Calculations (all in $B where applicable) ===")
    print(f"YoY Revenue Growth (2023 -> 2024): {calculate_yoy_growth(rev_2024, rev_2023)}%")
    print(f"Net Profit Margin (2024):          {calculate_profit_margin(net_income_2024, rev_2024)}%")
    print(f"Debt-to-Equity Ratio (2024):       {calculate_debt_to_equity(total_debt_2024, total_equity_2024)}x")
    print(f"Free Cash Flow (2024):             ${calculate_free_cash_flow(ocf_2024, capex_2024)}B")
    print(f"2-Year Revenue CAGR (2022->2024):  {calculate_cagr(rev_2022, rev_2024, years=2)}%")

    print("\n=== Safety Checks (bad inputs return None, never crash) ===")
    print("Divide by zero margin:", calculate_profit_margin(50, 0))
    print("Missing value growth: ", calculate_yoy_growth(None, 100))
    print("Negative equity D/E:  ", calculate_debt_to_equity(100, -10))
    print("Negative base CAGR:   ", calculate_cagr(-20, 50, years=2))










# 1. calculate_yoy_growth(current, previous) — YoY Growth %
# What it means: Year-over-Year (YoY) growth compares a number this year to the exact same period last year. (Comparing against the same season prevents seasonal bias—for example, Apple always sells way more iPhones in December than in June!)
# Example: Revenue went from $383.29B (2023) to $391.04B (2024): ((391.04 - 383.29) / 383.29) × 100 = +2.02%
# Importance: Very high (core metric). Tells you whether a company is expanding, stagnant, or shrinking. Fast-growing tech companies often show +15% to +40%+; mature giants show +2% to +10%.
# Watch out for: A huge YoY jump once can come from a one-time event (or bouncing back from a bad year)—always check multiple years!
# 2. calculate_profit_margin(profit, revenue) — Profit Margin %
# What it means: Out of every $100 of sales (revenue), how many dollars the company actually keeps as profit after paying costs.
# Gross margin uses gross profit (after cost of making the product).
# Operating margin uses operating income (after salaries, R&D, marketing).
# Net margin uses net income (the final bottom line after taxes & interest).
# Example: Apple makes $93.74B net profit on $391.04B revenue: (93.74 / 391.04) × 100 = 23.97% → Apple keeps about $24 out of every $100 sold!
# Importance: Very high. Shows pricing power and efficiency. Software companies (like Microsoft/Adobe) often have high margins (25–40%); grocery stores have razor-thin margins (2–4%). A shrinking margin is an early warning sign of rising costs or fierce competition.
# 3. calculate_debt_to_equity(total_debt, total_equity) — Debt-to-Equity (D/E) Ratio
# What it means: How much money the company borrowed (debt) compared to what belongs to shareholders (equity = assets − liabilities). Think of buying a house: if you put down $20k and borrow $80k, your D/E is 4.0x.
# Example: $106.63B debt ÷ $56.95B equity = 1.87x (for every $1 of shareholder equity, there's $1.87 of debt).
# Importance: High for risk analysis. Measures financial risk / leverage. Higher debt means bigger interest payments—fine in good times, dangerous during recessions or high interest rates.
# Nuance (great interview point!): A high D/E isn't always bad! Apple buys back billions of its own stock every year, which shrinks accounting "equity" and pushes D/E up—even though Apple generates massive cash and can easily pay its debt.
# 4. calculate_free_cash_flow(operating_cash_flow, capex) — Free Cash Flow (FCF)
# What it means: The real spendable cash left over after the business runs its daily operations (operating_cash_flow) and pays to buy/maintain physical assets like factories, servers, and data centers (capex = Capital Expenditures).
# Profit on an income statement can be shaped by accounting rules; cash in the bank is much harder to fake!
# Example: Apple brings in $118.25B from operations and spends $9.45B on CapEx: 118.25 - 9.45 = $108.80B of Free Cash Flow!
# Importance: Arguably the #1 metric in finance. Companies use FCF to pay dividends, buy back shares, pay down debt, or acquire competitors. Green flag: FCF close to (or higher than) Net Income. Red flag: High accounting profit but negative/tiny FCF.
# 5. calculate_cagr(start_value, end_value, years) — CAGR %
# What it means: Compound Annual Growth Rate — the smoothed average yearly growth rate over multiple years (assuming it grew steadily each year). Cuts through one-off bumps and dips!
# Example: Revenue goes from $394.33B (2022) → $383.29B (2023) → $391.04B (2024) over 2 years: ((391.04 / 394.33) ** (1/2) - 1) × 100 = -0.42% per year (roughly flat overall, even though 2024 rebounded slightly!).
# Importance: High for long-term comparisons. Investors compare 3-year or 5-year CAGRs across competitors (e.g., Apple vs. Microsoft) instead of getting fooled by one lucky year.
# Quick Cheat Sheet
# Metric	Question It Answers	Quick Rule of Thumb
# YoY Growth	Is it growing this year?	Higher is better (check consistency)
# Profit Margin	How much of each $100 does it keep?	Compare only within the same industry
# Debt-to-Equity	How risky is its borrowing?	Lower = safer (check cash/FCF too!)
# Free Cash Flow	How much real cash is left over?	Positive & growing = healthy business
# CAGR	What's the steady multi-year growth pace?	Smooths out noisy single-year swings
