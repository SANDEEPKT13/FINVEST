# FINVEST AI — File Guide

A clean, growing guide to every file we build—organized by **folder → file**.
Each time we finish a step, we add its entry right here so you can always see
what every file does, what goes in/out, and how to test it.

---

## Root Folder (`/`)

### `config.py`
- **What it does:** Acts as the single control panel for the whole project. It loads values from your `.env` file using `load_dotenv()` and groups API keys, model names (`gemini-3.5-flash-lite`, `openai/gpt-oss-120b`), safety limits (`max_research_iterations`, token budgets), and local folder paths inside one read-only `settings` object.
- **Inputs → Outputs:** Reads `.env` environment variables → exposes `settings` for any Python file to import (`from config import settings`).
- **Key concept:** Uses `@dataclass(frozen=True)` so no code can accidentally overwrite a setting while the app is running, and avoids repeating `os.getenv(...)` across multiple files.
- **How to run / check:**
  ```powershell
  python -c "from config import settings; print(settings.gemini_model, settings.groq_model)"
  ```

### `pytest.ini`
- **What it does:** Tells `pytest` to treat the project root (`FINVEST/`) as an import location so plain `pytest -v` can find folders like `services/`, `tools/`, and `agents/` without throwing `ModuleNotFoundError`.
- **Inputs → Outputs:** Read automatically by `pytest` → sets `pythonpath = .`.
- **Key concept:** Saves you from having to type `python -m pytest` every single time you run tests.

---

## `services/` — Shared Connections & Helpers

### `services/llm.py`
- **What it does:** Connects Python to both **Google Gemini** (`gemini-3.5-flash-lite`) and **Groq** (`openai/gpt-oss-120b`) through `get_gemini()` and `get_groq()`, and includes `extract_text()` to turn either provider's reply into clean plain text. Each getter checks that its API key exists in `.env` and raises a clear error if missing.
- **Inputs → Outputs:** `get_gemini()` takes no arguments; `get_groq()` takes an optional `temperature` (default `0.0`); both read keys/models from `config.py` → return ready-to-use LangChain chat models. `extract_text(response)` takes an LLM reply (string or list of blocks) → returns a plain `str`.
- **Key concept:** **Reusability & provider quirks.** Agents reuse these helpers instead of repeating setup code. `extract_text()` exists because Groq returns a plain string while Gemini returns a list of content blocks (`[{'type': 'text', 'text': '...'}]`). The `if __name__ == "__main__":` block lets you test this file standalone without affecting imports.
- **How to run / check:**
  ```powershell
  python -m services.llm
  ```
  *(Sends a short finance question to both Gemini and Groq and prints their replies.)*

---

## `tools/` — Deterministic Calculators & External Data Wrappers

### `tools/calculation_tools.py`
- **What it does:** Holds five pure-Python financial math functions (`calculate_yoy_growth`, `calculate_profit_margin`, `calculate_debt_to_equity`, `calculate_free_cash_flow`, and `calculate_cagr`). Every function safely returns `None` instead of crashing on missing values, zero denominators, or invalid signs.
- **Inputs → Outputs:** Takes raw optional numbers (`float | None`, plus `years: int` for CAGR) → returns a rounded `float` (percentage, ratio, or cash flow amount) or `None`.
- **Key concept:** **Deterministic math vs. LLM reasoning.** The LLM never performs division or growth math itself—Python guarantees exact, repeatable numbers, including subtle real-world fixes like `abs(previous)` for turnarounds and `abs(capex)` because different APIs report CapEx with opposite signs.
- **How to run / check:**
  ```powershell
  python -m tools.calculation_tools
  ```
  *(Prints sample calculations plus safety checks for zero/missing/negative inputs.)*

### `tools/financial_tools.py`
- **What it does:** Connects to the official, free **SEC EDGAR Company Facts API** (no API key needed—only `SEC_USER_AGENT` from `config.py`). Translates a US stock ticker (`AAPL`, `MSFT`) to its permanent 10-digit **CIK**, downloads its XBRL financial JSON, and filters it into clean annual `10-K` figures in **\$ Billions** for core Income Statement, Balance Sheet, and Cash Flow metrics.
- **Inputs → Outputs:** Takes `ticker: str`, `years: int = 3`, and optional `debug: bool = False` → returns a clean Python `dict` containing `company_name`, `cik`, `currency`, `scale`, `period_end_dates`, and `metrics` (each metric mapped by fiscal year → value in \$ Billions). When `debug=True`, prints every URL, cache hit, matched XBRL tag, `10-K` row count, winning `end`/`filed` dates, and any missing metrics.
- **Key concept:** **Real-world financial data cleaning.** Uses fallback US-GAAP tag lists (companies name tags differently), checks `340–385` day durations for flow metrics (Income/Cash Flow) vs. single-date snapshots for Balance Sheet items, uses the period `end` date's year instead of the filing's `fy` field, and keeps the newest `filed` date to handle restatements.
- **How to run / check:**
  ```powershell
  python -m tools.financial_tools
  ```
  *(Fetches and prints real last-3-year SEC `10-K` financials for `AAPL` and `MSFT`.)*

### `tools/search_tools.py`
- **What it does:** Runs free web & news searches through **DuckDuckGo (`ddgs`)** with no API key, removes duplicate URLs, tags every result's reliability (`high` / `medium` / `low`), and can **download the full cleaned article text** for the top most reliable URLs using `BeautifulSoup`—always keeping the short `snippet` too!
- **Inputs → Outputs:** `search_company_news(...)` and `search_multiple_queries(...)` return dicts with `title`, `url`, `domain`, `source`, `date`, `snippet`, `reliability`, `search_type`, `full_text`, and `content_type`. `fetch_article_text(url, max_chars=15000)` returns cleaned paragraph text (or `None` if blocked/paywalled), and `enrich_articles_with_full_text(...)` fills in `full_text` for the top N trusted URLs while keeping snippets intact.
- **Key concept:** **Source hygiene + graceful fallback.** Uses `urlparse` + `.removeprefix("www.")` + dot-safe subdomain matching, deduplicates URLs with a `set`, ranks trusted sources first (`high → medium → low`), trims noisy HTML (`<script>`, `<nav>`, ads), and never crashes on paywalls/`403` errors. With `debug=True`, prints every search result, fetch attempt, char count, and fallback reason.
- **How to run / check:**
  ```powershell
  pip install ddgs beautifulsoup4
  python -m tools.search_tools
  ```
  *(Searches sample Microsoft CapEx & Apple regulatory queries and fetches full text for the top 3 trusted results.)*

---

## `agents/` — Standalone AI Agents

### `agents/financial_agent.py`
- **What it does:** Your first end-to-end AI agent—glues together **Step 3** (SEC EDGAR data), **Step 2** (Python calculations), and **Step 1** (Gemini explanation). It computes gross/operating/net margins, YoY growth, Free Cash Flow, Total Debt, Debt-to-Equity, and multi-year CAGRs in Python, then asks Gemini to write a grounded analysis using *only* those verified figures.
- **Inputs → Outputs:** Takes `ticker: str`, `question: str`, and `years: int = 3` → returns a `dict` with `ticker`, `company_name`, `raw_financials`, `calculated_metrics`, and plain-text `analysis`.
- **Key concept:** **Grounding + separation of concerns.** This file doesn't re-implement HTTP calls, math formulas, or API key setup—it just orchestrates existing helpers and enforces a strict "use only the verified numbers below" prompt to prevent hallucinated math.
- **How to run / check:**
  ```powershell
  python -m agents.financial_agent
  ```
  *(Fetches Microsoft's real 3-year SEC data, prints Python-verified ratios, and prints Gemini's analyst summary.)*

### `agents/research_agent.py`
- **What it does:** Your second end-to-end AI agent—investigates **why** numbers changed and gathers recent external developments (AI spending, acquisitions, lawsuits, regulations). Uses **Groq** to write sharp news queries, calls `tools/search_tools.py` to pull articles + full text for the top 3 trusted URLs, and uses **Gemini** to filter out off-topic noise and answer with **inline `[1]` citations, exact verbatim proof quotes, publish dates, trust tags, and clickable URLs**.
- **Inputs → Outputs:** Takes `company`, `question`, optional query/article limits, and `debug: bool = False` → returns a `dict` with `company`, `question`, `queries_used`, raw `articles` list (ready for future UI citation cards!), and grounded `analysis`.
- **Key concept:** **Two-model routing + proof-first grounding.** Fast Groq handles tiny query writing while Gemini handles heavier multi-article reading, relevance filtering, date checking, and verbatim-quote citation.
- **How to run / check:**
  ```powershell
  python -m agents.research_agent
  ```
  *(Investigates why Microsoft is spending heavily on CapEx & AI data centers and prints cited proof.)*

---

## Planned UI Notes (for Streamlit `app.py` later)

- **Charts first, text below:** Show interactive bar/line charts for every financial trend (`2024 → 2025 → 2026`: Revenue, Net Income, Margins, CapEx, Free Cash Flow, Debt). Place detailed AI analysis underneath so users see *what happened* visually first and read *why* below.
- **Small beginner captions under charts:** Put a tiny plain-English line below each metric chart explaining what the metric means (e.g., *"CapEx = money spent on buildings, servers & data centers"*, *"FCF = real cash left after CapEx"*).
- **Clickable proof & source cards:** Show every cited URL, publish date, reliability tier, `full_article` vs. `snippet` badge, and the exact verbatim quote backing each key claim so users can verify everything directly.
