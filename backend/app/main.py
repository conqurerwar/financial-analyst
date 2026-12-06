import asyncio
import json
import shutil
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse

from app.agent.graph import research_graph
from app.agent.llm import get_llm
from app.config import get_settings
from app.db.sqlite import (
    delete_report,
    get_report,
    init_db,
    list_documents,
    list_reports,
    save_document,
    save_report,
)
from app.db.vector_store import index_document_chunks
from app.schemas.report import (
    FinancialRatios,
    ReportSummary,
    ResearchReport,
    ResearchRequest,
    UploadedDocumentInfo,
)
from app.services.finance_data import resolve_company_ticker
from app.services.pdf_parser import parse_pdf_to_chunks


NODE_LABELS: dict[str, str] = {
    "resolve_entity": "Resolving company ticker & peer group",
    "collect_financials": "Collecting financial statements & ratios",
    "rag_analyst": "Searching annual/quarterly reports (Vector RAG)",
    "research_news": "Researching recent financial news",
    "benchmark_competitors": "Benchmarking peer competitors",
    "analyze_risks_opportunities": "Extracting risks & growth opportunities",
    "synthesize_report": "Synthesizing research report & citations",
}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    get_settings()
    init_db()
    yield


app = FastAPI(
    title="FinAgent – Autonomous Financial Research Analyst",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _build_initial_state(req: ResearchRequest) -> dict[str, Any]:
    return {
        "query": req.query,
        "ticker_override": req.ticker_override,
        "document_ids": req.document_ids,
        "include_edgar": req.include_edgar,
        "llm_provider_override": req.llm_provider,
        "llm_api_key_override": req.llm_api_key,
        "llm_model_override": req.llm_model,
        "citations": [],
    }


def _state_to_report(req: ResearchRequest, state: dict[str, Any]) -> ResearchReport:
    return ResearchReport(
        id=str(uuid.uuid4()),
        query=req.query,
        company_name=state.get("company_name") or req.query,
        ticker=state.get("ticker") or "",
        exchange=state.get("exchange") or "",
        sector=state.get("sector") or "",
        industry=state.get("industry") or "",
        created_at=datetime.now(timezone.utc).isoformat(),
        executive_summary=state.get("executive_summary") or "",
        financial_analysis_markdown=state.get("financial_analysis_markdown") or "",
        competitor_analysis_markdown=state.get("competitor_analysis_markdown") or "",
        annual_report_insights_markdown=state.get("annual_report_insights_markdown") or "",
        news_summary_markdown=state.get("news_summary_markdown") or "",
        full_markdown_report=state.get("full_markdown_report") or "",
        financial_history=state.get("financial_history") or [],
        ratios=state.get("ratios") or FinancialRatios(),
        competitors=state.get("competitors") or [],
        risks=state.get("risks") or [],
        opportunities=state.get("opportunities") or [],
        news=state.get("news") or [],
        citations=state.get("citations") or [],
        llm_used=state.get("llm_used") or "",
    )


@app.get("/api/health")
async def health_check() -> dict[str, Any]:
    settings = get_settings()
    llm, label = get_llm()
    return {
        "status": "ok",
        "llm_provider": settings.llm_provider,
        "llm_configured": llm is not None,
        "llm_active_label": label,
    }


@app.post("/api/documents/upload", response_model=UploadedDocumentInfo)
async def upload_report_pdf(
    file: UploadFile = File(...),
    company_hint: str = Form(""),
    ticker: str = Form(""),
    report_year: str = Form("Latest"),
) -> UploadedDocumentInfo:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    settings = get_settings()
    doc_id = f"doc_{uuid.uuid4().hex[:10]}"
    safe_name = Path(file.filename).name
    dest_path = Path(settings.upload_dir) / f"{doc_id}_{safe_name}"

    with dest_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    resolved_ticker = ticker.strip().upper()
    resolved_hint = company_hint.strip() or Path(safe_name).stem.replace("_", " ").replace("-", " ")
    if not resolved_ticker and company_hint.strip():
        resolved = await resolve_company_ticker(company_hint.strip())
        resolved_ticker = resolved["ticker"]
        resolved_hint = resolved["company_name"]

    page_count, chunks = await asyncio.to_thread(
        parse_pdf_to_chunks,
        dest_path,
        doc_id,
        f"{safe_name} ({report_year})",
    )
    if not chunks:
        raise HTTPException(status_code=422, detail="Could not extract readable text from this PDF.")

    chunk_count = await asyncio.to_thread(
        index_document_chunks,
        doc_id,
        resolved_ticker,
        resolved_hint,
        report_year,
        chunks,
    )

    doc_info = UploadedDocumentInfo(
        id=doc_id,
        filename=safe_name,
        company_hint=resolved_hint,
        ticker=resolved_ticker,
        report_year=report_year,
        page_count=page_count,
        chunk_count=chunk_count,
        uploaded_at=datetime.now(timezone.utc).isoformat(),
    )
    save_document(doc_info, str(dest_path))
    return doc_info


@app.get("/api/documents", response_model=list[UploadedDocumentInfo])
async def get_documents() -> list[UploadedDocumentInfo]:
    return list_documents()


@app.post("/api/research", response_model=ResearchReport)
async def run_research(req: ResearchRequest) -> ResearchReport:
    final_state = await research_graph.ainvoke(_build_initial_state(req))
    report = _state_to_report(req, final_state)
    save_report(report)
    return report


@app.post("/api/research/stream")
async def stream_research(req: ResearchRequest) -> EventSourceResponse:
    async def event_generator() -> AsyncIterator[dict[str, str]]:
        accumulated: dict[str, Any] = _build_initial_state(req)
        yield {
            "event": "progress",
            "data": json.dumps(
                {
                    "node": "resolve_entity",
                    "status": "running",
                    "label": NODE_LABELS["resolve_entity"],
                }
            ),
        }

        try:
            async for update in research_graph.astream(accumulated, stream_mode="updates"):
                for node_name, node_output in update.items():
                    if not isinstance(node_output, dict):
                        continue
                    for k, v in node_output.items():
                        if k == "citations" and isinstance(v, list):
                            accumulated["citations"] = accumulated.get("citations", []) + v
                        else:
                            accumulated[k] = v

                    yield {
                        "event": "progress",
                        "data": json.dumps(
                            {
                                "node": node_name,
                                "status": "done",
                                "label": NODE_LABELS.get(node_name, node_name),
                                "ticker": accumulated.get("ticker", ""),
                                "company_name": accumulated.get("company_name", ""),
                            }
                        ),
                    }

                    if node_name == "resolve_entity":
                        for parallel_node in (
                            "collect_financials",
                            "rag_analyst",
                            "research_news",
                            "benchmark_competitors",
                        ):
                            yield {
                                "event": "progress",
                                "data": json.dumps(
                                    {
                                        "node": parallel_node,
                                        "status": "running",
                                        "label": NODE_LABELS[parallel_node],
                                    }
                                ),
                            }
                    elif node_name == "analyze_risks_opportunities":
                        yield {
                            "event": "progress",
                            "data": json.dumps(
                                {
                                    "node": "synthesize_report",
                                    "status": "running",
                                    "label": NODE_LABELS["synthesize_report"],
                                }
                            ),
                        }

            report = _state_to_report(req, accumulated)
            save_report(report)
            yield {
                "event": "report",
                "data": report.model_dump_json(),
            }
        except Exception as exc:
            yield {
                "event": "error",
                "data": json.dumps({"message": str(exc)}),
            }

    return EventSourceResponse(event_generator())


@app.get("/api/reports", response_model=list[ReportSummary])
async def get_saved_reports() -> list[ReportSummary]:
    return list_reports()


@app.get("/api/reports/{report_id}", response_model=ResearchReport)
async def get_saved_report(report_id: str) -> ResearchReport:
    report = get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")
    return report


@app.delete("/api/reports/{report_id}")
async def remove_saved_report(report_id: str) -> dict[str, bool]:
    deleted = delete_report(report_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Report not found.")
    return {"deleted": True}
