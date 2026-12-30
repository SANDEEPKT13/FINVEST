# FINVEST AI — Living Workflow & File Data-Flow Map

This file is your **visual cheat sheet** for the entire codebase. Every time we
finish a phase, we'll flip its files from `⏳ Planned` to `✅ Built`.

---

## 1. Visual Architecture Diagram (Boxes + Arrows)

![FINVEST AI Hybrid Architecture](docs/finvest_architecture.svg)

> **Tip:** If your editor doesn't render images inline, press `Ctrl+Shift+V` in VS Code to open Markdown Preview—or double-click [docs/finvest_architecture.svg](docs/finvest_architecture.svg) to open the crisp zoomable diagram in your browser!

*(Interactive Mermaid source kept below for GitHub / Notion viewing:)*

```mermaid
flowchart TD
    UI["app.py (Streamlit UI)"] --> Q["workflows/state.py (create_initial_state)"]
    Q --> IC["agents/intent_classifier.py"]
    IC --> SUP["agents/supervisor.py"]
    SUP --> DISP["workflows/routing.py (Task Router / Send API)"]

    DISP --> FIN["agents/financial_agent.py"]
    DISP --> RES["agents/research_agent.py"]
    DISP --> DOC["agents/document_agent.py"]
    DISP --> COMP_R["agents/competitor_agent.py (profile/industry research)"]

    FIN --> AGG["workflows/nodes.py (Findings Aggregation via reducers)"]
    RES --> AGG
    DOC --> AGG
    COMP_R --> AGG

    AGG --> NORM["analysis/normalization.py"]

    NORM --> BENCH["analysis/benchmarking.py"]
    NORM --> RISK["analysis/risk_analysis.py"]

    BENCH --> VER["analysis/evidence_verification.py"]
    RISK --> VER

    VER --> GATE{"workflows/edges.py (Sufficient OR budget hit?)"}
    GATE -- "No (budget left)" --> SUP
    GATE -- "Yes / budget hit" --> SYN["agents/synthesis_agent.py"]
    SYN --> VAL["workflows/nodes.py (Final Report Validation)"]
    VAL --> UI
```

---

## 2. Step-by-Step File Flow (Receives → Does → Passes To)

| Step | File | Receives (Input) | What It Does | Writes / Passes Next |
| :--- | :--- | :--- | :--- | :--- |
| **0. Entry** | `app.py` *(Phase 7)* | User's natural-language query | Calls `create_initial_state(query)` and invokes `research_graph` | Starts `workflows/research_graph.py` with `FinvestState` |
| **1. Init** | `workflows/state.py` ✅ | Raw query string | Builds clean `FinvestState` with retry budget & empty reducer lists | Passes `FinvestState` → `intent_classifier` |
| **2. Intent** | `agents/intent_classifier.py` *(Phase 1)* | `state["query"]` | Uses **fast LLM** (Groq/Gemini) + Pydantic structured output | Writes `state["intent"]` (`IntentClassification`) → `supervisor` |
| **3. Plan** | `agents/supervisor.py` *(Phase 1)* | `state["intent"]`, `state["iteration"]`, `state["verification"]` *(on retries)* | Creates targeted `ResearchTask` list; records `skipped_agents` | Writes `state["plan"]` (`ResearchPlan`) → `routing.py` |
| **4. Dispatch** | `workflows/routing.py` *(Phase 1)* | `state["plan"].tasks` | Uses LangGraph **`Send` API** to spawn ONLY selected agents in parallel | Sends `current_task` to needed gatherer agents |
| **5a. Financial** | `agents/financial_agent.py` *(Phase 2)* | `current_task` | Calls `tools/financial_tools.py` (SEC EDGAR) + `tools/calculation_tools.py` (Python math) | Appends `company_financials`, `findings`, `citations`, `executed_agents` |
| **5b. Research** | `agents/research_agent.py` *(Phase 3)* | `current_task` | Calls `tools/search_tools.py` (DuckDuckGo/Tavily + reliability scoring) | Appends `findings`, `citations`, `executed_agents` |
| **5c. Document** | `agents/document_agent.py` *(Phase 4)* | `current_task` | Calls `tools/document_tools.py` → `rag/` Hybrid RAG (Dense + BM25 + RRF + Reranker) | Appends `findings`, `citations` (with page numbers), `executed_agents` |
| **5d. Competitor Info** | `agents/competitor_agent.py` *(Phase 5)* | `current_task` | Gathers peer profiles & industry context in parallel with 5a–5c | Appends `findings`, `citations`, `executed_agents` |
| **6. Fan-In** | `workflows/nodes.py` *(Phase 1+)* | Parallel outputs from 5a–5d | Waits for all dispatched branches; LangGraph reducers safely merge lists & dicts | Complete merged `FinvestState` → `normalization.py` |
| **7. Normalize** | `analysis/normalization.py` *(Phase 5)* | `state["company_financials"]` | Aligns currencies, units/scales, fiscal year ends, GAAP/consolidation flags | Writes `state["normalized_metrics"]` + `normalization_notes` → 8a & 8b |
| **8a. Benchmark** | `analysis/benchmarking.py` *(Phase 5)* | `normalized_metrics`, `findings` | Runs Python comparisons; LLM explains strengths & weaknesses (skipped if 1 company) | Writes `state["benchmark_result"]` → `evidence_verification` |
| **8b. Risk** | `analysis/risk_analysis.py` *(Phase 5)* | `normalized_metrics`, `findings`, `citations` | Extracts evidence-backed financial/regulatory/operational/competitive risks | Appends `state["risks"]` → `evidence_verification` |
| **9. Verify** | `analysis/evidence_verification.py` *(Phase 6)* | `findings`, `company_financials`, `risks`, `intent` | Deterministic math/citation checks + LLM contradiction & gap check | Writes `state["verification"]`, appends `discrepancies` → `edges.py` |
| **10. Gate** | `workflows/edges.py` *(Phase 1/6)* | `state["verification"]`, `state["iteration"]`, `state["max_iterations"]` | If **not sufficient AND budget left** → increments iteration & routes to `supervisor`. Else → `synthesis` | Conditional jump to `supervisor` OR `synthesis_agent` |
| **11. Synthesis** | `agents/synthesis_agent.py` *(Phase 6)* | All verified findings, benchmark, risks, discrepancies | Generates structured `FinalReport` via Pydantic (flags unresolved uncertainty!) | Writes `state["final_report"]` → final validation |
| **12. Validate** | `workflows/nodes.py` *(Phase 6)* | `state["final_report"]` | Deterministic final check: schema, citation IDs, uncertainty disclosures | Sets `validation_passed` & `validation_notes` → `app.py` |
| **13. Display** | `app.py` *(Phase 7)* | `final_report`, `trace_events` | Renders charts, tables, citations, risks, and live Module 6 trace panel | Shown to the user |

---

## 3. Complete File Status Tracker (Every File in Your Structure)

### Root
- ✅ `config.py` — env vars, model names, SEC User-Agent, retry budgets, paths
- ✅ `.env.example` / `.gitignore` / `requirements.txt` / `README.md` / `ARCHITECTURE.md`
- ⏳ `app.py` *(Phase 7)* — thin Streamlit dashboard (zero AI logic)

### `schemas/` — Pydantic data contracts
- ✅ `schemas/state_schema.py` — `AgentName`, `IntentClassification`, `ResearchTask`, `ResearchPlan`, `Discrepancy`, `VerificationResult`, `TraceEvent`
- ✅ `schemas/financial_schema.py` — `FinancialMetric`, `CompanyFinancials`, `NormalizedComparisonRow`, `BenchmarkResult`
- ✅ `schemas/research_schema.py` — `SourceReliability`, `Citation`, `Finding`, `DocumentChunk`, `RiskCategory`, `RiskSeverity`, `RiskItem`
- ✅ `schemas/report_schema.py` — `ReportSection`, `FinalReport`

### `services/` — Shared infrastructure
- ✅ `services/llm.py` — Gemini (default) + Groq (fast) factory & token extractor
- ✅ `services/tracer.py` — Module 6 lightweight execution tracer (timing, tokens, tools, errors, JSON logs)
- ⏳ `services/data_sources.py` *(Phase 2)* — SEC EDGAR Company Facts & filing download client + rate limiting

### `workflows/` — LangGraph orchestration
- ✅ `workflows/state.py` — `FinvestState` `TypedDict` + safe reducers (`operator.add`, `merge_company_financials`)
- ✅ `workflows/nodes.py` — thin wrapper nodes connecting agents/analysis to `FinvestState` + tracer *(Phase 1 stubs for gatherers/analysis)*
- ✅ `workflows/routing.py` — `Send` API parallel task dispatcher
- ✅ `workflows/edges.py` — conditional edges & bounded retry loop gate
- ✅ `workflows/research_graph.py` — compiles the full LangGraph `StateGraph`

### `agents/` — Autonomous reasoning agents
- ✅ `agents/intent_classifier.py` *(uses `fast` Groq → Gemini fallback)*
- ✅ `agents/supervisor.py` *(adaptive planner + deterministic retry short-circuit)*
- ⏳ `agents/financial_agent.py` *(Phase 2)*
- ⏳ `agents/research_agent.py` *(Phase 3)*
- ⏳ `agents/document_agent.py` *(Phase 4)*
- ⏳ `agents/competitor_agent.py` *(Phase 5)*
- ⏳ `agents/synthesis_agent.py` *(Phase 6)*

### `tools/` — Tool calling & deterministic helpers
- ⏳ `tools/financial_tools.py` *(Phase 2)* — SEC EDGAR / `yfinance` tool functions
- ⏳ `tools/calculation_tools.py` *(Phase 2)* — pure Python growth, margin & ratio math
- ⏳ `tools/search_tools.py` *(Phase 3)* — DuckDuckGo / optional Tavily search + article extraction
- ⏳ `tools/document_tools.py` *(Phase 4)* — tool wrappers calling `rag/` hybrid retriever

### `rag/` — Module 2: Advanced Hybrid RAG
- ⏳ `rag/ingestion.py` *(Phase 4)* — discovers/downloads filings & registers metadata
- ⏳ `rag/parsing.py` *(Phase 4)* — `pymupdf` + `pdfplumber` page-level text & table extraction
- ⏳ `rag/chunking.py` *(Phase 4)* — parent-child chunking (table-aware!)
- ⏳ `rag/embeddings.py` *(Phase 4)* — local `sentence-transformers` embeddings + ChromaDB index
- ⏳ `rag/hybrid_retriever.py` *(Phase 4)* — dense + BM25 + Reciprocal Rank Fusion + metadata filter
- ⏳ `rag/reranker.py` *(Phase 4)* — local cross-encoder reranking

### `analysis/` — Modules 4, 5 & Verification
- ⏳ `analysis/normalization.py` *(Phase 5)* — currency, unit, fiscal-year & consolidation alignment
- ⏳ `analysis/benchmarking.py` *(Phase 5)* — deterministic peer comparisons + LLM interpretation
- ⏳ `analysis/risk_analysis.py` *(Phase 5)* — evidence-backed risk extraction
- ⏳ `analysis/evidence_verification.py` *(Phase 6)* — deterministic + LLM claim & contradiction checks

### `evaluations/` — Module 6: Benchmarking
- ⏳ `evaluations/retrieval_eval.py` *(Phase 7)* — Recall@K & citation accuracy
- ⏳ `evaluations/agent_eval.py` *(Phase 7)* — tool selection & numerical accuracy
- ⏳ `evaluations/workflow_eval.py` *(Phase 7)* — end-to-end faithfulness, completion, latency, token cost

---

## 4. Two Concrete Traces (Adaptive Planning in Action!)

### Example A: *"What is Apple's revenue in FY2024?"*
- Runs: `intent_classifier.py` → `supervisor.py` → `routing.py` → **`financial_agent.py`** (`financial_tools.py` + `calculation_tools.py`) → `normalization.py` → `evidence_verification.py` → `synthesis_agent.py`
- **Skipped:** `research_agent.py`, `document_agent.py`, `competitor_agent.py`, `benchmarking.py`, `risk_analysis.py` (saves ~75% latency & tokens!)

### Example B: *"Analyze Apple and Microsoft over the last 3 years, compare them, and identify risks"*
- Runs: `intent_classifier.py` → `supervisor.py` → `routing.py` → **ALL 4 gatherers in parallel** (`financial_agent.py`, `research_agent.py`, `document_agent.py`, `competitor_agent.py`) → `Findings Aggregation` → `normalization.py` → **`benchmarking.py` ∥ `risk_analysis.py`** → `evidence_verification.py` *(loops back to `supervisor.py` ONLY for missing/conflicting items)* → `synthesis_agent.py` → `Final Report Validation` → `app.py`
