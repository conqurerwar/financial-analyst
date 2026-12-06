from pathlib import Path
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.agent.graph import research_graph
from app.config import get_settings
from app.db.sqlite import delete_report, get_report, init_db, list_reports, save_report
from app.db.vector_store import index_document_chunks, query_report_chunks
from app.main import app
from app.schemas.report import CompetitorMetric, FinancialRatios, FinancialYearMetric, NewsItem, ResearchReport
from app.services.pdf_parser import parse_pdf_to_chunks


def _create_sample_pdf(path: Path) -> None:
    doc = pymupdf.open()
    page1 = doc.new_page()
    page1.insert_text(
        (72, 72),
        (
            "Tata Motors Limited Annual Report FY2025\n"
            "Management's Discussion and Analysis\n"
            "Consolidated revenue grew 11.4% YoY driven by Jaguar Land Rover and domestic EV volume expansion.\n"
            "Net automotive debt reduced significantly through strong free cash flow generation."
        ),
    )
    page2 = doc.new_page()
    page2.insert_text(
        (72, 72),
        (
            "Risk Factors and Strategic Outlook\n"
            "Key risks include semiconductor supply volatility, commodity price inflation, and EV competition.\n"
            "Growth opportunities include expanding India EV charging infrastructure and JLR luxury SUV launches."
        ),
    )
    doc.save(str(path))
    doc.close()


def test_pdf_parsing_and_chroma_rag(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    get_settings.cache_clear()

    import app.db.vector_store as vs
    vs._COLLECTION = None

    pdf_path = tmp_path / "tata_sample.pdf"
    _create_sample_pdf(pdf_path)

    page_count, chunks = parse_pdf_to_chunks(pdf_path, "doc_test_tata", "Tata Motors FY2025")
    assert page_count == 2
    assert len(chunks) >= 2

    indexed = index_document_chunks("doc_test_tata", "TATAMOTORS.NS", "Tata Motors", "FY2025", chunks)
    assert indexed == len(chunks)

    results = query_report_chunks(
        queries=["revenue growth EV debt", "risk factors supply chain"],
        ticker="TATAMOTORS.NS",
        company_name="Tata Motors",
        document_ids=["doc_test_tata"],
    )
    assert len(results) >= 1
    combined = " ".join(r["text"] for r in results)
    assert "Jaguar Land Rover" in combined or "EV" in combined


def test_sqlite_report_crud(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "test_crud.db"))
    get_settings.cache_clear()
    init_db()

    rep = ResearchReport(
        id="rep-123",
        query="Analyze Tata Motors",
        company_name="Tata Motors Limited",
        ticker="TATAMOTORS.NS",
        sector="Consumer Cyclical",
        created_at="2026-12-06T12:00:00Z",
        executive_summary="Summary text",
        financial_analysis_markdown="Financials",
        competitor_analysis_markdown="Peers",
        annual_report_insights_markdown="RAG",
        news_summary_markdown="News",
        full_markdown_report="# Report",
        ratios=FinancialRatios(currency="INR"),
        llm_used="groq/llama-3.3-70b-versatile",
    )
    save_report(rep)
    summaries = list_reports()
    assert any(s.id == "rep-123" for s in summaries)

    loaded = get_report("rep-123")
    assert loaded is not None
    assert loaded.ticker == "TATAMOTORS.NS"

    assert delete_report("rep-123") is True
    assert get_report("rep-123") is None


def test_api_health_and_upload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "api.db"))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "api_chroma"))
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "api_uploads"))
    get_settings.cache_clear()

    import app.db.vector_store as vs
    vs._COLLECTION = None

    pdf_path = tmp_path / "sample_upload.pdf"
    _create_sample_pdf(pdf_path)

    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        with pdf_path.open("rb") as f:
            upload_resp = client.post(
                "/api/documents/upload",
                files={"file": ("tata_ar.pdf", f, "application/pdf")},
                data={"company_hint": "Tata Motors", "ticker": "TATAMOTORS.NS", "report_year": "FY2025"},
            )
        assert upload_resp.status_code == 200
        body = upload_resp.json()
        assert body["ticker"] == "TATAMOTORS.NS"
        assert body["page_count"] == 2
        assert body["chunk_count"] >= 2

        docs_resp = client.get("/api/documents")
        assert docs_resp.status_code == 200
        assert len(docs_resp.json()) >= 1


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_langgraph_pipeline_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "graph.db"))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "graph_chroma"))
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "graph_uploads"))
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()

    import app.db.vector_store as vs
    vs._COLLECTION = None

    pdf_path = tmp_path / "tata_graph.pdf"
    _create_sample_pdf(pdf_path)
    _, chunks = parse_pdf_to_chunks(pdf_path, "doc_graph", "Tata Motors Annual Report FY2025")
    index_document_chunks("doc_graph", "TATAMOTORS.NS", "Tata Motors Limited", "FY2025", chunks)

    import app.agent.nodes as nodes

    async def fake_resolve(_q: str) -> dict[str, str]:
        return {
            "ticker": "TATAMOTORS.NS",
            "company_name": "Tata Motors Limited",
            "exchange": "NSI",
            "sector": "Consumer Cyclical",
            "industry": "Auto Manufacturers",
        }

    async def fake_financials(_t: str) -> dict:
        return {
            "company_name": "Tata Motors Limited",
            "exchange": "NSI",
            "sector": "Consumer Cyclical",
            "industry": "Auto Manufacturers",
            "business_summary": "Global automotive manufacturer including Jaguar Land Rover and Tata EV.",
            "ratios": FinancialRatios(
                market_cap=3.5e12,
                pe_ratio=12.4,
                roe=0.22,
                profit_margin=0.075,
                operating_margin=0.095,
                debt_to_equity=92.0,
                revenue_growth_yoy=0.114,
                currency="INR",
                current_price=950.0,
            ),
            "history": [
                FinancialYearMetric(
                    period="2025-03-31",
                    revenue=4.38e12,
                    net_income=3.18e11,
                    ebitda=5.9e11,
                    total_debt=9.8e11,
                    cash_and_equivalents=4.5e11,
                    free_cash_flow=2.4e11,
                )
            ],
        }

    async def fake_news(_c: str, _t: str) -> list[NewsItem]:
        return [
            NewsItem(
                title="Tata Motors expands EV lineup in India",
                source="Financial Express",
                published_at="2026-12-01",
                url="https://example.com/tata-ev",
                snippet="New electric SUV launches strengthen domestic market share.",
            )
        ]

    async def fake_competitors(_p: list[str], _t: str) -> list[CompetitorMetric]:
        return [
            CompetitorMetric(
                name="Maruti Suzuki India",
                ticker="MARUTI.NS",
                market_cap=3.8e12,
                pe_ratio=26.1,
                profit_margin=0.098,
                roe=0.16,
                debt_to_equity=2.1,
                currency="INR",
            )
        ]

    monkeypatch.setattr(nodes, "resolve_company_ticker", fake_resolve)
    monkeypatch.setattr(nodes, "get_company_financials", fake_financials)
    monkeypatch.setattr(nodes, "search_company_news", fake_news)
    monkeypatch.setattr(nodes, "get_competitors_metrics", fake_competitors)

    final_state = await research_graph.ainvoke(
        {
            "query": "Analyze Tata Motors. Tell me about its financial performance, competitors, risks and growth opportunities.",
            "document_ids": ["doc_graph"],
            "include_edgar": False,
            "citations": [],
        }
    )

    assert final_state["ticker"] == "TATAMOTORS.NS"
    assert len(final_state["financial_history"]) == 1
    assert len(final_state["competitors"]) == 1
    assert len(final_state["rag_chunks"]) >= 1
    assert len(final_state["risks"]) >= 1
    assert len(final_state["opportunities"]) >= 1
    assert "Equity Research Report: Tata Motors Limited (TATAMOTORS.NS)" in final_state["full_markdown_report"]
    assert "Supporting Sources" in final_state["full_markdown_report"]

