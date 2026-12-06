from typing import Optional
from pydantic import BaseModel, Field


class ResearchRequest(BaseModel):
    query: str = Field(..., min_length=2, description="Company name or natural-language research prompt")
    ticker_override: Optional[str] = Field(None, description="Optional explicit stock ticker (e.g., TATAMOTORS.NS)")
    document_ids: list[str] = Field(default_factory=list, description="Uploaded report document IDs to query")
    include_edgar: bool = Field(True, description="Whether to auto-fetch SEC EDGAR filings for US companies")
    llm_provider: Optional[str] = Field(None, description="Optional LLM provider override (groq, gemini, openai)")
    llm_api_key: Optional[str] = Field(None, description="Optional runtime API key override")
    llm_model: Optional[str] = Field(None, description="Optional model override")


class FinancialYearMetric(BaseModel):
    period: str
    revenue: Optional[float] = None
    net_income: Optional[float] = None
    ebitda: Optional[float] = None
    total_debt: Optional[float] = None
    cash_and_equivalents: Optional[float] = None
    free_cash_flow: Optional[float] = None


class FinancialRatios(BaseModel):
    market_cap: Optional[float] = None
    pe_ratio: Optional[float] = None
    forward_pe: Optional[float] = None
    pb_ratio: Optional[float] = None
    roe: Optional[float] = None
    roa: Optional[float] = None
    profit_margin: Optional[float] = None
    operating_margin: Optional[float] = None
    debt_to_equity: Optional[float] = None
    current_ratio: Optional[float] = None
    revenue_growth_yoy: Optional[float] = None
    earnings_growth_yoy: Optional[float] = None
    currency: str = "USD"
    current_price: Optional[float] = None
    fifty_two_week_high: Optional[float] = None
    fifty_two_week_low: Optional[float] = None


class CompetitorMetric(BaseModel):
    name: str
    ticker: str
    market_cap: Optional[float] = None
    revenue_ttm: Optional[float] = None
    pe_ratio: Optional[float] = None
    profit_margin: Optional[float] = None
    roe: Optional[float] = None
    debt_to_equity: Optional[float] = None
    currency: str = "USD"


class NewsItem(BaseModel):
    title: str
    source: str
    published_at: str
    url: str
    snippet: str = ""


class SourceCitation(BaseModel):
    id: str
    source_type: str
    title: str
    location: str
    excerpt: str
    url: Optional[str] = None


class RiskItem(BaseModel):
    category: str
    title: str
    description: str
    severity: str = "Medium"
    citation_ids: list[str] = Field(default_factory=list)


class OpportunityItem(BaseModel):
    title: str
    description: str
    horizon: str = "Medium-term"
    citation_ids: list[str] = Field(default_factory=list)


class ResearchReport(BaseModel):
    id: str
    query: str
    company_name: str
    ticker: str
    exchange: str = ""
    sector: str = ""
    industry: str = ""
    created_at: str
    executive_summary: str
    financial_analysis_markdown: str
    competitor_analysis_markdown: str
    annual_report_insights_markdown: str
    news_summary_markdown: str
    full_markdown_report: str
    financial_history: list[FinancialYearMetric] = Field(default_factory=list)
    ratios: FinancialRatios = Field(default_factory=FinancialRatios)
    competitors: list[CompetitorMetric] = Field(default_factory=list)
    risks: list[RiskItem] = Field(default_factory=list)
    opportunities: list[OpportunityItem] = Field(default_factory=list)
    news: list[NewsItem] = Field(default_factory=list)
    citations: list[SourceCitation] = Field(default_factory=list)
    llm_used: str = ""


class ReportSummary(BaseModel):
    id: str
    query: str
    company_name: str
    ticker: str
    sector: str
    created_at: str


class UploadedDocumentInfo(BaseModel):
    id: str
    filename: str
    company_hint: str
    ticker: str
    report_year: str
    page_count: int
    chunk_count: int
    uploaded_at: str
