# FinAgent – Autonomous Financial Research Analyst

FinAgent is an AI-powered financial research platform built with **FastAPI**, **LangGraph**, **ChromaDB (Vector RAG)**, **Groq Cloud** (`llama-3.3-70b-versatile`), and **React + Tailwind CSS**.

Enter a company name or research prompt (e.g., *"Analyze Tata Motors. Tell me about its financial performance, competitors, risks and growth opportunities."*), and FinAgent autonomously:
1. Resolves the company to its stock ticker (`TATAMOTORS.NS`, `RELIANCE.NS`, `AAPL`, etc.) and peer group.
2. Pulls multi-year financial statements and key ratios via `yfinance`.
3. Searches uploaded Annual/Quarterly Report PDFs in **ChromaDB** (or auto-fetches SEC EDGAR 10-K/10-Q filings for US equities).
4. Researches recent financial news (`yfinance` + DuckDuckGo / optional Tavily).
5. Benchmarks the company against direct competitors.
6. Extracts categorized Risks and Growth Opportunities with source IDs.
7. Generates a structured, citation-backed report with interactive charts and Markdown/PDF export.

---

## Setup & Running Locally

### 1. Environment Configuration
Copy `.env.example` to `.env` in the project root and add your **Groq Cloud API key**:
```bash
GROQ_API_KEY=gsk_your_key_here
LLM_PROVIDER=groq
GROQ_MODEL=llama-3.3-70b-versatile
```
*(You can also paste your Groq API key directly in the web UI's **Settings** bar.)*

### 2. Start the Backend (FastAPI)
```powershell
cd backend
.\.venv\Scripts\activate
uvicorn app.main:app --reload --port 8000
```

### 3. Start the Frontend (React + Vite)
In a second terminal:
```powershell
cd frontend
npm run dev
```
Open `http://localhost:5173` in your browser.
