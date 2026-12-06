import operator
from typing import Annotated, Any, Optional, TypedDict

from app.schemas.report import (
    CompetitorMetric,
    FinancialRatios,
    FinancialYearMetric,
    NewsItem,
    OpportunityItem,
    RiskItem,
    SourceCitation,
)


class FinAgentState(TypedDict, total=False):
    # Inputs
    query: str
    ticker_override: Optional[str]
    document_ids: list[str]
    include_edgar: bool
    llm_provider_override: Optional[str]
    llm_api_key_override: Optional[str]
    llm_model_override: Optional[str]

    # Step 1: Entity & Peer Plan
    extracted_company: str
    company_name: str
    ticker: str
    exchange: str
    sector: str
    industry: str
    business_summary: str
    suggested_peers: list[str]
    llm_used: str

    # Step 2: Financials
    ratios: FinancialRatios
    financial_history: list[FinancialYearMetric]

    # Step 3: RAG & Filings
    rag_chunks: list[dict[str, Any]]
    edgar_url: Optional[str]

    # Step 4: News
    news: list[NewsItem]

    # Step 5: Competitors
    competitors: list[CompetitorMetric]

    # Accumulated Citations across parallel branches
    citations: Annotated[list[SourceCitation], operator.add]

    # Step 6: Risks & Opportunities
    risks: list[RiskItem]
    opportunities: list[OpportunityItem]

    # Step 7: Synthesized Report Sections
    executive_summary: str
    financial_analysis_markdown: str
    competitor_analysis_markdown: str
    annual_report_insights_markdown: str
    news_summary_markdown: str
    full_markdown_report: str
