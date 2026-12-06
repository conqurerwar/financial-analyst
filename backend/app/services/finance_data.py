import asyncio
import math
from typing import Any, Optional
import httpx
import yfinance as yf

from app.schemas.report import (
    CompetitorMetric,
    FinancialRatios,
    FinancialYearMetric,
)

# Common fallback aliases for popular companies to ensure instant resolution
COMMON_TICKER_ALIASES: dict[str, str] = {
    "tata motors": "TATAMOTORS.NS",
    "reliance": "RELIANCE.NS",
    "reliance industries": "RELIANCE.NS",
    "tcs": "TCS.NS",
    "tata consultancy services": "TCS.NS",
    "infosys": "INFY.NS",
    "hdfc bank": "HDFCBANK.NS",
    "icici bank": "ICICIBANK.NS",
    "sbi": "SBIN.NS",
    "state bank of india": "SBIN.NS",
    "bharti airtel": "BHARTIARTL.NS",
    "airtel": "BHARTIARTL.NS",
    "itc": "ITC.NS",
    "maruti suzuki": "MARUTI.NS",
    "mahindra": "M&M.NS",
    "mahindra & mahindra": "M&M.NS",
    "apple": "AAPL",
    "microsoft": "MSFT",
    "nvidia": "NVDA",
    "google": "GOOGL",
    "alphabet": "GOOGL",
    "amazon": "AMZN",
    "tesla": "TSLA",
    "meta": "META",
}


def _safe_float(val: Any) -> Optional[float]:
    """Convert numeric values to finite Python floats, returning None for NaN/invalid."""
    if val is None:
        return None
    try:
        num = float(val)
        if math.isnan(num) or math.isinf(num):
            return None
        return num
    except (TypeError, ValueError):
        return None


def _pick_row_value(df: Any, col: Any, candidate_labels: list[str]) -> Optional[float]:
    """Safely extract the first matching row value from a yfinance DataFrame."""
    if df is None or getattr(df, "empty", True):
        return None
    index_map = {str(idx).strip().lower(): idx for idx in df.index}
    for label in candidate_labels:
        matched_idx = index_map.get(label.lower())
        if matched_idx is not None:
            val = _safe_float(df.loc[matched_idx, col])
            if val is not None:
                return val
    return None


def _score_search_quote(quote: dict[str, Any], prefer_india: bool = False) -> tuple[int, int]:
    """Rank Yahoo Finance search results, preferring primary equities (NSE/US)."""
    quote_type = str(quote.get("quoteType", "")).upper()
    symbol = str(quote.get("symbol", ""))
    type_score = 2 if quote_type == "EQUITY" else 0
    exchange_score = 0
    if prefer_india:
        if symbol.endswith(".NS"):
            exchange_score = 4
        elif symbol.endswith(".BO"):
            exchange_score = 3
    else:
        if "." not in symbol:
            exchange_score = 3
        elif symbol.endswith(".NS"):
            exchange_score = 2
    return (type_score, exchange_score)


async def resolve_company_ticker(company_query: str) -> dict[str, str]:
    """Resolve a company name or ticker string to ticker, name, exchange, sector, industry."""
    cleaned = company_query.strip()
    lowered = cleaned.lower()

    # Direct ticker heuristic (e.g., TATAMOTORS.NS or AAPL)
    if cleaned.upper() in COMMON_TICKER_ALIASES.values() or (
        " " not in cleaned and (cleaned.endswith(".NS") or cleaned.endswith(".BO") or cleaned.isupper())
    ):
        candidate = cleaned.upper()
        info = await asyncio.to_thread(_fetch_basic_info, candidate)
        if info.get("longName") or info.get("shortName"):
            return {
                "ticker": candidate,
                "company_name": info.get("longName") or info.get("shortName") or candidate,
                "exchange": info.get("exchange", ""),
                "sector": info.get("sector", ""),
                "industry": info.get("industry", ""),
            }

    if lowered in COMMON_TICKER_ALIASES:
        candidate = COMMON_TICKER_ALIASES[lowered]
        info = await asyncio.to_thread(_fetch_basic_info, candidate)
        return {
            "ticker": candidate,
            "company_name": info.get("longName") or info.get("shortName") or cleaned.title(),
            "exchange": info.get("exchange", ""),
            "sector": info.get("sector", ""),
            "industry": info.get("industry", ""),
        }

    # Query Yahoo Finance search API
    quotes: list[dict[str, Any]] = []
    try:
        search_res = await asyncio.to_thread(lambda: yf.Search(cleaned, max_results=8).quotes)
        if isinstance(search_res, list):
            quotes = search_res
    except Exception:
        quotes = []

    if not quotes:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    "https://query2.finance.yahoo.com/v1/finance/search",
                    params={"q": cleaned, "quotesCount": 8, "newsCount": 0},
                    headers={"User-Agent": "Mozilla/5.0"},
                )
                if resp.status_code == 200:
                    quotes = resp.json().get("quotes", [])
        except Exception:
            quotes = []

    prefer_india = any(
        kw in lowered
        for kw in ("tata", "reliance", "india", "hdfc", "icici", "infosys", "wipro", "bajaj", "adani", "mahindra", "maruti")
    )
    equity_quotes = [q for q in quotes if str(q.get("quoteType", "")).upper() == "EQUITY"]
    pool = equity_quotes or quotes
    if pool:
        best = max(pool, key=lambda q: _score_search_quote(q, prefer_india=prefer_india))
        symbol = str(best.get("symbol", cleaned.upper()))
        info = await asyncio.to_thread(_fetch_basic_info, symbol)
        return {
            "ticker": symbol,
            "company_name": info.get("longName") or best.get("longname") or best.get("shortname") or cleaned,
            "exchange": info.get("exchange") or str(best.get("exchDisp", "")),
            "sector": info.get("sector", ""),
            "industry": info.get("industry", ""),
        }

    fallback_ticker = cleaned.upper().replace(" ", "")
    return {
        "ticker": fallback_ticker,
        "company_name": cleaned,
        "exchange": "",
        "sector": "",
        "industry": "",
    }


def _fetch_basic_info(ticker: str) -> dict[str, Any]:
    """Fetch yfinance Ticker.info safely."""
    try:
        t = yf.Ticker(ticker)
        return t.info or {}
    except Exception:
        return {}


def _fetch_financials_sync(ticker: str) -> dict[str, Any]:
    """Collect statements, ratios, and company profile synchronously via yfinance."""
    t = yf.Ticker(ticker)
    info: dict[str, Any] = {}
    try:
        info = t.info or {}
    except Exception:
        info = {}

    currency = str(info.get("financialCurrency") or info.get("currency") or "USD")
    ratios = FinancialRatios(
        market_cap=_safe_float(info.get("marketCap")),
        pe_ratio=_safe_float(info.get("trailingPE")),
        forward_pe=_safe_float(info.get("forwardPE")),
        pb_ratio=_safe_float(info.get("priceToBook")),
        roe=_safe_float(info.get("returnOnEquity")),
        roa=_safe_float(info.get("returnOnAssets")),
        profit_margin=_safe_float(info.get("profitMargins")),
        operating_margin=_safe_float(info.get("operatingMargins")),
        debt_to_equity=_safe_float(info.get("debtToEquity")),
        current_ratio=_safe_float(info.get("currentRatio")),
        revenue_growth_yoy=_safe_float(info.get("revenueGrowth")),
        earnings_growth_yoy=_safe_float(info.get("earningsGrowth")),
        currency=currency,
        current_price=_safe_float(info.get("currentPrice") or info.get("regularMarketPrice")),
        fifty_two_week_high=_safe_float(info.get("fiftyTwoWeekHigh")),
        fifty_two_week_low=_safe_float(info.get("fiftyTwoWeekLow")),
    )

    try:
        inc = t.income_stmt
    except Exception:
        inc = None
    try:
        bs = t.balance_sheet
    except Exception:
        bs = None
    try:
        cf = t.cashflow
    except Exception:
        cf = None

    periods: list[Any] = []
    for df in (inc, bs, cf):
        if df is not None and not df.empty:
            for col in df.columns:
                if col not in periods:
                    periods.append(col)

    # Sort chronologically ascending for clean charting
    periods = sorted(periods, key=lambda c: str(c))[-5:]

    history: list[FinancialYearMetric] = []
    for col in periods:
        period_label = col.strftime("%Y-%m-%d") if hasattr(col, "strftime") else str(col)[:10]
        revenue = _pick_row_value(inc, col, ["Total Revenue", "Operating Revenue", "Revenue"]) if inc is not None and col in inc.columns else None
        net_income = _pick_row_value(inc, col, ["Net Income", "Net Income Common Stockholders"]) if inc is not None and col in inc.columns else None
        ebitda = _pick_row_value(inc, col, ["EBITDA", "Normalized EBITDA"]) if inc is not None and col in inc.columns else None
        total_debt = _pick_row_value(bs, col, ["Total Debt", "Long Term Debt And Capital Lease Obligation", "Long Term Debt"]) if bs is not None and col in bs.columns else None
        cash = _pick_row_value(bs, col, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"]) if bs is not None and col in bs.columns else None
        fcf = _pick_row_value(cf, col, ["Free Cash Flow"]) if cf is not None and col in cf.columns else None

        if any(v is not None for v in (revenue, net_income, ebitda, total_debt, cash, fcf)):
            history.append(
                FinancialYearMetric(
                    period=period_label,
                    revenue=revenue,
                    net_income=net_income,
                    ebitda=ebitda,
                    total_debt=total_debt,
                    cash_and_equivalents=cash,
                    free_cash_flow=fcf,
                )
            )

    return {
        "company_name": info.get("longName") or info.get("shortName") or ticker,
        "exchange": info.get("exchange", ""),
        "sector": info.get("sector", ""),
        "industry": info.get("industry", ""),
        "business_summary": info.get("longBusinessSummary", ""),
        "ratios": ratios,
        "history": history,
    }


async def get_company_financials(ticker: str) -> dict[str, Any]:
    """Async wrapper for collecting financial statements and ratios."""
    return await asyncio.to_thread(_fetch_financials_sync, ticker)


def _fetch_competitor_sync(ticker: str) -> Optional[CompetitorMetric]:
    """Fetch comparable ratios for a single peer ticker."""
    info = _fetch_basic_info(ticker)
    if not info:
        return None
    name = info.get("shortName") or info.get("longName") or ticker
    return CompetitorMetric(
        name=str(name),
        ticker=ticker,
        market_cap=_safe_float(info.get("marketCap")),
        revenue_ttm=_safe_float(info.get("totalRevenue")),
        pe_ratio=_safe_float(info.get("trailingPE")),
        profit_margin=_safe_float(info.get("profitMargins")),
        roe=_safe_float(info.get("returnOnEquity")),
        debt_to_equity=_safe_float(info.get("debtToEquity")),
        currency=str(info.get("financialCurrency") or info.get("currency") or "USD"),
    )


async def get_competitors_metrics(peer_queries: list[str], primary_ticker: str) -> list[CompetitorMetric]:
    """Resolve peer names/tickers and fetch comparable metrics concurrently."""
    resolved_tickers: list[str] = []
    seen = {primary_ticker.upper()}

    for pq in peer_queries[:5]:
        resolved = await resolve_company_ticker(pq)
        t = resolved["ticker"].upper()
        if t and t not in seen:
            seen.add(t)
            resolved_tickers.append(resolved["ticker"])

    tasks = [asyncio.to_thread(_fetch_competitor_sync, t) for t in resolved_tickers[:4]]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    competitors: list[CompetitorMetric] = []
    for res in results:
        if isinstance(res, CompetitorMetric):
            competitors.append(res)
    return competitors
