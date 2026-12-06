import re
from typing import Any

from app.agent.llm import get_llm, invoke_json_llm
from app.agent.state import FinAgentState
from app.db.vector_store import index_document_chunks, query_report_chunks
from app.schemas.report import (
    CompetitorMetric,
    FinancialRatios,
    FinancialYearMetric,
    NewsItem,
    OpportunityItem,
    RiskItem,
    SourceCitation,
)
from app.services.edgar_fetcher import fetch_latest_sec_filing_chunks
from app.services.finance_data import (
    get_company_financials,
    get_competitors_metrics,
    resolve_company_ticker,
)
from app.services.news_search import search_company_news


DEFAULT_PEERS_BY_SECTOR: dict[str, list[str]] = {
    "Consumer Cyclical": ["MARUTI.NS", "M&M.NS", "TSLA", "TM"],
    "Technology": ["MSFT", "GOOGL", "AAPL", "NVDA"],
    "Financial Services": ["HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "JPM"],
    "Energy": ["RELIANCE.NS", "ONGC.NS", "XOM", "CVX"],
    "Communication Services": ["BHARTIARTL.NS", "GOOGL", "META"],
}

SPECIFIC_PEERS: dict[str, list[str]] = {
    "TATAMOTORS.NS": ["MARUTI.NS", "M&M.NS", "ASHOKLEY.NS", "TSLA"],
    "RELIANCE.NS": ["ONGC.NS", "BHARTIARTL.NS", "TCS.NS", "BPCL.NS"],
    "TCS.NS": ["INFY.NS", "WIPRO.NS", "HCLTECH.NS", "ACN"],
    "INFY.NS": ["TCS.NS", "WIPRO.NS", "HCLTECH.NS", "ACN"],
    "HDFCBANK.NS": ["ICICIBANK.NS", "SBIN.NS", "KOTAKBANK.NS", "AXISBANK.NS"],
    "AAPL": ["MSFT", "GOOGL", "AMZN", "META"],
    "MSFT": ["AAPL", "GOOGL", "AMZN", "ORCL"],
    "TSLA": ["TM", "F", "GM", "BYDDY"],
    "NVDA": ["AMD", "INTC", "AVGO", "QCOM"],
}


def _heuristic_extract_company(query: str) -> str:
    """Fallback company name extraction when no LLM key is configured."""
    cleaned = re.sub(
        r"\b(analyze|analyse|research|tell me about|evaluate|report on|financials of|check|overview of|compare)\b",
        "",
        query,
        flags=re.IGNORECASE,
    )
    cleaned = re.split(r"[.,;!?]|\b(tell me|and its|its financial|competitors|risks|opportunities|growth)\b", cleaned, flags=re.IGNORECASE)[0]
    cleaned = cleaned.strip(" :-")
    return cleaned or query.strip()


def _fmt_num(val: Any, currency: str = "") -> str:
    """Format large financial numbers compactly (e.g., 4.25T, 512.3B, 84.1M)."""
    if val is None:
        return "N/A"
    try:
        num = float(val)
    except (TypeError, ValueError):
        return "N/A"
    prefix = f"{currency} " if currency else ""
    abs_n = abs(num)
    if abs_n >= 1e12:
        return f"{prefix}{num / 1e12:.2f}T"
    if abs_n >= 1e9:
        return f"{prefix}{num / 1e9:.2f}B"
    if abs_n >= 1e6:
        return f"{prefix}{num / 1e6:.2f}M"
    return f"{prefix}{num:,.2f}"


def _fmt_pct(val: Any) -> str:
    if val is None:
        return "N/A"
    try:
        return f"{float(val) * 100:.2f}%"
    except (TypeError, ValueError):
        return "N/A"


async def resolve_entity_node(state: FinAgentState) -> dict[str, Any]:
    """Step 1: Identify target company, stock ticker, and suggested peer competitors."""
    query = state["query"]
    llm, llm_label = get_llm(
        provider_override=state.get("llm_provider_override"),
        api_key_override=state.get("llm_api_key_override"),
        model_override=state.get("llm_model_override"),
    )

    extracted_company = _heuristic_extract_company(query)
    suggested_peers: list[str] = []

    if llm is not None:
        plan = await invoke_json_llm(
            llm,
            system_prompt=(
                "You are a senior equity research planner. Extract the primary publicly listed company "
                "from the user's request and suggest 4 direct publicly listed competitors (include Indian NSE peers "
                "if it is an Indian company). Return JSON with keys: company_name (string), peers (list of strings)."
            ),
            user_prompt=f"User request: {query}",
            fallback={"company_name": extracted_company, "peers": []},
        )
        if isinstance(plan, dict):
            if plan.get("company_name"):
                extracted_company = str(plan["company_name"]).strip()
            if isinstance(plan.get("peers"), list):
                suggested_peers = [str(p).strip() for p in plan["peers"] if str(p).strip()][:5]

    lookup_target = (state.get("ticker_override") or "").strip() or extracted_company
    resolved = await resolve_company_ticker(lookup_target)
    ticker = resolved["ticker"]

    if not suggested_peers:
        if ticker.upper() in SPECIFIC_PEERS:
            suggested_peers = SPECIFIC_PEERS[ticker.upper()]
        elif resolved.get("sector") in DEFAULT_PEERS_BY_SECTOR:
            suggested_peers = DEFAULT_PEERS_BY_SECTOR[resolved["sector"]]
        elif ticker.upper().endswith(".NS"):
            suggested_peers = ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS"]
        else:
            suggested_peers = ["MSFT", "AAPL", "GOOGL", "AMZN"]

    return {
        "extracted_company": extracted_company,
        "company_name": resolved["company_name"],
        "ticker": ticker,
        "exchange": resolved.get("exchange", ""),
        "sector": resolved.get("sector", ""),
        "industry": resolved.get("industry", ""),
        "suggested_peers": suggested_peers,
        "llm_used": llm_label,
    }


async def collect_financials_node(state: FinAgentState) -> dict[str, Any]:
    """Step 2: Collect financial statements, valuation ratios, and company profile."""
    ticker = state["ticker"]
    data = await get_company_financials(ticker)
    ratios: FinancialRatios = data["ratios"]
    history: list[FinancialYearMetric] = data["history"]

    latest = history[-1] if history else None
    excerpt_parts = [
        f"Market Cap: {_fmt_num(ratios.market_cap, ratios.currency)}",
        f"P/E: {ratios.pe_ratio:.2f}" if ratios.pe_ratio is not None else "P/E: N/A",
        f"ROE: {_fmt_pct(ratios.roe)}",
        f"Profit Margin: {_fmt_pct(ratios.profit_margin)}",
        f"Debt/Equity: {ratios.debt_to_equity:.2f}" if ratios.debt_to_equity is not None else "Debt/Equity: N/A",
    ]
    if latest:
        excerpt_parts.append(
            f"Latest Period ({latest.period}): Revenue {_fmt_num(latest.revenue, ratios.currency)}, "
            f"Net Income {_fmt_num(latest.net_income, ratios.currency)}, "
            f"Total Debt {_fmt_num(latest.total_debt, ratios.currency)}"
        )

    citation = SourceCitation(
        id="FIN-1",
        source_type="yfinance",
        title=f"{data['company_name']} ({ticker}) Financial Statements & Ratios",
        location="Yahoo Finance Market & Fundamental Data",
        excerpt=" | ".join(excerpt_parts),
        url=f"https://finance.yahoo.com/quote/{ticker}",
    )

    return {
        "company_name": data.get("company_name") or state.get("company_name", ticker),
        "exchange": data.get("exchange") or state.get("exchange", ""),
        "sector": data.get("sector") or state.get("sector", ""),
        "industry": data.get("industry") or state.get("industry", ""),
        "business_summary": data.get("business_summary", ""),
        "ratios": ratios,
        "financial_history": history,
        "citations": [citation],
    }


async def rag_analyst_node(state: FinAgentState) -> dict[str, Any]:
    """Step 3: Retrieve annual/quarterly report chunks from ChromaDB (and SEC EDGAR for US tickers)."""
    ticker = state["ticker"]
    company_name = state.get("company_name", ticker)
    doc_ids = state.get("document_ids") or []
    edgar_url: str | None = None

    # Check if Chroma already has chunks for this ticker/doc_ids; if US ticker and empty, fetch SEC EDGAR
    initial_probe = query_report_chunks(
        queries=[f"{company_name} financial performance revenue risks"],
        ticker=ticker,
        company_name=company_name,
        document_ids=doc_ids or None,
        n_results_per_query=2,
    )

    if not initial_probe and state.get("include_edgar", True) and "." not in ticker:
        edgar_url, edgar_chunks = await fetch_latest_sec_filing_chunks(ticker)
        if edgar_chunks:
            index_document_chunks(
                doc_id=f"edgar_{ticker.upper()}",
                ticker=ticker,
                company_hint=company_name,
                report_year="Latest",
                chunks=edgar_chunks,
            )

    queries = [
        f"{company_name} revenue growth profitability segment performance margins",
        f"{company_name} debt borrowings liquidity cash flow capital expenditure",
        f"{company_name} key risks challenges contingencies regulatory",
        f"{company_name} growth opportunities strategy expansion outlook",
    ]
    chunks = query_report_chunks(
        queries=queries,
        ticker=ticker,
        company_name=company_name,
        document_ids=doc_ids or None,
        n_results_per_query=3,
    )

    citations: list[SourceCitation] = []
    for idx, ch in enumerate(chunks[:10], start=1):
        meta = ch.get("metadata") or {}
        src_type = str(meta.get("source_type") or "annual_report")
        page_num = meta.get("page_number", "?")
        section = meta.get("section_hint", "Report")
        title = str(meta.get("title") or f"{company_name} Report")
        citations.append(
            SourceCitation(
                id=f"DOC-{idx}",
                source_type=src_type,
                title=title,
                location=f"Page/Chunk {page_num} — {section}",
                excerpt=str(ch.get("text", ""))[:360].replace("\n", " "),
                url=edgar_url if src_type == "sec_edgar" else None,
            )
        )

    return {
        "rag_chunks": chunks[:10],
        "edgar_url": edgar_url,
        "citations": citations,
    }


async def research_news_node(state: FinAgentState) -> dict[str, Any]:
    """Step 4: Gather recent financial and market news."""
    ticker = state["ticker"]
    company_name = state.get("company_name", ticker)
    news_items = await search_company_news(company_name, ticker)

    citations: list[SourceCitation] = []
    for idx, item in enumerate(news_items[:6], start=1):
        citations.append(
            SourceCitation(
                id=f"NEWS-{idx}",
                source_type="news",
                title=item.title,
                location=f"{item.source} ({item.published_at})",
                excerpt=(item.snippet or item.title)[:320],
                url=item.url or None,
            )
        )

    return {
        "news": news_items,
        "citations": citations,
    }


async def benchmark_competitors_node(state: FinAgentState) -> dict[str, Any]:
    """Step 5: Fetch comparable financial metrics for peer companies."""
    ticker = state["ticker"]
    peers = state.get("suggested_peers") or []
    competitors = await get_competitors_metrics(peers, ticker)

    citations: list[SourceCitation] = []
    if competitors:
        peer_summary = "; ".join(
            f"{c.name} ({c.ticker}): MCap {_fmt_num(c.market_cap, c.currency)}, "
            f"P/E {f'{c.pe_ratio:.1f}' if c.pe_ratio else 'N/A'}, Margin {_fmt_pct(c.profit_margin)}"
            for c in competitors
        )
        citations.append(
            SourceCitation(
                id="PEER-1",
                source_type="yfinance",
                title="Peer Competitor Valuation & Profitability Data",
                location="Yahoo Finance Peer Fundamentals",
                excerpt=peer_summary[:400],
            )
        )

    return {
        "competitors": competitors,
        "citations": citations,
    }


def _build_context_digest(state: FinAgentState) -> str:
    """Create a token-efficient structured context digest for LLM synthesis."""
    ratios = state.get("ratios") or FinancialRatios()
    history = state.get("financial_history") or []
    competitors = state.get("competitors") or []
    rag_chunks = state.get("rag_chunks") or []
    news = state.get("news") or []

    lines: list[str] = [
        f"COMPANY: {state.get('company_name')} ({state.get('ticker')})",
        f"SECTOR/INDUSTRY: {state.get('sector')} / {state.get('industry')} | EXCHANGE: {state.get('exchange')}",
        f"BUSINESS SUMMARY: {(state.get('business_summary') or '')[:500]}",
        "",
        "KEY RATIOS [FIN-1]:",
        f"- Current Price: {_fmt_num(ratios.current_price, ratios.currency)} (52W: {_fmt_num(ratios.fifty_two_week_low)} - {_fmt_num(ratios.fifty_two_week_high)})",
        f"- Market Cap: {_fmt_num(ratios.market_cap, ratios.currency)} | Trailing P/E: {ratios.pe_ratio} | Forward P/E: {ratios.forward_pe} | P/B: {ratios.pb_ratio}",
        f"- Profit Margin: {_fmt_pct(ratios.profit_margin)} | Operating Margin: {_fmt_pct(ratios.operating_margin)} | ROE: {_fmt_pct(ratios.roe)} | ROA: {_fmt_pct(ratios.roa)}",
        f"- Debt/Equity: {ratios.debt_to_equity} | Current Ratio: {ratios.current_ratio} | YoY Rev Growth: {_fmt_pct(ratios.revenue_growth_yoy)}",
        "",
        "HISTORICAL FINANCIALS [FIN-1]:",
    ]
    for h in history:
        lines.append(
            f"- {h.period}: Rev={_fmt_num(h.revenue, ratios.currency)}, NetInc={_fmt_num(h.net_income, ratios.currency)}, "
            f"EBITDA={_fmt_num(h.ebitda, ratios.currency)}, Debt={_fmt_num(h.total_debt, ratios.currency)}, "
            f"Cash={_fmt_num(h.cash_and_equivalents, ratios.currency)}, FCF={_fmt_num(h.free_cash_flow, ratios.currency)}"
        )

    lines.append("")
    lines.append("COMPETITOR BENCHMARKS [PEER-1]:")
    for c in competitors:
        lines.append(
            f"- {c.name} ({c.ticker}): MCap={_fmt_num(c.market_cap, c.currency)}, RevTTM={_fmt_num(c.revenue_ttm, c.currency)}, "
            f"P/E={c.pe_ratio}, Margin={_fmt_pct(c.profit_margin)}, ROE={_fmt_pct(c.roe)}, D/E={c.debt_to_equity}"
        )

    lines.append("")
    lines.append("ANNUAL/QUARTERLY REPORT EXCERPTS (RAG):")
    if rag_chunks:
        for idx, ch in enumerate(rag_chunks[:8], start=1):
            meta = ch.get("metadata") or {}
            lines.append(
                f"[DOC-{idx}] ({meta.get('title')} | Page {meta.get('page_number')} | {meta.get('section_hint')}): "
                f"{str(ch.get('text', ''))[:550].replace(chr(10), ' ')}"
            )
    else:
        lines.append("No annual report PDF or SEC filing was available in the Vector DB for this company.")

    lines.append("")
    lines.append("RECENT NEWS:")
    for idx, n in enumerate(news[:6], start=1):
        lines.append(f"[NEWS-{idx}] ({n.published_at}, {n.source}) {n.title} — {n.snippet[:200]}")

    return "\n".join(lines)


def _fallback_risks_opportunities(state: FinAgentState) -> tuple[list[RiskItem], list[OpportunityItem]]:
    """Deterministic fallback when no LLM API key is configured."""
    ratios = state.get("ratios") or FinancialRatios()
    company = state.get("company_name", state.get("ticker", "Company"))
    risks: list[RiskItem] = []
    opps: list[OpportunityItem] = []

    if ratios.debt_to_equity is not None and ratios.debt_to_equity > 100:
        risks.append(
            RiskItem(
                category="Financial",
                title="Elevated Leverage Profile",
                description=f"{company} carries a Debt-to-Equity ratio of {ratios.debt_to_equity:.1f}%, increasing interest-rate sensitivity.",
                severity="High",
                citation_ids=["FIN-1"],
            )
        )
    if ratios.revenue_growth_yoy is not None and ratios.revenue_growth_yoy < 0.03:
        risks.append(
            RiskItem(
                category="Market/Competitive",
                title="Subdued Top-Line Growth",
                description=f"YoY revenue growth is {_fmt_pct(ratios.revenue_growth_yoy)}, indicating demand or competitive pressure.",
                severity="Medium",
                citation_ids=["FIN-1"],
            )
        )
    risks.append(
        RiskItem(
            category="Operational",
            title="Margin & Input Cost Volatility",
            description=f"Current operating margin stands at {_fmt_pct(ratios.operating_margin)}; supply-chain or input-cost swings can compress earnings.",
            severity="Medium",
            citation_ids=["FIN-1"],
        )
    )
    if state.get("news"):
        risks.append(
            RiskItem(
                category="Market/Competitive",
                title="Headline & Macro Sensitivity",
                description=f"Recent coverage ({state['news'][0].title}) highlights active market developments requiring monitoring.",
                severity="Medium",
                citation_ids=["NEWS-1"],
            )
        )

    if ratios.roe is not None and ratios.roe > 0.12:
        opps.append(
            OpportunityItem(
                title="Strong Capital Efficiency (ROE)",
                description=f"ROE of {_fmt_pct(ratios.roe)} supports internal compounding and reinvestment capacity.",
                horizon="Medium-term",
                citation_ids=["FIN-1"],
            )
        )
    opps.append(
        OpportunityItem(
            title="Competitive Positioning & Scale",
            description=f"Benchmarking against peers shows room to expand market share and optimize valuation multiples.",
            horizon="Long-term",
            citation_ids=["PEER-1"] if state.get("competitors") else ["FIN-1"],
        )
    )
    if state.get("rag_chunks"):
        opps.append(
            OpportunityItem(
                title="Strategic Initiatives from Company Filings",
                description="Uploaded/retrieved report filings outline ongoing operational and expansion programs.",
                horizon="Medium-term",
                citation_ids=["DOC-1"],
            )
        )
    return risks, opps


async def analyze_risks_opportunities_node(state: FinAgentState) -> dict[str, Any]:
    """Step 6: Extract grounded financial/business risks and growth opportunities."""
    llm, _ = get_llm(
        provider_override=state.get("llm_provider_override"),
        api_key_override=state.get("llm_api_key_override"),
        model_override=state.get("llm_model_override"),
    )
    fb_risks, fb_opps = _fallback_risks_opportunities(state)

    if llm is None:
        return {"risks": fb_risks, "opportunities": fb_opps}

    digest = _build_context_digest(state)
    result = await invoke_json_llm(
        llm,
        system_prompt=(
            "You are an institutional equity risk & strategy analyst. Based ONLY on the provided evidence, "
            "identify 4-6 material risks and 4-5 growth opportunities. Cite evidence using exact IDs like "
            "\"FIN-1\", \"DOC-1\", \"NEWS-1\", \"PEER-1\".\n"
            "Return JSON: {\"risks\": [{\"category\": \"Financial|Operational|Market/Competitive|Regulatory\", "
            "\"title\": str, \"description\": str, \"severity\": \"High|Medium|Low\", \"citation_ids\": [str]}], "
            "\"opportunities\": [{\"title\": str, \"description\": str, \"horizon\": \"Short-term|Medium-term|Long-term\", "
            "\"citation_ids\": [str]}]}."
        ),
        user_prompt=f"User Question: {state['query']}\n\nEVIDENCE:\n{digest}",
        fallback={},
    )

    risks: list[RiskItem] = []
    opps: list[OpportunityItem] = []
    if isinstance(result, dict):
        for r in result.get("risks", []):
            try:
                risks.append(RiskItem(**r))
            except Exception:
                continue
        for o in result.get("opportunities", []):
            try:
                opps.append(OpportunityItem(**o))
            except Exception:
                continue

    return {
        "risks": risks or fb_risks,
        "opportunities": opps or fb_opps,
    }


def _fallback_report_sections(state: FinAgentState) -> dict[str, str]:
    """Build a clean structured Markdown report if LLM API key is not configured."""
    company = state.get("company_name", state.get("ticker", ""))
    ticker = state.get("ticker", "")
    ratios = state.get("ratios") or FinancialRatios()
    history = state.get("financial_history") or []
    competitors = state.get("competitors") or []
    rag_chunks = state.get("rag_chunks") or []
    news = state.get("news") or []

    exec_summary = (
        f"> **Note:** Running in deterministic data mode (`{state.get('llm_used')}`). "
        f"Add your `GROQ_API_KEY` in `.env` or the UI Settings bar for AI-authored synthesis.\n\n"
        f"**{company} ({ticker})** operates in **{state.get('sector') or 'N/A'}** ({state.get('industry') or 'N/A'}). "
        f"Current market capitalization is **{_fmt_num(ratios.market_cap, ratios.currency)}** with a trailing P/E of "
        f"**{f'{ratios.pe_ratio:.2f}' if ratios.pe_ratio else 'N/A'}** and profit margin of **{_fmt_pct(ratios.profit_margin)}** [FIN-1]."
    )

    fin_lines = ["### Key Financial Metrics [FIN-1]"]
    if history:
        fin_lines.append("| Period | Revenue | Net Income | EBITDA | Total Debt | Free Cash Flow |")
        fin_lines.append("| :--- | ---: | ---: | ---: | ---: | ---: |")
        for h in history:
            fin_lines.append(
                f"| {h.period} | {_fmt_num(h.revenue, ratios.currency)} | {_fmt_num(h.net_income, ratios.currency)} | "
                f"{_fmt_num(h.ebitda, ratios.currency)} | {_fmt_num(h.total_debt, ratios.currency)} | {_fmt_num(h.free_cash_flow, ratios.currency)} |"
            )
    else:
        fin_lines.append("Historical financial statement rows were unavailable from Yahoo Finance.")

    if rag_chunks:
        rag_md = "\n".join(
            f"- **[DOC-{i}] ({c['metadata'].get('title')}, Page {c['metadata'].get('page_number')}):** "
            f"{str(c['text'])[:260].replace(chr(10), ' ')}..."
            for i, c in enumerate(rag_chunks[:5], start=1)
        )
    else:
        rag_md = "No Annual/Quarterly Report PDF was uploaded for this company yet. Upload a PDF report above to enable deep filing RAG."

    if competitors:
        comp_lines = [
            "| Company | Ticker | Market Cap | P/E | Profit Margin | ROE | Debt/Equity |",
            "| :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
        for c in competitors:
            comp_lines.append(
                f"| {c.name} | {c.ticker} | {_fmt_num(c.market_cap, c.currency)} | "
                f"{f'{c.pe_ratio:.2f}' if c.pe_ratio else 'N/A'} | {_fmt_pct(c.profit_margin)} | "
                f"{_fmt_pct(c.roe)} | {f'{c.debt_to_equity:.1f}%' if c.debt_to_equity is not None else 'N/A'} |"
            )
        comp_md = "\n".join(comp_lines)
    else:
        comp_md = "No peer competitor metrics could be fetched."

    if news:
        news_md = "\n".join(
            f"- **[NEWS-{i}]** [{n.title}]({n.url}) — *{n.source}, {n.published_at}*"
            for i, n in enumerate(news[:6], start=1)
        )
    else:
        news_md = "No recent news articles were returned."

    return {
        "executive_summary": exec_summary,
        "financial_analysis_markdown": "\n".join(fin_lines),
        "annual_report_insights_markdown": rag_md,
        "competitor_analysis_markdown": comp_md,
        "news_summary_markdown": news_md,
    }


async def synthesize_report_node(state: FinAgentState) -> dict[str, Any]:
    """Step 7: Synthesize the complete institutional-style research report with citations."""
    llm, _ = get_llm(
        provider_override=state.get("llm_provider_override"),
        api_key_override=state.get("llm_api_key_override"),
        model_override=state.get("llm_model_override"),
    )
    sections = _fallback_report_sections(state)

    if llm is not None:
        digest = _build_context_digest(state)
        risks_summary = "\n".join(
            f"- [{r.severity}] {r.title} ({r.category}): {r.description} {r.citation_ids}"
            for r in (state.get("risks") or [])
        )
        opps_summary = "\n".join(
            f"- [{o.horizon}] {o.title}: {o.description} {o.citation_ids}"
            for o in (state.get("opportunities") or [])
        )

        generated = await invoke_json_llm(
            llm,
            system_prompt=(
                "You are FinAgent, an institutional equity research analyst. Write a thorough, accurate, "
                "data-driven financial research report strictly grounded in the provided data. Never invent "
                "numbers not present in the context. Cite sources inline using [FIN-1], [DOC-1], [NEWS-1], [PEER-1].\n"
                "Return JSON with exactly 5 markdown string keys:\n"
                "1. executive_summary (concise thesis, valuation snapshot, key takeaways)\n"
                "2. financial_analysis_markdown (revenue, profitability, debt, cash flow, ratio trends)\n"
                "3. annual_report_insights_markdown (insights from retrieved report chunks, or clearly note if none were provided)\n"
                "4. competitor_analysis_markdown (peer comparison on scale, valuation, margins, leverage)\n"
                "5. news_summary_markdown (recent catalysts, sentiment, and market developments)"
            ),
            user_prompt=(
                f"User Request: {state['query']}\n\n"
                f"{digest}\n\n"
                f"IDENTIFIED RISKS:\n{risks_summary}\n\n"
                f"IDENTIFIED OPPORTUNITIES:\n{opps_summary}"
            ),
            fallback=sections,
        )
        if isinstance(generated, dict):
            for key in sections:
                val = generated.get(key)
                if isinstance(val, str) and val.strip():
                    sections[key] = val.strip()

    company = state.get("company_name", state.get("ticker", ""))
    ticker = state.get("ticker", "")
    risks = state.get("risks") or []
    opps = state.get("opportunities") or []
    citations = state.get("citations") or []

    risks_md = "\n".join(
        f"- **[{r.severity} | {r.category}] {r.title}:** {r.description} "
        f"{' '.join(f'[{cid}]' for cid in r.citation_ids)}"
        for r in risks
    ) or "No major risks extracted."

    opps_md = "\n".join(
        f"- **[{o.horizon}] {o.title}:** {o.description} "
        f"{' '.join(f'[{cid}]' for cid in o.citation_ids)}"
        for o in opps
    ) or "No growth opportunities extracted."

    sources_md = "\n".join(
        f"- **[{c.id}]** `{c.source_type}` — **{c.title}** ({c.location})"
        + (f" — {c.url}" if c.url else "")
        for c in citations
    )

    full_md = (
        f"# Equity Research Report: {company} ({ticker})\n\n"
        f"**Query:** {state['query']}  \n"
        f"**Sector:** {state.get('sector') or 'N/A'} | **Industry:** {state.get('industry') or 'N/A'} | "
        f"**Model:** `{state.get('llm_used')}`\n\n"
        f"---\n\n"
        f"## 1. Executive Summary\n{sections['executive_summary']}\n\n"
        f"## 2. Financial Performance & Ratio Analysis\n{sections['financial_analysis_markdown']}\n\n"
        f"## 3. Annual & Quarterly Report Insights (RAG)\n{sections['annual_report_insights_markdown']}\n\n"
        f"## 4. Competitor Benchmarking\n{sections['competitor_analysis_markdown']}\n\n"
        f"## 5. Recent News & Market Sentiment\n{sections['news_summary_markdown']}\n\n"
        f"## 6. Key Risks\n{risks_md}\n\n"
        f"## 7. Growth Opportunities\n{opps_md}\n\n"
        f"## 8. Supporting Sources\n{sources_md}\n"
    )

    return {
        **sections,
        "full_markdown_report": full_md,
    }
