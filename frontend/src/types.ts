export interface FinancialYearMetric {
  period: string;
  revenue: number | null;
  net_income: number | null;
  ebitda: number | null;
  total_debt: number | null;
  cash_and_equivalents: number | null;
  free_cash_flow: number | null;
}

export interface FinancialRatios {
  market_cap: number | null;
  pe_ratio: number | null;
  forward_pe: number | null;
  pb_ratio: number | null;
  roe: number | null;
  roa: number | null;
  profit_margin: number | null;
  operating_margin: number | null;
  debt_to_equity: number | null;
  current_ratio: number | null;
  revenue_growth_yoy: number | null;
  earnings_growth_yoy: number | null;
  currency: string;
  current_price: number | null;
  fifty_two_week_high: number | null;
  fifty_two_week_low: number | null;
}

export interface CompetitorMetric {
  name: string;
  ticker: string;
  market_cap: number | null;
  revenue_ttm: number | null;
  pe_ratio: number | null;
  profit_margin: number | null;
  roe: number | null;
  debt_to_equity: number | null;
  currency: string;
}

export interface NewsItem {
  title: string;
  source: string;
  published_at: string;
  url: string;
  snippet: string;
}

export interface SourceCitation {
  id: string;
  source_type: string;
  title: string;
  location: string;
  excerpt: string;
  url: string | null;
}

export interface RiskItem {
  category: string;
  title: string;
  description: string;
  severity: string;
  citation_ids: string[];
}

export interface OpportunityItem {
  title: string;
  description: string;
  horizon: string;
  citation_ids: string[];
}

export interface ResearchReport {
  id: string;
  query: string;
  company_name: string;
  ticker: string;
  exchange: string;
  sector: string;
  industry: string;
  created_at: string;
  executive_summary: string;
  financial_analysis_markdown: string;
  competitor_analysis_markdown: string;
  annual_report_insights_markdown: string;
  news_summary_markdown: string;
  full_markdown_report: string;
  financial_history: FinancialYearMetric[];
  ratios: FinancialRatios;
  competitors: CompetitorMetric[];
  risks: RiskItem[];
  opportunities: OpportunityItem[];
  news: NewsItem[];
  citations: SourceCitation[];
  llm_used: string;
}

export interface ReportSummary {
  id: string;
  query: string;
  company_name: string;
  ticker: string;
  sector: string;
  created_at: string;
}

export interface UploadedDocumentInfo {
  id: string;
  filename: string;
  company_hint: string;
  ticker: string;
  report_year: string;
  page_count: number;
  chunk_count: number;
  uploaded_at: string;
}

export interface ProgressEventPayload {
  node: string;
  status: "running" | "done";
  label: string;
  ticker?: string;
  company_name?: string;
}

export interface HealthStatus {
  status: string;
  llm_provider: string;
  llm_configured: boolean;
  llm_active_label: string;
}

export interface ResearchPayload {
  query: string;
  ticker_override?: string;
  document_ids?: string[];
  include_edgar?: boolean;
  llm_provider?: string;
  llm_api_key?: string;
  llm_model?: string;
}
