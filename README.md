# FINVEST AI — Agentic Company Intelligence & Due Diligence Platform

An adaptive multi-agent financial research system built incrementally with **Python**, **LangGraph**, **Pydantic**, and a **100% free stack** (Gemini + Groq free tiers, SEC EDGAR, DuckDuckGo, local Hybrid RAG).

## Architecture (Hybrid Parallel + Sequential + Conditional)

1. `User Query` → `Intent Classification` → `Supervisor / Planner`
2. `Task Router / Parallel Dispatch` (LangGraph `Send` API) → dispatches only needed agents:
   - **Financial Agent** (SEC EDGAR + deterministic Python math)
   - **Research Agent** (web news & external developments)
   - **Document Agent** (Hybrid RAG: Dense + BM25 + RRF + Reranker + page citations)
   - **Competitor & Industry Research**
3. `Findings Aggregation` (safe LangGraph state reducers)
4. `Data Normalization` (currency, unit, fiscal year alignment)
5. `Competitor Benchmarking` ∥ `Risk Analysis`
6. `Evidence Verification` → conditional loop back to `Supervisor` if gaps/conflicts & budget left
7. `Synthesis Agent` → `Final Report Validation` → `Streamlit Dashboard`

## Quick Start (Phase 0)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
pytest -v
```

Fill in `GEMINI_API_KEY` (and optionally `GROQ_API_KEY`) inside `.env`.

## Build Phases

- [x] **Phase 0:** Project structure, config, Pydantic schemas, LLM factory, Module 6 tracer, LangGraph state & reducers
- [x] **Phase 1:** Intent Classification + Supervisor / Planner + stub graph skeleton
- [ ] **Phase 2:** Module 1 — Financial Agent (SEC EDGAR + deterministic calculators)
- [ ] **Phase 3:** Module 3 — Research Agent (web search + source reliability)
- [ ] **Phase 4:** Module 2 — Document Agent (table-aware parsing + Hybrid RAG + reranking + page citations)
- [ ] **Phase 5:** Modules 4 & 5 — Data Normalization, Competitor Benchmarking & Risk Analysis
- [ ] **Phase 6:** Evidence Verification loop + Synthesis Agent + Final Report Validation
- [ ] **Phase 7:** Streamlit Dashboard + Module 6 Evaluation Harness
